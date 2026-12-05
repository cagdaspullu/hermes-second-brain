import contextlib
import os
import sqlite3
import stat
import tempfile
import unittest
from unittest import mock

from fake_index import FakeFts5Probe
from hermes_second_brain.adapters import sqlite_connection, sqlite_index_builder
from hermes_second_brain.adapters.sqlite_connection import open_database
from hermes_second_brain.adapters.sqlite_index_builder import SqliteIndexBuilder
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import SnapshotChunk, SnapshotNote
from index_helpers import index_path, note, read_bytes, snapshot

ALPHA = note("a.md", "İstanbul alpha\n\nsecond paragraph")
BETA = note("sub/b.md", "beta")
POISON = SnapshotNote(
    "z.md", "d" * 64, 4, (SnapshotChunk("x" * 32, 0, 1, 1, "lone surrogate \ud800 cannot be stored", "folded"),)
)


def query(db_path, sql):
    with open_database(db_path, read_only=True) as connection:
        return connection.execute(sql).fetchall()


class BuilderCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = os.path.join(os.path.realpath(temporary.name), "state", "second-brain")
        self.db = index_path(self.state)
        self.index_dir = os.path.dirname(self.db)

    def builder(self, probe=None, **kwargs):
        return SqliteIndexBuilder(probe or FakeFts5Probe(), **kwargs)

    def build(self, *notes, **kwargs):
        self.builder().replace_index(self.state, snapshot(*notes, **kwargs))

    def directory_listing(self):
        return sorted(os.listdir(self.index_dir))


class BuildResultTest(BuilderCase):
    def test_creates_the_private_index_directory_and_the_database(self):
        self.build(ALPHA)

        self.assertEqual(stat.S_IMODE(os.stat(self.index_dir).st_mode), 0o700)
        self.assertEqual(self.directory_listing(), ["index.sqlite3"])
        self.assertEqual(stat.S_IMODE(os.stat(self.db).st_mode) & 0o077, 0)

    def test_stores_meta_notes_and_chunks_in_the_documented_schema(self):
        self.build(BETA, ALPHA, complete=False, error_count=2, root_id="f" * 64, version="1.2.3")

        self.assertEqual(
            dict(query(self.db, "SELECT key, value FROM meta")),
            {
                "schema_version": "1",
                "built_by_version": "1.2.3",
                "root_id": "f" * 64,
                "complete": "false",
                "error_count": "2",
                "tokenizer": "unicode61 remove_diacritics 2",
                "fold_version": "1",
            },
        )
        self.assertEqual(
            query(self.db, "SELECT path, sha256, size_bytes, chunk_count FROM notes ORDER BY path"),
            [("a.md", ALPHA.sha256, ALPHA.size_bytes, 1), ("sub/b.md", BETA.sha256, BETA.size_bytes, 1)],
        )
        chunk = ALPHA.chunks[0]
        self.assertEqual(
            query(self.db, "SELECT chunk_id, path, ordinal, line_start, line_end, text FROM chunks WHERE path='a.md'"),
            [(chunk.chunk_id, "a.md", 0, 1, 3, "İstanbul alpha\n\nsecond paragraph")],
        )

    def test_numbers_chunks_in_snapshot_order_and_uses_the_number_as_the_search_rowid(self):
        self.build(ALPHA, BETA)

        self.assertEqual(query(self.db, "SELECT seq, path FROM chunks ORDER BY seq"), [(1, "a.md"), (2, "sub/b.md")])
        self.assertEqual(
            query(self.db, "SELECT rowid, folded_text FROM chunk_fts ORDER BY rowid"),
            [(1, "istanbul alpha\n\nsecond paragraph"), (2, "beta")],
        )

    def test_the_search_table_uses_the_decided_tokenizer(self):
        self.build(ALPHA)

        sql, = query(self.db, "SELECT sql FROM sqlite_master WHERE name='chunk_fts'")[0]
        self.assertIn("tokenize = 'unicode61 remove_diacritics 2'", sql)

    def test_the_finished_database_passes_the_integrity_checks_and_uses_the_rollback_journal(self):
        self.build(ALPHA, BETA)

        self.assertEqual(query(self.db, "PRAGMA integrity_check"), [("ok",)])
        self.assertEqual(query(self.db, "PRAGMA journal_mode"), [("delete",)])

    def test_an_empty_snapshot_builds_an_empty_index(self):
        self.build()

        self.assertEqual(query(self.db, "SELECT count(*) FROM notes"), [(0,)])
        self.assertEqual(query(self.db, "SELECT count(*) FROM chunk_fts"), [(0,)])

    def test_a_second_build_replaces_the_first_completely(self):
        self.build(ALPHA, BETA)

        self.build(BETA)

        self.assertEqual(query(self.db, "SELECT path FROM notes"), [("sub/b.md",)])
        self.assertEqual(query(self.db, "SELECT count(*) FROM chunks"), [(1,)])
        self.assertEqual(query(self.db, "SELECT count(*) FROM chunk_fts"), [(1,)])
        self.assertEqual(self.directory_listing(), ["index.sqlite3"])

    def test_an_existing_garbage_index_is_simply_replaced(self):
        os.makedirs(self.index_dir)
        with open(self.db, "wb") as handle:
            handle.write(b"not a database" * 50)

        self.build(ALPHA)

        self.assertEqual(query(self.db, "SELECT path FROM notes"), [("a.md",)])

    def test_the_index_directory_is_private_even_under_a_restrictive_umask(self):
        os.makedirs(self.state)  # only the index directory is created under the restrictive umask
        previous = os.umask(0o177)  # strips the owner execute bit: without the chmod the new directory is unusable
        self.addCleanup(os.umask, previous)

        self.build(ALPHA)

        self.assertEqual(stat.S_IMODE(os.stat(self.index_dir).st_mode), 0o700)

    def test_an_existing_index_directory_is_reused_and_not_chmodded(self):
        os.makedirs(self.index_dir)
        os.chmod(self.index_dir, 0o755)

        self.build(ALPHA)

        self.assertEqual(stat.S_IMODE(os.stat(self.index_dir).st_mode), 0o755)

    def test_checks_integrity_only_on_a_temporary_database_before_it_is_moved_into_place(self):
        statements, opened = [], []
        real_open = sqlite_connection.open_database

        @contextlib.contextmanager
        def traced_open(path, **kwargs):
            opened.append(path)
            with real_open(path, **kwargs) as connection:
                connection.set_trace_callback(statements.append)
                yield connection

        with mock.patch.object(sqlite_index_builder, "open_database", traced_open):
            self.build(ALPHA)

        self.assertEqual(len(opened), 1)
        self.assertNotEqual(opened[0], self.db)
        self.assertTrue(os.path.dirname(opened[0]) == self.index_dir)
        self.assertIn("PRAGMA integrity_check", statements)
        self.assertIn("INSERT INTO chunk_fts(chunk_fts) VALUES('integrity-check')", statements)


class FailureTest(BuilderCase):
    def setUp(self):
        super().setUp()
        self.build(ALPHA)
        self.before = read_bytes(self.db)

    def assert_previous_index_untouched(self):
        self.assertEqual(read_bytes(self.db), self.before)
        self.assertEqual(self.directory_listing(), ["index.sqlite3"])

    def test_a_failure_after_rows_were_written_keeps_the_previous_index_and_leaves_no_temp_file(self):
        with self.assertRaises(UnicodeEncodeError):
            self.builder().replace_index(self.state, snapshot(BETA, POISON))

        self.assert_previous_index_untouched()

    def test_a_failure_of_the_integrity_checks_keeps_the_previous_index(self):
        failure = sqlite3.DatabaseError("simulated damage")

        with mock.patch.object(sqlite_index_builder, "_verify_index", side_effect=failure):
            with self.assertRaises(SecondBrainError) as caught:
                self.build(BETA)

        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)
        self.assert_previous_index_untouched()

    def test_a_failure_to_move_the_new_index_into_place_keeps_the_previous_index(self):
        def refuse(source, destination):
            raise PermissionError(13, "Permission denied")

        with self.assertRaises(SecondBrainError) as caught:
            self.builder(replace_file=refuse).replace_index(self.state, snapshot(BETA))

        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)
        self.assertNotIn(self.state, caught.exception.message)
        self.assert_previous_index_untouched()

    def test_a_missing_fts5_module_is_fts5_unavailable_and_keeps_the_previous_index(self):
        failure = sqlite3.OperationalError("no such module: fts5")

        with mock.patch.object(sqlite_index_builder, "_create_schema", side_effect=failure):
            with self.assertRaises(SecondBrainError) as caught:
                self.builder(FakeFts5Probe(available=False)).replace_index(self.state, snapshot(BETA))

        self.assertIs(caught.exception.code, ErrorCode.FTS5_UNAVAILABLE)
        self.assert_previous_index_untouched()


class StateDirectoryFailureTest(BuilderCase):
    def test_a_state_dir_that_is_a_file_is_an_io_error(self):
        os.makedirs(os.path.dirname(self.state))
        with open(self.state, "w") as handle:
            handle.write("x")

        with self.assertRaises(SecondBrainError) as caught:
            self.build(ALPHA)

        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)
        self.assertNotIn(self.state, caught.exception.message)


if __name__ == "__main__":
    unittest.main()
