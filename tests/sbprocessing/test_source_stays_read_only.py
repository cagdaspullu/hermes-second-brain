"""The source tree stays byte-identical (listing, types, sha256, modes, mtimes, inodes) under every operation.

`exact_snapshot` is the P1 security helper; its sensitivity is proven in `security/test_tree_snapshot`, and here
once more through this module's own wrapper, so a green result cannot come from a blind check.
"""

import os
import unittest

from hermes_second_brain.usecases.check_config import CheckConfigRequest
from sbprocessing.tree_support import ProcessingWorld, read_bytes, source_reads, write_bytes
from security.hostile_tree import build_hostile_tree, build_normal_tree
from security.tree_snapshot import exact_snapshot


class ReadOnlyWorld(ProcessingWorld):
    def assert_source_unchanged_by(self, operation):
        before = exact_snapshot(self.source)
        outcome = operation()
        self.assertEqual(before, exact_snapshot(self.source))
        return outcome

    def run_every_operation(self):
        """All five operations, each with the source compared before and after it; a failure to refresh is a test failure."""
        self.assert_source_unchanged_by(self.show)
        self.assert_source_unchanged_by(self.recover)
        self.assert_source_unchanged_by(self.refresh)
        self.assert_source_unchanged_by(self.refresh)
        self.assert_source_unchanged_by(lambda: self.mark_done("a.md"))
        self.assert_source_unchanged_by(self.show)
        self.assert_source_unchanged_by(self.recover)
        self.assert_source_unchanged_by(self.rebuild)
        self.assert_source_unchanged_by(self.rebuild)


class NormalTreeTest(ReadOnlyWorld):
    def test_no_operation_changes_a_normal_source_tree(self):
        build_normal_tree(self)

        self.run_every_operation()

        self.assertEqual({"a.md", "sub/b.md", "sub/deep/c.markdown"}, set(self.statuses()))


class HostileTreeTest(ReadOnlyWorld):
    def test_no_operation_changes_a_hostile_source_tree(self):
        created = build_hostile_tree(self)

        self.run_every_operation()

        statuses = self.statuses()
        self.assertEqual("pending", statuses["normal.md"])
        self.assertEqual("pending", statuses["a.md"])
        self.assertTrue(set(created.kinds) >= {"fifo", "file-symlink", "hardlink"})  # the tree really is hostile
        for linked in ("link-file.md", "escape.md", "absolute-escape.md", "pipe.md"):
            with self.subTest(entry=linked):
                self.assertNotIn(linked, statuses)  # links and special files are never followed, never recorded

    def test_the_bad_file_name_is_blocked_where_the_filesystem_can_hold_one(self):
        created = build_hostile_tree(self)

        self.refresh()

        blocked = {path: record.reason for path, record in self.records().items() if record.status.value == "blocked"}
        self.assertEqual({"bad_name"} if created.expects_bad_name else set(), set(blocked.values()))

    def test_a_canary_outside_the_source_is_never_recorded(self):
        build_hostile_tree(self)
        outside_before = exact_snapshot(self.outside)

        self.refresh()

        self.assertFalse(any("CANARY" in path for path in self.records()))
        self.assertNotIn("CANARY", self.state_bytes().decode("ascii"))
        self.assertEqual(outside_before, exact_snapshot(self.outside))


class ReadsOfTheSourceTest(ReadOnlyWorld):
    """Only refresh and rebuild may read the source; the other three never open or list anything inside it."""

    def setUp(self):
        super().setUp()
        build_normal_tree(self)
        self.refresh()

    def reads_of(self, operation):
        with source_reads(self.source) as hits:
            operation()
        return hits

    def configuration_check_reads(self):
        """What the P1 configuration check alone looks at (it lists the source root once)."""
        check_config = self.processing.refresh_state._check_config
        return self.reads_of(lambda: check_config.require(CheckConfigRequest(self.config)))

    def test_show_recover_and_mark_done_read_no_more_than_the_configuration_check(self):
        baseline = self.configuration_check_reads()
        self.assertEqual([("os.scandir", ".")], baseline)  # the baseline itself is observed, not assumed

        self.assertEqual(baseline, self.reads_of(self.show))
        self.assertEqual(baseline, self.reads_of(self.recover))
        self.assertEqual(baseline, self.reads_of(lambda: self.mark_done("a.md")))

    def test_refresh_does_read_the_notes(self):
        hits = self.reads_of(self.refresh)

        self.assertIn(("open", "a.md"), hits)  # the watcher is not blind
        self.assertIn(("open", "b.md"), hits)

    def test_rebuild_reads_the_notes(self):
        hits = self.reads_of(self.rebuild)

        self.assertIn(("open", "a.md"), hits)


class TheSnapshotCheckIsNotBlindTest(ReadOnlyWorld):
    def setUp(self):
        super().setUp()
        build_normal_tree(self)

    def refresh_then(self, tamper):
        def operation():
            self.refresh()
            tamper()

        return operation

    def assert_check_fails(self, tamper):
        with self.assertRaises(AssertionError):
            self.assert_source_unchanged_by(self.refresh_then(tamper))

    def test_a_new_file_in_the_source_is_caught(self):
        self.assert_check_fails(lambda: write_bytes(self.note("injected.md"), b"x"))

    def test_changed_bytes_are_caught(self):
        self.assert_check_fails(lambda: write_bytes(self.note("a.md"), read_bytes(self.note("a.md")) + b"x"))

    def test_a_changed_mtime_alone_is_caught(self):
        self.assert_check_fails(lambda: os.utime(self.note("a.md"), (1_000_000, 1_000_000)))

    def test_a_changed_mode_alone_is_caught(self):
        self.assert_check_fails(lambda: os.chmod(self.note("a.md"), 0o600))

    def test_a_removed_file_is_caught(self):
        self.assert_check_fails(lambda: os.unlink(self.note("sub/b.md")))

    def test_an_untouched_source_passes_the_same_check(self):
        self.assert_source_unchanged_by(self.refresh)


if __name__ == "__main__":
    unittest.main()
