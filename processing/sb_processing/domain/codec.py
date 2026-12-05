"""Canonical encoding and strict decoding of the pending state (contract section 6): bytes in, bytes out, no I/O.

`encode_state` is canonical: fixed key order by construction, `json.dumps(ensure_ascii=True, separators=(",", ":"))`
plus one newline, UTF-8, and a `content_sha256` over the same encoding of the document without that key. A state
of generation 0 (`empty_state`) is never encoded.

`decode_state` accepts exactly what `encode_state` produces. After strict parsing and field validation it
re-encodes the decoded state and demands byte equality with the input; that one check rejects whitespace, key
reordering, trailing bytes, other escapes and a wrong `content_sha256`. Any failure is a `ProcessingError`:
`STATE_TOO_LARGE` over the limits, `STATE_UNSUPPORTED` for another `kind` or `schema_version` (decided as soon as
the document parsed as an object), `STATE_CORRUPT` for everything else. Error messages never echo the input.
"""

import hashlib
import json

from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode, state_corrupt
from sb_processing.domain.state import NoteRecord, NoteStatus, ProcessingState, SCHEMA_VERSION

KIND = "second-brain-processing-state"
MAX_STATE_BYTES = 64 * 1024 * 1024
MAX_RECORDS = 500_000

_DOCUMENT_KEYS = ("schema_version", "kind", "root_id", "generation", "records", "content_sha256")
_RECORD_KEYS = ("source_path", "status", "sha256", "size_bytes", "done_sha256", "reason")


def _too_large(message):
    return ProcessingError(ProcessingErrorCode.STATE_TOO_LARGE, message)


# ---- encoding ------------------------------------------------------------------------------------------------------

def _canonical_bytes(document):
    return (json.dumps(document, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8")


def _record_document(record):
    return {
        "source_path": record.source_path,
        "status": record.status.value,
        "sha256": record.sha256,
        "size_bytes": record.size_bytes,
        "done_sha256": record.done_sha256,
        "reason": record.reason,
    }


def _body_document(state):
    return {
        "schema_version": state.schema_version,
        "kind": KIND,
        "root_id": state.root_id,
        "generation": state.generation,
        "records": [_record_document(record) for record in state.records],
    }


def encode_state(state):
    if state.generation < 1:
        raise ValueError("a state of generation 0 is never encoded")
    if len(state.records) > MAX_RECORDS:
        raise _too_large("the state has more records than a state file may hold")
    body = _body_document(state)
    data = _canonical_bytes({**body, "content_sha256": hashlib.sha256(_canonical_bytes(body)).hexdigest()})
    if len(data) > MAX_STATE_BYTES:
        raise _too_large("the encoded state is larger than a state file may be")
    return data


# ---- decoding ------------------------------------------------------------------------------------------------------

def _check_size(data):
    if type(data) is not bytes:
        raise state_corrupt("the state must be given as bytes")
    if len(data) > MAX_STATE_BYTES:
        raise _too_large("the state is larger than a state file may be")


def _object_without_duplicate_keys(pairs):
    document = dict(pairs)
    if len(document) != len(pairs):
        raise ValueError("duplicate key")
    return document


def _refuse_constant(name):
    raise ValueError("not a JSON number")


def _parse_object(data):
    try:
        document = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_object_without_duplicate_keys,
            parse_constant=_refuse_constant,
        )
    except (ValueError, RecursionError):
        raise state_corrupt("the state is not strict UTF-8 JSON") from None
    if type(document) is not dict:
        raise state_corrupt("the state is not a JSON object")
    return document


def _check_identity(document):
    kind, version = document.get("kind"), document.get("schema_version")
    other_kind = type(kind) is str and kind != KIND
    other_version = type(version) is int and version != SCHEMA_VERSION
    if other_kind or other_version:
        raise ProcessingError(ProcessingErrorCode.STATE_UNSUPPORTED, "the state has another kind or schema_version")


def _check_keys(item, keys):
    if type(item) is not dict or set(item) != set(keys):
        raise state_corrupt("an object has missing or unknown keys")


def _record_from(item):
    _check_keys(item, _RECORD_KEYS)
    try:
        status = NoteStatus(item["status"])
    except ValueError:
        raise state_corrupt("a record has an unknown status") from None
    return NoteRecord(item["source_path"], status, item["sha256"], item["size_bytes"], item["done_sha256"], item["reason"])


def _records_from(document):
    items = document["records"]
    if type(items) is not list:
        raise state_corrupt("records must be a list")
    if len(items) > MAX_RECORDS:
        raise _too_large("the state has more records than a state file may hold")
    return tuple(_record_from(item) for item in items)


def _state_from(document):
    _check_keys(document, _DOCUMENT_KEYS)
    records = _records_from(document)
    generation = document["generation"]
    if not (type(generation) is int and generation >= 1):
        raise state_corrupt("a stored generation starts at 1")
    return ProcessingState(document["schema_version"], document["root_id"], generation, records)


def decode_state(data):
    _check_size(data)
    document = _parse_object(data)
    _check_identity(document)
    state = _state_from(document)
    if encode_state(state) != data:
        raise state_corrupt("the state is not in canonical form or its content_sha256 does not match")
    return state
