"""WV2 allowed-new-files guard: an exact-file allow-list (not a prefix) for the wheel v2 new files.

Only the standard library is used. The constants and helpers are imported from the P2 guard module; its TestCase
classes are deliberately not imported here, so nothing is discovered twice. The mutation tests copy the repository
tree into a temporary directory and run the stray-file test of the P2 guard there, so the real tree is never touched.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from lifecycle.test_packaging_lifecycle_doc import (
    ALLOWED_NEW_FILES,
    ALLOWED_NEW_PREFIXES,
    BASELINE_PATH,
    LIFECYCLE_DOCS,
    REPO_ROOT,
    baseline_entries,
    is_allowed_new_path,
    read,
)

EXPECTED_ALLOWED_NEW_FILES = (
    "./LICENSE",
    "./src/hermes_second_brain/domain/skill_install.py",
    "./src/hermes_second_brain/usecases/install_skill.py",
    "./src/hermes_second_brain/adapters/skill_package.py",
    "./src/hermes_second_brain/adapters/skill_directory.py",
    "./src/hermes_second_brain/skill_data/__init__.py",
    "./src/hermes_second_brain/skill_data/SKILL.md",
)
EXPECTED_PREFIXES = (
    "./docs/lifecycle/", "./installer/", "./tests/lifecycle/", "./scripts/",
    "./processing/", "./docs/processing/", "./tests/sbprocessing/",
    "./provenance/", "./docs/provenance/", "./tests/sbprovenance/",
)

MUST_BE_REJECTED = (
    "./src/hermes_second_brain/other.py",
    "./LICENSE2",
    "./LICENSE/x",
    "./NOTICE",
    "./src/hermes_second_brain/skill_data/other.md",
    "./license",
    "./LICENSE.md",
    "./src/hermes_second_brain/skill_data/",
    "./src/hermes_second_brain/skill_data/SKILL.md/x",
    "./src/hermes_second_brain/domain/skill_install.pyc",
)

STRAY_TEST = "lifecycle.test_packaging_lifecycle_doc.P1FreezeBaselineTest.test_every_file_outside_the_baseline_is_under_an_allowed_p2_location"
CONTRACT_PATH = os.path.join(LIFECYCLE_DOCS, "WHEEL_V2_CONTRACT.md")


class AllowedNewFilesConstantTest(unittest.TestCase):
    def test_the_tuple_is_exactly_the_seven_paths_of_contract_section_1(self):
        self.assertIsInstance(ALLOWED_NEW_FILES, tuple)
        self.assertEqual(ALLOWED_NEW_FILES, EXPECTED_ALLOWED_NEW_FILES)

    def test_the_tuple_equals_the_bullet_list_of_section_1_of_the_contract_document(self):
        text = read(CONTRACT_PATH)
        start = text.index("\n## 1. ")
        end = text.index("\n## 2. ")
        listed = re.findall(r"^- `(\./[^`]+)`", text[start:end], re.MULTILINE)

        self.assertEqual(tuple(listed), ALLOWED_NEW_FILES)

    def test_every_entry_is_a_plain_relative_file_path(self):
        for path in ALLOWED_NEW_FILES:
            with self.subTest(path=path):
                self.assertIsInstance(path, str)
                self.assertTrue(path.startswith("./"))
                self.assertFalse(path.endswith("/"))
                self.assertNotIn("//", path)
                self.assertNotIn("/./", path)
                self.assertNotIn("..", path)

    def test_no_entry_is_duplicated(self):
        self.assertEqual(len(ALLOWED_NEW_FILES), len(set(ALLOWED_NEW_FILES)))

    def test_no_entry_is_in_the_p1_baseline(self):
        listed = {path for _, path, _ in baseline_entries()}

        for path in ALLOWED_NEW_FILES:
            with self.subTest(path=path):
                self.assertNotIn(path, listed)

    def test_no_entry_starts_with_a_prefix_of_the_prefix_list_so_the_two_lists_never_overlap(self):
        for path in ALLOWED_NEW_FILES:
            with self.subTest(path=path):
                self.assertFalse(path.startswith(ALLOWED_NEW_PREFIXES))

    def test_the_prefix_list_is_unchanged_by_this_guard(self):
        self.assertEqual(tuple(sorted(ALLOWED_NEW_PREFIXES)), tuple(sorted(EXPECTED_PREFIXES)))
        self.assertNotIn("./src/", ALLOWED_NEW_PREFIXES)
        self.assertNotIn("./", ALLOWED_NEW_PREFIXES)

    def test_the_baseline_file_still_lists_163_files(self):
        with open(BASELINE_PATH, encoding="utf-8") as stream:
            self.assertEqual(len(stream.read().splitlines()), 163)


class AllowedNewPathClassificationTest(unittest.TestCase):
    def test_each_of_the_seven_files_is_accepted(self):
        for path in EXPECTED_ALLOWED_NEW_FILES:
            with self.subTest(path=path):
                self.assertTrue(is_allowed_new_path(path))

    def test_paths_that_must_stay_rejected(self):
        for path in MUST_BE_REJECTED:
            with self.subTest(path=path):
                self.assertFalse(is_allowed_new_path(path))

    def test_the_prefix_locations_are_still_accepted(self):
        for prefix in EXPECTED_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertTrue(is_allowed_new_path(prefix + "x.py"))

    def test_broad_parents_and_frozen_files_are_not_accepted(self):
        for path in ("./x.py", "./src/x.py", "./src/hermes_second_brain/x.py", "./README.md", "./pyproject.toml",
                     "./adapters/x.py", "./docs/x.md", "./tests/x.py"):
            with self.subTest(path=path):
                self.assertFalse(is_allowed_new_path(path))


def run_stray_test(scratch_root):
    """Run the P2 stray-file test against the copy; return (returncode, combined output)."""
    environment = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [sys.executable, "-B", "-W", "error", "-m", "unittest", STRAY_TEST],
        cwd=os.path.join(scratch_root, "tests"), env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, timeout=120, check=False,
    )
    return result.returncode, result.stdout


class ScratchCopyMutationTest(unittest.TestCase):
    """The stray-file test, run on a scratch copy of the tree, rejects every stray file and accepts the seven."""

    @classmethod
    def setUpClass(cls):
        cls.parent = tempfile.mkdtemp(prefix="wv2-guard-")
        cls.scratch = os.path.join(cls.parent, "tree")
        shutil.copytree(
            REPO_ROOT, cls.scratch, symlinks=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"),
        )

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.parent, ignore_errors=True)

    def place(self, relative):
        absolute = os.path.join(self.scratch, relative[2:])
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "wb") as stream:
            stream.write(b"x\n")
        self.addCleanup(self.remove, absolute)
        return absolute

    @staticmethod
    def remove(absolute):
        if os.path.isfile(absolute):
            os.unlink(absolute)

    def test_the_unmutated_copy_passes(self):
        code, output = run_stray_test(self.scratch)

        self.assertEqual(code, 0, output)

    def test_an_extra_file_under_src_makes_the_stray_file_test_fail(self):
        self.place("./src/hermes_second_brain/extra_module.py")

        code, output = run_stray_test(self.scratch)

        self.assertNotEqual(code, 0, output)
        self.assertIn("./src/hermes_second_brain/extra_module.py", output)

    def test_every_rejected_path_that_is_a_file_makes_the_stray_file_test_fail(self):
        for path in MUST_BE_REJECTED:
            if path.endswith(("/", ".pyc")) or path.startswith("./LICENSE/") or "SKILL.md/" in path:
                continue
            with self.subTest(path=path):
                absolute = self.place(path)

                code, output = run_stray_test(self.scratch)
                self.remove(absolute)

                self.assertNotEqual(code, 0, output)
                self.assertIn(path, output)

    def test_a_file_below_a_licence_directory_is_rejected(self):
        # The scratch copy holds the real LICENSE file now: take it away (and put it back) so a directory can stand there.
        licence = os.path.join(self.scratch, "LICENSE")
        with open(licence, "rb") as stream:
            saved = stream.read()
        os.unlink(licence)

        def restore():
            with open(licence, "wb") as stream:
                stream.write(saved)

        self.addCleanup(restore)
        absolute = self.place("./LICENSE/x")

        code, output = run_stray_test(self.scratch)
        shutil.rmtree(os.path.dirname(absolute), ignore_errors=True)

        self.assertNotEqual(code, 0, output)
        self.assertIn("./LICENSE/x", output)

    def test_each_of_the_seven_files_passes_when_present(self):
        for path in EXPECTED_ALLOWED_NEW_FILES:
            with self.subTest(path=path):
                absolute = self.place(path)

                code, output = run_stray_test(self.scratch)
                self.remove(absolute)

                self.assertEqual(code, 0, output)

    def test_all_seven_files_pass_together_and_an_eighth_does_not(self):
        placed = [self.place(path) for path in EXPECTED_ALLOWED_NEW_FILES]
        code, output = run_stray_test(self.scratch)
        self.assertEqual(code, 0, output)

        self.place("./src/hermes_second_brain/eighth.py")
        code, output = run_stray_test(self.scratch)

        self.assertNotEqual(code, 0, output)
        self.assertIn("eighth.py", output)
        self.assertEqual(len(placed), 7)


if __name__ == "__main__":
    unittest.main()
