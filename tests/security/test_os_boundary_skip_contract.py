"""The OS-level module must skip with its exact reason without the operator's mount, and must refuse
(not pass, not change anything) when the directory it is given is not a read-only mount.

Each case runs test_os_read_only_boundary.py in a child interpreter (the child cannot recurse into this
module because it only loads that one file).
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from .cli_process import PACKAGE_SOURCE_DIRECTORY, PROJECT_ROOT, TIMEOUT_SECONDS
from . import test_os_read_only_boundary as os_module
from .tree_snapshot import exact_snapshot
from .world import GOLDEN_NOTES

OS_MODULE_FILE = "test_os_read_only_boundary.py"


def run_os_module(environment_extra, home):
    environment = {
        "PATH": os.defpath,
        "HOME": home,
        "PYTHONPATH": PACKAGE_SOURCE_DIRECTORY,
        "PYTHONDONTWRITEBYTECODE": "1",
        **environment_extra,
    }
    command = [
        sys.executable, "-B", "-W", "error", "-m", "unittest", "discover",
        "-s", os.path.join("tests", "security"), "-t", "tests", "-p", OS_MODULE_FILE, "-v",
    ]
    completed = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, cwd=PROJECT_ROOT)
    return completed.returncode, completed.stdout + completed.stderr


class OsModuleContractTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.scratch = temporary.name

    def test_the_skip_reason_is_the_documented_sentence(self):
        self.assertEqual(os_module.SKIP_REASON, "host operator must provide a real read-only mount (see docs/SECURITY_TESTING.md)")

    def test_without_the_variable_every_mount_level_test_is_skipped_with_the_exact_reason(self):
        expected = unittest.defaultTestLoader.loadTestsFromTestCase(os_module.HostReadOnlyMountTest).countTestCases()

        returncode, output = run_os_module({}, self.scratch)

        self.assertGreaterEqual(expected, 5)
        self.assertEqual(output.count(f"skipped '{os_module.SKIP_REASON}'"), expected, output)
        self.assertEqual(returncode, 0, output)

    def test_an_empty_variable_counts_as_unset(self):
        returncode, output = run_os_module({os_module.RO_SOURCE_VARIABLE: ""}, self.scratch)

        self.assertIn(f"skipped '{os_module.SKIP_REASON}'", output)
        self.assertEqual(returncode, 0, output)

    def test_a_directory_that_is_not_a_read_only_mount_is_refused_before_any_change(self):
        writable = os.path.join(self.scratch, "not-a-mount")
        shutil.copytree(GOLDEN_NOTES, writable)
        before = exact_snapshot(writable)

        returncode, output = run_os_module({os_module.RO_SOURCE_VARIABLE: writable}, self.scratch)

        self.assertNotEqual(returncode, 0, output)
        self.assertIn("not on a read-only mount", output)
        self.assertEqual(exact_snapshot(writable), before)
        self.assertNotIn("second-brain-ro-probe", " ".join(os.listdir(writable)))


if __name__ == "__main__":
    unittest.main()
