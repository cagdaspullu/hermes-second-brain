"""Source fingerprint (contract section 3): the root-relative path and the SHA-256 of the raw bytes of a note.

Both parts are exactly what the P1 scan produces (`ScanEntry`). Size, mtime and inode are never identity. The
path rules are the P1 ones (`SourcePath`), reused, not copied. Invalid input raises `ValueError`.
"""

import re
from dataclasses import dataclass

from hermes_second_brain.domain.source_path import InvalidSourcePath, SourcePath

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def is_sha256_hex(value):
    return type(value) is str and _SHA256_HEX.fullmatch(value) is not None


def checked_sha256(value):
    if not is_sha256_hex(value):
        raise ValueError("a sha256 must be 64 lowercase hex characters")
    return value


def checked_source_path(value):
    """`value` itself when it is a valid root-relative POSIX NFC path in the sense of the P1 scan."""
    if SourcePath.parse(value).text != value:
        raise InvalidSourcePath("a source path must be in NFC form")
    return value


@dataclass(frozen=True)
class Fingerprint:
    source_path: str
    sha256: str

    def __post_init__(self):
        checked_source_path(self.source_path)
        checked_sha256(self.sha256)

    @classmethod
    def of_scan_entry(cls, entry):
        return cls(entry.source_path, entry.sha256)
