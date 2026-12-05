"""The one place that opens SQLite databases (AD-1, AD-2).

Connections use the allowed `sqlite3.connect` subset only: keyword arguments after `database`,
`isolation_level=None` (statements commit by themselves; transactions are explicit `BEGIN`/`COMMIT`),
and are always closed. The rollback journal stays at its default (`DELETE`); WAL is never used.
"""

import sqlite3
from contextlib import closing, contextmanager


def escape_uri_path(path):
    """Escape the characters that mean something inside a SQLite `file:` URI (not `urllib`, AD-7)."""
    return path.replace("%", "%25").replace("?", "%3f").replace("#", "%23")


@contextmanager
def open_database(path, *, read_only=False):
    """Yield a connection to the database at `path`, closed afterwards.

    A read-only connection never creates the file and cannot write.
    """
    if read_only:
        connection = sqlite3.connect(f"file:{escape_uri_path(path)}?mode=ro", uri=True, isolation_level=None)
    else:
        connection = sqlite3.connect(path, isolation_level=None)
    with closing(connection):
        if read_only:
            connection.execute("PRAGMA query_only=ON")
        yield connection
