"""scripts/skill_command_check.py (WV2-8): the install-skill evidence harness. Standard library only.

Sandbox CPython 3.11.18 only. The CLI under test is a shim that runs THIS source tree, so every PASS here is "sandbox only"
evidence about the harness, never about a host install. Path A mode (`--pyz`) needs CPython 3.12 or newer and a real installer:
it is exercised here ONLY with a fake runner (command construction, scenario logic, the INCOMPLETE rule); it cannot run for real
in this sandbox (NOT RUN here).
"""

import ast
import hashlib
import io
import json
import os
import platform
import re
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

from lifecycle import skill_check_support as support

scc = support.load_script()

EXPECTED_REPORT_KEYS = ("schema", "mode", "label", "bundle_version", "bundle_files", "cli_version", "interpreter", "platform",
                        "scenarios", "verdict", "verdict_reasons", "limits", "support_claim")
EXPECTED_SCENARIO_KEYS = ("id", "title", "status", "detail")
CLI_IDS = ["S%02d" % number for number in range(1, 11)]
PATH_A_IDS = ["A%02d" % number for number in range(1, 6)]


def run_main(arguments, runner=None):
    out, err = io.StringIO(), io.StringIO()
    code = scc.main(list(arguments), runner=runner, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


class ScratchCase(unittest.TestCase):
    def setUp(self):
        self.scratch = support.scratch_dir()
        self.addCleanup(support.forget_scratch, self.scratch)
        self.bundle = support.make_bundle(os.path.join(self.scratch, "bundle"))
        self.shim = support.write_shim(os.path.join(self.scratch, "bin"))
        self.out_path = os.path.join(self.scratch, "report.json")


class MustNotRun:
    """A runner that records any attempt to start a child (an exception alone could be swallowed by a scenario guard)."""

    def __init__(self):
        self.started = []

    def __call__(self, argv, env, cwd, timeout):
        self.started.append(list(argv))
        raise AssertionError("a refused invocation must not start any child: %r" % (argv,))


class RefusalTest(ScratchCase):
    def refused(self, arguments):
        runner = MustNotRun()
        code, out, err = run_main(arguments, runner=runner)
        self.assertEqual(runner.started, [])
        self.assertEqual(code, 2, err)
        self.assertEqual(out, "")
        self.assertIn("refused", err)
        self.assertFalse(os.path.exists(self.out_path))

    def test_no_arguments(self):
        self.refused([])

    def test_no_bundle(self):
        self.refused(["--cli", self.shim])

    def test_neither_cli_nor_pyz(self):
        self.refused(["--bundle", self.bundle])

    def test_cli_and_pyz_together(self):
        self.refused(["--cli", self.shim, "--pyz", self.shim, "--python", sys.executable, "--bundle", self.bundle])

    def test_pyz_without_python(self):
        self.refused(["--pyz", self.shim, "--bundle", self.bundle])

    def test_python_without_pyz(self):
        self.refused(["--cli", self.shim, "--python", sys.executable, "--bundle", self.bundle])

    def test_cli_is_a_directory(self):
        self.refused(["--cli", self.scratch, "--bundle", self.bundle])

    def test_cli_is_missing(self):
        self.refused(["--cli", os.path.join(self.scratch, "nope"), "--bundle", self.bundle])

    def test_cli_is_not_executable(self):
        plain = os.path.join(self.scratch, "plain")
        support.write_bytes(plain, b"#!/bin/sh\n", 0o644)
        self.refused(["--cli", plain, "--bundle", self.bundle])

    def test_pyz_is_missing(self):
        self.refused(["--pyz", os.path.join(self.scratch, "nope.pyz"), "--python", sys.executable, "--bundle", self.bundle])

    def test_python_is_not_an_executable_file(self):
        pyz = os.path.join(self.scratch, "x.pyz")
        support.write_bytes(pyz, b"x")
        self.refused(["--pyz", pyz, "--python", os.path.join(self.scratch, "nopython"), "--bundle", self.bundle])

    def test_bundle_missing_or_a_file(self):
        self.refused(["--cli", self.shim, "--bundle", os.path.join(self.scratch, "none")])
        self.refused(["--cli", self.shim, "--bundle", self.shim])

    def test_bundle_without_skill_md(self):
        os.unlink(os.path.join(self.bundle, "SKILL.md"))
        self.refused(["--cli", self.shim, "--bundle", self.bundle])

    def test_bundle_without_sha256sums(self):
        os.unlink(os.path.join(self.bundle, "SHA256SUMS"))
        self.refused(["--cli", self.shim, "--bundle", self.bundle])

    def test_bundle_without_wheel_or_with_two_wheels(self):
        os.unlink(os.path.join(self.bundle, support.WHEEL_NAME))
        self.refused(["--cli", self.shim, "--bundle", self.bundle])
        support.write_bytes(os.path.join(self.bundle, support.WHEEL_NAME), b"w")
        support.write_bytes(os.path.join(self.bundle, "hermes_second_brain-0.2.0-py3-none-any.whl"), b"w2")
        self.refused(["--cli", self.shim, "--bundle", self.bundle])

    def test_bundle_skill_md_differs_from_its_checksum_line(self):
        support.write_bytes(os.path.join(self.bundle, "SKILL.md"), b"changed\n")
        self.refused(["--cli", self.shim, "--bundle", self.bundle])

    def test_bundle_skill_md_has_no_checksum_line(self):
        support.make_bundle(self.bundle, sums_override="%s  other.txt\n" % ("0" * 64))
        self.refused(["--cli", self.shim, "--bundle", self.bundle])

    def test_bundle_file_differs_from_its_checksum_line(self):
        support.write_bytes(os.path.join(self.bundle, support.WHEEL_NAME), b"tampered")
        self.refused(["--cli", self.shim, "--bundle", self.bundle])

    def test_bundle_with_a_subdirectory_or_a_link(self):
        os.mkdir(os.path.join(self.bundle, "sub"))
        self.refused(["--cli", self.shim, "--bundle", self.bundle])
        os.rmdir(os.path.join(self.bundle, "sub"))
        os.symlink("SKILL.md", os.path.join(self.bundle, "link"))
        self.refused(["--cli", self.shim, "--bundle", self.bundle])

    def test_unsafe_labels(self):
        for label in ("a/b", "x" * 81, "bad\nlabel", "tab\there", "", "/abs/path", "mail@host.example "):
            with self.subTest(label=label):
                self.refused(["--cli", self.shim, "--bundle", self.bundle, "--label", label])

    def test_json_out_that_exists_or_has_no_parent(self):
        support.write_bytes(self.out_path, b"old")
        runner = MustNotRun()
        code, _, err = run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", self.out_path], runner=runner)
        self.assertEqual((code, runner.started), (2, []), err)
        self.assertEqual(support.read_bytes(self.out_path), b"old")
        code, _, err = run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", os.path.join(self.scratch, "no", "r.json")], runner=MustNotRun())
        self.assertEqual(code, 2, err)

    def test_json_out_inside_the_bundle_the_repository_or_next_to_the_cli(self):
        for target in (os.path.join(self.bundle, "report.json"), os.path.join(support.REPO_ROOT, "report-never.json")):
            with self.subTest(target=target):
                runner = MustNotRun()
                code, _, err = run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", target], runner=runner)
                self.assertEqual((code, runner.started), (2, []), err)
                self.assertFalse(os.path.exists(target))

    def test_json_out_that_is_the_cli_itself(self):
        before = support.read_bytes(self.shim)
        code, _, err = run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", self.shim], runner=MustNotRun())
        self.assertEqual(code, 2, err)
        self.assertEqual(support.read_bytes(self.shim), before)

    def test_unknown_argument_and_help_are_usage_exits(self):
        self.refused(["--cli", self.shim, "--bundle", self.bundle, "--frobnicate"])


class WorldAndEnvironmentTest(unittest.TestCase):
    ALLOWED_KEYS = {"PATH", "HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "TMPDIR", "PYTHONDONTWRITEBYTECODE", "LC_ALL"}

    def setUp(self):
        self.world = scc.World.create()
        self.addCleanup(self.world.cleanup)

    def test_the_environment_is_an_allow_list_with_everything_inside_the_world(self):
        with mock.patch.dict(os.environ, {"SCC_CANARY": "1", "SECOND_BRAIN_CONFIG": "/etc/x", "PIP_INDEX_URL": "http://x", "PYTHONPATH": "/x"}):
            env = self.world.env("/opt/python/bin")

        self.assertEqual(set(env), self.ALLOWED_KEYS)
        self.assertEqual(env["PATH"], "/opt/python/bin:/usr/bin:/bin")
        self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")
        self.assertEqual(env["LC_ALL"], "C.UTF-8")
        for key in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "TMPDIR"):
            with self.subTest(key=key):
                self.assertTrue(env[key].startswith(self.world.root + os.sep))
                self.assertTrue(os.path.isdir(env[key]))

    def test_the_python_directory_is_not_duplicated_in_path(self):
        self.assertEqual(self.world.env("/usr/bin")["PATH"], "/usr/bin:/bin")

    def test_extra_variables_are_only_what_the_caller_names(self):
        env = self.world.env("/p", extra={"SECOND_BRAIN_CONFIG": "/w/missing.toml"})

        self.assertEqual(set(env) - self.ALLOWED_KEYS, {"SECOND_BRAIN_CONFIG"})

    def test_the_world_is_private_and_labels_hide_the_root(self):
        self.assertEqual(stat.S_IMODE(os.lstat(self.world.root).st_mode), 0o700)
        self.assertEqual(self.world.label(os.path.join(self.world.root, "D1")), "<world>/D1")
        self.assertEqual(self.world.label(self.world.root), "<world>")

    def test_cleanup_removes_a_world_that_holds_a_read_only_directory(self):
        locked = os.path.join(self.world.root, "locked")
        os.mkdir(locked)
        os.chmod(locked, 0o555)
        root = self.world.root

        self.world.cleanup()

        self.assertFalse(os.path.exists(root))


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.root = support.scratch_dir()
        self.addCleanup(support.forget_scratch, self.root)
        os.mkdir(os.path.join(self.root, "d"))
        support.write_bytes(os.path.join(self.root, "d", "f"), b"one")

    def changed(self, mutate):
        before = scc.snapshot(self.root)
        mutate()
        return scc.diff_snapshots(before, scc.snapshot(self.root))

    def test_equal_trees_have_no_difference(self):
        self.assertEqual(scc.diff_snapshots(scc.snapshot(self.root), scc.snapshot(self.root)), [])

    def test_content_mode_mtime_added_removed_and_link_changes_are_seen(self):
        target = os.path.join(self.root, "d", "f")
        cases = {
            "content": lambda: (support.write_bytes(target, b"two")),
            "mode": lambda: os.chmod(target, 0o600),
            "mtime": lambda: os.utime(target, (1, 1)),
            "added": lambda: support.write_bytes(os.path.join(self.root, "d", "g"), b""),
            "removed": lambda: os.unlink(target),
            "link": lambda: os.symlink("f", os.path.join(self.root, "d", "l")),
        }
        for name, mutate in cases.items():
            with self.subTest(change=name):
                self.assertTrue(self.changed(mutate))

    def test_same_size_content_change_with_restored_mtime_is_seen(self):
        target = os.path.join(self.root, "d", "f")
        stamp = os.lstat(target).st_mtime_ns

        def mutate():
            support.write_bytes(target, b"two")
            os.utime(target, ns=(stamp, stamp))

        self.assertTrue(self.changed(mutate))

    def test_differences_name_relative_paths_only(self):
        found = self.changed(lambda: support.write_bytes(os.path.join(self.root, "d", "g"), b""))

        self.assertIn("added: d/g", found)
        self.assertNotIn(self.root, " ".join(found))


class ObservationsTest(unittest.TestCase):
    def test_no_observation_is_never_a_pass(self):
        result = scc.Observations().result("S99", "nothing")

        self.assertEqual(result["status"], "fail")
        self.assertIn("no observation", result["detail"])

    def test_one_failed_expectation_fails_the_scenario_and_is_named(self):
        observed = scc.Observations()
        observed.expect(True, "exit 0")
        observed.expect(False, "action installed")
        result = observed.result("S99", "x")

        self.assertEqual(result["status"], "fail")
        self.assertIn("action installed", result["detail"])

    def test_all_expectations_true_is_a_pass_with_a_one_line_detail(self):
        observed = scc.Observations()
        observed.expect(True, "exit 0")
        observed.expect(True, "action installed")
        result = observed.result("S99", "x")

        self.assertEqual((result["status"], "\n" in result["detail"]), ("pass", False))
        self.assertEqual(tuple(result), EXPECTED_SCENARIO_KEYS)

    def test_the_detail_is_bounded(self):
        observed = scc.Observations()
        for number in range(200):
            observed.expect(False, "failure number %d" % number)

        self.assertLessEqual(len(observed.result("S99", "x")["detail"]), 400)

    def test_not_run_carries_its_reason(self):
        result = scc.not_run("S09", "x", "reason here")

        self.assertEqual((result["status"], result["detail"]), ("not_run", "reason here"))


class VerdictTest(unittest.TestCase):
    def results(self, ids, **overrides):
        return [{"id": item, "title": "t", "status": overrides.get(item, "pass"), "detail": "d"} for item in ids]

    def test_every_scenario_passing_is_pass(self):
        self.assertEqual(scc.compute_verdict("cli", self.results(CLI_IDS))[0], "PASS")
        self.assertEqual(scc.compute_verdict("pyz", self.results(CLI_IDS + PATH_A_IDS))[0], "PASS")

    def test_one_failure_is_fail_even_with_not_run_scenarios(self):
        verdict, reasons = scc.compute_verdict("cli", self.results(CLI_IDS, S03="fail", S09="not_run"))

        self.assertEqual(verdict, "FAIL")
        self.assertTrue(any(reason.startswith("S03") for reason in reasons))

    def test_a_not_run_scenario_without_failure_is_incomplete(self):
        verdict, reasons = scc.compute_verdict("cli", self.results(CLI_IDS, S09="not_run"))

        self.assertEqual(verdict, "INCOMPLETE")
        self.assertTrue(any(reason.startswith("S09") for reason in reasons))

    def test_a_missing_or_unknown_or_duplicate_scenario_is_never_a_pass(self):
        short = self.results(CLI_IDS)[:-1]
        self.assertNotEqual(scc.compute_verdict("cli", short)[0], "PASS")
        self.assertNotEqual(scc.compute_verdict("cli", self.results(CLI_IDS) + self.results(["S01"]))[0], "PASS")
        self.assertNotEqual(scc.compute_verdict("cli", self.results(CLI_IDS, S02="maybe"))[0], "PASS")
        self.assertNotEqual(scc.compute_verdict("pyz", self.results(CLI_IDS))[0], "PASS")
        self.assertNotEqual(scc.compute_verdict("cli", [])[0], "PASS")

    def test_the_scenario_id_lists_are_the_stable_ones(self):
        self.assertEqual(list(scc.CLI_SCENARIOS), CLI_IDS)
        self.assertEqual(list(scc.PATH_A_SCENARIOS), PATH_A_IDS)


class SourceDisciplineTest(unittest.TestCase):
    BANNED_MODULES = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "xmlrpc", "ctypes", "asyncio", "multiprocessing"}

    def setUp(self):
        self.text = support.read_bytes(support.SCRIPT_PATH).decode("utf-8")
        self.tree = ast.parse(self.text)

    def imported(self):
        names = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.add((node.module or "").split(".")[0])
        return names

    def test_only_the_standard_library_is_imported_and_no_network_module(self):
        names = self.imported()

        self.assertTrue(names)
        self.assertEqual(sorted(name for name in names if name not in sys.stdlib_module_names), [])
        self.assertEqual(sorted(names & self.BANNED_MODULES), [])

    def test_it_does_not_import_the_tools_it_must_only_call_as_commands_or_the_package(self):
        names = self.imported()

        for forbidden in ("release_bundle", "lifecycle_gate", "hermes_second_brain", "sb_installer", "quality_gate"):
            with self.subTest(module=forbidden):
                self.assertNotIn(forbidden, names)

    def test_no_shell_no_system_call_no_eval(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.keyword) and node.arg == "shell":
                self.fail("a shell keyword argument")
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os" and node.attr in ("system", "popen", "popen2", "spawnl", "spawnlp"):
                self.fail("a shell-capable call: %s" % node.attr)
            if isinstance(node, ast.Name) and node.id in ("eval", "exec", "compile"):
                self.fail("dynamic code: %s" % node.id)

    def test_the_inline_script_flag_is_built_not_spelled(self):
        self.assertEqual(scc.INLINE_FLAG, "-" + "c")

    def test_every_subprocess_wait_has_a_timeout(self):
        subprocess_calls = [node for node in ast.walk(self.tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                            and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"]
        names = sorted(node.func.attr for node in subprocess_calls)
        waits = [node for node in ast.walk(self.tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and node.func.attr in ("communicate", "wait")]

        self.assertEqual(names, ["Popen"], "the only way to start a child is the one Popen in run_child")
        self.assertTrue(waits)
        for node in waits:
            with self.subTest(line=node.lineno):
                self.assertIn("timeout", [item.arg for item in node.keywords])

    def test_it_never_names_a_real_user_location(self):
        for fragment in ("~/.hermes", "/home/", "/srv/", "HERMES_HOME", ".hermes"):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.text)


_real_runs = {}


def real_tree_run(drop_capabilities):
    """One real harness run per process and capability setting against the shim of this tree (cached; read-only afterwards)."""
    if drop_capabilities not in _real_runs:
        scratch = support.scratch_dir()
        bundle = support.make_bundle(os.path.join(scratch, "bundle"))
        shim = support.write_shim(os.path.join(scratch, "bin"))
        reports = os.path.join(scratch, "reports")
        os.mkdir(reports)
        bundle_before = scc.snapshot(bundle)
        shim_before = scc.snapshot(os.path.dirname(shim))
        done, report, path = support.run_harness(["--cli", shim, "--bundle", bundle, "--label", "sandbox only"], reports, drop_capabilities)
        _real_runs[drop_capabilities] = {
            "scratch": scratch, "bundle": bundle, "shim": shim, "done": done, "report": report, "path": path,
            "bundle_unchanged": scc.diff_snapshots(bundle_before, scc.snapshot(bundle)) == [],
            "shim_unchanged": scc.diff_snapshots(shim_before, scc.snapshot(os.path.dirname(shim))) == [],
            "tmp_left": os.listdir(os.path.join(reports, "tmp")),
        }
    return _real_runs[drop_capabilities]


class RealTreeRunTest(unittest.TestCase):
    """The harness against this source tree through a shim (sandbox only)."""

    @classmethod
    def setUpClass(cls):
        cls.outcome = real_tree_run(False)
        cls.report = cls.outcome["report"]

    def test_the_run_wrote_a_report_and_exited_pass_or_incomplete_only(self):
        self.assertIsNotNone(self.report, self.outcome["done"].stderr)
        self.assertIn(self.outcome["done"].returncode, (0, 3), self.outcome["done"].stderr)

    def test_every_scenario_except_the_read_only_one_passes(self):
        for item in self.report["scenarios"]:
            if item["id"] != "S09":
                with self.subTest(scenario=item["id"]):
                    self.assertEqual(item["status"], "pass", item["detail"])

    def test_the_read_only_scenario_passes_or_says_why_it_did_not_run_and_the_verdict_follows(self):
        item = [entry for entry in self.report["scenarios"] if entry["id"] == "S09"][0]

        self.assertIn(item["status"], ("pass", "not_run"))
        if item["status"] == "not_run":
            self.assertIn("not enforced", item["detail"])
            self.assertEqual((self.report["verdict"], self.outcome["done"].returncode), ("INCOMPLETE", 3))
        else:
            self.assertEqual((self.report["verdict"], self.outcome["done"].returncode), ("PASS", 0))

    def test_the_scenarios_are_the_ten_stable_ids_in_order(self):
        self.assertEqual([item["id"] for item in self.report["scenarios"]], CLI_IDS)

    def test_the_bundle_and_the_shim_were_not_written(self):
        self.assertTrue(self.outcome["bundle_unchanged"])
        self.assertTrue(self.outcome["shim_unchanged"])

    def test_the_temporary_world_is_gone_after_the_run(self):
        self.assertEqual(self.outcome["tmp_left"], [])

    def test_no_bytecode_was_written_by_the_run(self):
        for directory, _, files in os.walk(self.outcome["scratch"]):
            self.assertEqual([name for name in files if name.endswith(".pyc")], [])
            self.assertNotIn("__pycache__", directory)


class FullPassUnderDroppedCapabilitiesTest(unittest.TestCase):
    """With inheritable and ambient capabilities dropped the permission bits apply, so S09 is observed."""

    @classmethod
    def setUpClass(cls):
        if support.dropped_capabilities_prefix() is None:
            raise unittest.SkipTest("setpriv with capability dropping is not available: S09 cannot be observed here")
        cls.outcome = real_tree_run(True)

    def test_the_verdict_is_pass_with_exit_zero_and_every_scenario_passes(self):
        report = self.outcome["report"]

        self.assertIsNotNone(report, self.outcome["done"].stderr)
        self.assertEqual((report["verdict"], self.outcome["done"].returncode), ("PASS", 0), self.outcome["done"].stdout)
        self.assertEqual({item["id"]: item["status"] for item in report["scenarios"]}, {name: "pass" for name in CLI_IDS})
        self.assertEqual(report["verdict_reasons"], [])


class ReportShapeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outcome = real_tree_run(False)
        cls.report = cls.outcome["report"]
        with open(cls.outcome["path"], encoding="utf-8") as stream:
            cls.text = stream.read()

    def test_the_keys_and_their_order_are_fixed(self):
        self.assertEqual(tuple(self.report), EXPECTED_REPORT_KEYS)
        for item in self.report["scenarios"]:
            self.assertEqual(tuple(item), EXPECTED_SCENARIO_KEYS)
        self.assertEqual(tuple(scc.REPORT_KEYS), EXPECTED_REPORT_KEYS)

    def test_constant_fields(self):
        self.assertEqual(self.report["schema"], "sb-skill-command-check/1")
        self.assertEqual(self.report["support_claim"], "none")
        self.assertEqual((self.report["mode"], self.report["label"]), ("cli", "sandbox only"))
        self.assertEqual(self.report["cli_version"], "second-brain 0.1.0")
        self.assertEqual(self.report["bundle_version"], "0.1.0")

    def test_bundle_files_are_names_with_the_real_sha256_sorted(self):
        listed = self.report["bundle_files"]
        names = sorted(os.listdir(self.outcome["bundle"]))

        self.assertEqual([item["name"] for item in listed], names)
        for item in listed:
            with self.subTest(name=item["name"]):
                self.assertEqual(tuple(item), ("name", "sha256"))
                self.assertEqual(item["sha256"], support.sha256_bytes(support.read_bytes(os.path.join(self.outcome["bundle"], item["name"]))))

    def test_interpreter_and_platform_facts_are_named_without_paths(self):
        self.assertEqual(self.report["platform"], {"system": platform.system(), "machine": platform.machine()})
        harness = self.report["interpreter"]["harness"]
        self.assertEqual(harness, {"implementation": platform.python_implementation(), "version": platform.python_version()})
        self.assertIsNone(self.report["interpreter"]["path_a"])

    def test_the_report_names_no_absolute_path_user_or_host(self):
        for fragment in ("/home", "/srv", "/tmp", "/var", "/Users", "/usr", "/bin", self.outcome["scratch"], tempfile.gettempdir(), os.path.expanduser("~")):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.text)
        self.assertIsNone(re.search(r"""(^|[\s"'(=:,])/[A-Za-z0-9_.~-]""", self.text))
        node = platform.node()
        if len(node) >= 6:
            self.assertNotIn(node, self.text)

    def test_temp_locations_are_named_by_world_labels(self):
        details = " ".join(item["detail"] for item in self.report["scenarios"])

        self.assertIn("<world>/D1", details)

    def test_every_detail_is_one_short_line_and_the_limits_are_stated(self):
        for item in self.report["scenarios"]:
            with self.subTest(scenario=item["id"]):
                self.assertTrue(item["detail"])
                self.assertNotIn("\n", item["detail"])
                self.assertLessEqual(len(item["detail"]), 400)
        self.assertTrue(any("host skill loading" in limit for limit in self.report["limits"]))
        self.assertTrue(any("read" in limit and "no trace" in limit for limit in self.report["limits"]))

    def test_the_summary_on_stdout_names_every_scenario_the_verdict_and_the_report_digest(self):
        out = self.outcome["done"].stdout

        for name in CLI_IDS:
            with self.subTest(scenario=name):
                self.assertRegex(out, r"(?m)^%s " % name)
        self.assertIn("verdict: %s" % self.report["verdict"], out)
        self.assertIn("support_claim: none", out)
        self.assertIn("report sha256: %s" % hashlib.sha256(self.text.encode("utf-8")).hexdigest(), out)
        self.assertNotIn(self.outcome["scratch"], out)

    def test_without_json_out_the_report_follows_the_summary_on_stdout(self):
        scratch = support.scratch_dir()
        self.addCleanup(support.forget_scratch, scratch)
        bundle = support.make_bundle(os.path.join(scratch, "bundle"))
        shim = support.write_shim(os.path.join(scratch, "bin"))
        code, out, err = run_main(["--cli", shim, "--bundle", bundle, "--label", "no file"])
        marker = "\nreport (JSON):\n"

        self.assertIn(code, (0, 3), err)
        self.assertIn(marker, out)
        document = json.loads(out.split(marker, 1)[1])
        self.assertEqual(tuple(document), EXPECTED_REPORT_KEYS)
        self.assertIn("report sha256: %s" % hashlib.sha256(out.split(marker, 1)[1].encode("utf-8")).hexdigest(), out)


class MutationTest(unittest.TestCase):
    """A shim that misbehaves in one way must make the harness say FAIL and name the scenario that saw it."""

    # (mutant, scenarios that must fail, exact set expected or None)
    TABLE = (
        ("overwrite_foreign", {"S05"}, {"S05"}),
        ("list_dir_leaves_listing", {"S02", "S03", "S07"}, None),
        ("relative_ok", {"S06"}, {"S06"}),
        ("text_no_warning", {"S03"}, {"S03", "S04"}),
        ("leave_temp", {"S03", "S07"}, None),
        ("touch_on_unchanged", {"S04"}, {"S04"}),
        ("mode_0600", {"S03"}, {"S03"}),
        ("touch_canary", {"S07"}, {"S07"}),
        ("ignore_dry_run", {"S02"}, None),
        ("dry_run_writes_home", {"S02"}, {"S02"}),
        ("refusal_creates_dir", {"S06"}, {"S06"}),
        ("touch_foreign", {"S05"}, {"S05"}),
        ("dir_mode_700", {"S03"}, {"S03"}),
        ("text_warning_wrong", {"S03"}, {"S03", "S04"}),
        ("foreign_exit_one", {"S05"}, {"S05"}),
        ("leave_temp_on_error", {"S05"}, {"S05"}),
        ("wrong_bytes_json", {"S03", "S10"}, None),
        ("error_code_wrong", {"S06"}, {"S06"}),
        ("accept_config_dir", {"S06"}, {"S06"}),
        ("accept_state_dir", {"S06"}, {"S06"}),
        ("accept_install_root", {"S06"}, {"S06"}),
        ("usage_json", {"S08"}, {"S08"}),
        ("follow_symlink", {"S06"}, {"S06"}),
        ("needs_config", {"S10"}, {"S10"}),
        ("wrong_version", {"S01"}, {"S01"}),
    )

    def run_mutant(self, mutant, drop_capabilities=False):
        scratch = support.scratch_dir()
        self.addCleanup(support.forget_scratch, scratch)
        bundle = support.make_bundle(os.path.join(scratch, "bundle"))
        shim = support.write_shim(os.path.join(scratch, "bin"), mutant=mutant)
        reports = os.path.join(scratch, "reports")
        os.mkdir(reports)
        return support.run_harness(["--cli", shim, "--bundle", bundle, "--label", "sandbox only"], reports, drop_capabilities)

    def test_each_wrong_shim_gives_fail_naming_its_scenario(self):
        for mutant, must_fail, exact in self.TABLE:
            with self.subTest(mutant=mutant):
                done, report, _ = self.run_mutant(mutant)

                self.assertIsNotNone(report, done.stderr)
                self.assertEqual((report["verdict"], done.returncode), ("FAIL", 1), mutant)
                failed = set(support.failed_ids(report))
                self.assertLessEqual(must_fail, failed, "%s failed %s" % (mutant, sorted(failed)))
                if exact is not None:
                    self.assertEqual(failed, exact, mutant)
                for name in must_fail:
                    self.assertTrue(any(reason.startswith(name + ":") for reason in report["verdict_reasons"]), report["verdict_reasons"])

    def test_a_cli_that_prints_nothing_or_nonsense_passes_no_scenario_that_needs_an_observation(self):
        for mutant in ("silent_zero", "garbage"):
            with self.subTest(mutant=mutant):
                done, report, _ = self.run_mutant(mutant)

                self.assertEqual((report["verdict"], done.returncode), ("FAIL", 1))
                statuses = support.scenario_status(report)
                for name in CLI_IDS:
                    if name != "S09":
                        self.assertEqual(statuses[name], "fail", (mutant, name))
                self.assertNotEqual(statuses["S09"], "pass")

    def test_a_read_only_directory_answered_with_the_wrong_exit_code_fails_s09(self):
        if support.dropped_capabilities_prefix() is None:
            self.skipTest("setpriv with capability dropping is not available: S09 cannot be observed here")
        done, report, _ = self.run_mutant("readonly_exit_one", drop_capabilities=True)

        self.assertEqual(support.failed_ids(report), ["S09"])
        self.assertEqual(done.returncode, 1)

    def test_a_hanging_cli_is_a_fail_with_a_timeout_never_a_hang(self):
        scratch = support.scratch_dir()
        self.addCleanup(support.forget_scratch, scratch)
        bundle = support.make_bundle(os.path.join(scratch, "bundle"))
        hanging = os.path.join(scratch, "bin", "second-brain")
        os.makedirs(os.path.dirname(hanging))
        support.write_bytes(hanging, b"#!/bin/sh\nsleep 30\n", 0o755)
        started = time.monotonic()
        with mock.patch.object(scc, "CLI_TIMEOUT_SECONDS", 0.5):
            code, out, err = run_main(["--cli", hanging, "--bundle", bundle, "--json-out", os.path.join(scratch, "r.json")])

        self.assertEqual(code, 1, err)
        self.assertLess(time.monotonic() - started, 60)
        report = json.loads(support.read_bytes(os.path.join(scratch, "r.json")))
        self.assertIn("timed out", report["scenarios"][0]["detail"])
        self.assertEqual(support.scenario_status(report)["S01"], "fail")


class AgingAndLeakTest(ScratchCase):
    """Properties of the harness itself that no wrong shim can show: the files it compares are aged first, and a path never leaks."""

    def test_the_files_whose_mtime_is_compared_are_aged_before_the_call_that_must_not_touch_them(self):
        seen = []

        def recording(argv, env, cwd, timeout):
            world = os.path.dirname(env["HOME"])
            if "--skill-dir" in argv:
                directory = argv[argv.index("--skill-dir") + 1]
                names = (os.path.join(directory, "second-brain", "SKILL.md"), os.path.join(directory, "config.yaml"))
                stamps = [os.lstat(name).st_mtime_ns if os.path.exists(name) else None for name in names]
                seen.append((os.path.relpath(directory, world), "--dry-run" in argv, stamps))
            return scc.run_child(argv, env, cwd, timeout)

        code, out, err = run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", self.out_path], runner=recording)
        old = scc.OLD_TIME_NS
        first_dir = [item[2][0] for item in seen if item[0] == "D1"]
        text_dir = [item[2][0] for item in seen if item[0] == "D1t"]
        shaped = [item[2][1] for item in seen if item[0] == "D7"]

        self.assertIn(code, (0, 3), err)
        self.assertEqual(first_dir, [None, None, old, old])
        self.assertEqual(text_dir, [None, old])
        self.assertEqual(shaped, [old])

    def run_with_scenarios(self, scenarios):
        with mock.patch.object(scc, "run_checks", lambda settings, bundle, world, runner: (scenarios, "second-brain 0.1.0", None)):
            return run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", self.out_path], runner=MustNotRun())

    def test_a_report_file_that_appears_during_the_run_is_never_overwritten(self):
        clean = [scc.scenario("S01", "version", "pass", "exit 0")]

        def racing(settings, bundle, world, runner):
            support.write_bytes(self.out_path, b"someone else wrote this")
            return clean, "second-brain 0.1.0", None

        with mock.patch.object(scc, "run_checks", racing):
            code, out, err = run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", self.out_path], runner=MustNotRun())

        self.assertEqual(code, 2, err)
        self.assertEqual(support.read_bytes(self.out_path), b"someone else wrote this")

    def test_a_report_that_would_carry_a_path_is_refused_and_nothing_is_written(self):
        leaking = [scc.scenario("S01", "version", "pass", "see /var/lib/secret/place for details")]

        code, out, err = self.run_with_scenarios(leaking)

        self.assertEqual(code, 2)
        self.assertIn("absolute path", err)
        self.assertEqual(out, "")
        self.assertFalse(os.path.exists(self.out_path))

    def test_the_known_real_locations_are_replaced_by_labels_before_the_scan(self):
        place = [scc.scenario("S01", "version", "pass", "bundle at %s and cli %s" % (self.bundle, self.shim))]

        code, out, err = self.run_with_scenarios(place)
        text = support.read_bytes(self.out_path).decode("utf-8")

        self.assertEqual(code, 1, err)
        self.assertNotIn(self.bundle, text)
        self.assertNotIn(self.shim, text)
        self.assertIn("<bundle>", text)
        self.assertIn("<cli>", text)

    def test_help_exits_zero_and_names_the_modes_and_the_options(self):
        code, out, err = run_main(["--help"], runner=MustNotRun())

        self.assertEqual((code, err), (0, ""))
        for fragment in ("--cli", "--pyz", "--python", "--bundle", "--json-out", "--label"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, out)


class ExitCodeTest(ScratchCase):
    def test_incomplete_when_the_permission_bits_are_not_enforced_exit_three_and_the_reason(self):
        with mock.patch.object(scc, "permission_bits_enforced", lambda directory: False):
            code, out, err = run_main(["--cli", self.shim, "--bundle", self.bundle, "--json-out", self.out_path])
        report = json.loads(support.read_bytes(self.out_path))

        self.assertEqual(code, 3, err)
        self.assertEqual(report["verdict"], "INCOMPLETE")
        self.assertEqual(support.scenario_status(report)["S09"], "not_run")
        self.assertIn("root", [item for item in report["scenarios"] if item["id"] == "S09"][0]["detail"])
        self.assertEqual([name for name, status in support.scenario_status(report).items() if status != "pass"], ["S09"])

    def test_the_permission_probe_observes_a_real_attempt_and_leaves_nothing_behind(self):
        locked = os.path.join(self.scratch, "locked")
        os.mkdir(locked)
        os.chmod(locked, 0o555)
        try:
            os.close(os.open(os.path.join(locked, "probe"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            created = True
            os.unlink(os.path.join(locked, "probe"))
        except PermissionError:
            created = False
        try:
            enforced = scc.permission_bits_enforced(locked)
            left = os.listdir(locked)
        finally:
            os.chmod(locked, 0o755)

        self.assertEqual(enforced, not created)
        self.assertEqual(left, [])

    def test_fail_exit_one_pass_exit_zero_refused_exit_two_are_distinct_constants(self):
        self.assertEqual((scc.EXIT_PASS, scc.EXIT_FAIL, scc.EXIT_REFUSED, scc.EXIT_INCOMPLETE), (0, 1, 2, 3))


class PathACase(ScratchCase):
    """Path A (`--pyz`) with a FAKE installer: command construction, scenario logic and the INCOMPLETE rule only.

    Path A mode cannot run for real in this sandbox (CPython 3.11.18 is below the installer's 3.12 floor): the real run is NOT RUN here
    and is the job of the host card. Nothing below is evidence about the real installer.
    """

    def setUp(self):
        super().setUp()
        self.pyz = os.path.join(self.scratch, "second-brain-installer.pyz")
        support.write_bytes(self.pyz, b"synthetic zipapp\n")
        self.python = sys.executable

    def run_fake(self, **kwargs):
        fake = support.FakePathA(scc, self.shim, self.python, **kwargs)
        with mock.patch.object(scc, "permission_bits_enforced", lambda directory: False):
            code, out, err = run_main(["--pyz", self.pyz, "--python", self.python, "--bundle", self.bundle, "--json-out", self.out_path,
                                       "--label", "fake runner"], runner=fake)
        report = json.loads(support.read_bytes(self.out_path)) if os.path.isfile(self.out_path) else None
        return code, report, fake, out, err

    def world_of(self, fake):
        return os.path.dirname(fake.calls[0]["env"]["HOME"])


class PathAFaithfulFakeTest(unittest.TestCase):
    """One faithful-fake run shared by every test of this class (each run starts about twenty children)."""

    @classmethod
    def setUpClass(cls):
        scratch = support.scratch_dir()
        cls.scratch = scratch
        cls.bundle = support.make_bundle(os.path.join(scratch, "bundle"))
        cls.shim = support.write_shim(os.path.join(scratch, "bin"))
        cls.pyz = os.path.join(scratch, "second-brain-installer.pyz")
        support.write_bytes(cls.pyz, b"synthetic zipapp\n")
        cls.python = sys.executable
        cls.out_path = os.path.join(scratch, "report.json")
        cls.fake = support.FakePathA(scc, cls.shim, cls.python)
        with mock.patch.object(scc, "permission_bits_enforced", lambda directory: False):
            cls.code, cls.out, cls.err = run_main(["--pyz", cls.pyz, "--python", cls.python, "--bundle", cls.bundle, "--json-out", cls.out_path,
                                                   "--label", "fake runner"], runner=cls.fake)
        cls.report = json.loads(support.read_bytes(cls.out_path))
        cls.world = os.path.dirname(cls.fake.calls[0]["env"]["HOME"])
        cls.root = os.path.join(cls.world, "data", "second-brain")
        cls.cli = os.path.join(cls.root, "current", "venv", "bin", "second-brain")

    @classmethod
    def tearDownClass(cls):
        support.forget_scratch(cls.scratch)

    def test_every_scenario_passes_except_the_read_only_one_which_is_not_run(self):
        status = support.scenario_status(self.report)

        self.assertEqual(list(status), CLI_IDS + PATH_A_IDS)
        self.assertEqual(status.pop("S09"), "not_run")
        self.assertEqual(set(status.values()), {"pass"}, self.report["scenarios"])
        self.assertEqual((self.report["verdict"], self.code), ("INCOMPLETE", 3))
        self.assertEqual(self.report["mode"], "pyz")

    def test_a01_installs_with_exactly_the_documented_command(self):
        first = self.fake.installer_calls()[0]
        wheel = os.path.join(self.bundle, support.WHEEL_NAME)

        self.assertEqual(first, [self.python, self.pyz, "install", "--wheel", wheel, "--checksums", os.path.join(self.bundle, "SHA256SUMS"),
                                 "--skill-source", os.path.join(self.bundle, "SKILL.md"), "--skill-dir", os.path.join(self.world, "D2"), "--json"])

    def test_the_installer_runs_before_the_installed_cli_is_used(self):
        argv_list = [call["argv"] for call in self.fake.calls]
        first_cli = min(index for index, argv in enumerate(argv_list) if argv[0] == self.cli)
        first_install = min(index for index, argv in enumerate(argv_list) if argv[:3] == [self.python, self.pyz, "install"])

        self.assertLess(first_install, first_cli)

    def test_the_s_scenarios_run_the_installed_cli_not_a_path_given_elsewhere(self):
        used = {call["argv"][0] for call in self.fake.calls if call["argv"][0] not in (self.python,)}

        self.assertEqual(used, {self.cli})

    def test_a02_repeats_install_skill_into_d2_with_the_installed_cli(self):
        calls = [call["argv"] for call in self.fake.calls]

        self.assertIn([self.cli, "install-skill", "--skill-dir", os.path.join(self.world, "D2"), "--json"], calls)

    def test_a03_refuses_the_install_root_and_the_installed_venv_dir(self):
        calls = [call["argv"] for call in self.fake.calls]

        self.assertIn([self.cli, "install-skill", "--skill-dir", self.root, "--json"], calls)
        self.assertIn([self.cli, "install-skill", "--skill-dir", os.path.join(self.root, "current", "venv"), "--json"], calls)

    def test_a04_installs_into_d3_then_gives_the_same_dir_to_the_installer(self):
        calls = [call["argv"] for call in self.fake.calls]
        d3 = os.path.join(self.world, "D3")
        mine = calls.index([self.cli, "install-skill", "--skill-dir", d3, "--json"])
        theirs = [index for index, argv in enumerate(calls) if argv[:3] == [self.python, self.pyz, "install"] and argv[argv.index("--skill-dir") + 1] == d3]

        self.assertEqual(len(theirs), 1)
        self.assertLess(mine, theirs[0])

    def test_a05_runs_the_uninstall_of_the_installer_and_looks_at_d2_and_d3(self):
        calls = [call["argv"] for call in self.fake.calls]

        self.assertIn([self.python, self.pyz, "uninstall", "--json"], calls)
        self.assertEqual(calls[-1][:3], [self.python, self.pyz, "uninstall"])

    def test_every_child_has_the_allow_listed_environment_a_timeout_a_list_argv_and_a_cwd_in_the_world(self):
        allowed = WorldAndEnvironmentTest.ALLOWED_KEYS
        with_config = []
        for call in self.fake.calls:
            with self.subTest(argv=call["argv"][:3]):
                self.assertIsInstance(call["argv"], list)
                self.assertTrue(all(isinstance(item, str) for item in call["argv"]))
                self.assertGreater(call["timeout"], 0)
                self.assertTrue(call["cwd"] == self.world or call["cwd"].startswith(self.world + os.sep))
                self.assertLessEqual(set(call["env"]), allowed | {"SECOND_BRAIN_CONFIG"})
                self.assertTrue(call["env"]["PATH"].startswith(os.path.dirname(self.python) + ":"))
                self.assertTrue(call["env"]["HOME"].startswith(self.world + os.sep))
                if "SECOND_BRAIN_CONFIG" in call["env"]:
                    with_config.append(call)
        self.assertEqual(len(with_config), 1)
        self.assertEqual(with_config[0]["argv"][0], self.cli)
        self.assertTrue(with_config[0]["env"]["SECOND_BRAIN_CONFIG"].startswith(self.world + os.sep))

    def test_the_report_names_the_path_a_interpreter_and_no_path(self):
        text = json.dumps(self.report)

        self.assertEqual(self.report["interpreter"]["path_a"], {"implementation": "CPython", "version": "3.12.3"})
        self.assertNotIn(self.world, text)
        self.assertNotIn(self.pyz, text)
        self.assertNotIn(self.scratch, text)
        self.assertIsNone(re.search(r"""(^|[\s"'(=:,])/[A-Za-z0-9_.~-]""", text))

    def test_the_world_is_removed(self):
        self.assertFalse(os.path.exists(self.world))


class PathAIncompleteRuleTest(PathACase):
    def check_all_not_run(self, **kwargs):
        code, report, fake, out, err = self.run_fake(**kwargs)

        self.assertEqual((code, report["verdict"]), (3, "INCOMPLETE"), err)
        self.assertEqual(list(support.scenario_status(report)), CLI_IDS + PATH_A_IDS)
        self.assertEqual(set(support.scenario_status(report).values()), {"not_run"})
        self.assertEqual(fake.installer_calls(), [], "no installer command may run")
        self.assertEqual(len(fake.calls), 1, "only the interpreter probe may run")
        return report

    def test_an_interpreter_below_3_12_makes_the_whole_group_not_run_and_the_verdict_incomplete(self):
        report = self.check_all_not_run(version=(3, 11, 18))

        for item in report["scenarios"]:
            with self.subTest(scenario=item["id"]):
                self.assertIn("3.12", item["detail"])
        self.assertEqual(report["interpreter"]["path_a"], {"implementation": "CPython", "version": "3.11.18"})

    def test_a_python_that_is_not_cpython_makes_the_group_not_run(self):
        report = self.check_all_not_run(version=(3, 13, 1), implementation="PyPy")

        self.assertIn("CPython", report["scenarios"][0]["detail"])

    def test_an_interpreter_probe_that_cannot_be_read_makes_the_group_not_run(self):
        class Garbled(support.FakePathA):
            def __call__(self, argv, env, cwd, timeout):
                self.calls.append({"argv": list(argv), "env": dict(env), "cwd": cwd, "timeout": timeout})
                return scc.Completed(0, "who knows\n", "", False)

        fake = Garbled(scc, self.shim, self.python)
        code, out, err = run_main(["--pyz", self.pyz, "--python", self.python, "--bundle", self.bundle, "--json-out", self.out_path], runner=fake)
        report = json.loads(support.read_bytes(self.out_path))

        self.assertEqual((code, report["verdict"]), (3, "INCOMPLETE"))
        self.assertEqual(set(support.scenario_status(report).values()), {"not_run"})
        self.assertIsNone(report["interpreter"]["path_a"])

    def test_the_old_python_group_is_never_a_pass_even_if_the_rest_were_fine(self):
        code, report, fake, out, err = self.run_fake(version=(3, 11, 18))

        self.assertNotEqual(report["verdict"], "PASS")
        self.assertNotEqual(code, 0)


class PathAWrongInstallerTest(PathACase):
    def check(self, bug, must_fail, must_pass=()):
        code, report, fake, out, err = self.run_fake(bugs=(bug,))
        status = support.scenario_status(report)

        self.assertEqual((report["verdict"], code), ("FAIL", 1), report["verdict_reasons"])
        for name in must_fail:
            self.assertEqual(status[name], "fail", (bug, name, report["scenarios"]))
        for name in must_pass:
            self.assertEqual(status[name], "pass", (bug, name))
        return status

    def test_an_installer_that_replaces_a_foreign_file_fails_a04(self):
        self.check("overwrites_foreign", ["A04"], ["A01", "A02", "A03"])

    def test_an_uninstall_that_removes_the_foreign_file_fails_a05(self):
        self.check("uninstall_removes_foreign", ["A05"], ["A01", "A02", "A03", "A04"])

    def test_an_installer_that_refuses_with_another_code_fails_a04(self):
        self.check("wrong_refusal_code", ["A04"], ["A01", "A02", "A03", "A05"])

    def test_an_installer_that_writes_other_bytes_fails_a01_and_a02(self):
        self.check("skill_bytes_wrong", ["A01", "A02"])

    def test_an_installer_that_leaves_no_cli_fails_a01_and_everything_that_needs_the_cli_is_not_run(self):
        status = self.check("no_cli", ["A01"])

        for name in CLI_IDS + ["A02", "A03", "A04", "A05"]:
            with self.subTest(scenario=name):
                self.assertEqual(status[name], "not_run")


class FakeRunnerDisciplineTest(unittest.TestCase):
    def test_run_child_reports_a_timeout_and_never_raises(self):
        scratch = support.scratch_dir()
        self.addCleanup(support.forget_scratch, scratch)
        slow = os.path.join(scratch, "slow")
        support.write_bytes(slow, b"#!/bin/sh\nsleep 30\n", 0o755)
        started = time.monotonic()

        done = scc.run_child([slow], {"PATH": "/usr/bin:/bin"}, scratch, 0.5)

        self.assertTrue(done.timed_out)
        self.assertIsNone(done.returncode)
        self.assertLess(time.monotonic() - started, 20)

    def test_run_child_passes_the_environment_as_given_and_uses_no_shell(self):
        scratch = support.scratch_dir()
        self.addCleanup(support.forget_scratch, scratch)
        echo = os.path.join(scratch, "echo")
        support.write_bytes(echo, b"#!/bin/sh\necho \"$ONLY:${LEAK-unset}\"\necho \"$1\"\n", 0o755)

        with mock.patch.dict(os.environ, {"LEAK": "yes"}):
            done = scc.run_child([echo, "a b; c"], {"ONLY": "1", "PATH": "/usr/bin:/bin"}, scratch, 20)

        self.assertEqual((done.returncode, done.stdout, done.timed_out), (0, "1:unset\na b; c\n", False))

    def test_run_child_reports_a_missing_executable_as_a_failed_start(self):
        done = scc.run_child(["/nonexistent/program"], {}, "/", 5)

        self.assertIsNone(done.returncode)
        self.assertFalse(done.timed_out)
        self.assertTrue(done.start_error)


if __name__ == "__main__":
    unittest.main()
