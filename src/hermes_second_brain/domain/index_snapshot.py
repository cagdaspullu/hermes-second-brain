"""What an index contains, as plain immutable values (docs/INDEX_CONTRACT.md 'Schema').

A snapshot is the complete content of one index build: the meta facts and every note with its
chunks, in the order the index stores them (notes by UTF-8 path bytes, chunks by ordinal).
It holds no timestamps and no absolute paths, so equal source trees give equal snapshots.
"""

import hashlib
from dataclasses import dataclass

from hermes_second_brain.domain.chunking import chunk_note, make_chunk_id
from hermes_second_brain.domain.text_fold import fold_text

INDEX_SCHEMA_VERSION = 1
INDEX_TOKENIZER = "unicode61 remove_diacritics 2"
FOLD_VERSION = 1


@dataclass(frozen=True)
class IndexMeta:
    built_by_version: str
    root_id: str
    complete: bool
    error_count: int
    schema_version: int = INDEX_SCHEMA_VERSION
    tokenizer: str = INDEX_TOKENIZER
    fold_version: int = FOLD_VERSION


@dataclass(frozen=True)
class SnapshotChunk:
    chunk_id: str
    ordinal: int
    line_start: int
    line_end: int
    text: str  # the original (line-ending-normalised) text, shown in excerpts
    folded_text: str  # fold_text(text), the only text the full-text index sees


@dataclass(frozen=True)
class SnapshotNote:
    source_path: str
    sha256: str
    size_bytes: int
    chunks: tuple


@dataclass(frozen=True)
class IndexSnapshot:
    meta: IndexMeta
    notes: tuple

    @property
    def chunk_count(self):
        return sum(len(note.chunks) for note in self.notes)


@dataclass(frozen=True)
class IndexedNote:
    """A note as an existing index lists it; shaped like a ScanEntry so `diff_scans` accepts it."""

    source_path: str
    sha256: str
    size_bytes: int
    chunk_count: int


def make_root_id(canonical_root):
    """sha256 of the canonical root path bytes; identifies the root without storing the path."""
    return hashlib.sha256(canonical_root.encode("utf-8", "surrogateescape")).hexdigest()


def snapshot_note(source_path, sha256, size_bytes, text):
    chunks = tuple(
        SnapshotChunk(
            chunk_id=make_chunk_id(source_path, chunk.ordinal, chunk.text),
            ordinal=chunk.ordinal,
            line_start=chunk.line_start,
            line_end=chunk.line_end,
            text=chunk.text,
            folded_text=fold_text(chunk.text),
        )
        for chunk in chunk_note(text)
    )
    return SnapshotNote(source_path, sha256, size_bytes, chunks)
