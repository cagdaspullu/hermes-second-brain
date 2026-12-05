"""A synthetic world for the end-to-end processing tests: real temp directories, real P1 adapters, the real store.

`ProcessingWorld` is a P1 `SecurityWorld` (source root, config file, state directory under one temporary base) that
also owns a `build_processing()` object. Nothing outside the temporary base is read or written.
"""

import contextlib
import os
import sys

from sb_processing.composition import build_processing
from sb_processing.domain.codec import decode_state
from security.tree_snapshot import exact_snapshot
from security.world import SecurityWorld


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def picture(path):
    """The exact snapshot of a directory tree (types, hashes, modes, mtimes, inodes), or None when it does not exist."""
    return exact_snapshot(path) if os.path.lexists(path) else None


_AUDITED_READS = ("open", "os.scandir", "os.listdir")
_watched_roots = []


def _is_inside(path, root):
    return path != root and path.startswith(root + os.sep)


def _record_source_access(event, arguments):
    """An open with a directory descriptor (the P1 scan) names the entry relative to that directory: recorded as it is."""
    if _watched_roots and event in _AUDITED_READS and arguments and isinstance(arguments[0], (str, bytes)):
        path = os.fsdecode(arguments[0])
        for root, hits in _watched_roots:
            if not os.path.isabs(path):
                hits.append((event, path))
            elif _is_inside(path, root) or (event != "open" and path == root):
                hits.append((event, os.path.relpath(path, root)))


sys.addaudithook(_record_source_access)  # an audit hook cannot be removed; it records only inside `source_reads`


@contextlib.contextmanager
def source_reads(root):
    """Collect (event, relative path) of every open / directory listing at or below `root` made inside the block,
    plus every open made relative to a directory descriptor (the scan reads the tree that way)."""
    hits = []
    _watched_roots.append((root, hits))
    try:
        yield hits
    finally:
        _watched_roots.pop()


class ProcessingWorld(SecurityWorld):
    def setUp(self):
        super().setUp()
        self.processing = build_processing({})
        self.processing_dir = os.path.join(self.state, "processing")
        self.state_path = os.path.join(self.processing_dir, "state.json")
        self.prev_path = os.path.join(self.processing_dir, "state.prev.json")
        self.quarantine_dir = os.path.join(self.processing_dir, "quarantine")

    def place_state_deep(self, minimum_bytes):
        """Move the (not yet created) state dir to a nested path of at least `minimum_bytes` bytes and rewrite the config.

        Every component stays below the 255 byte limit of a file name; the config then names the deep state dir, so the
        absolute path of anything inside it is long (the path of an AF_UNIX socket must fit in 108 bytes).
        """
        parts = [self.base, "state"]
        while len(os.fsencode(os.path.join(*parts, "second-brain"))) < minimum_bytes:
            missing = minimum_bytes - len(os.fsencode(os.path.join(*parts, "second-brain")))
            parts.append("d" * min(200, missing + 1))
        self.state = os.path.join(*parts, "second-brain")
        self.processing_dir = os.path.join(self.state, "processing")
        self.state_path = os.path.join(self.processing_dir, "state.json")
        self.prev_path = os.path.join(self.processing_dir, "state.prev.json")
        self.quarantine_dir = os.path.join(self.processing_dir, "quarantine")
        self.write_config()
        return self.state

    # ---- the five operations on the world's own config ------------------------------------------------------------
    def refresh(self):
        return self.processing.refresh(self.config)

    def recover(self):
        return self.processing.recover(self.config)

    def rebuild(self):
        return self.processing.rebuild(self.config)

    def show(self):
        return self.processing.show(self.config)

    def mark_done(self, relative):
        """Settle the note at the sha256 the state holds for it."""
        return self.processing.mark_done(self.config, relative, self.records()[relative].sha256)

    # ---- looking at the world -------------------------------------------------------------------------------------
    def note(self, relative):
        return os.path.join(self.source, *relative.split("/"))

    def state_bytes(self):
        return read_bytes(self.state_path)

    def current(self):
        return decode_state(self.state_bytes())

    def records(self):
        return {record.source_path: record for record in self.current().records}

    def statuses(self):
        return {path: record.status.value for path, record in self.records().items()}

    def processing_files(self):
        return sorted(os.listdir(self.processing_dir))

    def quarantine_files(self):
        return sorted(os.listdir(self.quarantine_dir))

    def state_tree_picture(self):
        return picture(os.path.join(self.base, "state"))
