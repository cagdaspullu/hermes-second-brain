"""Scan value objects and the pure comparison of two scans (AD-5).

A scan lists the notes below the source root. `ScanEntry.source_path` is the NFC-normalised
root-relative POSIX path (see `source_path.SourcePath`); `sha256` is the hex SHA-256 of the raw
file bytes. Entries and errors are always ordered by the UTF-8 bytes of their path.
"""

from dataclasses import dataclass, field
from enum import Enum

# A note larger than this is a scan error (`too_large`). A constant, not configurable.
MAX_NOTE_BYTES = 8 * 1024 * 1024


class ScanErrorReason(Enum):
    UNREADABLE = "unreadable"  # any OS error, including a file that vanished or is not a regular file
    NOT_UTF8 = "not_utf8"  # strict UTF-8 decoding failed (a BOM is kept as U+FEFF)
    TOO_LARGE = "too_large"  # more than MAX_NOTE_BYTES bytes
    HAS_NUL = "has_nul"  # the text contains U+0000
    BAD_NAME = "bad_name"  # the name is not valid UTF-8; the file is never opened


@dataclass(frozen=True)
class ScanEntry:
    source_path: str
    sha256: str
    size_bytes: int
    # The decoded note text; only present when the scan was asked to keep it. Not part of the identity.
    text: object = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class ScanError:
    source_path: str  # for `bad_name`, undecodable bytes are shown as %XX
    reason: ScanErrorReason


@dataclass(frozen=True)
class ScanResult:
    entries: tuple
    errors: tuple


@dataclass(frozen=True)
class ScanDiff:
    added: tuple  # entries of `new` whose path is not in `old`
    updated: tuple  # entries of `new` whose path is in `old` with another sha256
    deleted: tuple  # entries of `old` whose path is not in `new`


def path_sort_key(source_path):
    return source_path.encode("utf-8")


def _by_path(entries):
    indexed = {}
    for entry in entries:
        if entry.source_path in indexed:
            raise ValueError(f"scan lists the path {entry.source_path!r} twice")
        indexed[entry.source_path] = entry
    return indexed


def _ordered(entries):
    return tuple(sorted(entries, key=lambda entry: path_sort_key(entry.source_path)))


def diff_scans(old, new):
    """Compare two scans. A rename is a deletion plus an addition; equal content at two paths stays two entries."""
    before, after = _by_path(old), _by_path(new)
    added = [entry for path, entry in after.items() if path not in before]
    deleted = [entry for path, entry in before.items() if path not in after]
    updated = [entry for path, entry in after.items() if path in before and before[path].sha256 != entry.sha256]
    return ScanDiff(_ordered(added), _ordered(updated), _ordered(deleted))


_NOTE_SUFFIXES = ("md", "markdown")


def is_note_name(name):
    """A note has a (case-insensitive) `.md` or `.markdown` suffix after a non-empty stem."""
    stem, dot, suffix = name.rpartition(".")
    return bool(stem) and bool(dot) and suffix.lower() in _NOTE_SUFFIXES
