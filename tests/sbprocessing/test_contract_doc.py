"""Structure guard for docs/processing/PENDING_STATE_CONTRACT.md.

Every rule is a pure function from the document text to a list of problems, so the same rule can be run
on the real document (must give no problems) and on small deliberate corruptions of an in-memory copy
(must give problems). A rule that cannot fail on a corrupted copy proves nothing.
"""

import os
import re
import unittest

DOC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "docs", "processing", "PENDING_STATE_CONTRACT.md")

TITLE = "# P3.1 pending-state contract (design decided 2026-11-28; implementation record in section 15)"
STATUS_LINE = (
    "Status: design decided 2026-11-28; implemented in P3.1 as recorded in section 15 "
    "(sandbox evidence on CPython 3.11.18, plus the Linux x86_64 host receipt of card t_e84d6518 run 2 for CPython 3.12.3 and 3.14.9, "
    "one interpreter x Linux x86_64 row each; no support claim, no release claim)."
)

SECTION_TITLES = (
    "Purpose, scope, non-goals",
    "Placement (D-P31-1)",
    "Fingerprint (D-P31-2)",
    "State model (D-P31-3)",
    "Transitions (D-P31-4)",
    "Persistence (D-P31-5)",
    "Commit protocol and crash safety (D-P31-6)",
    "Load, recovery and rebuild (D-P31-7)",
    "Locking (D-P31-8)",
    "Ownership (D-P31-9)",
    "Source stays read-only, no network (D-P31-10)",
    "Errors (D-P31-11)",
    "Library surface (D-P31-12)",
    "Evidence rules and non-claims",
    "Implementation record",
)

NON_CLAIM_SENTENCES = (
    "Any statement about CPython 3.12+, macOS, a real read-only mount, power loss or a real host needs its own run; until then it is NOT RUN.",
    "No support claim, no release claim, no claim about P3.2-P3.5.",
)

# section number -> strings that must appear in that section (not merely somewhere in the document)
REQUIRED_TERMS = {
    2: ("`processing/sb_processing/`", "It is NOT under `src/`", "NOT in the wheel", "NOT in the installer zipapp"),
    4: ("`pending`", "`done`", "`blocked`", "`missing`",
        "`unreadable`", "`not_utf8`", "`too_large`", "`has_nul`", "`bad_name`"),
    6: ("`state.json`", "`state.prev.json`", "`lock`", "`quarantine/`", "`.state-*.tmp`",
        "`MAX_STATE_BYTES` 64 MiB", "`MAX_RECORDS` 500,000"),
    7: ("`after_lock`", "`before_prev_replace`", "`after_prev_replace`",
        "`after_state_temp_written`", "`after_commit_replace`", "`after_commit_dirsync`",
        "a failing directory fsync after the PREVIOUS-generation replace (step 1) is `STATE_IO`",
        "after the COMMIT replace (step 2) it is not raised",
        "`CommitResult.directory_synced` is False"),
    12: ("`STATE_CORRUPT`", "`STATE_UNSUPPORTED`", "`STATE_ROOT_MISMATCH`", "`STATE_LOCKED`", "`STATE_UNSAFE`",
         "`STATE_TOO_LARGE`", "`STATE_IO`", "`UNKNOWN_NOTE`", "`NOT_PENDING`", "`STALE_FINGERPRINT`"),
    14: NON_CLAIM_SENTENCES,
    15: ("### 15.1 Status of every section", "### 15.2 Edits made to this document by P3.1-5", "### 15.3 Names as built",
         "### 15.4 Limits as built", "### 15.5 Open items, not done in P3.1",
         "`MAX_STATE_BYTES` is 64 MiB (67,108,864 bytes)", "`MAX_RECORDS` is 500,000",
         "Pruning of `missing` records", "Receipt-based rebuild",
         "Power-loss evidence: NOT RUN", "macOS arm64: NOT RUN", "A real read-only mount: NOT RUN"),
}

TRANSITION_ROW_LABELS = ("none", "pending", "done", "blocked", "missing")
TRANSITION_COLUMNS = ("READABLE", "BLOCKED(reason)", "ABSENT")
FORBIDDEN_PHRASES = ("supported on", "tested on macOS", "is released", "production ready")

HEADING_PATTERN = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)


def read_doc():
    with open(DOC_PATH, encoding="utf-8") as doc:
        return doc.read()


def split_sections(text):
    """Return [(number, title, body)] for every '## <n>. <title>' heading in document order."""
    headings = list(HEADING_PATTERN.finditer(text))
    sections = []
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        sections.append((int(heading.group(1)), heading.group(2).strip(), text[heading.end():end]))
    return sections


def section_body(text, number):
    for found_number, _title, body in split_sections(text):
        if found_number == number:
            return body
    return ""


def heading_problems(text):
    found = [(number, title) for number, title, _body in split_sections(text)]
    expected = [(number, title) for number, title in enumerate(SECTION_TITLES, start=1)]
    problems = [] if found == expected else ["section headings are %r, expected %r" % (found, expected)]
    lines = text.split("\n")
    if lines[0] != TITLE:
        problems.append("first line is not the contract title")
    if STATUS_LINE not in lines[1:4]:
        problems.append("status sentence is not directly under the title")
    return problems


def required_term_problems(text):
    problems = []
    for number, terms in sorted(REQUIRED_TERMS.items()):
        body = section_body(text, number)
        problems.extend("section %d lacks %r" % (number, term) for term in terms if term not in body)
    return problems


def split_row(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def transition_table_rows(text):
    """Return (header_cells, data_rows) of the transition table of section 5, or (None, [])."""
    lines = section_body(text, 5).split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("| previous |")]
    if not starts:
        return None, []
    rows = []
    for line in lines[starts[0] + 2:]:
        if not line.startswith("|"):
            break
        rows.append(split_row(line))
    return split_row(lines[starts[0]]), rows


def transition_table_problems(text):
    header, rows = transition_table_rows(text)
    if header is None:
        return ["transition table not found in section 5"]
    problems = []
    if header[1:] != list(TRANSITION_COLUMNS):
        problems.append("observation columns are %r" % (header[1:],))
    if len(rows) != len(TRANSITION_ROW_LABELS):
        problems.append("transition table has %d data rows, expected %d" % (len(rows), len(TRANSITION_ROW_LABELS)))
    problems.extend("row %r has %d cells, expected %d" % (row[0], len(row), len(header)) for row in rows if len(row) != len(header))
    if [row[0] for row in rows] != list(TRANSITION_ROW_LABELS):
        problems.append("row labels are %r" % ([row[0] for row in rows],))
    return problems


IMPLEMENTATION_ROW = re.compile(r"^\| (\d+) (.+?) \| (.+?) \| (.+) \|$")
TEST_MODULE = re.compile(r"`(test_[a-z0-9_]+\.py)`")


def implementation_rows(text):
    """[(section number, status cell, [test module names])] of the status table of section 15.1."""
    rows = []
    for line in section_body(text, 15).split("\n"):
        found = IMPLEMENTATION_ROW.match(line)
        if found:
            rows.append((int(found.group(1)), found.group(3), TEST_MODULE.findall(found.group(4))))
    return rows


def implementation_record_problems(text):
    """Section 15.1: one row per section 1..15, each of 1..14 'implemented' and naming at least one test module."""
    rows = implementation_rows(text)
    problems = []
    if [number for number, _status, _modules in rows] != list(range(1, 16)):
        problems.append("implementation table rows are %r, expected the sections 1..15" % ([row[0] for row in rows],))
    for number, status, modules in rows:
        if number <= 14 and not status.startswith("implemented"):
            problems.append("section %d is not marked implemented: %r" % (number, status))
        if number <= 14 and not modules:
            problems.append("section %d names no test module" % number)
        if len(modules) != len(set(modules)):
            problems.append("section %d names a test module twice" % number)
    return problems


def forbidden_wording_problems(text):
    lowered = text.lower()
    return ["forbidden phrase %r" % phrase for phrase in FORBIDDEN_PHRASES if phrase.lower() in lowered]


ALL_RULES = (
    heading_problems, required_term_problems, transition_table_problems, implementation_record_problems,
    forbidden_wording_problems,
)


class DocumentRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = read_doc()

    def test_the_fifteen_section_headings_exist_in_order_under_title_and_status_line(self):
        self.assertEqual([], heading_problems(self.doc))

    def test_statuses_crash_points_error_codes_files_limits_placement_and_non_claims_are_in_their_sections(self):
        self.assertEqual([], required_term_problems(self.doc))

    def test_transition_table_has_five_data_rows_with_three_observation_columns(self):
        self.assertEqual([], transition_table_problems(self.doc))

    def test_every_section_from_1_to_14_is_marked_implemented_with_test_modules_in_the_record(self):
        self.assertEqual([], implementation_record_problems(self.doc))
        self.assertEqual(15, len(implementation_rows(self.doc)))

    def test_document_contains_no_support_or_release_wording(self):
        self.assertEqual([], forbidden_wording_problems(self.doc))

    def test_every_rule_is_exercised_on_the_real_document_by_the_aggregate(self):
        self.assertEqual([], [problem for rule in ALL_RULES for problem in rule(self.doc)])


class RequiredTermListTest(unittest.TestCase):
    """The list of required terms is the specification of the guard, so pin its shape independently."""

    def test_the_decided_number_of_terms_is_required_per_section(self):
        expected_counts = {2: 4, 4: 9, 6: 7, 7: 9, 12: 10, 14: 2, 15: 12}
        self.assertEqual(expected_counts, {number: len(terms) for number, terms in REQUIRED_TERMS.items()})

    def test_no_required_term_is_blank_and_none_is_listed_twice(self):
        every_term = [term for terms in REQUIRED_TERMS.values() for term in terms]
        self.assertTrue(all(term.strip() for term in every_term))
        self.assertEqual(len(every_term), len(set(every_term)))


class CorruptedCopyTest(unittest.TestCase):
    """Each rule must fail on a small deliberate corruption of an in-memory copy of the document."""

    @classmethod
    def setUpClass(cls):
        cls.doc = read_doc()

    def assert_corruption_detected(self, rule, old, new, mentioning=""):
        """Replace every `old` by `new` in a copy and require a problem that contains `mentioning`."""
        self.assertIn(old, self.doc, "test bug: %r is not in the document" % old)
        corrupted = self.doc.replace(old, new)
        self.assertNotEqual(self.doc, corrupted)
        problems = rule(corrupted)
        self.assertTrue([problem for problem in problems if mentioning in problem],
                        "no problem mentioning %r in %r" % (mentioning, problems))

    def test_headings_rule_detects_a_missing_heading(self):
        self.assert_corruption_detected(heading_problems, "## 9. Locking (D-P31-8)", "Locking (D-P31-8)")

    def test_headings_rule_detects_swapped_order(self):
        corrupted = self.doc.replace("## 3. Fingerprint", "## 4. Fingerprint").replace("## 4. State model", "## 3. State model")
        self.assertNotEqual([], heading_problems(corrupted))

    def test_headings_rule_detects_two_sections_swapped_in_the_file_with_their_numbers_kept(self):
        before, rest = self.doc.split("## 13. ", 1)
        section13, section14 = rest.split("## 14. ", 1)
        swapped = before + "## 14. " + section14.rstrip("\n") + "\n\n## 13. " + section13.rstrip("\n") + "\n"
        self.assertNotEqual([], heading_problems(swapped))

    def test_headings_rule_detects_a_renamed_heading(self):
        self.assert_corruption_detected(heading_problems, "## 12. Errors (D-P31-11)", "## 12. Failures (D-P31-11)")

    def test_headings_rule_detects_a_changed_title_or_status_line(self):
        self.assert_corruption_detected(heading_problems, TITLE, "# P3.1 contract")
        self.assert_corruption_detected(heading_problems, "Status: design decided", "Status: decided")

    def test_term_rule_detects_the_loss_of_every_single_required_term(self):
        for number, terms in sorted(REQUIRED_TERMS.items()):
            for term in terms:
                with self.subTest(section=number, term=term):
                    self.assert_corruption_detected(required_term_problems, term, "X", mentioning=term)

    def test_term_rule_detects_a_changed_limit(self):
        self.assert_corruption_detected(required_term_problems, "`MAX_RECORDS` 500,000", "`MAX_RECORDS` 5,000,000", "500,000")
        self.assert_corruption_detected(required_term_problems, "`MAX_STATE_BYTES` 64 MiB", "`MAX_STATE_BYTES` 640 MiB", "64 MiB")

    def test_term_rule_detects_a_lost_placement_rule(self):
        self.assert_corruption_detected(required_term_problems, "It is NOT under `src/`", "It is under `src/`", "NOT under")
        self.assert_corruption_detected(required_term_problems, "NOT in the wheel", "in the wheel", "NOT in the wheel")

    def test_term_rule_detects_a_required_term_moved_to_the_wrong_section(self):
        misplaced = self.doc.replace(NON_CLAIM_SENTENCES[1], "", 1).replace("## 1. Purpose", NON_CLAIM_SENTENCES[1] + "\n## 1. Purpose", 1)
        self.assertNotEqual([], required_term_problems(misplaced))

    def test_table_rule_detects_a_dropped_row(self):
        row = next(line for line in self.doc.split("\n") if line.startswith("| missing | done_sha256 set and equal"))
        self.assert_corruption_detected(transition_table_problems, row + "\n", "", "data rows")

    def test_table_rule_detects_an_extra_row(self):
        self.assert_corruption_detected(transition_table_problems, "\nRules: nothing is ever deleted", "| extra | a | b | c |\n\nRules: nothing is ever deleted", "data rows")

    def test_table_rule_detects_a_lost_observation_column(self):
        self.assert_corruption_detected(transition_table_problems, "| previous | READABLE | BLOCKED(reason) | ABSENT |", "| previous | READABLE | ABSENT |", "observation columns")

    def test_table_rule_detects_a_renamed_row_label(self):
        self.assert_corruption_detected(transition_table_problems, "| none | pending |", "| nothing | pending |", "row labels")

    def test_table_rule_detects_a_cell_lost_from_one_row(self):
        self.assert_corruption_detected(transition_table_problems, "| none | pending | blocked, done_sha256 null | n/a |", "| none | pending | n/a |", "cells")

    def test_record_rule_detects_a_dropped_section_row(self):
        row = next(line for line in self.doc.split("\n") if line.startswith("| 9 Locking | implemented"))
        self.assert_corruption_detected(implementation_record_problems, row + "\n", "", "expected the sections 1..15")

    def test_record_rule_detects_a_section_that_is_no_longer_marked_implemented(self):
        self.assert_corruption_detected(implementation_record_problems, "| 9 Locking | implemented |", "| 9 Locking | design |", "section 9 is not marked implemented")

    def test_record_rule_detects_a_row_without_a_test_module(self):
        self.assert_corruption_detected(
            implementation_record_problems, "`test_adapter_state_store_lock.py`, `test_lock_across_processes.py` |", "none |", "section 9 names no test module")

    def test_record_rule_detects_a_test_module_named_twice_in_one_row(self):
        self.assert_corruption_detected(
            implementation_record_problems, "`test_domain_fingerprint.py`, `test_fingerprint_matches_index.py`", "`test_domain_fingerprint.py`, `test_domain_fingerprint.py`", "twice")

    def test_table_rule_detects_a_missing_table(self):
        self.assert_corruption_detected(transition_table_problems, "| previous |", "| before |", "not found")

    def test_wording_rule_detects_each_forbidden_phrase_in_any_case(self):
        for phrase in FORBIDDEN_PHRASES:
            with self.subTest(phrase=phrase):
                self.assertNotEqual([], forbidden_wording_problems(self.doc + "\nIt " + phrase.upper() + ".\n"))


if __name__ == "__main__":
    unittest.main()
