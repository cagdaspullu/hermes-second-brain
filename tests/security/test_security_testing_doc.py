"""docs/SECURITY_TESTING.md must name real tests, carry the non-claims and not claim mount evidence."""

import ast
import os
import re
import unittest

from . import test_os_read_only_boundary as os_module
from .cli_process import PROJECT_ROOT

DOC_PATH = os.path.join(PROJECT_ROOT, "docs", "SECURITY_TESTING.md")
SECURITY_TESTS = os.path.join(PROJECT_ROOT, "tests", "security")
TEST_REFERENCE = re.compile(r"\b(test_\w+\.py)::(\w+)::(\w+)\b")
REMOVE_CONTAINER_FLAG = "--" + "rm"  # kept apart only so this file never contains the bare flag
REQUIRED_PHRASES = (
    "not a sandbox against other code running as the same OS user",
    "no per-container disk quota",
    "regression tripwire, not proof",
    os_module.SKIP_REASON,
    f"podman run {REMOVE_CONTAINER_FLAG} --network none -v <fixtures>:/ro-fixture:ro",
    "SECOND_BRAIN_TEST_RO_SOURCE=/ro-fixture",
    "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B -W error -m unittest discover -s tests/security -t tests -v",
    "-p test_os_read_only_boundary.py -v",
    "macOS arm64: no support claim",
    "WEAK",
    "scan.exclude[N]",
    "hardlink",
)
ACCEPTANCE_BULLETS = (
    "Write/delete denial", "Traversal", "Symlink", "Hardlink", "Hidden and archive", "Prompt injection",
    "sibling roots", "dotenv", "key directory", "production socket", "Redaction",
)
SANDBOX_COLUMN, HOST_COLUMN = 3, 4


def doc_text(collapse=False):
    with open(DOC_PATH, encoding="utf-8") as handle:
        return " ".join(handle.read().split()) if collapse else handle.read()


def _test_file(filename):
    """Security tests live in tests/security, the presenter regression test in tests/."""
    own = os.path.join(SECURITY_TESTS, filename)
    if os.path.exists(own):
        return own
    lifecycle = os.path.join(os.path.dirname(SECURITY_TESTS), "lifecycle", filename)  # the wheel v2 boundary tests (WV2-5)
    return lifecycle if os.path.exists(lifecycle) else os.path.join(os.path.dirname(SECURITY_TESTS), filename)


def defined_tests(filename):
    with open(_test_file(filename), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    return {
        (cls.name, function.name)
        for cls in tree.body
        if isinstance(cls, ast.ClassDef)
        for function in cls.body
        if isinstance(function, ast.FunctionDef)
    }


def table_rows():
    return [line for line in doc_text().splitlines() if line.startswith("| ") and "::" in line]


class SecurityTestingDocTest(unittest.TestCase):
    def test_every_referenced_test_exists(self):
        references = TEST_REFERENCE.findall(doc_text())

        self.assertGreaterEqual(len(references), 20)
        for filename, class_name, test_name in references:
            with self.subTest(reference=f"{filename}::{class_name}::{test_name}"):
                self.assertIn((class_name, test_name), defined_tests(filename))

    def test_required_statements_and_commands_are_present(self):
        text = doc_text(collapse=True)

        for phrase in REQUIRED_PHRASES:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)
        for stale in ("macOS arm64: NOT RUN", "no runner"):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, text)

    def test_every_acceptance_bullet_has_a_row_in_the_matrix(self):
        rows = "\n".join(table_rows()).lower()

        for bullet in ACCEPTANCE_BULLETS:
            with self.subTest(bullet=bullet):
                self.assertIn(bullet.lower(), rows)

    def test_the_hostile_tree_row_says_the_non_utf8_entry_depends_on_the_filesystem(self):
        rows = [row for row in table_rows() if "test_a_hostile_tree_is_left_byte_identical" in row]

        self.assertEqual(len(rows), 1)
        self.assertIn("created only where the filesystem allows it", rows[0])
        self.assertIn("otherwise one test is skipped with the precise reason", rows[0])

    def test_the_filesystem_capabilities_paragraph_names_the_skip_and_the_unconditional_kinds(self):
        text = doc_text(collapse=True)

        self.assertIn("## Filesystem capabilities", text)
        for phrase in (
            "APFS", "EILSEQ", "EINVAL", "errno.EILSEQ", "test_hostile_tree.py", "the only skip this adds",
            "derived from the created tree", "case-insensitive", "no two created paths differ only by case",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_the_dedicated_non_utf8_test_is_in_the_matrix(self):
        reference = "test_hostile_tree.py::HostileTreeOnThisFilesystemTest::test_a_non_utf8_name_is_part_of_the_hostile_tree_when_the_filesystem_can_hold_one"

        self.assertEqual(len([row for row in table_rows() if reference in row]), 1)

    def test_mount_level_rows_never_claim_a_sandbox_run(self):
        rows = [row for row in table_rows() if "HostReadOnlyMountTest" in row]

        self.assertGreaterEqual(len(rows), 2)
        for row in rows:
            cells = row.split("|")
            with self.subTest(row=row[:80]):
                self.assertTrue(cells[SANDBOX_COLUMN].strip().startswith("skipped"), cells[SANDBOX_COLUMN])
                self.assertIn("required", cells[HOST_COLUMN])

    def test_the_weak_row_is_labelled_weak_and_not_mount_evidence(self):
        rows = [row for row in table_rows() if "WeakChmodCopyTest" in row]

        self.assertEqual(len(rows), 1)
        self.assertIn("WEAK", rows[0])
        self.assertIn("not mount evidence", rows[0])

    def test_every_test_of_the_weak_class_says_weak_in_its_name(self):
        names = {name for class_name, name in defined_tests("test_os_read_only_boundary.py") if class_name == "WeakChmodCopyTest" and name.startswith("test")}

        self.assertTrue(names)
        self.assertTrue(all(name.startswith("test_weak_") for name in names), names)


if __name__ == "__main__":
    unittest.main()
