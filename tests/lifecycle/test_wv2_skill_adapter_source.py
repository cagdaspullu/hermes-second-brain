"""Source rules of the two skill adapter modules (WV2-4): no listing, no stray capability, no forbidden wording."""

import ast
import os
import unittest

from security.capability_scan import scan_capabilities

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
ADAPTERS = os.path.join(REPO_ROOT, "src", "hermes_second_brain", "adapters")
PACKAGE_PATH = os.path.join(ADAPTERS, "skill_package.py")
DIRECTORY_PATH = os.path.join(ADAPTERS, "skill_directory.py")
PACKAGE_MODULE = "hermes_second_brain.adapters.skill_package"
DIRECTORY_MODULE = "hermes_second_brain.adapters.skill_directory"

LISTING_NAMES = frozenset({"listdir", "scandir", "walk", "fwalk", "glob", "iglob", "rglob", "iterdir", "listxattr", "opendir", "fnmatch", "Path"})
ALLOWED_DIRECTORY_IMPORTS = frozenset({"errno", "os", "stat", "sys", "hermes_second_brain"})
ALLOWED_PACKAGE_IMPORTS = frozenset({"importlib", "hermes_second_brain"})
ALLOWED_OS_NAMES = frozenset({
    "lstat", "fstat", "open", "read", "write", "close", "fsync", "link", "mkdir", "unlink", "rmdir", "urandom", "getpid", "path",
    "O_RDONLY", "O_WRONLY", "O_CREAT", "O_EXCL", "O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC", "O_DIRECTORY",
})
FORBIDDEN_TEXT = ("hermes/skills", "install-skill", "second-brain install", "http://", "https://")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def tree_of(path):
    return ast.parse(read(path))


def imported_roots(tree):
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def referenced_names(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.alias):
            names.add(node.name.split(".")[-1])
    return names


class NoListingTest(unittest.TestCase):
    def test_neither_module_names_a_listing_walking_or_globbing_function(self):
        for path in (PACKAGE_PATH, DIRECTORY_PATH):
            with self.subTest(module=os.path.basename(path)):
                self.assertEqual(sorted(referenced_names(tree_of(path)) & LISTING_NAMES), [])

    def test_the_directory_module_calls_only_the_listed_os_functions_and_flags(self):
        tree = tree_of(DIRECTORY_PATH)
        used = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os"}

        self.assertEqual(sorted(used - ALLOWED_OS_NAMES), [])

    def test_os_path_use_is_only_realpath(self):
        tree = tree_of(DIRECTORY_PATH)
        used = {
            node.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) and node.value.attr == "path"
        }

        self.assertEqual(sorted(used), ["join", "realpath"])

    def test_no_builtin_open_and_no_dynamic_attribute_access_in_either_module(self):
        for path in (PACKAGE_PATH, DIRECTORY_PATH):
            tree = tree_of(path)
            calls = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
            with self.subTest(module=os.path.basename(path)):
                self.assertEqual(sorted(calls & {"open", "getattr", "setattr", "eval", "exec", "__import__", "compile"}), [])


class ImportsTest(unittest.TestCase):
    def test_the_directory_module_imports_only_the_standard_library_it_needs_and_the_program(self):
        self.assertEqual(sorted(imported_roots(tree_of(DIRECTORY_PATH)) - ALLOWED_DIRECTORY_IMPORTS), [])

    def test_the_package_module_imports_only_importlib_and_the_program_and_never_os(self):
        roots = imported_roots(tree_of(PACKAGE_PATH))

        self.assertEqual(sorted(roots - ALLOWED_PACKAGE_IMPORTS), [])
        self.assertNotIn("os", roots)

    def test_neither_module_imports_the_installer_or_a_third_party_package(self):
        for path in (PACKAGE_PATH, DIRECTORY_PATH):
            roots = imported_roots(tree_of(path))
            with self.subTest(module=os.path.basename(path)):
                self.assertNotIn("sb_installer", roots)
                self.assertTrue(roots <= ALLOWED_DIRECTORY_IMPORTS | ALLOWED_PACKAGE_IMPORTS)


class CapabilityTest(unittest.TestCase):
    def test_the_package_module_has_no_capability_finding_at_all(self):
        self.assertEqual(scan_capabilities(read(PACKAGE_PATH), PACKAGE_MODULE), [])

    def test_the_directory_module_writes_only_in_the_expected_functions(self):
        findings = scan_capabilities(read(DIRECTORY_PATH), DIRECTORY_MODULE)

        sites = sorted({(finding.function, finding.rule) for finding in findings})
        self.assertEqual(
            sites,
            [
                ("FilesystemSkillDirectory.__init__", "os.link"),
                ("FilesystemSkillDirectory.create_temp", "os.open-write-flag"),
                ("FilesystemSkillDirectory.make_dir", "os.mkdir"),
                ("FilesystemSkillDirectory.remove_empty_dir", "os.rmdir"),
                ("FilesystemSkillDirectory.remove_file", "os.unlink"),
                ("_write_all", "os.write"),
            ],
        )


class WordingTest(unittest.TestCase):
    def test_neither_module_spells_the_host_skills_path_the_command_name_or_a_url(self):
        for path in (PACKAGE_PATH, DIRECTORY_PATH):
            text = read(path)
            for forbidden in FORBIDDEN_TEXT:
                with self.subTest(module=os.path.basename(path), text=forbidden):
                    self.assertNotIn(forbidden, text)

    def test_the_directory_module_states_the_four_paths_it_may_touch_and_that_it_never_lists(self):
        text = " ".join(read(DIRECTORY_PATH).split())

        for needle in ("never lists a directory", "<DIR>/second-brain", ".SKILL.md.tmp.<pid>.<8 hex>", "O_EXCL"):
            self.assertIn(needle, text)

    def test_neither_module_prints(self):
        for path in (PACKAGE_PATH, DIRECTORY_PATH):
            tree = tree_of(path)
            printed = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"]
            with self.subTest(module=os.path.basename(path)):
                self.assertEqual(printed, [])


if __name__ == "__main__":
    unittest.main()
