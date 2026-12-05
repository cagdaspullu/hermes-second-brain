"""Checker and renderers for the install-skill receipts of the wheel v2 (history) and the wheel v3 (current), Path A (WV2-13, REL-5).

Section 10 of `docs/lifecycle/SUPPORT_MATRIX.md` holds one fenced JSON block (the rows: interpreter x path) and a table that is a
rendering of it. Section 10 of `docs/lifecycle/RECORDED_HOST_RESULTS.md` holds one fenced JSON block (the harness reports of
`scripts/skill_command_check.py --pyz`, as received) and one `###` section per receipt id. `check` returns the list of rule
violations; an empty list means every row says what its receipt says and nothing more.

Installing a skill file proves installation only. `host_skill_loading` is NOT RUN in every row and `support_claim` is the string
"none". A pass needs a harness report with the verdict PASS, every scenario pass and the sha256 of that report; an INCOMPLETE
or FAIL run is never shown as a pass. This module imports nothing from the other checkers. Standard library only. Run it as a
file to print the rendered table.
"""

import json
import os
import re
import sys

MATRIX_DOC = "SUPPORT_MATRIX.md"
RECEIPTS_DOC = "RECORDED_HOST_RESULTS.md"
MATRIX_HEADING = "## 10. Install-skill receipts (wheel v3 current, wheel v2 history)"
RECEIPTS_HEADING = "## 10. Install-skill receipts (wheel v3 current, wheel v2 history)"
TABLE_BEGIN = "<!-- skill-table:begin -->"
TABLE_END = "<!-- skill-table:end -->"

WHEEL_V2_SHA256 = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
WHEEL_V3_SHA256 = "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
WHEEL_V2 = "wheel v2"
WHEEL_V3 = "wheel v3"
CURRENT_WHEEL = WHEEL_V3
GENERATION_OF_WHEEL = {WHEEL_V2_SHA256: WHEEL_V2, WHEEL_V3_SHA256: WHEEL_V3}
ROW_SUFFIX = {WHEEL_V2: "", WHEEL_V3: "-wv3"}
PYZ_SHA256 = "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b"
SKILL_SHA256 = "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

RECEIPT_KINDS = ("install-skill-run",)
PATHS = ("A",)
MODES = {"A": "--pyz"}
SCENARIOS = tuple("S%02d" % number for number in range(1, 11)) + tuple("A%02d" % number for number in range(1, 6))
SCENARIO_STATES = ("pass", "fail", "not_run")
VERDICTS = ("PASS", "FAIL", "INCOMPLETE")
FIELD_STATUSES = ("TESTED-PASS", "TESTED-FAIL", "NOT RUN")
STATUS_OF_VERDICT = {"PASS": "TESTED-PASS", "FAIL": "TESTED-FAIL", "INCOMPLETE": "NOT RUN"}

RECEIPT_KEYS = ("id", "kind", "path", "mode", "os", "os_version", "arch", "cpython", "python_used", "label", "wheel", "bundle",
                "harness", "source", "date_utc", "operator", "commands", "observed", "not_run_reason")
HARNESS_KEYS = ("verdict", "exit_code", "scenarios", "report_sha256", "cli_version", "support_claim")
ROW_KEYS = ("row_id", "os", "arch", "cpython", "path", "status", "receipt", "scenarios_passed", "scenarios_total",
            "host_skill_loading", "support_claim", "not_run_reason", "date_utc", "recorded_by", "wheel_generation")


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
    text = text[:begin] + "\n" + render_table(matrix) + "\n" + text[finish:]
    with open(matrix_path, "w", encoding="utf-8") as stream:
        stream.write(text)
    receipts_path = os.path.join(docs_dir, RECEIPTS_DOC)
    text = read(receipts_path)
    _, start, end = _json_block(text, RECEIPTS_HEADING)
    with open(receipts_path, "w", encoding="utf-8") as stream:
        stream.write(text[:start] + dump_json(receipts) + text[end:])


def _cell(value):
    return "-" if value in (None, "") else str(value)


def render_table(matrix):
    header = ["Row", "OS / arch", "CPython", "Path", "Status", "Scenarios", "Host skill loading", "Support claim", "Wheel generation", "Receipt"]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    for row in matrix["rows"]:
        cells = [row["row_id"], "%s %s" % (row["os"], row["arch"]), row["cpython"], row["path"], row["status"],
                 "%s/%s" % (row["scenarios_passed"], row["scenarios_total"]), row["host_skill_loading"]["status"],
                 row["support_claim"], row.get("wheel_generation"), row["receipt"]]
        shown = ["`%s`" % _cell(cell) if index in (0, len(cells) - 1) else _cell(cell) for index, cell in enumerate(cells)]
        lines.append("| " + " | ".join(shown) + " |")
    return "\n".join(lines)


def render_fact_line(receipt):
    """The one `Facts:` line printed under each receipt heading; derived from the JSON so prose cannot drift from it."""
    harness, source = receipt["harness"], receipt["source"]
    passed = sum(1 for state in harness["scenarios"].values() if state == "pass")
    return "Facts: path %s (%s); %s %s; CPython %s; harness verdict %s (exit %s), %d/%d scenarios pass; report sha256 %s; cli %s; host skill loading NOT RUN; support_claim %s; source %s comment %s" % (
        receipt["path"], receipt["mode"], receipt["os"], receipt["arch"], receipt["cpython"], harness["verdict"], harness["exit_code"],
        passed, len(harness["scenarios"]), _cell(harness["report_sha256"]), _cell(harness["cli_version"]), harness["support_claim"],
        source["card"], _cell(source.get("comment")))


def expected_row_id(item, generation=WHEEL_V2):
    return "skill-%s-%s-cp%s-path%s%s" % (str(item["os"]).lower(), item["arch"], item["cpython"], item["path"], ROW_SUFFIX.get(generation, ""))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _missing(item, keys, label):
    absent = [key for key in keys if key not in item]
    return ["%s: missing keys %s" % (label, ", ".join(absent))] if absent else []


def _harness_rules(item, label):
    harness = item["harness"]
    found = _missing(harness, HARNESS_KEYS, label + " harness")
    if found:
        return found
    scenarios = harness["scenarios"] if isinstance(harness["scenarios"], dict) else {}
    if sorted(scenarios) != sorted(SCENARIOS):
        return ["%s: harness scenarios must be exactly %s" % (label, ", ".join(SCENARIOS))]
    found += ["%s: scenario %s has state %r" % (label, name, state) for name, state in scenarios.items() if state not in SCENARIO_STATES]
    verdict = harness["verdict"]
    if verdict not in VERDICTS:
        found.append("%s: harness verdict %r is not one of %s" % (label, verdict, ", ".join(VERDICTS)))
    elif verdict == "PASS" and any(state != "pass" for state in scenarios.values()):
        found.append("%s: harness verdict PASS but a scenario is not pass" % label)
    elif verdict != "PASS" and all(state == "pass" for state in scenarios.values()):
        found.append("%s: every scenario is pass but the harness verdict is %s" % (label, verdict))
    if verdict in ("PASS", "FAIL") and not (isinstance(harness["report_sha256"], str) and HEX64.match(harness["report_sha256"])):
        found.append("%s: a %s harness run needs the sha256 of its report (the digest is missing)" % (label, verdict))
    if harness["support_claim"] != "none":
        found.append("%s: harness support_claim must be the string \"none\", found %r" % (label, harness["support_claim"]))
    return found


def _receipt_rules(item):
    label = "receipt %s" % item.get("id", "?")
    found = _missing(item, RECEIPT_KEYS, label)
    if found:
        return found
    if item["kind"] not in RECEIPT_KINDS:
        found.append("%s: unknown kind %r" % (label, item["kind"]))
    if item["path"] not in PATHS or item["mode"] != MODES.get(item["path"]):
        found.append("%s: path must be one of %s with its mode %s" % (label, ", ".join(PATHS), MODES))
    if str(item["cpython"]).startswith("3.11"):
        found.append("%s: CPython 3.11 is the sandbox and is never host evidence" % label)
    wheel = item["wheel"] if isinstance(item["wheel"], dict) else {}
    if wheel.get("sha256") not in GENERATION_OF_WHEEL:
        found.append("%s: install-skill receipts exist only for the wheel v2 (%s) and the wheel v3 (%s); wheel sha256 %s is neither" % (
            label, WHEEL_V2_SHA256, WHEEL_V3_SHA256, wheel.get("sha256")))
    bundle = item["bundle"] if isinstance(item["bundle"], dict) else {}
    if bundle.get("pyz") != PYZ_SHA256 or bundle.get("skill") != SKILL_SHA256:
        found.append("%s: bundle pyz and skill hashes must be the bundle's (both wheels carry the same pyz and SKILL.md)" % label)
    if not _text(item["source"].get("card") if isinstance(item["source"], dict) else None):
        found.append("%s: source must name the card the receipt came from" % label)
    return found + _harness_rules(item, label)


def expected_status(receipt):
    """The only status a row may show: a pass needs the harness verdict PASS; INCOMPLETE is NOT RUN."""
    return STATUS_OF_VERDICT[receipt["harness"]["verdict"]]


def _row_rules(row, by_id, items):
    label = row.get("row_id", "?")
    found = _missing(row, ROW_KEYS, label)
    if found:
        return found
    if row["support_claim"] != "none":
        found.append("%s: support_claim must be the string \"none\", found %r" % (label, row["support_claim"]))
    if str(row["cpython"]).startswith("3.11"):
        found.append("%s: a sandbox interpreter (CPython 3.11) is never a row" % label)
    loading = row["host_skill_loading"]
    if not isinstance(loading, dict) or loading.get("status") != "NOT RUN":
        found.append("%s: host_skill_loading must be NOT RUN: installing a skill file proves installation only" % label)
    receipt = by_id.get(row["receipt"])
    shown = receipt["wheel"].get("sha256") if receipt is not None and isinstance(receipt.get("wheel"), dict) else None
    generation = GENERATION_OF_WHEEL.get(shown)
    if generation is not None and row["wheel_generation"] != generation:
        found.append("%s: wheel_generation %r must be %r, the generation of the wheel of %s" % (label, row["wheel_generation"], generation, row["receipt"]))
    if row["row_id"] != expected_row_id(row, row["wheel_generation"]):
        found.append("%s: row_id must be %s" % (label, expected_row_id(row, row["wheel_generation"])))
    if row["status"] not in FIELD_STATUSES:
        return found + ["%s: status %r is not one of %s" % (label, row["status"], ", ".join(FIELD_STATUSES))]
    if row["receipt"] is None:
        return found + ["%s: %s without a receipt" % (label, row["status"])]
    if receipt is None:
        return found + ["%s: unknown receipt %s" % (label, row["receipt"])]
    if (receipt["os"], receipt["arch"], receipt["cpython"], receipt["path"]) != (row["os"], row["arch"], row["cpython"], row["path"]):
        return found + ["%s: receipt %s does not describe this row (OS, arch, CPython and path must match)" % (label, receipt["id"])]
    expected = expected_status(receipt) if isinstance(receipt["harness"], dict) and receipt["harness"].get("verdict") in STATUS_OF_VERDICT else None
    if row["status"] != expected:
        found.append("%s: %s but %s records harness verdict %s; expected %s" % (
            label, row["status"], receipt["id"], receipt["harness"].get("verdict"), expected))
    scenarios = receipt["harness"].get("scenarios", {}) if isinstance(receipt["harness"], dict) else {}
    passed = sum(1 for state in scenarios.values() if state == "pass")
    if (row["scenarios_passed"], row["scenarios_total"]) != (passed, len(scenarios)):
        found.append("%s: scenarios %s/%s differ from %s (%d/%d)" % (label, row["scenarios_passed"], row["scenarios_total"], receipt["id"], passed, len(scenarios)))
    if row["status"] != "TESTED-PASS" and not _text(row["not_run_reason"]):
        found.append("%s: a row that is not TESTED-PASS needs a not_run_reason" % label)
    for key in ("recorded_by", "date_utc"):
        if not _text(row[key]):
            found.append("%s: %s must be stated" % (label, key))
    return found


def check(matrix, receipts):
    """All rule violations of `matrix` against `receipts` (both already parsed); [] means the rows equal the recorded receipts."""
    found = []
    if matrix.get("schema_version") != 1 or receipts.get("schema_version") != 1:
        found.append("schema_version must be 1 in both documents")
    ids = [item.get("id") for item in receipts["receipts"]]
    found += ["receipt id %s is not unique" % name for name in sorted({name for name in ids if ids.count(name) > 1})]
    items = []
    for item in receipts["receipts"]:
        problems = _receipt_rules(item)
        found += problems
        if not any("missing keys" in line for line in problems) and not any("harness scenarios must be exactly" in line for line in problems) and not any("harness missing keys" in line for line in problems):
            items.append(item)
    by_id = {item["id"]: item for item in items}
    row_ids = [row.get("row_id") for row in matrix["rows"]]
    found += ["row id %s is not unique" % name for name in sorted({name for name in row_ids if row_ids.count(name) > 1})]
    for row in matrix["rows"]:
        found += _row_rules(row, by_id, items)
    cited = {row.get("receipt") for row in matrix["rows"]}
    found += ["no row for receipt %s" % item["id"] for item in items if item["id"] not in cited]
    return found


def check_documents(docs_dir):
    """Parse both documents and return every violation, including a human table that is not the rendering of the JSON."""
    matrix, receipts = load_documents(docs_dir)
    found = check(matrix, receipts)
    text = read(os.path.join(docs_dir, MATRIX_DOC))
    if text.count(TABLE_BEGIN) != 1 or text.count(TABLE_END) != 1:
        return found + ["the install-skill table markers are missing from %s" % MATRIX_DOC]
    shown = text[text.index(TABLE_BEGIN) + len(TABLE_BEGIN):text.index(TABLE_END)].strip()
    try:
        rendered = render_table(matrix)
    except (KeyError, TypeError, AttributeError):
        return found + ["the install-skill table in %s cannot be rendered: a row is malformed" % MATRIX_DOC]
    if shown != rendered:
        found.append("the install-skill table in %s is not the rendering of the JSON block" % MATRIX_DOC)
    return found


def check_receipt_narrative(docs_dir):
    """Every receipt has a `### <id>` section whose first `Facts:` line is the rendering of its JSON."""
    _, receipts = load_documents(docs_dir)
    text = read(os.path.join(docs_dir, RECEIPTS_DOC))
    start, end = _section_bounds(text, RECEIPTS_HEADING)
    text = text[start:end]
    found = []
    for item in receipts["receipts"]:
        marker = "\n### %s\n" % item.get("id")
        if marker not in text:
            found.append("no section for receipt %s" % item.get("id"))
            continue
        body = text[text.index(marker) + len(marker):]
        following = re.search(r"^#{2,3} ", body, re.MULTILINE)
        body = body[:following.start()] if following else body
        lines = [line for line in body.splitlines() if line.startswith("Facts: ")]
        try:
            expected = render_fact_line(item)
        except (KeyError, TypeError, AttributeError):
            found.append("receipt %s: the Facts line cannot be rendered (malformed receipt)" % item.get("id"))
            continue
        if lines[:1] != [expected]:
            found.append("receipt %s: the Facts line differs from the JSON (expected %r)" % (item["id"], expected))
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
