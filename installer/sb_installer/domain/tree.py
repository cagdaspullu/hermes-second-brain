"""What one path looks like on disk, as the installer records and compares it."""

from dataclasses import dataclass

FILE = "file"
SYMLINK = "symlink"
DIR = "dir"
OTHER = "other"


@dataclass(frozen=True)
class TreeEntry:
    """An observed path: absolute path, kind, mode ('0644'; None for symlinks), sha256 (files), target (symlinks)."""

    path: str
    kind: str
    mode: object = None
    sha256: object = None
    target: object = None
