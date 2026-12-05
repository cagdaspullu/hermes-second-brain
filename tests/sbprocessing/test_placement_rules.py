"""Static placement facts of the processing module (P3.1) that must keep holding.

processing/ is a sibling of src/ and installer/: it is not under src/ (the wheel is built from src/ only),
not in installer/, and the frozen P1 files are never edited. Each fact is a pure check over a repository
root, so it can also be run against a small synthetic tree to prove it can fail. Standard library only.
"""

import hashlib
import os
import tempfile
import tomllib
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASELINE_RELATIVE = os.path.join("docs", "lifecycle", "P1_BASELINE.sha256")
PACKAGE_NAME = "sb_processing"
SHIPPED_TREES = ("src", "installer")


def is_inside(path, parent):
    path, parent = os.path.realpath(path), os.path.realpath(parent)
    return os.path.commonpath([path, parent]) == parent


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def processing_dir_problems(root):
    if is_inside(os.path.join(root, "processing"), os.path.join(root, "src")):
        return ["processing/ is inside src/"]
    return []


def setuptools_find_where(root):
    with open(os.path.join(root, "pyproject.toml"), "rb") as handle:
        return tomllib.load(handle)["tool"]["setuptools"]["packages"]["find"]["where"]


def package_name_problems(root):
    """Report every file or directory under src/ and installer/ that is named for, or mentions, the package."""
    needle = PACKAGE_NAME.encode("ascii")
    problems = set()
    for tree in SHIPPED_TREES:
        for directory, subdirectories, filenames in os.walk(os.path.join(root, tree)):
            problems.update(os.path.join(directory, name) for name in subdirectories + filenames if PACKAGE_NAME in name)
            problems.update(os.path.join(directory, name) for name in filenames
                            if needle in read_bytes(os.path.join(directory, name)))
    return sorted(problems)


def parse_checksum_lines(text):
    """Return [(sha256, relative_path)] from `sha256sum` output ('<hash>  <path>')."""
    entries = []
    for line in text.splitlines():
        digest, _separator, path = line.partition("  ")
        if digest and path:
            entries.append((digest, path))
    return entries


def baseline_mismatches(root):
    """Return (relative paths that are absent or differ, number of baseline entries)."""
    with open(os.path.join(root, BASELINE_RELATIVE), encoding="utf-8") as handle:
        entries = parse_checksum_lines(handle.read())
    mismatches = []
    for digest, relative in entries:
        path = os.path.join(root, relative)
        if not os.path.isfile(path) or hashlib.sha256(read_bytes(path)).hexdigest() != digest:
            mismatches.append(relative)
    return mismatches, len(entries)


class RealRepositoryTest(unittest.TestCase):
    def test_processing_directory_is_not_under_src(self):
        self.assertEqual([], processing_dir_problems(REPO_ROOT))

    def test_wheel_is_still_built_from_src_only(self):
        self.assertEqual(["src"], setuptools_find_where(REPO_ROOT))

    def test_src_and_installer_contain_no_sb_processing(self):
        self.assertEqual([], package_name_problems(REPO_ROOT))

    def test_p1_baseline_files_are_unchanged(self):
        if not os.path.isfile(os.path.join(REPO_ROOT, BASELINE_RELATIVE)):
            self.skipTest("%s is absent from this checkout, so the P1 baseline cannot be checked" % BASELINE_RELATIVE)

        mismatches, checked = baseline_mismatches(REPO_ROOT)

        self.assertGreater(checked, 0)
        self.assertEqual([], mismatches)


class CheckersCanFailTest(unittest.TestCase):
    """The checks above are only worth something if they fail on a tree that breaks the rule."""

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.root = self.tempdir.name

    def write(self, relative, data=b""):
        path = os.path.join(self.root, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def test_processing_inside_src_is_reported(self):
        os.makedirs(os.path.join(self.root, "src"))
        os.symlink(os.path.join(self.root, "src"), os.path.join(self.root, "processing"))
        self.assertEqual(["processing/ is inside src/"], processing_dir_problems(self.root))

    def test_sibling_processing_directory_is_accepted(self):
        os.makedirs(os.path.join(self.root, "src"))
        os.makedirs(os.path.join(self.root, "processing", PACKAGE_NAME))
        self.assertEqual([], processing_dir_problems(self.root))

    def test_package_directory_under_src_or_installer_is_reported(self):
        for tree in SHIPPED_TREES:
            with self.subTest(tree=tree):
                marker = self.write(os.path.join(tree, PACKAGE_NAME, "__init__.py"))
                self.assertNotEqual([], package_name_problems(self.root))
                os.remove(marker)
                os.rmdir(os.path.dirname(marker))
                self.assertEqual([], package_name_problems(self.root))

    def test_a_reference_to_the_package_inside_a_shipped_file_is_reported(self):
        module = self.write(os.path.join("installer", "mod.py"), b"import " + PACKAGE_NAME.encode("ascii") + b"\n")
        self.assertEqual([module], package_name_problems(self.root))

    def test_a_changed_baseline_file_is_reported(self):
        self.write("a.txt", b"one")
        digest = hashlib.sha256(b"one").hexdigest()
        self.write(BASELINE_RELATIVE, ("%s  a.txt\n" % digest).encode("ascii"))
        self.assertEqual(([], 1), baseline_mismatches(self.root))

        self.write("a.txt", b"two")

        self.assertEqual((["a.txt"], 1), baseline_mismatches(self.root))

    def test_a_deleted_baseline_file_is_reported(self):
        self.write(BASELINE_RELATIVE, ("%s  gone.txt\n" % ("0" * 64)).encode("ascii"))
        self.assertEqual((["gone.txt"], 1), baseline_mismatches(self.root))

    def test_checksum_lines_are_parsed_as_hash_and_path(self):
        self.assertEqual([("ab", "./x y.txt")], parse_checksum_lines("ab  ./x y.txt\n\n"))


if __name__ == "__main__":
    unittest.main()
