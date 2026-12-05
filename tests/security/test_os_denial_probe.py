"""The probe that the host-operator mount test relies on must itself tell denial from success.

Negative variant: on an ordinary writable copy every operation succeeds, so the probe reports no denial and
the mount test (which demands EROFS everywhere) would fail there instead of passing vacuously.
"""

import errno
import os
import shutil
import tempfile
import unittest

from .world import GOLDEN_NOTES
from .os_denial_probe import (
    MINIMUM_EXISTING_FILES,
    OPERATIONS,
    attempt_changes,
    describe,
    regular_files_below,
    require_read_only_mount,
)



class DenialProbeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.copy = os.path.join(temporary.name, "notes")
        shutil.copytree(GOLDEN_NOTES, self.copy)

    def test_the_golden_notes_offer_enough_victims_for_the_destructive_operations(self):
        self.assertGreaterEqual(len(regular_files_below(self.copy)), MINIMUM_EXISTING_FILES)

    def test_on_a_writable_copy_no_operation_is_denied(self):
        outcome = attempt_changes(self.copy, regular_files_below(self.copy))

        self.assertEqual(outcome, {name: None for name in OPERATIONS})

    def test_a_writable_copy_really_changed_which_proves_the_operations_are_not_no_ops(self):
        victims = regular_files_below(self.copy)

        attempt_changes(self.copy, victims)

        names = set(os.listdir(self.copy))
        self.assertTrue({"second-brain-ro-probe-new", "second-brain-ro-probe-dir", "second-brain-ro-probe-link"} <= names)
        self.assertFalse(os.path.exists(victims[2]))  # unlinked
        self.assertTrue(os.path.exists(victims[3] + ".second-brain-ro-probe-moved"))  # renamed

    def test_a_missing_victim_is_reported_as_the_errno_not_as_success(self):
        victims = regular_files_below(self.copy)
        os.remove(victims[2])

        outcome = attempt_changes(self.copy, victims)

        self.assertEqual(outcome["unlink"], errno.ENOENT)

    def test_too_few_victims_is_rejected_loudly(self):
        with self.assertRaises(ValueError):
            attempt_changes(self.copy, regular_files_below(self.copy)[:3])

    def test_describe_names_the_errno_or_success(self):
        self.assertEqual(describe({"create": errno.EROFS, "chmod": None}), "create=EROFS, chmod=succeeded")

    def test_a_directory_on_a_writable_filesystem_is_refused_as_a_mount_proof(self):
        with self.assertRaises(AssertionError) as caught:
            require_read_only_mount(self.copy)

        self.assertIn("not on a read-only mount", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
