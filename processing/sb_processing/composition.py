"""Composition root of the processing module: the only module that wires concrete adapters to the use cases.

`build_processing(environment=None)` binds the first package's configuration, path inspection and read-only source
tree adapters (the same ones `hermes_second_brain.composition` uses) and the file state store. There is no CLI:
the object it returns is the library surface of contract section 13.
"""

import os
from dataclasses import dataclass

from hermes_second_brain.adapters.filesystem_inspector import FilesystemPathInspector
from hermes_second_brain.adapters.filesystem_source_tree import FilesystemSourceTrees
from hermes_second_brain.adapters.toml_config_source import TomlConfigSource
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.scan_source import ScanSource
from sb_processing.adapters.state_store import FileStateStore
from sb_processing.usecases.mark_done import MarkDone
from sb_processing.usecases.rebuild_state import RebuildState
from sb_processing.usecases.recover_state import RecoverState
from sb_processing.usecases.refresh_state import RefreshState
from sb_processing.usecases.requests import (
    MarkDoneRequest, RebuildRequest, RecoverRequest, RefreshRequest, ShowRequest,
)
from sb_processing.usecases.show_state import ShowState


class FileStateStores:
    """The `StateStores` port bound to the file store."""

    def open(self, state_dir, forbidden_roots):
        return FileStateStore(state_dir, forbidden_roots)


@dataclass(frozen=True)
class Processing:
    refresh_state: RefreshState
    recover_state: RecoverState
    rebuild_state: RebuildState
    show_state: ShowState
    mark_done_state: MarkDone

    def refresh(self, config_path):
        return self.refresh_state.execute(RefreshRequest(config_path))

    def recover(self, config_path):
        return self.recover_state.execute(RecoverRequest(config_path))

    def rebuild(self, config_path):
        return self.rebuild_state.execute(RebuildRequest(config_path))

    def show(self, config_path):
        return self.show_state.execute(ShowRequest(config_path))

    def mark_done(self, config_path, source_path, sha256):
        return self.mark_done_state.execute(MarkDoneRequest(config_path, source_path, sha256))


def build_processing(environment=None):
    environment = os.environ if environment is None else environment
    check_config = CheckConfig(TomlConfigSource(environment), FilesystemPathInspector())
    scan_source = ScanSource(FilesystemSourceTrees())
    state_stores = FileStateStores()
    return Processing(
        refresh_state=RefreshState(check_config, scan_source, state_stores),
        recover_state=RecoverState(check_config, state_stores),
        rebuild_state=RebuildState(check_config, scan_source, state_stores),
        show_state=ShowState(check_config, state_stores),
        mark_done_state=MarkDone(check_config, state_stores),
    )
