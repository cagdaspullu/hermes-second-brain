"""Code <-> document guard for docs/processing/PENDING_STATE_CONTRACT.md (card P3.1-5, decision D2).

Every check is a pure function `(document text, code facts) -> [problems]`. The real document must give no problems; the
same function on a small deliberate corruption of an in-memory copy must give some (a guard that cannot fail proves nothing).
The code facts are read from the real modules and from one real run of the file state store in a temporary directory.
Standard library only; nothing outside the temporary directory is touched.
"""

import hashlib
import importlib
import inspect
import json
import os
import re
import stat
import tempfile
import unittest
from collections import namedtuple

from hermes_second_brain.domain.scan import ScanEntry, ScanError, ScanErrorReason, ScanResult
from sb_processing.adapters import durable_files, state_dir, state_store
from sb_processing.domain import codec, state as state_module
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.domain.reconcile import reconcile
from sb_processing.domain.state import NoteRecord, NoteStatus, ProcessingState, SCHEMA_VERSION, empty_state
from sb_processing.usecases import ports, refresh_state
from sb_processing.usecases.requests import RecoveryAction
from sbprocessing.test_contract_doc import implementation_rows, read_doc, section_body, split_row

TESTS_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
NEVER_BUILT = ("StateLock",)  # the contract once named it; ruling t_51cdf1c0 removed it from section 13; section 15.3 quotes the old text once
NOT_LIBRARY_TOKENS = ("config_path",)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tokens(text):
    return re.findall(r"`([^`]+)`", text)


# ---- facts from the code -----------------------------------------------------------------------------------------------

CodeFacts = namedtuple("CodeFacts", "hook_points listing modes quarantine_names top_keys record_keys encoded")


def observe_the_real_store():
    """One real commit with a previous generation, one quarantine of each file: what the store really does."""
    with tempfile.TemporaryDirectory(prefix="p31-contract-code-") as root:
        points = []
        store = state_store.FileStateStore(os.path.join(root, "state"), crash_point=points.append)
        record = NoteRecord.pending("a.md", sha("a"), 3)
        first = codec.encode_state(ProcessingState(SCHEMA_VERSION, sha("root"), 1, (record,)))
        second = codec.encode_state(ProcessingState(SCHEMA_VERSION, sha("root"), 2, (record,)))
        with store.exclusive() as session:
            session.commit(first, None)
        points.clear()
        with store.exclusive() as session:
            session.commit(second, first)
            processing = os.path.join(root, "state", state_dir.PROCESSING_NAME)
            listing = tuple(sorted(os.listdir(processing)))
            modes = {
                "directory": stat.S_IMODE(os.lstat(processing).st_mode),
                "files": {name: stat.S_IMODE(os.lstat(os.path.join(processing, name)).st_mode) for name in listing},
            }
            names = (session.quarantine(ports.CURRENT), session.quarantine(ports.PREVIOUS))
        pairs = json.loads(second.decode("utf-8"), object_pairs_hook=list)
        top_keys = tuple(key for key, _value in pairs)
        record_keys = tuple(key for key, _value in dict(pairs)["records"][0])
        return CodeFacts(tuple(points), listing, modes, names, top_keys, record_keys, second)


# ---- section 4: statuses and blocked reasons ---------------------------------------------------------------------------

def status_problems(text, facts):
    found = re.search(r"Statuses \(`NoteStatus` values\): (.*?)\.\n", section_body(text, 4))
    if not found:
        return ["section 4 has no statuses sentence"]
    expected = [status.value for status in NoteStatus]
    return [] if tokens(found.group(1)) == expected else ["statuses in the document are %r, the code has %r" % (tokens(found.group(1)), expected)]


def blocked_reason_problems(text, facts):
    rows = [split_row(line) for line in section_body(text, 4).split("\n") if line.startswith("| blocked |")]
    if len(rows) != 1:
        return ["section 4 has %d blocked rows" % len(rows)]
    expected = [reason.value for reason in ScanErrorReason]
    problems = []
    if tokens(rows[0][-1]) != expected:
        problems.append("blocked reasons in the document are %r, the P1 scan has %r" % (tokens(rows[0][-1]), expected))
    if sorted(state_module.BLOCK_REASONS) != sorted(expected):
        problems.append("BLOCK_REASONS differs from the P1 scan reasons")
    if len(expected) != 5:
        problems.append("the contract speaks of five blocked reasons, the code has %d" % len(expected))
    return problems


# ---- section 7: crash points ---------------------------------------------------------------------------------------------

def crash_point_problems(text, facts):
    found = re.search(r"Fixed crash-point names \(.*?\): (.*?)\. Required outcome", section_body(text, 7), re.DOTALL)
    if not found:
        return ["section 7 has no crash-point sentence"]
    documented = tokens(found.group(1))
    problems = []
    if len(documented) != 6:
        problems.append("the document names %d crash points, expected six" % len(documented))
    if documented != list(state_store.CRASH_POINTS):
        problems.append("crash points in the document are %r, CRASH_POINTS is %r" % (documented, state_store.CRASH_POINTS))
    if list(facts.hook_points) != documented:
        problems.append("a real commit calls its hook with %r, the document names %r" % (facts.hook_points, documented))
    return problems


# ---- section 12: error codes ---------------------------------------------------------------------------------------------

def error_code_problems(text, facts):
    documented = []
    for token in tokens(section_body(text, 12)):
        if re.fullmatch(r"[A-Z][A-Z_]+", token) and token not in documented:
            documented.append(token)
    expected = [code.value for code in ProcessingErrorCode]
    problems = [] if documented == expected else ["error codes in the document are %r, the code has %r" % (documented, expected)]
    if len(expected) != 10:
        problems.append("the contract speaks of ten error codes, the code has %d" % len(expected))
    return problems


# ---- section 6: limits, files, modes, key order ----------------------------------------------------------------------

def limit_problems(text, facts):
    body = section_body(text, 6)
    mebibytes, records = re.search(r"`MAX_STATE_BYTES` (\d+) MiB", body), re.search(r"`MAX_RECORDS` ([\d,]+)", body)
    if not (mebibytes and records):
        return ["section 6 does not state both limits"]
    problems = []
    if int(mebibytes.group(1)) * 1024 * 1024 != codec.MAX_STATE_BYTES:
        problems.append("MAX_STATE_BYTES is %d in the code, the document says %s MiB" % (codec.MAX_STATE_BYTES, mebibytes.group(1)))
    if int(records.group(1).replace(",", "")) != codec.MAX_RECORDS:
        problems.append("MAX_RECORDS is %d in the code, the document says %s" % (codec.MAX_RECORDS, records.group(1)))
    record = section_body(text, 15)
    if "`MAX_STATE_BYTES` is 64 MiB (%s bytes)" % format(codec.MAX_STATE_BYTES, ",") not in record:
        problems.append("section 15.4 does not state MAX_STATE_BYTES as built")
    if "`MAX_RECORDS` is %s" % format(codec.MAX_RECORDS, ",") not in record:
        problems.append("section 15.4 does not state MAX_RECORDS as built")
    return problems


def file_name_problems(text, facts):
    body = section_body(text, 6)
    expected = (
        state_dir.STATE_NAME, state_dir.PREVIOUS_NAME, state_dir.LOCK_NAME, state_dir.QUARANTINE_NAME + "/",
        durable_files.TEMP_PREFIX + "*" + durable_files.TEMP_SUFFIX, "<state.dir>/%s/" % state_dir.PROCESSING_NAME,
    )
    problems = ["section 6 lacks the name %r" % name for name in expected if name not in tokens(body)]
    if tuple(sorted(facts.listing)) != tuple(sorted((state_dir.STATE_NAME, state_dir.PREVIOUS_NAME, state_dir.LOCK_NAME))):
        problems.append("a real commit leaves %r in the processing directory" % (facts.listing,))
    templates = [token for token in tokens(section_body(text, 8)) if re.fullmatch(r"(state|prev)-<n>\.json", token)]
    if [template.replace("<n>", "1") for template in templates] != list(facts.quarantine_names):
        problems.append("quarantine names in section 8 are %r, the store made %r" % (templates, facts.quarantine_names))
    return problems


def mode_problems(text, facts):
    found = re.search(r"`<state\.dir>/processing` (0\d+), files (0\d+)", section_body(text, 6))
    if not found:
        return ["section 6 does not state the modes"]
    directory_mode, file_mode = int(found.group(1), 8), int(found.group(2), 8)
    problems = []
    if (directory_mode, file_mode) != (durable_files.PRIVATE_DIRECTORY_MODE, durable_files.PRIVATE_FILE_MODE):
        problems.append("modes in the document are %o/%o, the code uses %o/%o" % (
            directory_mode, file_mode, durable_files.PRIVATE_DIRECTORY_MODE, durable_files.PRIVATE_FILE_MODE))
    if facts.modes["directory"] != directory_mode or set(facts.modes["files"].values()) != {file_mode}:
        problems.append("the real store made modes %r, the document says %o/%o" % (facts.modes, directory_mode, file_mode))
    return problems


def key_order_problems(text, facts):
    segment = re.search(r"key order fixed by construction: (.*?)\. Canonical encoding", section_body(text, 6), re.DOTALL)
    if not segment:
        return ["section 6 has no key order sentence"]
    record_group = re.search(r"\(each: (.*?)\)", segment.group(1))
    if not record_group:
        return ["section 6 does not list the record keys"]
    top_text = segment.group(1).replace(record_group.group(0), "")
    top = [token for token in tokens(top_text) if re.fullmatch(r"[a-z_0-9]+", token)]
    records = tokens(record_group.group(1))
    problems = []
    if top != list(facts.top_keys):
        problems.append("document keys %r, encoded keys %r" % (top, facts.top_keys))
    if records != list(facts.record_keys):
        problems.append("document record keys %r, encoded record keys %r" % (records, facts.record_keys))
    if codec.KIND not in [token.strip('"') for token in tokens(top_text)]:
        problems.append("the kind value %r is not in the document" % codec.KIND)
    if "`json.dumps(obj, ensure_ascii=True, separators=(\",\", \":\"))` plus one `\\n`" not in section_body(text, 6):
        problems.append("the canonical encoding formula is missing")
    if facts.encoded != (json.dumps(json.loads(facts.encoded.decode("utf-8")), ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8"):
        problems.append("the encoded state does not follow the documented canonical formula")
    return problems


def recovery_action_problems(text, facts):
    documented = re.findall(r"action `([a-z_]+)`", section_body(text, 8))
    expected = [action.value for action in RecoveryAction]
    return [] if documented == expected else ["recovery actions in the document are %r, the code has %r" % (documented, expected)]


# ---- section 13: the library surface -------------------------------------------------------------------------------------

SURFACE = (
    ("sb_processing.domain.fingerprint", ("Fingerprint",)),
    ("sb_processing.domain.state", ("NoteStatus", "NoteRecord", "ProcessingState", "empty_state", "with_done")),
    ("sb_processing.domain.reconcile", ("reconcile", "Reconciled", "Transition")),
    ("sb_processing.domain.codec", ("encode_state", "decode_state")),
    ("sb_processing.domain.errors", ("ProcessingError", "ProcessingErrorCode")),
    ("sb_processing.usecases.ports", ("StateStore", "StateSession")),
    ("sb_processing.usecases.refresh_state", ("RefreshState",)),
    ("sb_processing.usecases.recover_state", ("RecoverState",)),
    ("sb_processing.usecases.rebuild_state", ("RebuildState",)),
    ("sb_processing.usecases.show_state", ("ShowState",)),
    ("sb_processing.usecases.mark_done", ("MarkDone",)),
    ("sb_processing.adapters.state_store", ("FileStateStore",)),
    ("sb_processing.composition", ("build_processing",)),
)
DOTTED_MODULES = (
    "sb_processing.domain.fingerprint.Fingerprint", "sb_processing.domain.state", "sb_processing.domain.reconcile.reconcile",
    "sb_processing.domain.codec", "sb_processing.domain.errors", "sb_processing.usecases.ports",
    "sb_processing.adapters.state_store.FileStateStore", "sb_processing.composition.build_processing",
)
PROCESSING_METHODS = ("refresh", "recover", "rebuild", "show", "mark_done")


def resolve_dotted(name):
    parts = name.split(".")
    for cut in range(len(parts), 0, -1):
        try:
            found = importlib.import_module(".".join(parts[:cut]))
        except ImportError:
            continue
        for part in parts[cut:]:
            found = getattr(found, part)
        return found
    raise ImportError(name)


def parameter_names(callable_object):
    return [name for name in inspect.signature(callable_object).parameters if name != "self"]


def documented_signature(token):
    found = re.fullmatch(r"([A-Za-z_][A-Za-z_0-9.]*)\((.*)\)", token)
    if not found:
        return None
    return found.group(1), [part.split("=")[0].strip() for part in found.group(2).split(",") if part.strip()]


def library_name_problems(text, facts):
    body = section_body(text, 13)
    problems = []
    surface_names = {name for _module, names in SURFACE for name in names}
    callables = {}
    for module_name, names in SURFACE:
        module = importlib.import_module(module_name)
        for name in names:
            if not hasattr(module, name):
                problems.append("%s.%s does not exist" % (module_name, name))
            callables[name] = getattr(module, name, None)
    for token in tokens(body):
        signature = documented_signature(token)
        base = signature[0] if signature else token
        if token.startswith("sb_processing"):
            try:
                found = resolve_dotted(base)
            except (ImportError, AttributeError):
                problems.append("section 13 names %s, which cannot be imported" % token)
            else:
                problems.extend(signature_problems(base, signature[1], found) if signature else [])
        elif token.startswith("tests/") or token in NOT_LIBRARY_TOKENS:
            continue
        elif base in PROCESSING_METHODS:
            continue
        elif base in NEVER_BUILT:
            problems.append("section 13 names %s, a class that was never built (ruling t_51cdf1c0: the lock is StateStore.exclusive())" % base)
        elif base == "exclusive":
            if signature != ("exclusive", []) or parameter_names(ports.StateStore.exclusive) != []:
                problems.append("section 13 documents exclusive() with %r, the port has %r" % (signature, parameter_names(ports.StateStore.exclusive)))
        elif base not in surface_names:
            problems.append("section 13 names %r, which this test does not know" % token)
        elif signature and base in callables and callables[base] is not None:
            problems.extend(signature_problems(base, signature[1], callables[base]))
    for module_name, names in SURFACE:
        for name in names:
            if not re.search(r"\b%s\b" % re.escape(name), body) and module_name not in tokens(body):
                problems.append("section 13 no longer names %s (nor its module %s)" % (name, module_name))
    if LOCK_SENTENCE not in body:
        problems.append("section 13 does not say %r" % LOCK_SENTENCE)
    problems.extend(processing_object_problems(body))
    problems.extend(lock_port_problems())
    problems.extend(state_lock_problems(text))
    return problems


def signature_problems(name, documented, callable_object):
    built = parameter_names(callable_object)
    if built[: len(documented)] != documented:
        return ["%s is documented with %r, built with %r" % (name, documented, built)]
    extra = built[len(documented):]
    allowed = {"Reconciled": ["changed"]}.get(name, [])
    return [] if extra == allowed else ["%s has the undocumented parameters %r" % (name, extra)]


def processing_object_problems(body):
    from sb_processing.composition import build_processing

    processing = build_processing({})
    problems = []
    for token in tokens(body):
        signature = documented_signature(token)
        if signature and signature[0] in PROCESSING_METHODS:
            method = getattr(processing, signature[0], None)
            if method is None or parameter_names(method) != signature[1]:
                problems.append("the object of build_processing has no %s with the parameters %r" % (signature[0], signature[1]))
    for name in PROCESSING_METHODS:
        if not any((documented_signature(token) or ("",))[0] == name for token in tokens(body)):
            problems.append("section 13 does not document the method %s" % name)
    return problems


LOCK_SENTENCE = "(`StateStore`; its `exclusive()` context manager is the lock and yields a `StateSession`)"
OLD_LOCK_WORDING = "`StateStore`, a `StateLock`"


def state_lock_problems(text):
    """No class named StateLock is claimed anywhere, except where section 15.3 quotes the old wording of section 13 once."""
    problems = []
    for name in NEVER_BUILT:
        if hasattr(ports, name):
            problems.append("%s now exists in the ports: the ruling t_51cdf1c0 no longer holds" % name)
    record = section_15_3(text)
    if "StateLock" in text.replace(record, ""):
        problems.append("StateLock is named outside section 15.3 (it is no class; only 15.3 may quote the old text)")
    if record.count(OLD_LOCK_WORDING) != 1:
        problems.append("section 15.3 does not quote the old section 13 wording %s (StateLock) exactly once" % OLD_LOCK_WORDING)
    return problems


def lock_port_problems():
    problems = []
    if not hasattr(ports, "StateSession"):
        problems.append("ports has no StateSession")
    if not callable(getattr(ports.StateStore, "exclusive", None)):
        problems.append("StateStore has no exclusive()")
    return problems


# ---- section 8 vs the code, and the architect ruling recorded in 15.3 ------------------------------------------------

RULING_ID = "t_51cdf1c0"
HINTED_CODES = ("STATE_CORRUPT", "STATE_UNSUPPORTED", "STATE_ROOT_MISMATCH", "STATE_TOO_LARGE")
HINT_RULE = (", ".join("`%s`" % code for code in HINTED_CODES[:-1]) + " or `%s`" % HINTED_CODES[-1]
             + " -> FAIL CLOSED, write nothing, say which error and that `recover` or `rebuild` is the way forward")
UNSAFE_RULE = "`STATE_UNSAFE` -> FAIL CLOSED, write nothing, say which error, and carry NO `recover`/`rebuild` hint"
OLD_REFRESH_WORDING = "Invalid in any way (`STATE_CORRUPT`, `STATE_UNSUPPORTED`, `STATE_ROOT_MISMATCH`, `STATE_UNSAFE`)"
STATUS_OF_ROW_8 = "implemented"
PENDING_PHRASE = re.compile(r"ruling\s+pending", re.IGNORECASE)
DOCS_DIRECTORY = os.path.join(os.path.dirname(os.path.dirname(TESTS_DIRECTORY)), "docs", "processing")


def section_15_3(text):
    start = text.find("### 15.3 ")
    end = text.find("### 15.4 ")
    return text[start:end] if 0 <= start < end else ""


def read_all_processing_docs():
    documents = {}
    for name in sorted(os.listdir(DOCS_DIRECTORY)):
        if name.endswith(".md"):
            with open(os.path.join(DOCS_DIRECTORY, name), encoding="utf-8") as doc:
                documents[name] = doc.read()
    return documents


def pending_ruling_problems(documents):
    return ["%s still says 'ruling pending': the ruling %s is made" % (name, RULING_ID)
            for name, text in sorted(documents.items()) if PENDING_PHRASE.search(text)]


def unsafe_hint_problems(text, facts):
    """Section 8 (as ruled in t_51cdf1c0): four codes name `recover`/`rebuild`, STATE_UNSAFE does not. The code does exactly that."""
    problems = []
    hinted = {code.name for code in refresh_state._FAIL_CLOSED_CODES}
    if "STATE_UNSAFE" in hinted:
        problems.append("the code now gives STATE_UNSAFE the repair hint: section 8 (ruling %s) says it has none" % RULING_ID)
    if hinted != set(HINTED_CODES):
        problems.append("the codes that get the repair hint are %s, not %s" % (sorted(hinted), sorted(HINTED_CODES)))
    unsafe = refresh_state._with_way_forward(ProcessingError(ProcessingErrorCode.STATE_UNSAFE, "the state is a link"))
    if "recover" in unsafe.message or "rebuild" in unsafe.message:
        problems.append("a refused STATE_UNSAFE message now carries a repair hint")
    corrupt = refresh_state._with_way_forward(ProcessingError(ProcessingErrorCode.STATE_CORRUPT, "bad"))
    if "recover" not in corrupt.message or "rebuild" not in corrupt.message:
        problems.append("a refused STATE_CORRUPT message no longer names recover and rebuild")
    body = section_body(text, 8)
    if HINT_RULE not in body:
        problems.append("section 8 does not say that %s name recover or rebuild: %r" % (", ".join(HINTED_CODES), HINT_RULE))
    if UNSAFE_RULE not in body:
        problems.append("section 8 does not say that STATE_UNSAFE carries no recover/rebuild hint: %r" % UNSAFE_RULE)
    if OLD_REFRESH_WORDING in body:
        problems.append("section 8 still lists STATE_UNSAFE among the codes that name recover or rebuild (old wording)")
    if "`refresh` never repairs silently" not in body:
        problems.append("section 8 no longer says that refresh never repairs silently")
    record = section_15_3(text)
    if RULING_ID not in record:
        problems.append("section 15.3 does not carry the architect ruling id %s" % RULING_ID)
    if OLD_REFRESH_WORDING not in record:
        problems.append("section 15.3 does not quote the old section 8 wording (%s)" % OLD_REFRESH_WORDING)
    row8 = [line for line in text.split("\n") if line.startswith("| 8 Load, recovery and rebuild |")]
    if len(row8) != 1 or split_row(row8[0])[1] != STATUS_OF_ROW_8:
        problems.append("section 15.1 row 8 does not say %r" % STATUS_OF_ROW_8)
    return problems


# ---- section 15: the test modules it names exist -------------------------------------------------------------------------

def record_module_problems(text, facts):
    problems = []
    for number, _status, modules in implementation_rows(text):
        problems.extend("section %d names %s, which does not exist" % (number, module)
                        for module in modules if not os.path.isfile(os.path.join(TESTS_DIRECTORY, module)))
    return problems


# ---- section 5: the transition table is the table the code derives ---------------------------------------------------

PATH, A, B = "n.md", sha("a"), sha("b")
Case = namedtuple("Case", "previous kind sha size reason after changed")


def one_note_state(record):
    return ProcessingState(SCHEMA_VERSION, sha("root"), 3, () if record is None else (record,))


def previous_records(label):
    return {
        "none": [None],
        "pending": [NoteRecord.pending(PATH, A, 5)],
        "done": [NoteRecord.done(PATH, A, 5)],
        "blocked": [NoteRecord.blocked(PATH, "unreadable"), NoteRecord.blocked(PATH, "unreadable", A)],
        "missing": [NoteRecord.missing(PATH), NoteRecord.missing(PATH, A)],
    }[label]


def observations(column):
    """(kind, sha, size, reason, scan) variants of one observation column."""
    if column == "READABLE":
        return [("READABLE", A, 5, None, ScanResult((ScanEntry(PATH, A, 5),), ())),
                ("READABLE", B, 9, None, ScanResult((ScanEntry(PATH, B, 9),), ()))]
    if column == "BLOCKED(reason)":
        return [("BLOCKED", None, None, "not_utf8", ScanResult((), (ScanError(PATH, ScanErrorReason.NOT_UTF8),)))]
    return [("ABSENT", None, None, None, ScanResult((), ()))]


def derive_cases(label, column):
    cases = []
    for previous in previous_records(label):
        for kind, digest, size, reason, scan in observations(column):
            if previous is None and kind == "ABSENT":
                continue  # a path the state never knew cannot be absent
            result = reconcile(one_note_state(previous), scan)
            cases.append(Case(previous, kind, digest, size, reason, result.state.get(PATH), result.changed))
    return cases


def settled(case):
    return case.previous.done_sha256 if case.previous else None


def is_pending_now(case):
    after = case.after
    return after.status is NoteStatus.PENDING and (after.sha256, after.size_bytes, after.done_sha256) == (case.sha, case.size, None)


def is_blocked(case, kept):
    after = case.after
    return (after.status is NoteStatus.BLOCKED and after.reason == case.reason and after.sha256 is None
            and after.size_bytes is None and after.done_sha256 == (settled(case) if kept else None))


def is_missing(case, kept):
    after = case.after
    return (after.status is NoteStatus.MISSING and after.sha256 is None and after.size_bytes is None
            and after.done_sha256 == (settled(case) if kept else None))


def done_or_pending_cleared(case, needs_set_value):
    equal = case.sha == settled(case) and (settled(case) is not None or not needs_set_value)
    if equal:
        return case.after.status is NoteStatus.DONE and case.after.done_sha256 == case.sha
    return is_pending_now(case)


# The small explicit mapping: the described outcome of a table cell -> what the code must do in every case of that cell.
DESCRIBED_OUTCOMES = {
    "pending": is_pending_now,
    "pending (hash/size updated)": is_pending_now,
    "blocked, done_sha256 null": lambda case: is_blocked(case, kept=False),
    "blocked, done_sha256 kept": lambda case: is_blocked(case, kept=True),
    "blocked(new reason), done_sha256 kept": lambda case: is_blocked(case, kept=True) and case.previous is not None and case.reason != case.previous.reason,
    "missing, done_sha256 null": lambda case: is_missing(case, kept=False),
    "missing, done_sha256 kept": lambda case: is_missing(case, kept=True),
    "missing": lambda case: is_missing(case, kept=True) and not case.changed,
    "same hash as done_sha256: done; else pending and done_sha256 cleared": lambda case: done_or_pending_cleared(case, False),
    "done_sha256 set and equal: done; else pending and done_sha256 cleared": lambda case: done_or_pending_cleared(case, True),
}
NOT_APPLICABLE = "n/a"
COLUMNS = ("READABLE", "BLOCKED(reason)", "ABSENT")


def section_five_cells(text):
    """{(row label, column): cell text} of the transition table of section 5, or None when it cannot be read."""
    lines = section_body(text, 5).split("\n")
    starts = [index for index, line in enumerate(lines) if line.startswith("| previous |")]
    if not starts or split_row(lines[starts[0]])[1:] != list(COLUMNS):
        return None
    cells = {}
    for line in lines[starts[0] + 2:]:
        if not line.startswith("|"):
            break
        row = split_row(line)
        cells.update({(row[0], column): cell for column, cell in zip(COLUMNS, row[1:])})
    return cells


def transition_table_problems(text, facts):
    cells = section_five_cells(text)
    if cells is None:
        return ["the transition table of section 5 cannot be read"]
    labels = ("none", "pending", "done", "blocked", "missing")
    problems = ["no cell for %s x %s" % (label, column) for label in labels for column in COLUMNS if (label, column) not in cells]
    for (label, column), described in sorted(cells.items()):
        if (label, column) == ("none", "ABSENT"):
            problems.extend(not_applicable_problems(described))
        elif described not in DESCRIBED_OUTCOMES:
            problems.append("%s x %s: the described outcome %r is not one this test knows" % (label, column, described))
        elif label in labels:
            failing = [case for case in derive_cases(label, column) if not DESCRIBED_OUTCOMES[described](case)]
            problems.extend("%s x %s: the document says %r but the code does %r" % (label, column, described, case.after) for case in failing[:1])
    return problems


def not_applicable_problems(described):
    unchanged = reconcile(one_note_state(None), ScanResult((), ()))
    problems = [] if described == NOT_APPLICABLE else ["none x ABSENT: the document says %r, expected %r" % (described, NOT_APPLICABLE)]
    if unchanged.changed or unchanged.transitions or unchanged.state.records:
        problems.append("none x ABSENT: reconciling nothing with nothing changed the state")
    return problems


def replace_cell(text, label, column, new_cell):
    """A copy of `text` whose section 5 table has `new_cell` at (label, column)."""
    body = section_body(text, 5)
    lines = body.split("\n")
    start = next(index for index, line in enumerate(lines) if line.startswith("| previous |"))
    for index in range(start + 2, len(lines)):
        row = split_row(lines[index])
        if row[0] == label:
            row[1 + COLUMNS.index(column)] = new_cell
            lines[index] = "| " + " | ".join(row) + " |"
            return text.replace(body, "\n".join(lines))
    raise AssertionError("no row %r" % label)


ALL_CHECKS = (
    status_problems, blocked_reason_problems, crash_point_problems, error_code_problems, limit_problems, file_name_problems,
    mode_problems, key_order_problems, recovery_action_problems, library_name_problems, record_module_problems,
    transition_table_problems, unsafe_hint_problems,
)


class ContractMatchesCodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = read_doc()
        cls.facts = observe_the_real_store()

    def check(self, rule):
        self.assertEqual([], rule(self.doc, self.facts))

    def test_the_four_statuses_are_those_of_the_code(self):
        self.check(status_problems)
        self.assertEqual(["pending", "done", "blocked", "missing"], [status.value for status in NoteStatus])

    def test_the_five_blocked_reasons_are_those_of_the_p1_scan(self):
        self.check(blocked_reason_problems)

    def test_the_six_crash_points_are_those_of_the_store_and_a_real_commit_calls_its_hook_with_exactly_these(self):
        self.check(crash_point_problems)
        self.assertEqual(6, len(self.facts.hook_points))

    def test_the_ten_error_codes_are_those_of_the_code(self):
        self.check(error_code_problems)

    def test_the_two_limits_are_those_of_the_code_and_of_the_record(self):
        self.check(limit_problems)

    def test_the_file_names_and_the_quarantine_names_are_those_the_store_uses(self):
        self.check(file_name_problems)

    def test_the_modes_are_those_the_store_really_creates(self):
        self.check(mode_problems)

    def test_the_key_order_of_the_encoded_state_is_the_documented_one(self):
        self.check(key_order_problems)

    def test_the_recovery_actions_are_those_of_the_code(self):
        self.check(recovery_action_problems)

    def test_every_library_name_of_section_13_exists_with_the_documented_parameters(self):
        self.check(library_name_problems)

    def test_the_lock_is_exposed_as_exclusive_and_state_session_and_there_is_no_state_lock_class(self):
        self.assertFalse(hasattr(ports, "StateLock"))
        self.assertTrue(hasattr(ports, "StateSession"))
        self.assertIn("`StateLock`", section_body(self.doc, 15))

    def test_section_8_says_state_unsafe_has_no_repair_hint_the_four_other_codes_have_one_and_the_code_does_so(self):
        self.check(unsafe_hint_problems)

    def test_no_processing_document_says_ruling_pending(self):
        documents = read_all_processing_docs()
        self.assertTrue({"PENDING_STATE_CONTRACT.md", "P3_1_EVIDENCE.md", "README.md", "HOST_EVIDENCE_RUNBOOK_P3_1.md"} <= set(documents), sorted(documents))
        self.assertEqual([], pending_ruling_problems(documents))

    def test_the_contract_never_names_a_state_lock_class_outside_the_15_3_quote(self):
        self.assertEqual([], state_lock_problems(self.doc))

    def test_every_test_module_named_in_section_15_exists(self):
        self.check(record_module_problems)
        self.assertGreaterEqual(len({module for _n, _s, modules in implementation_rows(self.doc) for module in modules}), 25)

    def test_the_transition_table_is_the_table_the_code_derives(self):
        self.check(transition_table_problems)

    def test_the_explicit_mapping_covers_exactly_the_outcome_texts_the_document_uses(self):
        used = set(section_five_cells(self.doc).values()) - {NOT_APPLICABLE}
        self.assertEqual(used, set(DESCRIBED_OUTCOMES))

    def test_every_derivable_cell_has_cases_and_accepts_only_a_few_of_the_mapped_texts(self):
        cells = section_five_cells(self.doc)
        for (label, column), described in sorted(cells.items()):
            if described == NOT_APPLICABLE:
                continue
            with self.subTest(cell=(label, column)):
                cases = derive_cases(label, column)
                self.assertGreaterEqual(len(cases), 1)
                accepted = [text for text, outcome in DESCRIBED_OUTCOMES.items() if all(outcome(case) for case in cases)]
                self.assertIn(described, accepted)
                self.assertLessEqual(len(accepted), 4, accepted)
                self.assertLess(len(accepted), len(DESCRIBED_OUTCOMES) // 2 + 1)

    def test_the_aggregate_of_all_checks_is_clean_on_the_real_document(self):
        self.assertEqual([], [problem for rule in ALL_CHECKS for problem in rule(self.doc, self.facts)])


class CorruptedCopyTest(unittest.TestCase):
    """Each check must fail on a small deliberate corruption of an in-memory copy of the document (or of the facts)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = read_doc()
        cls.facts = observe_the_real_store()

    def assert_detected(self, rule, old, new, mentioning=""):
        self.assertIn(old, self.doc, "test bug: %r is not in the document" % old)
        corrupted = self.doc.replace(old, new)
        self.assertNotEqual(self.doc, corrupted)
        problems = rule(corrupted, self.facts)
        self.assertTrue([problem for problem in problems if mentioning in problem], "no problem mentioning %r in %r" % (mentioning, problems))

    def test_a_renamed_status_is_detected(self):
        self.assert_detected(status_problems, "`pending`, `done`, `blocked`, `missing`.", "`pending`, `finished`, `blocked`, `missing`.", "statuses")

    def test_a_fifth_status_is_detected(self):
        self.assert_detected(status_problems, "`blocked`, `missing`.", "`blocked`, `missing`, `lost`.", "statuses")

    def test_a_renamed_or_dropped_blocked_reason_is_detected(self):
        self.assert_detected(blocked_reason_problems, "`has_nul`", "`has_null`", "blocked reasons")
        self.assert_detected(blocked_reason_problems, "`unreadable`, `not_utf8`", "`not_utf8`", "blocked reasons")

    def test_a_renamed_swapped_or_dropped_crash_point_is_detected(self):
        self.assert_detected(crash_point_problems, "`after_lock`", "`after_locking`", "crash points")
        self.assert_detected(crash_point_problems, "`before_prev_replace`, `after_prev_replace`", "`after_prev_replace`, `before_prev_replace`", "crash points")
        self.assert_detected(crash_point_problems, ", `after_commit_dirsync`", "", "crash points")

    def test_a_crash_point_the_store_does_not_call_is_detected(self):
        facts = self.facts._replace(hook_points=self.facts.hook_points[:-1])
        self.assertTrue([problem for problem in crash_point_problems(self.doc, facts) if "calls its hook" in problem])

    def test_a_renamed_dropped_or_added_error_code_is_detected(self):
        self.assert_detected(error_code_problems, "`STATE_LOCKED`", "`STATE_BUSY`", "error codes")
        self.assert_detected(error_code_problems, "`STALE_FINGERPRINT`", "`STALE_FINGERPRINT`, `SOMETHING_NEW`", "error codes")
        self.assert_detected(error_code_problems, "`NOT_PENDING`, ", "", "error codes")

    def test_a_changed_limit_is_detected_in_section_6_and_in_the_record(self):
        self.assert_detected(limit_problems, "`MAX_STATE_BYTES` 64 MiB", "`MAX_STATE_BYTES` 32 MiB", "MAX_STATE_BYTES")
        self.assert_detected(limit_problems, "`MAX_RECORDS` 500,000", "`MAX_RECORDS` 400,000", "MAX_RECORDS")
        self.assert_detected(limit_problems, "`MAX_RECORDS` is 500,000", "`MAX_RECORDS` is 400,000", "section 15.4")

    def test_a_changed_file_name_is_detected(self):
        self.assert_detected(file_name_problems, "`state.prev.json`", "`state.old.json`", "state.prev.json")
        self.assert_detected(file_name_problems, "`quarantine/`", "`quarantined/`", "quarantine/")
        self.assert_detected(file_name_problems, "`.state-*.tmp`", "`.tmp-*.state`", ".state-*.tmp")
        self.assert_detected(file_name_problems, "`state-<n>.json`", "`st-<n>.json`", "quarantine names")

    def test_changed_modes_are_detected(self):
        self.assert_detected(mode_problems, "`<state.dir>/processing` 0700, files 0600", "`<state.dir>/processing` 0755, files 0644", "modes")

    def test_a_changed_key_order_is_detected(self):
        self.assert_detected(key_order_problems, "`root_id`, `generation`", "`generation`, `root_id`", "document keys")
        self.assert_detected(key_order_problems, "`sha256`, `size_bytes`, `done_sha256`", "`size_bytes`, `sha256`, `done_sha256`", "record keys")
        self.assert_detected(key_order_problems, "`records` (each", "`recs` (each", "document keys")

    def test_a_changed_recovery_action_name_is_detected(self):
        self.assert_detected(recovery_action_problems, "action `rebuilt_empty`", "action `reset`", "recovery actions")

    def test_a_library_name_that_does_not_exist_is_detected(self):
        self.assert_detected(library_name_problems, "`sb_processing.adapters.state_store.FileStateStore`", "`sb_processing.adapters.state_store.FileStore`", "cannot be imported")
        self.assert_detected(library_name_problems, "`encode_state`", "`serialise_state`", "serialise_state")
        self.assert_detected(library_name_problems, "`mark_done(config_path, source_path, sha256)`", "`mark_done(config_path, source_path)`", "mark_done")
        self.assert_detected(library_name_problems, "`empty_state(root_id)`", "`empty_state(root)`", "empty_state")

    def test_a_state_lock_class_re_added_to_section_13_is_detected(self):
        self.assert_detected(library_name_problems, LOCK_SENTENCE, "(`StateStore`, a `StateLock`)", "StateLock")
        self.assert_detected(library_name_problems, LOCK_SENTENCE, "(`StateStore`, a `StateLock`)", "does not say")

    def test_a_state_lock_named_anywhere_outside_15_3_is_detected(self):
        self.assert_detected(library_name_problems, "### 15.1 Status of every section", "A `StateLock` guards it.\n\n### 15.1 Status of every section", "outside section 15.3")
        self.assert_detected(library_name_problems, "`StateStore`; its", "`StateStore`, a `StateLock`; its", "outside section 15.3")

    def test_a_15_3_that_no_longer_quotes_the_old_lock_wording_is_detected(self):
        self.assert_detected(library_name_problems, OLD_LOCK_WORDING, "`StateStore`, a `StateMutex`", "exactly once")

    def test_a_changed_exclusive_signature_in_section_13_is_detected(self):
        self.assert_detected(library_name_problems, "`exclusive()`", "`exclusive(timeout)`", "exclusive()")

    def test_a_state_lock_class_that_exists_in_the_ports_is_detected(self):
        ports.StateLock = object
        try:
            problems = state_lock_problems(self.doc)
        finally:
            del ports.StateLock
        self.assertTrue([problem for problem in problems if "now exists" in problem], problems)

    def test_the_old_section_8_wording_is_detected(self):
        start = self.doc.index("Invalid state: ")
        end = self.doc.index("`refresh` never repairs silently")
        self.assertIn(HINT_RULE, self.doc[start:end])
        reverted = OLD_REFRESH_WORDING + ": FAIL CLOSED, write nothing, say which error and that `recover` or `rebuild` is the way forward. "
        corrupted = self.doc[:start] + reverted + self.doc[end:]
        problems = unsafe_hint_problems(corrupted, self.facts)
        self.assertTrue([problem for problem in problems if "old wording" in problem], problems)
        self.assertTrue([problem for problem in problems if "does not say that STATE_UNSAFE carries no" in problem], problems)
        self.assertTrue([problem for problem in problems if "does not say that STATE_CORRUPT" in problem], problems)

    def test_a_section_8_that_gives_state_unsafe_a_hint_or_drops_the_rule_is_detected(self):
        self.assert_detected(unsafe_hint_problems, UNSAFE_RULE, "`STATE_UNSAFE` -> FAIL CLOSED, write nothing, say which error, and name `recover` or `rebuild`", "STATE_UNSAFE carries no")
        self.assert_detected(unsafe_hint_problems, "`STATE_TOO_LARGE` -> FAIL CLOSED", "`STATE_TOO_LARGE`, `STATE_UNSAFE` -> FAIL CLOSED", "does not say that STATE_CORRUPT")
        self.assert_detected(unsafe_hint_problems, "`refresh` never repairs silently", "`refresh` repairs when it can", "never repairs silently")

    def test_a_dropped_ruling_id_in_15_3_is_detected(self):
        self.assertIn(RULING_ID, section_15_3(self.doc))
        corrupted = self.doc.replace(RULING_ID, "t_00000000")
        self.assertNotEqual(self.doc, corrupted)
        self.assertTrue([problem for problem in unsafe_hint_problems(corrupted, self.facts) if RULING_ID in problem])

    def test_a_15_3_that_no_longer_quotes_the_old_section_8_wording_is_detected(self):
        record = section_15_3(self.doc)
        corrupted = self.doc.replace(record, record.replace(OLD_REFRESH_WORDING, "Invalid in some way"))
        self.assertNotEqual(self.doc, corrupted)
        self.assertTrue([problem for problem in unsafe_hint_problems(corrupted, self.facts) if "does not quote the old section 8" in problem])

    def test_a_row_8_that_still_carries_the_deviation_is_detected(self):
        self.assert_detected(unsafe_hint_problems, "| 8 Load, recovery and rebuild | implemented |", "| 8 Load, recovery and rebuild | implemented (`STATE_UNSAFE` hint: see 15.3) |", "row 8")

    def test_the_words_ruling_pending_in_any_processing_document_are_detected(self):
        documents = read_all_processing_docs()
        self.assertEqual([], pending_ruling_problems(documents))
        for name in documents:
            for phrase in ("ruling pending", "Ruling  Pending", "ruling\npending"):
                with self.subTest(document=name, phrase=phrase):
                    corrupted = dict(documents, **{name: documents[name] + "\n(" + phrase + ")\n"})
                    self.assertEqual(1, len(pending_ruling_problems(corrupted)))
                    self.assertIn(name, pending_ruling_problems(corrupted)[0])

    def test_a_code_that_gives_state_unsafe_the_hint_is_detected(self):
        saved = refresh_state._FAIL_CLOSED_CODES
        refresh_state._FAIL_CLOSED_CODES = saved | {ProcessingErrorCode.STATE_UNSAFE}
        try:
            problems = unsafe_hint_problems(self.doc, self.facts)
        finally:
            refresh_state._FAIL_CLOSED_CODES = saved
        self.assertTrue([problem for problem in problems if "STATE_UNSAFE" in problem], problems)

    def test_a_missing_test_module_in_the_record_is_detected(self):
        self.assert_detected(record_module_problems, "`test_domain_fingerprint.py`", "`test_domain_fingerprints.py`", "does not exist")

    def test_every_cell_replaced_by_an_unknown_text_is_detected(self):
        for label in ("none", "pending", "done", "blocked", "missing"):
            for column in COLUMNS:
                with self.subTest(cell=(label, column)):
                    corrupted = replace_cell(self.doc, label, column, "something else")
                    self.assertNotEqual(self.doc, corrupted)
                    self.assertTrue([problem for problem in transition_table_problems(corrupted, self.facts) if label in problem and column in problem])

    def test_cells_replaced_by_a_known_but_wrong_outcome_are_detected(self):
        wrong = (
            ("done", "READABLE", "pending"),
            ("done", "BLOCKED(reason)", "blocked, done_sha256 null"),
            ("done", "ABSENT", "missing, done_sha256 null"),
            ("pending", "READABLE", "pending"),
            ("pending", "BLOCKED(reason)", "missing, done_sha256 null"),
            ("blocked", "READABLE", "pending"),
            ("blocked", "BLOCKED(reason)", "blocked, done_sha256 null"),
            ("blocked", "ABSENT", "missing, done_sha256 null"),
            ("missing", "READABLE", "pending"),
            ("missing", "BLOCKED(reason)", "blocked, done_sha256 null"),
            ("missing", "ABSENT", "missing, done_sha256 null"),
            ("none", "READABLE", "pending (hash/size updated)"),
            ("none", "BLOCKED(reason)", "missing, done_sha256 null"),
            ("none", "ABSENT", "missing"),
        )
        detected = 0
        for label, column, new_cell in wrong:
            with self.subTest(cell=(label, column), new_cell=new_cell):
                corrupted = replace_cell(self.doc, label, column, new_cell)
                self.assertNotEqual(self.doc, corrupted)
                problems = transition_table_problems(corrupted, self.facts)
                if (label, column) == ("pending", "READABLE") or (label, column) == ("none", "READABLE"):
                    continue  # these two texts are the same claim for that cell; checked as equivalents below
                self.assertTrue(problems, "not detected")
                detected += 1
        self.assertGreaterEqual(detected, 12)

    def test_texts_that_are_the_same_claim_for_a_cell_are_not_reported(self):
        equivalent = (("pending", "READABLE", "pending"), ("none", "READABLE", "pending (hash/size updated)"), ("pending", "ABSENT", "missing, done_sha256 kept"))
        for label, column, new_cell in equivalent:
            with self.subTest(cell=(label, column), new_cell=new_cell):
                self.assertEqual([], transition_table_problems(replace_cell(self.doc, label, column, new_cell), self.facts))

    def test_a_dropped_row_or_a_lost_column_is_detected(self):
        row = next(line for line in section_body(self.doc, 5).split("\n") if line.startswith("| missing | done_sha256 set and equal"))
        self.assertTrue(transition_table_problems(self.doc.replace(row + "\n", ""), self.facts))
        self.assertTrue(transition_table_problems(self.doc.replace("| previous | READABLE | BLOCKED(reason) | ABSENT |", "| previous | READABLE | ABSENT |"), self.facts))

    def test_a_none_by_absent_cell_that_is_no_longer_not_applicable_is_detected(self):
        self.assertTrue([problem for problem in transition_table_problems(replace_cell(self.doc, "none", "ABSENT", "missing"), self.facts) if "none x ABSENT" in problem])


if __name__ == "__main__":
    unittest.main()
