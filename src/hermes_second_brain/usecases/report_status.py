"""Report the effective configuration, what a read-only scan of the source finds, and the index state."""

from dataclasses import dataclass
from typing import Optional

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.scan import diff_scans
from hermes_second_brain.usecases.check_config import CheckConfigRequest, ConfigReport
from hermes_second_brain.usecases.scan_source import ScanSourceRequest

INDEX_NOT_BUILT = "not_built"
INDEX_FRESH = "fresh"
INDEX_STALE = "stale"


@dataclass(frozen=True)
class StatusRequest:
    config_path: Optional[str] = None


@dataclass(frozen=True)
class IndexStatus:
    """`present` and `state` always; everything else is None while no index has been built."""

    present: bool
    state: str
    schema_version: Optional[int] = None
    built_by_version: Optional[str] = None
    notes: Optional[int] = None
    chunks: Optional[int] = None
    complete: Optional[bool] = None
    added: Optional[int] = None  # notes in the source that the index lacks
    updated: Optional[int] = None  # notes whose content differs from the indexed one
    deleted: Optional[int] = None  # indexed notes that are gone from the source


@dataclass(frozen=True)
class ScanSummary:
    notes: int
    errors: int


@dataclass(frozen=True)
class StatusResponse:
    config: ConfigReport
    index: IndexStatus
    scan: ScanSummary


def _index_status(reader, scan):
    meta = reader.read_meta()
    indexed = reader.list_notes()
    diff = diff_scans(indexed, scan.entries)
    stale = bool(diff.added or diff.updated or diff.deleted)
    return IndexStatus(
        present=True,
        state=INDEX_STALE if stale else INDEX_FRESH,
        schema_version=meta.schema_version,
        built_by_version=meta.built_by_version,
        notes=len(indexed),
        chunks=sum(note.chunk_count for note in indexed),
        complete=meta.complete,
        added=len(diff.added),
        updated=len(diff.updated),
        deleted=len(diff.deleted),
    )


class ReportStatus:
    def __init__(self, check_config, scan_source, index_readers):
        self._check_config = check_config
        self._scan_source = scan_source
        self._index_readers = index_readers

    def execute(self, request):
        report = self._check_config.require(CheckConfigRequest(request.config_path))
        scan = self._scan_source.execute(ScanSourceRequest(report.config.source_root, report.config.scan))
        index = self._index_status(report.config.state_dir, scan)
        return StatusResponse(report, index, ScanSummary(notes=len(scan.entries), errors=len(scan.errors)))

    def _index_status(self, state_dir, scan):
        try:
            with self._index_readers.open(state_dir) as reader:
                return _index_status(reader, scan)
        except SecondBrainError as error:
            if error.code is not ErrorCode.INDEX_MISSING:
                raise
            return IndexStatus(present=False, state=INDEX_NOT_BUILT)
