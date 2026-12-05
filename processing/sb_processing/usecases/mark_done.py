"""MarkDone: settle one pending note (contract section 5, `mark_done`).

This is not an ACK: there is no validation, no receipt and no output, and the source is never read or scanned.
There is no production caller in P3.1; the first one is reserved for P3.3, which is not released.

Under the lock the state is read, the pending note holding exactly that fingerprint becomes `done`, and the next
generation is committed. A refusal (`UNKNOWN_NOTE`, `NOT_PENDING`, `STALE_FINGERPRINT`, or an unusable state)
writes nothing. Without any state the note is unknown, and nothing is locked or created.
"""

from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.usecases.check_config import CheckConfigRequest
from sb_processing.domain.codec import encode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.usecases.refresh_state import load_state
from sb_processing.usecases.requests import MarkDoneResult


def _unknown_note():
    return ProcessingError(ProcessingErrorCode.UNKNOWN_NOTE, "no such note in the state")


class MarkDone:
    """Settle one pending note by its fingerprint: not an ACK (no validation, receipt or output, the source is never
    read), and no production caller exists in P3.1; the first is reserved for P3.3."""

    def __init__(self, check_config, state_stores):
        self._check_config = check_config
        self._state_stores = state_stores

    def execute(self, request):
        config = self._check_config.require(CheckConfigRequest(request.config_path)).config
        store = self._state_stores.open(config.state_dir, (config.source_root,))
        root_id = make_root_id(config.source_root)
        if load_state(store, root_id).data is None:
            raise _unknown_note()  # lock-less: no state, so no note; the lock and the directory stay uncreated
        with store.exclusive() as session:
            loaded = load_state(session, root_id)
            settled = loaded.state.with_done(request.source_path, request.sha256)
            committed = session.commit(encode_state(settled), loaded.data)
            return MarkDoneResult(settled.generation, committed.directory_synced)
