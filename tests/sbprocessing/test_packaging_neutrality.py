"""Nothing of P3.1 is shipped (contract section 2, card decision D6).

STATIC, always runs: pyproject.toml still packages only src (packages.find where = ["src"]) and declares one console
script, second-brain; no file under src/ or installer/ names sb_processing; the constants and member patterns of
scripts/release_bundle.py cannot reach processing/ (and the real staging function, run on this repository, copies no
file of it); processing/ holds no __main__.py, cli.py, setup.py, setup.cfg or pyproject.toml, no entry point and no
argument parser.

BUILT, needs pip and setuptools in the interpreter (the existing offline build helpers; without them each test skips
with the reason): a wheel built from a copy of the WHOLE repository, and the real release bundle (wheel and installer
zipapp), contain no member of processing/. CPython 3.11.18 sandbox evidence only.
"""

import ast
import io
import os
import re
import tempfile
import tomllib
import unittest
import zipfile

from lifecycle.installer_integration import build_whole_tree_wheel, wheel_members
from lifecycle.release_bundle_support import REPO_ROOT, load_script, real_bundle
from lifecycle.toolchain_support import require_toolchain
from sbprocessing.capability_scan_support import PACKAGE_ROOT, PROCESSING_DIRECTORY

PACKAGE_NAME = "sb_processing"
EXPECTED_SCRIPTS = {"second-brain": "hermes_second_brain.cli:main"}
EXPECTED_PACKAGES = {"find": {"where": ["src"]}}
EXPECTED_PACKAGE_DATA = {"hermes_second_brain.skill_data": ["SKILL.md"]}  # WV2-6: the one packaged skill mirror
ENTRY_POINT_FILES = ("__main__.py", "cli.py", "setup.py", "setup.cfg", "pyproject.toml")
ARGUMENT_PARSER_MODULES = frozenset({"argparse", "optparse", "getopt", "click", "typer"})
SHIPPED_PREFIXES = ("processing", PACKAGE_NAME)
RELEASE_BUNDLE = load_script()


# ---- the checks, as functions of their input so that mutation tests can feed them synthetic input ---------------------

def parse_toml(text):
    return tomllib.load(io.BytesIO(text.encode("utf-8")))  # tomllib.load on a binary file, the form AD-2 allows


def pyproject_problems(text):
    data = parse_toml(text)
    setuptools = data.get("tool", {}).get("setuptools", {})
    problems = []
    if setuptools.get("packages") != EXPECTED_PACKAGES:
        problems.append(f"tool.setuptools.packages is {setuptools.get('packages')!r}, not {EXPECTED_PACKAGES!r}")
    if set(setuptools) - {"dynamic", "packages", "package-data"}:
        problems.append(f"tool.setuptools has other keys: {sorted(set(setuptools) - {'dynamic', 'packages', 'package-data'})}")
    if setuptools.get("package-data", EXPECTED_PACKAGE_DATA) != EXPECTED_PACKAGE_DATA:
        problems.append(f"tool.setuptools.package-data is {setuptools.get('package-data')!r}, not {EXPECTED_PACKAGE_DATA!r}")
    if data.get("project", {}).get("scripts") != EXPECTED_SCRIPTS:
        problems.append(f"project.scripts is {data.get('project', {}).get('scripts')!r}, not {EXPECTED_SCRIPTS!r}")
    for table in ("gui-scripts", "entry-points"):
        if table in data.get("project", {}):
            problems.append(f"project.{table} is declared")
    return problems


def files_below(root):
    for directory, subdirectories, files in os.walk(root):
        subdirectories[:] = sorted(name for name in subdirectories if name != "__pycache__")
        for name in sorted(files):
            yield os.path.join(directory, name)


def mentions_of_the_package(root):
    """Paths below root whose name or text mentions sb_processing."""
    found = []
    for path in files_below(root):
        with open(path, "rb") as handle:
            text = handle.read()
        if PACKAGE_NAME in path or PACKAGE_NAME.encode() in text:
            found.append(os.path.relpath(path, root))
    return found


def entry_point_files(root):
    return sorted(os.path.relpath(path, root) for path in files_below(root) if os.path.basename(path) in ENTRY_POINT_FILES)


def argument_parser_uses(source):
    findings = []
    for node in ast.walk(ast.parse(source)):
        modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
        findings += [name for name in modules if name.split(".")[0] in ARGUMENT_PARSER_MODULES]
        if isinstance(node, ast.Attribute) and node.attr == "argv" and isinstance(node.value, ast.Name) and node.value.id == "sys":
            findings.append("sys.argv")
    return findings


def shipped_members(names):
    return [name for name in names if name.split("/")[0].startswith(SHIPPED_PREFIXES) or PACKAGE_NAME in name]


def is_inside(path, root):
    return os.path.commonpath([os.path.realpath(path), os.path.realpath(root)]) == os.path.realpath(root)


# ---- static -----------------------------------------------------------------------------------------------------------

class PyprojectIsUnchangedTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(REPO_ROOT, "pyproject.toml"), encoding="utf-8") as handle:
            self.text = handle.read()

    def test_the_real_pyproject_has_no_problem(self):
        self.assertEqual(pyproject_problems(self.text), [])

    def test_the_package_search_is_still_src_only_in_the_text_itself(self):
        self.assertIn('[tool.setuptools.packages.find]\nwhere = ["src"]\n', self.text)
        self.assertNotIn(PACKAGE_NAME, self.text)
        self.assertNotIn("processing", self.text)

    def test_the_only_console_script_is_second_brain(self):
        self.assertEqual(parse_toml(self.text)["project"]["scripts"], EXPECTED_SCRIPTS)


class PyprojectCheckFailsOnInjectedChangesTest(unittest.TestCase):
    """Mutation tests: the same function on edited copies of the real text."""

    def setUp(self):
        with open(os.path.join(REPO_ROOT, "pyproject.toml"), encoding="utf-8") as handle:
            self.text = handle.read()

    def assert_found(self, old, new):
        self.assertIn(old, self.text)
        self.assertTrue(pyproject_problems(self.text.replace(old, new)), f"{old!r} -> {new!r} went unnoticed")

    def test_a_second_package_search_location_is_found(self):
        self.assert_found('where = ["src"]', 'where = ["src", "processing"]')

    def test_package_data_for_the_processing_directory_is_found(self):
        self.assert_found('"hermes_second_brain.skill_data" = ["SKILL.md"]', '"processing" = ["SKILL.md"]')

    def test_a_changed_package_search_location_is_found(self):
        self.assert_found('where = ["src"]', 'where = ["processing"]')

    def test_a_second_console_script_is_found(self):
        script = 'second-brain = "hermes_second_brain.cli:main"'
        self.assert_found(script, script + '\nsb-processing = "sb_processing.cli:main"')

    def test_a_renamed_console_script_is_found(self):
        self.assert_found('second-brain = "hermes', 'sb-brain = "hermes')

    def test_an_explicit_package_list_is_found(self):
        self.assert_found('[tool.setuptools.packages.find]\nwhere = ["src"]', '[tool.setuptools]\npackages = ["sb_processing"]')

    def test_a_package_dir_mapping_is_found(self):
        self.assert_found("[tool.setuptools.dynamic]", '[tool.setuptools.package-dir]\nsb_processing = "processing/sb_processing"\n\n[tool.setuptools.dynamic]')

    def test_an_entry_points_table_is_found(self):
        self.assertTrue(pyproject_problems(self.text + '\n[project.entry-points."x"]\ny = "z:w"\n'))


class NothingOfProcessingIsUnderSrcOrInstallerTest(unittest.TestCase):
    def test_no_file_under_src_or_installer_names_sb_processing(self):
        for place in ("src", "installer"):
            with self.subTest(place=place):
                self.assertEqual(mentions_of_the_package(os.path.join(REPO_ROOT, place)), [])

    def test_the_scan_really_looked_at_files(self):
        self.assertGreater(len(list(files_below(os.path.join(REPO_ROOT, "src")))), 30)
        self.assertGreater(len(list(files_below(os.path.join(REPO_ROOT, "installer")))), 40)

    def test_processing_is_a_sibling_of_src_and_installer_not_inside_them(self):
        for place in ("src", "installer"):
            self.assertFalse(is_inside(PROCESSING_DIRECTORY, os.path.join(REPO_ROOT, place)))
        self.assertEqual(os.listdir(os.path.join(REPO_ROOT, "src")), ["hermes_second_brain"])

    def test_the_mention_scan_finds_a_name_and_a_text_in_synthetic_trees(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "pkg"))
            with open(os.path.join(root, "pkg", "ok.py"), "w", encoding="utf-8") as handle:
                handle.write("x = 1\n")
            self.assertEqual(mentions_of_the_package(root), [])
            with open(os.path.join(root, "pkg", "uses.py"), "w", encoding="utf-8") as handle:
                handle.write("import " + PACKAGE_NAME + "\n")
            os.makedirs(os.path.join(root, PACKAGE_NAME))
            with open(os.path.join(root, PACKAGE_NAME, "empty.py"), "w", encoding="utf-8"):
                pass

            self.assertEqual(sorted(mentions_of_the_package(root)), [os.path.join("pkg", "uses.py"), os.path.join(PACKAGE_NAME, "empty.py")])


class ReleaseBundleCannotPickUpProcessingTest(unittest.TestCase):
    def test_the_source_roots_of_the_bundle_are_src_and_the_installer_package_only(self):
        self.assertEqual(RELEASE_BUNDLE.WHEEL_SOURCE_TREE, "src")
        self.assertEqual(RELEASE_BUNDLE.INSTALLER_SOURCE, "installer/sb_installer")
        self.assertEqual(RELEASE_BUNDLE.WHEEL_SOURCE_FILES, ("pyproject.toml", "README.md", "LICENSE"))
        self.assertEqual(RELEASE_BUNDLE.PYZ_PACKAGE, "sb_installer")

    def test_processing_lies_inside_none_of_the_copied_roots(self):
        for relative in (RELEASE_BUNDLE.WHEEL_SOURCE_TREE, RELEASE_BUNDLE.INSTALLER_SOURCE):
            with self.subTest(root=relative):
                self.assertFalse(is_inside(PROCESSING_DIRECTORY, os.path.join(REPO_ROOT, *relative.split("/"))))
                self.assertFalse(is_inside(os.path.join(REPO_ROOT, *relative.split("/")), PROCESSING_DIRECTORY))

    def test_the_member_patterns_accept_the_shipped_packages_and_refuse_every_name_of_processing(self):
        self.assertTrue(RELEASE_BUNDLE.WHEEL_MEMBER.fullmatch("hermes_second_brain/cli.py"))
        self.assertTrue(RELEASE_BUNDLE.PYZ_MEMBER.fullmatch("sb_installer/cli.py"))
        for name in ("sb_processing/composition.py", "sb_processing/adapters/state_store.py", "processing/sb_processing/composition.py", "processing/x.py"):
            with self.subTest(name=name):
                self.assertIsNone(RELEASE_BUNDLE.WHEEL_MEMBER.fullmatch(name))
                self.assertIsNone(RELEASE_BUNDLE.PYZ_MEMBER.fullmatch(name))

    def test_the_real_staging_function_copies_no_file_of_processing(self):
        with tempfile.TemporaryDirectory() as stage:
            staged = RELEASE_BUNDLE.stage_sources(REPO_ROOT, stage)
            copied = [os.path.relpath(path, stage) for path in files_below(stage)]

        self.assertGreater(len(copied), 40)
        self.assertEqual(shipped_members(sorted(staged.digests)), [])
        self.assertEqual([path for path in copied if PACKAGE_NAME in path or "/processing/" in "/" + path], [])


class ProcessingHasNoEntryPointTest(unittest.TestCase):
    def test_there_is_no_main_cli_setup_or_pyproject_file_anywhere_in_processing(self):
        self.assertEqual(entry_point_files(PROCESSING_DIRECTORY), [])

    def test_the_scan_really_looked_at_the_package(self):
        self.assertGreater(len(list(files_below(PACKAGE_ROOT))), 20)

    def test_no_module_imports_an_argument_parser_or_reads_sys_argv(self):
        findings = {}
        for path in files_below(PACKAGE_ROOT):
            with open(path, encoding="utf-8") as handle:
                found = argument_parser_uses(handle.read())
            if found:
                findings[os.path.relpath(path, PROCESSING_DIRECTORY)] = found

        self.assertEqual(findings, {})

    def test_the_checks_find_each_offence_in_synthetic_input(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ENTRY_POINT_FILES:
                os.makedirs(os.path.join(root, "sb_processing", "sub"), exist_ok=True)
                with open(os.path.join(root, "sb_processing", "sub", name), "w", encoding="utf-8"):
                    pass
            self.assertEqual([os.path.basename(path) for path in entry_point_files(root)], sorted(ENTRY_POINT_FILES))
        offences = ("import argparse\n", "from argparse import ArgumentParser\n", "import sys\nargs = sys.argv\n", "import optparse\n", "from getopt import getopt\n")
        for source in offences:
            with self.subTest(source=source):
                self.assertTrue(argument_parser_uses(source))
        self.assertEqual(argument_parser_uses("import os\nimport sys\nprint(sys.version_info)\n"), [])


class BuiltArtifactsContainNothingOfProcessingTest(unittest.TestCase):
    def setUp(self):
        require_toolchain()  # skips with the reason (pip / setuptools missing) before anything is built

    def test_a_wheel_built_from_a_copy_of_the_whole_repository_has_no_member_of_processing(self):
        wheel = build_whole_tree_wheel()

        members = wheel_members(wheel.path)

        self.assertEqual({name.split("/")[0] for name in members}, {"hermes_second_brain", "hermes_second_brain-0.1.0.dist-info"})
        self.assertEqual(shipped_members(members), [])

    def test_the_real_release_bundle_wheel_and_zipapp_have_no_member_of_processing(self):
        bundle = real_bundle()
        wheels = [name for name in os.listdir(bundle) if name.endswith(".whl")]
        self.assertEqual(len(wheels), 1)
        with zipfile.ZipFile(os.path.join(bundle, wheels[0])) as wheel, zipfile.ZipFile(os.path.join(bundle, RELEASE_BUNDLE.PYZ_NAME)) as pyz:
            wheel_names, pyz_names = wheel.namelist(), pyz.namelist()

        self.assertGreater(len(wheel_names), 10)
        self.assertGreater(len(pyz_names), 40)
        self.assertEqual(shipped_members(wheel_names), [])
        self.assertEqual(shipped_members(pyz_names), [])
        self.assertTrue(all(re.match(r"(sb_installer/|__main__\.py$)", name) for name in pyz_names), pyz_names[:5])

    def test_the_member_filter_finds_a_shipped_name_in_a_synthetic_list(self):
        self.assertEqual(shipped_members(["hermes_second_brain/a.py", "sb_processing/x.py", "processing/y.py", "hermes_second_brain/sb_processing.py"]),
                         ["sb_processing/x.py", "processing/y.py", "hermes_second_brain/sb_processing.py"])


if __name__ == "__main__":
    unittest.main()
