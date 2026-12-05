"""WV2-5: AD-8, docs/SECURITY_TESTING.md and docs/HERMES_ADAPTER.md state the write boundary after `install-skill`.

The sentence "the only commands that write are `index` (state dir) and `install-skill` (exactly one file
`<DIR>/second-brain/SKILL.md`)" must be in AD-8 and in SECURITY_TESTING.md, together with the names of the tests that
prove the boundary; every named test must exist (class and function found by an AST walk).
"""

import ast
import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs")
TESTS = os.path.join(REPO_ROOT, "tests")
BOUNDARY_SENTENCE = (
    "the only commands that write are `index` (state dir) and `install-skill` (exactly one file `<DIR>/second-brain/SKILL.md`)"
)
TEST_REFERENCE = re.compile(r"\b(test_\w+\.py)::(\w+)::(\w+)\b")
BOUNDARY_TESTS = (
    "test_wv2_boundary_composition.py::BuiltApplicationTest::test_the_adapter_instance_sits_only_below_install_skill",
    "test_wv2_boundary_composition.py::CompositionSourceTest::test_the_adapter_object_is_handed_only_to_install_skill",
    "test_wv2_boundary_readonly_commands.py::ReadOnlyCommandsDoNotTouchTheCanaryTest::test_no_command_opens_stats_lists_or_creates_anything_inside_the_canary_home",
    "test_wv2_boundary_end_to_end.py::InstallTest::test_an_install_writes_exactly_one_file_with_the_packaged_bytes",
)


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as stream:
        return " ".join(stream.read().split())


def defined(filename):
    for folder, _, files in os.walk(TESTS):
        if filename in files:
            with open(os.path.join(folder, filename), encoding="utf-8") as stream:
                tree = ast.parse(stream.read())
            return {(cls.name, fn.name) for cls in tree.body if isinstance(cls, ast.ClassDef) for fn in cls.body if isinstance(fn, ast.FunctionDef)}
    return set()


def section(text, start, end):
    return text[text.index(start): text.index(end)]


class Ad8Test(unittest.TestCase):
    def setUp(self):
        self.ad8 = section(read(DOCS, "ARCHITECTURE_DECISIONS.md"), "## AD-8", "## AD-9")

    def test_ad8_states_the_two_writers(self):
        self.assertIn(BOUNDARY_SENTENCE, self.ad8)

    def test_ad8_names_the_tests_that_prove_the_boundary_and_they_exist(self):
        references = TEST_REFERENCE.findall(self.ad8)

        self.assertGreaterEqual(len(references), 3)
        for filename, class_name, test_name in references:
            with self.subTest(reference=f"{filename}::{class_name}::{test_name}"):
                self.assertIn((class_name, test_name), defined(filename))

    def test_the_older_statements_of_ad8_are_still_there(self):
        for phrase in ("No source mutation API", "Audit-hook tripwire", "OS-level denial", "Static capability scan over `src/`",
                       "is NOT a sandbox against other code running as the same OS user"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.ad8)


class SecurityTestingDocTest(unittest.TestCase):
    def setUp(self):
        self.text = read(DOCS, "SECURITY_TESTING.md")

    def test_the_boundary_sentence_is_stated(self):
        self.assertIn(BOUNDARY_SENTENCE, self.text)

    def test_the_boundary_tests_are_named_in_the_matrix_and_exist(self):
        for reference in BOUNDARY_TESTS:
            with self.subTest(reference=reference):
                self.assertIn(reference, self.text)
                filename, class_name, test_name = reference.split("::")
                self.assertIn((class_name, test_name), defined(filename))

    def test_the_audit_hook_limit_about_stat_calls_is_kept_and_the_stat_recorder_is_described(self):
        for phrase in ("stat/lstat calls", "regression tripwire, not proof", "os.stat", "canary"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)

    def test_the_non_claims_say_the_cli_is_not_read_only_for_install_skill(self):
        self.assertNotIn("The standalone CLI is read-only by design and is not a sandbox", self.text)
        self.assertIn("not a sandbox against other code running as the same OS user", self.text)
        self.assertIn("`install-skill`", section(self.text, "## Non-claims", "## How to run"))

    def test_the_new_matrix_rows_keep_the_four_column_shape(self):
        with open(os.path.join(DOCS, "SECURITY_TESTING.md"), encoding="utf-8") as stream:
            rows = [line for line in stream.read().splitlines() if line.startswith("| ") and "test_wv2_" in line]
        self.assertGreaterEqual(len(rows), 3)
        for line in rows:
            with self.subTest(row=line[:60]):
                self.assertEqual(line.count(" | "), 3)


class HermesAdapterDocTest(unittest.TestCase):
    def setUp(self):
        self.text = read(DOCS, "HERMES_ADAPTER.md")

    def test_one_paragraph_offers_install_skill_as_the_alternative_to_the_manual_copy(self):
        for phrase in ("`second-brain install-skill --skill-dir DIR [--dry-run] [--json]`", "alternative to the manual copy", "same safety rules",
                       "not proof", "loaded", "CLI_CONTRACT_V1.md"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)

    def test_the_manual_copy_text_stays(self):
        self.assertIn('`cp -R "$REPO/adapters/hermes/skills/second-brain" "$HERMES_HOME/skills/"`', self.text)
        self.assertIn("This level proves files only.", self.text)


if __name__ == "__main__":
    unittest.main()
