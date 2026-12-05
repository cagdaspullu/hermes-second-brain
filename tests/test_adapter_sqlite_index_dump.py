import os
import tempfile
import unittest

from fake_index import FakeFts5Probe
from hermes_second_brain.adapters.sqlite_index_builder import SqliteIndexBuilder
from hermes_second_brain.adapters.sqlite_index_dump import dump_logical_index
from index_helpers import index_path, note, read_bytes, snapshot

ALPHA = note("a.md", "İstanbul\n\nsecond")
BETA = note("é/b.md", "beta")


class DumpLogicalIndexTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = os.path.realpath(temporary.name)

    def build(self, name, *notes, **kwargs):
        state = os.path.join(self.root, name)
        SqliteIndexBuilder(FakeFts5Probe()).replace_index(state, snapshot(*notes, **kwargs))
        return index_path(state)

    def test_lists_meta_notes_chunks_and_the_search_rows(self):
        dump = dump_logical_index(self.build("one", ALPHA, BETA, root_id="9" * 64))

        self.assertEqual(dict(dump["meta"])["root_id"], "9" * 64)
        self.assertEqual(
            dump["notes"], [("a.md", ALPHA.sha256, ALPHA.size_bytes, 1), ("é/b.md", BETA.sha256, BETA.size_bytes, 1)]
        )
        self.assertEqual([chunk[1:3] for chunk in dump["chunks"]], [("a.md", 0), ("é/b.md", 0)])
        self.assertEqual(dump["chunks"][0], (ALPHA.chunks[0].chunk_id, "a.md", 0, 1, 3, "İstanbul\n\nsecond"))
        self.assertEqual(dump["search_rows"], [(1, "istanbul\n\nsecond"), (2, "beta")])

    def test_is_sorted_by_path_bytes_then_ordinal_whatever_order_the_snapshot_had(self):
        long_note = note("z.md", "word " * 400)
        dump = dump_logical_index(self.build("one", long_note, ALPHA))

        keys = [(chunk[1].encode("utf-8"), chunk[2]) for chunk in dump["chunks"]]
        self.assertEqual(keys, sorted(keys))
        self.assertGreater(len(long_note.chunks), 1)

    def test_equal_snapshots_built_in_different_places_dump_equal(self):
        first = dump_logical_index(self.build("one", ALPHA, BETA))
        second = dump_logical_index(self.build("two", ALPHA, BETA))

        self.assertEqual(first, second)

    def test_different_content_dumps_differently(self):
        first = dump_logical_index(self.build("one", ALPHA))
        second = dump_logical_index(self.build("two", ALPHA, BETA))

        self.assertNotEqual(first, second)

    def test_dumping_leaves_the_file_untouched(self):
        path = self.build("one", ALPHA)
        before = read_bytes(path)

        dump_logical_index(path)

        self.assertEqual(read_bytes(path), before)
        self.assertEqual(os.listdir(os.path.dirname(path)), ["index.sqlite3"])


if __name__ == "__main__":
    unittest.main()
