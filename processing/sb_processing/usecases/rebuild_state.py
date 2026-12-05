"""RebuildState: explicit reset of the state, then a refresh from the empty state (contract section 8, `rebuild`).

Even a valid state is reset. Under one lock hold the previous generation is moved to quarantine FIRST and the
current one second, so a crash between the two moves leaves a valid current state and no previous generation, never
the reverse. Then the source scan is reconciled with the empty state: generation 1, every readable note pending,
every scan error blocked. What was `done` is not carried over: until receipts exist (P3.3) that is the safe direction.
Like every mutating use case it scans before it changes anything, so a configuration or source error resets nothing.
"""

from dataclasses import replace

from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.usecases.check_config import CheckConfigRequest
from hermes_second_brain.usecases.scan_source import ScanSourceRequest
from sb_processing.domain.state import empty_state
from sb_processing.usecases.ports import CURRENT, PREVIOUS
from sb_processing.usecases.recover_state import inspect_generation
from sb_processing.usecases.refresh_state import (
    LoadedState, nothing_recorded_result, reconcile_and_commit, scan_finds_nothing,
)


def _holds_a_file(reader):
    """Lock-less or locked: is there a file at all, however damaged?"""
    return inspect_generation(reader.read_current).present or inspect_generation(reader.read_previous).present


def _quarantine_both_generations(session):
    """Previous first, then current; each only when it exists. Returns the new quarantine names."""
    names = []
    if inspect_generation(session.read_previous).present:
        names.append(session.quarantine(PREVIOUS))
    if inspect_generation(session.read_current).present:
        names.append(session.quarantine(CURRENT))
    return names


class RebuildState:
    def __init__(self, check_config, scan_source, state_stores):
        self._check_config = check_config
        self._scan_source = scan_source
        self._state_stores = state_stores

    def execute(self, request):
        config = self._check_config.require(CheckConfigRequest(request.config_path)).config
        scan = self._scan_source.execute(ScanSourceRequest(config.source_root, config.scan, keep_text=False))
        store = self._state_stores.open(config.state_dir, (config.source_root,))
        if scan_finds_nothing(scan) and not _holds_a_file(store):
            return nothing_recorded_result()  # nothing to reset, nothing to record: create nothing
        with store.exclusive() as session:
            quarantined = _quarantine_both_generations(session)
            fresh = LoadedState(empty_state(make_root_id(config.source_root)), None)
            result = reconcile_and_commit(session, fresh, scan)
            return replace(result, changed=result.changed or bool(quarantined))
