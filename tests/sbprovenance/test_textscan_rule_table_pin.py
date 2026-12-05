"""The textscan rule table is pinned to the contract text: a changed regex, id, order or constant fails here."""

import os
import re
import unittest

from sb_provenance import limits, textscan
from sbprovenance import REPO_ROOT

DOC_PATH = os.path.join(REPO_ROOT, "docs", "provenance", "TOOL_CONTRACT.md")
RULE_LINE = re.compile(r"^- `([A-Z][0-9]_[a-z0-9_]+)`:? (.*)$")
SUFFIX = re.compile(r" \(also summarised as .*\)$")
EXPECTED_IDS = ["N1_copyright", "N2_all_rights", "N3_spdx", "N4_licence_grant", "L1_licence_name", "L2_mit_word",
                "L3_licence_word", "U1_url", "S1_private_key", "S2_aws_key_id", "S3_github_token", "S4_slack_token",
                "S5_jwt", "S6_assigned_secret", "S7_long_hex", "S8_sk_style_key", "E1_email", "P1_abs_path",
                "T1_user_term", "F1_fixture_file", "M1_non_text_file"]
EXPECTED_CATEGORIES = {
    "N1_copyright": "notice", "N2_all_rights": "notice", "N3_spdx": "notice", "N4_licence_grant": "notice",
    "L1_licence_name": "licence", "L2_mit_word": "licence", "L3_licence_word": "licence", "U1_url": "url",
    "S1_private_key": "secret", "S2_aws_key_id": "secret", "S3_github_token": "secret", "S4_slack_token": "secret",
    "S5_jwt": "secret", "S6_assigned_secret": "secret", "S7_long_hex": "secret", "S8_sk_style_key": "secret",
    "E1_email": "personal_data", "P1_abs_path": "path", "T1_user_term": "term", "F1_fixture_file": "fixture",
    "M1_non_text_file": "non_text",
}


def contract_text():
    with open(DOC_PATH, encoding="utf-8") as handle:
        return handle.read()


def section_six():
    text = contract_text()
    start = text.index("\n## 6. ")
    end = text.index("\n### 6.1 ")
    return text[start:end]


def contract_rules():
    """[(id, pattern or None, description)] in contract order; the pattern is the text between the outer backticks."""
    found = []
    for line in section_six().splitlines():
        match = RULE_LINE.match(line)
        if not match:
            continue
        rule_id, rest = match.groups()
        rest = SUFFIX.sub("", rest)
        if rest.startswith("`") and rest.endswith("`"):
            found.append((rule_id, rest[1:-1], None))
        else:
            described = rest.split("): ", 1)[1] if rest.startswith("(") else rest
            found.append((rule_id, None, described.split(";")[0].replace("`", "")))
    return found


class ContractParseTests(unittest.TestCase):
    def test_the_parser_finds_the_whole_table(self):
        parsed = contract_rules()
        self.assertEqual([item[0] for item in parsed], EXPECTED_IDS)
        self.assertEqual(sum(1 for item in parsed if item[1] is not None), 18)
        self.assertTrue(any("`" in item[1] for item in parsed if item[1]))  # the P1 pattern holds a backtick


class RuleTablePinTests(unittest.TestCase):
    def test_ids_and_order_equal_the_contract(self):
        self.assertEqual([rule.id for rule in textscan.RULES], [item[0] for item in contract_rules()])
        self.assertEqual([rule.id for rule in textscan.RULES], EXPECTED_IDS)

    def test_every_pattern_text_equals_the_contract_text(self):
        for (rule_id, pattern, described), rule in zip(contract_rules(), textscan.RULES):
            with self.subTest(rule=rule_id):
                if pattern is None:
                    self.assertIsNone(rule.regex)
                    self.assertEqual(rule.pattern, described)
                else:
                    self.assertEqual(rule.pattern, pattern)

    def test_the_compiled_regex_is_built_from_exactly_that_text(self):
        for rule in textscan.RULES:
            if rule.regex is not None:
                self.assertEqual(rule.regex.pattern, rule.pattern, rule.id)
                self.assertEqual(rule.regex.flags, re.compile(rule.pattern).flags, rule.id)

    def test_categories(self):
        self.assertEqual({rule.id: rule.category for rule in textscan.RULES}, EXPECTED_CATEGORIES)

    def test_the_helper_tables_are_derived_from_the_table(self):
        self.assertEqual([rule.id for rule in textscan.REGEX_RULES], [r for r in EXPECTED_IDS if r[:2] not in ("T1", "F1", "M1")])
        self.assertEqual(textscan.RULE_IDS, tuple(EXPECTED_IDS))


class ConstantPinTests(unittest.TestCase):
    def test_fixture_directory_names_equal_the_contract_list(self):
        text = section_six()
        listed = re.search(r"directory component \(case-insensitive\) in `([^`]+)`", text).group(1).split()
        self.assertEqual(sorted(textscan.FIXTURE_DIRS), sorted(listed))
        self.assertEqual(len(listed), 6)

    def test_limits_and_mask_texts_equal_the_contract(self):
        text = section_six()
        self.assertIn("at most 2 MiB", text)
        self.assertEqual(textscan.MAX_CONTENT_BYTES, 2 * 1024 * 1024)
        self.assertEqual(textscan.MAX_CONTENT_BYTES, limits.MAX_CONTENT_BYTES)
        self.assertIn("cut at 120 characters", text)
        self.assertEqual(textscan.EXCERPT_LIMIT, 120)
        self.assertIn("`[term hit]`", text)
        self.assertEqual(textscan.TERM_EXCERPT, "[term hit]")
        self.assertIn("first 4 characters plus `\u2026[len=N]`", text)
        self.assertEqual((textscan.SECRET_KEEP, textscan.MASK_ELLIPSIS), (4, "\u2026"))
        self.assertIn("`***@`", text)
        self.assertIn('"H" + sha256', text)
        self.assertIn("[:10]", text)
        self.assertEqual(textscan.HIT_ID_LENGTH, 10)

    def test_classes_and_the_finding_classes_equal_the_contract(self):
        text = contract_text()
        line = [l for l in text.splitlines() if l.startswith("Classes: ")][0]
        listed = re.findall(r"`([A-Z_]+)`", line)
        self.assertEqual(list(textscan.CLASSES), listed)
        self.assertEqual(len(listed), 11)
        self.assertIn("The last four are FINDINGS", text)
        self.assertEqual(list(textscan.FINDING_CLASSES), listed[-4:])

    def test_classification_file_schema_and_reason_rules_equal_the_contract(self):
        text = contract_text()
        self.assertIn('"schema":"sb-provenance/classification/1"', text)
        self.assertEqual(textscan.CLASSIFICATION_SCHEMA, "sb-provenance/classification/1")
        self.assertIn("one sentence", text)


if __name__ == "__main__":
    unittest.main()
