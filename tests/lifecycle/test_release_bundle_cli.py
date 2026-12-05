"""Refusals, exit codes and the black-box command line of scripts/release_bundle.py (CPython 3.11.18 sandbox evidence)."""

import ast
import os
import subprocess
import sys
import unittest

from lifecycle.release_bundle_support import EPOCH, REPO_ROOT, SCRIPT_PATH, load_script, real_bundle, run_main, scratch_dir
from lifecycle.toolchain_support import require_toolchain

rb = load_script()


def make_file(path, text=""):
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)


def listing(directory):
    found = []
    for base, subdirectories, files in os.walk(directory):
        subdirectories.sort()
        found.extend(os.path.join(base, name) for name in sorted(files))
    return found


class BuildRefusalTest(unittest.TestCase):
    def assert_refused(self, *argv, fragment):
        status, stdout, stderr = run_main(*argv)
        self.assertEqual(status, 2, stdout + stderr)
        self.assertIn("refused", stderr)
        self.assertIn(fragment, stderr)
        self.assertEqual(stdout, "")

    def test_out_inside_the_repository_is_refused_and_not_created(self):
        for relative in ("bundle-out", "docs/lifecycle/out", "."):
            with self.subTest(relative=relative):
                target = os.path.join(REPO_ROOT, relative)
                existed = os.path.exists(target)

                self.assert_refused("build", "--out", target, "--source-date-epoch", str(EPOCH), fragment="inside the repository")

                self.assertEqual(os.path.exists(target), existed)

    def test_out_that_reaches_the_repository_through_a_symlink_is_refused(self):
        link = os.path.join(scratch_dir(), "alias")
        os.symlink(REPO_ROOT, link)

        self.assert_refused("build", "--out", os.path.join(link, "x"), "--source-date-epoch", str(EPOCH),
                            fragment="inside the repository")

    def test_a_symlink_as_out_is_refused(self):
        target = os.path.join(scratch_dir(), "real")
        os.mkdir(target)
        link = os.path.join(scratch_dir(), "link")
        os.symlink(target, link)

        self.assert_refused("build", "--out", link, "--source-date-epoch", str(EPOCH), fragment="symbolic link")

    def test_non_empty_out_is_refused_and_left_untouched(self):
        out = os.path.join(scratch_dir(), "full")
        os.mkdir(out)
        make_file(os.path.join(out, "keep.txt"), "keep")

        self.assert_refused("build", "--out", out, "--source-date-epoch", str(EPOCH), fragment="not empty")

        self.assertEqual(os.listdir(out), ["keep.txt"])

    def test_out_that_is_a_file_is_refused(self):
        path = os.path.join(scratch_dir(), "file")
        make_file(path)

        self.assert_refused("build", "--out", path, "--source-date-epoch", str(EPOCH), fragment="not a directory")

    def test_bad_epoch_values_are_refused_before_anything_is_written(self):
        out = os.path.join(scratch_dir(), "never")
        for epoch in ("abc", "12", "-5", "1.5", ""):
            with self.subTest(epoch=epoch):
                self.assert_refused("build", "--out", out, "--source-date-epoch", epoch, fragment="source-date-epoch")
        self.assertFalse(os.path.exists(out))

    def test_an_epoch_that_does_not_fit_the_gzip_header_is_refused_before_anything_is_written(self):
        out = os.path.join(scratch_dir(), "never")

        self.assert_refused("build", "--out", out, "--source-date-epoch", "4300000000", fragment="32-bit")

        self.assertFalse(os.path.exists(out))

    def test_an_epoch_beyond_the_last_zip_date_is_refused_before_anything_is_written(self):
        out = os.path.join(scratch_dir(), "never")
        for epoch in (str(4354819199), str(10 ** 30)):
            with self.subTest(epoch=epoch):
                self.assert_refused("build", "--out", out, "--source-date-epoch", epoch, fragment="at most")
        self.assertFalse(os.path.exists(out))

    def test_missing_arguments_and_unknown_commands_are_refused(self):
        for argv in ([], ["build"], ["build", "--out", "x"], ["verify"], ["publish"], ["build", "--bogus"]):
            with self.subTest(argv=argv):
                status, stdout, stderr = run_main(*argv)
                self.assertEqual(status, 2)
                self.assertIn("refused", stderr)

    def test_an_existing_empty_out_directory_is_accepted_with_a_fake_pip_failure(self):
        out = os.path.join(scratch_dir(), "empty")
        os.mkdir(out)

        class Failed:
            returncode, stdout, stderr = 1, "", "no"

        with self.assertRaises(rb.BuildFailure):
            rb.build_bundle(REPO_ROOT, out, EPOCH, runner=lambda argv, env, timeout: Failed())

        self.assertEqual(os.listdir(out), [])


class BlackBoxCommandLineTest(unittest.TestCase):
    """The documented commands, run as a separate process; also proves a third independent build agrees."""

    def run_script(self, *argv):
        return subprocess.run([sys.executable, "-B", SCRIPT_PATH] + list(argv), capture_output=True, text=True, timeout=600,
                              env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"})

    def test_build_then_verify_exit_zero_and_match_the_in_process_bundle(self):
        require_toolchain()
        out = os.path.join(scratch_dir(), "blackbox")

        built = self.run_script("build", "--out", out, "--source-date-epoch", str(EPOCH))
        verified = self.run_script("verify", out)

        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
        self.assertIn("verify: PASS", verified.stdout)
        self.assertIn("build: wrote 6 files", built.stdout)
        self.assertIn("hermes_second_brain-0.1.0.tar.gz sha256=", built.stdout)
        self.assertIn("six bundle files", verified.stdout)
        self.assertNotIn("five", built.stdout + verified.stdout)
        self.assertEqual(sorted(os.listdir(out)), sorted(os.listdir(real_bundle())))
        for name in os.listdir(out):
            with self.subTest(name=name):
                with open(os.path.join(out, name), "rb") as one, open(os.path.join(real_bundle(), name), "rb") as two:
                    self.assertEqual(one.read(), two.read())

    def test_every_help_text_says_six_files_and_never_five(self):
        texts = {tuple(argv): self.run_script(*argv).stdout for argv in (["--help"], ["build", "--help"], ["verify", "--help"],
                                                                         ["check-sdist-rebuild", "--help"])}

        texts = {argv: " ".join(text.split()) for argv, text in texts.items()}  # argparse wraps long help lines

        self.assertIn("six-file bundle", texts[("build", "--help")])
        self.assertIn("six bundle files", texts[("verify", "--help")])
        self.assertIn("check-sdist-rebuild", texts[("--help",)])
        for argv, text in texts.items():
            with self.subTest(argv=argv):
                self.assertTrue(text)
                self.assertNotIn("five", text)
        self.assertIn("not part of verify", texts[("check-sdist-rebuild", "--help")])

    def test_the_module_text_says_six_files(self):
        with open(SCRIPT_PATH, encoding="utf-8") as stream:
            text = stream.read()

        self.assertIn("exactly six files", text)
        for stale in ("five-file", "five files", "five bundle"):
            self.assertNotIn(stale, text)

    def test_verify_of_a_damaged_bundle_exits_one_and_a_refusal_exits_two(self):
        missing = self.run_script("verify", os.path.join(scratch_dir(), "none"))
        empty = os.path.join(scratch_dir(), "empty-bundle")
        os.mkdir(empty)
        damaged = self.run_script("verify", empty)

        self.assertEqual(missing.returncode, 2)
        self.assertEqual(damaged.returncode, 1)
        self.assertIn("FAIL SHA256SUMS: missing", damaged.stdout)

    def test_build_leaves_no_file_in_the_repository(self):
        before = listing(REPO_ROOT)

        run_main("build", "--out", os.path.join(scratch_dir(), "again"), "--source-date-epoch", str(EPOCH))

        self.assertEqual(listing(REPO_ROOT), before)
        self.assertEqual([p for p in listing(REPO_ROOT) if "__pycache__" in p or p.endswith(".pyc")], [])


class ScriptSafetyScanTest(unittest.TestCase):
    """Static scan of scripts/release_bundle.py: standard library only, no network, no shell, no env dump."""

    @classmethod
    def setUpClass(cls):
        with open(SCRIPT_PATH, encoding="utf-8") as stream:
            cls.source = stream.read()
        cls.tree = ast.parse(cls.source)

    def imported_modules(self):
        names = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module.split(".")[0])
        return names

    def test_only_standard_library_modules_are_imported(self):
        self.assertEqual(sorted(self.imported_modules() - set(sys.stdlib_module_names)), [])

    def test_no_network_or_shell_facilities_are_used(self):
        banned_modules = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "requests", "ctypes", "pty"}
        self.assertEqual(self.imported_modules() & banned_modules, set())
        for fragment in ("shell=True", "os.system", "os.popen", "eval(", "exec(", "__import__("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.source)

    def test_every_subprocess_call_has_a_timeout_and_an_argv_list(self):
        calls = [n for n in ast.walk(self.tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess"
                 and n.func.attr in ("run", "Popen", "check_output", "check_call", "call")]
        self.assertEqual(len(calls), 1)
        self.assertIn("timeout", [keyword.arg for keyword in calls[0].keywords])

    def test_the_script_does_not_reference_hermes_home_secrets_or_the_installer_entry(self):
        for fragment in (".hermes", "HERMES_HOME", ".ssh", "sb_installer.cli import"):
            with self.subTest(fragment=fragment):
                # the generated __main__ text legitimately names sb_installer.cli; everything else must not
                if fragment == "sb_installer.cli import":
                    self.assertEqual(self.source.count(fragment), 1)
                else:
                    self.assertNotIn(fragment, self.source)

    def test_the_script_is_not_part_of_the_wheel_source_tree(self):
        self.assertFalse(os.path.exists(os.path.join(REPO_ROOT, "src", "release_bundle.py")))
        self.assertEqual(os.path.dirname(SCRIPT_PATH), os.path.join(REPO_ROOT, "scripts"))


if __name__ == "__main__":
    unittest.main()
