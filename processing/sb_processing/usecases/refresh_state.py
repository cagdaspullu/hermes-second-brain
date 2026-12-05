"""RefreshState: bring the pending state up to date with the source (contract sections 5 and 8).

Order: the configuration is required first and the source is scanned next, so a configuration or source error
changes nothing and creates no directory. Only then does the use case look at the state. A state that cannot be
used is never repaired here: the use case fails closed and says that `recover` or `rebuild` is the way forward.

This module also holds the two steps the sibling use cases share: `load_state` and `reconcile_and_commit`.
"""

from dataclasses import dataclass
from typing import Optional

from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.usecases.check_config import CheckConfigRequest
from hermes_second_brain.usecases.scan_source import ScanSourceRequest
from sb_processing.domain.codec import decode_state, encode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode, state_corrupt
from sb_processing.domain.reconcile import reconcile
from sb_processing.domain.state import empty_state
from sb_processing.usecases.requests import RefreshResult, StatusCounts

WAY_FORWARD = " `recover` repairs it from the previous generation, `rebuild` starts the state over."
_FAIL_CLOSED_CODES = frozenset(
    {
        ProcessingErrorCode.STATE_CORRUPT,
        ProcessingErrorCode.STATE_UNSUPPORTED,
        ProcessingErrorCode.STATE_TOO_LARGE,
        ProcessingErrorCode.STATE_ROOT_MISMATCH,
    }
)


@dataclass(frozen=True)
class LoadedState:
    state: object  # ProcessingState; None (`read_stored_state`) or the empty state (`load_state`) when nothing is stored
    data: Optional[bytes]  # the exact stored bytes of the current state, None when there is none


def _with_way_forward(error):
    if error.code not in _FAIL_CLOSED_CODES:
        return error
    return ProcessingError(error.code, error.message + WAY_FORWARD)


def _read_stored(reader):
    data = reader.read_current()
    if data is None:
        if reader.read_previous() is not None:
            raise state_corrupt("state.json is missing while state.prev.json exists")
        return LoadedState(None, None)
    return LoadedState(decode_state(data), data)


def read_stored_state(reader):
    """Decode the current state from a store or a session (both have `read_current` and `read_previous`).

    `state` is None when nothing is stored. Anything unusable raises, with the way forward in the message."""
    try:
        return _read_stored(reader)
    except ProcessingError as error:
        raise _with_way_forward(error) from error


def load_state(reader, root_id):
    """Like `read_stored_state`, for the source root `root_id`: nothing stored is the empty state; another root fails closed."""
    stored = read_stored_state(reader)
    if stored.state is None:
        return LoadedState(empty_state(root_id), None)
    if stored.state.root_id != root_id:
        mismatch = ProcessingError(ProcessingErrorCode.STATE_ROOT_MISMATCH, "the state belongs to another source root")
        raise _with_way_forward(mismatch)
    return stored


def reconcile_and_commit(session, loaded, scan):
    """Reconcile `loaded` with `scan`; commit only when something changed (an unchanged state writes nothing)."""
    reconciled = reconcile(loaded.state, scan)
    state = reconciled.state
    counts = StatusCounts.of_state(state)
    if not reconciled.changed:
        return RefreshResult(False, state.generation, counts, (), True)
    committed = session.commit(encode_state(state), loaded.data)
    return RefreshResult(True, state.generation, counts, reconciled.transitions, committed.directory_synced)


def scan_finds_nothing(scan):
    return not scan.entries and not scan.errors


def nothing_recorded_result():
    return RefreshResult(False, 0, StatusCounts(0, 0, 0, 0), (), True)


class RefreshState:
    def __init__(self, check_config, scan_source, state_stores):
        self._check_config = check_config
        self._scan_source = scan_source
        self._state_stores = state_stores

    def execute(self, request):
        config = self._check_config.require(CheckConfigRequest(request.config_path)).config
        scan = self._scan_source.execute(ScanSourceRequest(config.source_root, config.scan, keep_text=False))
        store = self._state_stores.open(config.state_dir, (config.source_root,))
        root_id = make_root_id(config.source_root)
        if scan_finds_nothing(scan) and load_state(store, root_id).data is None:
            return nothing_recorded_result()  # no state and nothing to record: create nothing, not even the lock
        with store.exclusive() as session:
            return reconcile_and_commit(session, load_state(session, root_id), scan)
