import os
import stat
import tempfile
import unittest

from fake_index import FakeFts5Probe
from fs_helpers import PERMISSION_BYPASS_REASON, open_ignores_permission_bits
from hermes_second_brain.adapters.sqlite_connection import open_database
from hermes_second_brain.adapters.sqlite_index_builder import SqliteIndexBuilder
from hermes_second_brain.adapters.sqlite_index_reader import SqliteIndexReaders
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import IndexedNote, IndexMeta
from hermes_second_brain.domain.query import parse_query
from index_helpers import index_path, note, read_bytes, snapshot

ALPHA = note("a.md", "alpha text")
BETA = note("b/ü.md", "beta text\n\nmore\n\nand more")
AWKWARD_STATE = "state dir %41 ? # ışık"


class ReaderCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = os.path.join(os.path.realpath(temporary.name), AWKWARD_STATE)
        self.db = index_path(self.state)
        self.probe = FakeFts5Probe()

    def build(self, *notes, **kwargs):
        SqliteIndexBuilder(self.probe).replace_index(self.state, snapshot(*notes, **kwargs))

    def write_raw(self, content):
        os.makedirs(os.path.dirname(self.db), exist_ok=True)
        with open(self.db, "wb") as handle:
            handle.write(content)

    def mutate(self, *statements):
        with open_database(self.db) as connection:
            for statement in statements:
                connection.execute(statement)

    def read(self):
        with SqliteIndexReaders(self.probe).open(self.state) as reader:
            return reader.read_meta(), reader.list_notes()

    def assert_fails_with(self, code):
        with self.assertRaises(SecondBrainError) as caught:
            self.read()
        self.assertIs(caught.exception.code, code)
        return caught.exception


class ReadTest(ReaderCase):
    def test_reads_the_meta_facts_back(self):
        self.build(ALPHA, complete=False, error_count=4, root_id="e" * 64, version="2.0.1")

        meta, _ = self.read()

        self.assertEqual(meta, IndexMeta("2.0.1", "e" * 64, False, 4))

    def test_lists_the_notes_in_utf8_path_order_with_hash_size_and_chunk_count(self):
        self.build(ALPHA, BETA)

        _, notes = self.read()

        self.assertEqual(
            list(notes),
            [
                IndexedNote("a.md", ALPHA.sha256, ALPHA.size_bytes, 1),
                IndexedNote("b/ü.md", BETA.sha256, BETA.size_bytes, len(BETA.chunks)),
            ],
        )

    def test_reading_does_not_change_the_index_file_or_leave_files_behind(self):
        self.build(ALPHA)
        before = read_bytes(self.db)

        self.read()

        self.assertEqual(read_bytes(self.db), before)
        self.assertEqual(os.listdir(os.path.dirname(self.db)), ["index.sqlite3"])


class MissingIndexTest(ReaderCase):
    def test_a_state_dir_that_does_not_exist_is_a_missing_index_and_stays_absent(self):
        self.assert_fails_with(ErrorCode.INDEX_MISSING)

        self.assertFalse(os.path.lexists(self.state))

    def test_a_state_dir_without_index_file_is_a_missing_index(self):
        os.makedirs(os.path.dirname(self.db))

        self.assert_fails_with(ErrorCode.INDEX_MISSING)

        self.assertEqual(os.listdir(os.path.dirname(self.db)), [])

    def test_a_state_dir_that_is_a_file_is_a_missing_index(self):
        os.makedirs(os.path.dirname(self.state), exist_ok=True)
        with open(self.state, "w") as handle:
            handle.write("x")

        self.assert_fails_with(ErrorCode.INDEX_MISSING)

    def test_an_index_path_that_is_a_directory_is_a_corrupt_index(self):
        os.makedirs(self.db)

        self.assert_fails_with(ErrorCode.INDEX_CORRUPT)


class CorruptIndexTest(ReaderCase):
    def test_garbage_bytes_are_a_corrupt_index(self):
        self.write_raw(b"definitely not a sqlite database " * 64)

        error = self.assert_fails_with(ErrorCode.INDEX_CORRUPT)

        self.assertIn("second-brain index", error.message)

    def test_an_empty_file_is_a_corrupt_index(self):
        self.write_raw(b"")

        self.assert_fails_with(ErrorCode.INDEX_CORRUPT)

    def test_a_truncated_index_is_a_corrupt_index(self):
        self.build(ALPHA, BETA)
        data = read_bytes(self.db)
        self.write_raw(data[: len(data) // 3])

        self.assert_fails_with(ErrorCode.INDEX_CORRUPT)

    def test_each_meta_mismatch_is_a_corrupt_index(self):
        mismatches = {
            "schema_version": "UPDATE meta SET value='2' WHERE key='schema_version'",
            "tokenizer": "UPDATE meta SET value='porter' WHERE key='tokenizer'",
            "fold_version": "UPDATE meta SET value='2' WHERE key='fold_version'",
            "missing key": "DELETE FROM meta WHERE key='root_id'",
            "extra key": "INSERT INTO meta VALUES ('created_at', 'now')",
            "bad flag": "UPDATE meta SET value='yes' WHERE key='complete'",
            "bad count": "UPDATE meta SET value='-1' WHERE key='error_count'",
        }
        for name, statement in mismatches.items():
            with self.subTest(name=name):
                self.build(ALPHA)
                self.mutate(statement)

                self.assert_fails_with(ErrorCode.INDEX_CORRUPT)

    def test_a_database_without_the_index_tables_is_a_corrupt_index(self):
        self.build(ALPHA)
        self.mutate("ALTER TABLE notes RENAME TO notes_renamed")

        self.assert_fails_with(ErrorCode.INDEX_CORRUPT)

    def test_error_messages_do_not_leak_the_state_path(self):
        self.write_raw(b"garbage" * 100)

        error = self.assert_fails_with(ErrorCode.INDEX_CORRUPT)

        self.assertNotIn(self.state, error.message)


@unittest.skipIf(open_ignores_permission_bits(), PERMISSION_BYPASS_REASON)
class UnreadableIndexTest(ReaderCase):
    def test_a_permission_problem_is_an_io_error_not_a_corrupt_index(self):
        self.build(ALPHA)
        os.chmod(self.db, 0)
        self.addCleanup(os.chmod, self.db, stat.S_IRUSR | stat.S_IWUSR)

        self.assert_fails_with(ErrorCode.IO_ERROR)




def hits_for(case, terms_text, limit=10):
    with SqliteIndexReaders(case.probe).open(case.state) as reader:
        return reader.search(parse_query(terms_text).match_expression, limit)


class SearchTest(ReaderCase):
    def test_returns_the_full_chunk_with_path_ids_lines_hash_and_a_negative_rank(self):
        long_note = note("deep/ü.md", "intro line\n\nzebra stripes " + "x" * 1200)
        self.build(ALPHA, long_note)

        (hit,) = hits_for(self, "zebra")

        chunk = long_note.chunks[1]
        self.assertEqual(
            (hit.path, hit.chunk_id, hit.ordinal, hit.line_start, hit.line_end, hit.text, hit.source_sha256),
            ("deep/ü.md", chunk.chunk_id, chunk.ordinal, chunk.line_start, chunk.line_end, chunk.text, long_note.sha256),
        )
        self.assertIsInstance(hit.rank, float)
        self.assertLess(hit.rank, 0)
        self.assertGreater(len(hit.text), 600)

    def test_orders_by_rank_then_path_bytes_then_ordinal_and_honours_the_limit(self):
        paragraph = "tiger " + "w" * 700
        self.build(
            note("a.md", "tiger"),
            note("b.md", "tiger\n\nfiller one two three\n\ntiger"),
            note("m.md", paragraph + "\n\n" + paragraph),
            note("z.md", "tiger"),
            note("é.md", "tiger"),
        )

        hits = hits_for(self, "tiger")

        self.assertEqual([h.rank for h in hits], sorted(h.rank for h in hits))
        tied = [(h.path, h.ordinal) for h in hits if h.rank == next(x.rank for x in hits if x.path == "a.md")]
        self.assertEqual(tied, [("a.md", 0), ("z.md", 0), ("é.md", 0)])
        in_m = [h for h in hits if h.path == "m.md"]
        self.assertEqual([h.ordinal for h in in_m], [0, 1])
        self.assertEqual(in_m[0].rank, in_m[1].rank)
        self.assertEqual([h.path for h in hits_for(self, "tiger", limit=2)], [h.path for h in hits[:2]])

    def test_a_term_matches_through_the_turkish_fold_in_both_directions(self):
        self.build(note("tr.md", "İstanbul ışık ISPARTA kız"), note("en.md", "istanbul isik isparta kiz"))

        for query in ("istanbul", "İSTANBUL", "ısparta", "ISIK", "ışık", "kiz", "kız"):
            with self.subTest(query=query):
                self.assertEqual(sorted(h.path for h in hits_for(self, query)), ["en.md", "tr.md"])

    def test_operator_words_and_symbols_are_literal_terms_and_never_a_syntax_error(self):
        self.build(note("ops.md", 'AND OR NOT NEAR( "quoted" title:foo (paren) -x star*'), note("plain.md", "something else"))
        queries = ["AND", "OR", "NOT", "NEAR(", '"', "*", "-x", "title:foo", "(", ")", "^x", "x-y", "NEAR/2", "a AND b OR c"]

        for query in queries:
            with self.subTest(query=query):
                hits_for(self, query)  # must not raise

        self.assertEqual([h.path for h in hits_for(self, "AND")], ["ops.md"])
        self.assertEqual([h.path for h in hits_for(self, "title:foo")], ["ops.md"])

    def test_a_query_made_only_of_tokenizer_empty_terms_finds_nothing(self):
        self.build(ALPHA)

        for query in ("*", "-", "...", "* -"):
            with self.subTest(query=query):
                self.assertEqual(hits_for(self, query), ())

    def test_ignores_tokenizer_empty_terms_inside_a_longer_query(self):
        self.build(ALPHA)

        self.assertEqual([h.path for h in hits_for(self, "alpha *")], ["a.md"])

    def test_the_match_expression_is_bound_never_interpolated_into_the_sql(self):
        self.build(ALPHA)

        with SqliteIndexReaders(self.probe).open(self.state) as reader:
            self.assertEqual(reader.search("\"it's\" \"a'; select 1 --\"", 5), ())  # a quote would break the SQL if it were interpolated

    def test_searching_never_changes_the_index_file_or_leaves_files_behind_in_an_awkward_state_dir(self):
        self.build(ALPHA, BETA)
        before = (read_bytes(self.db), os.stat(self.db).st_mtime_ns, os.listdir(os.path.dirname(self.db)))

        hits_for(self, "alpha")
        hits_for(self, "nothing")

        after = (read_bytes(self.db), os.stat(self.db).st_mtime_ns, os.listdir(os.path.dirname(self.db)))
        self.assertEqual(after, before)
        self.assertEqual(after[2], ["index.sqlite3"])

    def test_a_damaged_chunk_table_is_a_corrupt_index(self):
        self.build(ALPHA)
        self.mutate("ALTER TABLE chunks RENAME TO chunks_renamed")

        with self.assertRaises(SecondBrainError) as caught:
            hits_for(self, "alpha")

        self.assertIs(caught.exception.code, ErrorCode.INDEX_CORRUPT)
        self.assertIn("second-brain index", caught.exception.message)

    def test_a_query_failure_with_fts5_missing_is_fts5_unavailable(self):
        self.build(ALPHA)
        self.mutate("ALTER TABLE chunks RENAME TO chunks_renamed")
        self.probe.available = False

        with self.assertRaises(SecondBrainError) as caught:
            hits_for(self, "alpha")

        self.assertIs(caught.exception.code, ErrorCode.FTS5_UNAVAILABLE)


if __name__ == "__main__":
    unittest.main()
