"""Reconciliation of the pending state with a P1 scan (contract section 5): a pure function, no I/O.

Per note path the scan gives one observation: READABLE (an entry), BLOCKED (an error) or ABSENT (the state knows
the path, the scan does not). The next record follows from the previous record and the observation:

* READABLE: `done` when the bytes equal the hash settled earlier (`done_sha256`), else `pending` (the settled
  hash is forgotten, so bytes that revert to older content are pending again);
* BLOCKED: `blocked`, the settled hash is kept;
* ABSENT: `missing`, the settled hash is kept. Nothing is ever deleted.

An observation that changes no record returns the very same state object (no new generation).
"""

from dataclasses import dataclass, replace

from hermes_second_brain.domain.scan import path_sort_key
from sb_processing.domain.fingerprint import Fingerprint, checked_source_path
from sb_processing.domain.state import NoteRecord


@dataclass(frozen=True)
class Transition:
    source_path: str
    before: object  # NoteStatus, None for a path the state did not know
    after: object  # NoteStatus


@dataclass(frozen=True)
class Reconciled:
    state: object
    transitions: tuple
    changed: bool


@dataclass(frozen=True)
class _Readable:
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class _Blocked:
    reason: str


def _readable_observations(entries):
    observations = {}
    for entry in entries:
        fingerprint = Fingerprint.of_scan_entry(entry)
        if fingerprint.source_path in observations:
            raise ValueError("the scan lists one path twice")
        observations[fingerprint.source_path] = _Readable(fingerprint.sha256, entry.size_bytes)
    return observations


def _first_reason_by_path(errors):
    reasons = {}
    for error in errors:
        path, reason = checked_source_path(error.source_path), error.reason.value
        reasons[path] = min(reason, reasons.get(path, reason))
    return reasons


def _observations(scan_result):
    """Path -> observation. A readable entry wins over an error for the same path; the first error reason by value."""
    blocked = {path: _Blocked(reason) for path, reason in _first_reason_by_path(scan_result.errors).items()}
    return {**blocked, **_readable_observations(scan_result.entries)}


def _next_record(path, previous, observation):
    settled = previous.done_sha256 if previous else None
    if isinstance(observation, _Readable):
        make = NoteRecord.done if settled == observation.sha256 else NoteRecord.pending
        return make(path, observation.sha256, observation.size_bytes)
    if isinstance(observation, _Blocked):
        return NoteRecord.blocked(path, observation.reason, settled)
    return NoteRecord.missing(path, settled)


def _status_of(record):
    return record.status if record else None


def reconcile(state, scan_result):
    observations = _observations(scan_result)
    known = {record.source_path for record in state.records}
    records, transitions = [], []
    for path in sorted(known | observations.keys(), key=path_sort_key):
        previous = state.get(path)
        record = _next_record(path, previous, observations.get(path))
        if record == previous:
            record = previous
        else:
            transitions.append(Transition(path, _status_of(previous), record.status))
        records.append(record)
    if not transitions:
        return Reconciled(state, (), False)
    return Reconciled(replace(state, generation=state.generation + 1, records=tuple(records)), tuple(transitions), True)
