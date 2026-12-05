"""In-memory fakes of the ports the processing use cases depend on (unit tests only; nothing touches a disk).

`FakeStateStore` implements the P3.1-2 `StateStore` / `StateSession` ports with the same observable rules as the
file store: lock-less reads, one exclusive session, the previous generation written before the current one,
quarantine names `state-<n>.json` / `prev-<n>.json`. Every call is appended to `events`, so a test can prove
what a use case did NOT do (no lock, no commit, no scan).
"""

import contextlib
import hashlib
from types import SimpleNamespace

from hermes_second_brain.domain.config import Config, ScanSettings
from hermes_second_brain.domain.scan import ScanEntry, ScanError, ScanErrorReason, ScanResult
from hermes_second_brain.usecases.check_config import ConfigReport
from hermes_second_brain.domain.index_snapshot import make_root_id
from sb_processing.domain.codec import encode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.domain.reconcile import reconcile
from sb_processing.domain.state import empty_state
from sb_processing.usecases.ports import CURRENT, PREVIOUS, CommitResult, StoreListing

SOURCE_ROOT = "/fake/source-root"
STATE_DIR = "/fake/state-dir"
CONFIG_FILE = "/fake/config.toml"


def sha256_of(content):
    return hashlib.sha256(content).hexdigest()


def entry(path, content=b"note"):
    return ScanEntry(path, sha256_of(content), len(content))


def blocked(path, reason=ScanErrorReason.UNREADABLE):
    return ScanError(path, reason)


def scan_of(entries=(), errors=()):
    return ScanResult(tuple(entries), tuple(errors))


def state_bytes(*entries, errors=(), source_root=SOURCE_ROOT):
    """The canonical bytes of the generation-1 state a refresh of this scan would write."""
    reconciled = reconcile(empty_state(make_root_id(source_root)), scan_of(entries, errors))
    return encode_state(reconciled.state)


class FakeCheckConfig:
    def __init__(self, source_root=SOURCE_ROOT, state_dir=STATE_DIR, error=None):
        self.requests = []
        self._error = error
        self.config = Config(source_root, state_dir, ScanSettings((), True), "personal", ())

    def require(self, request):
        self.requests.append(request)
        if self._error is not None:
            raise self._error
        return ConfigReport(False, CONFIG_FILE, config=self.config)


class FakeScanSource:
    def __init__(self, result=None, error=None):
        self.result = scan_of() if result is None else result
        self.error = error
        self.requests = []

    def execute(self, request):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return self.result


class FakeStateStore:
    def __init__(self, current=None, previous=None, directory_synced=True):
        self.files = {CURRENT: current, PREVIOUS: previous}
        self.temporaries = []
        self.quarantined = {}
        self.events = []
        self.directory_synced = directory_synced
        self.locked = False
        self.read_errors = {}  # CURRENT / PREVIOUS -> exception raised by the lock-less and the locked read

    # ---- lock-less side -------------------------------------------------------------------------------------
    def read_current(self):
        return self._read(CURRENT)

    def read_previous(self):
        return self._read(PREVIOUS)

    def list_names(self):
        self.events.append("list_names")
        return StoreListing(tuple(sorted(self.temporaries)), tuple(sorted(self.quarantined)))

    @contextlib.contextmanager
    def exclusive(self):
        if self.locked:
            raise ProcessingError(ProcessingErrorCode.STATE_LOCKED, "the state is locked")
        self.events.append("exclusive")
        try:
            yield _FakeSession(self)
        finally:
            self.events.append("released")

    def _read(self, which):
        self.events.append(f"read_{which}")
        if which in self.read_errors:
            raise self.read_errors[which]
        return self.files[which]

    # ---- helpers for assertions -------------------------------------------------------------------------------
    def count(self, event):
        return self.events.count(event)

    @property
    def wrote(self):
        return any(event.startswith(("commit", "restore", "quarantine", "remove")) for event in self.events)


class _FakeSession:
    def __init__(self, store):
        self._store = store

    def read_current(self):
        return self._store._read(CURRENT)

    def read_previous(self):
        return self._store._read(PREVIOUS)

    def commit(self, new_bytes, previous_bytes):
        store = self._store
        store.events.append("commit")
        if previous_bytes is not None:
            store.files[PREVIOUS] = previous_bytes
        store.files[CURRENT] = new_bytes
        return CommitResult(store.directory_synced)

    def restore_previous(self, previous_bytes):
        store = self._store
        store.events.append("restore_previous")
        store.files[CURRENT] = previous_bytes
        return CommitResult(store.directory_synced)

    def quarantine(self, which):
        store = self._store
        store.events.append(f"quarantine_{which}")
        data = store.files[which]
        if data is None and which not in store.read_errors:
            raise ProcessingError(ProcessingErrorCode.STATE_IO, "no such file: ENOENT")
        prefix = "state" if which == CURRENT else "prev"
        number = 1
        while f"{prefix}-{number}.json" in store.quarantined:
            number += 1
        name = f"{prefix}-{number}.json"
        store.quarantined[name] = data
        store.files[which] = None
        store.read_errors.pop(which, None)
        return name

    def remove_temporaries(self):
        store = self._store
        store.events.append("remove_temporaries")
        removed, store.temporaries = tuple(sorted(store.temporaries)), []
        return removed


class FakeStateStores:
    """The `StateStores` port: hands out one prepared store and remembers what it was asked for."""

    def __init__(self, store=None):
        self.store = FakeStateStore() if store is None else store
        self.opened = []

    def open(self, state_dir, forbidden_roots):
        self.opened.append(SimpleNamespace(state_dir=state_dir, forbidden_roots=tuple(forbidden_roots)))
        return self.store
