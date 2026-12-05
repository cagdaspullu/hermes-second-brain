"""compute_verdict, the environment facts and the report of scripts/lifecycle_gate.py (pure functions; no process is started)."""

import json
import unittest

from lifecycle.lifecycle_gate_support import GOOD_ENVIRONMENT, OLD_ENVIRONMENT, all_checks, facts, lg, result

NOT_EVIDENCE = "not CPython >=3.12 evidence"


class DescribeEnvironmentTest(unittest.TestCase):
    def test_cpython_312_or_later_on_posix_with_pip_and_fts5_is_evidence(self):
        for version in ((3, 12, 0), (3, 14, 9), (4, 0, 0)):
            with self.subTest(version=version):
                environment = lg.describe_environment(facts(version=version))

                self.assertTrue(environment["environment_ok"])
                self.assertEqual(environment["environment_reason"], "")

    def test_python_before_312_is_not_evidence_and_says_so(self):
        for version in ((3, 11, 18), (3, 9, 0)):
            with self.subTest(version=version):
                environment = lg.describe_environment(facts(version=version))

                self.assertFalse(environment["environment_ok"])
                self.assertEqual(environment["environment_reason"], NOT_EVIDENCE)

    def test_another_implementation_is_not_evidence_even_on_a_new_version(self):
        environment = lg.describe_environment(facts(implementation="PyPy"))

        self.assertEqual(environment["environment_reason"], NOT_EVIDENCE)

    def test_a_non_posix_system_is_not_evidence(self):
        environment = lg.describe_environment(facts(os_name="nt"))

        self.assertFalse(environment["environment_ok"])
        self.assertIn("POSIX", environment["environment_reason"])

    def test_missing_or_old_pip_is_not_evidence(self):
        for pip in (None, "22.2.2", "9.0.3"):
            with self.subTest(pip=pip):
                environment = lg.describe_environment(facts(pip=pip))

                self.assertFalse(environment["environment_ok"])
                self.assertIn("pip", environment["environment_reason"])

    def test_pip_22_3_and_newer_is_enough(self):
        for pip in ("22.3", "22.3.1", "24.0", "100.1"):
            with self.subTest(pip=pip):
                self.assertTrue(lg.describe_environment(facts(pip=pip))["environment_ok"])

    def test_missing_fts5_is_not_evidence(self):
        environment = lg.describe_environment(facts(fts5=False))

        self.assertEqual(environment["environment_reason"], "FTS5 not available")

    def test_every_problem_is_listed_and_the_facts_are_recorded_path_free(self):
        environment = lg.describe_environment(facts(version=(3, 11, 18), pip=None, fts5=False))

        self.assertEqual(environment["environment_reason"].count(";"), 2)
        for key in ("python_version", "python_implementation", "sqlite_version", "platform", "system", "machine", "pip_version", "setuptools_version", "wheel_version", "fts5_available"):
            self.assertIn(key, environment)
        self.assertNotIn("/", json.dumps(environment).replace("Linux-6.8-x86_64", ""), "no path is recorded")

    def test_only_a_cpython_312_posix_interpreter_uses_the_production_entry(self):
        self.assertTrue(lg.uses_production_entry(GOOD_ENVIRONMENT))
        self.assertFalse(lg.uses_production_entry(OLD_ENVIRONMENT))
        self.assertFalse(lg.uses_production_entry(lg.describe_environment(facts(implementation="PyPy"))))
        self.assertFalse(lg.uses_production_entry(lg.describe_environment(facts(os_name="nt"))))


class ComputeVerdictTest(unittest.TestCase):
    def verdict(self, results, environment=GOOD_ENVIRONMENT):
        return lg.compute_verdict(results, environment)

    def test_every_required_check_passing_on_cpython_312_is_pass(self):
        outcome = self.verdict(all_checks())

        self.assertEqual((outcome.verdict, outcome.reasons), ("PASS", ()))

    def test_one_failing_check_is_fail_even_when_everything_else_is_unsatisfied(self):
        results = all_checks("skip", **{"LG-FRESH": "fail"})

        outcome = self.verdict(results, OLD_ENVIRONMENT)

        self.assertEqual(outcome.verdict, "FAIL")
        self.assertEqual(len(outcome.reasons), 1)
        self.assertIn("LG-FRESH: failed", outcome.reasons[0])

    def test_each_required_check_matters_on_its_own(self):
        for check_id in lg.CHECK_IDS:
            for status in ("skip", "not_run", "sandbox_relaxed"):
                with self.subTest(check=check_id, status=status):
                    outcome = self.verdict(all_checks(**{check_id: status}))

                    self.assertEqual(outcome.verdict, "INCOMPLETE")
                    self.assertTrue(any(reason.startswith(check_id) for reason in outcome.reasons), outcome.reasons)
            with self.subTest(check=check_id, status="fail"):
                self.assertEqual(self.verdict(all_checks(**{check_id: "fail"})).verdict, "FAIL")

    def test_a_missing_required_check_is_incomplete_and_named(self):
        results = [check for check in all_checks() if check.id != "LG-ROLLBACK"]

        outcome = self.verdict(results)

        self.assertEqual(outcome.verdict, "INCOMPLETE")
        self.assertIn("LG-ROLLBACK: not run", outcome.reasons)

    def test_all_pass_on_python_311_is_incomplete_with_the_reason(self):
        outcome = self.verdict(all_checks(), OLD_ENVIRONMENT)

        self.assertEqual(outcome.verdict, "INCOMPLETE")
        self.assertEqual(outcome.reasons, (f"environment: {NOT_EVIDENCE}",))

    def test_a_report_that_claims_environment_ok_for_python_311_still_is_not_pass(self):
        forged = dict(OLD_ENVIRONMENT, environment_ok=True, environment_reason="")

        self.assertEqual(self.verdict(all_checks(), forged).verdict, "INCOMPLETE")

    def test_a_missing_environment_ok_flag_is_not_pass(self):
        unflagged = {key: value for key, value in GOOD_ENVIRONMENT.items() if key not in ("environment_ok", "environment_reason")}

        outcome = self.verdict(all_checks(), unflagged)

        self.assertEqual(outcome.verdict, "INCOMPLETE")
        self.assertIn("environment not confirmed", outcome.reasons[0])

    def test_the_sandbox_label_never_adds_up_to_a_pass(self):
        results = all_checks("sandbox_relaxed", **{"LG-ENV": "pass", "LG-BUNDLE": "pass", "LG-UNIT": "pass"})

        self.assertEqual(self.verdict(results, GOOD_ENVIRONMENT).verdict, "INCOMPLETE")

    def test_an_unknown_status_and_duplicate_ids_are_errors_not_verdicts(self):
        with self.assertRaises(ValueError):
            self.verdict(all_checks(**{"LG-ENV": "maybe"}))
        with self.assertRaises(ValueError):
            self.verdict(all_checks() + [result("LG-ENV", "pass")])

    def test_a_failing_extra_check_is_still_a_failure(self):
        self.assertEqual(self.verdict(all_checks() + [result("LG-EXTRA", "fail")]).verdict, "FAIL")


class ReportTest(unittest.TestCase):
    def report(self, results=None, environment=OLD_ENVIRONMENT):
        results = results if results is not None else all_checks("sandbox_relaxed")
        verdict = lg.compute_verdict(results, environment)
        return lg.build_report(environment, results, verdict, "2026-11-26T00:00:00Z", {"installer_entry_for_lifecycle_checks": "x"})

    def test_the_schema_has_the_documented_keys_and_a_constant_support_claim(self):
        report = self.report()

        self.assertEqual(report["schema_version"], 2)
        self.assertEqual(report["support_claim"], "none")
        for key in ("verdict", "verdict_reasons", "generated_utc", "environment", "run", "bundle_sha256", "checks", "not_checked_by_harness"):
            self.assertIn(key, report)
        self.assertEqual([check["id"] for check in report["checks"]], list(lg.CHECK_IDS))
        for check in report["checks"]:
            self.assertEqual(set(check), {"id", "title", "status", "reason", "commands", "evidence", "duration_seconds"})
            self.assertIn(check["status"], lg.STATUSES)

    def test_a_check_that_never_ran_is_listed_as_not_run_not_dropped(self):
        results = [check for check in all_checks() if check.id != "LG-UNIT"]

        entry = {check["id"]: check for check in self.report(results)["checks"]}["LG-UNIT"]

        self.assertEqual((entry["status"], entry["reason"]), ("not_run", "not run"))

    def test_the_report_is_json_serialisable_and_carries_the_bundle_hashes(self):
        results = all_checks()
        results[1] = lg.CheckResult("LG-BUNDLE", "pass", "ok", evidence={"bundle_sha256": {"SKILL.md": "ab" * 32}})

        report = self.report(results, GOOD_ENVIRONMENT)

        self.assertEqual(json.loads(json.dumps(report))["bundle_sha256"], {"SKILL.md": "ab" * 32})
        self.assertEqual(report["verdict"], "PASS")

    def test_the_markdown_names_the_verdict_the_reasons_and_every_check(self):
        text = lg.render_markdown(self.report())

        self.assertIn("Verdict: INCOMPLETE", text)
        self.assertIn("support_claim: none", text)
        self.assertIn(f"environment: {NOT_EVIDENCE}", text)
        for check_id in lg.CHECK_IDS:
            self.assertIn(f"| {check_id} | sandbox_relaxed |", text)
        self.assertIn("host skill loading", text)

    def test_the_not_checked_list_says_a_pass_is_one_row_and_no_support_claim(self):
        text = " ".join(lg.NOT_CHECKED_BY_HARNESS)

        self.assertIn("ONE interpreter x OS x arch row", text)
        self.assertIn("not a support claim", text)
        self.assertIn("host skill loading", text)
        self.assertIn("power loss", text)


if __name__ == "__main__":
    unittest.main()
