"""End to end: doctor, status, index and search leave the source tree byte-identical.

Every command runs through the real entry point (python -m hermes_second_brain) in a child process.
The snapshot (types, SHA-256 or link target, modes, mtimes, inodes, link counts) is taken with
exact_snapshot, whose sensitivity is proven in test_tree_snapshot. Reads change atime only, which the
snapshot deliberately does not include.
"""

import os
import unittest

from fs_helpers import rejecting_raw_names

from .cli_process import run_cli
from .hostile_tree import build_hostile_tree, build_normal_tree
from .tree_snapshot import exact_snapshot
from .world import SecurityWorld

INDEX_COMPLETE_EXIT = 0
INDEX_INCOMPLETE_EXIT = 10
EXPECTED_HOSTILE_KINDS = {
    "file-symlink", "dir-symlink", "dangling-symlink", "symlink-cycle", "self-dir-symlink",
    "outside-file-symlink", "outside-dir-symlink", "absolute-outside-symlink", "fifo", "hidden-dir",
    "archive-dir", "odd-name", "leading-dash-name", "long-name", "unicode-name", "hardlink",
    "non-utf8-name",
}
NON_UTF8_KIND = "non-utf8-name"


def expected_kinds(created):
    """Every hostile kind, except the non-UTF-8 name where the filesystem refused to hold one."""
    return EXPECTED_HOSTILE_KINDS - set(created.skipped)


def expected_index_exit(created):
    return INDEX_INCOMPLETE_EXIT if created.expects_bad_name else INDEX_COMPLETE_EXIT


class RunsEveryCommand:
    """Mixin for a SecurityWorld test: run every command and compare the source tree before and after."""

    def run_all_commands(self):
        """Run every command twice (the second index rebuilds an existing index); return exit codes by name."""
        exits = {}
        for round_number in (1, 2):
            exits[f"doctor{round_number}"] = run_cli(self, "doctor")[0]
            exits[f"status-before-index{round_number}"] = run_cli(self, "status")[0]
            exits[f"index{round_number}"] = run_cli(self, "index")[0]
            exits[f"status{round_number}"] = run_cli(self, "status")[0]
            exits[f"search{round_number}"] = run_cli(self, "search", "--", "alpha")[0]
            exits[f"search-text{round_number}"] = run_cli(self, "search", "--", "alpha", json_mode=False)[0]
        return exits

    def assert_source_unchanged_by_all_commands(self):
        before = exact_snapshot(self.source)
        exits = self.run_all_commands()
        self.assertEqual(exact_snapshot(self.source), before)
        return exits


class SourceImmutabilityTest(RunsEveryCommand, SecurityWorld):
    def test_a_normal_tree_is_left_byte_identical(self):
        build_normal_tree(self)

        exits = self.assert_source_unchanged_by_all_commands()

        self.assertEqual({exits["index1"], exits["index2"]}, {INDEX_COMPLETE_EXIT})

    def test_a_hostile_tree_is_left_byte_identical(self):
        created = build_hostile_tree(self)

        exits = self.assert_source_unchanged_by_all_commands()

        self.assertEqual({exits["index1"], exits["index2"]}, {expected_index_exit(created)})  # the bad file name is reported, where one can exist

    def test_the_hostile_tree_really_contains_every_hostile_entry_kind(self):
        created = build_hostile_tree(self)

        self.assertGreaterEqual(set(created.kinds), expected_kinds(created))
        for kind, relative in created.kinds.items():
            with self.subTest(kind=kind):
                self.assertTrue(os.path.lexists(os.path.join(os.fsencode(self.source), os.fsencode(relative))))


class HostileTreeOnAFilesystemThatRejectsNonUtf8NamesTest(RunsEveryCommand, SecurityWorld):
    """The raw name is refused only while the tree is built; every command still runs for real in a child process."""

    def build_hostile_tree_without_the_non_utf8_name(self):
        with rejecting_raw_names():
            created = build_hostile_tree(self)
        self.assertFalse(created.expects_bad_name)
        return created

    def test_a_tree_without_the_non_utf8_name_is_left_byte_identical_and_indexes_completely(self):
        self.build_hostile_tree_without_the_non_utf8_name()

        exits = self.assert_source_unchanged_by_all_commands()

        self.assertEqual({exits["index1"], exits["index2"]}, {INDEX_COMPLETE_EXIT})

    def test_that_tree_holds_every_other_hostile_kind(self):
        created = self.build_hostile_tree_without_the_non_utf8_name()

        self.assertEqual(set(created.kinds) & EXPECTED_HOSTILE_KINDS, EXPECTED_HOSTILE_KINDS - {NON_UTF8_KIND})


if __name__ == "__main__":
    unittest.main()
