"""Doc contract for docs/lifecycle/WHEEL_V2_CONTRACT.md (wheel v2 contract v1).

Only the standard library is used. The document is located relative to this file, so a scratch copy of `tests/` and
`docs/lifecycle/` can be mutated to prove that a test notices the change.
"""

import os
import re
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(TESTS_DIR))
DOC_PATH = os.path.join(REPO_ROOT, "docs", "lifecycle", "WHEEL_V2_CONTRACT.md")

TITLE = "# Wheel v2 contract v1"
HEADINGS = (
    "## 1. Placement (guard)",
    "## 2. install-skill",
    "## 3. Licence and contribution policy (B2)",
    "## 4. pyproject.toml (exact values)",
    "## 5. Wheel recipe and verify (changed together)",
    "## 6. sdist",
    "## 7. Bundle (one rebuild)",
    "## 8. install-skill evidence harness",
    "## 9. After the BUILD card (frozen set)",
    "## 10. Provenance re-run",
    "## 11. Frozen P1 file edit protocol",
    "## 12. Non-claims (every doc this graph writes)",
)
SKILL_SHA256 = "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
ALLOWED_NEW_PATHS = (
    "./LICENSE",
    "./src/hermes_second_brain/domain/skill_install.py",
    "./src/hermes_second_brain/usecases/install_skill.py",
    "./src/hermes_second_brain/adapters/skill_package.py",
    "./src/hermes_second_brain/adapters/skill_directory.py",
    "./src/hermes_second_brain/skill_data/__init__.py",
    "./src/hermes_second_brain/skill_data/SKILL.md",
)
TREE_OF_RECORD = "9b6c5b2803a707b753fb59e39fcaf922e58d3a1da55affcb2db8acb56daefb72"

GUARDED_STRINGS = ("Operating System ::", "License ::")
NEGATION = re.compile(r"\b(no|not|never|nor|without|none|nothing|cannot|neither|forbids|rejected)\b", re.IGNORECASE)
GUARDED_WORDS = re.compile(r"\b(supported|production-ready|released)\b", re.IGNORECASE)
CLAIMS = re.compile(r"\b(is|are|was|were|now|fully|officially)\s+(supported|production-ready|released)\b", re.IGNORECASE)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
AT_DOMAIN = re.compile(r"@\s*[A-Za-z0-9][A-Za-z0-9-]*\.[A-Za-z]")


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def section(text, heading):
    """Text of one `## ` section, from its heading to the next `## ` heading."""
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


def sentences(text):
    for block in re.split(r"\n\s*\n", text):
        for line in block.splitlines() if block.lstrip().startswith(("-", "|")) else [block]:
            for sentence in re.split(r"(?<=[.!?;])\s+", " ".join(line.split())):
                yield sentence


def unnegated_sentences(text, needles):
    found = []
    for sentence in sentences(text):
        if any(needle in sentence for needle in needles) and not NEGATION.search(sentence):
            found.append(sentence[:160])
    return found


class StructureTest(unittest.TestCase):
    def setUp(self):
        self.text = read(DOC_PATH)

    def test_the_first_line_is_the_title(self):
        self.assertEqual(self.text.splitlines()[0], TITLE)

    def test_the_twelve_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^## .+$", self.text, re.MULTILINE), list(HEADINGS))

    def test_there_is_no_other_level_one_heading(self):
        self.assertEqual(re.findall(r"^# .+$", self.text, re.MULTILINE), [TITLE])

    def test_the_file_is_utf8_lf_with_one_trailing_newline(self):
        with open(DOC_PATH, "rb") as stream:
            raw = stream.read()

        raw.decode("utf-8")
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))
        self.assertFalse(raw.endswith(b"\n\n"))

    def test_the_status_paragraph_before_section_1_states_the_non_claims(self):
        head = " ".join(self.text[: self.text.index("\n" + HEADINGS[0])].split())

        for term in ("binding for the wheel v2 graph", "preparation only", "not a release", "no support claim",
                     "no legal opinion", "Nothing is published, signed or released", "support_claim stays `none`",
                     "CPython 3.11.18 only"):
            with self.subTest(term=term):
                self.assertIn(term.lower(), head.lower())

    def test_the_section_10_correction_replaced_the_restricted_clone_scan(self):
        text = " ".join(section(self.text, HEADINGS[9]).split())

        self.assertNotIn("restricted to files that are new or differ", text)
        for term in ("re-run on the FULL subject tree", "the tool takes about 20 s", "freshly cloned references",
                     "the same three controls as the earlier scan (positive, renamed, negative)",
                     "`LICENSE` is pre-classified as standard licence text that matches by design",
                     "Every flagged pair and the top 10 pairs per view get a verdict",
                     "every pair whose subject path is new or changed since the tree of record " + TREE_OF_RECORD,
                     "is listed separately", "deletion proof",
                     "If cloning is impossible the step is NOT RUN with the reason and the report says so"):
            with self.subTest(term=term):
                self.assertIn(term, text)


class LiteralsTest(unittest.TestCase):
    def setUp(self):
        self.text = read(DOC_PATH)
        self.flat = " ".join(self.text.split())

    def test_the_seven_allowed_new_paths_are_listed_in_section_1(self):
        body = section(self.text, HEADINGS[0])

        self.assertEqual(re.findall(r"^- `(\./[^`]+)`", body, re.MULTILINE), list(ALLOWED_NEW_PATHS))
        self.assertIn("exact-file allow-list `ALLOWED_NEW_FILES`, NOT a prefix", " ".join(body.split()))

    def test_the_skill_hash_literal_and_constant_name_are_in_section_2(self):
        body = " ".join(section(self.text, HEADINGS[1]).split())

        self.assertIn("SKILL_SHA256", body)
        self.assertIn("`SKILL_SHA256 = \"<64 hex>\"`", body)
        self.assertIn(SKILL_SHA256, body)
        self.assertEqual(self.text.count(SKILL_SHA256), 1)

    def test_the_three_error_codes_carry_the_exit_numbers_11_12_13(self):
        body = " ".join(section(self.text, HEADINGS[1]).split())

        self.assertRegex(body, r"`SKILL_DIR_INVALID` 11\b")
        self.assertRegex(body, r"`SKILL_TARGET_FOREIGN` 12\b")
        self.assertRegex(body, r"`SKILL_INTEGRITY` 13\b")
        self.assertRegex(body, r"`IO_ERROR` 8\b")
        self.assertRegex(body, r"`INTERNAL_ERROR` 70\b")

    def test_the_warning_code_is_in_section_2_and_names_the_not_proof_rule(self):
        body = " ".join(section(self.text, HEADINGS[1]).split())

        self.assertIn("skill_installed_not_proof_of_host_loading", body)
        self.assertIn("that does not prove a host loaded it", body)

    def test_the_setuptools_floor_is_in_section_4(self):
        body = section(self.text, HEADINGS[3])

        self.assertIn('requires = ["setuptools>=77"]', body)
        self.assertIn("setuptools>=77", body)

    def test_the_release_status_is_private_blocked_in_section_5(self):
        body = " ".join(section(self.text, HEADINGS[4]).split())

        self.assertIn("`RELEASE_STATUS` stays `private-blocked`", body)

    def test_the_contribution_sentence_is_in_sections_3_and_5(self):
        for heading in (HEADINGS[2], HEADINGS[4]):
            with self.subTest(heading=heading):
                # REL-2 (owner chat 2026-12-05): old pin "ontributions are not accepted at this time" -> the sentence below.
                self.assertIn("ontributions are welcome; no contribution policy (DCO or CLA) is defined yet", " ".join(section(self.text, heading).split()))
        self.assertIn("contributions are welcome; no contribution policy (DCO or CLA) is defined yet", self.flat)
        self.assertNotIn("contributions are not accepted", self.flat.lower())

    def test_the_sdist_gzip_level_is_stored_blocks_in_section_6(self):
        body = " ".join(section(self.text, HEADINGS[5]).split())

        self.assertIn("compresslevel 0", body)
        self.assertIn("stored deflate blocks", body)

    def test_the_sdist_tar_format_is_ustar_in_section_6_with_a_pointer_to_the_ruling(self):
        body = " ".join(section(self.text, HEADINGS[5]).split())

        self.assertIn("USTAR (`tarfile.USTAR_FORMAT`, magic `ustar\\x0000`)", body)
        self.assertIn("t_ff0f07d1", body)
        self.assertNotIn("GNU tar format", body)

    def test_the_owner_name_is_written_with_its_non_ascii_letters_once_in_the_licence_line(self):
        self.assertIn("`Copyright (c) 2026 \u00c7a\u011fda\u015f Pullu`", self.text)

    def test_the_older_literals_that_later_cards_rely_on_are_present(self):
        for literal in ("--skill-dir DIR [--dry-run] [--json]", "SKILL_DIR_INVALID", "SKILL_TARGET_FOREIGN", "SKILL_INTEGRITY",
                        "would_install", "would_leave_unchanged", "License-Expression: MIT", "License-File: LICENSE",
                        "ALLOWED_NEW_FILES", "MINIMUM_SETUPTOOLS", "PROVENANCE.json", "SHA256SUMS", "schema_version",
                        "`PERSONAL_DATA`", "OWNER-ACCEPTED", "pipx NOT RUN"):
            with self.subTest(literal=literal):
                self.assertIn(literal, self.text)


class NegatedOnlyTest(unittest.TestCase):
    def test_the_operating_system_and_license_classifier_strings_occur_only_in_negated_sentences(self):
        text = read(DOC_PATH)

        for needle in GUARDED_STRINGS:
            with self.subTest(needle=needle):
                self.assertGreaterEqual(text.count(needle), 1)
        self.assertEqual(unnegated_sentences(text, GUARDED_STRINGS), [])

    def test_the_guard_notices_an_unnegated_use_and_accepts_a_negated_one(self):
        self.assertTrue(unnegated_sentences("Add the `Operating System :: POSIX` classifier.", GUARDED_STRINGS))
        self.assertTrue(unnegated_sentences("Use `License :: OSI Approved :: MIT License` here.", GUARDED_STRINGS))
        self.assertEqual(unnegated_sentences("NEVER an `Operating System ::` classifier.", GUARDED_STRINGS), [])
        self.assertEqual(unnegated_sentences("- no `License ::` classifier appears.", GUARDED_STRINGS), [])

    def test_no_classifier_line_in_the_document_names_an_operating_system_or_a_license(self):
        for line in read(DOC_PATH).splitlines():
            with self.subTest(line=line[:80]):
                self.assertNotRegex(line, r"^\s*(Classifier:|- `?)(Operating System|License) ::")

    def test_the_words_supported_production_ready_and_released_appear_only_in_negated_sentences(self):
        text = read(DOC_PATH)
        found = [s[:160] for s in sentences(text) if GUARDED_WORDS.search(s) and not NEGATION.search(s)]

        self.assertEqual(found, [])
        self.assertIsNone(CLAIMS.search(text))


class NoPersonalOrHostDataTest(unittest.TestCase):
    def setUp(self):
        self.text = read(DOC_PATH)

    def test_no_host_path(self):
        for forbidden in ("/home/hermes", "/srv/", "/agent-output", "/workspace"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)

    def test_no_email_address_and_no_at_sign_followed_by_a_domain(self):
        self.assertIsNone(EMAIL.search(self.text))
        self.assertIsNone(AT_DOMAIN.search(self.text))

    def test_the_patterns_notice_what_they_should_and_leave_the_contract_wording_alone(self):
        self.assertTrue(EMAIL.search("write to someone@example.org today"))
        self.assertTrue(AT_DOMAIN.search("owner @ example.org"))
        self.assertTrue(AT_DOMAIN.search("@example.org"))
        self.assertIsNone(EMAIL.search("no `@` in any header value"))
        self.assertIsNone(AT_DOMAIN.search("no `@` in any header value"))

    def test_the_only_repository_url_is_the_owners_one(self):
        urls = set(re.findall(r"https?://[^\s`)]+", self.text))

        self.assertEqual(urls, {"https://github.com/cagdaspullu/hermes-second-brain"})


if __name__ == "__main__":
    unittest.main()
