"""Doc contract for docs/lifecycle/SUPPORT_MATRIX.md and docs/lifecycle/RECORDED_HOST_RESULTS.md (P2.4c).

Standard library only. The prose around the JSON blocks is pinned here; the rows themselves are checked against the
receipts in test_support_matrix.py.
"""

import os
import re
import unittest

from lifecycle import support_matrix_check as smc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
MATRIX_PATH = os.path.join(DOCS, "SUPPORT_MATRIX.md")
RECEIPTS_PATH = os.path.join(DOCS, "RECORDED_HOST_RESULTS.md")

ONE_ROW = ("TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 "
           "(owner-supplied run 2; not reproduced by any agent); support_claim none")
DOCS_THAT_STATE_THE_MACOS_RESULT = ("README.md", "INSTALL.md", "RELEASE_ARTIFACT.md", "PACKAGING_LIFECYCLE.md", "SUPPORT_MATRIX.md",
                                    "RECORDED_HOST_RESULTS.md", "RELEASE_BLOCKERS.md")
# What a macOS TESTED-PASS does not prove: the same five points in RECORDED_HOST_RESULTS.md (run 2 subsection) and SUPPORT_MATRIX.md section 7.
DOES_NOT_PROVE = (
    "What this does NOT prove",
    "One conda interpreter on one macOS version: no python.org or Homebrew CPython, no CPython 3.12 or 3.14, and no other macOS release was run.",
    "Power loss. The interrupted-upgrade evidence is process death only (`os._exit(137)`)",
    "The 5 real read-only-mount tests were skipped on that Mac",
    "no `/proc/self/fd` (the descriptor-leak count) and non-UTF-8 and NFC-colliding file names (two tests each)",
    "mean the macOS-filesystem branch of those behaviours is untested",
    "Host skill loading.",
    "It stays NOT RUN for macOS: installation and skill loading are separate facts",
    "Signing, provenance review, license and public release: still blocked (B1-B14 in RELEASE_BLOCKERS.md).",
    "This is not a support claim, and not P1 or P2 acceptance.",
)
# Wording that is never written in docs/lifecycle. The last two are tolerated only inside a sentence that carries the one-row bound.
FORBIDDEN = (
    r"macOS arm64 tested", r"macOS is supported", r"supported on macOS", r"works on macOS", r"macOS support",
    r"Phase 3 exit gate met", r"P2 accepted",
)
FORBIDDEN_UNLESS_ONE_ROW = (r"fixed on macOS", r"macOS PASS")


def forbidden_wording(text):
    """Every forbidden phrase found in `text` (case-insensitive, whitespace squeezed); [] means none."""
    text = squeeze(text)
    found = [phrase for phrase in FORBIDDEN if re.search(phrase, text, re.IGNORECASE)]
    for phrase in FORBIDDEN_UNLESS_ONE_ROW:
        for sentence in re.split(r"(?<=[.;:!?]) ", text):
            if re.search(phrase, sentence, re.IGNORECASE) and "exactly one row" not in sentence:
                found.append(phrase)
    return found


def missing_does_not_prove(section_text):
    section_text = squeeze(section_text)
    return [fragment for fragment in DOES_NOT_PROVE if fragment not in section_text]


NON_CLAIMS = (
    "This document makes no platform support claim.",
    "This is not a public release.",
    "This is not a claim of P1 human acceptance.",
    "The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.",
)
MATRIX_HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. How to read the matrix",
    "## 3. Machine-readable matrix",
    "## 4. Human-readable table",
    "## 5. Package installation, host skill loading and the model are separate",
    "## 6. Host skill loading: what P1 receipt B proved",
    "## 7. What a TESTED-PASS covers and what it does not",
    "## 8. NOT RUN",
    "## 9. Machine-readable Path B rows",
    "## 10. Install-skill receipts (wheel v3 current, wheel v2 history)",
)
RECEIPT_HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. How to read this document",
    "## 3. Machine-readable receipts",
    "## 4. Linux x86_64: lifecycle gate receipts (HOST-L)",
    "## 5. macOS arm64 (HOST-M)",
    "## 6. Host skill loading: P1 receipt B (not rerun in P2)",
    "## 7. Sandbox evidence (CPython 3.11.18 only)",
    "## 8. NOT RUN",
    "## 9. Machine-readable Path B receipts",
    "## 10. Install-skill receipts (wheel v3 current, wheel v2 history)",
    "## 11. REL-4 record: Linux evidence on the wheel v3 / README bundle (REL-5)",
)


def squeeze(text):
    return " ".join(text.split())


class MatrixDocTest(unittest.TestCase):
    def setUp(self):
        self.text = smc.read(MATRIX_PATH)

    def test_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^## .+$", self.text, re.MULTILINE), list(MATRIX_HEADINGS))

    def test_scope_section_carries_the_non_claims_and_the_private_blocked_status(self):
        scope = squeeze(smc_section(self.text, MATRIX_HEADINGS[0]))

        for sentence in NON_CLAIMS:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, scope)
        self.assertIn("private-blocked", scope)

    def test_a_tested_pass_is_one_row_of_evidence_and_not_a_support_claim(self):
        text = squeeze(self.text)

        for sentence in (
            "A TESTED-PASS row is evidence for that single row and is not a support claim.",
            "The phase 3 exit gate requires macOS and Linux evidence before any platform support is claimed.",
            "The macOS arm64 CPython 3.12 row is NOT RUN (P2-M-NOTRUN).",
            "The macOS arm64 CPython 3.13 row records two owner-supplied runs. Run 1 has verdict FAIL (P2-M-v1-cp3.13.5-conda-plain;",
            "and stays in the row's history; the later run 2 has verdict PASS (P2-M-v2-cp3.13.5-conda-plain).",
            "The result is " + ONE_ROW + ".",
            "it does not say that a Hermes host loads the skill (section 5), and the row's host skill loading stays NOT RUN.",
            "The field `support_claim` is the string \"none\" in every row.",
        ):
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, text)

    def test_the_separation_section_names_the_three_layers(self):
        text = squeeze(smc_section(self.text, MATRIX_HEADINGS[4]))

        self.assertIn("Package installation, host skill loading and a model following the skill are three separate facts with separate evidence.", text)
        self.assertIn("skill_installed_not_proof_of_host_loading", text)

    def test_the_skill_loading_section_quotes_what_p1_receipt_b_recorded(self):
        text = squeeze(smc_section(self.text, MATRIX_HEADINGS[5]))

        for fact in ("B1-B11 PASS", "B12 NOT RUN", "v0.22.5+2.g5c58c55.dirty", "CPython 3.14.9", "SQLite 3.53.1",
                     "3d5b472a1a223bb940fbaa35e2a716fc7f73c3f7a4ac1c9a92919f11003dc359", "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
                     "P2 did not rerun it", "not the P2 installer", "t_0ac40bd5", "t_aa5df243", "t_b81caf48"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_the_document_never_names_a_host_path_or_a_hermes_home(self):
        for forbidden in ("/home/hermes", "~/.hermes", ".hermes/", "HERMES_HOME", "/srv/", "/agent-output"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)

    def test_section_7_records_that_b1_is_an_owner_decision_on_an_evidence_review_and_not_a_pass(self):
        section = squeeze(smc_section(self.text, MATRIX_HEADINGS[6]))

        for fragment in ("Since 2026-11-29 B1 reads OWNER-ACCEPTED in RELEASE_BLOCKERS.md as an owner decision on an evidence review with limits; that is not a pass.",
                         # REL-2: old pin "**Signing and license** are open blockers in RELEASE_BLOCKERS.md; the **provenance and dependency review** (B1) is recorded
                         # there as OWNER-ACCEPTED on 2026-11-29" -> the three fragments below (signing is an owner decision since 2026-12-05).
                         "**License** (row B2, PARTIAL: no contribution policy is defined yet) is an open blocker in RELEASE_BLOCKERS.md; **signing** (B3) is OWNER-ACCEPTED as an owner decision of 2026-12-05 (no signing; the release is unsigned), not a pass, not a support claim and not a release",
                         "the **provenance and dependency review** (B1) is recorded there as OWNER-ACCEPTED on 2026-11-29",
                         "an owner decision on an evidence review with limits, not a pass, not a support claim and not a release"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, section)
        self.assertNotIn("all four are open blockers", section)

    def test_the_macos_pass_is_bounded_to_one_row_and_never_described_as_support(self):
        text = squeeze(self.text)

        self.assertIn("A lifecycle cell of a FAIL run reads NOT RUN by the rule above", text)
        self.assertIn("that was the case of run 1 (twelve of its thirteen checks `pass`, no TESTED-PASS cell)", text)
        self.assertNotIn("covers nothing", text)
        self.assertNotIn("stays FAIL until", text)
        self.assertEqual(missing_does_not_prove(smc_section(self.text, MATRIX_HEADINGS[6])), [])
        for line in self.text.splitlines():
            if "macOS" in line:
                with self.subTest(line=line[:80]):
                    self.assertNotRegex(line, r"macOS[^\n]*\b(is|was|are) (supported|passing|green)\b")


class ReceiptsDocTest(unittest.TestCase):
    def setUp(self):
        self.text = smc.read(RECEIPTS_PATH)

    def test_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^## .+$", self.text, re.MULTILINE), list(RECEIPT_HEADINGS))

    def test_scope_section_carries_the_non_claims(self):
        scope = squeeze(smc_section(self.text, RECEIPT_HEADINGS[0]))

        for sentence in NON_CLAIMS:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, scope)

    def test_every_receipt_has_a_section_and_a_facts_line_equal_to_its_json(self):
        self.assertEqual(smc.check_receipt_narrative(DOCS), [])

    def test_every_run_of_the_gate_is_recorded_including_the_failures(self):
        _, receipts = smc.load_documents(DOCS)
        runs = {item["run"]: set() for item in receipts["receipts"] if item["kind"] == "lifecycle-gate"}
        for item in receipts["receipts"]:
            if item["kind"] == "lifecycle-gate":
                runs[item["run"]].add(item["verdict"])

        self.assertEqual(sorted(runs), [1, 2, 3, 4, 5, 6])
        self.assertIn("FAIL", runs[1] | runs[2] | runs[3])
        self.assertEqual(runs[5], {"PASS", "INCOMPLETE"})
        self.assertEqual(runs[6], {"PASS", "INCOMPLETE"})  # REL-5: run 6 is the wheel v3 / README bundle (REL-4)

    def test_the_receipt_comments_are_cited(self):
        text = squeeze(self.text)

        for fact in ("t_2fd1e956", "t_aece4ee0", "comment 503", "comment 514", "comment 518", "comment 521",
                     "RECEIPT M: NOT RUN", "as received"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_the_owner_supplied_macos_run_is_recorded_as_received_and_labelled(self):
        text = squeeze(smc_section(self.text, RECEIPT_HEADINGS[4]))

        for fact in ("### macOS arm64 run 1 (owner-supplied)", "### P2-M-NOTRUN", "### P2-M-v1-cp3.13.5-conda-plain", "t_9a4d728b", "t_fa590164",
                     "comment 529", "owner-supplied run", "not reproduced and not observed by any agent", "Operator: the owner",
                     "Diagnosis, labelled: **diagnosis by sbarchitect from code and a sandbox reproduction; not observed on macOS.**", "FAIL and unresolved",
                     "NOT re-run on macOS", "until a new owner-supplied run", "Twelve checks are `pass`", "LG-UNIT is `fail`",
                     "2392 tests, 4 failures, 0 errors, 35 skips", "UNKNOWN", "Darwin 25.5.0", "conda build of CPython 3.13.5",
                     "CPython 3.12 and CPython 3.14", "`shasum -a 256 -c SHA256SUMS`"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_the_owner_supplied_macos_run_2_is_recorded_as_received_labelled_and_bounded(self):
        text = squeeze(smc_section(self.text, RECEIPT_HEADINGS[4]))
        start = text.index("### macOS arm64 run 2 (owner-supplied)")
        run2 = text[start:text.index("### P2-M-v2-cp3.13.5-conda-plain")]

        for fact in ("t_2fc9111a", "t_3e40ad12", "comment 532", "t_14ca00e3", "not reproduced and not observed by any agent", "Operator: the owner",
                     "Support claim: none", ONE_ROW, "2026-11-28T08:23:08Z", "Darwin 25.5.0", "macOS 26.5, build 25F71", "conda build of CPython 3.13.5",
                     "All thirteen checks are `pass`", "2429 tests (1281 under tests/lifecycle), 0 failures, 0 errors, 35 skips",
                     "lifecycle.test_hostile_no_network", "32 tests, OK, exit 0", "all five bundle hashes equal run 1", "`bundle_given` false",
                     "NOT SHOWN", "UNKNOWN", "the comment wins", "run 1 above keeps its verdict FAIL"):
            with self.subTest(fact=fact):
                self.assertIn(fact, run2)
        self.assertEqual(missing_does_not_prove(run2), [])
        self.assertIn("### P2-M-v2-cp3.13.5-conda-plain", text)
        self.assertIn("Run 1 and its receipt stay recorded as they were received: verdict FAIL, not merged with run 2 and not overwritten.", text)

    def test_the_operator_sentence_does_not_call_the_owner_default(self):
        text = squeeze(smc_section(self.text, RECEIPT_HEADINGS[1]))

        self.assertNotIn("The operator of the L and M receipts is the trusted orchestrator profile `default`", text)
        self.assertIn("the operator of the receipt `P2-M-v1-cp3.13.5-conda-plain` is the owner", text)
        self.assertIn("so is the operator of the later receipt `P2-M-v2-cp3.13.5-conda-plain` (a second owner-supplied run)", text)
        self.assertIn("N = 1 is the owner-supplied macOS arm64 run 1 (verdict FAIL), N = 2 is the later run 2 (verdict PASS)", text)
        _, receipts = smc.load_documents(DOCS)
        macos = [item for item in receipts["receipts"] if item["os"] == "macOS" and item["kind"] == "lifecycle-gate"]
        self.assertEqual([item["operator"] for item in macos], ["owner (owner-supplied)", "owner (owner-supplied)"])
        self.assertEqual([item["operator"] for item in receipts["receipts"] if item["id"] == "P2-M-NOTRUN"], ["default"])

    def test_the_sandbox_section_labels_its_rows_sandbox_only(self):
        text = squeeze(smc_section(self.text, RECEIPT_HEADINGS[6]))

        self.assertIn("sandbox only", text.lower())
        self.assertIn("never a matrix row", text)

    def test_the_recorded_deviations_are_not_smoothed(self):
        text = squeeze(self.text)

        for fact in ("raw reports NOT attached", "cleanup: NOT done", "no row was re-run",
                     "run 2 listed different values for CPython 3.12.3"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_the_not_run_section_lists_everything_without_a_receipt(self):
        text = squeeze(smc_section(self.text, RECEIPT_HEADINGS[7])).lower()

        for item in ("macOS arm64", "CPython 3.13", "CPython 3.15", "real read-only mount", "power loss", "shasum -a 256 -c",
                     "host skill loading", "NFS", "a second real release"):
            with self.subTest(item=item):
                self.assertIn(item.lower(), text)

    def test_the_document_never_names_a_hermes_home(self):
        for forbidden in ("~/.hermes", ".hermes/", "HERMES_HOME", "/home/hermes", "/srv/", "/agent-output"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)


class MacosWordingTest(unittest.TestCase):
    """The strictest true wording for the one macOS TESTED-PASS row, in every document of docs/lifecycle (D-M2-4, D-M2-5)."""

    def test_no_document_of_docs_lifecycle_uses_a_forbidden_phrase(self):
        names = sorted(name for name in os.listdir(DOCS) if name.endswith(".md"))

        self.assertTrue(names)
        for name in names:
            with self.subTest(document=name):
                self.assertEqual(forbidden_wording(smc.read(os.path.join(DOCS, name))), [])

    def test_every_forbidden_phrase_is_caught_by_the_check_itself(self):
        for phrase in FORBIDDEN + FORBIDDEN_UNLESS_ONE_ROW:
            for variant in (phrase, phrase.upper(), phrase.replace(" ", "\n")):
                with self.subTest(phrase=phrase, variant=variant):
                    self.assertTrue(forbidden_wording("Some sentence. " + variant + " here."))

    def test_the_bounded_phrases_are_tolerated_only_inside_the_one_row_sentence(self):
        for phrase in FORBIDDEN_UNLESS_ONE_ROW:
            self.assertEqual(forbidden_wording("It is " + phrase + " for exactly one row: macOS 26.5 arm64."), [])
            self.assertEqual(forbidden_wording("It is " + phrase + ". Elsewhere there is exactly one row."), [phrase])

    def test_every_document_that_states_the_macos_result_states_it_in_the_exact_one_row_form(self):
        for name in DOCS_THAT_STATE_THE_MACOS_RESULT:
            with self.subTest(document=name):
                self.assertIn(ONE_ROW, squeeze(smc.read(os.path.join(DOCS, name))))

    def test_the_does_not_prove_points_are_checked_and_a_removed_point_is_caught(self):
        section = smc_section(smc.read(MATRIX_PATH), MATRIX_HEADINGS[6])

        self.assertEqual(missing_does_not_prove(section), [])
        for fragment in DOES_NOT_PROVE:
            with self.subTest(fragment=fragment):
                self.assertEqual(missing_does_not_prove(section.replace(fragment, "")), [fragment])


def smc_section(text, heading):
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


if __name__ == "__main__":
    unittest.main()
