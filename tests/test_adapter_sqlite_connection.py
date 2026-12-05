import ast
import inspect
import os
import sqlite3
import tempfile
import unittest

from hermes_second_brain.adapters import sqlite_connection
from hermes_second_brain.adapters.sqlite_connection import escape_uri_path, open_database

AWKWARD_NAME = "dir with space %41 ? # ışık"


class EscapeUriPathTest(unittest.TestCase):
    def test_escapes_the_characters_that_are_special_in_a_sqlite_uri(self):
        self.assertEqual(escape_uri_path("/a%b?c#d"), "/a%25b%3fc%23d")

    def test_leaves_ordinary_paths_alone(self):
        self.assertEqual(escape_uri_path("/state/index/index.sqlite3"), "/state/index/index.sqlite3")

    def test_escapes_the_percent_sign_first(self):
        self.assertEqual(escape_uri_path("%3f"), "%253f")


class ConnectCallShapeTest(unittest.TestCase):
    def connect_calls(self):
        tree = ast.parse(inspect.getsource(sqlite_connection))
        return [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "connect"
        ]

    def test_every_connect_call_passes_the_database_first_and_everything_else_by_keyword(self):
        calls = self.connect_calls()

        self.assertTrue(calls)
        for call in calls:
            with self.subTest(line=call.lineno):
                self.assertEqual(len(call.args), 1)
                self.assertFalse(any(keyword.arg is None for keyword in call.keywords))
                self.assertIn("isolation_level", [keyword.arg for keyword in call.keywords])

    def test_no_connect_call_uses_removed_or_forbidden_arguments(self):
        forbidden = {"detect_types", "autocommit", "factory"}

        for call in self.connect_calls():
            self.assertEqual(forbidden & {keyword.arg for keyword in call.keywords}, set())


class OpenDatabaseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = os.path.join(os.path.realpath(temporary.name), AWKWARD_NAME)
        os.mkdir(self.directory)
        self.path = os.path.join(self.directory, "db.sqlite3")

    def create_database(self):
        with open_database(self.path) as connection:
            connection.execute("CREATE TABLE t(x)")
            connection.execute("INSERT INTO t VALUES (1)")

    def test_closes_the_connection_when_the_block_ends(self):
        with open_database(self.path) as connection:
            connection.execute("SELECT 1")

        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")

    def test_closes_the_connection_when_the_block_fails(self):
        with self.assertRaises(KeyError):
            with open_database(self.path) as connection:
                raise KeyError("boom")

        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")

    def test_statements_commit_on_their_own_so_transactions_are_explicit(self):
        with open_database(self.path) as connection:
            self.assertIsNone(connection.isolation_level)
            self.assertFalse(connection.in_transaction)

    def test_a_writable_connection_creates_and_keeps_data_at_an_awkward_path(self):
        self.create_database()

        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT x FROM t").fetchall(), [(1,)])

    def test_the_journal_mode_is_the_rollback_journal_never_wal(self):
        self.create_database()

        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("delete",))

    def test_a_read_only_connection_reads_an_awkward_path(self):
        self.create_database()

        with open_database(self.path, read_only=True) as connection:
            self.assertEqual(connection.execute("SELECT x FROM t").fetchall(), [(1,)])

    def test_a_read_only_connection_cannot_write(self):
        self.create_database()

        with open_database(self.path, read_only=True) as connection:
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("INSERT INTO t VALUES (2)")

    def test_a_read_only_connection_never_creates_a_missing_database(self):
        with self.assertRaises(sqlite3.OperationalError):
            with open_database(self.path, read_only=True) as connection:
                connection.execute("SELECT 1 FROM sqlite_master")

        self.assertFalse(os.path.lexists(self.path))


if __name__ == "__main__":
    unittest.main()
