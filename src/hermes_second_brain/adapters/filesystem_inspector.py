"""PathInspector adapter: read-only facts about the source root and path identity.

Nothing here creates, writes, touches or probes by writing; `os.access` is advisory only.
"""

import os

from hermes_second_brain.domain.source_root import SourceFacts


def _canonical_source_root(root):
    try:
        return os.path.realpath(root, strict=True)
    except (OSError, RuntimeError):
        return None


def _existing_stat(path):
    try:
        return os.stat(path)
    except OSError:
        return None


def _ancestors_and_self(path):
    while True:
        yield path
        parent = os.path.dirname(path)
        if parent == path:
            return
        path = parent


def _contains_same_file(candidates, other_stat):
    for candidate in _ancestors_and_self(candidates):
        candidate_stat = _existing_stat(candidate)
        if candidate_stat is not None and os.path.samestat(candidate_stat, other_stat):
            return True
    return False


class FilesystemPathInspector:
    def __init__(self, access=os.access, scandir=os.scandir, statvfs=getattr(os, "statvfs", None)):
        self._access = access
        self._scandir = scandir
        self._statvfs = statvfs

    def inspect_source(self, root):
        canonical = _canonical_source_root(root)
        if canonical is None:
            return SourceFacts(None, False, False, False, False, None)
        is_directory = os.path.isdir(canonical)
        return SourceFacts(
            canonical_root=canonical,
            exists=True,
            is_directory=is_directory,
            readable=is_directory and self._can_list(canonical),
            writable_by_process=bool(self._access(canonical, os.W_OK)),
            mount_read_only=self._mount_read_only(canonical),
        )

    def canonicalize(self, path):
        return os.path.realpath(path)

    def locations_overlap(self, source_root, state_dir):
        source_stat = _existing_stat(source_root)
        if source_stat is None:
            return False
        if _contains_same_file(state_dir, source_stat):
            return True
        state_stat = _existing_stat(state_dir)
        return state_stat is not None and _contains_same_file(source_root, state_stat)

    def _can_list(self, directory):
        if not self._access(directory, os.R_OK | os.X_OK):
            return False
        try:
            with self._scandir(directory) as entries:
                next(entries, None)
        except OSError:
            return False
        return True

    def _mount_read_only(self, path):
        try:
            return bool(self._statvfs(path).f_flag & os.ST_RDONLY)
        except (AttributeError, OSError, TypeError):
            return None
