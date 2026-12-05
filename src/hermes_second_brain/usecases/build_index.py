"""Build the search index from the source notes: scan, chunk, assemble one snapshot, replace the index."""

from dataclasses import dataclass
from typing import Optional

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import IndexMeta, IndexSnapshot, make_root_id, snapshot_note
from hermes_second_brain.usecases.check_config import CheckConfigRequest
from hermes_second_brain.usecases.scan_source import ScanSourceRequest

FTS5_MISSING_MESSAGE = "the SQLite library of this Python has no FTS5 support; run `second-brain doctor`"


@dataclass(frozen=True)
class BuildIndexRequest:
    config_path: Optional[str] = None


@dataclass(frozen=True)
class BuildReport:
    notes: int
    chunks: int
    complete: bool
    errors: tuple  # ScanError per file that could not be indexed

    @property
    def error(self):
        """The INDEX_INCOMPLETE error describing the failed files, or None for a complete build."""
        if self.complete:
            return None
        count = len(self.errors)
        files = "1 source file" if count == 1 else f"{count} source files"
        return SecondBrainError(
            ErrorCode.INDEX_INCOMPLETE, f"{files} could not be indexed; the index holds the readable notes only"
        )


def _assemble(version, source_root, scan):
    notes = tuple(
        snapshot_note(entry.source_path, entry.sha256, entry.size_bytes, entry.text) for entry in scan.entries
    )
    meta = IndexMeta(
        built_by_version=version,
        root_id=make_root_id(source_root),
        complete=not scan.errors,
        error_count=len(scan.errors),
    )
    return IndexSnapshot(meta, notes)


class BuildIndex:
    def __init__(self, check_config, scan_source, index_builder, fts5_probe, version):
        self._check_config = check_config
        self._scan_source = scan_source
        self._index_builder = index_builder
        self._fts5_probe = fts5_probe
        self._version = version

    def execute(self, request):
        report = self._check_config.require(CheckConfigRequest(request.config_path))
        config = report.config
        self._require_fts5()
        scan = self._scan_source.execute(ScanSourceRequest(config.source_root, config.scan, keep_text=True))
        snapshot = _assemble(self._version, config.source_root, scan)
        self._index_builder.replace_index(config.state_dir, snapshot)
        return BuildReport(len(snapshot.notes), snapshot.chunk_count, not scan.errors, scan.errors)

    def _require_fts5(self):
        if not self._fts5_probe.probe().available:
            raise SecondBrainError(ErrorCode.FTS5_UNAVAILABLE, FTS5_MISSING_MESSAGE)
