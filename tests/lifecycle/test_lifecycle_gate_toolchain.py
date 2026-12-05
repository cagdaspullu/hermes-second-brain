"""A missing build toolchain is an environment fact: the gate says INCOMPLETE (not_run), never FAIL (P2 HOSTL-FIX2, D-TC-1).

Everything here is decided from synthetic probe facts and a fake command runner; the one real-process test starts a
pip-less venv of the running interpreter and nothing else.
"""

import io
import json
import os
import subprocess
import sys
import unittest
import venv
from importlib import metadata

from lifecycle.lifecycle_gate_fakes import FakeInstaller
from lifecycle.lifecycle_gate_support import FakeRun, REPO_ROOT, all_checks, facts, lg, new_dir, skip_if_nested
from lifecycle.test_lifecycle_gate_checks import BundleBodyTest, make_bundle, make_context

SETUPTOOLS_MISSING = "setuptools >=77 not available for this interpreter"
PIP_MISSING = "pip >=22.3 not available for this interpreter"


def environment(**changes):
    """The report's environment block of a CPython 3.12.3 host whose toolchain facts are changed by `changes`."""
    return lg.describe_environment(facts(**changes))


def a_failing_build(argv):
    return 1, "", "build exploded"


class ToolchainFactsTest(unittest.TestCase):
    def test_the_reason_text_is_the_documented_constant(self):
        self.assertEqual(lg.TOOLCHAIN_MISSING_REASON, SETUPTOOLS_MISSING)

    def test_the_two_new_facts_are_copied_into_the_environment_block(self):
        block = environment(setuptools="69.0.3", wheel="0.42.0")

        self.assertEqual((block["setuptools_version"], block["wheel_version"]), ("69.0.3", "0.42.0"))

    def test_absent_components_are_recorded_as_null(self):
        block = environment(setuptools=None, wheel=None)

        self.assertEqual((block["setuptools_version"], block["wheel_version"]), (None, None))

    def test_a_complete_toolchain_adds_no_problem(self):
        for setuptools, wheel in (("79.0.1", None), ("77.0", None), ("77.0.3", "0.46.3"), ("80.1", "0.1")):
            with self.subTest(setuptools=setuptools, wheel=wheel):
                block = environment(setuptools=setuptools, wheel=wheel)

                self.assertTrue(block["environment_ok"], block["environment_reason"])

    def test_a_missing_or_too_old_setuptools_is_a_problem_and_environment_ok_is_false(self):
        for setuptools in (None, "76.9.9", "69.0", "61.0", "60.9.3", "not-a-version"):
            with self.subTest(setuptools=setuptools):
                block = environment(setuptools=setuptools)

                self.assertFalse(block["environment_ok"])
                self.assertEqual(block["environment_reason"], SETUPTOOLS_MISSING)

    def test_setuptools_77_needs_no_wheel_distribution_and_an_older_one_is_a_problem_with_or_without_it(self):
        for setuptools, wheel, usable in (("77.0", None, True), ("77.0.3", None, True), ("76.1", None, False), ("76.1", "0.46.3", False),
                                          ("70.1", None, False), ("69.0", "0.42.0", False)):
            with self.subTest(setuptools=setuptools, wheel=wheel):
                block = environment(setuptools=setuptools, wheel=wheel)

                self.assertEqual(block["environment_ok"], usable)
                self.assertEqual(block["environment_reason"], "" if usable else SETUPTOOLS_MISSING)

    def test_the_minimum_is_77_and_the_old_wheel_rule_is_gone(self):
        self.assertEqual(lg.MINIMUM_SETUPTOOLS, (77, 0))
        self.assertFalse(hasattr(lg, "SETUPTOOLS_WITHOUT_WHEEL_FROM"))
        self.assertIn("setuptools >=77", lg.TOOLCHAIN_MISSING_REASON)
        self.assertNotIn("wheel", lg.TOOLCHAIN_MISSING_REASON)

    def test_a_missing_pip_is_its_own_reason_and_does_not_hide_a_missing_setuptools(self):
        block = environment(pip=None, setuptools=None)

        self.assertEqual(block["environment_reason"].split("; "), [PIP_MISSING, SETUPTOOLS_MISSING])

    def test_a_toolchain_hole_can_never_be_a_pass_even_when_the_flag_claims_environment_ok(self):
        claimed = dict(environment(setuptools=None), environment_ok=True, environment_reason="")

        verdict = lg.compute_verdict(all_checks(), claimed)

        self.assertEqual(verdict.verdict, "INCOMPLETE")
        self.assertEqual(verdict.reasons, (f"environment: {SETUPTOOLS_MISSING}",))


class ReportSchemaTest(unittest.TestCase):
    def test_the_report_schema_version_is_2_and_the_environment_block_names_the_new_keys(self):
        good = environment()
        report = lg.build_report(good, all_checks(), lg.compute_verdict(all_checks(), good), "2026-11-26T00:00:00Z", {"run_label": "x"})

        self.assertEqual((lg.REPORT_SCHEMA_VERSION, report["schema_version"]), (2, 2))
        self.assertEqual(
            list(report["environment"]),
            ["python_version", "python_implementation", "sqlite_version", "platform", "system", "machine", "os_name", "pip_version",
             "setuptools_version", "wheel_version", "fts5_available", "environment_ok", "environment_reason"],
        )

    def test_the_probe_reports_the_two_new_facts_of_the_interpreter_that_runs_it(self):
        probe = new_dir(self) / "probe.py"
        probe.write_text(lg.PROBE_SOURCE, encoding="utf-8")

        done = subprocess.run([sys.executable, "-I", "-B", str(probe)], capture_output=True, text=True, timeout=60, env={"PATH": os.environ.get("PATH", "")})

        reported = json.loads(done.stdout)
        self.assertEqual(done.returncode, 0, done.stderr)
        for key, distribution in (("pip_version", "pip"), ("setuptools_version", "setuptools"), ("wheel_version", "wheel")):
            with self.subTest(key=key):
                self.assertEqual(reported[key], installed_version(distribution))

    def test_the_check_env_reason_names_pip_setuptools_and_wheel_versions(self):
        context = make_context(self, environment=environment(setuptools="69.0.3", wheel=None))

        reason = lg.check_env(context).reason

        self.assertIn("pip 24.0, setuptools 69.0.3, wheel None", reason)


def installed_version(distribution):
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


class BundleToolchainTest(unittest.TestCase):
    GAPS = (
        ("no pip", {"pip": None}, "pip >=22.3"),
        ("pip older than 22.3", {"pip": "22.2.2"}, "pip >=22.3"),
        ("no setuptools", {"setuptools": None}, "setuptools >=77"),
        ("setuptools older than 77", {"setuptools": "76.1.0"}, "setuptools >=77"),
        ("setuptools 69.0 with wheel (the old floor)", {"setuptools": "69.0", "wheel": "0.42.0"}, "setuptools >=77"),
    )

    def build_check(self, build_answer=a_failing_build, **facts_changes):
        run = FakeRun(build_answer)
        context = make_context(self, environment=environment(**facts_changes), run=run)
        return lg.run_check(context, lg.CHECK_BUNDLE, lg.bundle_body, with_world=False), run, context

    def test_a_missing_component_is_not_run_and_no_build_command_is_started(self):
        for name, changes, named in self.GAPS:
            with self.subTest(gap=name):
                outcome, run, context = self.build_check(**changes)

                self.assertEqual(outcome.status, "not_run", outcome.reason)
                self.assertIn(named, outcome.reason)
                self.assertEqual(run.calls, [], "the decision comes from the recorded facts, not from a failed build")
                self.assertIsNone(context.bundle_dir)

    def test_the_verdict_of_a_toolchain_less_run_is_incomplete_and_names_both_reasons(self):
        outcome, _, context = self.build_check(setuptools=None)
        results = [outcome if check.id == lg.CHECK_BUNDLE else check for check in all_checks()]

        verdict = lg.compute_verdict(results, context.environment)

        self.assertEqual(verdict.verdict, "INCOMPLETE")
        self.assertTrue(any(reason.startswith("LG-BUNDLE: not run - ") for reason in verdict.reasons), verdict.reasons)
        self.assertIn(f"environment: {SETUPTOOLS_MISSING}", verdict.reasons)

    def test_a_complete_toolchain_whose_build_still_fails_is_a_fail_and_the_verdict_is_fail(self):
        for name, changes in (("current setuptools", {}), ("setuptools 77.0 without wheel", {"setuptools": "77.0", "wheel": None}),
                              ("setuptools 79.0.1 with wheel", {"setuptools": "79.0.1", "wheel": "0.46.3"})):
            with self.subTest(toolchain=name):
                outcome, run, context = self.build_check(**changes)

                self.assertEqual(outcome.status, "fail")
                self.assertIn("build exited 1", outcome.reason)
                self.assertEqual(len(run.calls), 1)
                results = [outcome if check.id == lg.CHECK_BUNDLE else check for check in all_checks()]
                self.assertEqual(lg.compute_verdict(results, context.environment).verdict, "FAIL")

    def test_a_host_with_an_older_setuptools_is_incomplete_never_fail(self):
        outcome, run, context = self.build_check(setuptools="76.1.0")
        results = [outcome if check.id == lg.CHECK_BUNDLE else check for check in all_checks()]

        verdict = lg.compute_verdict(results, context.environment)

        self.assertEqual(outcome.status, "not_run")
        self.assertIn("setuptools >=77", outcome.reason)
        self.assertEqual(run.calls, [])
        self.assertEqual(verdict.verdict, "INCOMPLETE")
        self.assertIn(f"environment: {SETUPTOOLS_MISSING}", verdict.reasons)

    def test_a_given_bundle_needs_no_build_so_a_missing_toolchain_does_not_stop_its_verification(self):
        run = FakeRun()
        run.answer = BundleBodyTest.answer()(run)
        given = make_bundle(new_dir(self) / "given")
        context = make_context(self, environment=environment(setuptools=None), run=run, bundle=given)

        outcome = lg.run_check(context, lg.CHECK_BUNDLE, lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "pass", outcome.reason)


class ForgedWheelToolchainTest(unittest.TestCase):
    def forge(self, build_answer=a_failing_build, **facts_changes):
        run = FakeRun(build_answer)
        context = make_context(self, environment=environment(**facts_changes), run=run, bundle=make_bundle(new_dir(self) / "b"))
        return lambda: lg.forged_wheel(lg.Session(context)), run

    def test_a_missing_component_is_unavailable_without_starting_a_build_and_is_remembered(self):
        for name, changes, named in BundleToolchainTest.GAPS:
            with self.subTest(gap=name):
                forge, run = self.forge(**changes)

                for _ in range(2):
                    with self.assertRaises(lg.Unavailable) as caught:
                        forge()

                self.assertIn(named, str(caught.exception))
                self.assertEqual(run.calls, [])

    def test_a_complete_toolchain_whose_build_fails_is_a_check_failure_not_a_softened_not_run(self):
        forge, run = self.forge()

        for _ in range(2):
            with self.assertRaises(lg.CheckFailure) as caught:
                forge()

        self.assertIn("pip exit 1", str(caught.exception))
        self.assertEqual(len(run.calls), 1, "a failed forge is remembered and not retried")

    def test_every_check_that_needs_the_forged_wheel_is_not_run_on_a_toolchain_less_interpreter(self):
        for check_id, check in ((lg.CHECK_DRYRUN, lg.check_dryrun), (lg.CHECK_NOCLOBBER, lg.check_noclobber), (lg.CHECK_UPGRADE, lg.check_upgrade),
                                (lg.CHECK_INTERRUPT, lg.check_interrupt), (lg.CHECK_ROLLBACK, lg.check_rollback)):
            with self.subTest(check=check_id):
                fake = FakeInstaller(self, environment=environment(setuptools=None))
                del fake.context.cache["forged"]

                outcome = check(fake.context)

                self.assertEqual(outcome.status, "not_run", outcome.reason)
                self.assertIn("setuptools >=77", outcome.reason)


class InstallerChecksWithoutPipTest(unittest.TestCase):
    """The installer itself refuses an interpreter without pip (pip_missing); that is a host fact, so the checks stop as not_run."""

    CHECKS = (
        (lg.CHECK_FRESH, lg.check_fresh), (lg.CHECK_IDEMPOTENT, lg.check_idempotent), (lg.CHECK_DRYRUN, lg.check_dryrun),
        (lg.CHECK_NOCLOBBER, lg.check_noclobber), (lg.CHECK_UPGRADE, lg.check_upgrade), (lg.CHECK_INTERRUPT, lg.check_interrupt),
        (lg.CHECK_ROLLBACK, lg.check_rollback), (lg.CHECK_UNINSTALL, lg.check_uninstall),
    )

    def test_a_given_bundle_on_an_interpreter_without_pip_never_starts_the_installer_and_never_fails(self):
        for check_id, check in self.CHECKS:
            with self.subTest(check=check_id):
                fake = FakeInstaller(self, environment=environment(pip=None))

                outcome = check(fake.context)

                self.assertEqual(outcome.status, "not_run", outcome.reason)
                self.assertIn("pip >=22.3", outcome.reason)
                self.assertEqual(fake.run.calls, [])

    def test_with_pip_present_the_installer_is_started_as_before(self):
        fake = FakeInstaller(self, environment=environment(setuptools=None))

        outcome = lg.check_fresh(fake.context)

        self.assertNotEqual(outcome.status, "not_run", outcome.reason)
        self.assertTrue(fake.run.calls)


@skip_if_nested
class PiplessInterpreterTest(unittest.TestCase):
    """The sandbox stand-in of a toolchain-less host: a venv without pip (and so without setuptools) of the running interpreter."""

    def test_the_real_gate_on_a_pipless_venv_says_not_run_and_exit_3_never_fail(self):
        home = new_dir(self)
        venv.EnvBuilder(with_pip=False).create(home / "v")
        interpreter = home / "v" / "bin" / "python"
        run = lg.subprocess_runner
        checks = tuple((check_id, check) for check_id, check in lg.CHECKS if check_id in (lg.CHECK_ENV, lg.CHECK_BUNDLE))
        out, tmp = home / "out", home / "tmp"
        tmp.mkdir()

        code = lg.main(["--out", str(out), "--interpreter", str(interpreter)], environ={"PATH": os.environ.get("PATH", ""), "TMPDIR": str(tmp)},
                       run=run, checks=checks, stdout=io.StringIO(), stderr=io.StringIO())

        report = json.loads((out / "lifecycle_gate_report.json").read_text(encoding="utf-8"))
        statuses = {check["id"]: check["status"] for check in report["checks"]}
        self.assertEqual(statuses[lg.CHECK_BUNDLE], "not_run")
        self.assertNotIn("fail", statuses.values())
        self.assertEqual((code, report["verdict"]), (3, "INCOMPLETE"))
        self.assertEqual((report["environment"]["pip_version"], report["environment"]["setuptools_version"], report["environment"]["wheel_version"]), (None, None, None))
        self.assertIn(SETUPTOOLS_MISSING, report["environment"]["environment_reason"])


LIFECYCLE_DIR = REPO_ROOT / "tests" / "lifecycle"
SKIP_SOURCES = ("require_toolchain", "real_bundle", "build_wheel", "release_bundle_support", "installer_integration", "ChildCase")
NOT_THESE = {"test_lifecycle_gate_toolchain.py", "test_toolchain_support.py", "test_lifecycle_gate_docs.py"}


def modules_that_can_skip_for_the_toolchain():
    names = []
    for path in sorted(LIFECYCLE_DIR.glob("test_*.py")):
        if path.name not in NOT_THESE and any(source in path.read_text(encoding="utf-8") for source in SKIP_SOURCES):
            names.append(f"lifecycle.{path.stem}")
    return names


@skip_if_nested
class ToolchainLessSkipListTest(unittest.TestCase):
    """LG-UNIT checks the skips it lists against the unittest footer. A skip the line parser cannot read (a skip raised inside a
    subTest prints a parameter suffix) would turn a missing toolchain into a FAIL of LG-UNIT, so none may exist."""

    def test_every_skip_of_a_toolchain_less_interpreter_is_listed_by_the_gate_parser(self):
        home = new_dir(self)
        venv.EnvBuilder(with_pip=False).create(home / "v")
        modules = modules_that_can_skip_for_the_toolchain()
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join((str(REPO_ROOT / "src"), str(REPO_ROOT / "tests")))}

        done = subprocess.run([str(home / "v" / "bin" / "python"), "-B", "-W", "error", "-m", "unittest", "-v", *modules], cwd=REPO_ROOT, env=env,
                              capture_output=True, text=True, timeout=900)

        summary = lg.parse_unittest_output(done.stderr)
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        self.assertGreater(lg.footer_skip_count(done.stderr), 100, "the toolchain-less run must really skip the tests that need the toolchain")
        self.assertEqual(len(summary.skips), lg.footer_skip_count(done.stderr))


if __name__ == "__main__":
    unittest.main()
