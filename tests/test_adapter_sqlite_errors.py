import os
import sqlite3
import tempfile
import unittest

from fake_index import FakeFts5Probe
from hermes_second_brain.adapters.sqlite_connection import open_database
from hermes_second_brain.adapters.sqlite_errors import index_build_error, index_read_error
from hermes_second_brain.domain.errors import ErrorCode

IO_CODES = {
    "SQLITE_PERM": 3,
    "SQLITE_BUSY": 5,
    "SQLITE_LOCKED": 6,
    "SQLITE_READONLY": 8,
    "SQLITE_IOERR": 10,
    "SQLITE_FULL": 13,
    "SQLITE_CANTOPEN": 14,
}


def operational_error(code, message="whatever the SQLite version says"):
    error = sqlite3.OperationalError(message)
    error.sqlite_errorcode = code
    return error


class RealErrorsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = os.path.join(temporary.name, "db.sqlite3")

    def raised_by(self, statement, garbage=None, read_only=False):
        if garbage is not None:
            with open(self.path, "wb") as handle:
                handle.write(garbage)
        elif read_only:
            with open_database(self.path) as connection:
                connection.execute("CREATE TABLE t(x)")
        with self.assertRaises(sqlite3.Error) as caught:
            with open_database(self.path, read_only=read_only) as connection:
                connection.execute(statement)
        return caught.exception

    def test_a_file_that_is_not_a_database_is_a_corrupt_index(self):
        error = self.raised_by("SELECT * FROM meta", garbage=b"this is not sqlite" * 100)

        self.assertNotIsInstance(error, sqlite3.OperationalError)
        self.assertIs(index_read_error(error, FakeFts5Probe()).code, ErrorCode.INDEX_CORRUPT)

    def test_a_database_without_the_index_tables_is_a_corrupt_index(self):
        error = self.raised_by("SELECT * FROM meta", read_only=True)

        self.assertIs(index_read_error(error, FakeFts5Probe()).code, ErrorCode.INDEX_CORRUPT)

    def test_a_missing_fts5_module_is_reported_as_such_when_the_probe_agrees(self):
        error = self.raised_by("CREATE VIRTUAL TABLE v USING no_such_module_xyz(a)")

        self.assertIs(index_read_error(error, FakeFts5Probe(available=False)).code, ErrorCode.FTS5_UNAVAILABLE)
        self.assertIs(index_build_error(error, FakeFts5Probe(available=False)).code, ErrorCode.FTS5_UNAVAILABLE)

    def test_a_read_only_write_is_an_io_error(self):
        error = self.raised_by("INSERT INTO t VALUES (1)", read_only=True)

        self.assertIs(index_read_error(error, FakeFts5Probe()).code, ErrorCode.IO_ERROR)


class ClassificationTest(unittest.TestCase):
    def test_resource_and_permission_errors_are_io_errors_whatever_the_message(self):
        for name, code in IO_CODES.items():
            for extended in (code, code | (2 << 8)):
                with self.subTest(name=name, extended=extended):
                    error = operational_error(extended)

                    self.assertIs(index_read_error(error, FakeFts5Probe()).code, ErrorCode.IO_ERROR)
                    self.assertIs(index_build_error(error, FakeFts5Probe()).code, ErrorCode.IO_ERROR)

    def test_io_errors_win_over_a_missing_fts5(self):
        error = operational_error(IO_CODES["SQLITE_IOERR"])

        self.assertIs(index_read_error(error, FakeFts5Probe(available=False)).code, ErrorCode.IO_ERROR)

    def test_other_operational_errors_are_corrupt_on_read_and_io_errors_on_build(self):
        error = operational_error(1)

        self.assertIs(index_read_error(error, FakeFts5Probe()).code, ErrorCode.INDEX_CORRUPT)
        self.assertIs(index_build_error(error, FakeFts5Probe()).code, ErrorCode.IO_ERROR)

    def test_an_error_without_an_error_code_falls_back_to_the_probe(self):
        error = sqlite3.OperationalError("x")
        if hasattr(error, "sqlite_errorcode"):
            del error.sqlite_errorcode

        self.assertIs(index_read_error(error, FakeFts5Probe(available=False)).code, ErrorCode.FTS5_UNAVAILABLE)
        self.assertIs(index_read_error(error, FakeFts5Probe()).code, ErrorCode.INDEX_CORRUPT)

    def test_a_non_operational_database_error_is_corrupt_without_asking_the_probe(self):
        probe = FakeFts5Probe()

        self.assertIs(index_read_error(sqlite3.DatabaseError("x"), probe).code, ErrorCode.INDEX_CORRUPT)
        self.assertEqual(probe.probes, 0)

    def test_messages_never_repeat_the_sqlite_message_text(self):
        message = "SECRET-SQLITE-TEXT /some/path"

        for error in (operational_error(1, message), operational_error(10, message), sqlite3.DatabaseError(message)):
            for convert in (index_read_error, index_build_error):
                with self.subTest(error=error, convert=convert.__name__):
                    self.assertNotIn("SECRET", convert(error, FakeFts5Probe()).message)
                    self.assertNotIn("/some/path", convert(error, FakeFts5Probe()).message)


if __name__ == "__main__":
    unittest.main()
