import unittest

from fakes import (
    FakeConfigSource,
    FakeInspector,
    UnconfiguredSource,
    config_invalid,
    readable_source,
    valid_raw_config,
)
from hermes_second_brain.doctor import CheckResult, fts5_check, run_doctor, run_doctor_with_config
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.ports import Fts5Availability


class DoctorReportTest(unittest.TestCase):
    def test_report_is_ok_when_every_check_passes(self):
        report = run_doctor([lambda: CheckResult("a", True, "fine")])

        self.assertTrue(report.ok)
        self.assertEqual([r.name for r in report.results], ["a"])

    def test_report_is_not_ok_when_any_check_fails(self):
        report = run_doctor(
            [lambda: CheckResult("a", True, "fine"), lambda: CheckResult("b", False, "broken")]
        )

        self.assertFalse(report.ok)
        self.assertEqual([r.name for r in report.results], ["a", "b"])


class FakeProbe:
    def __init__(self, availability):
        self.availability = availability

    def probe(self):
        return self.availability


class Fts5CheckTest(unittest.TestCase):
    def test_turns_an_available_probe_into_a_passing_check(self):
        check = fts5_check(FakeProbe(Fts5Availability(True, "SQLite 9.9; Python 3.x")))

        self.assertEqual(check(), CheckResult("fts5", True, "SQLite 9.9; Python 3.x"))

    def test_turns_an_unavailable_probe_into_a_failing_check(self):
        check = fts5_check(FakeProbe(Fts5Availability(False, "no such module: fts5")))

        self.assertEqual(check(), CheckResult("fts5", False, "no such module: fts5"))


def doctor_with(source, inspector=None, config_path=None, checks=()):
    check_config = CheckConfig(source, inspector or FakeInspector())
    return run_doctor_with_config(checks, check_config, config_path)


class DoctorWithConfigTest(unittest.TestCase):
    PASSING = (lambda: CheckResult("fts5", True, "fine"),)

    def test_runs_only_the_given_checks_when_no_config_is_discoverable(self):
        outcome = doctor_with(UnconfiguredSource(), checks=self.PASSING)

        self.assertEqual([r.name for r in outcome.report.results], ["fts5"])
        self.assertTrue(outcome.ok)
        self.assertFalse(outcome.configuration.configured)

    def test_adds_config_and_source_root_checks_when_a_config_exists(self):
        outcome = doctor_with(FakeConfigSource(), checks=self.PASSING)

        names = [r.name for r in outcome.report.results]
        self.assertEqual(names, ["fts5", "config", "source_root"])
        self.assertTrue(outcome.ok)
        config_result = outcome.report.results[1]
        self.assertIn("/etc/sb/config.toml", config_result.detail)
        self.assertIn("/notes", outcome.report.results[2].detail)

    def test_forwards_the_explicit_config_path(self):
        source = FakeConfigSource()

        doctor_with(source, config_path="/given.toml")

        self.assertEqual(source.located_with, ["/given.toml"])

    def test_a_broken_config_fails_the_config_check_and_skips_the_source_root_check(self):
        outcome = doctor_with(FakeConfigSource(read_error=config_invalid("config file not found")), checks=self.PASSING)

        self.assertEqual([r.name for r in outcome.report.results], ["fts5", "config"])
        failing = outcome.report.results[1]
        self.assertFalse(failing.ok)
        self.assertEqual(failing.detail, "config file not found")
        self.assertFalse(outcome.ok)

    def test_a_bad_source_root_fails_only_the_source_root_check(self):
        facts = readable_source(canonical_root=None, exists=False, is_directory=False, readable=False)

        outcome = doctor_with(FakeConfigSource(), FakeInspector(facts), checks=self.PASSING)

        config_result, source_result = outcome.report.results[1:]
        self.assertTrue(config_result.ok)
        self.assertFalse(source_result.ok)
        self.assertIn("does not exist", source_result.detail)
        self.assertFalse(outcome.ok)

    def test_agent_mode_without_a_read_only_mount_fails_the_source_root_check(self):
        raw = valid_raw_config(security={"mode": "agent"})

        outcome = doctor_with(FakeConfigSource(raw), FakeInspector(readable_source(mount_read_only=None)))

        self.assertFalse(outcome.report.results[-1].ok)
        self.assertFalse(outcome.ok)

    def test_a_failing_given_check_fails_the_whole_report_even_if_the_config_is_fine(self):
        outcome = doctor_with(FakeConfigSource(), checks=(lambda: CheckResult("fts5", False, "broken"),))

        self.assertFalse(outcome.ok)

    def test_the_source_root_detail_states_the_mount_signal(self):
        for mount_read_only, expected in ((True, "read-only mount: yes"), (False, "read-only mount: no"), (None, "read-only mount: unknown")):
            with self.subTest(mount_read_only=mount_read_only):
                inspector = FakeInspector(readable_source(mount_read_only=mount_read_only))

                outcome = doctor_with(FakeConfigSource(), inspector)

                self.assertIn(expected, outcome.report.results[-1].detail)


if __name__ == "__main__":
    unittest.main()
