"""The on-disk layout of the index (docs/INDEX_CONTRACT.md 'Schema') and its meta rows."""

from hermes_second_brain.domain.index_snapshot import (
    FOLD_VERSION,
    INDEX_SCHEMA_VERSION,
    INDEX_TOKENIZER,
    IndexMeta,
)

INDEX_DIRECTORY_NAME = "index"
INDEX_FILE_NAME = "index.sqlite3"

SCHEMA_STATEMENTS = (
    "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID",
    "CREATE TABLE notes(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,"
    " chunk_count INTEGER NOT NULL) WITHOUT ROWID",
    "CREATE TABLE chunks(seq INTEGER PRIMARY KEY, chunk_id TEXT NOT NULL UNIQUE, path TEXT NOT NULL,"
    " ordinal INTEGER NOT NULL, line_start INTEGER NOT NULL, line_end INTEGER NOT NULL, text TEXT NOT NULL,"
    " UNIQUE(path, ordinal))",
    f"CREATE VIRTUAL TABLE chunk_fts USING fts5(folded_text, tokenize = '{INDEX_TOKENIZER}')",
)

_META_KEYS = (
    "schema_version",
    "built_by_version",
    "root_id",
    "complete",
    "error_count",
    "tokenizer",
    "fold_version",
)


class MetaMismatch(Exception):
    """The stored meta rows are not those of an index this program version can use."""


def meta_rows(meta):
    values = {
        "schema_version": str(meta.schema_version),
        "built_by_version": meta.built_by_version,
        "root_id": meta.root_id,
        "complete": "true" if meta.complete else "false",
        "error_count": str(meta.error_count),
        "tokenizer": meta.tokenizer,
        "fold_version": str(meta.fold_version),
    }
    return [(key, values[key]) for key in _META_KEYS]


def _count(text):
    if not text.isascii() or not text.isdigit():
        raise MetaMismatch("a number is malformed")
    return int(text)


def _flag(text):
    if text not in ("true", "false"):
        raise MetaMismatch("a flag is malformed")
    return text == "true"


def parse_meta(rows):
    """Rebuild the IndexMeta from (key, value) rows; raise MetaMismatch for anything unusable."""
    stored = dict(rows)
    if set(stored) != set(_META_KEYS):
        raise MetaMismatch("the meta keys differ")
    meta = IndexMeta(
        built_by_version=stored["built_by_version"],
        root_id=stored["root_id"],
        complete=_flag(stored["complete"]),
        error_count=_count(stored["error_count"]),
        schema_version=_count(stored["schema_version"]),
        tokenizer=stored["tokenizer"],
        fold_version=_count(stored["fold_version"]),
    )
    if (meta.schema_version, meta.tokenizer, meta.fold_version) != (INDEX_SCHEMA_VERSION, INDEX_TOKENIZER, FOLD_VERSION):
        raise MetaMismatch("the index format differs")
    return meta
