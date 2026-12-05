"""OS-denial proofs for the skill adapters (WV2-4). Evidence: CPython 3.11.18 sandbox only; real modes on a real filesystem.

Permission bits mean nothing to a process that bypasses them (root or CAP_DAC_OVERRIDE), so these tests SKIP there and
`DroppedCapabilitiesRerunTest` re-runs this module under `setpriv` with every capability dropped, as the other
permission tests of the lifecycle folder do.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode

from lifecycle.wv2_skill_fakes import GOOD_BYTES
from lifecycle.wv2_skill_fs_support import CANARY_TEXT, OTHER_BYTES, World, names, read_file, write_file

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def process_bypasses_permissions():
    with tempfile.TemporaryDirectory() as holder:
        locked = os.path.join(holder, "locked")
        os.mkdir(locked, 0o500)
        try:
            with open(os.path.join(locked, "probe"), "wb"):
                return True
        except PermissionError:
            return False
        finally:
            os.chmod(locked, 0o700)


BYPASS = process_bypasses_permissions()
SETPRIV = shutil.which("setpriv")
NEEDS_PERMISSIONS = unittest.skipIf(
    BYPASS, "this process bypasses permission bits (CAP_DAC_OVERRIDE or root); the same tests run under setpriv in DroppedCapabilitiesRerunTest"
)


@NEEDS_PERMISSIONS
class DeniedByTheOperatingSystemTest(unittest.TestCase):
    def setUp(self):
        self.world = World(self)

    def lock(self, path, mode):
        original = os.lstat(path).st_mode & 0o7777
        os.chmod(path, mode)
        self.addCleanup(os.chmod, path, original)

    def assert_io_error(self, **kwargs):
        error = self.world.error_of(self, **kwargs)

        self.assertEqual(error.code, ErrorCode.IO_ERROR)
        self.assertEqual(error.code.value, "IO_ERROR")
        self.assertNotIn(self.world.root, error.message)
        return error

    def test_an_unreadable_directory_mode_000_is_an_io_error_and_nothing_is_created(self):
        self.lock(self.world.dir, 0o000)

        self.assert_io_error()

        os.chmod(self.world.dir, 0o755)
        self.assertEqual(names(self.world.dir), [])

    def test_a_read_only_directory_mode_0555_is_an_io_error_and_no_temp_file_or_directory_is_left(self):
        self.lock(self.world.dir, 0o555)

        self.assert_io_error()

        os.chmod(self.world.dir, 0o755)
        self.assertEqual(names(self.world.dir), [])

    def test_a_dry_run_on_a_read_only_directory_still_works_because_it_writes_nothing(self):
        self.lock(self.world.dir, 0o555)

        response = self.world.run(dry_run=True)

        self.assertEqual((response.action, response.created_dir), (rules.ACTION_WOULD_INSTALL, True))

    def test_a_read_only_second_brain_directory_is_an_io_error_and_stays_empty(self):
        os.mkdir(self.world.subdir)
        self.lock(self.world.subdir, 0o555)

        self.assert_io_error()

        os.chmod(self.world.subdir, 0o755)
        self.assertEqual(names(self.world.subdir), [])

    def test_an_unreadable_target_is_an_io_error_and_the_file_is_untouched(self):
        os.mkdir(self.world.subdir)
        write_file(self.world.target, GOOD_BYTES, 0o000)

        self.assert_io_error()

        os.chmod(self.world.target, 0o644)
        self.assertEqual(read_file(self.world.target), GOOD_BYTES)
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])

    def test_an_unreadable_second_brain_directory_is_an_io_error(self):
        os.mkdir(self.world.subdir)
        write_file(self.world.target, OTHER_BYTES)
        self.lock(self.world.subdir, 0o000)

        self.assert_io_error()

    def test_the_skill_directory_itself_is_never_opened_or_listed_so_a_write_and_search_only_mode_is_enough(self):
        self.lock(self.world.dir, 0o311)

        response = self.world.run()

        self.assertEqual(response.action, rules.ACTION_INSTALLED)
        os.chmod(self.world.dir, 0o755)
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])

    def test_a_canary_in_a_read_only_directory_is_untouched_by_the_refusal(self):
        canary = write_file(os.path.join(self.world.dir, "canary"), CANARY_TEXT, 0o600)
        self.lock(self.world.dir, 0o555)
        before = os.lstat(canary)

        self.assert_io_error()

        after = os.lstat(canary)
        self.assertEqual((after.st_ino, after.st_mtime_ns, after.st_mode), (before.st_ino, before.st_mtime_ns, before.st_mode))


class DroppedCapabilitiesRerunTest(unittest.TestCase):
    @unittest.skipUnless(BYPASS, "this process does not bypass permission bits: the tests above already ran for real")
    @unittest.skipUnless(SETPRIV, "setpriv is not installed: the permission tests cannot be run with capabilities dropped here")
    def test_the_permission_tests_pass_when_this_module_is_run_with_every_capability_dropped(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src", "HOME": tempfile.gettempdir()}
        argv = [SETPRIV, "--inh-caps=-all", "--ambient-caps=-all", sys.executable, "-B", "-W", "error", "-m", "unittest", "discover",
                "-s", "tests/lifecycle", "-t", "tests", "-p", "test_wv2_skill_adapter_permissions.py", "-v"]

        result = subprocess.run(argv, cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=300)

        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        lines = [line for line in result.stderr.splitlines() if " ... " in line]
        skipped = [line for line in lines if " skipped " in line or line.endswith("skipped")]
        self.assertEqual(len(skipped), 1, "only this rerun test itself is skipped in the unprivileged run: " + "\n".join(skipped))
        self.assertGreaterEqual(len([line for line in lines if line.endswith(" ... ok")]), 8, result.stderr[-1500:])
        self.assertIn("test_a_read_only_directory_mode_0555_is_an_io_error_and_no_temp_file_or_directory_is_left", result.stderr)
        self.assertIn("test_the_skill_directory_itself_is_never_opened_or_listed_so_a_write_and_search_only_mode_is_enough", result.stderr)


if __name__ == "__main__":
    unittest.main()
