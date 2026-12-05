"""IndexReaders adapter: open an existing index read-only and check it is one this version can use."""

import os
import sqlite3
import stat
from contextlib import contextmanager

from hermes_second_brain.adapters.sqlite_connection import open_database
from hermes_second_brain.adapters.sqlite_errors import REBUILD_HINT, index_read_error
from hermes_second_brain.adapters.sqlite_index_schema import (
    INDEX_DIRECTORY_NAME,
    INDEX_FILE_NAME,
    MetaMismatch,
    parse_meta,
)
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import IndexedNote
from hermes_second_brain.usecases.ports import IndexHit

_NOT_THERE = (FileNotFoundError, NotADirectoryError)

SEARCH_SQL = (
    "SELECT c.path, c.chunk_id, c.ordinal, c.line_start, c.line_end, c.text, n.sha256, f.rank"
    " FROM chunk_fts f JOIN chunks c ON c.seq = f.rowid JOIN notes n ON n.path = c.path"
    " WHERE chunk_fts MATCH ? ORDER BY f.rank, c.path, c.ordinal LIMIT ?"
)


def _corrupt(detail):
    return SecondBrainError(ErrorCode.INDEX_CORRUPT, f"the index is not usable ({detail}); {REBUILD_HINT}")


def _require_index_file(path):
    """Decide missing/unusable by looking at the path first, before any database is opened."""
    try:
        mode = os.lstat(path).st_mode
    except _NOT_THERE:
        raise SecondBrainError(ErrorCode.INDEX_MISSING, "no index has been built yet; run `second-brain index`") from None
    except OSError as error:
        raise SecondBrainError(ErrorCode.IO_ERROR, f"the index could not be accessed: {error.strerror or type(error).__name__}") from None
    if not stat.S_ISREG(mode):
        raise _corrupt("it is not a regular file")


class _SqliteIndexReader:
    def __init__(self, connection, fts5_probe):
        self._connection = connection
        self._fts5_probe = fts5_probe

    def _rows(self, sql, parameters=()):
        try:
            return self._connection.execute(sql, parameters).fetchall()
        except sqlite3.Error as error:
            raise index_read_error(error, self._fts5_probe) from None

    def read_meta(self):
        try:
            return parse_meta(self._rows("SELECT key, value FROM meta"))
        except MetaMismatch as mismatch:
            raise _corrupt(str(mismatch)) from None

    def list_notes(self):
        rows = self._rows("SELECT path, sha256, size_bytes, chunk_count FROM notes ORDER BY path")
        return tuple(IndexedNote(*row) for row in rows)

    def search(self, match_expression, limit):
        rows = self._rows(SEARCH_SQL, (match_expression, limit))
        return tuple(IndexHit(*row) for row in rows)


class SqliteIndexReaders:
    def __init__(self, fts5_probe):
        self._fts5_probe = fts5_probe

    @contextmanager
    def open(self, state_dir):
        path = os.path.join(state_dir, INDEX_DIRECTORY_NAME, INDEX_FILE_NAME)
        _require_index_file(path)
        try:
            with open_database(path, read_only=True) as connection:
                yield _SqliteIndexReader(connection, self._fts5_probe)
        except sqlite3.Error as error:
            raise index_read_error(error, self._fts5_probe) from None
