import contextlib
import io
import unittest

from hermes_second_brain import __version__
from hermes_second_brain.cli import main


class VersionOutputTest(unittest.TestCase):
    def test_version_flag_prints_program_name_and_package_version(self):
        stdout = io.StringIO()

        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as exit_info:
            main(["--version"])

        self.assertEqual(exit_info.exception.code, 0)
        self.assertEqual(stdout.getvalue(), f"second-brain {__version__}\n")


if __name__ == "__main__":
    unittest.main()
