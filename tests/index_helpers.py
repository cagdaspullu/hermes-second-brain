"""Shared helpers for tests that build real indexes in temp directories."""

import hashlib
import os

from hermes_second_brain.domain.index_snapshot import IndexMeta, IndexSnapshot, snapshot_note

INDEX_RELATIVE_PATH = os.path.join("index", "index.sqlite3")


def note(path, text):
    data = text.encode("utf-8")
    return snapshot_note(path, hashlib.sha256(data).hexdigest(), len(data), text)


def snapshot(*notes, complete=True, error_count=0, root_id="r" * 64, version="0.1.0"):
    return IndexSnapshot(IndexMeta(version, root_id, complete, error_count), tuple(notes))


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def index_path(state_dir):
    return os.path.join(state_dir, INDEX_RELATIVE_PATH)
