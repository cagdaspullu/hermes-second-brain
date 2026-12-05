"""Post-commit cleanup shared by install, rollback and recovery: prune a version, keep exactly one backup."""

import posixpath

from sb_installer.domain.layout import is_txn_dir_name
from sb_installer.domain.report import Preserved
from sb_installer.domain.tree import DIR

KEPT_REASON = "modified since install or holds unlisted files; kept"


def prune_if_unmodified(fs, version_dir, expected):
    """Remove `version_dir` if it is exactly what `expected` (absolute path -> manifest Entry) lists; otherwise keep it.

    Returns None when the tree was removed (or was already gone), else the Preserved finding.
    """
    if fs.lstat(version_dir) is None:
        return None
    observed = {entry.path: entry for entry in fs.observe_tree(version_dir)}
    if len(observed) != len(expected) or any(_differs(entry, observed.get(path)) for path, entry in expected.items()):
        return Preserved(version_dir, KEPT_REASON)
    fs.remove_tree(version_dir)
    return None


def retain_backups(fs, layout, keep_txn):
    """Remove every backups/<txn> directory except `keep_txn` (None keeps none). Other names are not ours and stay."""
    for name in fs.list_names(layout.backups) or []:
        entry = fs.lstat(layout.backup_dir(name))
        if name != keep_txn and is_txn_dir_name(name) and entry is not None and entry.kind == DIR:
            fs.remove_tree(layout.backup_dir(name))


def remove_txn_dirs(fs, directory):
    """Remove the transaction directories inside `directory`, then the directory itself if nothing else is left.

    Returns True when something the installer did not create keeps the directory in place.
    """
    for name in fs.list_names(directory) or []:
        child = posixpath.join(directory, name)
        entry = fs.lstat(child)
        if is_txn_dir_name(name) and entry is not None and entry.kind == DIR:
            fs.remove_tree(child)
    if fs.list_names(directory) == []:
        fs.remove_dir(directory)
        return False
    return True


def _differs(entry, seen):
    if seen is None or seen.kind != entry.kind:
        return True
    return (seen.sha256, seen.mode, seen.target) != (entry.sha256, entry.mode, entry.target)
