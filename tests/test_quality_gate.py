"""The quality-gate harness (scripts/quality_gate.py): verdict logic, parsing, refusals and a fast smoke run.

The harness is an outer-layer tool, not part of the wheel, so it is loaded by file path. These tests use injected
runners only: they never start `unittest discover` on the real tests directory (the harness would recurse into
itself) and they never run the real harness.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = PROJECT_ROOT / "scripts" / "quality_gate.py"


def load_harness():
    spec = importlib.util.spec_from_file_location("quality_gate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["quality_gate"] = module
    spec.loader.exec_module(module)
    return module


qg = load_harness()

GOOD_ENVIRONMENT = qg.describe_environment((3, 14, 9), "CPython", "3.53.1", "Linux-x86_64", True)
OLD_ENVIRONMENT = qg.describe_environment((3, 11, 18), "CPython", "3.46.1", "Linux-x86_64", True)


def result(check_id, status, reason=""):
    return qg.CheckResult(check_id, status, reason, command="", detail={}, duration_seconds=0.0)


def all_checks(status="pass", **overrides):
    return [result(check_id, overrides.get(check_id, status)) for check_id in qg.CHECK_IDS]


class DescribeEnvironmentTest(unittest.TestCase):
    def test_cpython_312_or_later_with_fts5_is_acceptable_evidence(self):
        for version in ((3, 12, 0), (3, 14, 9), (4, 0, 0)):
            with self.subTest(version=version):
                environment = qg.describe_environment(version, "CPython", "3.53.1", "Linux", True)

                self.assertTrue(environment["environment_ok"])
                self.assertEqual(environment["environment_reason"], "")

    def test_python_before_312_is_not_evidence(self):
        for version in ((3, 11, 18), (3, 9, 0), (2, 7, 18)):
            with self.subTest(version=version):
                environment = qg.describe_environment(version, "CPython", "3.46.1", "Linux", True)

                self.assertFalse(environment["environment_ok"])
                self.assertEqual(environment["environment_reason"], "not CPython >=3.12 evidence")

    def test_another_implementation_is_not_evidence_even_on_a_new_version(self):
        environment = qg.describe_environment((3, 12, 0), "PyPy", "3.46.1", "Linux", True)

        self.assertFalse(environment["environment_ok"])
        self.assertEqual(environment["environment_reason"], "not CPython >=3.12 evidence")

    def test_the_facts_are_recorded_as_given(self):
        environment = qg.describe_environment((3, 11, 18), "CPython", "3.46.1", "Linux-6.8", False)

        self.assertEqual(environment["python_version"], "3.11.18")
        self.assertEqual(environment["python_implementation"], "CPython")
        self.assertEqual(environment["sqlite_version"], "3.46.1")
        self.assertEqual(environment["platform"], "Linux-6.8")
        self.assertIs(environment["fts5_available"], False)


class ComputeVerdictTest(unittest.TestCase):
    def verdict(self, results, environment=GOOD_ENVIRONMENT):
        return qg.compute_verdict(results, environment).verdict

    def test_every_required_check_passing_on_cpython_312_is_pass(self):
        outcome = qg.compute_verdict(all_checks(), GOOD_ENVIRONMENT)

        self.assertEqual((outcome.verdict, outcome.reasons), ("PASS", ()))

    def test_python_311_can_never_be_pass_even_when_every_check_passed(self):
        outcome = qg.compute_verdict(all_checks(), OLD_ENVIRONMENT)

        self.assertEqual(outcome.verdict, "INCOMPLETE")
        self.assertIn("environment: not CPython >=3.12 evidence", outcome.reasons)

    def test_an_environment_that_claims_ok_but_records_an_old_python_is_not_pass(self):
        forged = dict(OLD_ENVIRONMENT, environment_ok=True, environment_reason="")

        self.assertEqual(self.verdict(all_checks(), forged), "INCOMPLETE")

    def test_an_environment_without_the_ok_flag_is_not_pass(self):
        for flag in (None, "yes", 1):
            with self.subTest(flag=flag):
                self.assertEqual(self.verdict(all_checks(), dict(GOOD_ENVIRONMENT, environment_ok=flag)), "INCOMPLETE")

    def test_each_single_failure_is_fail_whatever_else_happened(self):
        for check_id in qg.CHECK_IDS:
            for environment in (GOOD_ENVIRONMENT, OLD_ENVIRONMENT):
                with self.subTest(check=check_id, python=environment["python_version"]):
                    outcome = qg.compute_verdict(all_checks(**{check_id: "fail"}), environment)

                    self.assertEqual(outcome.verdict, "FAIL")
                    self.assertTrue(any(check_id in reason for reason in outcome.reasons))

    def test_each_single_skip_is_incomplete_and_names_the_check(self):
        for check_id in qg.CHECK_IDS:
            with self.subTest(check=check_id):
                outcome = qg.compute_verdict(all_checks(**{check_id: "skip"}), GOOD_ENVIRONMENT)

                self.assertEqual(outcome.verdict, "INCOMPLETE")
                self.assertTrue(any(check_id in reason for reason in outcome.reasons))

    def test_a_failure_beats_a_skip(self):
        results = all_checks(**{"QG-SECURITY": "skip", "QG-UNIT": "fail"})

        self.assertEqual(self.verdict(results), "FAIL")

    def test_a_required_check_that_was_not_run_is_incomplete_never_pass(self):
        for missing in qg.CHECK_IDS:
            with self.subTest(missing=missing):
                results = [r for r in all_checks() if r.id != missing]

                outcome = qg.compute_verdict(results, GOOD_ENVIRONMENT)

                self.assertEqual(outcome.verdict, "INCOMPLETE")
                self.assertTrue(any(missing in reason and "not run" in reason for reason in outcome.reasons))

    def test_no_results_at_all_is_incomplete(self):
        self.assertEqual(self.verdict([]), "INCOMPLETE")

    def test_an_unknown_extra_check_that_fails_still_fails_the_gate(self):
        results = all_checks() + [result("QG-EXTRA", "fail")]

        self.assertEqual(self.verdict(results), "FAIL")

    def test_an_unknown_extra_check_that_passes_cannot_replace_a_required_one(self):
        results = [r for r in all_checks() if r.id != "QG-UNIT"] + [result("QG-EXTRA", "pass")]

        self.assertEqual(self.verdict(results), "INCOMPLETE")

    def test_an_invalid_status_is_refused_not_guessed(self):
        for status in ("passed", "PASS", "", None, True):
            with self.subTest(status=status):
                with self.assertRaises(ValueError):
                    qg.compute_verdict(all_checks(**{"QG-UNIT": status}), GOOD_ENVIRONMENT)

    def test_a_duplicate_check_id_is_refused(self):
        with self.assertRaises(ValueError):
            qg.compute_verdict(all_checks() + [result("QG-UNIT", "pass")], GOOD_ENVIRONMENT)

    def test_a_check_failing_environment_with_no_fts5_cannot_pass(self):
        environment = qg.describe_environment((3, 14, 9), "CPython", "3.53.1", "Linux", False)

        self.assertEqual(self.verdict(all_checks(), environment), "INCOMPLETE")

    def test_the_sandbox_shape_is_incomplete_and_lists_both_reasons(self):
        results = all_checks(**{"QG-SECURITY": "skip"})

        outcome = qg.compute_verdict(results, OLD_ENVIRONMENT)

        self.assertEqual(outcome.verdict, "INCOMPLETE")
        self.assertEqual(len(outcome.reasons), 2)



# --- unittest output parsing and the three subprocess subsets ---------------------------------------------------

import os
import tempfile

OS_MODULE = "security.test_os_read_only_boundary"
SKIP_REASON = "host operator must provide a real read-only mount (see docs/SECURITY_TESTING.md)"
PASSING_RUN = """\
test_a (security.test_a.A.test_a) ... ok
test_b (security.test_a.A.test_b) ... ok
test_c (security.test_c.C.test_c)
Docstring line of the third test ... ok

----------------------------------------------------------------------
Ran 3 tests in 0.010s

OK
"""


def os_denial_lines(status):
    names = ("test_statvfs", "test_denies", "test_unchanged")
    suffix = {"skipped": f"skipped '{SKIP_REASON}'", "ok": "ok"}[status]
    return "".join(f"{n} ({OS_MODULE}.HostReadOnlyMountTest.{n}) ... {suffix}\n" for n in names)


def run_text(lines, summary_tail):
    count = sum(1 for line in lines.splitlines() if " ... " in line)
    return lines + f"\n{'-' * 70}\nRan {count} tests in 0.5s\n\n{summary_tail}\n"


class ParseUnittestOutputTest(unittest.TestCase):
    def test_a_clean_run_gives_the_count_the_result_and_each_test_outcome(self):
        summary = qg.parse_unittest_output(PASSING_RUN)

        self.assertEqual((summary.tests_run, summary.result), (3, "ok"))
        self.assertEqual(
            [outcome.status for outcome in summary.outcomes], ["ok", "ok", "ok"]
        )
        self.assertEqual(summary.outcomes[2].test_id, "security.test_c.C.test_c")

    def test_a_skip_is_listed_with_its_exact_reason(self):
        text = run_text("test_x (m.K.test_x) ... skipped 'needs a thing (see docs)'\n", "OK (skipped=1)")

        summary = qg.parse_unittest_output(text)

        self.assertEqual(summary.result, "ok")
        self.assertEqual(summary.skips, (qg.TestOutcome("m.K.test_x", "skipped", "needs a thing (see docs)"),))

    def test_failures_and_errors_make_the_result_failed(self):
        text = run_text("test_x (m.K.test_x) ... FAIL\ntest_y (m.K.test_y) ... ERROR\n", "FAILED (failures=1, errors=1)")

        summary = qg.parse_unittest_output(text)

        self.assertEqual((summary.result, summary.tests_run), ("failed", 2))
        self.assertEqual([o.status for o in summary.outcomes], ["FAIL", "ERROR"])

    def test_output_without_a_summary_is_unknown_not_ok(self):
        summary = qg.parse_unittest_output("Traceback (most recent call last):\nImportError: boom\n")

        self.assertEqual((summary.tests_run, summary.result), (None, "unknown"))

    def test_zero_tests_is_reported_as_zero(self):
        summary = qg.parse_unittest_output("\n" + "-" * 70 + "\nRan 0 tests in 0.000s\n\nNO TESTS RAN\n")

        self.assertEqual(summary.tests_run, 0)


class FakeRunner:
    """Records every call and answers from a function of (argv, env); never starts a process."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def __call__(self, argv, *, cwd, env, timeout):
        self.calls.append((list(argv), cwd, dict(env), timeout))
        returncode, stdout, stderr = self.answer(list(argv), env)
        return qg.CommandResult(list(argv), returncode, stdout, stderr, 0.25)


def context_with(runner, **overrides):
    temporary = tempfile.TemporaryDirectory()
    work = Path(os.path.realpath(temporary.name))
    values = dict(
        repo=PROJECT_ROOT, fixture=PROJECT_ROOT / "tests" / "fixtures" / "golden", work_dir=work, run=runner,
        python="/usr/bin/pythonX", python_version=(3, 14, 9),
    )
    values.update(overrides)
    return qg.GateContext(**values), temporary


class SubsetCheckTestCase(unittest.TestCase):
    def run_check(self, check, stderr, returncode=0):
        runner = FakeRunner(lambda argv, env: (returncode, "", stderr))
        context, temporary = context_with(runner)
        self.addCleanup(temporary.cleanup)
        outcome = check(context)
        return outcome, runner


class UnitCheckTest(SubsetCheckTestCase):
    def test_it_runs_the_documented_discover_command_with_the_hardened_environment(self):
        outcome, runner = self.run_check(qg.check_unit, PASSING_RUN)

        argv, cwd, env, timeout = runner.calls[0]
        self.assertEqual(argv, ["/usr/bin/pythonX", "-B", "-W", "error", "-m", "unittest", "discover", "-s", "tests", "-t", "tests", "-v"])
        self.assertEqual(cwd, PROJECT_ROOT)
        self.assertEqual(env["PYTHONPATH"], str(PROJECT_ROOT / "src"))
        self.assertEqual((env["PYTHONDONTWRITEBYTECODE"], env["SECOND_BRAIN_QG_ACTIVE"]), ("1", "1"))
        self.assertGreater(timeout, 0)
        self.assertEqual(outcome.id, "QG-UNIT")

    def test_a_tokenizer_test_among_the_results_is_recorded_as_passed(self):
        text = run_text(
            "test_fold (test_sqlite_tokenizer_equivalence.TokenizerTest.test_fold) ... ok\n"
            "test_other (test_other.T.test_other) ... ok\n", "OK",
        )

        outcome, _ = self.run_check(qg.check_unit, text)

        self.assertEqual(outcome.status, "pass")
        self.assertEqual(outcome.detail["tokenizer_fixture_test"], {"found": 1, "passed": 1, "status": "pass"})

    def test_a_run_without_the_tokenizer_test_is_a_failure(self):
        outcome, _ = self.run_check(qg.check_unit, PASSING_RUN)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("tokenizer", outcome.reason)

    def test_skips_do_not_change_the_status_but_are_listed_with_their_reasons(self):
        text = run_text(
            "test_fold (test_sqlite_tokenizer_equivalence.T.test_fold) ... ok\n"
            "test_y (m.K.test_y) ... skipped 'process bypasses file permission bits (root or CAP_DAC_OVERRIDE)'\n"
            "test_z (m.K.test_z) ... skipped 'other reason'\n", "OK (skipped=2)",
        )

        outcome, _ = self.run_check(qg.check_unit, text)

        self.assertEqual(outcome.status, "pass")
        self.assertEqual(
            outcome.detail["skipped"],
            [
                {"test": "m.K.test_y", "reason": "process bypasses file permission bits (root or CAP_DAC_OVERRIDE)", "informational": True},
                {"test": "m.K.test_z", "reason": "other reason", "informational": False},
            ],
        )

    def test_a_nonzero_exit_is_a_failure_even_when_the_text_says_ok(self):
        outcome, _ = self.run_check(qg.check_unit, PASSING_RUN, returncode=1)

        self.assertEqual(outcome.status, "fail")

    def test_zero_discovered_tests_is_a_failure_never_a_pass(self):
        text = "\n" + "-" * 70 + "\nRan 0 tests in 0.000s\n\nNO TESTS RAN\n"

        outcome, _ = self.run_check(qg.check_unit, text)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("0 tests", outcome.reason)

    def test_failures_in_the_output_are_a_failure_even_with_exit_zero(self):
        text = run_text("test_x (m.K.test_x) ... FAIL\n", "FAILED (failures=1)")

        outcome, _ = self.run_check(qg.check_unit, text, returncode=0)

        self.assertEqual(outcome.status, "fail")

    def test_an_unparseable_run_is_a_failure(self):
        outcome, _ = self.run_check(qg.check_unit, "Traceback: boom\n", returncode=0)

        self.assertEqual(outcome.status, "fail")

    def test_a_timeout_is_a_failure(self):
        runner = lambda argv, *, cwd, env, timeout: qg.CommandResult(list(argv), None, "", "", 9.0, timed_out=True)
        context, temporary = context_with(runner)
        self.addCleanup(temporary.cleanup)

        outcome = qg.check_unit(context)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("timed out", outcome.reason)


class AdapterCheckTest(SubsetCheckTestCase):
    def test_it_runs_discover_on_the_adapters_directory(self):
        outcome, runner = self.run_check(qg.check_adapter, PASSING_RUN)

        self.assertEqual(runner.calls[0][0][-5:], ["-s", "tests/adapters", "-t", "tests", "-v"])
        self.assertEqual((outcome.id, outcome.status), ("QG-ADAPTER", "pass"))

    def test_it_says_that_pass_means_in_repo_conformance_only(self):
        outcome, _ = self.run_check(qg.check_adapter, PASSING_RUN)

        self.assertIn("in-repo conformance only", outcome.detail["scope_note"])


class SecurityCheckTest(SubsetCheckTestCase):
    def test_it_runs_discover_on_the_security_directory(self):
        outcome, runner = self.run_check(qg.check_security, run_text(os_denial_lines("ok"), "OK"))

        self.assertEqual(runner.calls[0][0][-5:], ["-s", "tests/security", "-t", "tests", "-v"])

    def test_the_skipped_os_denial_module_makes_the_check_a_skip_never_a_pass(self):
        text = run_text(PASSING_RUN.split("\n\n---")[0] + "\n" + os_denial_lines("skipped"), "OK (skipped=3)")

        outcome, _ = self.run_check(qg.check_security, text)

        self.assertEqual(outcome.status, "skip")
        self.assertEqual(outcome.reason, "needs real read-only mount")
        self.assertEqual(len(outcome.detail["skipped"]), 3)

    def test_the_os_denial_module_passing_makes_the_check_a_pass(self):
        text = run_text(PASSING_RUN.split("\n\n---")[0] + "\n" + os_denial_lines("ok"), "OK")

        outcome, _ = self.run_check(qg.check_security, text)

        self.assertEqual(outcome.status, "pass")
        self.assertEqual(outcome.detail["os_denial"], "ran")

    def test_the_skip_is_identified_by_test_id_not_by_counting_skips(self):
        other_skips = "".join(f"t{i} (m.K.t{i}) ... skipped 'x'\n" for i in range(5))
        text = run_text(other_skips + os_denial_lines("ok"), "OK (skipped=5)")

        outcome, _ = self.run_check(qg.check_security, text)

        self.assertEqual(outcome.status, "pass")

    def test_a_run_that_never_discovered_the_os_denial_tests_fails(self):
        outcome, _ = self.run_check(qg.check_security, PASSING_RUN)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("HostReadOnlyMountTest", outcome.reason)

    def test_a_failure_in_the_run_beats_the_skip(self):
        text = run_text(os_denial_lines("skipped") + "test_x (m.K.test_x) ... FAIL\n", "FAILED (failures=1, skipped=3)")

        outcome, _ = self.run_check(qg.check_security, text, returncode=1)

        self.assertEqual(outcome.status, "fail")

    def test_the_variable_is_passed_through_to_the_child_when_the_operator_set_it(self):
        runner = FakeRunner(lambda argv, env: (0, "", run_text(os_denial_lines("ok"), "OK")))
        context, temporary = context_with(runner, base_environment={"SECOND_BRAIN_TEST_RO_SOURCE": "/ro-fixture", "PATH": "/bin"})
        self.addCleanup(temporary.cleanup)

        qg.check_security(context)

        self.assertEqual(runner.calls[0][2]["SECOND_BRAIN_TEST_RO_SOURCE"], "/ro-fixture")


class ChildEnvironmentTest(unittest.TestCase):
    def test_inherited_python_and_harness_variables_are_replaced(self):
        base = {"PATH": "/bin", "PYTHONPATH": "/elsewhere", "PYTHONHOME": "/h", "SECOND_BRAIN_CONFIG": "/real.toml", "HOME": "/home/x"}

        env = qg.child_environment(PROJECT_ROOT, base)

        self.assertEqual(env["PYTHONPATH"], str(PROJECT_ROOT / "src"))
        self.assertNotIn("PYTHONHOME", env)
        self.assertNotIn("SECOND_BRAIN_CONFIG", env)
        self.assertEqual((env["PATH"], env["HOME"]), ("/bin", "/home/x"))
        self.assertEqual(env["SECOND_BRAIN_QG_ACTIVE"], "1")


# --- environment check, report, refusals -------------------------------------------------------------------

import json

GOLDEN = PROJECT_ROOT / "tests" / "fixtures" / "golden"


class EnvironmentCheckTest(unittest.TestCase):
    def test_the_collected_environment_describes_the_running_interpreter(self):
        environment = qg.collect_environment()

        self.assertEqual(environment["python_version"], ".".join(str(p) for p in sys.version_info[:3]))
        self.assertEqual(environment["environment_ok"], sys.version_info >= (3, 12) and environment["fts5_available"])
        self.assertIsInstance(environment["fts5_available"], bool)

    def test_a_working_fts5_interpreter_passes_even_when_it_is_not_evidence(self):
        context, temporary = context_with(None, environment=OLD_ENVIRONMENT)
        self.addCleanup(temporary.cleanup)

        outcome = qg.check_env(context)

        self.assertEqual((outcome.id, outcome.status), ("QG-ENV", "pass"))
        self.assertIn("not CPython >=3.12 evidence", outcome.reason)
        self.assertEqual(outcome.detail["environment"], OLD_ENVIRONMENT)

    def test_an_interpreter_without_fts5_fails(self):
        environment = qg.describe_environment((3, 14, 9), "CPython", "3.53.1", "Linux", False)
        context, temporary = context_with(None, environment=environment)
        self.addCleanup(temporary.cleanup)

        outcome = qg.check_env(context)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("FTS5", outcome.reason)


def sample_results():
    skipped_detail = {"skipped": [{"test": "security.t.K.t1", "reason": SKIP_REASON, "informational": False}]}
    results = all_checks()
    results[CHECK_INDEX["QG-SECURITY"]] = qg.CheckResult("QG-SECURITY", "skip", "needs real read-only mount", "cmd", skipped_detail, 1.5)
    return results


CHECK_INDEX = {check_id: position for position, check_id in enumerate(qg.CHECK_IDS)}


class ReportTest(unittest.TestCase):
    def report(self, results=None, environment=OLD_ENVIRONMENT):
        results = sample_results() if results is None else results
        return qg.build_report(environment, results, qg.compute_verdict(results, environment), "2026-11-22T12:00:00Z")

    def test_the_document_has_the_schema_version_first_and_the_verdict(self):
        report = self.report()

        self.assertEqual(next(iter(report)), "schema_version")
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["verdict"], "INCOMPLETE")
        self.assertEqual(report["generated_utc"], "2026-11-22T12:00:00Z")

    def test_every_required_check_is_listed_in_stable_order_with_its_fields(self):
        report = self.report()

        self.assertEqual([check["id"] for check in report["checks"]], list(qg.CHECK_IDS))
        for check in report["checks"]:
            self.assertEqual(
                sorted(check), ["command", "detail", "duration_seconds", "id", "reason", "status", "title"]
            )

    def test_a_check_that_did_not_run_is_listed_as_not_run(self):
        results = [r for r in sample_results() if r.id != "QG-UNIT"]

        report = self.report(results)

        unit = next(check for check in report["checks"] if check["id"] == "QG-UNIT")
        self.assertEqual(unit["status"], "not_run")

    def test_the_reasons_and_the_environment_are_in_the_document(self):
        report = self.report()

        self.assertEqual(
            report["verdict_reasons"],
            ["QG-SECURITY: skipped - needs real read-only mount", "environment: not CPython >=3.12 evidence"],
        )
        self.assertEqual(report["environment"], OLD_ENVIRONMENT)

    def test_what_the_harness_cannot_check_is_stated_plainly(self):
        statements = " ".join(self.report()["not_checked_by_harness"])

        for phrase in ("does not certify platform support", "independent review", "Hermes host handshake", "git diff --check"):
            self.assertIn(phrase, statements)

    def test_the_platform_statement_does_not_say_a_host_was_not_run(self):
        for platform_text in ("Linux-x86_64", "macOS-15.5-arm64-arm-64bit-Mach-O"):
            with self.subTest(platform=platform_text):
                report = self.report(environment=dict(OLD_ENVIRONMENT, platform=platform_text))
                statements = " ".join(report["not_checked_by_harness"])
                markdown = qg.render_markdown(report)

                self.assertEqual(report["environment"]["platform"], platform_text)
                self.assertIn(f"- platform: {platform_text}", markdown)
                self.assertIn("does not certify platform support", statements)
                for stale in ("NOT RUN", "no runner", "macOS arm64: NOT RUN"):
                    self.assertNotIn(stale, statements)
                    self.assertNotIn(stale, markdown)

    def test_the_document_is_plain_json(self):
        text = json.dumps(self.report(), ensure_ascii=False)

        self.assertEqual(json.loads(text)["verdict"], "INCOMPLETE")

    def test_the_markdown_names_the_verdict_why_and_every_skipped_test(self):
        report = self.report()

        text = qg.render_markdown(report)

        self.assertIn("Verdict: INCOMPLETE", text)
        self.assertIn("QG-SECURITY: skipped - needs real read-only mount", text)
        self.assertIn("security.t.K.t1", text)
        self.assertIn(SKIP_REASON, text)
        self.assertIn("does not certify platform support", text)
        for check_id in qg.CHECK_IDS:
            self.assertIn(check_id, text)

    def test_the_markdown_never_says_pass_for_an_incomplete_run(self):
        text = qg.render_markdown(self.report())

        self.assertNotIn("Verdict: PASS", text)

    def test_only_the_two_report_files_are_written_to_the_output_directory(self):
        with tempfile.TemporaryDirectory() as out:
            qg.write_reports(Path(out), self.report())

            self.assertEqual(sorted(os.listdir(out)), ["quality_gate_report.json", "quality_gate_report.md"])
            written = json.loads(Path(out, "quality_gate_report.json").read_text(encoding="utf-8"))
            self.assertEqual(written["verdict"], "INCOMPLETE")


def make_fixture(base, name="fx", marker=True, notes=True, queries=True):
    root = Path(base, name)
    root.mkdir()
    if notes:
        Path(root, "notes").mkdir()
    if queries:
        Path(root, "golden_queries.json").write_text('{"queries": []}', encoding="utf-8")
    if marker:
        Path(root, "SYNTHETIC_FIXTURE").write_text("synthetic\n", encoding="utf-8")
    return root


class ValidatePathsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(os.path.realpath(temporary.name))

    def validate(self, out, fixture):
        return qg.validate_paths(PROJECT_ROOT, Path(out), Path(fixture))

    def test_the_default_golden_fixture_and_a_temporary_output_directory_are_accepted(self):
        out, fixture = self.validate(self.base / "report", GOLDEN)

        self.assertEqual((out, fixture), (self.base / "report", GOLDEN))

    def test_the_golden_fixture_carries_the_synthetic_marker(self):
        self.assertTrue((GOLDEN / "SYNTHETIC_FIXTURE").is_file())

    def test_an_output_directory_inside_the_repository_is_refused(self):
        for inside in (PROJECT_ROOT, PROJECT_ROOT / "docs", PROJECT_ROOT / "tests" / "newdir", GOLDEN / "report"):
            with self.subTest(out=str(inside)):
                with self.assertRaises(qg.Refusal) as caught:
                    self.validate(inside, GOLDEN)
                self.assertIn("--out", str(caught.exception))

    def test_an_output_directory_that_is_a_symlink_into_the_repository_is_refused(self):
        link = self.base / "link"
        link.symlink_to(PROJECT_ROOT / "docs")

        with self.assertRaises(qg.Refusal):
            self.validate(link, GOLDEN)

    def test_an_output_directory_inside_the_fixture_is_refused(self):
        fixture = make_fixture(self.base)

        with self.assertRaises(qg.Refusal):
            self.validate(fixture / "notes" / "report", fixture)

    def test_an_output_path_that_is_a_regular_file_is_refused(self):
        existing = self.base / "afile"
        existing.write_text("x", encoding="utf-8")

        with self.assertRaises(qg.Refusal):
            self.validate(existing, GOLDEN)

    def test_a_fixture_without_the_marker_is_refused(self):
        fixture = make_fixture(self.base, marker=False)

        with self.assertRaises(qg.Refusal) as caught:
            self.validate(self.base / "out", fixture)

        self.assertIn("SYNTHETIC_FIXTURE", str(caught.exception))

    def test_a_marker_that_is_a_symlink_or_a_directory_does_not_count(self):
        fixture = make_fixture(self.base, marker=False)
        Path(fixture, "SYNTHETIC_FIXTURE").symlink_to(GOLDEN / "SYNTHETIC_FIXTURE")
        other = make_fixture(self.base, name="fy", marker=False)
        Path(other, "SYNTHETIC_FIXTURE").mkdir()

        for refused in (fixture, other):
            with self.subTest(fixture=refused.name):
                with self.assertRaises(qg.Refusal):
                    self.validate(self.base / "out", refused)

    def test_a_marked_fixture_outside_the_repository_is_accepted(self):
        fixture = make_fixture(self.base)

        out, accepted = self.validate(self.base / "out", fixture)

        self.assertEqual(accepted, fixture)

    def test_a_marked_directory_without_notes_or_queries_is_refused(self):
        for options in ({"notes": False}, {"queries": False}):
            with self.subTest(options=options):
                fixture = make_fixture(self.base, name="fz" + str(len(options)) + str(sorted(options)), **options)

                with self.assertRaises(qg.Refusal):
                    self.validate(self.base / "out", fixture)

    def test_a_missing_fixture_directory_is_refused(self):
        with self.assertRaises(qg.Refusal):
            self.validate(self.base / "out", self.base / "nope")


# --- product-driven checks, run through an in-process CLI (no subprocess) ---------------------------------

import contextlib
import io
import shutil
import sqlite3

sys.path.insert(0, str(PROJECT_ROOT / "tests"))

from hermes_second_brain.cli import main as product_main  # noqa: E402


class InProcessProduct:
    """Answers the module entry point by calling the real CLI in this process; hooks may perturb it."""

    def __init__(self, before=None, after=None):
        self.before = before
        self.after = after
        self.calls = []

    def __call__(self, argv, *, cwd, env, timeout):
        args = argv[argv.index("hermes_second_brain") + 1:]
        self.calls.append(args)
        if self.before:
            early = self.before(args, self)
            if early is not None:
                return qg.CommandResult(list(argv), *early, 0.0)
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = product_main(args, environment=dict(env))
        result = qg.CommandResult(list(argv), code, stdout.getvalue(), stderr.getvalue(), 0.0)
        return self.after(args, result, self) if self.after else result

    def count(self, command):
        return sum(1 for args in self.calls if args[0] == command)


class ProductCheckTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(os.path.realpath(temporary.name))
        self.fixture = self.base / "golden-copy"
        shutil.copytree(GOLDEN, self.fixture)
        self.work = self.base / "work"
        self.work.mkdir()

    def context(self, product):
        context = qg.GateContext(
            repo=PROJECT_ROOT, fixture=self.fixture, work_dir=self.work, run=product, base_environment={"PATH": os.environ.get("PATH", "")},
            environment=OLD_ENVIRONMENT,
        )
        context.fixture_snapshot_before = qg.snapshot_tree(self.fixture)
        return context

    def run_check(self, check, product=None):
        product = product or InProcessProduct()
        return check(self.context(product)), product


def with_changed_results(change):
    def after(args, result, product):
        if args[0] != "search" or result.returncode != 0:
            return result
        document = json.loads(result.stdout)
        for hit in document["results"]:
            change(hit)
        return qg.CommandResult(result.argv, 0, json.dumps(document, ensure_ascii=False, indent=2) + "\n", result.stderr, 0.0)

    return after


def empty_search_answer(args, product):
    if args[0] == "search":
        return 0, json.dumps({"schema_version": 1, "query": "q", "backend": "sqlite-fts5", "results": []}) + "\n", ""
    return None


class RebuildCheckTest(ProductCheckTestCase):
    def test_an_unchanged_tree_rebuilds_to_equal_dumps_and_byte_equal_golden_answers(self):
        outcome, product = self.run_check(qg.check_rebuild)

        self.assertEqual((outcome.id, outcome.status), ("QG-REBUILD", "pass"), outcome.reason)
        self.assertEqual(product.count("index"), 3)
        self.assertGreaterEqual(outcome.detail["golden_queries"], 10)
        self.assertGreater(outcome.detail["hits"], 0)
        self.assertEqual(len(outcome.detail["golden_output_sha256"]), 64)

    def test_the_command_text_names_the_module_entry_point(self):
        outcome, _ = self.run_check(qg.check_rebuild)

        self.assertIn("-m hermes_second_brain", outcome.command)

    def test_a_search_answer_that_differs_between_rebuilds_fails_naming_the_query(self):
        counter = {"n": 0}

        def after(args, result, product):
            if args[0] != "search":
                return result
            counter["n"] += 1
            if counter["n"] > 25:  # only answers after the first build (about 20 golden queries) change
                return qg.CommandResult(result.argv, result.returncode, result.stdout + " ", result.stderr, 0.0)
            return result

        outcome, _ = self.run_check(qg.check_rebuild, InProcessProduct(after=after))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("byte-equal", outcome.reason)

    def test_an_index_that_differs_after_a_second_build_fails(self):
        def after(args, result, product):
            if args[0] == "index" and product.count("index") == 2:
                index = Path(args[args.index("--config") + 1]).parent / "state" / "index" / "index.sqlite3"
                with contextlib.closing(sqlite3.connect(str(index))) as connection:
                    connection.execute("UPDATE chunks SET text = text || ' drift' WHERE seq = 1")
                    connection.commit()
            return result

        outcome, _ = self.run_check(qg.check_rebuild, InProcessProduct(after=after))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("logical dump", outcome.reason)

    def test_a_command_that_exits_nonzero_fails_with_its_exit_status(self):
        def before(args, product):
            return (8, "", "") if args[0] == "index" else None

        outcome, _ = self.run_check(qg.check_rebuild, InProcessProduct(before=before))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("exit 8", outcome.reason)

    def test_a_run_with_no_hits_at_all_cannot_pass(self):
        outcome, _ = self.run_check(qg.check_rebuild, InProcessProduct(before=empty_search_answer))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("no hits", outcome.reason)


class MutateCheckTest(ProductCheckTestCase):
    def test_add_update_delete_rename_and_duplicates_are_reflected_after_each_index(self):
        outcome, product = self.run_check(qg.check_mutate)

        self.assertEqual((outcome.id, outcome.status), ("QG-MUTATE", "pass"), outcome.reason)
        names = [step["name"] for step in outcome.detail["steps"]]
        self.assertEqual(names, ["initial", "add", "update", "delete", "rename", "duplicate"])

    def test_every_step_goes_stale_after_the_change_and_fresh_after_index(self):
        outcome, _ = self.run_check(qg.check_mutate)

        for step in outcome.detail["steps"][1:]:
            with self.subTest(step=step["name"]):
                self.assertEqual((step["state_after_change"], step["state_after_index"]), ("stale", "fresh"))

    def test_the_step_counts_are_the_documented_ones(self):
        outcome, _ = self.run_check(qg.check_mutate)

        counts = {s["name"]: s["changes_after_change"] for s in outcome.detail["steps"][1:]}
        self.assertEqual(
            counts,
            {
                "add": {"added": 1, "updated": 0, "deleted": 0}, "update": {"added": 0, "updated": 1, "deleted": 0},
                "delete": {"added": 0, "updated": 0, "deleted": 1}, "rename": {"added": 1, "updated": 0, "deleted": 1},
                "duplicate": {"added": 1, "updated": 0, "deleted": 0},
            },
        )

    def test_an_index_that_ignores_changes_fails(self):
        def before(args, product):
            if args[0] == "index" and product.count("index") > 1:
                document = {"schema_version": 1, "ok": True, "notes": 1, "chunks": 1, "complete": True, "errors": []}
                return 0, json.dumps(document) + "\n", ""
            return None

        outcome, _ = self.run_check(qg.check_mutate, InProcessProduct(before=before))

        self.assertEqual(outcome.status, "fail")

    def test_a_search_that_still_finds_a_deleted_marker_fails(self):
        def after(args, result, product):
            if args[0] != "search" or "qgupdmarkerbeta" not in args or product.count("index") < 4:
                return result
            hit = {"source_path": "qg/added-note.md"}
            document = {"schema_version": 1, "query": "x", "backend": "sqlite-fts5", "results": [hit]}
            return qg.CommandResult(result.argv, 0, json.dumps(document), "", 0.0)

        outcome, _ = self.run_check(qg.check_mutate, InProcessProduct(after=after))

        self.assertEqual(outcome.status, "fail")


class CitationsCheckTest(ProductCheckTestCase):
    def test_every_hit_of_every_golden_and_mutation_query_resolves(self):
        outcome, _ = self.run_check(qg.check_citations)

        self.assertEqual((outcome.id, outcome.status), ("QG-CITATIONS", "pass"), outcome.reason)
        self.assertGreater(outcome.detail["golden_hits"], 10)
        self.assertGreater(outcome.detail["mutation_hits"], 3)
        total = outcome.detail["golden_hits"] + outcome.detail["mutation_hits"]
        self.assertEqual(outcome.detail["verdicts"], {"ok": total})

    def test_tampering_with_a_cited_note_gives_stale_hash(self):
        outcome, _ = self.run_check(qg.check_citations)

        self.assertEqual(outcome.detail["tamper_verdict"], "stale_hash")

    def test_a_wrong_line_range_fails_the_check(self):
        def shift(hit):
            hit["line_start"], hit["line_end"] = hit["line_start"] + 400, hit["line_end"] + 400

        outcome, _ = self.run_check(qg.check_citations, InProcessProduct(after=with_changed_results(shift)))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("excerpt_mismatch", outcome.reason)

    def test_an_excerpt_that_is_not_in_the_source_fails_the_check(self):
        def invent(hit):
            hit["excerpt"] = "an invented excerpt that is nowhere in the notes"

        outcome, _ = self.run_check(qg.check_citations, InProcessProduct(after=with_changed_results(invent)))

        self.assertEqual(outcome.status, "fail")

    def test_a_wrong_source_hash_fails_the_check(self):
        def forge(hit):
            hit["source_sha256"] = "0" * 64

        outcome, _ = self.run_check(qg.check_citations, InProcessProduct(after=with_changed_results(forge)))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("stale_hash", outcome.reason)

    def test_golden_queries_that_find_nothing_cannot_pass_vacuously(self):
        outcome, _ = self.run_check(qg.check_citations, InProcessProduct(before=empty_search_answer))

        self.assertEqual(outcome.status, "fail")


class ImmutableCheckTest(ProductCheckTestCase):
    def run_scenario(self, product=None):
        context = self.context(product or InProcessProduct())
        qg.check_mutate(context)
        return context

    def test_an_untouched_fixture_and_the_expected_working_copy_pass(self):
        context = self.run_scenario()

        outcome = qg.check_immutable(context)

        self.assertEqual((outcome.id, outcome.status), ("QG-IMMUTABLE", "pass"), outcome.reason)
        self.assertGreater(outcome.detail["fixture_entries"], 10)

    def test_the_marker_file_is_part_of_the_listing(self):
        rows = qg.snapshot_tree(self.fixture)

        self.assertIn("SYNTHETIC_FIXTURE", [row[0] for row in rows])

    def test_every_kind_of_change_to_the_pristine_fixture_fails(self):
        note = self.fixture / "notes" / "english" / "gardening.md"
        changes = {
            "content": lambda: note.write_text(note.read_text(encoding="utf-8") + "x", encoding="utf-8"),
            "mtime": lambda: os.utime(note, ns=(1, 1)),
            "mode": lambda: os.chmod(note, 0o600),
            "added": lambda: (self.fixture / "notes" / "new.md").write_text("n", encoding="utf-8"),
            "removed": lambda: note.unlink(),
            "marker removed": lambda: (self.fixture / "SYNTHETIC_FIXTURE").unlink(),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                context = self.run_scenario()
                change()

                outcome = qg.check_immutable(context)

                self.assertEqual(outcome.status, "fail")
                self.assertIn("fixture", outcome.reason)
                shutil.rmtree(self.fixture)
                shutil.copytree(GOLDEN, self.fixture)

    def test_a_working_copy_with_an_unexpected_extra_file_fails(self):
        def after(args, result, product):
            if args[0] == "index" and product.count("index") == 2:
                notes = Path(args[args.index("--config") + 1]).parent / "notes"
                (notes / "stray.txt").write_text("x", encoding="utf-8")
            return result

        context = self.run_scenario(InProcessProduct(after=after))

        outcome = qg.check_immutable(context)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("working copy", outcome.reason)

    def test_a_failed_mutation_scenario_makes_the_check_fail_not_pass(self):
        def before(args, product):
            return (8, "", "") if args[0] == "index" else None

        context = self.run_scenario(InProcessProduct(before=before))

        outcome = qg.check_immutable(context)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("scenario", outcome.reason)


# --- QG-INSTALL, with a fake runner that plays pip and the venv --------------------------------------------

import zipfile

WHEEL_NAME = "hermes_second_brain-0.1.0-py3-none-any.whl"
PY = "/usr/bin/pythonX"


def write_wheel(directory, requires_python=">=3.12", requires_dist=()):
    path = Path(directory) / WHEEL_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    metadata = f"Metadata-Version: 2.1\nName: hermes-second-brain\nVersion: 0.1.0\nRequires-Python: {requires_python}\n"
    metadata += "".join(f"Requires-Dist: {item}\n" for item in requires_dist)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("hermes_second_brain/__init__.py", "__version__ = '0.1.0'\n")
        archive.writestr("hermes_second_brain-0.1.0.dist-info/METADATA", metadata)
    return path


class FakeInstallWorld:
    """Plays pip (version, wheel, install), venv creation and the installed command-line script."""

    def __init__(self, pip_version="pip 24.0 from /x/pip (python 3.11)", build=None, install=(0, "", ""),
                 version=(0, "second-brain 0.1.0\n", ""), doctor=None, location=None, venv_create=(0, "", "")):
        self.pip_version = pip_version
        self.build = build
        self.install = install
        self.version = version
        self.doctor = doctor
        self.location = location
        self.venv_create = venv_create
        self.venv = None

    def __call__(self, argv, env):
        if argv[1:3] == ["-m", "pip"] and argv[3:] == ["--version"]:
            return (0, self.pip_version + "\n", "") if self.pip_version else (1, "", "No module named pip")
        if argv[1:4] == ["-m", "pip", "wheel"]:
            if self.build:
                return self.build
            write_wheel(argv[argv.index("-w") + 1])
            return 0, "Successfully built hermes-second-brain\n", ""
        if argv[1:3] == ["-m", "venv"]:
            self.venv = argv[-1]
            return self.venv_create
        if argv[1:4] == ["-m", "pip", "--python"]:
            return self.install
        if argv[-1] == "--version":
            return self.version
        if argv[-2:] == ["doctor", "--json"]:
            document = {"schema_version": 1, "ok": True, "checks": [{"name": "fts5", "ok": True, "detail": "SQLite 3.46.1; Python 3.11.18"}], "config": {"configured": False}}
            return self.doctor or (0, json.dumps(document) + "\n", "")
        if "-c" in argv:
            return 0, (self.location or f"{self.venv}/lib/python3/site-packages/hermes_second_brain/__init__.py") + "\n", ""
        raise AssertionError(f"unexpected command {argv}")


class InstallCheckTest(unittest.TestCase):
    def check(self, world=None, **context_options):
        world = world or FakeInstallWorld()
        runner = FakeRunner(world)
        context_options.setdefault("python_version", (3, 11, 18))
        context, temporary = context_with(runner, python=PY, base_environment={"PATH": "/bin", "PYTHONPATH": "/leak"}, **context_options)
        self.addCleanup(temporary.cleanup)
        return qg.check_install(context), runner, world

    def argvs(self, runner):
        return [call[0] for call in runner.calls]

    def test_a_clean_install_on_python_311_passes_and_both_pip_commands_ignore_requires_python(self):
        outcome, runner, _ = self.check()

        self.assertEqual((outcome.id, outcome.status), ("QG-INSTALL", "pass"), outcome.reason)
        pip_commands = [argv for argv in self.argvs(runner) if argv[1:3] == ["-m", "pip"] and argv[3] in ("wheel", "--python")]
        self.assertEqual(len(pip_commands), 2)
        for argv in pip_commands:
            self.assertIn("--ignore-requires-python", argv)
        self.assertTrue(outcome.detail["ignore_requires_python"])
        self.assertIn("--ignore-requires-python", outcome.reason)

    def test_on_python_312_or_later_neither_pip_command_ignores_requires_python(self):
        outcome, runner, _ = self.check(python_version=(3, 14, 9))

        self.assertEqual(outcome.status, "pass", outcome.reason)
        for argv in self.argvs(runner):
            self.assertNotIn("--ignore-requires-python", argv)
        self.assertFalse(outcome.detail["ignore_requires_python"])

    def test_the_wheel_is_built_offline_from_a_copy_and_installed_into_a_pipless_venv(self):
        outcome, runner, world = self.check()

        build = next(argv for argv in self.argvs(runner) if argv[1:4] == ["-m", "pip", "wheel"])
        for flag in ("--no-deps", "--no-build-isolation", "--no-index"):
            self.assertIn(flag, build)
        self.assertNotIn(str(PROJECT_ROOT), build[-1])
        self.assertTrue(any(argv[1:3] == ["-m", "venv"] and "--without-pip" in argv for argv in self.argvs(runner)))
        install = next(argv for argv in self.argvs(runner) if argv[1:4] == ["-m", "pip", "--python"])
        self.assertEqual(install[4], f"{world.venv}/bin/python")
        for flag in ("install", "--no-index", "--no-deps"):
            self.assertIn(flag, install)

    def test_the_installed_script_runs_outside_the_repository_without_pythonpath(self):
        outcome, runner, world = self.check()

        runs = [call for call in runner.calls if call[0][0] == f"{world.venv}/bin/second-brain"]
        self.assertEqual([call[0][1:] for call in runs], [["--version"], ["doctor", "--json"]])
        for _, cwd, env, _ in runs:
            self.assertNotIn(PROJECT_ROOT, Path(cwd).parents)
            self.assertNotIn("PYTHONPATH", env)

    def test_the_wheel_facts_are_recorded(self):
        outcome, _, _ = self.check()

        wheel = outcome.detail["wheel"]
        self.assertEqual(wheel["name"], WHEEL_NAME)
        self.assertEqual(len(wheel["sha256"]), 64)
        self.assertEqual((wheel["requires_python"], wheel["requires_dist"]), (">=3.12", []))
        self.assertEqual(outcome.detail["pip_version"], "24.0")

    def test_a_given_wheel_is_used_without_building(self):
        with tempfile.TemporaryDirectory() as directory:
            wheel = write_wheel(directory)

            outcome, runner, _ = self.check(wheel=wheel)

        self.assertEqual(outcome.status, "pass", outcome.reason)
        self.assertFalse(any(argv[1:4] == ["-m", "pip", "wheel"] for argv in self.argvs(runner)))
        self.assertEqual(outcome.detail["wheel"]["source"], "given with --wheel")

    def test_a_given_wheel_that_does_not_exist_is_a_failure(self):
        outcome, _, _ = self.check(wheel=Path("/nonexistent/x.whl"))

        self.assertEqual(outcome.status, "fail")

    def test_pip_older_than_22_3_skips_with_the_exact_reason_and_builds_nothing(self):
        outcome, runner, _ = self.check(FakeInstallWorld(pip_version="pip 22.2.2 from /x (python 3.11)"))

        self.assertEqual(outcome.status, "skip")
        self.assertIn("pip 22.2.2 is older than 22.3", outcome.reason)
        self.assertEqual(len(runner.calls), 1)

    def test_no_pip_at_all_skips(self):
        outcome, _, _ = self.check(FakeInstallWorld(pip_version=None))

        self.assertEqual(outcome.status, "skip")
        self.assertIn("pip is not available", outcome.reason)

    def test_an_unavailable_build_backend_skips_with_the_exact_message(self):
        error = "ERROR: Cannot import 'setuptools.build_meta'\n"

        outcome, _, _ = self.check(FakeInstallWorld(build=(1, "", error)))

        self.assertEqual(outcome.status, "skip")
        self.assertIn("build backend unavailable", outcome.reason)
        self.assertIn("Cannot import 'setuptools.build_meta'", outcome.reason)

    def test_any_other_build_failure_is_a_failure(self):
        outcome, _, _ = self.check(FakeInstallWorld(build=(1, "", "error: invalid pyproject.toml\n")))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("wheel build", outcome.reason)

    def test_a_failed_install_is_a_failure(self):
        outcome, _, _ = self.check(FakeInstallWorld(install=(1, "", "ERROR: boom\n")))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("install", outcome.reason)

    def test_a_package_imported_from_the_source_tree_instead_of_the_venv_is_a_failure(self):
        world = FakeInstallWorld(location=str(PROJECT_ROOT / "src" / "hermes_second_brain" / "__init__.py"))

        outcome, _, _ = self.check(world)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("not inside the venv", outcome.reason)

    def test_a_version_that_does_not_match_the_wheel_is_a_failure(self):
        outcome, _, _ = self.check(FakeInstallWorld(version=(0, "second-brain 9.9.9\n", "")))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("9.9.9", outcome.reason)

    def test_a_version_command_that_fails_is_a_failure(self):
        outcome, _, _ = self.check(FakeInstallWorld(version=(1, "", "boom")))

        self.assertEqual(outcome.status, "fail")

    def test_a_doctor_that_reports_not_ok_is_a_failure(self):
        bad = {"schema_version": 1, "ok": False, "checks": [{"name": "fts5", "ok": False, "detail": "no fts5"}], "config": {}}

        outcome, _, _ = self.check(FakeInstallWorld(doctor=(1, json.dumps(bad), "")))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("doctor", outcome.reason)

    def test_a_doctor_answer_that_is_not_json_is_a_failure(self):
        outcome, _, _ = self.check(FakeInstallWorld(doctor=(0, "not json", "")))

        self.assertEqual(outcome.status, "fail")


# --- main: orchestration, refusals, exit codes -------------------------------------------------------------


def stub_check(check_id, status="pass", reason="stub", seen=None):
    def check(context):
        if seen is not None:
            seen.append(context)
        return qg.CheckResult(check_id, status, reason, "stub command", {}, 0.01)

    return check_id, check


def stub_checks(**statuses):
    return tuple(stub_check(check_id, statuses.get(check_id, "pass")) for check_id in qg.CHECK_IDS)


class MainTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(os.path.realpath(temporary.name))
        self.out = self.base / "report"

    def main(self, *args, checks=None, environment=GOOD_ENVIRONMENT, environ=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        code = qg.main(
            list(args), environ={"PATH": "/bin"} if environ is None else environ, checks=checks or stub_checks(),
            environment=environment, stdout=stdout, stderr=stderr,
        )
        return code, stdout.getvalue(), stderr.getvalue()

    def report(self):
        return json.loads((self.out / "quality_gate_report.json").read_text(encoding="utf-8"))


class MainVerdictTest(MainTestCase):
    def test_all_checks_passing_on_a_312_interpreter_exits_zero_and_writes_a_pass_report(self):
        code, stdout, _ = self.main("--out", str(self.out))

        self.assertEqual(code, 0)
        self.assertEqual(self.report()["verdict"], "PASS")
        self.assertIn("PASS", stdout)
        self.assertEqual(sorted(os.listdir(self.out)), ["quality_gate_report.json", "quality_gate_report.md"])

    def test_the_same_passing_checks_on_python_311_exit_3_and_write_an_incomplete_report(self):
        code, stdout, _ = self.main("--out", str(self.out), environment=OLD_ENVIRONMENT)

        self.assertEqual(code, 3)
        self.assertEqual(self.report()["verdict"], "INCOMPLETE")
        self.assertIn("not CPython >=3.12 evidence", (self.out / "quality_gate_report.md").read_text(encoding="utf-8"))
        self.assertNotIn("PASS", stdout.replace("INCOMPLETE", ""))

    def test_a_skipped_required_check_exits_3_and_is_never_pass(self):
        code, _, _ = self.main("--out", str(self.out), checks=stub_checks(**{"QG-SECURITY": "skip"}))

        self.assertEqual((code, self.report()["verdict"]), (3, "INCOMPLETE"))

    def test_a_failed_check_exits_1_and_still_writes_the_report(self):
        code, _, _ = self.main("--out", str(self.out), checks=stub_checks(**{"QG-UNIT": "fail"}))

        self.assertEqual((code, self.report()["verdict"]), (1, "FAIL"))

    def test_a_check_that_crashes_is_a_failure_with_the_error_named(self):
        def crash(context):
            raise RuntimeError("boom")

        checks = tuple((i, crash) if i == "QG-REBUILD" else stub_check(i) for i in qg.CHECK_IDS)

        code, _, _ = self.main("--out", str(self.out), checks=checks)

        rebuild = next(c for c in self.report()["checks"] if c["id"] == "QG-REBUILD")
        self.assertEqual((code, rebuild["status"]), (1, "fail"))
        self.assertIn("RuntimeError: boom", rebuild["reason"])

    def test_the_checks_run_in_the_documented_order_and_the_immutability_check_runs_last(self):
        order = []
        checks = tuple(
            (i, (lambda c, i=i: order.append(i) or qg.CheckResult(i, "pass", "", "", {}, 0.0))) for i in qg.CHECKS_IN_ORDER_IDS
        )

        self.main("--out", str(self.out), checks=checks)

        self.assertEqual(order[0], "QG-ENV")
        self.assertEqual(order[-1], "QG-IMMUTABLE")
        self.assertEqual(sorted(order), sorted(qg.CHECK_IDS))

    def test_the_context_has_a_pristine_snapshot_a_private_work_dir_that_is_cleaned_up_and_the_given_wheel(self):
        seen = []
        wheel = write_wheel(self.base / "wheelhouse")

        self.main("--out", str(self.out), "--wheel", str(wheel), checks=(stub_check("QG-ENV", seen=seen),))

        context = seen[0]
        self.assertGreater(len(context.fixture_snapshot_before), 10)
        self.assertEqual(context.wheel, wheel)
        self.assertFalse(context.work_dir.exists())
        self.assertNotIn(PROJECT_ROOT, context.work_dir.parents)

    def test_the_environment_is_reported_in_the_document(self):
        self.main("--out", str(self.out), environment=OLD_ENVIRONMENT)

        self.assertEqual(self.report()["environment"], OLD_ENVIRONMENT)

    def test_the_output_directory_is_created_when_it_does_not_exist_yet(self):
        self.main("--out", str(self.base / "new" / "deeper"))

        self.assertTrue((self.base / "new" / "deeper" / "quality_gate_report.json").is_file())


class MainRefusalTest(MainTestCase):
    def assert_refused(self, code, stderr, fragment):
        self.assertEqual(code, 2)
        self.assertIn(fragment, stderr)
        self.assertFalse(self.out.exists())

    def test_a_missing_out_flag_is_a_usage_error(self):
        code, stdout, stderr = self.main()

        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("--out", stderr)

    def test_the_recursion_guard_refuses_when_the_harness_is_already_running(self):
        code, _, stderr = self.main("--out", str(self.out), environ={"SECOND_BRAIN_QG_ACTIVE": "1"})

        self.assert_refused(code, stderr, "SECOND_BRAIN_QG_ACTIVE")

    def test_an_output_directory_inside_the_repository_is_refused_and_nothing_is_created(self):
        inside = PROJECT_ROOT / "qg-should-not-exist"

        code, _, stderr = self.main("--out", str(inside))

        self.assertEqual(code, 2)
        self.assertIn("inside the repository", stderr)
        self.assertFalse(inside.exists())

    def test_a_fixture_without_the_marker_is_refused(self):
        fixture = make_fixture(self.base, marker=False)

        code, _, stderr = self.main("--out", str(self.out), "--source-fixture", str(fixture))

        self.assert_refused(code, stderr, "SYNTHETIC_FIXTURE")

    def test_a_marked_fixture_outside_the_repository_is_accepted(self):
        fixture = make_fixture(self.base)

        code, _, _ = self.main("--out", str(self.out), "--source-fixture", str(fixture))

        self.assertEqual(code, 0)

    def test_a_wheel_that_does_not_exist_is_refused(self):
        code, _, stderr = self.main("--out", str(self.out), "--wheel", str(self.base / "missing.whl"))

        self.assert_refused(code, stderr, "--wheel")

    def test_an_unwritable_temporary_location_inside_the_repository_is_refused(self):
        code, _, stderr = self.main("--out", str(self.out), environ={"TMPDIR": str(PROJECT_ROOT / "tests")})

        self.assertEqual(code, 2)
        self.assertIn("temporary", stderr)



# --- the two documents ---------------------------------------------------------------------------------------

import re
import subprocess

GATE_DOC = PROJECT_ROOT / "docs" / "QUALITY_GATE.md"
RUNBOOK = PROJECT_ROOT / "docs" / "HOST_EVIDENCE_RUNBOOK.md"
TEST_PATH_REFERENCE = re.compile(r"`(tests/[\w/]+\.py)`")


def doc_text(path):
    return " ".join(path.read_text(encoding="utf-8").split())


def fenced_blocks(path):
    return re.findall(r"```[a-z]*\n(.*?)```", path.read_text(encoding="utf-8"), re.DOTALL)


class QualityGateDocTest(unittest.TestCase):
    def test_it_names_every_check_and_the_verdict_rules(self):
        text = doc_text(GATE_DOC)

        for check_id in qg.CHECK_IDS:
            self.assertIn(check_id, text)
        for phrase in ("PASS", "FAIL", "INCOMPLETE", "needs real read-only mount", "environment_ok", "SYNTHETIC_FIXTURE"):
            self.assertIn(phrase, text)

    def test_it_states_plainly_what_was_not_run_and_claims_no_support(self):
        text = doc_text(GATE_DOC)

        for phrase in ("does not certify platform support", "owner-supplied", "not agent-reproduced"):
            self.assertIn(phrase, text)
        for stale in ("macOS arm64: NOT RUN", "no runner"):
            self.assertNotIn(stale, text)
        self.assertIn("no support claim", text.lower())
        self.assertIn("Unit tests alone do not satisfy the gate", text)

    def test_it_maps_every_backlog_area_to_a_check_or_a_test_and_a_place_to_run(self):
        text = GATE_DOC.read_text(encoding="utf-8")

        for area in ("P1.1 ", "P1.1b", "P1.2", "P1.3", "P1.4a", "P1.4b", "P1.5", "P1.6", "P1.7"):
            self.assertRegex(text, rf"\| {re.escape(area)}", area)
        for column in ("Sandbox", "Host-only"):
            self.assertIn(column, text)

    def test_every_test_file_it_references_exists(self):
        references = TEST_PATH_REFERENCE.findall(GATE_DOC.read_text(encoding="utf-8"))

        self.assertGreater(len(references), 15)
        for reference in references:
            with self.subTest(reference=reference):
                self.assertTrue((PROJECT_ROOT / reference).is_file())

    def test_it_documents_the_exit_codes_and_the_documents_it_links_exist(self):
        text = doc_text(GATE_DOC)

        for phrase in ("0 PASS", "1 FAIL", "3 INCOMPLETE", "2 refused", "SECOND_BRAIN_QG_ACTIVE"):
            self.assertIn(phrase, text)
        for target in re.findall(r"\]\((\w+\.md)\)", GATE_DOC.read_text(encoding="utf-8")):
            self.assertTrue((PROJECT_ROOT / "docs" / target).is_file(), target)


class PointerTest(unittest.TestCase):
    def test_the_readme_names_neither_the_gate_nor_the_runbook_and_both_documents_exist(self):
        # Owner decision B11 (2026-12-05): README.md is the only user-facing document and names no document under docs/.
        text = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")

        for name in ("docs/QUALITY_GATE.md", "docs/HOST_EVIDENCE_RUNBOOK.md"):
            self.assertNotIn(name, text)
            self.assertTrue((PROJECT_ROOT / name).is_file(), name)


class HostEvidenceRunbookTest(unittest.TestCase):
    def commands(self):
        return "\n".join(block for block in fenced_blocks(RUNBOOK) if "RECEIPT" not in block and "# file:" not in block)

    def test_both_receipt_templates_and_the_not_run_statement_are_there(self):
        text = doc_text(RUNBOOK)

        for phrase in ("RECEIPT A", "RECEIPT B", "No support is claimed for any platform", "HERMES_ADAPTER.md", "hermes --version", "HERMES_HOME"):
            self.assertIn(phrase, text)
        for stale in ("macOS arm64: NOT RUN", "no runner"):
            self.assertNotIn(stale, text)

    def test_the_commands_cover_every_step_of_receipt_a(self):
        commands = self.commands()

        for fragment in (
            "git status --short", "git add -N . && git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check .", "git reset -q",
            "-m venv --without-pip", "-m pip --python", "install --no-index --no-deps", "second-brain\" --version", "doctor --json",
            "-W error -m unittest discover -s tests -t tests", "scripts/quality_gate.py --out",
            "podman run", "SECOND_BRAIN_TEST_RO_SOURCE=/ro-fixture",
            "discover -s tests/security -t tests -p test_os_read_only_boundary.py -v",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, commands)

    def test_the_podman_run_binds_the_notes_and_the_repository_read_only_with_the_network_off(self):
        commands = self.commands()

        self.assertIn("/ro-fixture:ro", commands)
        self.assertIn(":/work:ro", commands)
        self.assertIn("--network none", commands)
        self.assertIn("tests/fixtures/golden/notes:/ro-fixture:ro", commands)
        self.assertIn("-w /work", commands)

    def test_no_host_command_ignores_the_python_requirement(self):
        self.assertNotIn("--ignore-requires-python", self.commands())

    def test_every_recursive_delete_is_confined_to_the_scratch_directory(self):
        removals = [line for line in self.commands().splitlines() if re.search(r"\brm\b", line)]
        recursive = [line for line in removals if re.search(r"\brm +-r", line)]

        self.assertTrue(recursive)
        for line in recursive:
            self.assertRegex(line, r'"\$EVID"|-exec rm -r \{\} \+')
        for line in removals:
            self.assertNotRegex(line, r"-rf|--no-preserve-root|\s/\s", line)

    def test_nothing_in_the_commands_needs_privileges_or_changes_a_service(self):
        commands = self.commands()

        for forbidden in ("sudo", "--privileged", "systemctl", "git commit", "git push", "git merge", "chmod", "chown", "docker "):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, commands)

    def test_the_fts5_probe_in_the_runbook_runs_and_proves_fail_closed(self):
        probes = [block for block in fenced_blocks(RUNBOOK) if block.startswith("# file: fts5_denied_probe.py")]
        self.assertEqual(len(probes), 1)
        with tempfile.TemporaryDirectory() as scratch:
            script = Path(scratch, "fts5_denied_probe.py")
            script.write_text(probes[0], encoding="utf-8")
            env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(PROJECT_ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}

            done = subprocess.run([sys.executable, "-B", str(script)], cwd=scratch, env=env, capture_output=True, text=True, timeout=120)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        evidence = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(
            evidence,
            {
                "doctor_exit": 1, "doctor_ok": False, "doctor_fts5_ok": [False], "index_exit": 4,
                "index_error_code": "FTS5_UNAVAILABLE", "state_dir_created": False,
            },
        )


if __name__ == "__main__":
    unittest.main()
