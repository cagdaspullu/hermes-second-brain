"""The exact tree snapshot must notice every kind of change a read-only command must never make.

These are the negative variants for the immutability proofs: a snapshot that cannot see a change would
make "source is byte-identical" vacuous.
"""

import os
import unittest

from .tree_snapshot import exact_snapshot
from .world import SecurityWorld


class ExactSnapshotSensitivityTest(SecurityWorld):
    def setUp(self):
        super().setUp()
        self.write_note("a.md", "alpha\n")
        os.makedirs(os.path.join(self.source, "dir"))
        os.symlink("a.md", os.path.join(self.source, "link.md"))
        self.before = exact_snapshot(self.source)

    def assert_changed(self):
        self.assertNotEqual(exact_snapshot(self.source), self.before)

    def test_identical_tree_gives_an_identical_snapshot(self):
        self.assertEqual(exact_snapshot(self.source), self.before)

    def test_notices_changed_content_of_the_same_size(self):
        self.write_note("a.md", "omega\n")
        self.assert_changed()

    def test_notices_a_new_file(self):
        self.write_note("b.md", "x")
        self.assert_changed()

    def test_notices_a_removed_file(self):
        os.remove(os.path.join(self.source, "a.md"))
        self.assert_changed()

    def test_notices_a_rename(self):
        os.rename(os.path.join(self.source, "a.md"), os.path.join(self.source, "z.md"))
        self.assert_changed()

    def test_notices_a_mode_change(self):
        os.chmod(os.path.join(self.source, "a.md"), 0o600)
        self.assert_changed()

    def test_notices_an_mtime_only_change(self):
        os.utime(os.path.join(self.source, "a.md"), ns=(1, 1))
        self.assert_changed()

    def test_notices_a_retargeted_symlink(self):
        os.remove(os.path.join(self.source, "link.md"))
        os.symlink("elsewhere", os.path.join(self.source, "link.md"))
        self.assert_changed()

    def test_notices_a_change_of_the_root_itself(self):
        os.utime(self.source, ns=(1, 1))
        self.assert_changed()

    def test_notices_a_new_hard_link_to_an_existing_file(self):
        os.link(os.path.join(self.source, "a.md"), os.path.join(self.source, "hard.md"))
        self.assert_changed()

    def test_does_not_follow_symlinks_to_directories(self):
        os.symlink(self.outside, os.path.join(self.source, "out"))
        before = exact_snapshot(self.source)
        self.write_outside("later.md", "x")

        self.assertEqual(exact_snapshot(self.source), before)


if __name__ == "__main__":
    unittest.main()
