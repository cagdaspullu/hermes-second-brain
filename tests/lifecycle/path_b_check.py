"""Checker and renderers for the Path B evidence: pip, pipx and uv installs of the wheel (PB-3).

Section 9 of `docs/lifecycle/SUPPORT_MATRIX.md` holds one fenced JSON block (the Path B rows) and a table that is a
rendering of it. Section 9 of `docs/lifecycle/RECORDED_HOST_RESULTS.md` holds one fenced JSON block (the host receipts as
received, plus one run header per run) and one `###` section per receipt id. `check` returns the list of rule violations; an
empty list means every row says what its receipt says and nothing more.

Path B rows are installation facts only. A tool that is not shown to have run is NOT RUN; a pass of one tool, interpreter or
host never stands for another. The P2.4c matrix (`support_matrix_check.py`) has its own seven installer checks and is not
touched; this module imports nothing from it. Standard library only. Run it as a file to print the rendered table.
"""

import json
import os
import re
import sys

MATRIX_DOC = "SUPPORT_MATRIX.md"
RECEIPTS_DOC = "RECORDED_HOST_RESULTS.md"
MATRIX_HEADING = "## 9. Machine-readable Path B rows"
RECEIPTS_HEADING = "## 9. Machine-readable Path B receipts"
TABLE_BEGIN = "<!-- path-b-table:begin -->"
TABLE_END = "<!-- path-b-table:end -->"
HISTORY_TABLE_BEGIN = "<!-- path-b-history-table:begin -->"
HISTORY_TABLE_END = "<!-- path-b-history-table:end -->"
HISTORY_V2_TABLE_BEGIN = "<!-- path-b-history-v2-table:begin -->"
HISTORY_V2_TABLE_END = "<!-- path-b-history-v2-table:end -->"

# Every receipt must have installed one of the known wheels (hermes_second_brain-0.1.0-py3-none-any.whl). The mapping gives each
# known wheel hash its label. The labels "old wheel" and "wheel v2" (the bundle of 2026-11-29) are history: a row is CURRENT only
# when its latest receipt used "wheel v3" (the wheel v3 / README bundle of REL-3).
PB1_WHEEL_NAME = "hermes_second_brain-0.1.0-py3-none-any.whl"
OLD_WHEEL = "old wheel"
WHEEL_V2 = "wheel v2"
WHEEL_V3 = "wheel v3"
CURRENT_WHEEL = WHEEL_V3
OLD_WHEEL_SHA256 = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
WHEEL_V2_SHA256 = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
WHEEL_V3_SHA256 = "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
PB1_WHEEL_SHA256 = {OLD_WHEEL_SHA256: OLD_WHEEL, WHEEL_V2_SHA256: WHEEL_V2, WHEEL_V3_SHA256: WHEEL_V3}
# The wheels that carry the install-skill command: receipts and rows of these generations have the `install_skill` check.
HARNESS_GENERATIONS = (WHEEL_V2, WHEEL_V3)
ROW_SUFFIX = {WHEEL_V2: "-wv2", WHEEL_V3: "-wv3"}
# The P1 host handshake is cited by every row and reused by none: it installed the P1 wheel, not this one.
P1_HANDSHAKE_RECEIPT = "P1-B-linux-x86_64-cp3.14.9-20261124"

CHECK_NAMES = ("install", "version", "doctor", "hash_pinned_install", "uninstall", "skill_manual_copy")
# `install_skill` is the harness verdict of `scripts/skill_command_check.py --cli` (pass, fail, not_run). Only receipts and rows of
# the wheel v2 and the wheel v3 have it; an old wheel receipt must not claim it. `skill_manual_copy` stays in both sets.
INSTALL_SKILL = "install_skill"
WV2_CHECK_NAMES = CHECK_NAMES + (INSTALL_SKILL,)
HEX64 = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_CHECKS = ("install", "version", "doctor")
RECEIPT_STATES = ("pass", "fail", "not_run")
FIELD_STATUSES = ("TESTED-PASS", "TESTED-FAIL", "NOT RUN")
RECEIPT_KINDS = ("path-b-run", "path-b-not-run")
# `origin` says who supplied a run. A run that carries no `origin` is an operator-supplied host receipt (the trusted orchestrator
# `default` ran it). A run with the origin "owner-supplied" was run by the owner on a machine that no agent can reach (a Mac); it is
# never described as reproduced, and it must name the result file it was read from (name, sha256, size).
OWNER_SUPPLIED = "owner-supplied"
ORIGINS = ("operator-supplied", OWNER_SUPPLIED)
OWNER_NOT_REPRODUCED = "not reproduced by any agent"
TOOLS = ("pip", "pipx", "uv")
NETWORK_STATES = ("not enforced", "unshare-net")
# Path B states plainly what it does not provide; the four words are constant text, never evidence.
NOT_PROVIDED = {"manifest": "no", "rollback_target": "no", "drift_detection": "no", "ownership_rule": "no"}

RUN_KEYS = ("run", "date_utc", "operator", "wheel", "script", "host", "network_enforcement", "source")
RECEIPT_KEYS = (
    "id", "kind", "run", "os", "os_version", "arch", "wheel", "tool", "tool_version", "tool_location_class", "cpython",
    "interpreter_path", "pip", "sqlite", "fts5", "checks", "commands", "observed", "not_run_reason",
)
ROW_KEYS = (
    "row_id", "os", "os_version", "arch", "cpython", "tool", "tool_version", "checks", "not_provided", "host_skill_loading",
    "support_claim", "latest_receipt", "evidence", "not_run_reason", "date_utc", "recorded_by",
)


class DocumentError(Exception):
    """A document is missing its heading, its JSON block, or the block is not valid JSON."""


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def _section_bounds(text, heading):
    marker = "\n" + heading + "\n"
    if text.count(marker) != 1:
        raise DocumentError("expected the heading %r exactly once, found %d" % (heading, text.count(marker)))
    start = text.index(marker) + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    return start, end


def _json_block(text, heading):
    start, end = _section_bounds(text, heading)
    blocks = list(re.finditer(r"```json\n(.*?)```", text[start:end], re.DOTALL))
    if len(blocks) != 1:
        raise DocumentError("expected exactly one json block under %r, found %d" % (heading, len(blocks)))
    try:
        data = json.loads(blocks[0].group(1))
    except ValueError as error:
        raise DocumentError("the json block under %r is not valid JSON: %s" % (heading, error))
    return data, start + blocks[0].start(1), start + blocks[0].end(1)


def dump_json(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def load_documents(docs_dir):
    matrix, _, _ = _json_block(read(os.path.join(docs_dir, MATRIX_DOC)), MATRIX_HEADING)
    receipts, _, _ = _json_block(read(os.path.join(docs_dir, RECEIPTS_DOC)), RECEIPTS_HEADING)
    return matrix, receipts


def write_documents(docs_dir, matrix, receipts):
    """Write both JSON blocks back and re-render the table, leaving the prose alone (used by the mutation tests)."""
    matrix_path = os.path.join(docs_dir, MATRIX_DOC)
    text = read(matrix_path)
    _, start, end = _json_block(text, MATRIX_HEADING)
    text = text[:start] + dump_json(matrix) + text[end:]
    begin, finish = text.index(TABLE_BEGIN) + len(TABLE_BEGIN), text.index(TABLE_END)
    text = text[:begin] + "\n" + render_table(matrix, CURRENT_WHEEL) + "\n" + text[finish:]
    if HISTORY_V2_TABLE_BEGIN in text:
        begin, finish = text.index(HISTORY_V2_TABLE_BEGIN) + len(HISTORY_V2_TABLE_BEGIN), text.index(HISTORY_V2_TABLE_END)
        text = text[:begin] + "\n" + render_table(matrix, WHEEL_V2) + "\n" + text[finish:]
    if HISTORY_TABLE_BEGIN in text:
        begin, finish = text.index(HISTORY_TABLE_BEGIN) + len(HISTORY_TABLE_BEGIN), text.index(HISTORY_TABLE_END)
        text = text[:begin] + "\n" + render_table(matrix, OLD_WHEEL) + "\n" + text[finish:]
    with open(matrix_path, "w", encoding="utf-8") as stream:
        stream.write(text)
    receipts_path = os.path.join(docs_dir, RECEIPTS_DOC)
    text = read(receipts_path)
    _, start, end = _json_block(text, RECEIPTS_HEADING)
    with open(receipts_path, "w", encoding="utf-8") as stream:
        stream.write(text[:start] + dump_json(receipts) + text[end:])


def _cell(value):
    return "-" if value in (None, "") else str(value)


def _status_of(cell):
    return cell.get("status") if isinstance(cell, dict) else None


def generation_of(sha256):
    """The label of a known wheel hash, or None when the hash is not in the mapping."""
    return PB1_WHEEL_SHA256.get(sha256) if isinstance(sha256, str) else None


def row_generation(row):
    """The label a row states; a row without the key is an old wheel row (every row recorded before the wheel v2)."""
    return row.get("wheel_generation", OLD_WHEEL)


def receipt_generation(receipt):
    wheel = receipt.get("wheel") if isinstance(receipt.get("wheel"), dict) else {}
    return generation_of(wheel.get("sha256"))


def names_for(generation):
    return WV2_CHECK_NAMES if generation in HARNESS_GENERATIONS else CHECK_NAMES


def render_table(matrix, generation=CURRENT_WHEEL):
    """The table of the rows of one wheel generation: the current rows (wheel v3) or the history rows (wheel v2, old wheel)."""
    names = names_for(generation)
    header = ["Row", "OS / arch", "CPython", "Tool", "Tool version"]
    header += [name.replace("_", " ").capitalize() for name in names]
    header += ["Not provided", "Host skill loading", "Support claim", "Latest receipt"]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    for row in matrix["rows"]:
        if row_generation(row) != generation:
            continue
        cells = [row["row_id"], "%s %s" % (row["os"], row["arch"]), row["cpython"], row["tool"], row["tool_version"]]
        cells += [_status_of(row["checks"][name]) for name in names]
        cells += [", ".join("%s: %s" % (name.replace("_", " "), value) for name, value in row["not_provided"].items()),
                  _status_of(row["host_skill_loading"]), row["support_claim"], row["latest_receipt"]]
        shown = ["`%s`" % _cell(cell) if index in (0, len(cells) - 1) else _cell(cell) for index, cell in enumerate(cells)]
        lines.append("| " + " | ".join(shown) + " |")
    return "\n".join(lines)


def _origin_suffix(run):
    return "; origin %s (%s)" % (OWNER_SUPPLIED, OWNER_NOT_REPRODUCED) if run.get("origin") == OWNER_SUPPLIED else ""


def render_fact_line(receipt, run):
    """The one `Facts:` line printed under each receipt heading; derived from the JSON so prose cannot drift from it."""
    source = "source %s comment %s" % (run["source"]["card"], _cell(run["source"].get("comment")))
    place = "%s %s" % (receipt["os"], receipt["arch"])
    if receipt["kind"] == "path-b-not-run":
        line = "Facts: NOT RUN; %s; %s; run %d; reason: %s; %s" % (receipt["tool"], place, receipt["run"], receipt["not_run_reason"], source)
        return line + _origin_suffix(run)
    checks = ", ".join("%s=%s" % (name, receipt["checks"][name]) for name in names_for(receipt_generation(receipt)))
    fts5 = "-" if receipt["fts5"] is None else json.dumps(receipt["fts5"])
    line = "Facts: run %d; %s; %s; CPython %s; sqlite %s; fts5 %s; %s; wheel sha256 %s; network %s; %s" % (
        receipt["run"], place, _cell(receipt["tool_version"]), _cell(receipt["cpython"]), _cell(receipt["sqlite"]), fts5, checks,
        receipt["wheel"]["sha256"], run["network_enforcement"], source)
    return line + _origin_suffix(run)


def _key(item):
    return (item["tool"], item["os"], item["arch"], item["cpython"])


def expected_row_id(item):
    interpreter = "cp" + item["cpython"] if item["cpython"] else "none"
    suffix = ROW_SUFFIX.get(row_generation(item), "")
    return "pathb-%s-%s-%s-%s%s" % (str(item["os"]).lower(), item["arch"], interpreter, item["tool"], suffix)


def expected_status(receipt, name):
    """The only status a cell may show for `name`: a pass counts only inside a run whose required checks did not fail."""
    state = receipt["checks"].get(name)
    if state == "fail":
        return "TESTED-FAIL"
    if state == "pass" and "fail" not in [receipt["checks"].get(required) for required in REQUIRED_CHECKS]:
        return "TESTED-PASS"
    return "NOT RUN"


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _missing(item, keys, label):
    absent = [key for key in keys if key not in item]
    return ["%s: missing keys %s" % (label, ", ".join(absent))] if absent else []


def _result_file_rules(run, label):
    shown = run.get("result_file")
    if not isinstance(shown, dict):
        return ["%s: an owner-supplied run must give the result_file it was read from (name, sha256 and bytes)" % label]
    size = shown.get("bytes")
    sound = (_text(shown.get("name")) and isinstance(shown.get("sha256"), str) and bool(HEX64.match(shown["sha256"]))
             and isinstance(size, int) and not isinstance(size, bool) and size > 0)
    return [] if sound else ["%s: result_file must give name, sha256 (64 hex digits) and bytes (a positive integer)" % label]


def _origin_rules(run, label):
    """The rules of `origin`: a macOS run can only be owner-supplied, and an owner-supplied run is labelled and sourced as such."""
    origin = run.get("origin")
    if origin is not None and origin not in ORIGINS:
        return ["%s: origin must be one of %s" % (label, ", ".join(ORIGINS))]
    found = []
    if run["host"].get("os") == "macOS" and origin != OWNER_SUPPLIED:
        found.append("%s: a macOS run can only be owner-supplied (no agent can run anything on macOS); its origin must be %s" % (label, OWNER_SUPPLIED))
    if origin == OWNER_SUPPLIED:
        operator = run["operator"]
        if not isinstance(operator, str) or OWNER_SUPPLIED not in operator:
            found.append("%s: the operator text must say owner-supplied" % label)
        elif OWNER_NOT_REPRODUCED not in operator:
            found.append("%s: the operator text must say %s" % (label, OWNER_NOT_REPRODUCED))
        found += _result_file_rules(run, label)
    return found


def _run_rules(run):
    label = "run %s" % run.get("run", "?")
    found = _missing(run, RUN_KEYS, label)
    if found:
        return found
    wheel = run["wheel"] if isinstance(run["wheel"], dict) else {}
    if generation_of(wheel.get("sha256")) is None:
        found.append("%s: wheel sha256 %s is not in the known wheel mapping (%s)" % (label, wheel.get("sha256"), ", ".join(PB1_WHEEL_SHA256)))
    if wheel.get("name") != PB1_WHEEL_NAME:
        found.append("%s: wheel name %s is not the one PB-1 built (%s)" % (label, wheel.get("name"), PB1_WHEEL_NAME))
    if run["network_enforcement"] not in NETWORK_STATES:
        found.append("%s: network_enforcement must be one of %s" % (label, ", ".join(NETWORK_STATES)))
    if not isinstance(run["host"], dict) or not all(_text(run["host"].get(key)) for key in ("os", "os_version", "arch")):
        found.append("%s: host must give os, os_version and arch" % label)
    if not isinstance(run["source"], dict) or not _text(run["source"].get("card")):
        found.append("%s: source must name the card the receipt came from" % label)
    if isinstance(run["host"], dict):
        found += _origin_rules(run, label)
    return found


def _receipt_kind_rules(item, label):
    found = []
    reason = item["not_run_reason"]
    if item["kind"] == "path-b-not-run":
        if any(state != "not_run" for state in item["checks"].values()):
            found.append("%s: a not-run receipt must record every check as not_run" % label)
        if not _text(reason):
            found.append("%s: a not-run receipt must carry a not_run_reason" % label)
        if item["cpython"] is not None:
            found.append("%s: a not-run receipt must not name an interpreter" % label)
    elif item["kind"] == "path-b-run":
        if not _text(item["cpython"]):
            found.append("%s: a run receipt must name its CPython" % label)
        if reason is not None:
            found.append("%s: a run receipt must not carry a not_run_reason" % label)
    return found


def _receipt_run_rules(item, label, runs):
    run = runs.get(item["run"])
    if run is None:
        return ["%s: unknown run %s" % (label, item["run"])]
    found = []
    wheel, shown = item["wheel"] if isinstance(item["wheel"], dict) else {}, run["wheel"]
    if wheel.get("sha256") != shown.get("sha256"):
        found.append("%s: wheel sha256 differs from run %s" % (label, item["run"]))
    if wheel.get("name") != shown.get("name"):
        found.append("%s: wheel name differs from run %s" % (label, item["run"]))
    for key in ("os", "os_version", "arch"):
        if item[key] != run["host"].get(key):
            found.append("%s: %s differs from the host of run %s" % (label, key, item["run"]))
    if item.get("origin") != run.get("origin"):
        found.append("%s: origin %r differs from the origin of run %s (%r)" % (label, item.get("origin"), item["run"], run.get("origin")))
    return found


def _harness_rules(item, label, generation):
    """`install_skill` belongs to the wheel v2 and the wheel v3 only; a pass needs the harness verdict PASS and the sha256 of its report."""
    harness = item.get("harness")
    if generation not in HARNESS_GENERATIONS:
        return ["%s: an old wheel receipt must not carry a harness block" % label] if harness is not None else []
    state = item["checks"].get(INSTALL_SKILL)
    verdict = harness.get("verdict") if isinstance(harness, dict) else None
    digest = harness.get("report_sha256") if isinstance(harness, dict) else None
    if state == "pass":
        found = []
        if not isinstance(harness, dict):
            return ["%s: install_skill is pass without a harness block (the harness report digest is missing)" % label]
        if not isinstance(digest, str) or not HEX64.match(digest):
            found.append("%s: install_skill is pass but the harness report digest is missing or not a sha256" % label)
        if verdict != "PASS":
            found.append("%s: install_skill is pass but the harness verdict is %r (only PASS counts; INCOMPLETE and FAIL never do)" % (label, verdict))
        return found
    if state == "fail" and verdict != "FAIL":
        return ["%s: install_skill is fail but the harness verdict is %r" % (label, verdict)]
    if state == "not_run" and verdict == "PASS":
        return ["%s: install_skill is not_run although the harness verdict is PASS" % label]
    return []


def _receipt_rules(item, runs):
    label = "receipt %s" % item.get("id", "?")
    found = _missing(item, RECEIPT_KEYS, label)
    if found:
        return found
    if item["kind"] not in RECEIPT_KINDS:
        found.append("%s: unknown kind %r" % (label, item["kind"]))
    if item["tool"] not in TOOLS:
        found.append("%s: unknown tool %r" % (label, item["tool"]))
    if str(item["cpython"]).startswith("3.11"):
        found.append("%s: CPython 3.11 is the sandbox and is never host evidence" % label)
    generation = receipt_generation(item)
    if generation is None:
        found.append("%s: wheel sha256 is not in the known wheel mapping (%s)" % (label, ", ".join(PB1_WHEEL_SHA256)))
    states = item["checks"] if isinstance(item["checks"], dict) else {}
    if generation not in HARNESS_GENERATIONS and INSTALL_SKILL in states:
        found.append("%s: an old wheel receipt must not have the check %s" % (label, INSTALL_SKILL))
        states = {name: state for name, state in states.items() if name != INSTALL_SKILL}
    if sorted(states) != sorted(names_for(generation)):
        return found + ["%s: checks must be exactly %s" % (label, ", ".join(names_for(generation)))]
    found += ["%s: check %s has state %r" % (label, name, state) for name, state in states.items() if state not in RECEIPT_STATES]
    return found + _harness_rules(item, label, generation) + _receipt_kind_rules(item, label) + _receipt_run_rules(item, label, runs)


def _describes(receipt, row):
    return _key(receipt) == _key(row) and receipt_generation(receipt) == row_generation(row)


def _cell_rules(label, name, cell, by_id, row):
    where = "%s: %s" % (label, name)
    status = _status_of(cell)
    if status not in FIELD_STATUSES:
        return ["%s: status %r is not one of %s" % (where, status, ", ".join(FIELD_STATUSES))]
    receipt_id = cell.get("receipt")
    if receipt_id is None:
        return ["%s: %s without a receipt" % (where, status)]
    receipt = by_id.get(receipt_id)
    if receipt is None:
        return ["%s: unknown receipt %s" % (where, receipt_id)]
    found = []
    if receipt_id != row["latest_receipt"]:
        found.append("%s: receipt %s is not the row's latest receipt %s" % (where, receipt_id, row["latest_receipt"]))
    if not _describes(receipt, row):
        return found + ["%s: receipt %s does not describe this row (tool, OS, arch, CPython and wheel generation must match)" % (where, receipt_id)]
    expected = expected_status(receipt, name)
    if status != expected:
        found.append("%s: %s but %s records %s=%s; expected %s" % (where, status, receipt_id, name, receipt["checks"].get(name), expected))
    return found


def _host_skill_rules(row, label):
    loading = row["host_skill_loading"]
    if not isinstance(loading, dict) or loading.get("status") != "NOT RUN":
        return ["%s: host_skill_loading must be NOT RUN for every Path B row" % label]
    if loading.get("p1_handshake_cited_not_reused") != P1_HANDSHAKE_RECEIPT:
        return ["%s: host_skill_loading must cite %s as the P1 handshake that is not reused" % (label, P1_HANDSHAKE_RECEIPT)]
    return []


def _not_provided_rules(row, label):
    shown = row["not_provided"]
    if not isinstance(shown, dict) or sorted(shown) != sorted(NOT_PROVIDED):
        return ["%s: not_provided must have exactly the keys %s" % (label, ", ".join(NOT_PROVIDED))]
    return ["%s: not_provided.%s must be \"no\", found %r" % (label, key, shown[key]) for key in NOT_PROVIDED if shown[key] != "no"]


def _evidence_rules(row, label, by_id, own):
    found = []
    latest_id = row["latest_receipt"]
    if latest_id not in by_id:
        found.append("%s: unknown receipt %s as latest_receipt" % (label, latest_id))
    for receipt_id in row["evidence"]:
        if receipt_id not in by_id:
            found.append("%s: unknown receipt %s in evidence" % (label, receipt_id))
        elif by_id[receipt_id]["kind"] not in RECEIPT_KINDS:
            found.append("%s: receipt %s has kind %r and cannot be Path B evidence" % (label, receipt_id, by_id[receipt_id]["kind"]))
    own_ids = [item["id"] for item in own]
    if sorted(row["evidence"]) != sorted(own_ids):
        found.append("%s: evidence must list exactly the receipts of this row (%s)" % (label, ", ".join(own_ids) or "none"))
    if not own:
        found.append("%s: row has no receipt of its own (tool, OS, arch and CPython must match a receipt)" % label)
    elif latest_id != own[-1]["id"]:
        found.append("%s: latest_receipt %s is not the latest receipt %s of this row" % (label, latest_id, own[-1]["id"]))
    return found


def _copy_rules(row, label, receipt, runs):
    found = []
    for key in ("tool_version", "os_version"):
        if row[key] != receipt[key]:
            found.append("%s: %s %r differs from %s (%r)" % (label, key, row[key], receipt["id"], receipt[key]))
    header = runs.get(receipt["run"], {})
    if row["date_utc"] != header.get("date_utc"):
        found.append("%s: date_utc %r differs from run %s (%r)" % (label, row["date_utc"], receipt["run"], header.get("date_utc")))
    reason = receipt["not_run_reason"]
    if receipt["kind"] == "path-b-not-run" and _text(reason) and reason not in str(row["not_run_reason"]):
        found.append("%s: not_run_reason must contain the not_run_reason of %s" % (label, receipt["id"]))
    return found


def _row_rules(row, by_id, items, runs):
    label = row.get("row_id", "?")
    found = _missing(row, ROW_KEYS, label)
    if found:
        return found
    if row["tool"] not in TOOLS:
        found.append("%s: unknown tool %r" % (label, row["tool"]))
    if row_generation(row) not in PB1_WHEEL_SHA256.values():
        found.append("%s: wheel_generation %r is not one of %s" % (label, row_generation(row), ", ".join(PB1_WHEEL_SHA256.values())))
    latest = by_id.get(row["latest_receipt"])
    if latest is not None and receipt_generation(latest) != row_generation(row):
        found.append("%s: wheel_generation %r differs from the wheel of its latest receipt %s, which used %r" % (
            label, row_generation(row), latest["id"], receipt_generation(latest)))
    if row["row_id"] != expected_row_id(row):
        found.append("%s: row_id must be %s" % (label, expected_row_id(row)))
    if row["support_claim"] != "none":
        found.append("%s: support_claim must be the string \"none\", found %r" % (label, row["support_claim"]))
    if str(row["cpython"]).startswith("3.11"):
        found.append("%s: a sandbox interpreter (CPython 3.11) is never a Path B row" % label)
    found += _not_provided_rules(row, label) + _host_skill_rules(row, label)
    own = sorted((item for item in items if _describes(item, row)), key=lambda item: item["run"])
    found += _evidence_rules(row, label, by_id, own)
    if row["latest_receipt"] in by_id:
        found += _copy_rules(row, label, by_id[row["latest_receipt"]], runs)
    cells = row["checks"] if isinstance(row["checks"], dict) else {}
    names = names_for(row_generation(row))
    if row_generation(row) not in HARNESS_GENERATIONS and INSTALL_SKILL in cells:
        found.append("%s: an old wheel row must not have an %s cell" % (label, INSTALL_SKILL))
    elif sorted(cells) != sorted(names):
        found.append("%s: checks must be exactly %s" % (label, ", ".join(names)))
    else:
        for name in names:
            found += _cell_rules(label, name, cells[name], by_id, row)
    for key in ("not_run_reason", "recorded_by", "date_utc"):
        if not _text(row[key]):
            found.append("%s: %s must say %s" % (label, key, {"not_run_reason": "why part of the row is NOT RUN", "recorded_by": "who recorded the row", "date_utc": "when"}[key]))
    return found


def _unique(names, what):
    return ["%s %s is not unique" % (what, name) for name in sorted({name for name in names if names.count(name) > 1})]


def check(matrix, receipts):
    """All rule violations of `matrix` against `receipts` (both already parsed); [] means the rows equal the recorded receipts."""
    found = []
    if matrix.get("schema_version") != 1 or receipts.get("schema_version") != 1:
        found.append("schema_version must be 1 in both documents")
    headers = receipts.get("runs", [])
    found += _unique([run.get("run") for run in headers], "run")
    runs = {run["run"]: run for run in headers if "run" in run}
    for run in headers:
        found += _run_rules(run)
    found += _unique([item.get("id") for item in receipts["receipts"]], "receipt id")
    items = []
    for item in receipts["receipts"]:
        problems = _receipt_rules(item, runs)
        found += problems
        if not any("missing keys" in line for line in problems):
            items.append(item)
    by_id = {item["id"]: item for item in items}
    rows = matrix["rows"]
    found += _unique([row.get("row_id") for row in rows], "row id")
    for row in rows:
        found += _row_rules(row, by_id, items, runs)
    shown = {_key(row) + (row_generation(row),) for row in rows if all(key in row for key in ("tool", "os", "arch", "cpython"))}
    found += ["no row for receipt %s" % item["id"] for item in items if _key(item) + (receipt_generation(item),) not in shown]
    return found


def check_documents(docs_dir):
    """Parse both documents and return every violation, including a human table that is not the rendering of the JSON."""
    matrix, receipts = load_documents(docs_dir)
    found = check(matrix, receipts)
    text = read(os.path.join(docs_dir, MATRIX_DOC))
    if text.count(TABLE_BEGIN) != 1 or text.count(TABLE_END) != 1:
        return found + ["the Path B table markers are missing from %s" % MATRIX_DOC]
    shown = text[text.index(TABLE_BEGIN) + len(TABLE_BEGIN):text.index(TABLE_END)].strip()
    try:
        rendered = render_table(matrix, CURRENT_WHEEL)
        history_v2 = render_table(matrix, WHEEL_V2)
        history = render_table(matrix, OLD_WHEEL)
    except (KeyError, TypeError, AttributeError):
        return found + ["the Path B table in %s cannot be rendered: a row is malformed" % MATRIX_DOC]
    if shown != rendered:
        found.append("the Path B table in %s is not the rendering of the JSON block" % MATRIX_DOC)
    if text.count(HISTORY_V2_TABLE_BEGIN) != 1 or text.count(HISTORY_V2_TABLE_END) != 1:
        return found + ["the Path B history table markers (wheel v2) are missing from %s" % MATRIX_DOC]
    shown_v2 = text[text.index(HISTORY_V2_TABLE_BEGIN) + len(HISTORY_V2_TABLE_BEGIN):text.index(HISTORY_V2_TABLE_END)].strip()
    if shown_v2 != history_v2:
        found.append("the Path B history table (wheel v2) in %s is not the rendering of the JSON block" % MATRIX_DOC)
    if text.count(HISTORY_TABLE_BEGIN) != 1 or text.count(HISTORY_TABLE_END) != 1:
        return found + ["the Path B history table markers (old wheel) are missing from %s" % MATRIX_DOC]
    shown_history = text[text.index(HISTORY_TABLE_BEGIN) + len(HISTORY_TABLE_BEGIN):text.index(HISTORY_TABLE_END)].strip()
    if shown_history != history:
        found.append("the Path B history table (old wheel) in %s is not the rendering of the JSON block" % MATRIX_DOC)
    return found


def check_receipt_narrative(docs_dir):
    """Every receipt has a `### <id>` section whose first `Facts:` line is the rendering of its JSON."""
    _, receipts = load_documents(docs_dir)
    runs = {run.get("run"): run for run in receipts.get("runs", [])}
    text = read(os.path.join(docs_dir, RECEIPTS_DOC))
    found = []
    for item in receipts["receipts"]:
        generation = receipt_generation(item)
        marker = "\n### %s%s\n" % (item.get("id"), " (%s)" % OLD_WHEEL if generation == OLD_WHEEL else "")
        if marker not in text:
            if generation == OLD_WHEEL and "\n### %s\n" % item.get("id") in text:
                found.append("receipt %s: the section heading must carry the label (%s)" % (item.get("id"), OLD_WHEEL))
            else:
                found.append("no section for receipt %s" % item.get("id"))
            continue
        body = text[text.index(marker) + len(marker):]
        following = re.search(r"^#{2,3} ", body, re.MULTILINE)
        body = body[:following.start()] if following else body
        lines = [line for line in body.splitlines() if line.startswith("Facts: ")]
        try:
            expected = render_fact_line(item, runs[item["run"]])
        except (KeyError, TypeError, AttributeError):
            found.append("receipt %s: the Facts line cannot be rendered (malformed receipt or unknown run)" % item.get("id"))
            continue
        if lines[:1] != [expected]:
            found.append("receipt %s: the Facts line differs from the JSON (expected %r)" % (item["id"], expected))
        if "\nwheel_generation: %s" % generation not in "\n" + body:
            found.append("receipt %s: the section must carry the line `wheel_generation: %s`" % (item["id"], generation))
    return found


def main(argv):
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    docs_dir = argv[1] if len(argv) > 1 else os.path.join(root, "docs", "lifecycle")
    matrix, _ = load_documents(docs_dir)
    print(render_table(matrix))
    problems = check_documents(docs_dir) + check_receipt_narrative(docs_dir)
    for line in problems:
        print("VIOLATION: " + line, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
