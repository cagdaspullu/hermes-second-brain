"""Conversion between observed paths and manifest entries."""

import posixpath

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.manifest import Entry
from sb_installer.domain.tree import OTHER


def entry_below(root, tree_entry):
    """Manifest entry (path relative to `root`) for an observed path below `root`."""
    if tree_entry.kind == OTHER:
        raise InstallerError("verify_failed", "the new version contains a file that is neither a regular file, a directory nor a link")
    return Entry(posixpath.relpath(tree_entry.path, root), tree_entry.kind, tree_entry.mode, tree_entry.sha256, tree_entry.target)


def entry_at(tree_entry):
    """Manifest entry with an absolute path (bin link, skill file)."""
    return Entry(tree_entry.path, tree_entry.kind, tree_entry.mode, tree_entry.sha256, tree_entry.target)
