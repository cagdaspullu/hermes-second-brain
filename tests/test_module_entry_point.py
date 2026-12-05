import os
import platform
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src"
LOCATING_VARIABLES = ("SECOND_BRAIN_CONFIG", "XDG_CONFIG_HOME", "XDG_STATE_HOME")


def hermetic_environment(empty_home):
    """The caller's environment minus anything that could locate a real config or state directory."""
    inherited = {name: value for name, value in os.environ.items() if name not in LOCATING_VARIABLES}
    return {**inherited, "HOME": empty_home, "PYTHONPATH": str(SOURCE_ROOT)}


class ModuleEntryPointTest(unittest.TestCase):
    def run_module(self, *args):
        with tempfile.TemporaryDirectory() as empty_home:
            return subprocess.run(
                [sys.executable, "-m", "hermes_second_brain", *args],
                capture_output=True,
                text=True,
                env=hermetic_environment(empty_home),
            )

    def test_doctor_succeeds_end_to_end_with_real_sqlite(self):
        completed = self.run_module("doctor")

        self.assertEqual(completed.returncode, 0, completed.stderr)
        expected = f"ok    fts5: SQLite {sqlite3.sqlite_version}; Python {platform.python_version()}\n"
        self.assertEqual(completed.stdout, expected)


if __name__ == "__main__":
    unittest.main()
