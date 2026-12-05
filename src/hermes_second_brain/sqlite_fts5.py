import platform
import sqlite3

from hermes_second_brain.doctor import CheckResult
from hermes_second_brain.usecases.ports import Fts5Availability


def _open_in_memory():
    return sqlite3.connect(":memory:")


def _with_python_version(detail):
    return f"{detail}; Python {platform.python_version()}"


def _failure(detail):
    return CheckResult("fts5", False, _with_python_version(detail))


def check_fts5(connect=_open_in_memory):
    try:
        connection = connect()
    except sqlite3.Error as error:
        return _failure(str(error))
    try:
        connection.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
        connection.execute("INSERT INTO probe(body) VALUES ('second brain')")
        rows = connection.execute("SELECT rowid FROM probe WHERE probe MATCH 'brain'").fetchall()
        if not rows:
            return _failure("FTS5 query did not return the inserted row")
        connection.execute("DROP TABLE probe")
    except sqlite3.Error as error:
        return _failure(str(error))
    finally:
        connection.close()
    return CheckResult("fts5", True, _with_python_version(f"SQLite {sqlite3.sqlite_version}"))


class SqliteFts5Probe:
    """Fts5Probe adapter built on the doctor's FTS5 check."""

    def __init__(self, connect=_open_in_memory):
        self._connect = connect

    def probe(self):
        result = check_fts5(self._connect)
        return Fts5Availability(result.ok, result.detail)
