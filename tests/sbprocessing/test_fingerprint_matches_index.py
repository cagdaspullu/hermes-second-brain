"""The fingerprint of the pending state equals what the P1 index records (contract section 3).

A real P1 index is built with the P1 `BuildIndex` (through `build_application()`) over the same tree. The set of
`(source_path, sha256)` of the readable notes in the state equals the `notes(path, sha256)` rows of the index, and the
state's `root_id` equals the index's `meta.root_id`, which pins that `sb_processing` computes the same root identity.
"""

import os
import unittest

from hermes_second_brain.adapters.sqlite_index_dump import dump_logical_index
from hermes_second_brain.composition import build_application
from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.usecases.build_index import BuildIndexRequest
from index_helpers import index_path
from sbprocessing.tree_support import ProcessingWorld, picture, write_bytes
from security.hostile_tree import build_hostile_tree, build_normal_tree

READABLE = ("pending", "done")


class IndexComparisonWorld(ProcessingWorld):
    def build_p1_index(self):
        application = build_application({})
        report = application.build_index.execute(BuildIndexRequest(self.config))
        self.assertTrue(report.notes > 0)
        return dump_logical_index(index_path(self.state))

    def state_fingerprints(self):
        return {(path, record.sha256) for path, record in self.records().items() if record.status.value in READABLE}

    @staticmethod
    def index_fingerprints(dump):
        return {(path, sha256) for path, sha256, _size, _chunks in dump["notes"]}

    def assert_state_matches_index(self):
        dump = self.build_p1_index()
        self.assertEqual(self.index_fingerprints(dump), self.state_fingerprints())
        self.assertEqual(dict(dump["meta"])["root_id"], self.current().root_id)
        return dump


class FingerprintMatchesIndexTest(IndexComparisonWorld):
    def test_on_a_normal_tree_the_state_and_the_index_agree_on_every_path_and_hash(self):
        build_normal_tree(self)
        self.refresh()

        dump = self.assert_state_matches_index()

        self.assertEqual(3, len(dump["notes"]))

    def test_on_a_hostile_tree_the_state_and_the_index_agree_too(self):
        build_hostile_tree(self)
        self.refresh()

        dump = self.assert_state_matches_index()

        self.assertGreaterEqual(len(dump["notes"]), 5)

    def test_done_notes_are_fingerprinted_like_pending_ones(self):
        build_normal_tree(self)
        self.refresh()
        self.mark_done("a.md")

        self.assert_state_matches_index()

        self.assertEqual("done", self.statuses()["a.md"])

    def test_after_an_edit_both_follow_the_new_bytes(self):
        build_normal_tree(self)
        self.refresh()
        self.assert_state_matches_index()
        write_bytes(self.note("a.md"), b"# alpha\n\nedited\n")
        self.refresh()

        self.assert_state_matches_index()

    def test_the_root_id_is_the_p1_function_of_the_canonical_source_root(self):
        build_normal_tree(self)
        self.refresh()

        self.assertEqual(make_root_id(os.path.realpath(self.source)), self.current().root_id)
        self.assert_state_matches_index()

    def test_the_index_and_the_processing_state_live_side_by_side_and_do_not_disturb_each_other(self):
        build_normal_tree(self)
        self.refresh()
        processing_before = picture(self.processing_dir)

        self.build_p1_index()

        self.assertEqual(processing_before, picture(self.processing_dir))
        self.assertTrue(os.path.isdir(os.path.join(self.state, "index")))
        self.refresh()
        self.assertTrue(os.path.isfile(index_path(self.state)))
        self.assertEqual(processing_before, picture(self.processing_dir))


if __name__ == "__main__":
    unittest.main()
