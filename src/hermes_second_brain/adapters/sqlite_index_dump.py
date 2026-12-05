"""`dump_logical_index`: the check behind 'rebuilding an unchanged tree gives an equivalent index'.

The dump is plain data in a fixed order, so two indexes are logically equivalent exactly when their
dumps are equal. It does not depend on the bytes of the database file.
"""

from hermes_second_brain.adapters.sqlite_connection import open_database

_QUERIES = {
    "meta": "SELECT key, value FROM meta ORDER BY key",
    "notes": "SELECT path, sha256, size_bytes, chunk_count FROM notes ORDER BY path",
    "chunks": "SELECT chunk_id, path, ordinal, line_start, line_end, text FROM chunks ORDER BY path, ordinal",
    "search_rows": "SELECT rowid, folded_text FROM chunk_fts ORDER BY rowid",
}


def dump_logical_index(db_path):
    """Meta, notes, chunks (by path bytes, ordinal) and the search rows `(rowid, folded_text)`."""
    with open_database(db_path, read_only=True) as connection:
        return {name: connection.execute(sql).fetchall() for name, sql in _QUERIES.items()}
