"""The owner-supplied macOS arm64 results are recorded accurately, in order, and never read as support.

The earlier run of the pre-remediation source FAILED and is historical. The later owner-supplied runs of the
post-remediation source (CPython 3.13.5 and 3.12.16) are recorded as received: not agent-reproduced, with the
Mac extracted-copy checksum unverified. No document may say macOS is supported, and no document outside the
recorded section may say a macOS run passed.
"""

import re
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RUNBOOK = PROJECT_ROOT / "docs" / "HOST_EVIDENCE_RUNBOOK.md"
POINTING_DOCS = (PROJECT_ROOT / "docs" / "DEVELOPMENT.md", PROJECT_ROOT / "docs" / "QUALITY_GATE.md")
SECTION_HEADING = "## Recorded host results"
SECTION_ANCHOR = "HOST_EVIDENCE_RUNBOOK.md#recorded-host-results"
NOT_A_SUPPORT_NEGATION = re.compile(r"\b(no|not|never|without)\b[^.]*\bsupport", re.IGNORECASE)


def collapsed(path):
    return " ".join(path.read_text(encoding="utf-8").split())


def recorded_section():
    text = RUNBOOK.read_text(encoding="utf-8")
    start = text.index(SECTION_HEADING)
    following = re.search(r"^## ", text[start + len(SECTION_HEADING):], re.MULTILINE)
    end = start + len(SECTION_HEADING) + following.start() if following else len(text)
    return " ".join(text[start:end].split())


def claims_macos_is_supported(line):
    return bool(re.search(r"\bmacOS\b", line) and re.search(r"\bsupport(s|ed)?\b", line, re.IGNORECASE) and not NOT_A_SUPPORT_NEGATION.search(line))


def claims_macos_passed(line):
    return bool(re.search(r"\bmacOS\b[^\n]*\b(PASS|PASSED|passed)\b", line))


def documents():
    return sorted((PROJECT_ROOT / "docs").glob("*.md")) + [PROJECT_ROOT / "README.md"]


class RecordedHostResultsTest(unittest.TestCase):
    def test_the_owner_supplied_failure_is_recorded_with_its_exact_numbers(self):
        section = recorded_section()

        for fact in (
            "owner-supplied, not rerun by this worker",
            "native macOS arm64", "CPython 3.13.5", "SQLite 3.50.2", "pre-remediation source",
            "FAIL", "1105 tests", "1 failure", "10 errors", "9 skips",
            "QG-UNIT and QG-SECURITY failed",
            "ENV, INSTALL, REBUILD, MUTATE, CITATIONS, IMMUTABLE and ADAPTER passed",
            "no product defect was found",
            "real read-only-mount tests were skipped because no mount was supplied",
        ):
            with self.subTest(fact=fact):
                self.assertIn(fact, section)

    def test_the_causes_are_the_two_test_fixture_defects(self):
        section = recorded_section()

        self.assertIn("tests/security/hostile_tree.py", section)
        self.assertIn("EILSEQ", section)
        self.assertIn("ExcludeTest", section)
        self.assertIn("case-insensitive", section)

    def test_the_pre_remediation_failure_is_marked_historical(self):
        section = recorded_section()

        self.assertIn("(historical)", section)
        self.assertNotIn("macOS arm64: NOT RUN until new owner output is supplied", section)
        self.assertNotIn("macOS arm64: PASS", section)

    def test_the_post_remediation_owner_runs_are_recorded_with_their_limits(self):
        section = recorded_section()

        for fact in (
            "owner-supplied runs of the post-remediation source",
            "not agent-reproduced",
            "CPython 3.13.5 and CPython 3.12.16",
            "the quality gate passed",
            "APFS read-only image",
            "CPython 3.12 is now run",
            "extracted-copy checksum is not verified",
            "14/14 hash match applies only to the VPS worktree",
            "Broad macOS support stays unclaimed",
            "no new macOS run is claimed after the platform-wording fix",
        ):
            with self.subTest(fact=fact):
                self.assertIn(fact, section)

    def test_the_macos_read_only_mount_recipe_is_labelled_unverified_by_the_agent(self):
        section = recorded_section()

        self.assertIn("hdiutil attach -readonly", section)
        self.assertIn("UNVERIFIED", section)
        self.assertIn("not run by the agent", section)
        self.assertNotIn("there is no runner", section)

    def test_the_development_and_gate_docs_point_to_the_record_instead_of_copying_it(self):
        for path in POINTING_DOCS:
            with self.subTest(document=path.name):
                text = collapsed(path)
                self.assertIn(SECTION_ANCHOR, text)
                self.assertNotIn("1105 tests", text)
                self.assertIn("macOS arm64", text)

    def test_no_current_document_says_macos_was_not_run_for_lack_of_a_runner(self):
        for name in ("QUALITY_GATE.md", "DEVELOPMENT.md", "HOST_EVIDENCE_RUNBOOK.md", "SECURITY_TESTING.md"):
            with self.subTest(document=name):
                text = collapsed(PROJECT_ROOT / "docs" / name)
                self.assertNotIn("macOS arm64: NOT RUN", text)
                self.assertNotIn("no runner", text)
                self.assertNotIn("there is no runner", text)

    def test_the_gate_runbook_and_security_docs_keep_the_no_support_claim(self):
        for path in (RUNBOOK, PROJECT_ROOT / "docs" / "QUALITY_GATE.md", PROJECT_ROOT / "docs" / "SECURITY_TESTING.md"):
            with self.subTest(document=path.name):
                self.assertRegex(collapsed(path), r"(?i)\bno support (is claimed|claim)\b")


class NoDocumentClaimsMacosSupportTest(unittest.TestCase):
    def test_no_line_in_any_document_says_macos_is_supported(self):
        for path in documents():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                with self.subTest(location=f"{path.name}:{number}"):
                    self.assertFalse(claims_macos_is_supported(line), line)

    def test_no_line_outside_the_recorded_owner_run_says_macos_passed(self):
        recorded = recorded_section()
        for path in documents():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if " ".join(line.split()) in recorded:
                    continue
                with self.subTest(location=f"{path.name}:{number}"):
                    self.assertFalse(claims_macos_passed(line), line)

    def test_the_claim_detectors_are_not_vacuous(self):
        self.assertTrue(claims_macos_is_supported("macOS arm64 is supported."))
        self.assertTrue(claims_macos_is_supported("Supported platforms: Linux and macOS."))
        self.assertFalse(claims_macos_is_supported("macOS arm64: owner-supplied results only; no support claim"))
        self.assertFalse(claims_macos_is_supported("No support is claimed for macOS or any other platform."))
        self.assertTrue(claims_macos_passed("macOS arm64: PASS"))
        self.assertTrue(claims_macos_passed("macOS arm64 suite passed"))
        self.assertFalse(claims_macos_passed("macOS arm64: owner-supplied results only."))


if __name__ == "__main__":
    unittest.main()
