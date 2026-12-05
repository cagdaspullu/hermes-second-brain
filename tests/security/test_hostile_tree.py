"""The hostile tree builder adapts to what the filesystem can hold and says what it left out.

A filesystem that refuses non-UTF-8 file names (APFS: EILSEQ) cannot hold the raw-name note. Then that one
kind is recorded in CreatedTree.skipped with the precise reason, every other kind is still created exactly as
on Linux, and the tests that depend on the bad name derive their expectations from the created tree.
"""

import os
import unittest

from fs_helpers import rejecting_raw_names

from .hostile_tree import NON_UTF8_NAME, build_hostile_tree
from .test_source_immutability import EXPECTED_HOSTILE_KINDS
from .world import SecurityWorld

NON_UTF8_KIND = "non-utf8-name"
KINDS_EVERY_FILESYSTEM_CAN_HOLD = EXPECTED_HOSTILE_KINDS - {NON_UTF8_KIND}


class HostileTreeOnASimulatedRejectingFilesystemTest(SecurityWorld):
    """Only the creation of the raw name is made to fail (errno EILSEQ), and only while the tree is built."""

    def build(self):
        with rejecting_raw_names():
            return build_hostile_tree(self)

    def test_building_the_tree_does_not_raise_and_records_the_precise_reason_for_the_missing_kind(self):
        created = self.build()

        self.assertEqual(list(created.skipped), [NON_UTF8_KIND])
        self.assertIn("this filesystem rejects non-UTF-8 file names (errno ", created.skipped[NON_UTF8_KIND])
        self.assertIn("EILSEQ", created.skipped[NON_UTF8_KIND])

    def test_the_kind_is_neither_created_nor_expected_and_the_name_does_not_exist(self):
        created = self.build()

        self.assertNotIn(NON_UTF8_KIND, created.kinds)
        self.assertFalse(created.has(NON_UTF8_KIND))
        self.assertFalse(created.expects_bad_name)
        self.assertFalse(os.path.lexists(os.path.join(os.fsencode(self.source), NON_UTF8_NAME)))

    def test_every_other_kind_is_still_created_exactly_as_on_linux(self):
        created = self.build()

        self.assertGreaterEqual(set(created.kinds), KINDS_EVERY_FILESYSTEM_CAN_HOLD)
        for kind, relative in created.kinds.items():
            with self.subTest(kind=kind):
                self.assertTrue(os.path.lexists(os.path.join(os.fsencode(self.source), os.fsencode(relative))))


class HostileTreeOnThisFilesystemTest(SecurityWorld):
    def test_a_non_utf8_name_is_part_of_the_hostile_tree_when_the_filesystem_can_hold_one(self):
        created = build_hostile_tree(self)
        if NON_UTF8_KIND in created.skipped:
            self.skipTest(created.skipped[NON_UTF8_KIND])

        self.assertTrue(created.has(NON_UTF8_KIND))
        self.assertTrue(created.expects_bad_name)
        self.assertEqual(created.skipped, {})
        self.assertTrue(os.path.lexists(os.path.join(os.fsencode(self.source), NON_UTF8_NAME)))

    def test_every_kind_other_than_the_non_utf8_name_is_created_on_every_filesystem(self):
        created = build_hostile_tree(self)

        self.assertGreaterEqual(set(created.kinds), KINDS_EVERY_FILESYSTEM_CAN_HOLD)
        self.assertLessEqual(set(created.skipped), {NON_UTF8_KIND})


if __name__ == "__main__":
    unittest.main()
