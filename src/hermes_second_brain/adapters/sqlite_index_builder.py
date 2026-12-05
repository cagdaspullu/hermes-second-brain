"""IndexBuilder adapter: build a new SQLite/FTS5 database beside the old one and swap it in (AD-6).

The only writes are below `<state dir>/index/`: the (private) directory, one uniquely named temporary
database and the final `os.replace`. Any failure removes the temporary files and leaves the previous
index byte-identical.
"""

import contextlib
import os
import sqlite3
import tempfile

from hermes_second_brain.adapters.sqlite_connection import open_database
from hermes_second_brain.adapters.sqlite_errors import index_build_error
from hermes_second_brain.adapters.sqlite_index_schema import (
    INDEX_DIRECTORY_NAME,
    INDEX_FILE_NAME,
    SCHEMA_STATEMENTS,
    meta_rows,
)
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

_PRIVATE_DIRECTORY_MODE = 0o700
_TEMP_PREFIX = ".building-"
_TEMP_SUFFIX = ".sqlite3"


def _create_schema(connection):
    for statement in SCHEMA_STATEMENTS:
        connection.execute(statement)


def _insert_rows(connection, snapshot):
    connection.executemany("INSERT INTO meta(key, value) VALUES (?, ?)", meta_rows(snapshot.meta))
    connection.executemany(
        "INSERT INTO notes(path, sha256, size_bytes, chunk_count) VALUES (?, ?, ?, ?)",
        [(note.source_path, note.sha256, note.size_bytes, len(note.chunks)) for note in snapshot.notes],
    )
    sequence = 0
    for note in snapshot.notes:
        for chunk in note.chunks:
            sequence += 1
            connection.execute(
                "INSERT INTO chunks(seq, chunk_id, path, ordinal, line_start, line_end, text)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (sequence, chunk.chunk_id, note.source_path, chunk.ordinal, chunk.line_start, chunk.line_end, chunk.text),
            )
            connection.execute(
                "INSERT INTO chunk_fts(rowid, folded_text) VALUES (?, ?)", (sequence, chunk.folded_text)
            )


def _verify_index(connection):
    """Both integrity checks; the FTS5 one is a write, which is why it only ever runs on the temporary copy."""
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise sqlite3.DatabaseError("integrity_check failed")
    connection.execute("INSERT INTO chunk_fts(chunk_fts) VALUES('integrity-check')")


def _write_database(path, snapshot):
    with open_database(path) as connection:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("BEGIN")  # an exception closes the connection, which rolls the transaction back
        _create_schema(connection)
        _insert_rows(connection, snapshot)
        connection.execute("COMMIT")
        _verify_index(connection)


def _remove_quietly(path):
    for leftover in (path, path + "-journal"):
        with contextlib.suppress(FileNotFoundError):
            os.remove(leftover)


def _prepare_index_directory(state_dir):
    directory = os.path.join(state_dir, INDEX_DIRECTORY_NAME)
    if os.path.isdir(directory):
        return directory
    os.makedirs(state_dir, exist_ok=True)
    os.mkdir(directory, _PRIVATE_DIRECTORY_MODE)
    os.chmod(directory, _PRIVATE_DIRECTORY_MODE)  # the umask may have removed owner bits
    return directory


def _new_temporary_path(directory):
    descriptor, path = tempfile.mkstemp(prefix=_TEMP_PREFIX, suffix=_TEMP_SUFFIX, dir=directory)
    os.close(descriptor)
    return path


class SqliteIndexBuilder:
    def __init__(self, fts5_probe, replace_file=os.replace):
        self._fts5_probe = fts5_probe
        self._replace_file = replace_file

    def replace_index(self, state_dir, snapshot):
        try:
            self._build_and_swap(state_dir, snapshot)
        except sqlite3.Error as error:
            raise index_build_error(error, self._fts5_probe) from None
        except OSError as error:
            raise SecondBrainError(ErrorCode.IO_ERROR, f"the index could not be written: {error.strerror or type(error).__name__}") from None

    def _build_and_swap(self, state_dir, snapshot):
        directory = _prepare_index_directory(state_dir)
        temporary = _new_temporary_path(directory)
        try:
            _write_database(temporary, snapshot)
            self._replace_file(temporary, os.path.join(directory, INDEX_FILE_NAME))
        finally:
            _remove_quietly(temporary)
