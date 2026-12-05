"""Ports owned by the use-case layer; adapters in the outer layer implement them."""

from dataclasses import dataclass
from enum import Enum
from typing import ContextManager, Mapping, Optional, Protocol, Sequence

from hermes_second_brain.domain.index_snapshot import IndexedNote, IndexMeta, IndexSnapshot
from hermes_second_brain.domain.source_path import SourcePath
from hermes_second_brain.domain.source_root import SourceFacts


@dataclass(frozen=True)
class ConfigLocation:
    path: Optional[str]  # absolute config file path, None when no config is discoverable
    environment_consulted: bool  # whether SECOND_BRAIN_CONFIG had to be looked at


@dataclass(frozen=True)
class Fts5Availability:
    available: bool
    detail: str


class ConfigSource(Protocol):
    def locate(self, explicit_path: Optional[str]) -> ConfigLocation:
        """Apply the precedence --config > SECOND_BRAIN_CONFIG > default file."""

    def read(self, path: str) -> Mapping:
        """Return the raw TOML mapping or raise SecondBrainError(CONFIG_INVALID)."""

    def default_state_dir(self) -> Optional[str]:
        """Absolute default state directory, None when it cannot be derived."""


class PathInspector(Protocol):
    def inspect_source(self, root: str) -> SourceFacts:
        """Read-only facts about the source root; never writes to it."""

    def canonicalize(self, path: str) -> str:
        """Non-strict canonical form (symlinks resolved as far as the path exists)."""

    def locations_overlap(self, source_root: str, state_dir: str) -> bool:
        """True when the two paths are the same place, or one lies under the other, by file identity."""


class Fts5Probe(Protocol):
    def probe(self) -> Fts5Availability:
        """Report whether the runtime's SQLite can host an FTS5 index."""


class EntryKind(Enum):
    FILE = "file"  # a regular file (as listed; the adapter re-checks it when opening)
    DIR = "dir"
    SYMLINK = "symlink"  # any symlink: to a file or directory, dangling, cyclic or pointing outside the root
    OTHER = "other"  # FIFO, socket, device


@dataclass(frozen=True)
class TreeEntry:
    name: str  # the on-disk name as decoded by the OS; undecodable bytes appear as lone surrogates
    kind: EntryKind


class TreeUnreadable(Exception):
    """A directory could not be listed or a file could not be read (any OS error, vanished, swapped)."""


class SourceTree(Protocol):
    """Read-only view of the source tree. Never creates, modifies or follows anything."""

    def list_dir(self, directory: SourcePath) -> Sequence[TreeEntry]:
        """Entries of `directory` (SourcePath.root() is the source root); raises TreeUnreadable."""

    def read_bytes(self, path: SourcePath, limit: int) -> bytes:
        """At most `limit` bytes of the regular file at `path`; raises TreeUnreadable."""


class SourceTreeOpener(Protocol):
    def open(self, root: str) -> ContextManager[SourceTree]:
        """Open the canonical source root for one scan; the root itself failing is IO_ERROR."""


class IndexBuilder(Protocol):
    def replace_index(self, state_dir: str, snapshot: IndexSnapshot) -> None:
        """Atomically make `snapshot` the index below `state_dir`; on any failure the previous index stays."""


class IndexReader(Protocol):
    def read_meta(self) -> IndexMeta:
        """The index meta facts; a different schema, tokenizer or fold version is INDEX_CORRUPT."""

    def list_notes(self) -> Sequence[IndexedNote]:
        """Every indexed note, in path order."""


@dataclass(frozen=True)
class IndexHit:
    """One matching chunk as the index returns it: the full chunk text and the raw FTS5 rank (smaller = better)."""

    path: str
    chunk_id: str
    ordinal: int
    line_start: int
    line_end: int
    text: str
    source_sha256: str
    rank: float


class IndexSearcher(Protocol):
    def search(self, match_expression: str, limit: int) -> Sequence[IndexHit]:
        """At most `limit` hits for the FTS5 MATCH expression, best first (rank, then path, then ordinal)."""


class IndexSession(IndexReader, IndexSearcher, Protocol):
    """What an open index offers: its meta and notes, and search."""


class IndexReaders(Protocol):
    def open(self, state_dir: str) -> ContextManager[IndexSession]:
        """Open the index below `state_dir` read-only: no index is INDEX_MISSING, an unusable one INDEX_CORRUPT."""
