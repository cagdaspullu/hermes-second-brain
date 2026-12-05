import platform
import sqlite3
import unittest

from hermes_second_brain.sqlite_fts5 import check_fts5


class ConnectionWithoutFts5:
    """Stands in for a SQLite build that was compiled without FTS5."""

    def execute(self, statement, *parameters):
        raise sqlite3.OperationalError("no such module: fts5")

    def close(self):
        pass


class ConnectionWhoseQueryFindsNothing:
    """Accepts every statement but never returns the inserted row."""

    class _EmptyCursor:
        def fetchall(self):
            return []

    def execute(self, statement, *parameters):
        return self._EmptyCursor()

    def close(self):
        pass


def connect_that_fails():
    raise sqlite3.OperationalError("unable to open database file")


class Fts5CheckTest(unittest.TestCase):
    def test_passes_against_real_in_memory_sqlite(self):
        result = check_fts5()

        self.assertEqual(result.name, "fts5")
        self.assertTrue(result.ok, result.detail)
        self.assertEqual(result.detail, f"SQLite {sqlite3.sqlite_version}; Python {platform.python_version()}")

    def test_fails_closed_when_fts5_is_unavailable(self):
        result = check_fts5(connect=ConnectionWithoutFts5)

        self.assertEqual(result.name, "fts5")
        self.assertFalse(result.ok)
        self.assertEqual(result.detail, f"no such module: fts5; Python {platform.python_version()}")

    def test_fails_closed_when_query_does_not_return_inserted_row(self):
        result = check_fts5(connect=ConnectionWhoseQueryFindsNothing)

        self.assertFalse(result.ok)
        self.assertEqual(
            result.detail,
            f"FTS5 query did not return the inserted row; Python {platform.python_version()}",
        )

    def test_fails_closed_when_connecting_raises_a_sqlite_error(self):
        result = check_fts5(connect=connect_that_fails)

        self.assertEqual(result.name, "fts5")
        self.assertFalse(result.ok)
        self.assertEqual(
            result.detail,
            f"unable to open database file; Python {platform.python_version()}",
        )


if __name__ == "__main__":
    unittest.main()
