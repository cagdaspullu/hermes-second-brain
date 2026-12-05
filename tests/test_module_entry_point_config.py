import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from cli_harness import CliWorkspace

SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src"
CANARY = "canary-value-8c1f2e"


class ModuleEntryPointConfigTest(CliWorkspace):
    """End-to-end through the module entry point: real process, real sqlite, real filesystem."""

    def run_module(self, *args):
        environment = dict(self.environment, PYTHONPATH=str(SOURCE_ROOT), SECOND_BRAIN_ENV_CANARY=CANARY)
        command = [sys.executable, "-B", "-W", "error", "-m", "hermes_second_brain", *args]
        return subprocess.run(command, capture_output=True, text=True, env=environment)

    def test_status_json_succeeds_end_to_end(self):
        config = self.write_config()

        completed = self.run_module("status", "--json", "--config", config)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        document = json.loads(completed.stdout)
        self.assertEqual(document["index"], {"present": False, "state": "not_built"})
        self.assertEqual(document["config"]["source_root"], self.source)
        self.assertEqual(completed.stderr, "")
        self.assertFalse(os.path.lexists(os.path.join(self.root, "state")))

    def test_doctor_with_config_reports_real_fts5_and_the_source_root(self):
        config = self.write_config()

        completed = self.run_module("doctor", "--json", "--config", config)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        checks = {c["name"]: c for c in json.loads(completed.stdout)["checks"]}
        self.assertEqual(sorted(checks), ["config", "fts5", "source_root"])
        self.assertTrue(all(c["ok"] for c in checks.values()))

    def test_status_with_a_missing_config_exits_three_with_a_json_error_and_no_env_value(self):
        completed = self.run_module("status", "--json", "--config", os.path.join(self.root, "missing.toml"))

        self.assertEqual(completed.returncode, 3)
        self.assertEqual(json.loads(completed.stdout)["error"]["code"], "CONFIG_INVALID")
        self.assertNotIn(CANARY, completed.stdout + completed.stderr)
        self.assertEqual(completed.stderr, "")

    def test_status_without_json_reports_errors_on_stderr_only(self):
        completed = self.run_module("status", "--config", os.path.join(self.root, "missing.toml"))

        self.assertEqual(completed.returncode, 3)
        self.assertEqual(completed.stdout, "")
        self.assertTrue(completed.stderr.startswith("error: CONFIG_INVALID: "))

    def test_a_usage_error_exits_two(self):
        completed = self.run_module("status", "--nope")

        self.assertEqual(completed.returncode, 2)


if __name__ == "__main__":
    unittest.main()
