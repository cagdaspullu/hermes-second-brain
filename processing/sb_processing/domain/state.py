"""The pending state (contract sections 4 and 5): a record per note path and the state that holds them.

Every invariant is checked at construction, so a `NoteRecord` or a `ProcessingState` that exists is valid; a
violation raises `ProcessingError(STATE_CORRUPT)` (an unknown `schema_version`: `STATE_UNSUPPORTED`). Records
are ordered by the UTF-8 bytes of the path, like the P1 index. No clock, no randomness: the same history gives
the same state.
"""

from dataclasses import dataclass, replace
from enum import Enum
from functools import cached_property

from hermes_second_brain.domain.scan import ScanErrorReason, path_sort_key
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode, state_corrupt
from sb_processing.domain.fingerprint import checked_source_path, is_sha256_hex

SCHEMA_VERSION = 1
BLOCK_REASONS = frozenset(reason.value for reason in ScanErrorReason)


class NoteStatus(str, Enum):
    PENDING = "pending"
    DONE = "done"
    BLOCKED = "blocked"
    MISSING = "missing"


def _is_null(value):
    return value is None


def _is_exact_int(value):
    return type(value) is int


def _is_size(value):
    return _is_exact_int(value) and value >= 0


def _is_hash_or_null(value):
    return value is None or is_sha256_hex(value)


def _is_block_reason(value):
    return type(value) is str and value in BLOCK_REASONS


_RECORD_FIELDS = ("sha256", "size_bytes", "done_sha256", "reason")

# The table of contract section 4: what each status allows in `_RECORD_FIELDS`, in that order.
_FIELD_RULES = {
    NoteStatus.PENDING: (is_sha256_hex, _is_size, _is_null, _is_null),
    NoteStatus.DONE: (is_sha256_hex, _is_size, is_sha256_hex, _is_null),
    NoteStatus.BLOCKED: (_is_null, _is_null, _is_hash_or_null, _is_block_reason),
    NoteStatus.MISSING: (_is_null, _is_null, _is_hash_or_null, _is_null),
}


@dataclass(frozen=True)
class NoteRecord:
    source_path: str
    status: NoteStatus
    sha256: object  # hex of the bytes observed now; None unless pending or done
    size_bytes: object
    done_sha256: object  # the hash settled by mark_done; kept while blocked or missing
    reason: object  # the P1 scan error reason value; blocked only

    def __post_init__(self):
        self._check_path()
        self._check_status_table()

    def _check_path(self):
        try:
            checked_source_path(self.source_path)
        except ValueError:
            raise state_corrupt("source_path is not a valid root-relative path") from None

    def _check_status_table(self):
        if type(self.status) is not NoteStatus:
            raise state_corrupt("status is not a note status")
        rules = _FIELD_RULES[self.status]
        for field_name, rule in zip(_RECORD_FIELDS, rules):
            if not rule(getattr(self, field_name)):
                raise state_corrupt(f"{field_name} is not valid for a {self.status.value} note")
        if self.status is NoteStatus.DONE and self.done_sha256 != self.sha256:
            raise state_corrupt("done_sha256 of a done note must equal sha256")

    @classmethod
    def pending(cls, source_path, sha256, size_bytes):
        return cls(source_path, NoteStatus.PENDING, sha256, size_bytes, None, None)

    @classmethod
    def done(cls, source_path, sha256, size_bytes):
        return cls(source_path, NoteStatus.DONE, sha256, size_bytes, sha256, None)

    @classmethod
    def blocked(cls, source_path, reason, done_sha256=None):
        return cls(source_path, NoteStatus.BLOCKED, None, None, done_sha256, reason)

    @classmethod
    def missing(cls, source_path, done_sha256=None):
        return cls(source_path, NoteStatus.MISSING, None, None, done_sha256, None)


@dataclass(frozen=True)
class ProcessingState:
    schema_version: int
    root_id: str
    generation: int
    records: tuple

    def __post_init__(self):
        self._check_schema_version()
        if not is_sha256_hex(self.root_id):
            raise state_corrupt("root_id must be 64 lowercase hex characters")
        if not (_is_exact_int(self.generation) and self.generation >= 0):
            raise state_corrupt("generation must be a non-negative integer")
        self._check_records()

    def _check_schema_version(self):
        if not _is_exact_int(self.schema_version):
            raise state_corrupt("schema_version must be an integer")
        if self.schema_version != SCHEMA_VERSION:
            raise ProcessingError(ProcessingErrorCode.STATE_UNSUPPORTED, "schema_version is not supported")

    def _check_records(self):
        if type(self.records) is not tuple or not all(type(record) is NoteRecord for record in self.records):
            raise state_corrupt("records must be a tuple of note records")
        keys = [path_sort_key(record.source_path) for record in self.records]
        if any(earlier >= later for earlier, later in zip(keys, keys[1:])):
            raise state_corrupt("records must be sorted by the UTF-8 bytes of source_path, without duplicates")

    @cached_property
    def _by_path(self):
        return {record.source_path: record for record in self.records}

    def get(self, source_path):
        return self._by_path.get(source_path)

    def counts(self):
        counts = {status: 0 for status in NoteStatus}
        for record in self.records:
            counts[record.status] += 1
        return counts

    def with_done(self, source_path, sha256):
        """The state after `mark_done`: the pending note holding exactly `sha256` becomes done. Not an ACK."""
        record = self._pending_record_holding(source_path, sha256)
        settled = NoteRecord.done(source_path, sha256, record.size_bytes)
        records = tuple(settled if existing is record else existing for existing in self.records)
        return replace(self, generation=self.generation + 1, records=records)

    def _pending_record_holding(self, source_path, sha256):
        record = self.get(source_path)
        if record is None:
            raise ProcessingError(ProcessingErrorCode.UNKNOWN_NOTE, "no such note in the state")
        if record.status is not NoteStatus.PENDING:
            raise ProcessingError(ProcessingErrorCode.NOT_PENDING, "the note is not pending")
        if record.sha256 != sha256:
            raise ProcessingError(ProcessingErrorCode.STALE_FINGERPRINT, "the note changed since that fingerprint")
        return record


def empty_state(root_id):
    """Generation 0, no records. It is never written: the first committed state has generation 1."""
    return ProcessingState(SCHEMA_VERSION, root_id, 0, ())


def with_done(state, source_path, sha256):
    return state.with_done(source_path, sha256)
