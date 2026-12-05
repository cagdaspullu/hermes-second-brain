"""Real runs of scripts/lifecycle_gate.py (real bundle build, venvs, pip and installer processes).

Evidence label: on the CPython 3.11 sandbox every installer check must come out `sandbox_relaxed` and the verdict INCOMPLETE; on
CPython >=3.12 the same checks run through the production .pyz entry and may be `pass`. LG-UNIT is replaced by a stub here (the
real check runs this whole suite, so it would run the suite inside itself). These tests are skipped when started by the gate's own
LG-UNIT run, which is the nested case.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from lifecycle.lifecycle_gate_support import REPO_ROOT, lg, new_dir, read_json, skip_if_nested
from lifecycle.toolchain_support import require_toolchain

CANARY = "LG_E2E_CANARY_SECRET"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "golden"
INSTALLER_CHECKS = ("LG-FRESH", "LG-IDEMPOTENT", "LG-DRYRUN", "LG-NOCLOBBER", "LG-UPGRADE", "LG-INTERRUPT", "LG-ROLLBACK", "LG-UNINSTALL")


def stub_unit(context):
    return lg.CheckResult("LG-UNIT", "not_run", "the whole suite is not started from inside itself (the test replaces this check)")


def checks_without_the_real_suite():
    return tuple((check_id, stub_unit if check_id == "LG-UNIT" else check) for check_id, check in lg.CHECKS)


class RecordingRun:
    """The real command runner, remembering the environment of every child."""

    def __init__(self):
        self.envs = []
        self.argvs = []

    def __call__(self, argv, *, cwd, env, timeout):
        self.envs.append(dict(env))
        self.argvs.append(list(argv))
        return lg.subprocess_runner(argv, cwd=cwd, env=env, timeout=timeout)


def run_gate(testcase, *argv, checks=None, run=None, environ=None):
    out = new_dir(testcase) / "out"
    tmp = new_dir(testcase) / "tmp"
    tmp.mkdir()
    stdout, stderr = io.StringIO(), io.StringIO()
    environment = {"PATH": os.environ.get("PATH", ""), "TMPDIR": str(tmp), CANARY: "s3cret"} if environ is None else environ
    code = lg.main(["--out", str(out), *argv], environ=environment, run=run or lg.subprocess_runner,
                   checks=lg.CHECKS if checks is None else checks, stdout=stdout, stderr=stderr)
    return code, out, tmp, stdout.getvalue(), stderr.getvalue()


@skip_if_nested
class SandboxEndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_toolchain()
        cls.recorder = RecordingRun()
        base = new_dir_for_class()
        cls.tmp = base / "tmp"
        cls.tmp.mkdir()
        cls.out = base / "out"
        before = (lg.snapshot_tree(FIXTURE), lg.repo_snapshot(REPO_ROOT))
        stdout, stderr = io.StringIO(), io.StringIO()
        cls.code = lg.main(
            ["--out", str(cls.out)], environ={"PATH": os.environ.get("PATH", ""), "TMPDIR": str(cls.tmp), CANARY: "s3cret"},
            run=cls.recorder, checks=checks_without_the_real_suite(), stdout=stdout, stderr=stderr,
        )
        cls.stdout, cls.stderr = stdout.getvalue(), stderr.getvalue()
        cls.after = (lg.snapshot_tree(FIXTURE), lg.repo_snapshot(REPO_ROOT))
        cls.before = before
        cls.report = read_json(cls.out / "lifecycle_gate_report.json")
        cls.checks = {check["id"]: check for check in cls.report["checks"]}
        cls.production = lg.uses_production_entry(cls.report["environment"])

    def test_the_verdict_is_incomplete_with_exit_3_because_the_suite_was_not_run_here_and_on_old_python_the_environment(self):
        self.assertEqual(self.code, 3, self.stderr)
        self.assertEqual(self.report["verdict"], "INCOMPLETE")
        reasons = "\n".join(self.report["verdict_reasons"])
        self.assertIn("LG-UNIT: not run", reasons)
        if not self.production:
            self.assertIn("environment: not CPython >=3.12 evidence", reasons)
            self.assertIn("sandbox-relaxed", reasons)

    def test_every_installer_check_is_sandbox_relaxed_on_old_python_and_a_real_pass_on_a_production_interpreter(self):
        expected = "pass" if self.production else "sandbox_relaxed"
        for check_id in INSTALLER_CHECKS:
            with self.subTest(check=check_id):
                self.assertEqual(self.checks[check_id]["status"], expected, self.checks[check_id]["reason"])
                self.assertEqual(self.checks[check_id]["evidence"]["relaxed_composition_used"], not self.production)

    def test_the_other_checks_have_the_documented_statuses(self):
        self.assertEqual(self.checks["LG-ENV"]["status"], "pass")
        self.assertEqual(self.checks["LG-BUNDLE"]["status"], "pass", self.checks["LG-BUNDLE"]["reason"])
        self.assertEqual(self.checks["LG-P1FROZEN"]["status"], "pass", self.checks["LG-P1FROZEN"]["reason"])
        self.assertEqual(self.checks["LG-IMMUTABLE"]["status"], "pass", self.checks["LG-IMMUTABLE"]["reason"])
        self.assertEqual(self.checks["LG-UNIT"]["status"], "not_run")
        self.assertEqual(self.checks["LG-ENV"]["evidence"]["environment"]["environment_ok"], self.production)

    def test_nothing_is_a_fabricated_pass_on_an_interpreter_that_cannot_run_the_production_entry(self):
        if self.production:
            self.skipTest("this interpreter runs the production entry; the sandbox label does not apply")
        passes = {check_id for check_id, check in self.checks.items() if check["status"] == "pass"}
        self.assertEqual(passes, {"LG-ENV", "LG-BUNDLE", "LG-P1FROZEN", "LG-IMMUTABLE"})

    def test_the_old_python_production_entry_refusal_is_recorded_as_observed(self):
        if self.production:
            self.skipTest("this interpreter is accepted by the production entry")
        steps = {step["step"]: step for step in self.checks["LG-FRESH"]["evidence"]["steps"]}
        self.assertEqual(steps["production_entry_observed"]["exit_code"], 3)
        self.assertIn("requires CPython 3.12 or newer", steps["production_entry_observed"]["stderr"])

    def test_the_fresh_check_says_installation_only_and_proves_cited_search_through_the_installed_cli(self):
        fresh = self.checks["LG-FRESH"]

        self.assertIn("host skill loading is NOT proven", fresh["reason"])
        self.assertEqual(fresh["evidence"]["not_proven"], "installation only - host skill loading is NOT proven")
        index = {step["step"]: step for step in fresh["evidence"]["steps"]}["index_and_search"]
        self.assertGreater(index["cited_hits"], 0)
        self.assertGreater(index["notes"], 0)

    def test_the_interrupt_check_recorded_the_three_hard_kills_and_the_observed_debris_points(self):
        evidence = self.checks["LG-INTERRUPT"]["evidence"]

        self.assertEqual(set(evidence["states_after_recover"]), {"after_journal", "after_current", "after_manifest"})
        self.assertTrue(all(state in ("previous", "new") for state in evidence["states_after_recover"].values()))
        observed = [step["step"] for step in evidence["steps"] if "observed" in step["step"]]
        self.assertEqual(len(observed), 3)
        self.assertIn("no power-loss claim", evidence["claim"])

    def test_the_report_has_the_documented_schema_and_a_constant_support_claim(self):
        self.assertEqual(self.report["schema_version"], 2)
        self.assertEqual(self.report["support_claim"], "none")
        self.assertEqual([check["id"] for check in self.report["checks"]], list(lg.CHECK_IDS))
        self.assertEqual(self.report["run"]["support_claim"], "none")
        self.assertEqual(self.report["environment"]["python_implementation"], "CPython")
        self.assertEqual(set(self.report["bundle_sha256"]), {"hermes_second_brain-0.1.0-py3-none-any.whl", "hermes_second_brain-0.1.0.tar.gz", "second-brain-installer.pyz", "SKILL.md", "SHA256SUMS", "PROVENANCE.json"})
        self.assertTrue(set(self.report["run"]["run_label"].split("-")) >= {"cpython"})

    def test_only_the_two_report_files_are_written_to_out_and_the_temporary_tree_is_gone(self):
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), ["lifecycle_gate_report.json", "lifecycle_gate_report.md"])
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertIn("lifecycle gate verdict: INCOMPLETE", self.stdout)
        self.assertIn("Verdict: INCOMPLETE", (self.out / "lifecycle_gate_report.md").read_text(encoding="utf-8"))

    def test_the_repository_and_the_fixture_are_byte_identical_afterwards_and_no_pycache_exists(self):
        self.assertEqual(self.before[0], self.after[0])
        self.assertEqual(self.before[1], self.after[1])
        self.assertEqual([p for p in REPO_ROOT.rglob("__pycache__")], [])

    def test_no_child_process_saw_the_canary_or_a_real_home_and_each_had_a_timeout_free_env_inside_the_temp_tree(self):
        self.assertGreater(len(self.recorder.envs), 50)
        for env in self.recorder.envs:
            self.assertNotIn(CANARY, env)
            self.assertNotIn("PIP_INDEX_URL", env)
            self.assertTrue(env["HOME"].startswith(str(self.tmp)), env["HOME"])
            self.assertTrue(env["TMPDIR"].startswith(str(self.tmp)), env["TMPDIR"])
            self.assertEqual(env["SECOND_BRAIN_LG_ACTIVE"], "1")
            for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
                if key in env:
                    self.assertTrue(env[key].startswith(str(self.tmp)), (key, env[key]))

    def test_the_report_never_contains_the_canary_or_the_machine_paths_of_the_temp_tree(self):
        text = (self.out / "lifecycle_gate_report.json").read_text(encoding="utf-8")

        self.assertNotIn(CANARY, text)
        self.assertNotIn("s3cret", text)
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn(str(REPO_ROOT), text)


def new_dir_for_class():
    import tempfile

    holder = tempfile.TemporaryDirectory()
    SandboxEndToEndTest.addClassCleanup(holder.cleanup)
    return Path(os.path.realpath(holder.name))


@skip_if_nested
class FailingCheckTest(unittest.TestCase):
    def test_a_tampered_given_bundle_is_a_failure_with_exit_1_and_the_bundle_is_not_changed(self):
        bundle = new_dir(self) / "bundle"
        require_toolchain()
        built = subprocess.run([sys.executable, "-B", str(REPO_ROOT / "scripts" / "release_bundle.py"), "build", "--out", str(bundle), "--source-date-epoch", "1700000000"],
                               capture_output=True, text=True, timeout=600, env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(built.returncode, 0, f"the bundle build failed although the toolchain is complete: {built.stderr[-200:]}")
        wheel = next(bundle.glob("*.whl"))
        data = bytearray(wheel.read_bytes())
        data[len(data) // 3] ^= 0x01
        wheel.write_bytes(bytes(data))
        before = lg.snapshot_tree(bundle)
        checks = tuple(item for item in lg.CHECKS if item[0] in ("LG-ENV", "LG-BUNDLE", "LG-IMMUTABLE"))

        code, out, tmp, stdout, _ = run_gate(self, "--bundle", str(bundle), checks=checks)

        report = read_json(out / "lifecycle_gate_report.json")
        statuses = {check["id"]: check["status"] for check in report["checks"]}
        self.assertEqual(code, 1, stdout)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(statuses["LG-BUNDLE"], "fail")
        self.assertIn("verify exited 1", {c["id"]: c for c in report["checks"]}["LG-BUNDLE"]["reason"])
        self.assertEqual(statuses["LG-IMMUTABLE"], "pass", "the given bundle was not modified by the run")
        self.assertEqual(lg.snapshot_tree(bundle), before)
        self.assertEqual(list(tmp.iterdir()), [])

    def test_an_injected_failing_check_is_fail_with_exit_1_even_if_all_others_pass(self):
        def failing(context):
            return lg.CheckResult("LG-FRESH", "fail", "injected failure", ("some command",))

        checks = (("LG-ENV", lg.check_env), ("LG-FRESH", failing))

        code, out, _, stdout, _ = run_gate(self, checks=checks)

        report = read_json(out / "lifecycle_gate_report.json")
        self.assertEqual(code, 1)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["verdict_reasons"], ["LG-FRESH: failed - injected failure"])
        self.assertIn("lifecycle gate verdict: FAIL", stdout)

    def test_a_check_that_raises_is_a_failure_of_that_check_not_a_crash_of_the_harness(self):
        def crash(context):
            raise RuntimeError("boom")

        code, out, _, _, stderr = run_gate(self, checks=(("LG-ENV", lg.check_env), ("LG-UNIT", crash)))

        statuses = {check["id"]: check for check in read_json(out / "lifecycle_gate_report.json")["checks"]}
        self.assertEqual(code, 1, stderr)
        self.assertIn("harness error: RuntimeError: boom", statuses["LG-UNIT"]["reason"])

    def test_with_no_checks_at_all_the_verdict_is_incomplete_never_pass(self):
        code, out, _, _, _ = run_gate(self, checks=())

        report = read_json(out / "lifecycle_gate_report.json")
        self.assertEqual((code, report["verdict"]), (3, "INCOMPLETE"))
        self.assertTrue(all(check["status"] == "not_run" for check in report["checks"]))


@skip_if_nested
class TemporaryTreeTest(unittest.TestCase):
    def test_the_temporary_tree_is_removed_by_default(self):
        code, out, tmp, _, _ = run_gate(self, checks=(("LG-ENV", lg.check_env),))

        self.assertEqual(code, 3)
        self.assertEqual(list(tmp.iterdir()), [])

    def test_keep_temp_keeps_the_tree_and_says_where(self):
        code, out, tmp, _, stderr = run_gate(self, "--keep-temp", checks=(("LG-ENV", lg.check_env),))

        kept = list(tmp.iterdir())
        self.assertEqual(len(kept), 1)
        self.assertTrue(kept[0].name.startswith("lg-"))
        self.assertTrue((kept[0] / "probe.py").is_file())
        self.assertIn("temporary tree kept", stderr)
        shutil.rmtree(kept[0])

    def test_the_interpreter_option_runs_the_probe_under_that_interpreter_and_records_the_row(self):
        recorder = RecordingRun()

        code, out, _, _, stderr = run_gate(self, "--interpreter", sys.executable, checks=(("LG-ENV", lg.check_env),), run=recorder)

        report = read_json(out / "lifecycle_gate_report.json")
        self.assertEqual(code, 3, stderr)
        self.assertTrue(report["run"]["interpreter_option_used"])
        self.assertEqual(recorder.argvs[0][0], os.path.abspath(sys.executable))
        self.assertNotIn(sys.executable, json.dumps(report), "the interpreter path is not recorded")
        self.assertEqual(report["environment"]["python_version"], ".".join(str(p) for p in sys.version_info[:3]))


if __name__ == "__main__":
    unittest.main()
