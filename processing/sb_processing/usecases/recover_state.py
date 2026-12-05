"""RecoverState: explicit repair of a damaged state (contract section 8, `recover`).

It never scans the source and never changes a valid current state. Orphan temporary files go first; then a damaged
current state is moved to quarantine and the previous generation, when valid, takes its place; a state with both
generations damaged is quarantined and left absent (the next refresh builds a fresh one). A state belonging to
another source root is a valid state for that root, not damage: only `rebuild` resets it.
"""

from dataclasses import dataclass
from typing import Optional

from hermes_second_brain.usecases.check_config import CheckConfigRequest
from sb_processing.domain.codec import decode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.usecases.ports import CURRENT, PREVIOUS, StoreListing
from sb_processing.usecases.requests import RecoveryAction, RecoveryReport

_UNREADABLE = frozenset({ProcessingErrorCode.STATE_TOO_LARGE, ProcessingErrorCode.STATE_UNSAFE})


@dataclass(frozen=True)
class Generation:
    """One stored generation as recovery sees it: present at all, and valid (decodes) with its exact bytes."""

    present: bool
    valid: bool
    data: Optional[bytes]


NOT_STORED = Generation(False, False, None)


def _decodes(data):
    try:
        decode_state(data)
    except ProcessingError:
        return False
    return True


def inspect_generation(read):
    """Look at a stored file through `read`; a file that cannot be read at all (too large, a link) is present and invalid."""
    try:
        data = read()
    except ProcessingError as error:
        if error.code in _UNREADABLE:
            return Generation(True, False, None)
        raise
    return NOT_STORED if data is None else Generation(True, _decodes(data), data)


def nothing_stored(store):
    """Lock-less: no current, no previous, no temporary file and nothing in quarantine."""
    current, previous = inspect_generation(store.read_current), inspect_generation(store.read_previous)
    return not current.present and not previous.present and store.list_names() == StoreListing((), ())


def _report(action, quarantined, removed):
    return RecoveryReport(action, tuple(quarantined), tuple(removed))


class RecoverState:
    def __init__(self, check_config, state_stores):
        self._check_config = check_config
        self._state_stores = state_stores

    def execute(self, request):
        config = self._check_config.require(CheckConfigRequest(request.config_path)).config
        store = self._state_stores.open(config.state_dir, (config.source_root,))
        if nothing_stored(store):
            return _report(RecoveryAction.ABSENT, (), ())
        with store.exclusive() as session:
            removed = session.remove_temporaries()
            return self._recover(session, removed)

    @staticmethod
    def _recover(session, removed):
        current = inspect_generation(session.read_current)
        if current.valid:
            return _report(RecoveryAction.NONE, (), removed)
        previous = inspect_generation(session.read_previous)
        quarantined = [session.quarantine(CURRENT)] if current.present else []
        if previous.valid:
            session.restore_previous(previous.data)
            return _report(RecoveryAction.RESTORED_FROM_PREVIOUS, quarantined, removed)
        if previous.present:
            quarantined.append(session.quarantine(PREVIOUS))
        action = RecoveryAction.REBUILT_EMPTY if quarantined else RecoveryAction.ABSENT
        return _report(action, quarantined, removed)
