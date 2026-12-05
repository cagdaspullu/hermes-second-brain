"""The SKILL.md format decided in AD-9: an exact front matter template and the four body sections."""

import re
import unittest

from .skill_files import SKILL_DIRECTORY, SKILL_FILE, read_skill, split_skill

TEMPLATE_FRONT_MATTER = [
    "name: second-brain",
    "description: Use when answering from the user's notes with second-brain.",
    "version: 0.1.0",
    "metadata:",
    "  hermes:",
    "    tags: [notes, retrieval, citations]",
    "    requires_toolsets: [terminal]",
]
SECTIONS = ["## When to Use", "## Procedure", "## Pitfalls", "## Verification"]
MAX_DESCRIPTION_CHARACTERS = 60
MAX_BODY_CHARACTERS = 24000
FORBIDDEN_KEYS = ("platforms", "license", "author", "required_environment_variables", "required_credential_files", "config")


class SkillFileLayoutTest(unittest.TestCase):
    def test_the_skill_directory_is_named_after_the_skill_and_holds_only_skill_md(self):
        self.assertEqual(SKILL_DIRECTORY.name, "second-brain")
        self.assertEqual([path.name for path in SKILL_DIRECTORY.rglob("*")], ["SKILL.md"])

    def test_the_skill_is_utf8_text_with_unix_line_endings_and_a_final_newline(self):
        raw = SKILL_FILE.read_bytes()

        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n") and not raw.endswith(b"\n\n"))
        raw.decode("utf-8")


class FrontMatterTest(unittest.TestCase):
    def front_matter(self):
        return split_skill(read_skill())[0]

    def test_the_front_matter_is_exactly_the_agreed_template(self):
        self.assertEqual(self.front_matter(), TEMPLATE_FRONT_MATTER)

    def test_the_name_equals_the_directory_name(self):
        self.assertEqual(self.front_matter()[0], f"name: {SKILL_DIRECTORY.name}")

    def test_the_description_is_one_use_when_sentence_of_at_most_60_characters(self):
        description = self.front_matter()[1].removeprefix("description: ")

        self.assertTrue(description.startswith("Use when "))
        self.assertLessEqual(len(description), MAX_DESCRIPTION_CHARACTERS)

    def test_no_unverified_or_unclaimed_key_is_present(self):
        keys = {re.match(r"\s*([A-Za-z_]+):", line).group(1) for line in self.front_matter()}

        self.assertEqual(keys & set(FORBIDDEN_KEYS), set())
        self.assertEqual(keys, {"name", "description", "version", "metadata", "hermes", "tags", "requires_toolsets"})

    def test_the_front_matter_must_open_the_file(self):
        with self.assertRaises(ValueError):
            split_skill("\n---\nname: second-brain\n---\nbody")


class BodyTest(unittest.TestCase):
    def body(self):
        return split_skill(read_skill())[1]

    def test_the_body_has_the_four_sections_in_order(self):
        headings = [line for line in self.body().split("\n") if line.startswith("## ")]

        self.assertEqual(headings, SECTIONS)

    def test_the_body_is_well_under_the_lint_limit(self):
        self.assertLess(len(self.body()), MAX_BODY_CHARACTERS // 4)

    def test_the_body_uses_no_inline_shell_or_skill_directory_variable(self):
        body = self.body()

        self.assertNotIn("!`", body)
        self.assertNotIn("${", body)
        self.assertNotIn("HERMES_SKILL_DIR", body)


if __name__ == "__main__":
    unittest.main()
