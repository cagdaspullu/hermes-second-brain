"""Hardlinks inside the source root: an accepted, documented property (AD-5), not a sandbox.

Decision: a regular file with more than one link is an ordinary note. It is indexed like any other file
and, because a hardlink to a file outside the root exposes that file's content to the indexer, the real
mitigation is a dedicated read-only source mount (agent mode), not a scanner rule. Linux
fs.protected_hardlinks limits who can create such links and a hardlink cannot span mounts. These tests
pin the behaviour: the link is indexed, never written or modified, and removing the link from the source
does not touch the other inode.
"""

import json
import os
import unittest

from hermes_second_brain.adapters.sqlite_index_dump import dump_logical_index

from .cli_process import run_cli
from .tree_snapshot import exact_snapshot
from .world import SecurityWorld

LINKED_NOTE = "linked-in.md"
OUTSIDE_NAME = "HARDLINK-TARGET-name-77a1c0.md"
OUTSIDE_TEXT = "# hardlinked\n\nHARDLINK-CONTENT-77a1c0 is shared by two names\n"


class HardlinkBehaviorTest(SecurityWorld):
    def setUp(self):
        super().setUp()
        self.write_note("a.md", "# alpha\n\nalpha\n")
        self.outside_file = self.write_outside(OUTSIDE_NAME, OUTSIDE_TEXT)
        self.link = os.path.join(self.source, LINKED_NOTE)
        try:
            os.link(self.outside_file, self.link)
        except OSError as error:
            self.skipTest(f"hard links cannot be created here: {error.strerror}")

    def indexed_notes(self):
        dumped = dump_logical_index(os.path.join(self.state, "index", "index.sqlite3"))
        return {path: text for _, path, _, _, _, text in dumped["chunks"]}

    def test_the_hardlink_is_an_ordinary_note_that_is_indexed(self):
        self.assertEqual(run_cli(self, "index")[0], 0)

        notes = self.indexed_notes()

        self.assertIn(LINKED_NOTE, notes)
        self.assertIn("HARDLINK-CONTENT-77a1c0", notes[LINKED_NOTE])
        self.assertEqual(os.stat(self.link).st_nlink, 2)

    def test_search_finds_the_hardlinked_content_by_its_in_root_name_only(self):
        run_cli(self, "index")

        _, stdout, _ = run_cli(self, "search", "--", "HARDLINK-CONTENT-77a1c0")

        results = json.loads(stdout)["results"]
        self.assertEqual([result["source_path"] for result in results], [LINKED_NOTE])
        self.assertNotIn(OUTSIDE_NAME, stdout)
        self.assertNotIn(self.outside, stdout)

    def test_no_command_writes_either_name_of_the_shared_inode(self):
        source_before = exact_snapshot(self.source)
        outside_before = exact_snapshot(self.outside)

        for command in ("doctor", "status", "index", "status", "search"):
            run_cli(self, command, *(("--", "alpha") if command == "search" else ()))

        self.assertEqual(exact_snapshot(self.source), source_before)
        self.assertEqual(exact_snapshot(self.outside), outside_before)

    def test_deleting_the_link_from_the_source_leaves_the_other_inode_untouched(self):
        inode = os.stat(self.outside_file).st_ino
        run_cli(self, "index")

        os.remove(self.link)

        survivor = os.stat(self.outside_file)
        self.assertEqual((survivor.st_ino, survivor.st_nlink), (inode, 1))
        with open(self.outside_file, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), OUTSIDE_TEXT)
        status = json.loads(run_cli(self, "status")[1])
        self.assertEqual(status["index"]["deleted"], 1)
        self.assertEqual(run_cli(self, "index")[0], 0)
        self.assertNotIn(LINKED_NOTE, self.indexed_notes())


if __name__ == "__main__":
    unittest.main()
