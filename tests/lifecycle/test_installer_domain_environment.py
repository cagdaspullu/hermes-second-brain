"""Environment policy, location rules and the report shape (pure domain)."""

import json
import unittest

from sb_installer.domain.environment import EnvironmentFacts, EnvironmentPolicy, check_environment
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.locations import resolve_locations
from sb_installer.domain.report import Action, Report, Notice, render_json, render_text

STRICT = EnvironmentPolicy(min_python=(3, 12), require_posix=True)
RELAXED = EnvironmentPolicy(min_python=(3, 11), require_posix=True)


def facts(**overrides):
    values = dict(os_name="posix", python_version=(3, 12, 1), interpreter="/usr/bin/python3", pip_version="24.0")
    values.update(overrides)
    return EnvironmentFacts(**values)


def code_of(policy, environment_facts):
    with_error = None
    try:
        check_environment(policy, environment_facts)
    except InstallerError as error:
        with_error = error
    return with_error


class EnvironmentPolicyTest(unittest.TestCase):
    def test_supported_environment_passes(self):
        self.assertIsNone(code_of(STRICT, facts()))

    def test_non_posix_is_refused_with_an_explicit_message(self):
        error = code_of(STRICT, facts(os_name="nt"))

        self.assertEqual(error.code, "unsupported_platform")
        self.assertIn("POSIX", error.message)

    def test_python_below_the_minimum_is_refused_and_names_both_versions(self):
        error = code_of(STRICT, facts(python_version=(3, 11, 18)))

        self.assertEqual(error.code, "unsupported_python")
        self.assertIn("3.11.18", error.message)
        self.assertIn("3.12", error.message)

    def test_relaxed_policy_accepts_the_older_interpreter(self):
        self.assertIsNone(code_of(RELAXED, facts(python_version=(3, 11, 18))))

    def test_empty_interpreter_is_refused(self):
        self.assertEqual(code_of(STRICT, facts(interpreter="")).code, "no_interpreter")

    def test_missing_and_old_pip_are_refused_with_the_hint(self):
        missing = code_of(STRICT, facts(pip_version=None))
        old = code_of(STRICT, facts(pip_version="22.2.2"))

        self.assertEqual((missing.code, old.code), ("pip_missing", "pip_too_old"))
        for error in (missing, old):
            self.assertIn("install pip>=22.3 for this interpreter", error.message)

    def test_pip_22_3_and_newer_pass_including_unusual_spellings(self):
        for version in ("22.3", "22.3.1", "23.0", "24.0", "25.1.dev0", "100.0"):
            with self.subTest(version=version):
                self.assertIsNone(code_of(STRICT, facts(pip_version=version)))

    def test_unparseable_pip_version_counts_as_missing(self):
        self.assertEqual(code_of(STRICT, facts(pip_version="not-a-version")).code, "pip_missing")


class LocationsTest(unittest.TestCase):
    def test_defaults_come_from_home(self):
        locations = resolve_locations({}, "/home/u")

        self.assertEqual(locations.root, "/home/u/.local/share/second-brain")
        self.assertEqual(locations.bin_dir, "/home/u/.local/bin")
        self.assertEqual(locations.config_dir, "/home/u/.config/second-brain")
        self.assertEqual(locations.state_dir, "/home/u/.local/state/second-brain")

    def test_absolute_xdg_variables_are_used(self):
        env = {"XDG_DATA_HOME": "/x/data", "XDG_CONFIG_HOME": "/x/conf", "XDG_STATE_HOME": "/x/state"}

        locations = resolve_locations(env, "/home/u")

        self.assertEqual((locations.root, locations.config_dir, locations.state_dir),
                         ("/x/data/second-brain", "/x/conf/second-brain", "/x/state/second-brain"))

    def test_empty_or_relative_xdg_variables_are_ignored(self):
        env = {"XDG_DATA_HOME": "", "XDG_CONFIG_HOME": "rel/conf", "XDG_STATE_HOME": "~/state"}

        locations = resolve_locations(env, "/home/u")

        self.assertEqual(locations.root, "/home/u/.local/share/second-brain")
        self.assertEqual(locations.config_dir, "/home/u/.config/second-brain")
        self.assertEqual(locations.state_dir, "/home/u/.local/state/second-brain")

    def test_prefix_and_bin_dir_override_everything(self):
        locations = resolve_locations({"XDG_DATA_HOME": "/x"}, "/home/u", prefix="/opt/sb", bin_dir="/opt/bin")

        self.assertEqual((locations.root, locations.bin_dir), ("/opt/sb", "/opt/bin"))

    def test_relative_prefix_bin_dir_or_home_is_refused(self):
        for kwargs, home in (({"prefix": "rel"}, "/h"), ({"bin_dir": "rel"}, "/h"), ({}, "relhome"), ({}, "")):
            with self.subTest(kwargs=kwargs, home=home):
                with self.assertRaises(InstallerError) as caught:
                    resolve_locations({}, home, **kwargs)
                self.assertEqual(caught.exception.code, "path_invalid")

    def test_tilde_is_never_expanded(self):
        with self.assertRaises(InstallerError):
            resolve_locations({}, "/h", prefix="~/sb")


class ReportTest(unittest.TestCase):
    def installed(self):
        return Report(command="install", result="installed", dry_run=False,
                      actions=(Action("swap_current", "/r/current", "point current at the new version"),),
                      warnings=(Notice("bin_dir_not_on_path", "the bin dir is not on PATH"),),
                      entry_path="/b/second-brain")

    def test_json_has_exactly_the_documented_keys(self):
        document = json.loads(render_json(self.installed()))

        self.assertEqual(set(document), {"schema_version", "command", "result", "dry_run", "actions", "preserved",
                                         "warnings", "error", "entry_path"})
        self.assertEqual(document["schema_version"], 1)
        self.assertEqual(document["actions"], [{"op": "swap_current", "path": "/r/current",
                                                "reason": "point current at the new version"}])
        self.assertEqual(document["warnings"], [{"code": "bin_dir_not_on_path", "message": "the bin dir is not on PATH"}])
        self.assertIsNone(document["error"])

    def test_refusal_carries_code_message_and_exit_code(self):
        report = Report.refused("install", InstallerError("lock_busy", "busy"), dry_run=False)

        document = json.loads(render_json(report))

        self.assertEqual((document["result"], document["error"]), ("refused", {"code": "lock_busy", "message": "busy"}))
        self.assertEqual(report.exit_code, 3)

    def test_failed_and_inconsistent_errors_map_to_4_and_5(self):
        self.assertEqual(Report.failed("install", InstallerError("verify_failed", "x"), dry_run=False).exit_code, 4)
        self.assertEqual(Report.failed("install", InstallerError("journal_present", "x"), dry_run=False).exit_code, 5)

    def test_from_error_chooses_refused_for_exit_2_and_3_and_failed_for_4_and_5(self):
        results = {code: Report.from_error("install", InstallerError(code, "x"), dry_run=False).result
                   for code in ("skill_args_incomplete", "lock_busy", "verify_failed", "journal_present")}

        self.assertEqual(results, {"skill_args_incomplete": "refused", "lock_busy": "refused", "verify_failed": "failed",
                                   "journal_present": "failed"})

    def test_success_dry_run_and_drift_exit_codes(self):
        self.assertEqual(self.installed().exit_code, 0)
        self.assertEqual(Report(command="status", result="drift", dry_run=False).exit_code, 6)
        self.assertEqual(Report(command="install", result="dry_run", dry_run=True).exit_code, 0)

    def test_result_must_be_a_documented_value(self):
        with self.assertRaises(ValueError):
            Report(command="install", result="great", dry_run=False)

    def test_text_names_result_actions_entry_path_and_warnings(self):
        text = render_text(self.installed())

        for expected in ("install: installed", "swap_current", "/r/current", "/b/second-brain", "bin_dir_not_on_path"):
            self.assertIn(expected, text)

    def test_text_for_a_refusal_shows_the_code_and_the_nothing_changed_statement(self):
        text = render_text(Report.refused("install", InstallerError("lock_busy", "busy"), dry_run=False))

        self.assertIn("lock_busy", text)
        self.assertIn("nothing was changed", text)


if __name__ == "__main__":
    unittest.main()
