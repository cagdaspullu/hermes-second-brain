"""Guards for the documents of docs/processing other than the contract (card P3.1-5, decision D5).

Every rule is a pure function from document text to a list of problems, so it runs on the real document (no problems)
and on small deliberate corruptions of an in-memory copy (problems). The helpers that the host runbook asks the operator to
save (`probe.py`, `summarize_run.py`) are extracted from the runbook and run here on synthetic logs, so the document cannot
carry a helper that does not work. Standard library only; synthetic data only; nothing outside temporary directories is touched.
"""

import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

from sbprocessing.test_contract_doc import FORBIDDEN_PHRASES, forbidden_wording_problems

TESTS_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(TESTS_DIRECTORY))
DOCS_DIRECTORY = os.path.join(REPO_ROOT, "docs", "processing")
README, RUNBOOK, EVIDENCE, CONTRACT = (
    os.path.join(DOCS_DIRECTORY, name)
    for name in ("README.md", "HOST_EVIDENCE_RUNBOOK_P3_1.md", "P3_1_EVIDENCE.md", "PENDING_STATE_CONTRACT.md")
)
PENDING = "PENDING: host receipt"  # must no longer stand in any document of docs/processing (cards P3.1-6 and P3.1-7, D3)
HOST_NOT_YET = "HOST NOT YET"  # the level name that went with it
STALE_MARKERS = (PENDING, HOST_NOT_YET)
RECEIPT_ID = "t_e84d6518"  # the host card whose run 2 is the only source of the host cells
NON_CLAIM = "one interpreter x Linux x86_64 row; no support claim"  # the words every host PASS row ends with (D2)
RECEIPT_RAN_MOUNT = False  # receipt: real read-only mount NOT RUN (the only local image has CPython 3.11.18, below 3.12)
LEVEL_SANDBOX, LEVEL_HOST, LEVEL_NOT_RUN = "SANDBOX 3.11.18", "HOST LINUX x86_64", "NOT RUN"
LEVELS = (LEVEL_SANDBOX, LEVEL_HOST, LEVEL_NOT_RUN)
HEADER = ["claim", "evidence", "level", "note"]
RUNBOOK_HELPERS = ("probe.py", "summarize_run.py")  # saved by the operator into $WORK, not files of the repository

# (name, lower-case text that must occur in the claim cell of some row, the levels that row may have)
REQUIRED_CLAIMS = (
    ("changed source", "a changed source re-enters pending", (LEVEL_SANDBOX,)),
    ("unchanged refresh", "unchanged refresh writes nothing", (LEVEL_SANDBOX,)),
    ("fingerprint", "fingerprint equals the p1 index", (LEVEL_SANDBOX,)),
    ("state outside", "state lives outside the source", (LEVEL_SANDBOX,)),
    ("crash safety", "crash safety", (LEVEL_SANDBOX,)),
    ("real sigkill", "real sigkill", (LEVEL_SANDBOX,)),
    ("recover rebuild", "recover and rebuild", (LEVEL_SANDBOX,)),
    ("fail closed", "fails closed", (LEVEL_SANDBOX,)),
    ("source immutable", "source tree is left byte-identical", (LEVEL_SANDBOX,)),
    ("no network", "no network", (LEVEL_SANDBOX,)),
    ("packaging", "packaging neutrality", (LEVEL_SANDBOX,)),
    ("cpython 3.12.3", "cpython 3.12 or newer, interpreter 3.12.3", (LEVEL_HOST,)),
    ("cpython 3.14.9", "cpython 3.12 or newer, interpreter 3.14.9", (LEVEL_HOST,)),
    ("kill soak 3.12.3", "kill soak of 300 iterations, seeds 20261128 and 7, cpython 3.12.3", (LEVEL_HOST,)),
    ("kill soak 3.14.9", "kill soak of 300 iterations, seeds 20261128 and 7, cpython 3.14.9", (LEVEL_HOST,)),
    ("read-only mount", "real read-only mount", (LEVEL_NOT_RUN,)),
    ("macos", "macos arm64", (LEVEL_NOT_RUN,)),
    ("cpython 3.13", "cpython 3.13 on linux", (LEVEL_NOT_RUN,)),
    ("power loss", "power loss", (LEVEL_NOT_RUN,)),
)
NOT_RUN_ONLY_WORDS = ("macos", "power loss", "read-only mount", "cpython 3.13")
MOUNT_WORD = "read-only mount"
CLAIM_WORDS = re.compile(r"\b(PASS|PASSED|VERIFIED)\b", re.IGNORECASE)
PASS_WORD = re.compile(r"\bPASS\b")
RECEIPT_HEADING = "## 3. Host receipt"
DOES_NOT_SHOW_HEADING = "## 4. What this evidence does not show"
DOES_NOT_SHOW_TERMS = ("macos", "other cpython", "cpython 3.13", "power loss", "real read-only mount", "p3.2-p3.5", "support", "release")

# (label of the row in the receipt table of section 3, verdict, substrings of its counts cell): copied from receipt comment 544
RECEIPT_ROWS = (
    ("CPython 3.12.3: processing tests, -W error", "PASS", ("Ran 811", "OK", "skipped 8", "failures 0", "errors 0")),
    ("CPython 3.12.3: whole suite, -W error", "PASS", ("Ran 3266", "OK", "skipped 129", "failures 0", "errors 0")),
    ("CPython 3.12.3: whole suite, -v", "PASS", ("Ran 3266", "OK", "skipped 129")),
    ("CPython 3.12.3: long TMPDIR (166 chars), two modules", "PASS", ("21 OK", "40 OK", "skipped 0")),
    ("CPython 3.12.3: kill soak, seed 20261128, 300 iterations", "PASS", ("killed 123", "completed 177", "valid 300", "ok")),
    ("CPython 3.12.3: kill soak, seed 7, 300 iterations", "PASS", ("killed 130", "completed 170", "valid 300", "ok")),
    ("CPython 3.14.9 (uv-managed): processing tests, -W error", "PASS", ("Ran 811", "OK", "skipped 8")),
    ("CPython 3.14.9 (uv-managed): whole suite, -W error", "PASS", ("Ran 3266", "OK", "skipped 125", "failures 0", "errors 0")),
    ("CPython 3.14.9 (uv-managed): whole suite, -v", "PASS", ("Ran 3266", "OK", "skipped 125")),
    ("CPython 3.14.9 (uv-managed): long TMPDIR (166 chars), two modules", "PASS", ("21 OK", "40 OK")),
    ("CPython 3.14.9 (uv-managed): kill soak, seed 20261128, 300 iterations", "PASS", ("killed 125", "completed 175", "valid 300", "ok")),
    ("CPython 3.14.9 (uv-managed): kill soak, seed 7, 300 iterations", "PASS", ("killed 129", "completed 171", "valid 300", "ok")),
    ("Real read-only mount", "NOT RUN", ()),
    ("CPython 3.13 on Linux", "NOT RUN", ()),
    ("macOS arm64", "NOT RUN", ()),
    ("Power loss", "NOT RUN", ()),
)
# (text of a claim cell in lower case, pieces of its note cell): the counts of the claim rows, copied from receipt comment 544
CLAIM_ROW_COUNTS = (
    ("interpreter 3.12.3", ("`Ran 811`, OK, skipped 8", "`Ran 3266`, OK, skipped 129", "21 OK and 40 OK")),
    ("interpreter 3.14.9", ("`Ran 811`, OK, skipped 8", "`Ran 3266`, OK, skipped 125", "21 OK and 40 OK")),
    ("seeds 20261128 and 7, cpython 3.12.3", ("seed 20261128 killed 123, completed 177, states valid 300, ok", "seed 7 killed 130, completed 170, states valid 300, ok")),
    ("seeds 20261128 and 7, cpython 3.14.9", ("seed 20261128 killed 125, completed 175, states valid 300, ok", "seed 7 killed 129, completed 171, states valid 300, ok")),
)
HOST_FACTS = ("3.12.3", "3.14.9", RECEIPT_ID)  # what README and contract 15.5 must name (card P3.1-7, D1 and D2)
NOT_RUN_SUBJECTS = ("3.13", "macos arm64", "power loss", "read only mount")  # compared in lower case with the hyphen read as a space
NOT_RUN_LIST = "NOT RUN: a real read-only mount, CPython 3.13 on Linux, macOS arm64, power loss"  # the four rows, as the README says them
STALE_PHRASES = (
    re.compile(r"Not\s+run\s+yet", re.IGNORECASE),  # \s: the documents are wrapped, and the old README broke the line inside the phrase
    re.compile(r"CPython\s+3\.12\s+(?:and|or)\s+newer.{0,160}?NOT\s+RUN", re.IGNORECASE | re.DOTALL),
)
RECONCILIATION_TERMS = (  # lower case; what section 4 says about the count difference, as the card t_6dad261b found it (PARTIAL)
    "t_6dad261b", "lifecycle.test_lifecycle_gate_end_to_end", "host 7, sandbox 19", "setupclass", "inferred",
    "sbprocessing.test_evidence_doc", "host 30, sandbox 38", "not explained",
)
FINAL_RUN_MARKER = "At the card P3.1-7"  # the bullet of section 2 that quotes the real final run of the documentation card
LINK = re.compile(r"\[[^\]]*\]\(([^)#]+)(?:#[^)]*)?\)")
PY_TOKEN = re.compile(r"`([\w./-]+\.py)`")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def all_doc_paths():
    return sorted(glob.glob(os.path.join(DOCS_DIRECTORY, "*.md")))


def split_row(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


# ---- the claims table ------------------------------------------------------------------------------------------------

def claim_rows(text):
    """(header cells, [row cells]) of the first table of the document whose header starts with `| claim |`."""
    lines = text.split("\n")
    starts = [index for index, line in enumerate(lines) if line.startswith("| claim |")]
    if not starts:
        return None, []
    rows = []
    for line in lines[starts[0] + 2:]:
        if not line.startswith("|"):
            break
        rows.append(split_row(line))
    return split_row(lines[starts[0]]), rows


def claim_table_problems(text):
    header, rows = claim_rows(text)
    if header is None:
        return ["the claims table is missing"]
    problems = [] if header == HEADER else ["header is %r, expected %r" % (header, HEADER)]
    for row in rows:
        if len(row) != len(HEADER):
            problems.append("row %r has %d cells, expected %d" % (row[0], len(row), len(HEADER)))
        elif not all(cell for cell in row):
            problems.append("row %r has an empty cell" % row[0])
        elif row[2] not in LEVELS:
            problems.append("row %r has the level %r" % (row[0], row[2]))
    claims = [row[0].lower() for row in rows if row]
    for name, needle, _levels in REQUIRED_CLAIMS:
        if not any(needle in claim for claim in claims):
            problems.append("no row for the claim %r" % name)
    return problems


def table_rows(text):
    """The cells of every row of every table of the document; the separator rows are left out."""
    rows = []
    for line in text.split("\n"):
        if line.startswith("|") and not set(line) <= set("|-: "):
            rows.append(split_row(line))
    return rows


def host_row_problems(text):
    """Every claim has its decided level; a host row names the receipt; a macOS, power-loss or 3.13 row stays NOT RUN."""
    _header, rows = claim_rows(text)
    problems = []
    for row in rows:
        if len(row) != len(HEADER):
            continue
        claim, evidence, level, note = row
        lowered = claim.lower()
        for name, needle, allowed in REQUIRED_CLAIMS:
            if needle in lowered and level not in allowed:
                problems.append("row %r has the level %r, expected one of %r" % (claim, level, allowed))
        if level == LEVEL_HOST and RECEIPT_ID not in evidence:
            problems.append("host row %r does not name the receipt %r in its evidence cell" % (claim, RECEIPT_ID))
        if any(word in lowered for word in NOT_RUN_ONLY_WORDS) and level != LEVEL_NOT_RUN:
            problems.append("row %r must be NOT RUN" % claim)
    return problems


def stale_marker_problems(text):
    """No document may still wait for a receipt: neither literal marker stands anywhere (cards P3.1-6 and P3.1-7)."""
    return ["the literal %r still appears %d times" % (marker, text.count(marker)) for marker in STALE_MARKERS if marker in text]


def stale_phrase_problems(text):
    """The wording that said the host runs had not happened is gone (card P3.1-7, D3c)."""
    return ["the stale wording %r stands" % match.group(0) for pattern in STALE_PHRASES for match in pattern.finditer(text)]


def contains_count(cell, piece):
    """The piece stands in the cell and no digit touches it, so `Ran 81` is not found in `Ran 811`."""
    return re.search(r"(?<!\d)%s(?!\d)" % re.escape(piece), cell) is not None


def claim_row_count_problems(text):
    """The four host claim rows carry the counts of the receipt (card P3.1-7, D3e); section 3 has its own rule."""
    _header, rows = claim_rows(text)
    problems = []
    for needle, pieces in CLAIM_ROW_COUNTS:
        found = [row for row in rows if len(row) == len(HEADER) and needle in row[0].lower()]
        if len(found) != 1:
            problems.append("%d claim rows have %r in their claim cell, expected 1" % (len(found), needle))
            continue
        problems.extend("claim row %r lacks %r in its note cell" % (needle, piece) for piece in pieces if not contains_count(found[0][3], piece))
    return problems


def host_pass_problems(text):
    """Every table row that says PASS (any table) names the receipt and ends with the non-claim words."""
    problems = []
    for row in table_rows(text):
        line = " | ".join(row)
        if not PASS_WORD.search(line):
            continue
        if RECEIPT_ID not in line:
            problems.append("row %r says PASS without naming the receipt %r" % (row[0], RECEIPT_ID))
        if not row[-1].endswith(NON_CLAIM):
            problems.append("row %r says PASS and does not end with %r" % (row[0], NON_CLAIM))
    return problems


def not_run_row_problems(text, receipt_ran_mount=RECEIPT_RAN_MOUNT):
    """No PASS or VERIFIED on a macOS, power-loss or CPython 3.13 row; on the mount row only if the receipt ran the mount."""
    problems = []
    for row in table_rows(text):
        subject, line = row[0].lower(), " | ".join(row)
        if not CLAIM_WORDS.search(line):
            continue
        if any(word in subject for word in ("macos", "power loss", "cpython 3.13")):
            problems.append("row %r says PASS or VERIFIED" % row[0])
        if MOUNT_WORD in subject and not receipt_ran_mount:
            problems.append("read-only mount row %r says PASS or VERIFIED, but the receipt did not run the mount test" % row[0])
    return problems


def section_of(text, heading):
    found = re.search(r"^%s.*?$(.*?)(?=^## |\Z)" % re.escape(heading), text, re.MULTILINE | re.DOTALL)
    return None if found is None else found.group(1)


def receipt_table_problems(text):
    """The receipt table of section 3 has one row per receipt row, with its verdict and the counts of comment 544."""
    section = section_of(text, RECEIPT_HEADING)
    if section is None:
        return ["the section %r is missing" % RECEIPT_HEADING]
    rows = [row for row in table_rows(section) if len(row) == 4]
    problems = []
    for label, verdict, counts in RECEIPT_ROWS:
        found = [row for row in rows if row[0] == label]
        if len(found) != 1:
            problems.append("the receipt table has %d rows labelled %r, expected 1" % (len(found), label))
            continue
        if found[0][1] != verdict:
            problems.append("row %r has the verdict %r, expected %r" % (label, found[0][1], verdict))
        problems.extend("row %r lacks %r in its counts cell" % (label, piece) for piece in counts if not contains_count(found[0][2], piece))
    return problems


def does_not_show_problems(text):
    section = section_of(text, DOES_NOT_SHOW_HEADING)
    if section is None:
        return ["the section %r is missing" % DOES_NOT_SHOW_HEADING]
    lowered = section.lower()
    return ["the section %r does not mention %r" % (DOES_NOT_SHOW_HEADING, term) for term in DOES_NOT_SHOW_TERMS if term not in lowered]


def reconciliation_problems(text):
    """Section 4 says what card t_6dad261b found about 811/3266 against 819/3286, and no longer says nothing was reconciled."""
    section = section_of(text, DOES_NOT_SHOW_HEADING)
    if section is None:
        return ["the section %r is missing" % DOES_NOT_SHOW_HEADING]
    lowered = section.lower()
    problems = ["the section %r does not state %r" % (DOES_NOT_SHOW_HEADING, term) for term in RECONCILIATION_TERMS if term not in lowered]
    if "does not reconcile" in lowered:
        problems.append("the section still says that the document does not reconcile the counts")
    return problems


def final_run_problems(text):
    """Section 2 has the bullet of this card with a processing run and a whole run, each with its `Ran N tests` and skipped lines."""
    section = section_of(text, "## 2. Sandbox numbers")
    bullets = [] if section is None else [line for line in section.split("\n") if line.startswith("- " + FINAL_RUN_MARKER)]
    if len(bullets) != 1:
        return ["section 2 has %d bullets starting with %r, expected 1" % (len(bullets), FINAL_RUN_MARKER)]
    ran, skipped = re.findall(r"Ran \d+ tests in \d+(?:\.\d+)?s", bullets[0]), re.findall(r"OK \(skipped=\d+\)", bullets[0])
    return [] if len(ran) == 2 and len(skipped) == 2 else ["the bullet of %r quotes %d `Ran N tests in Ns` and %d `OK (skipped=N)` lines, expected 2 and 2" % (FINAL_RUN_MARKER, len(ran), len(skipped))]


def evidence_numbers_problems(text):
    """The sandbox section quotes real `Ran N tests` lines and the skipped counts."""
    problems = []
    if len(re.findall(r"Ran \d+ tests? in \d+(?:\.\d+)?s", text)) < 3:
        problems.append("fewer than three quoted `Ran N tests in Ns` lines (whole suite before, processing tests, whole suite after)")
    if not re.search(r"OK \(skipped=\d+\)", text):
        problems.append("no quoted `OK (skipped=N)` line")
    if "CPython 3.11.18" not in text or "SQLite 3.46.1" not in text:
        problems.append("the sandbox interpreter and SQLite versions are not stated")
    return problems


# ---- all documents ---------------------------------------------------------------------------------------------------

def bare_name_homes(name):
    """A module named without a directory is in tests/sbprocessing (above) or somewhere in the package."""
    return glob.glob(os.path.join(REPO_ROOT, "processing", "sb_processing", "**", name), recursive=True)


def referenced_file_problems(text, document_directory):
    problems = []
    for token in PY_TOKEN.findall(text):
        if token in RUNBOOK_HELPERS:
            continue
        candidates = [os.path.join(REPO_ROOT, token)] if "/" in token else [os.path.join(TESTS_DIRECTORY, token)] + bare_name_homes(token)
        if not any(os.path.isfile(candidate) for candidate in candidates):
            problems.append("names %s, which does not exist" % token)
    for target in LINK.findall(text):
        if re.match(r"[a-z]+:", target):
            continue
        if not os.path.exists(os.path.normpath(os.path.join(document_directory, target))):
            problems.append("links to %s, which does not exist" % target)
    return problems


# ---- the README ------------------------------------------------------------------------------------------------------

README_HEADINGS = (
    "## What it is", "## What P3.1 delivers", "## What P3.1 does NOT deliver", "## Library surface", "## Running the tests",
    "## Reading the evidence document", "## Ownership", "## Documents",
)
README_TERMS = (
    "P3.2-P3.5", "not released", "sb_processing.composition.build_processing", "no CLI",
    "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:installer:tests python3 -B -W error -m unittest discover -s tests/sbprocessing -t tests -v",
    "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:installer:tests python3 -B -W error -m unittest discover -s tests -t tests",
    "PENDING_STATE_CONTRACT.md", "HOST_EVIDENCE_RUNBOOK_P3_1.md", "P3_1_EVIDENCE.md",
    "$XDG_STATE_HOME/second-brain", "SECOND_BRAIN_TEST_RO_SOURCE", "no support claim", "no release claim",
    "SANDBOX 3.11.18", "HOST LINUX x86_64", "one interpreter x Linux x86_64 row", NOT_RUN_LIST,
)


def readme_problems(text):
    problems = ["missing heading %r" % heading for heading in README_HEADINGS if heading not in text]
    problems.extend("missing %r" % term for term in README_TERMS if term not in text)
    return problems


# ---- README and contract section 15.5 say what the evidence says (card P3.1-7) ---------------------------------------------

def clauses(text):
    """The text in lower case, hyphens read as spaces, cut at bullets, blank lines, semicolons and sentence ends."""
    blocks = re.split(r"\n\s*\n|\n- ", text)
    return [clause.replace("-", " ").lower() for block in blocks for clause in re.split(r";|\.\s", " ".join(block.split()))]


def host_fact_problems(text, label):
    return ["%s does not mention %r" % (label, fact) for fact in HOST_FACTS if fact not in text]


def not_run_problems(text, label):
    """Each subject that was not run is said NOT RUN in some clause, and no clause that names it says PASS or VERIFIED."""
    parts = clauses(text)
    problems = []
    for subject in NOT_RUN_SUBJECTS:
        mentioning = [part for part in parts if subject in part]
        if not any("not run" in part for part in mentioning):
            problems.append("%s does not say NOT RUN for %r" % (label, subject))
        problems.extend("%s says PASS or VERIFIED in the same clause as %r" % (label, subject) for part in mentioning if CLAIM_WORDS.search(part))
    return problems


def readme_statement_problems(text):
    return host_fact_problems(text, "the README") + not_run_problems(text, "the README") + stale_phrase_problems(text)


def open_items_section(text):
    found = re.search(r"^### 15\.5 .*?$(.*?)(?=^#{2,3} |\Z)", text, re.MULTILINE | re.DOTALL)
    return None if found is None else found.group(1)


def contract_statement_problems(text):
    """Section 15.5 alone names the receipt and says NOT RUN where it applies; no stale wording stands anywhere in the contract."""
    section = open_items_section(text)
    if section is None:
        return ["the contract has no section 15.5"]
    return host_fact_problems(section, "contract 15.5") + not_run_problems(section, "contract 15.5") + stale_phrase_problems(text)


# ---- the runbook -----------------------------------------------------------------------------------------------------

RUNBOOK_TERMS = (
    "For the trusted orchestrator `default`", "Linux x86_64", "no support claim", "Never mark a result PASS by hand",
    "No repository writes", "No network access", "HOME", "TMPDIR",
    "python3.12", "python3.13", "python3.14", "uv python list --only-installed",
    "sha256sum --quiet -c docs/lifecycle/P1_BASELINE.sha256",
    "discover -s tests/sbprocessing -t tests -v", "discover -s tests -t tests",
    "-m unittest", "-B -W error", "PYTHONPATH=src:installer:tests",
    "-m sbprocessing.kill_soak --iterations 300 --seed", "20261128", "SEED in 20261128 7",
    "SECOND_BRAIN_TEST_RO_SOURCE", "test_read_only_mount.py", "test_os_read_only_boundary.py",
    "--network none", "--pull=never", ":ro",
    "stat -f -c %T", "python -VV", "sqlite",
    "RECEIPT P", "kanban_complete(summary, metadata)", "sha256sum -- *", "agent-output folder",
    "power loss", "macOS arm64", "NOT RUN", "toolchain findings", "[RECOVERY]",
)
RUNBOOK_HEADINGS = (
    "## 1. Preconditions and variables", "## 2. Host facts and interpreter candidates", "## 3. Copy the worktree",
    "## 4. The command prefix", "## 5. Per interpreter: tests and soak", "## 6. Real read-only mount",
    "## 7. Receipt and where to post it", "## 8. FAIL, INCOMPLETE and refusals", "## 9. Cleanup", "## 10. Limits of this evidence",
)


def runbook_problems(text):
    problems = ["missing heading %r" % heading for heading in RUNBOOK_HEADINGS if heading not in text]
    problems.extend("missing %r" % term for term in RUNBOOK_TERMS if term not in text)
    receipt = text.split("RECEIPT P (processing module P3.1)", 1)[-1]
    if not receipt.rstrip().split("\n")[0:1] or "statement: no support claim." not in text:
        problems.append("the receipt template does not end with the no-support-claim statement")
    for row in ("power loss | NOT RUN", "macOS arm64 | NOT RUN"):
        if row not in text:
            problems.append("the receipt template lacks the row %r" % row)
    return problems


def helper_source(text, name):
    """The fenced block that follows 'Save this helper to `$WORK/<name>`'."""
    found = re.search(r"Save this helper to `\$WORK/%s`.*?\n```\n(.*?)\n```\n" % re.escape(name), text, re.DOTALL)
    return None if found is None else found.group(1) + "\n"


def all_document_problems(path):
    text = read(path)
    return forbidden_wording_problems(text) + referenced_file_problems(text, os.path.dirname(path))


# ---- tests -----------------------------------------------------------------------------------------------------------

class EvidenceDocumentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(EVIDENCE)

    def test_every_row_has_all_four_cells_a_known_level_and_every_required_claim_has_a_row(self):
        self.assertEqual([], claim_table_problems(self.text))
        self.assertGreaterEqual(len(claim_rows(self.text)[1]), len(REQUIRED_CLAIMS))

    def test_every_host_row_names_the_receipt_and_the_levels_are_the_decided_ones(self):
        self.assertEqual([], host_row_problems(self.text))
        _header, rows = claim_rows(self.text)
        host_rows = [row for row in rows if row[2] == LEVEL_HOST]
        self.assertEqual(4, len(host_rows))
        self.assertTrue(all(RECEIPT_ID in row[1] for row in host_rows))

    def test_no_stale_host_marker_remains(self):
        self.assertEqual([], stale_marker_problems(self.text))

    def test_the_four_host_claim_rows_carry_the_counts_of_the_receipt(self):
        self.assertEqual([], claim_row_count_problems(self.text))

    def test_the_count_difference_to_the_sandbox_is_stated_as_the_reconciliation_card_found_it(self):
        self.assertEqual([], reconciliation_problems(self.text))

    def test_section_2_quotes_the_real_final_run_of_the_documentation_card(self):
        self.assertEqual([], final_run_problems(self.text))

    def test_every_host_pass_row_names_the_receipt_and_ends_with_the_non_claim_words(self):
        self.assertEqual([], host_pass_problems(self.text))
        passing = [row for row in table_rows(self.text) if PASS_WORD.search(" | ".join(row))]
        self.assertGreaterEqual(len(passing), 4 + 12)  # four claim rows and twelve receipt rows

    def test_no_pass_or_verified_on_a_macos_power_loss_or_cpython_3_13_row_and_the_mount_row_only_if_the_receipt_ran_it(self):
        self.assertFalse(RECEIPT_RAN_MOUNT)
        self.assertEqual([], not_run_row_problems(self.text))

    def test_the_receipt_table_carries_the_verdicts_and_counts_of_the_receipt(self):
        self.assertEqual([], receipt_table_problems(self.text))

    def test_the_document_says_what_the_evidence_does_not_show(self):
        self.assertEqual([], does_not_show_problems(self.text))

    def test_the_sandbox_numbers_are_quoted_from_real_runs(self):
        self.assertEqual([], evidence_numbers_problems(self.text))

    def test_the_levels_of_the_required_claims_are_the_decided_ones(self):
        _header, rows = claim_rows(self.text)
        for name, needle, allowed in REQUIRED_CLAIMS:
            matching = [row for row in rows if needle in row[0].lower()]
            with self.subTest(claim=name):
                self.assertTrue(matching)
                self.assertTrue(all(row[2] in allowed for row in matching), matching)


class EveryDocumentTest(unittest.TestCase):
    def test_the_four_documents_exist(self):
        for path in (README, RUNBOOK, EVIDENCE, CONTRACT):
            with self.subTest(path=os.path.basename(path)):
                self.assertTrue(os.path.isfile(path))

    def test_no_document_of_docs_processing_has_support_or_release_wording_names_a_missing_file_or_links_to_one(self):
        paths = all_doc_paths()
        self.assertGreaterEqual(len(paths), 4)
        for path in paths:
            with self.subTest(document=os.path.basename(path)):
                self.assertEqual([], all_document_problems(path))

    def test_no_document_of_docs_processing_carries_a_stale_host_marker(self):
        paths = all_doc_paths()
        self.assertGreaterEqual(len(paths), 4)
        for path in paths:
            with self.subTest(document=os.path.basename(path)):
                self.assertEqual([], stale_marker_problems(read(path)))

    def test_every_test_module_named_in_the_documents_exists(self):
        named = set()
        for path in all_doc_paths():
            named.update(token for token in PY_TOKEN.findall(read(path)) if token.startswith("test_"))
        self.assertGreaterEqual(len(named), 25)
        self.assertEqual([], sorted(name for name in named if not os.path.isfile(os.path.join(TESTS_DIRECTORY, name))))


class ReadmeAndRunbookTest(unittest.TestCase):
    def test_the_readme_has_its_sections_commands_links_and_non_claims(self):
        self.assertEqual([], readme_problems(read(README)))

    def test_the_readme_names_the_receipt_and_its_two_interpreters_and_says_not_run_where_nothing_ran(self):
        self.assertEqual([], readme_statement_problems(read(README)))

    def test_contract_section_15_5_names_the_receipt_and_its_two_interpreters_and_says_not_run_where_nothing_ran(self):
        self.assertEqual([], contract_statement_problems(read(CONTRACT)))

    def test_the_runbook_has_every_required_step_command_and_statement(self):
        self.assertEqual([], runbook_problems(read(RUNBOOK)))

    def test_the_commands_of_the_runbook_are_accepted_by_the_soak_and_the_documents_name_the_same_numbers(self):
        from sbprocessing import kill_soak

        with tempfile.TemporaryDirectory() as scratch:
            options = kill_soak.parse_arguments(["--iterations", "300", "--seed", "20261128", "--out", os.path.join(scratch, "soak")])
            self.assertEqual((300, 20261128), (options.iterations, options.seed))
            options = kill_soak.parse_arguments(["--iterations", "300", "--seed", "7", "--out", os.path.join(scratch, "soak7")])
            self.assertEqual((300, 7), (options.iterations, options.seed))
        runbook = read(RUNBOOK)
        self.assertIn("--iterations 300", runbook)
        self.assertEqual(1, len(re.findall(r"SEED in 20261128 7", runbook)))
        self.assertEqual(1, len(re.findall(r"kill soak seed 20261128 x 300", runbook)))
        self.assertEqual(1, len(re.findall(r"kill soak seed 7 x 300", runbook)))

    def test_the_read_only_variable_and_test_files_the_runbook_names_are_those_of_the_tests(self):
        from sbprocessing import test_read_only_mount

        self.assertIn(test_read_only_mount.RO_SOURCE_VARIABLE, read(RUNBOOK))
        self.assertIn(test_read_only_mount.HOST_CLASS, read(RUNBOOK))
        self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "tests", "security", "test_os_read_only_boundary.py")))


class RunbookHelperTest(unittest.TestCase):
    """The helpers the runbook tells the operator to save are extracted from the document and run on synthetic input."""

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.directory = cls.temporary.name
        for name in RUNBOOK_HELPERS:
            source = helper_source(read(RUNBOOK), name)
            assert source, "the runbook has no helper %s" % name
            with open(os.path.join(cls.directory, name), "w", encoding="utf-8") as handle:
                handle.write(source)

    def run_script(self, name, *arguments):
        completed = subprocess.run([sys.executable, "-B", os.path.join(self.directory, name), *arguments], capture_output=True, text=True, timeout=60, cwd=self.directory)
        return completed

    def summary(self, mode, log_text, exit_status, *extra):
        log, exit_file = os.path.join(self.directory, mode + ".log"), os.path.join(self.directory, mode + ".exit")
        with open(log, "w", encoding="utf-8") as handle:
            handle.write(log_text)
        with open(exit_file, "w", encoding="utf-8") as handle:
            handle.write("exit=%d\n" % exit_status)
        completed = self.run_script("summarize_run.py", mode, log, exit_file, *extra)
        self.assertEqual(0, completed.returncode, completed.stderr)
        return json.loads(completed.stdout)

    def test_the_probe_prints_the_facts_of_the_interpreter_and_no_path(self):
        import platform
        import sqlite3

        completed = self.run_script("probe.py")
        self.assertEqual(0, completed.returncode, completed.stderr)
        facts = dict(line.split(": ", 1) for line in completed.stdout.strip().split("\n"))
        self.assertEqual(platform.python_implementation(), facts["implementation"])
        self.assertEqual(platform.python_version(), facts["version"])
        self.assertEqual(sqlite3.sqlite_version, facts["sqlite"])
        self.assertEqual("yes" if sys.version_info >= (3, 12) and platform.python_implementation() == "CPython" else "no", facts["eligible"])
        self.assertEqual(16, len(facts["identity"]))
        self.assertNotIn(os.path.dirname(os.path.realpath(sys.executable)), completed.stdout)

    def test_a_clean_run_is_a_pass_with_its_counts_and_a_skipped_test_keeps_its_reason(self):
        log = textwrap.dedent("""\
            test_a (pkg.mod.Case.test_a) ... ok
            test_b (pkg.mod.Case.test_b) ... skipped 'needs a real mount'

            ----------------------------------------------------------------------
            Ran 2 tests in 0.010s

            OK (skipped=1)
            """)
        result = self.summary("unittest", log, 0)
        self.assertEqual(("PASS", 2, 1, "OK"), (result["verdict"], result["ran"], result["skipped"], result["status"]))
        self.assertEqual([{"test": "test_b (pkg.mod.Case.test_b)", "reason": "needs a real mount"}], result["skip_reasons"])

    def test_a_failure_is_a_fail_and_is_named(self):
        log = "=" * 70 + "\nFAIL: test_x (pkg.mod.Case.test_x)\n" + "-" * 70 + "\nTraceback (most recent call last):\nAssertionError: 1 != 2\n\n" + "-" * 70 + "\nRan 3 tests in 0.1s\n\nFAILED (failures=1)\n"
        result = self.summary("unittest", log, 1)
        self.assertEqual("FAIL", result["verdict"])
        self.assertEqual([{"kind": "FAIL", "test": "test_x (pkg.mod.Case.test_x)", "toolchain": False}], result["failed_tests"])

    def test_only_toolchain_failures_make_the_row_incomplete_and_any_other_failure_keeps_it_a_fail(self):
        toolchain = "=" * 70 + "\nERROR: test_gate (pkg.mod.Case.test_gate)\n" + "-" * 70 + "\nTraceback (most recent call last):\nModuleNotFoundError: No module named 'setuptools'\n\n"
        other = "=" * 70 + "\nFAIL: test_y (pkg.mod.Case.test_y)\n" + "-" * 70 + "\nAssertionError\n\n"
        self.assertEqual("INCOMPLETE", self.summary("unittest", toolchain + "-" * 70 + "\nRan 2 tests in 0.1s\n\nFAILED (errors=1)\n", 1)["verdict"])
        self.assertEqual("FAIL", self.summary("unittest", toolchain + other + "-" * 70 + "\nRan 3 tests in 0.1s\n\nFAILED (failures=1, errors=1)\n", 1)["verdict"])

    def test_a_pass_needs_both_an_ok_line_and_exit_status_zero_and_a_log_without_summary_is_incomplete(self):
        ok_log = "-" * 70 + "\nRan 1 test in 0.1s\n\nOK\n"
        self.assertEqual("FAIL", self.summary("unittest", ok_log, 1)["verdict"])
        self.assertEqual("FAIL", self.summary("unittest", "-" * 70 + "\nRan 1 test in 0.1s\n\nFAILED (failures=1)\n", 0)["verdict"])
        self.assertEqual("INCOMPLETE", self.summary("unittest", "Traceback (most recent call last):\nImportError\n", 1)["verdict"])
        self.assertEqual("INCOMPLETE", self.summary("unittest", "", 0)["verdict"])

    def test_the_summary_reads_a_real_unittest_log_of_this_interpreter(self):
        test_source = textwrap.dedent("""\
            import unittest

            class Case(unittest.TestCase):
                def test_pass(self):
                    pass

                @unittest.skip("a real reason")
                def test_skip(self):
                    pass

                def test_fail(self):
                    self.fail("boom")
            """)
        with open(os.path.join(self.directory, "real_case.py"), "w", encoding="utf-8") as handle:
            handle.write(test_source)
        completed = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", "real_case"], capture_output=True, text=True, timeout=60, cwd=self.directory)
        result = self.summary("unittest", completed.stdout + completed.stderr, completed.returncode)
        self.assertEqual(("FAIL", 3, 1, 1), (result["verdict"], result["ran"], result["skipped"], result["failures"]))
        self.assertEqual(["test_fail (real_case.Case.test_fail)"], [item["test"] for item in result["failed_tests"]])
        self.assertEqual("a real reason", result["skip_reasons"][0]["reason"])

    def test_the_soak_verdict_needs_ok_the_expected_iterations_and_exit_status_zero(self):
        held = json.dumps({"iterations": 300, "killed": 120, "completed_before_kill": 180, "states_found_valid": 300, "recoveries_by_action": {"none": 300}, "final_equals_reference": True, "python": "3.12.3", "ok": True}) + "\n"
        self.assertEqual("PASS", self.summary("soak", held, 0, "300")["verdict"])
        self.assertEqual("FAIL", self.summary("soak", held, 1, "300")["verdict"])
        self.assertEqual("FAIL", self.summary("soak", held, 0, "301")["verdict"])
        self.assertEqual("FAIL", self.summary("soak", held.replace("true", "false"), 1, "300")["verdict"])
        self.assertEqual("FAIL", self.summary("soak", "Traceback\n", 2, "300")["verdict"])
        self.assertEqual("FAIL", self.summary("soak", "", 0, "300")["verdict"])


class CorruptedCopyTest(unittest.TestCase):
    """Each rule must fail on a small deliberate corruption of an in-memory copy of its document."""

    @classmethod
    def setUpClass(cls):
        cls.evidence, cls.readme, cls.runbook, cls.contract = read(EVIDENCE), read(README), read(RUNBOOK), read(CONTRACT)

    def assert_detected(self, rule, text, old, new, mentioning=""):
        self.assertIn(old, text, "test bug: %r is not in the document" % old)
        corrupted = text.replace(old, new)
        self.assertNotEqual(text, corrupted)
        problems = rule(corrupted)
        self.assertTrue([problem for problem in problems if mentioning in problem], "no problem mentioning %r in %r" % (mentioning, problems))

    def row_of(self, needle):
        return next(line for line in self.evidence.split("\n") if line.startswith("|") and needle in line.lower().split("|")[1])

    def test_a_lost_row_a_lost_cell_a_bad_level_and_a_renamed_header_are_detected(self):
        row = self.row_of("power loss")
        self.assert_detected(claim_table_problems, self.evidence, row + "\n", "", "power loss")
        self.assert_detected(claim_table_problems, self.evidence, row, row.rsplit("|", 2)[0] + "|  |", "empty cell")
        self.assert_detected(claim_table_problems, self.evidence, row, row.replace("NOT RUN", "VERIFIED"), "level")
        self.assert_detected(claim_table_problems, self.evidence, "| claim | evidence | level | note |", "| claim | evidence | level |", "header")
        self.assert_detected(claim_table_problems, self.evidence, "| claim | evidence |", "| claims | evidence |", "missing")

    def receipt_line(self, label_start):
        """The row of the receipt table of section 3 whose label starts with the text."""
        lines = [line for line in section_of(self.evidence, RECEIPT_HEADING).split("\n") if line.startswith("| " + label_start)]
        self.assertEqual(1, len(lines), label_start)
        return lines[0]

    def with_word(self, row, word):
        corrupted = self.evidence.replace(row, row.rstrip("|").rstrip() + " " + word + " |")
        self.assertNotEqual(self.evidence, corrupted)
        return corrupted

    def test_a_pass_or_verified_on_a_macos_power_loss_or_cpython_3_13_row_is_detected_in_both_tables(self):
        for needle in ("macos arm64", "power loss", "cpython 3.13 on linux"):
            row = self.row_of(needle)
            for word in ("PASS", "VERIFIED", "passed"):
                with self.subTest(row=needle, word=word):
                    self.assertTrue([problem for problem in not_run_row_problems(self.with_word(row, word)) if "PASS or VERIFIED" in problem])
        receipt_line = self.receipt_line("macOS arm64")
        self.assertTrue([problem for problem in not_run_row_problems(self.evidence.replace(receipt_line, receipt_line.replace("NOT RUN", "PASS"))) if "macOS arm64" in problem])

    def test_a_pass_on_the_real_mount_row_is_detected_unless_the_receipt_ran_the_mount_test(self):
        claim_row = self.row_of("real read-only mount")
        receipt_line = self.receipt_line("Real read-only mount")
        for corrupted in (self.with_word(claim_row, "PASS"), self.evidence.replace(receipt_line, receipt_line.replace("NOT RUN", "PASS")), self.with_word(claim_row, "VERIFIED")):
            self.assertTrue([problem for problem in not_run_row_problems(corrupted) if "mount" in problem])
            self.assertTrue([problem for problem in not_run_row_problems(corrupted, receipt_ran_mount=False) if "mount" in problem])
            self.assertEqual([], [problem for problem in not_run_row_problems(corrupted, receipt_ran_mount=True) if "mount" in problem])

    def test_a_wrong_level_or_a_host_row_without_the_receipt_id_is_detected(self):
        row = self.row_of("interpreter 3.12.3")
        self.assert_detected(host_row_problems, self.evidence, row, row.replace(RECEIPT_ID, "t_00000000"), "does not name the receipt")
        self.assert_detected(host_row_problems, self.evidence, row, row.replace(LEVEL_HOST, LEVEL_SANDBOX), "expected one of")
        self.assert_detected(host_row_problems, self.evidence, row, row.replace(LEVEL_HOST, LEVEL_NOT_RUN), "expected one of")
        mac = self.row_of("macos arm64")
        self.assert_detected(host_row_problems, self.evidence, mac, mac.replace(LEVEL_NOT_RUN, LEVEL_HOST), "")
        self.assert_detected(host_row_problems, self.evidence, self.row_of("real read-only mount"), self.row_of("real read-only mount").replace(LEVEL_NOT_RUN, LEVEL_SANDBOX), "expected one of")

    def test_a_returning_pending_marker_is_detected_in_a_host_cell_and_anywhere_else(self):
        self.assertEqual([], stale_marker_problems(self.evidence))
        row = self.row_of("interpreter 3.14.9")
        self.assert_detected(stale_marker_problems, self.evidence, row, row.replace(RECEIPT_ID, PENDING), "still appears")
        self.assertNotEqual([], stale_marker_problems(self.evidence + "\n" + PENDING + "\n"))

    def test_a_returning_stale_marker_is_detected_in_every_document_of_the_directory(self):
        for name, text in (("evidence", self.evidence), ("readme", self.readme), ("runbook", self.runbook), ("contract", self.contract)):
            for marker in STALE_MARKERS:
                with self.subTest(document=name, marker=marker):
                    self.assertEqual([], stale_marker_problems(text))
                    self.assertTrue([problem for problem in stale_marker_problems(text + "\nthe cell says `" + marker + "`\n") if marker in problem])

    def test_the_rule_tables_hold_exactly_the_decided_markers_facts_and_subjects(self):
        self.assertEqual(("PENDING: host receipt", "HOST NOT YET"), STALE_MARKERS)
        self.assertEqual(("3.12.3", "3.14.9", "t_e84d6518"), HOST_FACTS)
        self.assertEqual(("3.13", "macos arm64", "power loss", "read only mount"), NOT_RUN_SUBJECTS)
        self.assertEqual(2, len(STALE_PHRASES))
        self.assertEqual(4, len(CLAIM_ROW_COUNTS))
        self.assertEqual(8, len(RECONCILIATION_TERMS))

    def test_a_returning_stale_phrase_is_detected_in_the_readme_and_the_contract(self):
        stale_sentences = ("Not run yet: CPython 3.12 or newer.", "NOT RUN yet", "CPython 3.12 and newer, including 3.13 on Linux: NOT RUN (sandbox is CPython 3.11.18)")
        for name, text in (("readme", self.readme), ("contract", self.contract)):
            self.assertEqual([], stale_phrase_problems(text))
            for sentence in stale_sentences[:1] + stale_sentences[2:]:
                with self.subTest(document=name, sentence=sentence):
                    self.assertNotEqual([], stale_phrase_problems(text + "\n" + sentence + "\n"))
        self.assertNotEqual([], stale_phrase_problems("CPython 3.12 or newer is\nnot run here"))
        self.assertNotEqual([], stale_phrase_problems("a transition; it is not an ACK. Not run\nyet: CPython 3.12 or newer"))
        self.assertEqual([], stale_phrase_problems("CPython 3.12.3 and 3.14.9 (Linux x86_64): run (PASS)"))

    def test_a_claim_row_with_a_wrong_or_lost_host_count_is_detected(self):
        self.assertEqual([], claim_row_count_problems(self.evidence))
        for needle, pieces in CLAIM_ROW_COUNTS:
            row = self.row_of(needle)
            for piece in pieces:
                with self.subTest(row=needle, piece=piece):
                    self.assertIn(piece, row)
                    for corrupted_piece in (re.sub(r"\d+", lambda number: str(int(number.group(0)) + 1), piece, count=1), piece + "0", piece.replace("ok", "FAILED").replace("OK", "FAILED")):
                        self.assert_detected(claim_row_count_problems, self.evidence, row, row.replace(piece, corrupted_piece), piece)
        row = self.row_of("interpreter 3.14.9")
        self.assert_detected(claim_row_count_problems, self.evidence, row, row.replace("skipped 125", "skipped 129"), "skipped 125")
        self.assert_detected(claim_row_count_problems, self.evidence, row + "\n", "", "0 claim rows")
        self.assert_detected(claim_row_count_problems, self.evidence, row, row + "\n" + row, "2 claim rows")

    def test_a_host_count_with_a_digit_stuck_to_it_is_not_the_count(self):
        self.assertTrue(contains_count("Ran 811, OK", "Ran 811"))
        self.assertFalse(contains_count("Ran 8111, OK", "Ran 811"))
        self.assertFalse(contains_count("Ran 3811, OK", "Ran 811"))
        self.assertTrue(contains_count("`Ran 811`, OK", "`Ran 811`"))
        line = self.receipt_line("CPython 3.12.3: processing tests")
        self.assert_detected(receipt_table_problems, self.evidence, line, line.replace("Ran 811", "Ran 8110"), "Ran 811")

    def test_the_reconciliation_rule_detects_each_lost_fact_and_the_old_sentence(self):
        section = section_of(self.evidence, DOES_NOT_SHOW_HEADING)
        for term in RECONCILIATION_TERMS:
            with self.subTest(term=term):
                shortened = re.sub(re.escape(term), "X", section, flags=re.IGNORECASE)
                self.assertNotEqual(section, shortened)
                self.assertTrue([problem for problem in reconciliation_problems(self.evidence.replace(section, shortened)) if term in problem])
        old_sentence = "this document does not reconcile them"
        self.assertTrue([problem for problem in reconciliation_problems(self.evidence.replace(section, section + "\n- " + old_sentence + "\n")) if "does not reconcile" in problem])
        self.assert_detected(reconciliation_problems, self.evidence, DOES_NOT_SHOW_HEADING, "## 4. Limits", "missing")

    def test_a_lost_final_run_bullet_or_a_lost_quoted_line_is_detected(self):
        bullet = next(line for line in self.evidence.split("\n") if line.startswith("- " + FINAL_RUN_MARKER))
        self.assert_detected(final_run_problems, self.evidence, bullet + "\n", "", "0 bullets")
        self.assert_detected(final_run_problems, self.evidence, bullet, bullet + "\n" + bullet, "2 bullets")
        self.assert_detected(final_run_problems, self.evidence, bullet, re.sub(r"Ran \d+ tests in", "Ran some tests in", bullet, count=1), "expected 2 and 2")
        self.assert_detected(final_run_problems, self.evidence, bullet, re.sub(r"OK \(skipped=\d+\)", "OK", bullet, count=1), "expected 2 and 2")
        self.assert_detected(final_run_problems, self.evidence, bullet, bullet.replace(FINAL_RUN_MARKER, "At some card"), "0 bullets")

    def test_a_host_pass_row_without_the_receipt_id_or_the_non_claim_words_is_detected_in_both_tables(self):
        claim_row = self.row_of("interpreter 3.12.3")
        receipt_line = self.receipt_line("CPython 3.12.3: whole suite, -W error")
        for line in (claim_row, receipt_line):
            with self.subTest(line=line[:40]):
                self.assertIn(NON_CLAIM, line)
                self.assert_detected(host_pass_problems, self.evidence, line, line.replace(NON_CLAIM, "one interpreter row"), "does not end with")
                self.assert_detected(host_pass_problems, self.evidence, line, line.replace(NON_CLAIM, NON_CLAIM + " yet more"), "does not end with")
                self.assert_detected(host_pass_problems, self.evidence, line, line.replace(NON_CLAIM, "supported everywhere"), "does not end with")
                self.assert_detected(host_pass_problems, self.evidence, line, line.replace(RECEIPT_ID, "t_00000000"), "without naming the receipt")
        extra = "| CPython 3.99: all | PASS | Ran 1 | " + RECEIPT_ID + "; " + NON_CLAIM + " |"
        self.assertEqual([], host_pass_problems(self.evidence + "\n" + extra + "\n"))
        self.assertNotEqual([], host_pass_problems(self.evidence + "\n| a row | PASS | Ran 1 | nothing |\n"))

    def test_a_receipt_row_with_a_wrong_number_a_wrong_verdict_or_missing_is_detected(self):
        line = self.receipt_line("CPython 3.12.3: whole suite, -W error")
        self.assert_detected(receipt_table_problems, self.evidence, line, line.replace("3266", "3267"), "Ran 3266")
        self.assert_detected(receipt_table_problems, self.evidence, line, line.replace("| PASS |", "| FAIL |"), "verdict")
        self.assert_detected(receipt_table_problems, self.evidence, line + "\n", "", "expected 1")
        self.assert_detected(receipt_table_problems, self.evidence, line, line + "\n" + line, "expected 1")
        soak = self.receipt_line("CPython 3.14.9 (uv-managed): kill soak, seed 7,")
        self.assert_detected(receipt_table_problems, self.evidence, soak, soak.replace("killed 129", "killed 128"), "killed 129")
        self.assert_detected(receipt_table_problems, self.evidence, RECEIPT_HEADING, "## 3. Receipt", "missing")

    def test_a_lost_does_not_show_section_or_a_lost_non_claim_in_it_is_detected(self):
        self.assert_detected(does_not_show_problems, self.evidence, DOES_NOT_SHOW_HEADING, "## 4. Limits", "missing")
        section = section_of(self.evidence, DOES_NOT_SHOW_HEADING)
        for term in DOES_NOT_SHOW_TERMS:
            with self.subTest(term=term):
                shortened = re.sub(re.escape(term), "X", section, flags=re.IGNORECASE)
                self.assertNotEqual(section, shortened)
                self.assertTrue([problem for problem in does_not_show_problems(self.evidence.replace(section, shortened)) if term in problem])

    def test_the_numbers_rule_detects_a_lost_ran_line_or_a_lost_version(self):
        self.assert_detected(evidence_numbers_problems, self.evidence, "CPython 3.11.18", "CPython 3.11", "versions")
        self.assertNotEqual([], evidence_numbers_problems(re.sub(r"Ran \d+ tests in", "Ran some tests in", self.evidence)))
        self.assertNotEqual([], evidence_numbers_problems(re.sub(r"OK \(skipped=\d+\)", "OK", self.evidence)))

    def test_forbidden_wording_is_detected_in_any_document_in_any_case(self):
        for text in (self.evidence, self.readme, self.runbook):
            for phrase in FORBIDDEN_PHRASES:
                with self.subTest(phrase=phrase):
                    self.assertNotEqual([], forbidden_wording_problems(text + "\nIt " + phrase.upper() + ".\n"))

    def test_a_missing_module_a_missing_path_and_a_broken_link_are_detected(self):
        self.assertNotEqual([], referenced_file_problems(self.evidence + "\n`test_no_such_module.py`\n", DOCS_DIRECTORY))
        self.assertNotEqual([], referenced_file_problems(self.evidence + "\n`tests/sbprocessing/no_such_file.py`\n", DOCS_DIRECTORY))
        self.assertNotEqual([], referenced_file_problems(self.readme + "\n[x](NO_SUCH_DOCUMENT.md)\n", DOCS_DIRECTORY))
        self.assertEqual([], referenced_file_problems("`probe.py` and `summarize_run.py` and [a](https://example.invalid/)", DOCS_DIRECTORY))

    def test_the_readme_rule_detects_a_lost_heading_and_a_lost_non_claim(self):
        self.assert_detected(readme_problems, self.readme, "## Ownership", "## Owners", "heading")
        self.assert_detected(readme_problems, self.readme, "P3.2-P3.5", "later phases", "P3.2-P3.5")
        self.assert_detected(readme_problems, self.readme, "no release claim", "a release", "no release claim")
        self.assert_detected(readme_problems, self.readme, "PENDING_STATE_CONTRACT.md", "CONTRACT.md", "PENDING_STATE_CONTRACT.md")

    def test_the_readme_rule_detects_a_lost_level_name_and_a_lost_not_run_list(self):
        for term in ("SANDBOX 3.11.18", "HOST LINUX x86_64", "one interpreter x Linux x86_64 row", NOT_RUN_LIST):
            with self.subTest(term=term):
                self.assert_detected(readme_problems, self.readme, term, "X", term)
        self.assertNotIn(PENDING, README_TERMS)

    def test_the_readme_statement_rule_detects_a_lost_fact_a_flipped_not_run_and_a_stale_phrase(self):
        self.assertEqual([], readme_statement_problems(self.readme))
        for fact in HOST_FACTS:
            with self.subTest(fact=fact):
                self.assert_detected(readme_statement_problems, self.readme, fact, "X", fact)
        for subject in ("a real read-only mount", "CPython 3.13 on Linux", "macOS arm64", "power loss"):
            with self.subTest(subject=subject):
                self.assert_detected(readme_statement_problems, self.readme, NOT_RUN_LIST, NOT_RUN_LIST.replace("NOT RUN", "PASS", 1).replace(subject, subject + " (PASS)"), "PASS or VERIFIED")
        self.assert_detected(readme_statement_problems, self.readme, NOT_RUN_LIST, NOT_RUN_LIST.replace("NOT RUN: ", "NOT RUN: macOS arm64 is VERIFIED; "), "macos arm64")
        self.assert_detected(readme_statement_problems, self.readme, NOT_RUN_LIST + ".", "Not run yet: CPython 3.12 or newer.", "stale wording")
        self.assert_detected(readme_statement_problems, self.readme, "## Ownership", "Not run yet\n\n## Ownership", "Not run yet")

    def test_the_contract_statement_rule_detects_a_lost_fact_a_lost_or_flipped_not_run_and_a_stale_phrase(self):
        self.assertEqual([], contract_statement_problems(self.contract))
        section = open_items_section(self.contract)
        for fact in HOST_FACTS:
            with self.subTest(fact=fact):
                self.assertIn(fact, section)
                self.assert_detected(contract_statement_problems, self.contract, section, section.replace(fact, "X"), fact)
        for subject, marker in (("CPython 3.13 on Linux", "NOT RUN"), ("macOS arm64", "NOT RUN"), ("Power-loss evidence", "NOT RUN"), ("A real read-only mount", "NOT RUN")):
            with self.subTest(subject=subject):
                line = next(line for line in section.split("\n") if subject in line)
                clause = line[line.index(subject):line.index(marker, line.index(subject)) + len(marker)]
                self.assert_detected(contract_statement_problems, self.contract, section, section.replace(clause, clause[:-len(marker)] + "PASS"), "NOT RUN")
                self.assert_detected(contract_statement_problems, self.contract, section, section.replace(clause, clause[:-len(marker)] + "done"), "NOT RUN")
                self.assert_detected(contract_statement_problems, self.contract, section, section.replace(clause, clause[:-len(marker)] + "NOT RUN and VERIFIED"), "VERIFIED")
        self.assert_detected(contract_statement_problems, self.contract, "### 15.5 Open items", "### 15.6 Open items", "no section 15.5")
        self.assert_detected(contract_statement_problems, self.contract, "- A CLI: none planned.", "- Not run yet: a CLI.", "stale wording")
        self.assert_detected(contract_statement_problems, self.contract, "- A CLI: none planned.", "- CPython 3.12 and newer, including 3.13 on Linux: NOT RUN.", "stale wording")

    def test_a_fact_that_stands_outside_section_15_5_does_not_satisfy_the_rule(self):
        section = open_items_section(self.contract)
        stripped = self.contract.replace(section, section.replace(RECEIPT_ID, "X"))
        moved = "receipt " + RECEIPT_ID + " of CPython 3.12.3 and 3.14.9\n" + stripped
        self.assertTrue([problem for problem in contract_statement_problems(moved) if RECEIPT_ID in problem])
        self.assertEqual([], contract_statement_problems(self.contract))

    def test_the_runbook_rule_detects_each_lost_required_term_and_heading(self):
        for term in RUNBOOK_TERMS:
            with self.subTest(term=term):
                corrupted = self.runbook.replace(term, "X")
                self.assertNotEqual(self.runbook, corrupted)
                self.assertTrue([problem for problem in runbook_problems(corrupted) if term in problem])
        self.assert_detected(runbook_problems, self.runbook, "## 6. Real read-only mount", "## 6. Mount", "heading")

    def test_the_runbook_rule_detects_a_lost_not_run_row_and_a_lost_statement(self):
        self.assert_detected(runbook_problems, self.runbook, "| (all) | power loss | NOT RUN |", "| (all) | power loss | PASS |", "power loss | NOT RUN")
        self.assert_detected(runbook_problems, self.runbook, "| (all) | macOS arm64 | NOT RUN |", "| (all) | macOS arm64 | PASS |", "macOS arm64 | NOT RUN")
        self.assert_detected(runbook_problems, self.runbook, "statement: no support claim.", "statement: done.", "no-support-claim")

    def test_a_broken_helper_in_the_runbook_would_be_found(self):
        source = helper_source(self.runbook, "summarize_run.py")
        self.assertIsNotNone(source)
        self.assertIn('summary["verdict"] = "PASS"', source)
        self.assertIsNone(helper_source(self.runbook.replace("Save this helper to `$WORK/probe.py`", "Save it"), "probe.py"))


if __name__ == "__main__":
    unittest.main()
