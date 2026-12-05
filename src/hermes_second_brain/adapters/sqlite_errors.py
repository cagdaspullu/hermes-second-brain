"""Translate sqlite3 exceptions into the CLI error vocabulary (AD-6).

Classification never looks at message text, which changes between SQLite versions: only the
exception class, `sqlite_errorcode` and a probe of FTS5 availability decide.
"""

import sqlite3

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

_PRIMARY_CODE_MASK = 0xFF
_IO_PRIMARY_CODES = frozenset({3, 5, 6, 8, 10, 13, 14})  # PERM BUSY LOCKED READONLY IOERR FULL CANTOPEN

REBUILD_HINT = "run `second-brain index` to rebuild it"
FTS5_MISSING_MESSAGE = "the SQLite library of this Python has no FTS5 support; run `second-brain doctor`"


def _is_io_problem(error):
    code = getattr(error, "sqlite_errorcode", None)
    return isinstance(error, sqlite3.OperationalError) and code is not None and code & _PRIMARY_CODE_MASK in _IO_PRIMARY_CODES


def _io_error(error):
    return SecondBrainError(ErrorCode.IO_ERROR, f"the index could not be accessed ({type(error).__name__})")


def _fts5_error():
    return SecondBrainError(ErrorCode.FTS5_UNAVAILABLE, FTS5_MISSING_MESSAGE)


def index_read_error(error, fts5_probe):
    """What a failure while reading an existing index means."""
    if _is_io_problem(error):
        return _io_error(error)
    if not isinstance(error, sqlite3.OperationalError):
        return SecondBrainError(ErrorCode.INDEX_CORRUPT, f"the index is damaged; {REBUILD_HINT}")
    if not fts5_probe.probe().available:
        return _fts5_error()
    return SecondBrainError(ErrorCode.INDEX_CORRUPT, f"the index is damaged or has an unexpected layout; {REBUILD_HINT}")


def index_build_error(error, fts5_probe):
    """What a failure while building a new index means (the previous index is untouched)."""
    if _is_io_problem(error):
        return _io_error(error)
    if isinstance(error, sqlite3.OperationalError) and not fts5_probe.probe().available:
        return _fts5_error()
    return SecondBrainError(ErrorCode.IO_ERROR, f"the index could not be built ({type(error).__name__})")
