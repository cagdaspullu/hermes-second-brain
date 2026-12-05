"""FileStateStore: the file adapter of the StateStore port (contract sections 6-9, card decisions D1-D6).

Bytes in, bytes out. A store is bound to one state directory. Reads and listing take no lock and create nothing;
`exclusive()` takes flock(LOCK_EX|LOCK_NB) and is the only place that creates directories and the lock file.
Production never passes `crash_point`; tests use it to stop or fail at the six fixed points of the commit.
"""

import contextlib
import os

from sb_processing.adapters import durable_files, state_dir
from sb_processing.adapters.state_dir import LOCK_NAME, PREVIOUS_NAME, QUARANTINE_NAME, STATE_NAME
from sb_processing.adapters.store_errors import translating_os_errors
from sb_processing.usecases.ports import CURRENT, PREVIOUS, CommitResult, StoreListing

CRASH_POINTS = (
    "after_lock",
    "before_prev_replace",
    "after_prev_replace",
    "after_state_temp_written",
    "after_commit_replace",
    "after_commit_dirsync",
)
_QUARANTINE_SOURCES = {CURRENT: (STATE_NAME, "state"), PREVIOUS: (PREVIOUS_NAME, "prev")}


def _no_crash_point(point):
    return None


def _require_bytes(value, label):
    if type(value) is not bytes:
        raise TypeError(f"{label} must be bytes")


class FileStateStore:
    def __init__(self, state_dir_path, forbidden_roots=(), crash_point=None, fsync=None):
        self._state_dir = os.fspath(state_dir_path)
        self._forbidden_roots = tuple(os.fspath(root) for root in forbidden_roots)
        self._crash_point = _no_crash_point if crash_point is None else crash_point
        self._fsync = durable_files.platform_fsync if fsync is None else fsync

    def read_current(self):
        return self._read(STATE_NAME)

    def read_previous(self):
        return self._read(PREVIOUS_NAME)

    def list_names(self):
        with translating_os_errors():
            processing = state_dir.locate_processing(self._state_dir, self._forbidden_roots)
            return StoreListing((), ()) if processing is None else state_dir.list_store_names(processing)

    @contextlib.contextmanager
    def exclusive(self):
        with translating_os_errors():
            processing = state_dir.prepare_processing(self._state_dir, self._forbidden_roots, self._fsync)
            lock = durable_files.acquire_lock(os.path.join(processing, LOCK_NAME))
        try:
            self._crash_point("after_lock")
            yield _Session(processing, self._crash_point, self._fsync)
        finally:
            durable_files.release_lock(lock)

    def _read(self, name):
        with translating_os_errors():
            processing = state_dir.locate_processing(self._state_dir, self._forbidden_roots)
            return None if processing is None else state_dir.read_state_file(processing, name)


class _Session:
    def __init__(self, processing, crash_point, fsync):
        self._processing = processing
        self._crash_point = crash_point
        self._fsync = fsync

    def read_current(self):
        return self._read(STATE_NAME)

    def read_previous(self):
        return self._read(PREVIOUS_NAME)

    def commit(self, new_bytes, previous_bytes):
        _require_bytes(new_bytes, "new_bytes")
        if previous_bytes is not None:
            _require_bytes(previous_bytes, "previous_bytes")
        with translating_os_errors():
            self._crash_point("before_prev_replace")
            if previous_bytes is not None:
                self._replace_through_temp(previous_bytes, PREVIOUS_NAME)
            self._crash_point("after_prev_replace")
            if previous_bytes is not None:
                durable_files.fsync_directory(self._processing, self._fsync)  # failing here: nothing is committed yet
            return self._write_state(new_bytes)

    def restore_previous(self, previous_bytes):
        _require_bytes(previous_bytes, "previous_bytes")
        with translating_os_errors():
            return self._write_state(previous_bytes)

    def quarantine(self, which):
        if which not in _QUARANTINE_SOURCES:
            raise ValueError("which must be 'current' or 'previous'")
        file_name, prefix = _QUARANTINE_SOURCES[which]
        with translating_os_errors():
            source = os.path.join(self._processing, file_name)
            os.lstat(source)  # a missing file is an error before anything is created
            directory = os.path.join(self._processing, QUARANTINE_NAME)
            state_dir.ensure_private_directory(directory, self._fsync)
            target_name = _unused_quarantine_name(directory, prefix)
            durable_files.rename_file(source, os.path.join(directory, target_name))
            durable_files.fsync_directory(directory, self._fsync)
            durable_files.fsync_directory(self._processing, self._fsync)
            return target_name

    def remove_temporaries(self):
        with translating_os_errors():
            removed = []
            for name in sorted(os.listdir(self._processing)):
                path = os.path.join(self._processing, name)
                if state_dir.is_temp_name(name) and state_dir.is_regular_file(path):
                    durable_files.remove_file(path)
                    removed.append(name)
            if removed:
                durable_files.fsync_directory(self._processing, self._fsync)
            return tuple(removed)

    def _read(self, name):
        with translating_os_errors():
            return state_dir.read_state_file(self._processing, name)

    def _write_state(self, data):
        self._replace_through_temp(data, STATE_NAME, lambda: self._crash_point("after_state_temp_written"))
        self._crash_point("after_commit_replace")
        synced = self._sync_directory_after_commit()
        self._crash_point("after_commit_dirsync")
        return CommitResult(directory_synced=synced)

    def _replace_through_temp(self, data, target_name, before_replace=None):
        temp_path = os.path.join(self._processing, durable_files.write_temp_file(self._processing, data, self._fsync))
        try:
            if before_replace is not None:
                before_replace()
            durable_files.replace_file(temp_path, os.path.join(self._processing, target_name))
        except Exception:
            durable_files.remove_quietly(temp_path)
            raise

    def _sync_directory_after_commit(self):
        """The replace has happened and the new state stands: a failing directory sync is reported, not raised."""
        try:
            durable_files.fsync_directory(self._processing, self._fsync)
        except OSError:
            return False
        return True


def _unused_quarantine_name(directory, prefix):
    taken = set(os.listdir(directory))
    number = 1
    while f"{prefix}-{number}.json" in taken:
        number += 1
    return f"{prefix}-{number}.json"
