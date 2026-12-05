"""ShowState: a read-only summary of the pending state. Lock-less; it creates nothing and repairs nothing.

A state that cannot be used fails exactly as `refresh` does (corrupt, unsupported, too large). A state that
belongs to another source root is reported with `root_matches` False instead of being refused: showing it is how
a person finds out that `rebuild` is needed.
"""

from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.usecases.check_config import CheckConfigRequest
from sb_processing.usecases.recover_state import inspect_generation
from sb_processing.usecases.refresh_state import read_stored_state
from sb_processing.usecases.requests import StateSummary, StatusCounts

_NO_STATE = StateSummary(False, 0, StatusCounts(0, 0, 0, 0), None, False)


class ShowState:
    def __init__(self, check_config, state_stores):
        self._check_config = check_config
        self._state_stores = state_stores

    def execute(self, request):
        config = self._check_config.require(CheckConfigRequest(request.config_path)).config
        store = self._state_stores.open(config.state_dir, (config.source_root,))
        state = read_stored_state(store).state
        if state is None:
            return _NO_STATE
        root_matches = state.root_id == make_root_id(config.source_root)
        previous_present = inspect_generation(store.read_previous).present
        return StateSummary(True, state.generation, StatusCounts.of_state(state), root_matches, previous_present)
