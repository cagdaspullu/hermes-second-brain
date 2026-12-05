"""User-facing documents of the wheel v2 (WV2-14): INSTALL, RELEASE_ARTIFACT, SUPPORT_MATRIX, RELEASE_BLOCKERS, README.

Pins the statements that matter: six bundle files, the install-skill section (commands parsed with the real parser, the four exit
codes, the single-path rule, the host-loading warning), the licence sentence, the old wheel hash only where it is labelled, the new
wheel hash as the current one, no e-mail address, no Operating System classifier outside a negated sentence, no host path, the
rows B1, B12, B13 and B15 unedited, and the evidence of the rows that changed. Preparation only: nothing here is a release, a
signature or a support claim. Standard library only.
"""

import hashlib
import os
import re
import shlex
import unittest

from hermes_second_brain.cli import build_parser

from lifecycle import path_b_check as pbc
from lifecycle import skill_receipts_check as skc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs")
LIFECYCLE = os.path.join(DOCS, "lifecycle")
TESTS_DIR = os.path.join(REPO_ROOT, "tests")

OLD_WHEEL = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
NEW_WHEEL = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
SDIST = "0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36"
SIX_FILES = ("hermes_second_brain-0.1.0-py3-none-any.whl", "hermes_second_brain-0.1.0.tar.gz", "second-brain-installer.pyz", "SKILL.md",
             "SHA256SUMS", "PROVENANCE.json")
# REL-2 (owner chat 2026-12-05): old pin "contributions are not accepted at this time" -> the sentence below (exact case, no lower-casing).
CONTRIBUTIONS = "contributions are welcome; no contribution policy (DCO or CLA) is defined yet"
INSTALL_SKILL_HEADING = "## 16. install-skill: the skill file from the wheel (Path A and Path B)"
# sha256 of the whole table line of each row that a later card or the owner owns: this card must not edit them.
UNTOUCHED_ROWS = {
    # B1 was replaced by card WV2-20 (t_7a439644) with the approved provenance re-run text of the wheel v2 tree, then by card REL-11 (t_a3441953)
    # with the approved provenance re-run text of the release tree (report card t_f94616cb). Old pin -> new pin: the sha256 of the WV2-20 line
    # 94bd7c7f3d4a2639df6b08dc05e4abcd8b2bd7cc2a19a67f46d0a2fe4c02f3aa -> the sha256 of the REL-11 line below.
    "B1": "a545fffe56ce56c5f0b952146612148bf470bfe3646b271a3da20078bc738c83",
    "B12": "60856d14b4272d117e65240cc1d9a2f422a4fe5e8251bff7ae634b977fc7b8d3",
    "B13": "ad6ce5f3d50b6fc912831ea512f3f8e0fd9b58c72a4456f9b0a266f15e522a7d",
    "B15": "5b349e0bcd1009de72a200a5d4d4ab767f5c014f215156e5426aa1a4bf5772aa",
}
NEGATION = re.compile(r"\b(no|not|never|nor|without|none|nothing|cannot|neither)\b", re.IGNORECASE)
GUARDED_WORDS = re.compile(r"\b(supported|production-ready|released|safe|approved)\b", re.IGNORECASE)
CLAIMS = re.compile(r"\b(is|are|was|were|now|fully|officially)\s+(supported|production-ready|released|safe|approved|clean)\b", re.IGNORECASE)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
HOST_PATHS = ("/agent-output", "/srv/second-brain", "/home/hermes", ".hermes/")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as stream:
        return stream.read()


def squeeze(text):
    return " ".join(text.split())


def section(text, heading):
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


def sentences(text):
    for block in re.split(r"\n\s*\n", text):
        units = [cell for line in block.splitlines() for cell in line.split("|")] if block.lstrip().startswith("|") else [" ".join(block.split())]
        for unit in units:
            yield from re.split(r"(?<=[.!?])\s+", unit)


def blocks_with_evidence(text):
    return [(match.group(1), match.group(2)) for match in re.finditer(r"```[a-z]*\n(.*?)```\n+(Evidence: [^\n]*)?", text, re.DOTALL)]


def paragraphs_with_heading(text):
    """(heading line above, paragraph) for every blank-line separated block of the text."""
    heading = ""
    for block in re.split(r"\n\s*\n", text):
        found = [line for line in block.splitlines() if line.startswith("#")]
        if found:
            heading = found[-1]
        yield heading, block


def lifecycle_docs():
    return sorted(name for name in os.listdir(LIFECYCLE) if name.endswith(".md"))


class BundleDescriptionTest(unittest.TestCase):
    def setUp(self):
        self.install = read(LIFECYCLE, "INSTALL.md")
        self.artifact = read(LIFECYCLE, "RELEASE_ARTIFACT.md")

    def test_install_section_three_names_the_six_files_and_the_order_of_the_two_checks(self):
        text = squeeze(section(self.install, "## 3. Verify the bundle"))

        for name in ("the wheel", "the sdist", "second-brain-installer.pyz", "`SKILL.md`", "`SHA256SUMS`", "`PROVENANCE.json`"):
            with self.subTest(name=name):
                self.assertIn(name, text)
        self.assertIn("exactly six files", text)
        self.assertLess(text.index("sha256sum -c SHA256SUMS"), text.index("release_bundle.py verify"))
        for fact in ("self-consistency", "does not prove who built", "not signed", "does not make the bundle trusted"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_install_says_that_verify_ran_on_the_host_copy_of_the_wheel_v2_with_the_receipt_text(self):
        text = squeeze(section(self.install, "## 3. Verify the bundle"))

        for fact in ("P2-L-v5", "rc 0", "CPython 3.12.3", "CPython 3.14.9", "HOST-A"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)
        self.assertNotIn("recorded with the old five-file bundle", text)

    def test_release_artifact_names_the_six_files_the_licence_the_validator_limits_and_the_rebuild_results(self):
        text = squeeze(self.artifact)

        for name in SIX_FILES[2:] + ("hermes_second_brain-<version>.tar.gz",):
            with self.subTest(name=name):
                self.assertIn(name, text)
        for fact in ("exactly six files", "licenses/LICENSE", "not `twine check`", "readme_renderer", "PyPI classifier registry",
                     "check-sdist-rebuild", "IDENTICAL", "t_601ab6e8", "t_ade3d1c2", "twine", "NOT RUN", "private-blocked", "not signed"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_release_artifact_has_a_section_on_what_the_bundle_proves_and_does_not_prove(self):
        headings = re.findall(r"^## .+$", self.artifact, re.MULTILINE)
        found = [heading for heading in headings if "What the bundle proves and does not prove" in heading]

        self.assertEqual(len(found), 1)
        text = squeeze(section(self.artifact, found[0]))
        for fact in ("It proves", "It does not prove", "who built", "twine", "PyPI", "host loads", "private-blocked", "no support claim"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_release_artifact_gives_both_rebuild_results_with_their_source_cards(self):
        text = squeeze(self.artifact)

        self.assertRegex(text, r"BUILD card t_601ab6e8[^.]*IDENTICAL")
        self.assertRegex(text, r"HOST-B card t_ade3d1c2[^.]*IDENTICAL")
        self.assertIn("97b29bff6eb2", text)
        self.assertIn("one toolchain", text)
        self.assertIn("another toolchain", text)


class InstallSkillSectionTest(unittest.TestCase):
    def setUp(self):
        self.text = read(LIFECYCLE, "INSTALL.md")
        self.section = section(self.text, INSTALL_SKILL_HEADING)
        self.flat = squeeze(self.section)

    def test_the_section_follows_path_b_and_is_the_last_one(self):
        headings = re.findall(r"^## .+$", self.text, re.MULTILINE)

        self.assertEqual(headings[-2:], ["## 15. Path B: pip / pipx / uv tool", INSTALL_SKILL_HEADING])

    def test_commands_parse_with_the_real_parser_and_the_dry_run_comes_first(self):
        parsed = []
        for body, _ in blocks_with_evidence(self.section):
            for line in body.splitlines():
                if "install-skill" not in line:
                    continue
                words = [re.sub(r"\$\{?[A-Z_]+\}?", "/x", word) for word in shlex.split(line)]
                arguments = build_parser("0").parse_args(words[1:])
                self.assertEqual(arguments.command, "install-skill")
                parsed.append(arguments)
        self.assertGreaterEqual(len(parsed), 2)
        self.assertTrue(parsed[0].dry_run)
        self.assertTrue(all(arguments.skill_dir == "/x" for arguments in parsed))
        self.assertIn(False, [arguments.dry_run for arguments in parsed])

    def test_the_sentence_that_the_dry_run_comes_first_and_what_it_writes_is_there(self):
        for fact in ("`--dry-run` first", "`<DIR>/second-brain/SKILL.md`", "creates the directory `<DIR>/second-brain` only when it is absent",
                     ".SKILL.md.tmp.", "no-clobber", "`would_install`", "`would_leave_unchanged`", "`installed`", "`unchanged`"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_what_it_never_does_is_listed(self):
        for fact in ("never lists", "never replaces", "never reads a config", "never runs Hermes", "no `--force`", "no `--skill-source`",
                     "no uninstall", "removal is manual", "never detects a Hermes directory"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_the_four_exit_codes_are_in_a_table_with_name_meaning_and_remedy(self):
        rows = {}
        for line in self.section.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")] if line.startswith("|") else []
            if len(cells) == 4 and re.fullmatch(r"[0-9]+", cells[0]):
                rows[cells[0]] = cells
        for code, name in (("8", "IO_ERROR"), ("11", "SKILL_DIR_INVALID"), ("12", "SKILL_TARGET_FOREIGN"), ("13", "SKILL_INTEGRITY")):
            with self.subTest(code=code):
                self.assertIn(code, rows)
                self.assertEqual(rows[code][1], "`%s`" % name)
                self.assertTrue(rows[code][2] and rows[code][3])
        for code in ("0", "2", "70"):
            self.assertIn(code, rows)

    def test_the_single_path_rule_is_stated_in_both_directions(self):
        for fact in ("one path per skill directory", "`skill_target_foreign`", "`unchanged`", "never removes a file `install-skill` wrote",
                     "no uninstall", "never reads or writes the installer manifest, journal or lock",
                     "says nothing about who owns the file"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)
        self.assertRegex(self.flat, r"Path A[^.]*after `install-skill`[^.]*refus[^.]*`skill_target_foreign`")
        self.assertRegex(self.flat, r"`install-skill`[^.]*after Path A[^.]*`unchanged`")

    def test_installation_is_not_proof_of_host_loading_and_the_warning_code_is_named(self):
        self.assertIn("`skill_installed_not_proof_of_host_loading`", self.flat)
        self.assertRegex(self.flat, r"[Ii]nstallation is not proof of host loading")
        self.assertIn("host skill loading", self.flat)
        self.assertIn("NOT RUN", self.flat)

    def test_the_manual_copy_of_path_b_stays_documented_as_the_alternative(self):
        self.assertIn("manual copy", self.flat)
        self.assertIn("[section 15](#15-path-b-pip--pipx--uv-tool)", self.section)
        path_b = section(self.text, "## 15. Path B: pip / pipx / uv tool")
        self.assertEqual(path_b.count("\n### The skill file: manual copy\n"), 1)
        self.assertNotIn("Not provided: the package has no install-skill command", path_b)
        self.assertNotIn("not provided and not scheduled", squeeze(path_b))

    def test_the_limits_the_contract_names_are_stated(self):
        for fact in ("custom `state.dir`", "custom installer `--prefix`", "same user", "not exercised", "NOT RUN"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_every_block_has_an_evidence_line_that_names_a_receipt_or_says_not_exercised(self):
        blocks = blocks_with_evidence(self.section)

        self.assertGreaterEqual(len(blocks), 2)
        for body, evidence in blocks:
            with self.subTest(block=body.strip().splitlines()[0]):
                self.assertIsNotNone(evidence)
                self.assertTrue(re.search(r"@H-cp3\.|@PB-L-v2-|not exercised|test:test_", evidence))

    def test_no_word_in_the_section_claims_support_a_release_or_safety(self):
        for sentence in sentences(self.section):
            if GUARDED_WORDS.search(sentence) or CLAIMS.search(sentence):
                self.assertRegex(sentence, NEGATION, sentence[:120])

    def test_every_scenario_token_of_the_section_names_a_harness_scenario_recorded_as_pass(self):
        _, receipts = skc.load_documents(LIFECYCLE)
        by_id = {item["id"]: item for item in receipts["receipts"]}
        tokens = re.findall(r"\b([SA][0-9]{2})@(H-cp3\.[0-9]+\.[0-9]+)\b", self.section)

        self.assertGreaterEqual(len(tokens), 16)
        for scenario, receipt in tokens:
            with self.subTest(token="%s@%s" % (scenario, receipt)):
                self.assertEqual(by_id[receipt]["harness"]["scenarios"][scenario], "pass")
        for receipt in by_id.values():
            self.assertEqual((receipt["harness"]["verdict"], receipt["harness"]["support_claim"]), ("PASS", "none"))

    def test_every_install_skill_check_token_of_the_section_names_a_path_b_receipt_that_records_it_as_pass(self):
        _, receipts = pbc.load_documents(LIFECYCLE)
        by_id = {item["id"]: item for item in receipts["receipts"]}
        tokens = set(re.findall(r"\binstall_skill@(PB-L-v2-[a-z]+-cp3\.[0-9]+\.[0-9]+)\b", self.section))

        self.assertEqual(len(tokens), 4)
        for receipt in sorted(tokens):
            with self.subTest(receipt=receipt):
                self.assertEqual(by_id[receipt]["checks"]["install_skill"], "pass")


class LicenceSentenceTest(unittest.TestCase):
    def test_install_says_that_contributions_are_welcome_and_no_policy_is_defined_yet(self):
        # The root README no longer says it (owner decision 2026-12-05; tests/lifecycle/test_wv2_readme.py pins that it does not).
        for path in (os.path.join(LIFECYCLE, "INSTALL.md"),):
            with self.subTest(path=os.path.basename(path)):
                self.assertIn(CONTRIBUTIONS, squeeze(read(path)))
                self.assertNotIn("contributions are not accepted", squeeze(read(path)).lower())

    def test_install_has_a_licence_paragraph_with_the_wheel_the_sdist_and_no_legal_opinion(self):
        text = squeeze(section(read(LIFECYCLE, "INSTALL.md"), "## 1. Status, scope and non-claims"))

        for fact in ("Licence.", "MIT", "`LICENSE`", "licenses/LICENSE", "sdist", "no legal opinion", CONTRIBUTIONS):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)


class WheelGenerationTest(unittest.TestCase):
    def test_the_old_wheel_hash_appears_only_in_a_paragraph_or_under_a_heading_labelled_old_wheel(self):
        for name in lifecycle_docs():
            # The contract and the runbooks name the old wheel as a plain fact; RECORDED_HOST_RESULTS.md is pinned line by line by
            # test_wv2_record_docs.py.
            if name in ("WHEEL_V2_CONTRACT.md", "HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md", "HOST_EVIDENCE_RUNBOOK_P2.md", "RECORDED_HOST_RESULTS.md"):
                continue
            for heading, block in paragraphs_with_heading(read(LIFECYCLE, name)):
                if OLD_WHEEL in block or OLD_WHEEL[:8] in block:
                    with self.subTest(document=name, block=block[:60]):
                        self.assertTrue("old wheel" in block.lower() or "old wheel" in heading.lower(), block[:200])

    def test_the_new_wheel_hash_is_the_current_one_in_install_release_artifact_and_support_matrix(self):
        for name in ("INSTALL.md", "RELEASE_ARTIFACT.md", "SUPPORT_MATRIX.md"):
            text = squeeze(read(LIFECYCLE, name))
            with self.subTest(document=name):
                self.assertIn(NEW_WHEEL, text)
                self.assertRegex(text, r"(current wheel|wheel v2)[^.]{0,200}" + NEW_WHEEL[:12])
        for name in ("INSTALL.md", "RELEASE_ARTIFACT.md"):
            self.assertIn(SDIST, squeeze(read(LIFECYCLE, name)))

    def test_old_receipts_cited_in_install_evidence_lines_carry_the_label(self):
        text = read(LIFECYCLE, "INSTALL.md")
        for _, evidence in blocks_with_evidence(text):
            for token in [item.strip().rstrip(".") for item in (evidence or "")[len("Evidence: "):].split(";")]:
                old = re.search(r"@(P2-L-v[1-4]-|PB-L-v1-|P2-M-)", token)
                with self.subTest(token=token):
                    if old:
                        self.assertTrue(token.endswith(" (old wheel)"), token)
                    else:
                        self.assertNotIn("(old wheel)", token)


class HygieneTest(unittest.TestCase):
    def documents(self):
        paths = [os.path.join(REPO_ROOT, "README.md")]
        for directory, _, files in os.walk(DOCS):
            paths += [os.path.join(directory, name) for name in files if name.endswith(".md")]
        return sorted(paths)

    def test_no_e_mail_address_anywhere_in_docs_and_readme(self):
        for path in self.documents():
            with self.subTest(path=os.path.relpath(path, REPO_ROOT)):
                self.assertEqual(EMAIL.findall(read(path)), [])

    def test_operating_system_classifier_strings_appear_only_in_negated_sentences(self):
        for path in self.documents():
            for sentence in sentences(read(path)):
                if "Operating System ::" in sentence:
                    with self.subTest(path=os.path.relpath(path, REPO_ROOT), sentence=sentence[:80]):
                        self.assertRegex(sentence, NEGATION)

    def test_no_host_path_in_the_user_facing_documents(self):
        for name in ("INSTALL.md", "RELEASE_ARTIFACT.md", "SUPPORT_MATRIX.md", "RELEASE_BLOCKERS.md", "README.md", "PACKAGING_LIFECYCLE.md"):
            text = read(LIFECYCLE, name)
            # RELEASE_ARTIFACT.md lists `/workspace` and `.worktrees` as names that `verify` rejects inside a member; that is not a path of this host.
            extra = () if name == "RELEASE_ARTIFACT.md" else (".worktrees/", "/workspace")
            for forbidden in HOST_PATHS + extra:
                with self.subTest(document=name, forbidden=forbidden):
                    self.assertNotIn(forbidden, text)

    def test_the_guarded_words_appear_only_in_negated_sentences_of_the_wheel_v2_documents(self):
        for name in ("INSTALL.md", "RELEASE_ARTIFACT.md", "SUPPORT_MATRIX.md", "RELEASE_BLOCKERS.md", "README.md"):
            text = read(LIFECYCLE, name)
            for sentence in sentences(text):
                if re.search(r"\b(supported|production-ready|released)\b", sentence, re.IGNORECASE) or CLAIMS.search(sentence):
                    with self.subTest(document=name, sentence=sentence[:80]):
                        self.assertRegex(sentence, NEGATION)


class SupportMatrixNarrativeTest(unittest.TestCase):
    def setUp(self):
        self.text = read(LIFECYCLE, "SUPPORT_MATRIX.md")

    def test_section_seven_says_what_a_v6_tested_pass_covers_and_that_the_v5_rows_are_history(self):
        # REL-5: the TESTED-PASS rows are those of run 6 (wheel v3 / README bundle); run 5 (wheel v2) is history and is still named
        text = squeeze(section(self.text, "## 7. What a TESTED-PASS covers and what it does not"))

        for fact in ("P2-L-v6", "wheel v3", "one OS, architecture, interpreter and toolchain row", "13 checks", "not a support claim", "install-skill", "host skill loading",
                     "The rows of the wheel v2 (run 5) were the same kind of result for that wheel and are history"):
            with self.subTest(fact=fact):
                self.assertTrue(fact in text, fact)

    def test_section_eight_refreshes_the_not_run_list(self):
        text = squeeze(section(self.text, "## 8. NOT RUN"))

        for fact in ("macOS", "wheel v2", "kit", "pipx", "power loss", "real read-only", "host skill loading", "twine"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)
        self.assertRegex(text, r"macOS[^.]*wheel v2[^.]*NOT RUN|NOT RUN[^.]*macOS[^.]*wheel v2")

    def test_the_p1_host_handshake_is_said_not_to_have_been_rerun_on_the_wheel_v2(self):
        text = squeeze(section(self.text, "## 2. How to read the matrix"))

        # REL-5: the P1 receipt was rerun on neither the wheel v2 nor the wheel v3
        self.assertRegex(text, r"P1-B-PASS[^.]*not rerun on either wheel|P1-B-PASS[^.]*not rerun on the wheel v2")

    def test_the_zipapp_run_outside_the_gate_on_cpython_3_12_3_is_recorded_as_the_harness_run_only(self):
        text = squeeze(section(self.text, "## 7. What a TESTED-PASS covers and what it does not"))

        self.assertIn("H-v3-cp3.12.3", text)
        self.assertRegex(text, r"no `P2-L-v6-prod-entry` receipt")


class BlockersTest(unittest.TestCase):
    def setUp(self):
        self.text = read(LIFECYCLE, "RELEASE_BLOCKERS.md")
        start = self.text.index("\n## 2. What blocks a public release\n")
        end = self.text.index("\n## 3. ", start)
        self.rows = {}
        for line in self.text[start:end].splitlines():
            if line.startswith("| B"):
                self.rows[line.split("|")[1].strip()] = line

    def test_rows_b1_b12_b13_and_b15_are_not_edited_by_this_card(self):
        for name, digest in UNTOUCHED_ROWS.items():
            with self.subTest(row=name):
                self.assertEqual(hashlib.sha256(self.rows[name].encode("utf-8")).hexdigest(), digest)

    def test_b5_and_b8_quote_the_new_linux_receipts(self):
        self.assertIn("P2-L-v5-cp3.12.3-overlay", self.rows["B5"])
        self.assertIn("P2-L-v5-cp3.12.3-plain", self.rows["B5"])
        for fact in ("H-cp3.12.3", "P2-L-v5-cp3.12.3-overlay", "NOT RUN", "no production-entry receipt exists for the wheel v2"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.rows["B8"])

    def test_b2_points_at_the_shipped_licence_files(self):
        for fact in ("licenses/LICENSE", "sdist", CONTRIBUTIONS):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.rows["B2"])

    def test_b9_stays_not_done_and_says_only_the_same_toolchain_rebuild_exists(self):
        cells = [cell.strip() for cell in self.rows["B9"].strip().strip("|").split("|")]

        self.assertEqual(cells[2], "NOT DONE")
        for fact in ("same toolchain", "check-sdist-rebuild", "IDENTICAL", "PB-L-v2", "one toolchain"):
            with self.subTest(fact=fact):
                self.assertIn(fact, cells[4])

    def test_b7_says_the_macos_gate_results_are_for_the_old_wheel_and_the_staged_kit_was_run_by_the_owner(self):
        # card t_aecb1b3e: the staged Path B kit now has an owner-supplied result; Path A on macOS for the wheel v2 stays NOT RUN
        row = squeeze(self.rows["B7"])

        for fact in ("old wheel", "kit", "staged", "NOT RUN", "was run by the owner", "owner-supplied, not reproduced by any agent", "PB-M-v2-pip-cp3.13.5"):
            with self.subTest(fact=fact):
                self.assertIn(fact, row)
        self.assertNotIn("has not been run", row)

    def test_b3_b4_b6_b10_b11_b14_keep_their_rows(self):
        for name, fact in (("B3", "unsigned"), ("B4", "Name the builder"), ("B6", "P2-L-v4-absent-cp3.13"), ("B10", "unsigned bundle"),
                           ("B11", "human read-through"), ("B14", "Nothing is pushed or uploaded")):  # REL-2: was "nothing is uploaded" (B14 now also says nothing is pushed)
            with self.subTest(row=name):
                self.assertIn(fact, self.rows[name])

    def test_every_named_test_of_the_verified_section_exists(self):
        section_three = self.text[self.text.index("\n## 3. Verified by this card"):]
        sources = []
        for directory, _, files in os.walk(TESTS_DIR):
            sources += [read(directory, name) for name in files if name.endswith(".py")]
        joined = "\n".join(sources)
        names = set(re.findall(r"`(test_[a-z0-9_]+)`", section_three))

        self.assertGreaterEqual(len(names), 30)
        for name in sorted(names):
            with self.subTest(test=name):
                self.assertIn("def %s(" % name, joined)

    def test_the_verified_section_has_rows_for_sdist_licence_metadata_validator_and_the_install_skill_boundary(self):
        section_three = self.text[self.text.index("\n## 3. Verified by this card"):]
        rows = {line.split("|")[1].strip(): line for line in section_three.splitlines() if line.startswith("| V")}

        self.assertGreaterEqual(len(rows), 14)
        joined = squeeze(" ".join(rows.values()))
        for fact in ("sdist", "licence", "metadata validator", "install-skill", "composition", "canary"):
            with self.subTest(fact=fact):
                self.assertIn(fact, joined)


class IndexAndSmallerEditsTest(unittest.TestCase):
    def test_the_lifecycle_index_lists_every_document_with_status_exists(self):
        text = read(LIFECYCLE, "README.md")
        listed = dict(re.findall(r"^\| `([A-Z0-9_]+\.md)` \| [^|]+ \| (\w+) \|$", text, re.MULTILINE))

        self.assertEqual(sorted(listed), sorted(name for name in lifecycle_docs()))
        self.assertEqual(set(listed.values()), {"exists"})

    def test_the_index_and_packaging_lifecycle_mention_install_skill_as_a_path_b_convenience_and_keep_the_non_claims(self):
        index = squeeze(read(LIFECYCLE, "README.md"))
        packaging = squeeze(read(LIFECYCLE, "PACKAGING_LIFECYCLE.md"))

        self.assertIn("section 16 of [INSTALL.md](INSTALL.md)", index)
        for fact in ("install-skill", "Path B", "no manifest", "single path", "old wheel"):
            with self.subTest(fact=fact):
                self.assertIn(fact, packaging)
        self.assertIn("support claim", index)
        self.assertIn("support claim", packaging)

    def test_the_adapter_document_no_longer_says_that_the_wheel_does_not_ship_the_skill(self):
        text = squeeze(read(DOCS, "HERMES_ADAPTER.md"))

        self.assertNotIn("and the wheel does not ship it", text)
        self.assertIn("byte-identical", text)


if __name__ == "__main__":
    unittest.main()
