"""Checker and renderers for the compatibility matrix and the recorded host receipts (P2.4c).

`docs/lifecycle/SUPPORT_MATRIX.md` holds one fenced JSON block (the rows) and a table that is a rendering of it.
`docs/lifecycle/RECORDED_HOST_RESULTS.md` holds one fenced JSON block (the receipts as received) and one `###` section per
receipt id. `check_documents` returns the list of rule violations; an empty list means the matrix equals the tested matrix:
a TESTED-PASS needs a PASS run of exactly that OS, architecture, interpreter and toolchain, and nothing else counts.

Standard library only. Run it as a file to print the rendered table.
"""

import json
import os
import re
import sys

MATRIX_DOC = "SUPPORT_MATRIX.md"
RECEIPTS_DOC = "RECORDED_HOST_RESULTS.md"
MATRIX_HEADING = "## 3. Machine-readable matrix"
RECEIPTS_HEADING = "## 3. Machine-readable receipts"
TABLE_BEGIN = "<!-- matrix-table:begin -->"
TABLE_END = "<!-- matrix-table:end -->"

LIFECYCLE_FIELDS = (
    ("install", "LG-FRESH"),
    ("repeat_install", "LG-IDEMPOTENT"),
    ("upgrade", "LG-UPGRADE"),
    ("interrupted_upgrade_recovery", "LG-INTERRUPT"),
    ("rollback", "LG-ROLLBACK"),
    ("uninstall", "LG-UNINSTALL"),
    ("checksum_verification", "LG-BUNDLE"),
)
FIELD_STATUSES = ("TESTED-PASS", "TESTED-FAIL", "NOT RUN")
SKILL_STATUSES = ("P1-B-PASS", "NOT RUN")
ROW_KEYS = (
    "row_id", "os", "os_version", "arch", "cpython", "implementation", "toolchain", "sqlite", "fts5", "pip", "run_verdict",
    "latest_receipt", "history", "package_install_lifecycle", "host_skill_loading", "bundle", "support_claim", "evidence",
    "not_run_reason", "date_utc", "recorded_by",
)
RECEIPT_KINDS = ("lifecycle-gate", "production-entry", "not-run", "host-handshake", "sandbox")
# Wheel generations. The wheel of the first four lifecycle runs (and of the macOS runs) is the "old wheel": it stays as history and is never
# described as current. The wheel v2 is the bundle of 2026-11-29 (the WV2 graph; receipts P2-L-v5-*): history as well. The wheel v3 / README
# bundle (REL-3; receipts P2-L-v6-*) is the current wheel.
OLD_WHEEL = "old wheel"
WHEEL_V2 = "wheel v2"
WHEEL_V3 = "wheel v3"
CURRENT_WHEEL = WHEEL_V3
OLD_WHEEL_SHA256 = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
WHEEL_V2_SHA256 = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
WHEEL_V3_SHA256 = "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
WHEEL_V2_RECEIPT_PREFIX = "P2-L-v5-"
WHEEL_V3_RECEIPT_PREFIX = "P2-L-v6-"
GENERATION_KINDS = ("lifecycle-gate", "production-entry")
HANDSHAKE_REQUIRED = tuple("B%d" % number for number in range(1, 12))


class DocumentError(Exception):
    """A document is missing its heading, its JSON block, or the block is not valid JSON."""


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def _section_bounds(text, heading):
    marker = "\n" + heading + "\n"
    start = text.find(marker)
    if start < 0:
        raise DocumentError("heading not found: %s" % heading)
    start += 1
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


def generation_of_receipt(receipt):
    """The wheel generation of a lifecycle receipt (None for kinds that describe no wheel)."""
    if receipt["kind"] not in GENERATION_KINDS:
        return None
    if str(receipt["id"]).startswith(WHEEL_V3_RECEIPT_PREFIX):
        return WHEEL_V3
    return WHEEL_V2 if str(receipt["id"]).startswith(WHEEL_V2_RECEIPT_PREFIX) else OLD_WHEEL


def render_table(matrix):
    header = ["Row", "OS / arch", "CPython", "Toolchain", "Run verdict"]
    header += [name.replace("_", " ").capitalize() for name, _ in LIFECYCLE_FIELDS]
    header += ["Host skill loading", "Support claim", "Wheel generation", "Latest receipt"]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    for row in matrix["rows"]:
        cells = [row["row_id"], "%s %s" % (row["os"], row["arch"]), row["cpython"], row["toolchain"], row["run_verdict"]]
        cells += [row["package_install_lifecycle"][name]["status"] for name, _ in LIFECYCLE_FIELDS]
        cells += [row["host_skill_loading"]["status"], row.get("support_claim", "(missing)"), row.get("wheel_generation"), row["latest_receipt"]]
        shown = ["`%s`" % _cell(cell) if index in (0, len(cells) - 1) else _cell(cell) for index, cell in enumerate(cells)]
        lines.append("| " + " | ".join(shown) + " |")
    return "\n".join(lines)


def render_fact_line(receipt):
    """The one `Facts:` line printed under each receipt heading; derived from the JSON so prose cannot drift from it."""
    kind = receipt["kind"]
    source = "source %s comment %s" % (receipt["source"]["card"], receipt["source"].get("comment") or "n/a")
    if kind == "lifecycle-gate":
        unit = receipt["unit"]
        counts = "LG-UNIT %s tests, %s failures, %s errors, %s skips" % (unit["tests"], unit["failures"], unit["errors"], unit["skips"])
        return "Facts: run %d, verdict %s (exit %s); %s %s; CPython %s; toolchain %s; pip %s; sqlite %s; %s; %s" % (
            receipt["run"], receipt["verdict"], receipt["exit_code"], receipt["os"], receipt["arch"], receipt["cpython"],
            receipt["toolchain"], _cell(receipt["pip"]), receipt["sqlite"], counts, source)
    if kind == "production-entry":
        checks = ", ".join("%s=%s" % item for item in receipt["checks"].items())
        return "Facts: run %d; %s %s; CPython %s; toolchain %s; %s; %s" % (
            receipt["run"], receipt["os"], receipt["arch"], receipt["cpython"], receipt["toolchain"], checks, source)
    if kind == "not-run":
        return "Facts: NOT RUN; %s %s; CPython %s; %s" % (receipt["os"], receipt["arch"], _cell(receipt["cpython"]), source)
    if kind == "host-handshake":
        criteria = receipt["criteria"]
        passed = "B1-B11 PASS" if all(criteria[name] == "PASS" for name in HANDSHAKE_REQUIRED) else "B1-B11 NOT ALL PASS"
        return "Facts: %s, B12 %s; Hermes %s; CPython %s; SQLite %s; %s %s; %s" % (
            passed, criteria["B12"], receipt["hermes_version"], receipt["cpython"], receipt["sqlite"], receipt["os"],
            receipt["arch"], source)
    return "Facts: sandbox only; verdict %s (exit %s); CPython %s; %s" % (receipt["verdict"], receipt["exit_code"], receipt["cpython"], source)


def _lifecycle(receipts):
    return [item for item in receipts if item["kind"] == "lifecycle-gate"]


def _key(item):
    return (item["os"], item["arch"], item["cpython"], item["toolchain"])


def describes(receipt, row):
    """True when `receipt` is evidence about exactly this row: same OS, architecture, interpreter and toolchain."""
    if receipt["kind"] == "lifecycle-gate":
        return _key(receipt) == _key(row)
    if receipt["kind"] == "not-run":
        return receipt["os"] == row["os"] and receipt["arch"] == row["arch"] and receipt.get("cpython") in (None, row["cpython"])
    return False


def _expected_status(receipt, check):
    state = receipt["checks"].get(check)
    if state == "pass" and receipt["verdict"] == "PASS":
        return "TESTED-PASS"
    if state == "fail":
        return "TESTED-FAIL"
    return "NOT RUN"


def _receipt_rules(receipt):
    found = []
    if receipt["kind"] not in RECEIPT_KINDS:
        found.append("receipt %s: unknown kind %r" % (receipt["id"], receipt["kind"]))
    if receipt["kind"] == "lifecycle-gate" and receipt["verdict"] == "PASS":
        for name, state in receipt["checks"].items():
            if state != "pass":
                found.append("receipt %s: verdict PASS but %s is %s" % (receipt["id"], name, state))
    shown = (receipt.get("bundle") or {}).get("wheel") if receipt["kind"] in GENERATION_KINDS else None
    if generation_of_receipt(receipt) == WHEEL_V2 and shown not in (None, WHEEL_V2_SHA256):
        found.append("receipt %s: a wheel v2 receipt carries the wheel hash %s, not %s" % (receipt["id"], shown, WHEEL_V2_SHA256))
    if generation_of_receipt(receipt) == WHEEL_V3 and shown not in (None, WHEEL_V3_SHA256):
        found.append("receipt %s: a wheel v3 receipt carries the wheel hash %s, not %s" % (receipt["id"], shown, WHEEL_V3_SHA256))
    if generation_of_receipt(receipt) == OLD_WHEEL and shown in (WHEEL_V2_SHA256, WHEEL_V3_SHA256):
        found.append("receipt %s: an old wheel receipt carries the hash of a later wheel" % receipt["id"])
    if generation_of_receipt(receipt) in (WHEEL_V2, WHEEL_V3) and receipt["kind"] == "lifecycle-gate" and receipt["verdict"] == "PASS" and shown is None:
        found.append("receipt %s: a PASS row of a numbered wheel must carry the bundle the gate built" % receipt["id"])
    return found


def _field_rules(row, name, check, field, by_id, latest_id):
    label = "%s: %s" % (row["row_id"], name)
    status = field.get("status")
    if status not in FIELD_STATUSES:
        return ["%s: status %r is not one of %s" % (label, status, ", ".join(FIELD_STATUSES))]
    if field.get("check") != check:
        return ["%s: check must be %s" % (label, check)]
    receipt_id = field.get("receipt")
    if receipt_id is None:
        return ["%s: %s without a receipt" % (label, status)]
    receipt = by_id.get(receipt_id)
    if receipt is None:
        return ["%s: unknown receipt %s" % (label, receipt_id)]
    found = []
    if receipt_id != latest_id:
        found.append("%s: receipt %s is not the row's latest receipt %s" % (label, receipt_id, latest_id))
    if not describes(receipt, row):
        return found + ["%s: receipt %s does not describe this row (OS, arch, interpreter and toolchain must match)" % (label, receipt_id)]
    if receipt["kind"] != "lifecycle-gate":
        if status != "NOT RUN":
            found.append("%s: %s from %s, which records no run" % (label, status, receipt_id))
        return found
    expected = _expected_status(receipt, check)
    if status != expected:
        found.append("%s: %s but %s records %s=%s with run verdict %s; expected %s" % (
            label, status, receipt_id, check, receipt["checks"].get(check), receipt["verdict"], expected))
    return found


def _skill_rules(row, by_id):
    label = "%s: host_skill_loading" % row["row_id"]
    loading = row["host_skill_loading"]
    status = loading.get("status")
    if status not in SKILL_STATUSES:
        return ["%s: status %r is not one of %s" % (label, status, ", ".join(SKILL_STATUSES))]
    if status == "NOT RUN":
        return []
    evidence = loading.get("evidence") or []
    if not evidence:
        return ["%s: P1-B-PASS without evidence" % label]
    found = []
    for receipt_id in evidence:
        receipt = by_id.get(receipt_id)
        if receipt is None:
            found.append("%s: unknown receipt %s" % (label, receipt_id))
        elif receipt["kind"] != "host-handshake":
            found.append("%s: %s is not a host handshake receipt (only P1 receipt B counts)" % (label, receipt_id))
        else:
            wanted = (row["os"], row["arch"], row["cpython"])
            if not any((cover["os"], cover["arch"], cover["cpython"]) == wanted for cover in receipt["covers"]):
                found.append("%s: P1-B-PASS but %s does not cover this row" % (label, receipt_id))
            weak = [name for name in HANDSHAKE_REQUIRED if receipt["criteria"].get(name) != "PASS"]
            if weak:
                found.append("%s: %s has no PASS for %s" % (label, receipt_id, ", ".join(weak)))
    return found


def _history_rules(row, own, latest_id):
    label = row["row_id"]
    found = []
    if latest_id != own[-1]["id"]:
        found.append("%s: latest_receipt %s is not the latest run %s" % (label, latest_id, own[-1]["id"]))
    if row["run_verdict"] != own[-1]["verdict"]:
        found.append("%s: run_verdict %s differs from %s (%s)" % (label, row["run_verdict"], own[-1]["id"], own[-1]["verdict"]))
    expected = [{"receipt": item["id"], "verdict": item["verdict"]} for item in own[:-1]]
    if row["history"] != expected:
        found.append("%s: history must list the earlier runs %s" % (label, expected))
    return found


def _bundle_rules(row, receipt):
    found = []
    for field, source in (("wheel_sha256_12", "wheel"), ("sdist_sha256_12", "sdist"), ("pyz_sha256_12", "pyz"), ("sums_sha256_12", "sums")):
        value, full = row["bundle"].get(field), (receipt.get("bundle") or {}).get(source)
        if value is not None and (full is None or not full.startswith(value)):
            found.append("%s: bundle.%s does not match %s" % (row["row_id"], field, receipt["id"]))
    return found


def _row_rules(row, by_id, all_receipts):
    missing = [key for key in ROW_KEYS if key not in row]
    if missing:
        return ["%s: missing keys %s" % (row.get("row_id", "?"), ", ".join(missing))]
    found = []
    label = row["row_id"]
    if row["support_claim"] != "none":
        found.append("%s: support_claim must be the string \"none\", found %r" % (label, row["support_claim"]))
    if str(row["cpython"]).startswith("3.11"):
        found.append("%s: a sandbox interpreter (CPython 3.11) is never a matrix row" % label)
    for receipt_id in row["evidence"]:
        receipt = by_id.get(receipt_id)
        if receipt is None:
            found.append("%s: unknown receipt %s in evidence" % (label, receipt_id))
        elif receipt["kind"] == "sandbox":
            found.append("%s: sandbox receipt %s cannot be matrix evidence" % (label, receipt_id))
    latest_id = row["latest_receipt"]
    if latest_id in by_id and generation_of_receipt(by_id[latest_id]) != row.get("wheel_generation"):
        found.append("%s: wheel_generation %r must be %r, the wheel generation of %s" % (
            label, row.get("wheel_generation"), generation_of_receipt(by_id[latest_id]), latest_id))
    if latest_id not in by_id:
        found.append("%s: unknown receipt %s as latest_receipt" % (label, latest_id))
    elif latest_id not in row["evidence"]:
        found.append("%s: latest_receipt %s is not listed in evidence" % (label, latest_id))
    own = sorted((item for item in _lifecycle(all_receipts) if _key(item) == _key(row)), key=lambda item: item["run"])
    if own:
        found += _history_rules(row, own, latest_id)
    elif latest_id in by_id and by_id[latest_id]["kind"] != "not-run":
        found.append("%s: row has no lifecycle receipt of its own; latest_receipt must be a not-run receipt" % label)
    elif row["run_verdict"] != "NOT RUN":
        found.append("%s: run_verdict must be NOT RUN without a receipt" % label)
    for name, check in LIFECYCLE_FIELDS:
        field = row["package_install_lifecycle"].get(name)
        found += ["%s: %s missing" % (label, name)] if field is None else _field_rules(row, name, check, field, by_id, latest_id)
    found += _skill_rules(row, by_id)
    statuses = [field.get("status") for field in row["package_install_lifecycle"].values()] + [row["host_skill_loading"].get("status")]
    if "NOT RUN" in statuses and not str(row["not_run_reason"] or "").strip():
        found.append("%s: not_run_reason must say why part of the row is NOT RUN" % label)
    if latest_id in by_id and by_id[latest_id]["kind"] == "lifecycle-gate":
        found += _bundle_rules(row, by_id[latest_id])
    return found


def check(matrix, receipts):
    """All rule violations of `matrix` against `receipts` (both already parsed); [] means the matrix equals the tested matrix."""
    found = []
    if matrix.get("schema_version") != 1 or receipts.get("schema_version") != 1:
        found.append("schema_version must be 1 in both documents")
    items = receipts["receipts"]
    by_id = {}
    for item in items:
        if item["id"] in by_id:
            found.append("receipt id %s is not unique" % item["id"])
        by_id[item["id"]] = item
        found += _receipt_rules(item)
    row_ids = [row.get("row_id") for row in matrix["rows"]]
    found += ["row id %s is not unique" % name for name in sorted({name for name in row_ids if row_ids.count(name) > 1})]
    for row in matrix["rows"]:
        found += _row_rules(row, by_id, items)
    keyed = [row for row in matrix["rows"] if all(key in row for key in ("os", "arch", "cpython", "toolchain"))]
    for item in _lifecycle(items):
        if _key(item) not in {_key(row) for row in keyed}:
            found.append("no matrix row for receipt %s" % item["id"])
    for item in items:
        if item["kind"] == "not-run" and not any(describes(item, row) for row in keyed):
            found.append("no matrix row for receipt %s" % item["id"])
    return found


def check_documents(docs_dir):
    """Parse both documents and return every violation, including a human table that is not the rendering of the JSON."""
    matrix, receipts = load_documents(docs_dir)
    found = check(matrix, receipts)
    text = read(os.path.join(docs_dir, MATRIX_DOC))
    if TABLE_BEGIN not in text or TABLE_END not in text:
        return found + ["the human table markers are missing from %s" % MATRIX_DOC]
    shown = text[text.index(TABLE_BEGIN) + len(TABLE_BEGIN):text.index(TABLE_END)].strip()
    if shown != render_table(matrix):
        found.append("the human table in %s is not the rendering of the JSON block" % MATRIX_DOC)
    return found


def check_receipt_narrative(docs_dir):
    """Every receipt has a `### <id>` section whose first `Facts:` line is the rendering of its JSON."""
    _, receipts = load_documents(docs_dir)
    text = read(os.path.join(docs_dir, RECEIPTS_DOC))
    found = []
    for item in receipts["receipts"]:
        generation = generation_of_receipt(item)
        marker = "\n### %s%s\n" % (item["id"], " (%s)" % OLD_WHEEL if generation == OLD_WHEEL else "")
        if marker not in text:
            if generation == OLD_WHEEL and "\n### %s\n" % item["id"] in text:
                found.append("receipt %s: the section heading must carry the label (%s)" % (item["id"], OLD_WHEEL))
            else:
                found.append("no section for receipt %s" % item["id"])
            continue
        body = text[text.index(marker) + len(marker):]
        following = re.search(r"^#{2,3} ", body, re.MULTILINE)
        body = body[:following.start()] if following else body
        lines = [line for line in body.splitlines() if line.startswith("Facts: ")]
        if lines[:1] != [render_fact_line(item)]:
            found.append("receipt %s: the Facts line differs from the JSON (expected %r)" % (item["id"], render_fact_line(item)))
        if generation is not None and "\nwheel_generation: %s" % generation not in "\n" + body:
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
