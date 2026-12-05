"""Uninstall planning (D8, R10): which observed paths of a managed tree may be deleted. Pure; nothing is read here."""

import posixpath
from dataclasses import dataclass

from sb_installer.domain.drift import entry_matches
from sb_installer.domain.report import Preserved
from sb_installer.domain.tree import DIR


@dataclass(frozen=True)
class TreeRemoval:
    """`whole`: every observed path matches, remove the tree in one go. Otherwise delete `delete` (deepest first) and keep the rest."""

    whole: bool
    delete: tuple
    preserved: tuple


def plan_tree_removal(expected, observed):
    """`expected`: absolute path -> manifest Entry (with absolute path); `observed`: TreeEntry list of the tree on disk.

    A path is deletable only if it is listed and still matches. A directory that holds a kept path is kept too (without being
    reported: the kept path is the finding). Paths the manifest lists but the disk lacks are ignored.
    """
    children = {}
    for entry in observed:
        children.setdefault(posixpath.dirname(entry.path), []).append(entry.path)
    kept, preserved, delete = set(), [], []
    for entry in sorted(observed, key=lambda e: (-e.path.count("/"), e.path)):
        listed = expected.get(entry.path)
        if listed is None or not entry_matches(listed, entry):
            kept.add(entry.path)
            preserved.append(Preserved(entry.path, "not listed in the manifest" if listed is None else "modified since install"))
        elif entry.kind == DIR and any(child in kept for child in children.get(entry.path, ())):
            kept.add(entry.path)
        else:
            delete.append(entry.path)
    return TreeRemoval(whole=not kept, delete=tuple(delete), preserved=tuple(sorted(preserved, key=lambda p: p.path)))
