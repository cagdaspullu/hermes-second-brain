"""RELEASE_BLOCKERS.md stays consistent with the recorded receipts (P2.4c).

Rows keep their meaning: dependency review, license, signing and macOS never become DONE, and the platform rows follow the
matrix (a row is PARTIAL only where a TESTED-PASS exists, NOT RUN where none does). Standard library only.
"""

import copy
import hashlib
import os
import re
import unittest

from lifecycle import support_matrix_check as smc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
BLOCKERS = os.path.join(DOCS, "RELEASE_BLOCKERS.md")

ONE_ROW = ("TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 "
           "(owner-supplied run 2; not reproduced by any agent); support_claim none")
# Status vocabulary of the macOS row B7: PARTIAL where the latest macOS gate run has verdict PASS and the matrix holds a TESTED-PASS cell for it,
# FAIL where the latest macOS run has verdict FAIL, NOT RUN where no macOS run exists.
B7_STATUSES = ("PARTIAL", "FAIL", "NOT RUN")

# Owner decision of 2026-11-28 (recorded by the card [P2 ACCEPT RECORD]): a phase acceptance, never a pass, a support claim or a release.
OWNER_ACCEPTED = "OWNER-ACCEPTED"
ACCEPTANCE_SCOPE = "phase accepted by the owner; not a support claim, not a release"
ACCEPTANCE_DATE = "2026-11-28"

# Owner decisions of 2026-11-29 (card t_50e079ac): B1 closed as an evidence review with limits, P3.1 accepted as evidence-complete-so-far (row B15).
# Both stay inside the documented status vocabulary: OWNER-ACCEPTED is never a pass, a support claim or a release.
DECISION_DATE = "2026-11-29"
TREE_OF_RECORD = "9b6c5b2803a707b753fb59e39fcaf922e58d3a1da55affcb2db8acb56daefb72"
B1_PHRASE = "closed as an evidence review with these limits"
B1_LIMITS = ("a scan with no finding is not proof", "model-memory text of unknown source is not detectable",
             "only the seven named references and a 40-item web sample were checked", "F16 (78 UNMAPPED files)",
             "F19 (host receipts not reproduced by another agent)")
WORDS_NEVER_WRITTEN_ABOUT_B1 = ("clean", "safe", "approved", "ownership", "legal")
# WV2-20 (card t_7a439644): the provenance re-run on the wheel v2 tree supersedes the review of TREE_OF_RECORD. The row quotes only values recorded
# in the report card t_27d281ea (comment "WV2 PROVENANCE REPORT FULL TEXT") and its input cards; the re-run is evidence, not a new acceptance.
RERUN_TREE = "6e4869de2f1ba897c3a1edf4d190c90a1b5575c63f7d81614de22c4841b97047"
RERUN_COPY_TREE = "d27492994b616df02ba1cd6f7f523cc5b85d6e711a9fc2c1d3159935b80ea10f"
REPORT_COMMENT = "`WV2 PROVENANCE REPORT FULL TEXT`"
REPORT_CARDS = ("t_27d281ea", "t_e28e8a9a", "t_ef24ddd5", "t_ab42cdd7", "t_1dca8aea")
RERUN_LIMITS = ("authorship and history were not re-run (no commit exists, and the earlier map covers the earlier tree only)",
                "stay open as accepted limits of the earlier decision", "the reviews were made by one model family")
# REL-11 (card t_a3441953): old pin "all 266 text-scan groups ..." -> "all 270 text-scan groups ..." (270 = 164 reused + 106 classified again on the release tree).
RERUN_RESULT = ("the five tool digests of the host (CPython 3.12.3 and 3.14.9) equal those of the sandbox (CPython 3.11.18)",
                "all 270 text-scan groups are classified, with 19 findings, all PERSONAL_DATA",
                "0 THIRD_PARTY_TEXT, 0 SECRET and 0 UNSURE", "7 of 7 references were cloned", "0 pairs were flagged against them",
                "30 pairs were read (0 LIKELY_COPY, 0 UNSURE)", "39 gave NO MATCH, 1 a COMMON PHRASE and 0 a CANDIDATE MATCH")
# REL-11 (card t_a3441953): the provenance re-run on the release tree TD-P supersedes the wheel v2 re-run. The row quotes only values recorded in the
# report card t_f94616cb (comment "REL PROV REPORT FULL TEXT") and its input cards. B1 stays OWNER-ACCEPTED as the owner's earlier decision of 2026-11-29;
# no agent reviews, approves or extends that decision to the release tree.
RELEASE_TREE = "7068094d9c0b484fa0dc4e697d5b926ad22451ca0fd7d71dbdba3d2ddb850253"
RELEASE_COPY_TREE = "2f48d3d71597bb1b3cb698272f6d5687ffa2059325838d9ad84c386c6acb5a9a"
RELEASE_WHEEL = "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
RELEASE_REPORT_COMMENT = "`REL PROV REPORT FULL TEXT`"
RELEASE_REPORT_CARDS = ("t_f94616cb", "t_9dc6a909", "t_65b80161", "t_5ba05eb4", "t_ca02622c")
RELEASE_WHEEL_CARD = "t_21e9bc7e"
SECOND_SUPERSESSION = "That re-run is in turn superseded by a provenance re-run on the release tree"
RELEASE_FACTS = ("2 new files, 32 changed files (README.md among them, as new text), 0 deleted files and 455 unchanged files",
                 "164 groups reused from the wheel v2 classification because their file has the same sha256 in both trees, 106 classified again",
                 "the clone scan of the 34 new and changed files against those references was NOT RUN (only a controls-only run was made)",
                 "so that result is not extended to them",
                 "27 NO MATCH, 3 COMMON PHRASE and 0 MATCH", "the 34 sample items of unchanged files were not searched",
                 "on the release tree no reference scan was run",
                 "the final tree will differ from the tree of record by exactly the files this edit changes, the row and the tests that pin it",
                 "(the wheel v2 re-run was not one either)")
WORDS_NEVER_WRITTEN_IN_THE_RELEASE_ROW = ("clean", "safe", "approved", "licensed", "legally")
# WV2-6: the MIT LICENSE file is in force; B2 is PARTIAL (file present; no contribution policy defined yet; legal review declined by the owner).
# The note below the table states the facts and gives no legal opinion. REL-2 (card t_a606bba2), owner chat 2026-12-05: contributions are
# welcome; no contribution policy (DCO or CLA) is defined yet. Old pin -> new pin: "contributions are not accepted at this time" -> CONTRIBUTIONS_WELCOME;
# "the owner deferred a contribution policy beyond \"not accepted\"" -> NO_POLICY_YET.
CONTRIBUTIONS_WELCOME = "contributions are welcome; no contribution policy (DCO or CLA) is defined yet"
NO_POLICY_YET = "no contribution policy exists yet (no DCO, no CLA, no CONTRIBUTING file)"
LICENSE_NOTE_FRAGMENTS = ("MIT", "copyright holder", "\u00c7a\u011fda\u015f Pullu", "2026", "`LICENSE`", "by the owner's choice", "no legal opinion",
                          CONTRIBUTIONS_WELCOME, "licenses/LICENSE")
B2_FRAGMENTS = ("the MIT `LICENSE` file is present by the owner's choice", CONTRIBUTIONS_WELCOME,
                NO_POLICY_YET, "legal review declined by the owner")
PARTIAL_CLAUSE = "for B2 the same word means that part of the row is done and the rest is a stated owner deferral or NOT RUN"
CURRENT_SENTENCE = ("The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; "
                    "this is not a release.")

PINNED = {
    "B1": ("Dependency and provenance review", OWNER_ACCEPTED, "human decision"),
    "B2": ("Final license selection", "PARTIAL", "human decision"),
    "B3": ("Signing decision", OWNER_ACCEPTED, "human decision"),  # REL-2: BLOCKED -> OWNER-ACCEPTED (owner chat 2026-12-05: no signing)
    "B4": ("Builder identity", "BLOCKED", "human decision"),
    "B9": ("Independent rebuild", "NOT DONE", "later phase"),
    "B10": ("Security-boundary verification", OWNER_ACCEPTED, "later phase"),  # REL-2: NOT DONE -> OWNER-ACCEPTED (risk acceptance, no review)
    "B11": ("Docs labelling", OWNER_ACCEPTED, "later phase"),  # REL-2: NOT DONE -> OWNER-ACCEPTED (README is the only user-facing document)
    "B12": ("Human product acceptance of P1", OWNER_ACCEPTED, "human decision"),
    "B13": ("Human product acceptance of P2", OWNER_ACCEPTED, "human decision"),
    "B14": ("Publication channel", "NOT DONE", "human decision"),
    "B15": ("Human acceptance of P3.1", OWNER_ACCEPTED, "human decision"),
}


def rows_of(text):
    start = text.index("\n## 2. What blocks a public release\n")
    end = text.index("\n## 3. ", start)
    table = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in text[start:end].splitlines() if line.startswith("| B")]
    return {row[0]: row for row in table}


def tested_pass(matrix, os_name, cpython_prefix):
    return any(field["status"] == "TESTED-PASS" for row in matrix["rows"] if row["os"] == os_name and str(row["cpython"]).startswith(cpython_prefix)
               for field in row["package_install_lifecycle"].values())


def problems(text, matrix, receipts):
    rows = rows_of(text)
    found = []
    for name, (topic, status, owner) in PINNED.items():
        row = rows.get(name)
        if row is None or topic not in row[1] or row[2] != status or row[3] != owner:
            found.append("%s changed meaning: expected %s / %s / %s" % (name, topic, status, owner))
    for name, row in rows.items():
        if re.search(r"\bDONE\b", row[2].replace("NOT DONE", "")):
            found.append("%s is DONE" % name)
    macos = [item for item in receipts["receipts"] if item["os"] == "macOS" and item["kind"] == "lifecycle-gate"]
    latest_macos = max(macos, key=lambda item: item["run"])["verdict"] if macos else None
    if latest_macos == "PASS" and tested_pass(matrix, "macOS", "3.1"):
        macos_status = "PARTIAL"
    elif latest_macos == "FAIL":
        macos_status = "FAIL"
    else:
        macos_status = "NOT RUN"
    expected = {
        "B5": "PARTIAL" if tested_pass(matrix, "Linux", "3.12") else "NOT RUN",
        "B6": "NOT RUN" if not tested_pass(matrix, "Linux", "3.13") else "PARTIAL",
        "B7": macos_status,
        "B8": "PARTIAL" if any(item["kind"] == "production-entry" for item in receipts["receipts"]) else "NOT RUN",
    }
    for name, status in expected.items():
        if rows[name][2] != status:
            found.append("%s is %s but the receipts give %s" % (name, rows[name][2], status))
    known = {item["id"] for item in receipts["receipts"]}
    for cited in set(re.findall(r"\bP[12]-[A-Za-z0-9.-]+[A-Za-z0-9]", text)):
        if cited not in known:
            found.append("unknown receipt id %s" % cited)
    return found


class BlockersMatchEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.text = smc.read(BLOCKERS)
        self.matrix, self.receipts = smc.load_documents(DOCS)

    def test_the_real_blockers_document_is_consistent_with_the_receipts(self):
        self.assertEqual(problems(self.text, self.matrix, self.receipts), [])

    def test_dependency_license_signing_and_macos_rows_are_never_done(self):
        rows = rows_of(self.text)

        for name in ("B1", "B2", "B3", "B7"):
            with self.subTest(row=name):
                self.assertNotIn("DONE", rows[name][2].replace("NOT DONE", ""))
        for name in ("B2", "B7"):
            with self.subTest(row=name):
                self.assertIn(rows[name][2], ("BLOCKED", "NOT RUN", "FAIL", "PARTIAL"))
        self.assertEqual(rows["B1"][2], OWNER_ACCEPTED)
        self.assertEqual(rows["B3"][2], OWNER_ACCEPTED)  # REL-2: was in the tuple above; an owner decision, never DONE

    def test_b12_records_the_owner_acceptance_of_p1_with_date_and_exact_scope(self):
        row = rows_of(self.text)["B12"]
        text = " ".join(row)

        self.assertEqual(row[2], OWNER_ACCEPTED)
        for fragment in (ACCEPTANCE_DATE, ACCEPTANCE_SCOPE, "t_078e1f6d"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_b13_records_option_b_for_p2_1_to_p2_4_and_releases_only_p3_1(self):
        row = rows_of(self.text)["B13"]
        text = " ".join(row)

        self.assertEqual(row[2], OWNER_ACCEPTED)
        for fragment in (ACCEPTANCE_DATE, ACCEPTANCE_SCOPE, "P2.1-P2.4", "option B", "evidence-complete-so-far", "P3.1 only",
                         "Phase 3 exit gate is not declared met", "B1-B11 and B14 keep the status shown in this table"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_the_acceptance_rows_make_no_support_or_release_claim(self):
        rows = rows_of(self.text)

        for name in ("B1", "B12", "B13", "B15"):
            text = " ".join(rows[name])
            with self.subTest(row=name):
                self.assertNotRegex(text, r"(?i)\b(is|are|now|fully|officially)\s+(supported|released|production-ready)\b")
                self.assertNotIn("macOS arm64 tested", text)

    def test_the_status_vocabulary_explains_owner_accepted_as_not_a_pass(self):
        vocabulary = " ".join(self.text[self.text.index("Status words:"):self.text.index("\n## 2. ")].split())

        self.assertIn("`OWNER-ACCEPTED`", vocabulary)
        self.assertIn("not a pass, not a support claim and not a release", vocabulary)

    def test_the_acceptance_leaves_the_other_open_rows_as_they_were(self):
        rows = rows_of(self.text)

        # REL-2: B3, B10 and B11 are OWNER-ACCEPTED since the owner chat of 2026-12-05; B4, B9 and B14 keep their status.
        self.assertEqual(rows["B4"][2], "BLOCKED")
        for name in ("B3", "B10", "B11"):
            self.assertEqual(rows[name][2], OWNER_ACCEPTED)
        for name in ("B9", "B14"):
            self.assertEqual(rows[name][2], "NOT DONE")

    def test_b1_records_the_owner_decision_as_an_evidence_review_with_its_limits(self):
        row = rows_of(self.text)["B1"]
        text = " ".join(" ".join(row).split())

        self.assertEqual(row[2], OWNER_ACCEPTED)
        self.assertEqual(row[3], "human decision")
        for fragment in (DECISION_DATE, B1_PHRASE, "t_c97fba7d", "PV-12 comment 571", TREE_OF_RECORD, "this edit changes the tree",
                         "owner decision on an evidence review, not a pass, not a support claim and not a release",
                         "B2, B3, B4, B9, B14 and every other row keep the status shown in this table") + B1_LIMITS:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_b1_uses_the_word_closed_only_inside_the_exact_phrase(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        self.assertEqual(text.count(B1_PHRASE), 1)
        self.assertNotIn("closed", text.replace(B1_PHRASE, "").lower())

    def at(self, text, fragment):
        self.assertIn(fragment, text)
        return text.index(fragment)

    def test_b1_says_the_review_of_the_earlier_tree_is_superseded_before_it_names_the_rerun_tree(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())
        earlier, superseded = self.at(text, TREE_OF_RECORD), self.at(text, "is superseded by a provenance re-run")

        self.assertEqual(text.count(TREE_OF_RECORD), 1)
        self.assertIn("The review of that tree is superseded", text)
        # REL-11: old pin count("superseded") == 1 -> 2 (the second sentence supersedes the wheel v2 re-run); the other assertions are unchanged.
        self.assertEqual(text.count("superseded"), 2)
        self.assertEqual(text.count(RERUN_TREE), 1)
        self.assertLess(earlier, superseded)
        self.assertLess(superseded, self.at(text, RERUN_TREE))
        self.assertIn("Tree of record of the re-run: sha256 " + RERUN_TREE + ", 488 files", text)
        self.assertIn("without the `.git` pointer file: sha256 " + RERUN_COPY_TREE + ", 487 files", text)

    def test_b1_supersedes_the_wheel_v2_rerun_by_the_release_tree_before_it_names_the_release_tree(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        for digest in (RELEASE_TREE, RELEASE_COPY_TREE):
            with self.subTest(digest=digest):
                self.assertEqual(text.count(digest), 1)
        self.assertEqual(text.count(SECOND_SUPERSESSION), 1)
        self.assertIn("Tree of record of the release re-run: sha256 " + RELEASE_TREE + ", 490 files", text)
        self.assertIn("(the same tree copied without the `.git` pointer file: sha256 " + RELEASE_COPY_TREE + ", 489 files)", text)
        self.assertLess(self.at(text, RERUN_COPY_TREE), self.at(text, SECOND_SUPERSESSION))
        self.assertLess(self.at(text, SECOND_SUPERSESSION), self.at(text, RELEASE_TREE))
        self.assertLess(self.at(text, RELEASE_TREE), self.at(text, RELEASE_COPY_TREE))
        self.assertLess(self.at(text, RELEASE_COPY_TREE), self.at(text, "this edit changes the tree"))
        self.assertLess(self.at(text, TREE_OF_RECORD), self.at(text, RERUN_TREE))

    def test_b1_names_the_new_wheel_by_its_full_sha256_and_the_card_that_built_it(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        self.assertEqual(text.count(RELEASE_WHEEL), 1)
        self.assertEqual(text.count(RELEASE_WHEEL_CARD), 1)
        self.assertIn("it covers the wheel v3 bundle of card " + RELEASE_WHEEL_CARD + ", whose wheel hermes_second_brain-0.1.0-py3-none-any.whl has sha256 " + RELEASE_WHEEL, text)
        self.assertLess(self.at(text, RELEASE_COPY_TREE), self.at(text, RELEASE_WHEEL))

    def test_b1_names_the_release_report_comment_and_the_cards_of_the_release_rerun(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        self.assertEqual(text.count(RELEASE_REPORT_COMMENT), 1)
        for card in RELEASE_REPORT_CARDS:
            with self.subTest(card=card):
                self.assertEqual(text.count(card), 1)
        self.assertIn("(card t_f94616cb, comment " + RELEASE_REPORT_COMMENT + "; inputs: cards t_9dc6a909, t_65b80161, t_5ba05eb4, t_ca02622c)", text)

    def test_b1_states_the_release_delta_the_reuse_rule_and_what_was_not_run(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        for fragment in RELEASE_FACTS:
            with self.subTest(fragment=fragment):
                self.assertEqual(text.count(fragment), 1)

    def test_b1_stays_owner_accepted_and_claims_no_agent_review_approval_or_extension(self):
        row = rows_of(self.text)["B1"]
        text = " ".join(" ".join(row).split())

        self.assertEqual(row[2], OWNER_ACCEPTED)
        self.assertEqual(row[3], "human decision")
        self.assertEqual(text.count(OWNER_ACCEPTED), 2)
        for fragment in ("not a pass", "not a support claim", "not a release", "not a new acceptance", "the owner may re-decide"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        for word in WORDS_NEVER_WRITTEN_IN_THE_RELEASE_ROW:
            with self.subTest(word=word):
                self.assertIsNone(re.search(r"(?i)\b%s\b" % word, text))
        # The only agent named in the row is the one of the owner's own limit F19 ("host receipts not reproduced by another agent").
        self.assertEqual(text.count("another agent"), 1)
        self.assertIsNone(re.search(r"(?i)\b(agents?|reviewers?|sbreviewer|sbarchitect|sbimplementer)\b|approv", text.replace("not reproduced by another agent", "")))
        self.assertEqual(re.findall(r"(?i)\bextend\w*", text), ["extended"])
        self.assertIn("so that result is not extended to them", text)

    def test_b1_says_that_this_edit_and_any_later_edit_change_the_tree(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        for fragment in ("this edit changes the tree, so those digests describe the tree as it was before this edit",
                         "any later edit, the exit documents included, changes it again"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertLess(self.at(text, RERUN_TREE), self.at(text, "this edit changes the tree"))

    def test_b1_names_the_report_comment_and_the_cards_of_the_rerun(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        self.assertIn(REPORT_COMMENT, text)
        for card in REPORT_CARDS:
            with self.subTest(card=card):
                self.assertEqual(text.count(card), 1)
        self.assertIn("(card t_27d281ea, comment " + REPORT_COMMENT + "; inputs: cards t_e28e8a9a, t_ef24ddd5, t_ab42cdd7, t_1dca8aea)", text)

    def test_b1_keeps_owner_accepted_only_as_the_earlier_decision_and_says_the_rerun_is_not_a_new_acceptance(self):
        row = rows_of(self.text)["B1"]
        text = " ".join(" ".join(row).split())

        self.assertEqual(row[2], OWNER_ACCEPTED)
        self.assertEqual(text.count(OWNER_ACCEPTED), 2)
        self.assertIn(OWNER_ACCEPTED + " here is an owner decision on an evidence review, not a pass, not a support claim and not a release", text)
        for fragment in ("That decision is an earlier decision on the earlier tree",
                         "The re-run is evidence for the owner, not a new acceptance",
                         "no owner decision on it is recorded in this document, and the owner may re-decide"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertLess(self.at(text, "earlier decision on the earlier tree"), self.at(text, "not a new acceptance"))

    def test_b1_states_the_rerun_result_with_recorded_counts_and_keeps_every_limit(self):
        text = " ".join(" ".join(rows_of(self.text)["B1"]).split())

        for fragment in RERUN_RESULT + RERUN_LIMITS + B1_LIMITS:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertLess(self.at(text, "Re-run result:"), self.at(text, "Limits:"))
        self.assertNotRegex(text, r"(?i)\b(is|are|was|were|now|fully|officially)\s+(supported|released|production-ready|clean|safe|approved)\b")

    def test_b1_and_the_license_note_never_use_the_words_clean_safe_approved_ownership_or_legal(self):
        note = self.text[self.text.index("\nNote on B2"):self.text.index("\n## 3. ")]
        # The note must say "no legal opinion"; that fixed phrase is the only place the word "legal" may stand in it.
        for label, text in (("B1", " ".join(rows_of(self.text)["B1"])), ("B15", " ".join(rows_of(self.text)["B15"])),
                            ("note", note.replace("no legal opinion", ""))):
            for word in WORDS_NEVER_WRITTEN_ABOUT_B1:
                with self.subTest(part=label, word=word):
                    self.assertIsNone(re.search(r"(?i)\b%s\b" % word, text))

    def test_b2_is_partial_with_the_contract_reason_and_the_note_states_the_facts_of_the_licence_file(self):
        rows = rows_of(self.text)
        note = " ".join(self.text[self.text.index("\nNote on B2"):self.text.index("\n## 3. ")].split())
        b2 = " ".join(" ".join(rows["B2"]).split())

        for fragment in LICENSE_NOTE_FRAGMENTS:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, note)
        for fragment in B2_FRAGMENTS:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, b2)
        self.assertEqual(rows["B2"][2], "PARTIAL")
        self.assertIn(CURRENT_SENTENCE, " ".join(self.text.split()))
        for stale in ("verify rejects any extra dist-info member", "no LICENSE file", "not in force", "private and unlicensed",
                      "later LICENSE card", "not a status change of B2"):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, " ".join(self.text.split()))

    def test_b2_is_never_owner_accepted_and_never_done(self):
        self.assertNotIn(rows_of(self.text)["B2"][2], (OWNER_ACCEPTED, "DONE"))

    def test_the_status_vocabulary_has_the_partial_clause_for_b2(self):
        vocabulary = " ".join(self.text[self.text.index("Status words:"):self.text.index("\n## 2. ")].split())

        self.assertIn(PARTIAL_CLAUSE, vocabulary)

    def test_the_status_line_carries_the_status_reason_text_of_the_build_script(self):
        from lifecycle.release_bundle_support import load_script
        scope = " ".join(self.text[self.text.index("\n## 1. "):self.text.index("\n## 2. ")].split())

        self.assertIn("`private-blocked`: " + load_script().RELEASE_STATUS_REASON, scope)
        self.assertNotIn("final license selection are not done", scope)

    def test_b15_records_the_p3_1_acceptance_as_evidence_complete_so_far_and_releases_nothing_else(self):
        row = rows_of(self.text)["B15"]
        text = " ".join(" ".join(row).split())

        self.assertEqual(row[2], OWNER_ACCEPTED)
        self.assertEqual(row[3], "human decision")
        for fragment in (DECISION_DATE, ACCEPTANCE_SCOPE, "P3.1", "option A", "t_c35189eb", "evidence-complete-so-far",
                         "P3.2-P3.5 are not released", "P3.5 needs a separate approval", "macOS arm64 for P3.1, power loss and a real read-only mount stay NOT RUN"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_the_status_vocabulary_says_that_for_b1_owner_accepted_is_a_decision_on_an_evidence_review(self):
        vocabulary = " ".join(self.text[self.text.index("Status words:"):self.text.index("\n## 2. ")].split())

        self.assertIn("for B1, an owner decision on an evidence review with named limits", vocabulary)

    def test_the_scope_section_names_every_owner_decision_row_and_both_dates(self):
        scope = " ".join(self.text[self.text.index("\n## 1. "):self.text.index("\n## 2. ")].split())

        for fragment in ("Rows B1, B12, B13 and B15 record decisions the owner took on 2026-11-28 and 2026-11-29 outside this document",
                         "claims no acceptance of its own and every other row keeps its status"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, scope)

    def test_the_lifecycle_index_says_b1_is_an_owner_decision_on_an_evidence_review_and_keeps_license_and_signing_open(self):
        index = " ".join(smc.read(os.path.join(DOCS, "README.md")).split())

        # REL-2: old pin "license, signing and the rest of the macOS arm64 evidence stay open" -> the two sentences below (signing is an owner decision).
        self.assertIn("the contribution policy of the license row and the rest of the macOS arm64 evidence stay open", index)
        self.assertIn("B3, signing, is OWNER-ACCEPTED as an owner decision of 2026-12-05 (no signing; the release is unsigned), not a pass", index)
        self.assertNotIn("license, signing and the rest of the macOS arm64 evidence stay open", index)
        self.assertIn("B1, dependency and provenance review, is OWNER-ACCEPTED as an owner decision on an evidence review with limits, not a pass", index)
        self.assertNotIn("dependency review, license, signing", index)

    def test_a_b1_turned_back_to_blocked_or_a_missing_b15_is_caught(self):
        rows = rows_of(self.text)
        back = self.text.replace("| B1 | " + rows["B1"][1] + " | " + OWNER_ACCEPTED, "| B1 | " + rows["B1"][1] + " | BLOCKED", 1)
        without = "\n".join(line for line in self.text.splitlines() if not line.startswith("| B15 |"))

        self.assertNotEqual(back, self.text)
        self.assertTrue([line for line in problems(back, self.matrix, self.receipts) if line.startswith("B1 changed meaning")])
        self.assertNotEqual(without, self.text)
        self.assertTrue([line for line in problems(without, self.matrix, self.receipts) if line.startswith("B15 changed meaning")])

    def test_a_b13_turned_back_to_blocked_is_caught(self):
        rows = rows_of(self.text)
        back = self.text.replace("| B13 | " + rows["B13"][1] + " | " + OWNER_ACCEPTED, "| B13 | " + rows["B13"][1] + " | BLOCKED", 1)

        self.assertNotEqual(back, self.text)
        self.assertTrue([line for line in problems(back, self.matrix, self.receipts) if line.startswith("B13 changed meaning")])

    def test_a_row_turned_done_is_caught(self):
        for name in ("B1", "B2", "B3", "B7"):
            rows = rows_of(self.text)
            mutated = self.text.replace(rows[name][0] + " | " + rows[name][1] + " | " + rows[name][2], rows[name][0] + " | " + rows[name][1] + " | DONE", 1)
            with self.subTest(row=name):
                self.assertNotEqual(mutated, self.text)
                self.assertTrue([line for line in problems(mutated, self.matrix, self.receipts) if "DONE" in line or "changed meaning" in line or "receipts give" in line])

    def test_b7_is_partial_for_the_one_macos_row_that_passes_and_keeps_run_1_as_history(self):
        row = rows_of(self.text)["B7"]
        text = " ".join(row)

        self.assertEqual(row[2], "PARTIAL")
        for fragment in (ONE_ROW, "P2-M-v2-cp3.13.5-conda-plain", "P2-M-v1-cp3.13.5-conda-plain", "verdict FAIL, LG-UNIT only", "is kept as history",
                         "not observed on macOS", "NOT RUN: python.org and Homebrew CPython, and CPython 3.12 and 3.14, on macOS arm64",
                         "P2-M-NOTRUN", "host skill loading on macOS", "power loss", "5 real read-only-mount tests", "No support claim"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertNotIn("until a new owner-supplied run has verdict PASS", text)
        self.assertEqual(rows_of(self.text)["B8"][2], "PARTIAL")
        # card t_aecb1b3e: `shasum -a 256 -c SHA256SUMS` on macOS ran once, in the owner-supplied Path B run; B8 stays PARTIAL
        b8 = rows_of(self.text)["B8"][4]
        for fragment in ("ran once, in the owner-supplied macOS Path B run", "PB-M-v2-pip-cp3.13.5", "not reproduced by any agent", "5 files OK",
                         "Neither Path A macOS receipt (run 1 or run 2, the old wheel) shows a run of it", "not exercised on any other macOS host"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, b8)
        self.assertNotIn("NOT RUN (neither macOS receipt, run 1 or run 2, shows a run of it)", b8)
        self.assertIn("The zipapp run outside the gate on CPython 3.12.3 is now recorded once, inside the install-skill harness only", b8)
        self.assertIn("are NOT RUN on every interpreter: no production-entry receipt exists for the wheel v2", b8)

    def test_a_b7_that_says_anything_but_partial_while_a_macos_tested_pass_exists_is_caught(self):
        rows = rows_of(self.text)
        for wrong in ("NOT RUN", "FAIL", "PASS", "DONE"):
            mutated = self.text.replace("| B7 | " + rows["B7"][1] + " | PARTIAL", "| B7 | " + rows["B7"][1] + " | " + wrong, 1)
            with self.subTest(wrong=wrong):
                self.assertNotEqual(mutated, self.text)
                self.assertTrue([line for line in problems(mutated, self.matrix, self.receipts) if line.startswith("B7 is " + wrong + " but the receipts give PARTIAL")])

    def test_b7_follows_the_latest_macos_run_and_the_matrix(self):
        rows = rows_of(self.text)
        latest = copy.deepcopy(self.receipts)
        next(item for item in latest["receipts"] if item["id"] == "P2-M-v2-cp3.13.5-conda-plain")["verdict"] = "FAIL"
        without_pass = copy.deepcopy(self.matrix)
        for row in without_pass["rows"]:
            for field in row["package_install_lifecycle"].values():
                if row["os"] == "macOS":
                    field["status"] = "NOT RUN"
        without_macos = copy.deepcopy(self.receipts)
        without_macos["receipts"] = [item for item in without_macos["receipts"] if item["os"] != "macOS" or item["kind"] != "lifecycle-gate"]

        self.assertEqual(rows["B7"][2], "PARTIAL")
        for case, matrix, receipts, expected in (("latest run FAIL", self.matrix, latest, "FAIL"), ("no TESTED-PASS cell", without_pass, self.receipts, "NOT RUN"),
                                                 ("no macOS run", without_pass, without_macos, "NOT RUN")):
            with self.subTest(case=case):
                self.assertTrue([line for line in problems(self.text, matrix, receipts) if line == "B7 is PARTIAL but the receipts give " + expected])
                self.assertIn(expected, B7_STATUSES)

    def test_a_platform_row_that_runs_ahead_of_the_receipts_is_caught(self):
        rows = rows_of(self.text)
        ahead = self.text.replace("| B6 | " + rows["B6"][1] + " | NOT RUN", "| B6 | " + rows["B6"][1] + " | PARTIAL", 1)

        self.assertTrue([line for line in problems(ahead, self.matrix, self.receipts) if "B6" in line])

    def test_a_cited_receipt_id_that_does_not_exist_is_caught(self):
        self.assertTrue([line for line in problems(self.text + "\nSee P2-L-v9-cp3.99-plain.\n", self.matrix, self.receipts) if "unknown receipt id" in line])


# ---- REL-2 (card t_a606bba2): the owner decisions of the owner chat of 2026-12-05 -------------------------------------------------------------
# OWNER-ACCEPTED here is an owner decision: never a pass, never a support claim, never a release. B4, B9 and B14 keep their status and say STILL OPEN.
OWNER_CHAT = "owner chat, 2026-12-05"
SENSE_B3 = "owner decision: no signing; the release is unsigned"
SENSE_B10 = "closed by the owner as a risk acceptance without a non-author review; no independent review exists"
SENSE_B11 = ("owner decision: README.md is the only user-facing document; the developer and evidence documents under docs/ "
             "are not user-facing and are not shipped")
ACCEPTED_SENTENCE = "OWNER-ACCEPTED here is an owner decision, not a pass, not a support claim and not a release"
HISTORY_MARKERS = ("Earlier text, kept as history:", "Observed today:")
FORBIDDEN_NEW_WORDS = ("clean", "safe", "approved", "certified", "supported")
NEGATIONS = re.compile(r"\b(no|not|nothing|never|none|until|neither|without|unsigned)\b", re.I)
CLAIM_WORDS = re.compile(r"\b(exists?|built|rebuilt|pushed|uploaded|signed|published|released|reviewed|done|completed|made|performed)\b", re.I)
# row -> (status, exact-case fragments, case-insensitive fragments)
ROW_PINS = {
    "B3": (OWNER_ACCEPTED, (ACCEPTED_SENTENCE, "unsigned"),
           (SENSE_B3, OWNER_CHAT, "the bundle stays unsigned", "no signature")),
    "B10": (OWNER_ACCEPTED, (ACCEPTED_SENTENCE, "no independent review exists", "unsigned bundle"),
            (SENSE_B10, OWNER_CHAT, "no independent review of the trust boundaries was done", "this is a risk acceptance and not a review",
             "the existing P1/P2 tests remain the only checks")),
    "B11": (OWNER_ACCEPTED, (ACCEPTED_SENTENCE, "README.md is the only user-facing document", "not shipped", "t_63938b3b", "REL-1",
                             "docs/DEVELOPMENT.md", "docs/ARCHITECTURE_DECISIONS.md", "AD-9", "so the wheel does not ship it", "human read-through"),
            (SENSE_B11, OWNER_CHAT, "checked sentence by sentence", "against the code, the contract and the receipts",
             "an agent check plus the owner's own reading, not an independent human review", "P1 frozen files", "stay as history", "are not edited")),
    "B4": ("BLOCKED", ("STILL OPEN until his own build receipt exists", "1700000000", "0.1.0", "Name the builder",
                       "the OWNER builds the real release himself on his Mac"),
           (OWNER_CHAT, "so that his build can reproduce the hashes", "the runbook is a later card of the release-prep graph (the owner kit)",
            "version 0.1.0 is confirmed by the owner", "the package version literal is not changed")),
    "B9": ("NOT DONE", ("STILL OPEN until his receipt exists", "SAME toolchain pin (setuptools 79.0.1)", "NOT a toolchain-independent check",
                        "Observed today: the same toolchain and builder only", "That is not an independent rebuild, and B9 stays NOT DONE"),
           (OWNER_CHAT, "his Mac rebuild is the independent rebuild", "a second builder and a second host")),
    "B14": ("NOT DONE", ("STILL OPEN until his receipts exist", "Nothing is pushed or uploaded", "git push to GitHub", "an upload to PyPI"),
            (OWNER_CHAT, "channel chosen by the owner", "both done by the owner himself, not by an agent")),
}
STATUS_TABLE = {"B1": OWNER_ACCEPTED, "B2": "PARTIAL", "B3": OWNER_ACCEPTED, "B4": "BLOCKED", "B5": "PARTIAL", "B6": "NOT RUN", "B7": "PARTIAL",
                "B8": "PARTIAL", "B9": "NOT DONE", "B10": OWNER_ACCEPTED, "B11": OWNER_ACCEPTED, "B12": OWNER_ACCEPTED, "B13": OWNER_ACCEPTED,
                "B14": "NOT DONE", "B15": OWNER_ACCEPTED}


def decision_part(cell):
    """The text of a row cell that this card wrote: everything before the first history marker (history keeps its old words)."""
    flat = " ".join(cell.split())
    cuts = [flat.index(marker) for marker in HISTORY_MARKERS if marker in flat]
    return flat[:min(cuts)] if cuts else flat


def owner_decision_problems(text):
    rows = rows_of(text)
    found = ["%s is %s, expected %s" % (name, rows[name][2], status) for name, status in STATUS_TABLE.items() if name in rows and rows[name][2] != status]
    found += ["%s is missing" % name for name in STATUS_TABLE if name not in rows]
    for name, (status, exact, lower) in ROW_PINS.items():
        if name not in rows:
            continue
        flat = " ".join(rows[name][4].split())
        found += ["%s lacks %r" % (name, fragment) for fragment in exact if fragment not in flat]
        found += ["%s lacks %r" % (name, fragment) for fragment in lower if fragment.lower() not in flat.lower()]
        part = decision_part(rows[name][4])
        found += ["%s uses the word %r" % (name, word) for word in FORBIDDEN_NEW_WORDS if re.search(r"(?i)\b%s\b" % word, part)]
        for sentence in re.split(r"(?<=[.;])\s+", part):
            if CLAIM_WORDS.search(sentence) and not NEGATIONS.search(sentence):
                found.append("%s makes a claim without a negation: %r" % (name, sentence))
    return found


def change_row(text, name, old, new):
    line = next(line for line in text.splitlines() if line.startswith("| %s |" % name))
    assert old in line, (name, old)
    mutated = text.replace(line, line.replace(old, new, 1), 1)
    assert mutated != text
    return mutated


class OwnerDecisionsOfDecember5Test(unittest.TestCase):
    def setUp(self):
        self.text = smc.read(BLOCKERS)
        self.rows = rows_of(self.text)

    def test_the_real_document_has_no_problem(self):
        self.assertEqual(owner_decision_problems(self.text), [])

    def test_the_status_table_of_all_fifteen_rows_is_pinned(self):
        self.assertEqual({name: row[2] for name, row in self.rows.items()}, STATUS_TABLE)

    def test_b3_b10_and_b11_are_owner_accepted_and_b4_b9_and_b14_keep_their_status(self):
        for name in ("B3", "B10", "B11"):
            self.assertEqual(self.rows[name][2], OWNER_ACCEPTED)
        self.assertEqual(self.rows["B4"][2], "BLOCKED")
        for name in ("B9", "B14"):
            self.assertEqual(self.rows[name][2], "NOT DONE")

    def test_the_three_open_decision_rows_say_still_open_and_the_three_closed_ones_do_not(self):
        for name in ("B4", "B9", "B14"):
            self.assertEqual(" ".join(self.rows[name]).count("STILL OPEN"), 1, name)
        for name in ("B3", "B10", "B11"):
            self.assertNotIn("STILL OPEN", " ".join(self.rows[name]), name)

    def test_the_senses_stand_word_for_word_in_exactly_one_row_each(self):
        flat = {name: " ".join(row[4].split()).lower() for name, row in self.rows.items()}
        for name, sense in (("B3", SENSE_B3), ("B10", SENSE_B10), ("B11", SENSE_B11)):
            with self.subTest(row=name):
                self.assertEqual([other for other, text in flat.items() if sense.lower() in text], [name])

    def test_b10_says_plainly_that_no_review_was_done(self):
        text = " ".join(self.rows["B10"][4].split())

        self.assertIn("no independent review exists", text)
        self.assertIn("No independent review of the trust boundaries was done", text)
        self.assertNotRegex(text, r"(?i)\b(was|were|has been|have been) (reviewed|audited|verified)\b")

    def test_every_new_row_cites_the_owner_chat_and_never_quotes_more_than_the_senses(self):
        for name in ROW_PINS:
            with self.subTest(row=name):
                self.assertEqual(decision_part(self.rows[name][4]).lower().count(OWNER_CHAT), 1)

    def test_a_flipped_status_a_forbidden_word_and_a_dropped_sense_are_each_caught(self):
        for label, mutated in (
                ("B10 flipped to PARTIAL", change_row(self.text, "B10", "| OWNER-ACCEPTED |", "| PARTIAL |")),
                ("approved in B10", change_row(self.text, "B10", "Source:", "This approved text. Source:")),
                ("safe in B3", change_row(self.text, "B3", "Source:", "The safe bundle. Source:")),
                ("clean in B9", change_row(self.text, "B9", "Source:", "A clean rebuild. Source:")),
                ("certified in B11", change_row(self.text, "B11", "Source:", "A certified text. Source:")),
                ("supported in B14", change_row(self.text, "B14", "Source:", "A supported channel. Source:")),
                ("B10 sense dropped", self.text.replace("no independent review exists", "an independent review is on file")),
                ("B3 unsigned dropped", change_row(self.text, "B3", "the release is unsigned", "the release is out")),
                ("B11 shipped", change_row(self.text, "B11", "are not shipped", "are shipped")),
                ("signature claimed", change_row(self.text, "B3", "Source:", "The bundle has been signed. Source:")),
                ("review claimed", change_row(self.text, "B10", "Source:", "The trust boundaries were reviewed. Source:")),
                ("owner build claimed", change_row(self.text, "B4", "Source:", "The owner has built the release. Source:")),
                ("upload claimed", change_row(self.text, "B14", "Source:", "The release was uploaded to PyPI. Source:")),
                ("push claimed", change_row(self.text, "B14", "Source:", "The code was pushed to GitHub. Source:")),
                ("B4 still open dropped", change_row(self.text, "B4", "STILL OPEN", "done")),
                ("B9 set done", change_row(self.text, "B9", "| NOT DONE |", "| DONE |"))):
            with self.subTest(mutation=label):
                self.assertNotEqual(mutated, self.text)
                self.assertTrue(owner_decision_problems(mutated), label)

    def test_the_scope_section_and_the_status_words_record_the_owner_chat(self):
        scope = " ".join(self.text[self.text.index("\n## 1. "):self.text.index("\n## 2. ")].split())

        for fragment in ("and except B3, B10 and B11, which the owner decided on 2026-12-05 in the owner chat (OWNER-ACCEPTED since; see the rows)",
                         "Rows B4, B9 and B14 record owner decisions of the same chat that change their text and not their status",
                         "STILL OPEN until the owner's own receipts exist",
                         "for B3, B10 and B11, an owner decision of 2026-12-05 taken in the owner chat, see the rows",
                         "for B1, an owner decision on an evidence review with named limits",
                         "claims no acceptance of its own and every other row keeps its status"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, scope)
        self.assertNotIn("every other row keeps its status, except B2 (BLOCKED until the owner's MIT `LICENSE` file was added, PARTIAL since; "
                         "see the row and the note below it).", scope)

    def test_b2_and_its_note_say_contributions_are_welcome_and_no_policy_exists(self):
        note = " ".join(self.text[self.text.index("\nNote on B2"):self.text.index("\n## 3. ")].split())
        b2 = " ".join(self.rows["B2"][4].split())

        for label, text in (("B2", b2), ("note", note)):
            with self.subTest(part=label):
                self.assertIn(CONTRIBUTIONS_WELCOME, text)
                self.assertNotRegex(text, r"(?i)not accept|inbound|outbound|\brequired\b|contributor agreement")
        self.assertIn(NO_POLICY_YET, b2)
        self.assertEqual(self.rows["B2"][2], "PARTIAL")

    def test_no_document_script_or_source_says_that_contributions_are_not_accepted(self):
        stale = re.compile(r"(?i)contributions are not accepted|not accepting contributions|contribution policy beyond \"not accepted\"")
        paths = [os.path.join(REPO_ROOT, "README.md")]
        for top in ("docs", "scripts", "src"):
            for directory, _, files in os.walk(os.path.join(REPO_ROOT, top)):
                paths += [os.path.join(directory, name) for name in files if name.endswith((".md", ".py", ".json", ".txt"))]
        hits = [os.path.relpath(path, REPO_ROOT) for path in paths if stale.search(smc.read(path))]

        self.assertEqual(hits, [])

    def test_the_package_version_literal_is_still_0_1_0_as_the_owner_confirmed(self):
        init = smc.read(os.path.join(REPO_ROOT, "src", "hermes_second_brain", "__init__.py"))

        self.assertIn('__version__ = "0.1.0"', init)
        self.assertIn("version 0.1.0 is confirmed by the owner", " ".join(self.rows["B4"][4].split()))

    def test_the_stale_statements_in_the_p1_frozen_files_stay_and_the_files_are_unchanged(self):
        baseline = {}
        with open(os.path.join(DOCS, "P1_BASELINE.sha256"), encoding="utf-8") as stream:
            for line in stream.read().splitlines():
                digest, path = line.split("  ", 1)
                baseline[path] = digest
        for relative in ("docs/DEVELOPMENT.md", "docs/ARCHITECTURE_DECISIONS.md"):
            with self.subTest(path=relative):
                with open(os.path.join(REPO_ROOT, relative), "rb") as stream:
                    self.assertEqual(hashlib.sha256(stream.read()).hexdigest(), baseline["./" + relative])
        self.assertIn("so the wheel does not ship it", smc.read(os.path.join(REPO_ROOT, "docs", "ARCHITECTURE_DECISIONS.md")))
        self.assertIn("so the wheel does not ship it", " ".join(self.rows["B11"][4].split()))

    def test_the_other_lifecycle_documents_no_longer_call_signing_an_open_blocker_or_the_builder_unnamed(self):
        support = " ".join(smc.read(os.path.join(DOCS, "SUPPORT_MATRIX.md")).split())
        packaging = " ".join(smc.read(os.path.join(DOCS, "PACKAGING_LIFECYCLE.md")).split())
        install = " ".join(smc.read(os.path.join(DOCS, "INSTALL.md")).split())
        artifact = " ".join(smc.read(os.path.join(DOCS, "RELEASE_ARTIFACT.md")).split())

        self.assertIn("Since 2026-12-05 B3, B10 and B11 read OWNER-ACCEPTED in RELEASE_BLOCKERS.md as owner decisions of the owner chat; "
                      "that is not a pass, not a support claim and not a release.", support)
        self.assertNotIn("**Signing and license** are open blockers", support)
        self.assertIn("**signing** (B3) is OWNER-ACCEPTED as an owner decision of 2026-12-05 (no signing; the release is unsigned)", support)
        self.assertIn("**License** (row B2, PARTIAL: no contribution policy is defined yet) is an open blocker in RELEASE_BLOCKERS.md", support)
        self.assertNotIn("no signing, no builder identity or epoch policy for a real release", packaging)
        for fragment in ("the owner decided on 2026-12-05 (owner chat) that there is none; the release is unsigned (B3 OWNER-ACCEPTED)",
                         "the owner builds the real release himself on his Mac with the constant epoch 1700000000 (owner chat, 2026-12-05); "
                         "STILL OPEN until his own build receipt exists (B4)", CONTRIBUTIONS_WELCOME):
            with self.subTest(document="PACKAGING_LIFECYCLE.md", fragment=fragment):
                self.assertIn(fragment, packaging)
        self.assertNotIn("The release is blocked: signing, the part of the license row that the owner deferred, the builder policy", install)
        self.assertIn("signing is an owner decision of 2026-12-05 (B3: no signing, the release is unsigned)", install)
        self.assertNotIn("the decision is a row in `RELEASE_BLOCKERS.md`", artifact)
        self.assertIn("the decision (owner chat, 2026-12-05: no signing; the release is unsigned) is row B3 of `RELEASE_BLOCKERS.md`", artifact)


if __name__ == "__main__":
    unittest.main()
