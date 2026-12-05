"""Staging of clean source copies and the deterministic .pyz writer of scripts/release_bundle.py.

Evidence: CPython 3.11.18 sandbox only. Fake repositories live in temporary directories.
"""

import ast
import io
import os
import subprocess
import sys
import time
import unittest
import zipfile

from lifecycle.release_bundle_support import EPOCH, REPO_ROOT, load_script, scratch_dir

rb = load_script()


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def fake_repo():
    root = os.path.join(scratch_dir(), "repo")
    write(os.path.join(root, "pyproject.toml"), "[project]\nname='x'\n")
    write(os.path.join(root, "README.md"), "readme\n")
    write(os.path.join(root, "LICENSE"), "licence\n")
    write(os.path.join(root, "src", "pkg", "__init__.py"), "A = 1\n")
    write(os.path.join(root, "src", "pkg", "mod.py"), "B = 2\n")
    write(os.path.join(root, "src", "hermes_second_brain", "skill_data", "SKILL.md"), "mirror\n")
    write(os.path.join(root, "installer", "sb_installer", "__init__.py"), "")
    write(os.path.join(root, "installer", "sb_installer", "cli.py"), "def main(argv):\n    return 0\n")
    write(os.path.join(root, "installer", "sb_installer", "sub", "__init__.py"), "")
    write(os.path.join(root, "adapters", "hermes", "skills", "second-brain", "SKILL.md"), "skill\n")
    return root


def add_junk(root):
    write(os.path.join(root, "src", "pkg", "__pycache__", "mod.cpython-311.pyc"), "junk")
    write(os.path.join(root, "src", "pkg", "stale.pyc"), "junk")
    write(os.path.join(root, "src", "build", "lib", "x.py"), "junk")
    write(os.path.join(root, "src", "dist", "x.whl"), "junk")
    write(os.path.join(root, "src", "pkg.egg-info", "PKG-INFO"), "junk")
    write(os.path.join(root, "src", "pkg", "notes.txt"), "not python, not the skill data file")
    write(os.path.join(root, "src", "hermes_second_brain", "skill_data", "other.md"), "a second data file is not staged")
    write(os.path.join(root, "src", ".git", "config"), "junk")
    write(os.path.join(root, "src", ".venv", "x.py"), "junk")
    write(os.path.join(root, "installer", "sb_installer", "__pycache__", "cli.cpython-311.pyc"), "junk")
    write(os.path.join(root, "installer", "sb_installer", "notes.txt"), "not python")
    write(os.path.join(root, "tests", "test_x.py"), "not staged")
    write(os.path.join(root, "docs", "d.md"), "not staged")


def tree(root):
    found = []
    for directory, subdirectories, files in os.walk(root):
        subdirectories.sort()
        for name in sorted(files):
            found.append(os.path.relpath(os.path.join(directory, name), root).replace(os.sep, "/"))
    return found


class StageSourcesTest(unittest.TestCase):
    def stage(self, root):
        destination = os.path.join(scratch_dir(), "stage")
        return rb.stage_sources(root, destination), destination

    def test_only_the_allowlisted_sources_are_copied_without_build_debris(self):
        root = fake_repo()
        add_junk(root)

        staged, destination = self.stage(root)

        self.assertEqual(tree(staged.wheel_dir), ["LICENSE", "README.md", "pyproject.toml",
                                                  "src/hermes_second_brain/skill_data/SKILL.md", "src/pkg/__init__.py", "src/pkg/mod.py"])
        self.assertEqual(tree(staged.payload_dir), [
            "adapters/hermes/skills/second-brain/SKILL.md",
            "installer/sb_installer/__init__.py",
            "installer/sb_installer/cli.py",
            "installer/sb_installer/sub/__init__.py",
        ])

    def test_staged_modes_do_not_depend_on_the_checkout_umask(self):
        root = fake_repo()
        os.chmod(os.path.join(root, "src", "pkg", "mod.py"), 0o664)
        os.chmod(os.path.join(root, "README.md"), 0o600)

        staged, _ = self.stage(root)

        for relative in ("src/pkg/mod.py", "README.md", "pyproject.toml", "LICENSE"):
            with self.subTest(relative=relative):
                self.assertEqual(os.stat(os.path.join(staged.wheel_dir, relative)).st_mode & 0o777, 0o644)
        self.assertEqual(os.stat(os.path.join(staged.wheel_dir, "src", "pkg")).st_mode & 0o777, 0o755)

    def test_source_digests_cover_every_staged_file_with_repo_relative_names(self):
        root = fake_repo()

        staged, _ = self.stage(root)

        self.assertEqual(sorted(staged.digests), [
            "LICENSE", "README.md", "adapters/hermes/skills/second-brain/SKILL.md", "installer/sb_installer/__init__.py",
            "installer/sb_installer/cli.py", "installer/sb_installer/sub/__init__.py", "pyproject.toml",
            "src/hermes_second_brain/skill_data/SKILL.md", "src/pkg/__init__.py", "src/pkg/mod.py",
        ])
        self.assertEqual(staged.digests["src/pkg/mod.py"], rb.sha256_bytes(b"B = 2\n"))

    def test_a_symlink_in_the_sources_fails_the_build(self):
        root = fake_repo()
        os.symlink("mod.py", os.path.join(root, "src", "pkg", "alias.py"))

        with self.assertRaises(rb.BuildFailure) as caught:
            self.stage(root)

        self.assertIn("src/pkg/alias.py", str(caught.exception))

    def test_a_missing_allowlisted_source_fails_the_build_naming_it(self):
        root = fake_repo()
        os.unlink(os.path.join(root, "README.md"))

        with self.assertRaises(rb.BuildFailure) as caught:
            self.stage(root)

        self.assertIn("README.md", str(caught.exception))

    def test_a_missing_skill_data_file_fails_the_build_naming_it(self):
        root = fake_repo()
        os.unlink(os.path.join(root, "src", "hermes_second_brain", "skill_data", "SKILL.md"))

        with self.assertRaises(rb.BuildFailure) as caught:
            self.stage(root)

        self.assertIn("src/hermes_second_brain/skill_data/SKILL.md", str(caught.exception))

    def test_the_staged_wheel_input_is_the_sdist_allow_list_and_the_collector_agrees(self):
        root = fake_repo()
        add_junk(root)
        staged, _ = self.stage(root)

        collected = rb.collect_sdist_sources(staged.wheel_dir)

        self.assertEqual(sorted(collected), ["LICENSE", "README.md", "pyproject.toml",
                                             "src/hermes_second_brain/skill_data/SKILL.md"])
        self.assertEqual(collected["LICENSE"], b"licence\n")
        self.assertNotIn("src/pkg/notes.txt", collected)
        self.assertNotIn("src/hermes_second_brain/skill_data/other.md", collected)

    def test_a_missing_licence_fails_the_build_naming_it(self):
        root = fake_repo()
        os.unlink(os.path.join(root, "LICENSE"))

        with self.assertRaises(rb.BuildFailure) as caught:
            self.stage(root)

        self.assertIn("LICENSE", str(caught.exception))

    def test_real_repository_stages_the_package_sources_and_every_installer_module(self):
        destination = os.path.join(scratch_dir(), "real-stage")

        staged = rb.stage_sources(REPO_ROOT, destination)

        installer_files = sorted(
            os.path.relpath(os.path.join(d, n), REPO_ROOT).replace(os.sep, "/")
            for d, subdirectories, files in os.walk(os.path.join(REPO_ROOT, "installer", "sb_installer"))
            if "__pycache__" not in d for n in files if n.endswith(".py"))
        self.assertGreater(len(installer_files), 20)
        self.assertEqual(sorted(p for p in staged.digests if p.startswith("installer/")), installer_files)
        self.assertEqual([p for p in tree(staged.wheel_dir) if not p.startswith("src/hermes_second_brain/")],
                         ["LICENSE", "README.md", "pyproject.toml"])


class PyzTest(unittest.TestCase):
    def build(self, root, epoch=EPOCH):
        staged = rb.stage_sources(root, os.path.join(scratch_dir(), "stage"))
        return rb.build_pyz(staged.payload_dir, epoch)

    def test_members_are_main_plus_sorted_installer_modules_under_the_package_name(self):
        data = self.build(fake_repo())

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()

        self.assertEqual(names, ["__main__.py", "sb_installer/__init__.py", "sb_installer/cli.py",
                                 "sb_installer/sub/__init__.py"])

    def test_file_starts_with_the_env_shebang(self):
        self.assertTrue(self.build(fake_repo()).startswith(b"#!/usr/bin/env python3\n"))

    def test_member_metadata_is_fixed_from_the_epoch(self):
        data = self.build(fake_repo())

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                with self.subTest(member=info.filename):
                    self.assertEqual(info.date_time, time.gmtime(EPOCH)[:6])
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr, 0o100644 << 16)
                    self.assertEqual(info.extra, b"")

    def test_bytes_do_not_depend_on_mtime_creation_order_or_stage_directory(self):
        first = fake_repo()
        second_parent = scratch_dir()
        second = os.path.join(second_parent, "deeper", "repo")
        for path in reversed(tree(first)):
            write(os.path.join(second, path), read(os.path.join(first, path)))
        for directory, _, files in os.walk(second):
            for name in files:
                os.utime(os.path.join(directory, name), (1, 1))

        self.assertEqual(self.build(first), self.build(second))

    def test_a_different_epoch_gives_different_bytes(self):
        root = fake_repo()

        self.assertNotEqual(self.build(root, EPOCH), self.build(root, EPOCH + 86400))

    def test_generated_main_checks_the_python_version_before_importing_the_installer(self):
        text = rb.pyz_main_source()

        ast.parse(text, feature_version=(3, 8))
        self.assertLess(text.index("sys.version_info < (3, 12)"), text.index("from sb_installer.cli import main"))
        self.assertIn("second-brain-installer requires CPython 3.12 or newer; this interpreter is", text)
        self.assertIn("sys.exit(3)", text)
        self.assertIn("main(sys.argv[1:])", text)

    def test_real_installer_pyz_contains_exactly_every_py_module_of_the_tree(self):
        staged = rb.stage_sources(REPO_ROOT, os.path.join(scratch_dir(), "real-stage"))
        data = rb.build_pyz(staged.payload_dir, EPOCH)

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()

        expected = sorted(["__main__.py"] + [p[len("installer/"):] for p in staged.digests if p.startswith("installer/")],
                          key=lambda n: n.encode("utf-8"))
        self.assertEqual(names, expected)
        for name in names:
            with self.subTest(name=name):
                self.assertNotIn("__pycache__", name)
                self.assertNotIn("tests/", name)
                self.assertTrue(name.endswith(".py"))

    @unittest.skipUnless(sys.version_info < (3, 12), "the old-interpreter message can only be observed below 3.12")
    def test_running_the_real_pyz_on_an_old_interpreter_exits_3_with_the_version_message(self):
        staged = rb.stage_sources(REPO_ROOT, os.path.join(scratch_dir(), "real-stage"))
        path = os.path.join(scratch_dir(), rb.PYZ_NAME)
        with open(path, "wb") as stream:
            stream.write(rb.build_pyz(staged.payload_dir, EPOCH))

        for arguments in (["--help"], ["install"], []):
            with self.subTest(arguments=arguments):
                finished = subprocess.run([sys.executable, path] + arguments, capture_output=True, text=True, timeout=60,
                                          env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"})
                self.assertEqual(finished.returncode, 3)
                self.assertEqual(finished.stdout, "")
                self.assertIn("second-brain-installer requires CPython 3.12 or newer; this interpreter is "
                              + "%d.%d.%d" % sys.version_info[:3], finished.stderr)


if __name__ == "__main__":
    unittest.main()
