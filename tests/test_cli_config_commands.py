import json
import os
import unittest

from cli_harness import CliWorkspace, run_cli
from fs_helpers import PERMISSION_BYPASS_REASON, access_ignores_permission_bits, snapshot_tree
from hermes_second_brain.doctor import CheckResult

PASSING = [lambda: CheckResult("fts5", True, "SQLite 9.9; Python 3.x")]


class DoctorWithoutConfigTest(CliWorkspace):
    def test_text_mode_keeps_the_legacy_stdout_and_notes_the_missing_config_on_stderr(self):
        exit_code, stdout, stderr = run_cli(["doctor"], self.environment, PASSING)

        self.assertEqual(exit_code, 0)
        self.assertEqual(stdout, "ok    fts5: SQLite 9.9; Python 3.x\n")
        self.assertEqual(stderr, "config: not configured (optional for doctor)\n")

    def test_json_mode_reports_not_configured_and_nothing_on_stderr(self):
        exit_code, stdout, stderr = run_cli(["doctor", "--json"], self.environment, PASSING)

        document = json.loads(stdout)
        self.assertEqual(exit_code, 0)
        self.assertEqual(stderr, "")
        self.assertEqual(document["schema_version"], 1)
        self.assertFalse(document["config"]["configured"])
        self.assertEqual([c["name"] for c in document["checks"]], ["fts5"])

    def test_a_failing_check_still_exits_one(self):
        failing = [lambda: CheckResult("fts5", False, "broken")]

        exit_code, stdout, _ = run_cli(["doctor", "--json"], self.environment, failing)

        self.assertEqual(exit_code, 1)
        self.assertFalse(json.loads(stdout)["ok"])


class DoctorWithConfigTest(CliWorkspace):
    def test_reports_the_effective_config_for_an_explicit_config_in_json(self):
        config = self.write_config()

        exit_code, stdout, stderr = run_cli(["doctor", "--json", "--config", config], self.environment, PASSING)

        document = json.loads(stdout)
        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertEqual([c["name"] for c in document["checks"]], ["fts5", "config", "source_root"])
        report = document["config"]
        self.assertEqual(report["file"], config)
        self.assertFalse(report["config_env_var_consulted"])
        self.assertEqual(report["source_root"], self.source)
        self.assertEqual(report["state_dir"], self.state)
        self.assertEqual(report["scan"], {"exclude": [], "use_default_excludes": True})
        self.assertEqual(report["mode"], "standalone")
        self.assertEqual(report["provenance"]["state.dir"], "file")
        self.assertEqual(report["provenance"]["security.mode"], "default")
        self.assertEqual(
            {k: report["source"][k] for k in ("exists", "is_directory", "readable")},
            {"exists": True, "is_directory": True, "readable": True},
        )
        self.assertIn(report["source"]["source_mount_read_only"], (True, False, None))
        self.assertIsInstance(report["source"]["source_writable_by_process"], bool)

    def test_reports_the_effective_config_in_text(self):
        config = self.write_config()

        exit_code, stdout, _ = run_cli(["doctor", "--config", config], self.environment, PASSING)

        self.assertEqual(exit_code, 0)
        self.assertIn(f"config file: {config}", stdout)
        self.assertIn(f"source root: {self.source} (file)", stdout)
        self.assertIn("security.mode: standalone (default)", stdout)
        self.assertIn("SECOND_BRAIN_CONFIG consulted: no", stdout)

    def test_canonicalises_a_symlinked_source_root(self):
        link = os.path.join(self.root, "notes-link")
        os.symlink(self.source, link)
        config = self.write_config(self.config_text(source=link))

        _, stdout, _ = run_cli(["doctor", "--json", "--config", config], self.environment, PASSING)

        self.assertEqual(json.loads(stdout)["config"]["source_root"], self.source)

    def test_finds_the_config_through_the_environment_variable(self):
        config = self.write_config()
        environment = {**self.environment, "SECOND_BRAIN_CONFIG": config}

        exit_code, stdout, _ = run_cli(["doctor", "--json"], environment, PASSING)

        report = json.loads(stdout)["config"]
        self.assertEqual(exit_code, 0)
        self.assertEqual(report["file"], config)
        self.assertTrue(report["config_env_var_consulted"])

    def test_finds_the_default_config_file(self):
        default = self.write_config(name=os.path.join("xdg-config", "second-brain", "config.toml"))

        exit_code, stdout, _ = run_cli(["doctor", "--json"], self.environment, PASSING)

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(stdout)["config"]["file"], default)

    def test_the_explicit_config_wins_over_the_environment_variable(self):
        explicit = self.write_config()
        other = self.write_config("schema_version = 99\n", name="other.toml")
        environment = {**self.environment, "SECOND_BRAIN_CONFIG": other}

        exit_code, stdout, _ = run_cli(["doctor", "--json", "--config", explicit], environment, PASSING)

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(stdout)["config"]["file"], explicit)

    def test_a_missing_explicit_config_fails_the_config_check_with_exit_one(self):
        missing = os.path.join(self.root, "missing.toml")

        exit_code, stdout, _ = run_cli(["doctor", "--config", missing], self.environment, PASSING)

        self.assertEqual(exit_code, 1)
        self.assertIn("FAIL  config: config file not found", stdout)

    def test_an_empty_explicit_config_path_fails_closed_instead_of_running_config_free(self):
        exit_code, stdout, _ = run_cli(["doctor", "--config", ""], self.environment, PASSING)

        self.assertEqual(exit_code, 1)
        self.assertIn("FAIL  config:", stdout)

    def test_an_invalid_config_fails_the_config_check_in_json(self):
        config = self.write_config('schema_version = 1\nbogus = 1\n[source]\nroot = "/x"\n')

        exit_code, stdout, _ = run_cli(["doctor", "--json", "--config", config], self.environment, PASSING)

        document = json.loads(stdout)
        self.assertEqual(exit_code, 1)
        self.assertFalse(document["ok"])
        failing = [c for c in document["checks"] if not c["ok"]]
        self.assertEqual([c["name"] for c in failing], ["config"])
        self.assertIn("bogus", failing[0]["detail"])

    def test_a_missing_source_root_fails_only_the_source_root_check(self):
        config = self.write_config(self.config_text(source=os.path.join(self.root, "gone")))

        exit_code, stdout, _ = run_cli(["doctor", "--json", "--config", config], self.environment, PASSING)

        document = json.loads(stdout)
        self.assertEqual(exit_code, 1)
        failing = [c for c in document["checks"] if not c["ok"]]
        self.assertEqual([c["name"] for c in failing], ["source_root"])
        self.assertFalse(document["config"]["source"]["exists"])

    def test_agent_mode_on_a_writable_mount_fails_the_source_root_check(self):
        config = self.write_config(self.config_text(extra='[security]\nmode = "agent"\n'))

        exit_code, stdout, _ = run_cli(["doctor", "--json", "--config", config], self.environment, PASSING)

        document = json.loads(stdout)
        if document["config"]["source"]["source_mount_read_only"] is True:
            self.skipTest("the temp directory itself is on a read-only mount")
        self.assertEqual(exit_code, 1)
        self.assertIn("read-only mount", [c for c in document["checks"] if c["name"] == "source_root"][0]["detail"])


class StatusTest(CliWorkspace):
    def test_json_reports_config_and_an_index_that_is_not_built(self):
        config = self.write_config()

        exit_code, stdout, stderr = run_cli(["status", "--json", "--config", config], self.environment)

        document = json.loads(stdout)
        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertEqual(list(document), ["schema_version", "ok", "config", "index"])
        self.assertEqual(document["index"], {"present": False, "state": "not_built"})
        self.assertEqual(document["config"]["source_root"], self.source)
        self.assertEqual(document["config"]["provenance"]["source.root"], "file")

    def test_text_reports_config_and_index(self):
        config = self.write_config()

        exit_code, stdout, stderr = run_cli(["status", "--config", config], self.environment)

        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertIn(f"source root: {self.source} (file)", stdout)
        self.assertIn("index state: not_built", stdout)

    def test_does_not_create_the_state_dir(self):
        config = self.write_config()

        run_cli(["status", "--config", config], self.environment)
        run_cli(["status", "--json", "--config", config], self.environment)

        self.assertFalse(os.path.lexists(os.path.join(self.root, "state")))


class FailClosedTest(CliWorkspace):
    """Every case must exit 3 (or 9) with a JSON error document / a text error on stderr."""

    def assert_fails(self, config_path, expected_code, expected_exit, fragment, environment=None):
        environment = environment or self.environment
        exit_code, stdout, stderr = run_cli(["status", "--json", "--config", config_path], environment)
        document = json.loads(stdout)
        self.assertEqual(exit_code, expected_exit, stdout)
        self.assertEqual(document["error"]["code"], expected_code)
        self.assertIn(fragment, document["error"]["message"])
        self.assertEqual(stderr, "")
        text_exit, text_stdout, text_stderr = run_cli(["status", "--config", config_path], environment)
        self.assertEqual(text_exit, expected_exit)
        self.assertEqual(text_stdout, "")
        self.assertTrue(text_stderr.startswith(f"error: {expected_code}: "), text_stderr)

    def assert_config_invalid(self, config_path, fragment):
        self.assert_fails(config_path, "CONFIG_INVALID", 3, fragment)

    def test_missing_config_file(self):
        self.assert_config_invalid(os.path.join(self.root, "missing.toml"), "not found")

    def test_no_config_discoverable(self):
        exit_code, stdout, _ = run_cli(["status", "--json"], self.environment)

        self.assertEqual(exit_code, 3)
        self.assertEqual(json.loads(stdout)["error"]["code"], "CONFIG_INVALID")
        self.assertIn("no configuration found", json.loads(stdout)["error"]["message"])

    def test_invalid_toml(self):
        self.assert_config_invalid(self.write_config("schema_version = = 1\n"), "not valid TOML")

    def test_unreadable_config_file_that_is_a_directory(self):
        self.assert_config_invalid(self.make_dir("config-dir"), "could not be read")

    def test_unknown_key_and_unknown_table(self):
        self.assert_config_invalid(self.write_config(self.config_text(extra="mystery = 1\n")), "mystery")
        self.assert_config_invalid(self.write_config(self.config_text(extra="[network]\nx = 1\n")), "network")

    def test_wrong_types(self):
        self.assert_config_invalid(self.write_config(self.config_text(extra='[scan]\nexclude = "x"\n')), "scan.exclude")
        self.assert_config_invalid(self.write_config(self.config_text(extra="[security]\nmode = 5\n")), "security.mode")

    def test_schema_version_missing_wrong_or_boolean(self):
        body = f'[source]\nroot = "{self.source}"\n'
        for header in ("", "schema_version = 2\n", "schema_version = true\n"):
            with self.subTest(header=header):
                self.assert_config_invalid(self.write_config(header + body), "schema_version")

    def test_relative_source_root(self):
        self.assert_config_invalid(self.write_config(self.config_text(source="notes")), "source.root")

    def test_source_root_missing(self):
        self.assert_config_invalid(self.write_config(self.config_text(source=os.path.join(self.root, "gone"))), "does not exist")

    def test_source_root_is_a_file(self):
        note = os.path.join(self.source, "a.md")

        self.assert_config_invalid(self.write_config(self.config_text(source=note)), "not a directory")

    @unittest.skipIf(access_ignores_permission_bits(), PERMISSION_BYPASS_REASON)
    def test_source_root_unreadable(self):
        locked = self.make_dir("locked")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o700)

        self.assert_config_invalid(self.write_config(self.config_text(source=locked)), "not readable")

    def test_state_dir_equal_to_inside_or_containing_the_source_root(self):
        for state in (self.source, os.path.join(self.source, ".state"), self.root):
            with self.subTest(state=state):
                self.assert_config_invalid(self.write_config(self.config_text(state=state)), "state.dir")

    def test_state_dir_reaching_the_source_through_a_symlink(self):
        link = os.path.join(self.root, "state-link")
        os.symlink(self.source, link)
        for state in (link, os.path.join(link, "deeper")):
            with self.subTest(state=state):
                self.assert_config_invalid(self.write_config(self.config_text(state=state)), "state.dir")

    def test_invalid_mode(self):
        self.assert_config_invalid(self.write_config(self.config_text(extra='[security]\nmode = "root"\n')), "security.mode")

    def test_agent_mode_without_a_read_only_mount_exits_nine(self):
        config = self.write_config(self.config_text(extra='[security]\nmode = "agent"\n'))
        _, stdout, _ = run_cli(["status", "--json", "--config", config], self.environment)
        if "error" not in stdout:
            self.skipTest("the temp directory itself is on a read-only mount")

        self.assert_fails(config, "SOURCE_NOT_READ_ONLY", 9, "read-only mount")


class SecretsAndSourceSafetyTest(CliWorkspace):
    SECRET = "hunter2-TOPSECRET-value"

    def secret_environment(self):
        return {
            **self.environment,
            "SECOND_BRAIN_API_TOKEN": self.SECRET,
            "AWS_SECRET_ACCESS_KEY": self.SECRET,
            "HOME": f"/home/{self.SECRET}",
        }

    def test_no_environment_value_appears_in_any_output(self):
        config = self.write_config()
        broken = self.write_config("schema_version = 7\n", name="broken.toml")
        environment = self.secret_environment()
        invocations = (
            ["doctor", "--config", config],
            ["doctor", "--json", "--config", config],
            ["doctor", "--config", broken],
            ["doctor", "--json"],
            ["doctor"],
            ["status", "--config", config],
            ["status", "--json", "--config", config],
            ["status", "--config", broken],
            ["status", "--json", "--config", broken],
            ["status", "--json"],
        )
        for argv in invocations:
            with self.subTest(argv=argv):
                _, stdout, stderr = run_cli(argv, environment, PASSING)

                self.assertNotIn(self.SECRET, stdout)
                self.assertNotIn(self.SECRET, stderr)

    def test_doctor_and_status_leave_the_source_tree_and_state_location_untouched(self):
        config = self.write_config()
        before = snapshot_tree(self.source)
        for argv in (
            ["doctor", "--config", config],
            ["doctor", "--json", "--config", config],
            ["status", "--config", config],
            ["status", "--json", "--config", config],
        ):
            run_cli(argv, self.environment, PASSING)

        self.assertEqual(snapshot_tree(self.source), before)
        self.assertFalse(os.path.lexists(os.path.join(self.root, "state")))
        self.assertFalse(os.path.lexists(os.path.join(self.root, "xdg-state")))
        self.assertEqual(sorted(os.listdir(self.source)), ["a.md", "sub"])


class InternalErrorTest(CliWorkspace):
    def raising_check(self, exception):
        def check():
            raise exception

        return [check]

    def test_an_unexpected_exception_becomes_internal_error_with_only_the_class_name(self):
        checks = self.raising_check(RuntimeError(f"boom /secret/path {self.root}"))

        exit_code, stdout, stderr = run_cli(["doctor", "--json"], self.environment, checks)

        document = json.loads(stdout)
        self.assertEqual(exit_code, 70)
        self.assertEqual(document, {"schema_version": 1, "error": {"code": "INTERNAL_ERROR", "message": "RuntimeError"}})
        self.assertEqual(stderr, "")

    def test_text_mode_reports_the_same_on_stderr_without_a_traceback(self):
        checks = self.raising_check(ZeroDivisionError("x"))

        exit_code, stdout, stderr = run_cli(["doctor"], self.environment, checks)

        self.assertEqual((exit_code, stdout), (70, ""))
        self.assertEqual(stderr, "error: INTERNAL_ERROR: ZeroDivisionError\n")

    def test_keyboard_interrupt_is_not_swallowed(self):
        with self.assertRaises(KeyboardInterrupt):
            run_cli(["doctor"], self.environment, self.raising_check(KeyboardInterrupt()))


class UsageErrorTest(CliWorkspace):
    def test_usage_errors_exit_two(self):
        for argv in (["status", "--bogus"], ["doctor", "--config"], ["bogus"], ["status", "positional"]):
            with self.subTest(argv=argv):
                with self.assertRaises(SystemExit) as caught:
                    run_cli(argv, self.environment)
                self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
