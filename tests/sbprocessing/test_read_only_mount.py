"""The processing operations against a read-only source (contract section 11, card decision D4).

HostReadOnlyMountTest is the ONLY mount-level evidence of this module and it needs a HOST OPERATOR: set
SECOND_BRAIN_TEST_RO_SOURCE to a directory on a real read-only mount that holds the synthetic golden notes (the same
variable and runbook as tests/security/test_os_read_only_boundary.py, see docs/SECURITY_TESTING.md). Without the
variable every test of that class is skipped with SKIP_REASON; with a directory that is NOT on a read-only mount the
class fails before it attempts anything. In the sandbox it SKIPS: a real read-only mount is NOT RUN here.

WeakChmodCopyTest is NOT mount-level evidence. It only shows that the operations work on a tree whose permission bits
deny writing, on a writable mount (the owner could change the bits back); it is skipped when the process is root or
bypasses permission bits. Its tests are named test_weak_* so no report can mistake them for the mount tests.
WritableCopyControlTest is a control that runs the same steps on a plain writable copy so the shared step code is
exercised on every host; it proves nothing about read-only mounts either.

The state dir is always elsewhere (a temporary directory of the test world), because on a read-only source mount the
state cannot live next to the notes.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from fs_helpers import PERMISSION_BYPASS_REASON, open_ignores_permission_bits
from sbprocessing.tree_support import ProcessingWorld
from security.cli_process import PACKAGE_SOURCE_DIRECTORY, PROJECT_ROOT, TIMEOUT_SECONDS
from security.os_denial_probe import require_read_only_mount
from security.tree_snapshot import exact_snapshot
from security.world import GOLDEN_NOTES

RO_SOURCE_VARIABLE = "SECOND_BRAIN_TEST_RO_SOURCE"
SKIP_REASON = "host operator must provide a real read-only mount (see docs/SECURITY_TESTING.md)"
ROOT_SKIP_REASON = "euid is 0: root ignores permission bits, so chmod a-w proves nothing"
HOST_CLASS = "HostReadOnlyMountTest"


def is_inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


class OperationsOnASource(ProcessingWorld):
    """Shared steps: run every operation against a source, prove nothing in it changed and the state lies elsewhere."""

    def run_every_operation(self, source):
        self.write_config(source=source)
        before = exact_snapshot(source)
        shown_first = self.show()
        recovered_first = self.recover()
        refreshed = self.refresh()
        refreshed_again = self.refresh()
        self.mark_done(sorted(self.records())[0])
        shown = self.show()
        recovered = self.recover()
        rebuilt = self.rebuild()
        self.assertEqual(exact_snapshot(source), before, "the source changed while the operations ran")
        return {
            "shown_first": shown_first, "recovered_first": recovered_first, "refreshed": refreshed,
            "refreshed_again": refreshed_again, "shown": shown, "recovered": recovered, "rebuilt": rebuilt,
        }

    def assert_the_operations_worked_and_the_state_is_elsewhere(self, source, outcome):
        self.assertFalse(outcome["shown_first"].present)
        self.assertEqual((outcome["refreshed"].changed, outcome["refreshed"].generation), (True, 1))
        self.assertGreater(outcome["refreshed"].counts.pending, 0)
        self.assertFalse(outcome["refreshed_again"].changed)
        self.assertTrue(outcome["shown"].present)
        self.assertEqual(outcome["shown"].counts.done, 1)
        self.assertEqual(outcome["recovered"].action.value, "none")
        self.assertEqual(outcome["rebuilt"].counts.done, 0)
        self.assertFalse(is_inside(self.state, source))
        self.assertTrue(os.path.isfile(self.state_path))


@unittest.skipUnless(os.environ.get(RO_SOURCE_VARIABLE), SKIP_REASON)
class HostReadOnlyMountTest(OperationsOnASource):
    @classmethod
    def setUpClass(cls):
        cls.ro_source = os.path.realpath(os.environ[RO_SOURCE_VARIABLE])
        require_read_only_mount(cls.ro_source)  # fails the class before any operation is attempted

    def test_statvfs_reports_the_source_mount_as_read_only_and_the_state_dir_as_writable(self):
        self.assertTrue(os.statvfs(self.ro_source).f_flag & os.ST_RDONLY)
        self.assertFalse(os.statvfs(self.base).f_flag & os.ST_RDONLY)

    def test_refresh_recover_rebuild_show_and_mark_done_succeed_and_write_nothing_to_the_mount(self):
        outcome = self.run_every_operation(self.ro_source)

        self.assert_the_operations_worked_and_the_state_is_elsewhere(self.ro_source, outcome)

    def test_the_state_is_written_outside_the_mount(self):
        self.run_every_operation(self.ro_source)

        self.assertTrue(is_inside(self.state_path, self.base))
        self.assertFalse(is_inside(self.state_path, self.ro_source))


class WeakChmodCopyBase(OperationsOnASource):
    def setUp(self):
        super().setUp()
        shutil.copytree(GOLDEN_NOTES, self.source, dirs_exist_ok=True)


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, ROOT_SKIP_REASON)
class WeakChmodCopyTest(WeakChmodCopyBase):
    """WEAK, in-sandbox, NOT mount-level evidence: permission bits on a writable mount (the owner can chmod back)."""

    def setUp(self):
        super().setUp()
        if open_ignores_permission_bits():
            self.skipTest(PERMISSION_BYPASS_REASON)  # e.g. CAP_DAC_OVERRIDE without being root
        self.addCleanup(self.restore_write_permission)
        self.remove_write_permission()

    def every_path(self):
        for current, directories, files in os.walk(self.source, topdown=False):
            for name in files + directories:
                path = os.path.join(current, name)
                if not os.path.islink(path):
                    yield path
        yield self.source

    def remove_write_permission(self):
        for path in self.every_path():
            os.chmod(path, os.lstat(path).st_mode & ~0o222)

    def restore_write_permission(self):
        for path in self.every_path():
            os.chmod(path, os.lstat(path).st_mode | 0o200)

    def test_weak_the_permission_bits_really_deny_a_write_into_the_source(self):
        with self.assertRaises(PermissionError):
            open(os.path.join(self.source, "must-not-exist.md"), "w").close()

    def test_weak_refresh_recover_rebuild_show_and_mark_done_work_on_a_tree_that_cannot_be_written(self):
        outcome = self.run_every_operation(self.source)

        self.assert_the_operations_worked_and_the_state_is_elsewhere(self.source, outcome)


class WritableCopyControlTest(WeakChmodCopyBase):
    """CONTROL, NOT evidence of anything about read-only mounts: the shared steps on a plain writable copy."""

    def test_control_the_shared_steps_work_on_a_writable_copy(self):
        outcome = self.run_every_operation(self.source)

        self.assert_the_operations_worked_and_the_state_is_elsewhere(self.source, outcome)


def run_host_class(environment_extra, home):
    """Run only HostReadOnlyMountTest in a child interpreter (so this module cannot recurse into itself)."""
    environment = {
        "PATH": os.defpath, "HOME": home, "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join([PACKAGE_SOURCE_DIRECTORY, os.path.join(PROJECT_ROOT, "tests")]),
        **environment_extra,
    }
    command = [sys.executable, "-B", "-W", "error", "-m", "unittest", "-v", f"sbprocessing.test_read_only_mount.{HOST_CLASS}"]
    completed = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, cwd=PROJECT_ROOT)
    return completed.returncode, completed.stdout + completed.stderr


class SkipContractTest(unittest.TestCase):
    """The host class must skip with its exact reason without the operator's mount, and refuse a directory that is not one."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.scratch = temporary.name

    def test_the_variable_name_and_the_skip_reason_are_the_documented_ones(self):
        self.assertEqual(RO_SOURCE_VARIABLE, "SECOND_BRAIN_TEST_RO_SOURCE")
        self.assertEqual(SKIP_REASON, "host operator must provide a real read-only mount (see docs/SECURITY_TESTING.md)")

    def test_the_security_testing_document_names_the_variable_the_reason_points_to(self):
        with open(os.path.join(PROJECT_ROOT, "docs", "SECURITY_TESTING.md"), encoding="utf-8") as handle:
            self.assertIn(RO_SOURCE_VARIABLE, handle.read())

    def test_without_the_variable_every_host_test_is_skipped_with_the_exact_reason(self):
        expected = unittest.defaultTestLoader.loadTestsFromTestCase(HostReadOnlyMountTest).countTestCases()

        returncode, output = run_host_class({}, self.scratch)

        self.assertGreaterEqual(expected, 3)
        self.assertEqual(output.count(f"skipped '{SKIP_REASON}'"), expected, output)
        self.assertEqual(returncode, 0, output)

    def test_an_empty_variable_counts_as_unset(self):
        returncode, output = run_host_class({RO_SOURCE_VARIABLE: ""}, self.scratch)

        self.assertIn(f"skipped '{SKIP_REASON}'", output)
        self.assertEqual(returncode, 0, output)

    def test_a_directory_that_is_not_a_read_only_mount_is_refused_before_any_operation(self):
        writable = os.path.join(self.scratch, "not-a-mount")
        shutil.copytree(GOLDEN_NOTES, writable)
        before = exact_snapshot(writable)

        returncode, output = run_host_class({RO_SOURCE_VARIABLE: writable}, self.scratch)

        self.assertNotEqual(returncode, 0, output)
        self.assertIn("not on a read-only mount", output)
        self.assertEqual(exact_snapshot(writable), before)

    def test_the_weak_tests_cannot_be_mistaken_for_mount_evidence(self):
        for case in (WeakChmodCopyTest,):
            names = unittest.defaultTestLoader.getTestCaseNames(case)
            self.assertGreaterEqual(len(names), 2)
            self.assertTrue(all(name.startswith("test_weak_") for name in names), names)
            self.assertIn("NOT mount-level evidence", case.__doc__)
        for case in (WritableCopyControlTest,):
            self.assertTrue(all(name.startswith("test_control_") for name in unittest.defaultTestLoader.getTestCaseNames(case)))
            self.assertIn("NOT evidence", case.__doc__)
        host_names = unittest.defaultTestLoader.getTestCaseNames(HostReadOnlyMountTest)
        self.assertFalse([name for name in host_names if "weak" in name or "control" in name])


if __name__ == "__main__":
    unittest.main()
