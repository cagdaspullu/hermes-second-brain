import contextlib
import io
import os
import platform
import sqlite3
import tempfile
import unittest
from unittest import mock

from hermes_second_brain.cli import main
from hermes_second_brain.doctor import CheckResult
from hermes_second_brain.sqlite_fts5 import check_fts5


def run_cli(argv, checks):
    """Run the CLI with no config variables and an empty HOME, so no real default config is discoverable."""
    stdout = io.StringIO()
    with tempfile.TemporaryDirectory() as empty_home, mock.patch.dict(os.environ, {"HOME": empty_home}):
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            exit_code = main(argv, checks=checks, environment={})
    return exit_code, stdout.getvalue()


def connect_that_fails():
    raise sqlite3.OperationalError("unable to open database file")


class DoctorCommandTest(unittest.TestCase):
    def test_exits_zero_and_reports_each_passing_check(self):
        exit_code, output = run_cli(["doctor"], [lambda: CheckResult("fts5", True, "SQLite 9.9")])

        self.assertEqual(exit_code, 0)
        self.assertEqual(output, "ok    fts5: SQLite 9.9\n")

    def test_exits_nonzero_and_reports_failing_check(self):
        exit_code, output = run_cli(["doctor"], [lambda: CheckResult("fts5", False, "no such module: fts5")])

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "FAIL  fts5: no such module: fts5\n")

    def test_reports_failure_without_traceback_when_connecting_raises(self):
        exit_code, output = run_cli(["doctor"], [lambda: check_fts5(connect=connect_that_fails)])

        self.assertEqual(exit_code, 1)
        self.assertEqual(
            output,
            f"FAIL  fts5: unable to open database file; Python {platform.python_version()}\n",
        )

    def test_requires_a_command(self):
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as exit_info:
            main([], checks=[])

        self.assertEqual(exit_info.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
