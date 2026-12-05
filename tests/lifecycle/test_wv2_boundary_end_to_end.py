"""WV2-5 (e): the install-skill command through the real entry point, in a subprocess on real temp directories.

Everything runs with an allow-listed environment (no inherited variable), a throw-away HOME and a SECOND_BRAIN_CONFIG
that names a file which does not exist (the command must never read a config). Evidence: CPython 3.11.18 sandbox
only, synthetic data; it says nothing about a Hermes host loading the skill.
"""

import hashlib
import json
import os
import stat
import sys
import tempfile
import unittest
import subprocess

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO_ROOT, "src")
PACKAGED = os.path.join(SRC, "hermes_second_brain", "skill_data", "SKILL.md")
SKILL_SHA256 = "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
WARNING_CODE = "skill_installed_not_proof_of_host_loading"
WARNING_MESSAGE = "the skill file is installed; that does not prove a host loaded it"
OTHER = b"---\nname: second-brain\n---\nan older or edited text\n"


def read(path):
    with open(path, "rb") as stream:
        return stream.read()


def tree(root):
    """Sorted (relative path, kind) of everything below root, never following links."""
    found = []
    for folder, directories, files in os.walk(root):
        for name in directories + files:
            path = os.path.join(folder, name)
            kind = "link" if os.path.islink(path) else "dir" if os.path.isdir(path) else "file"
            found.append((os.path.relpath(path, root), kind))
    return sorted(found)


class EndToEndCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="wv2e2e-")
        self.addCleanup(holder.cleanup)
        self.root = os.path.realpath(holder.name)
        self.home = os.path.join(self.root, "home")
        self.skills = os.path.join(self.root, "skills")
        os.mkdir(self.home)
        os.mkdir(self.skills)
        self.environment = {
            "PATH": os.defpath, "HOME": self.home, "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1",
            "SECOND_BRAIN_CONFIG": os.path.join(self.root, "no-such-config.toml"),
        }

    @property
    def target(self):
        return os.path.join(self.skills, "second-brain", "SKILL.md")

    def run_command(self, *arguments, cwd=None):
        command = [sys.executable, "-B", "-W", "error", "-m", "hermes_second_brain", "install-skill", *arguments]
        completed = subprocess.run(command, env=self.environment, capture_output=True, text=True, encoding="utf-8",
                                   cwd=cwd or self.root, timeout=120)
        return completed.returncode, completed.stdout, completed.stderr

    def install(self, *extra):
        return self.run_command("--skill-dir", self.skills, *extra)


class InstallTest(EndToEndCase):
    def test_a_dry_run_writes_nothing_and_exits_zero(self):
        before = tree(self.root)

        code, stdout, stderr = self.install("--dry-run")

        self.assertEqual((code, stderr), (0, ""))
        self.assertTrue(stdout.startswith(f"install-skill: would_install {self.target}\n"), stdout)
        self.assertEqual(tree(self.root), before)

    def test_an_install_writes_exactly_one_file_with_the_packaged_bytes(self):
        before = tree(self.root)

        code, stdout, stderr = self.install()

        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(read(self.target), read(PACKAGED))
        self.assertEqual(hashlib.sha256(read(self.target)).hexdigest(), SKILL_SHA256)
        added = [("skills/second-brain", "dir"), ("skills/second-brain/SKILL.md", "file")]
        self.assertEqual(tree(self.root), sorted(before + added))
        mode = stat.S_IMODE(os.lstat(self.target).st_mode)
        self.assertEqual(mode & 0o133, 0, oct(mode))  # the umask may only remove bits from 0644
        self.assertEqual(os.listdir(os.path.join(self.skills, "second-brain")), ["SKILL.md"])
        self.assertEqual(os.listdir(self.home), [])

    def test_a_repeat_is_unchanged_with_exit_zero_and_the_file_is_not_rewritten(self):
        self.install()
        first = os.lstat(self.target)

        code, stdout, stderr = self.install()

        self.assertEqual((code, stderr), (0, ""))
        self.assertTrue(stdout.startswith(f"install-skill: unchanged {self.target}\n"), stdout)
        second = os.lstat(self.target)
        self.assertEqual((first.st_ino, first.st_mtime_ns), (second.st_ino, second.st_mtime_ns))

    def test_a_dry_run_after_an_install_says_would_leave_unchanged(self):
        self.install()

        code, stdout, _ = self.install("--dry-run", "--json")

        self.assertEqual(code, 0)
        document = json.loads(stdout)
        self.assertEqual((document["action"], document["created_dir"], document["dry_run"]), ("would_leave_unchanged", False, True))

    def test_a_modified_file_exits_12_and_stays_byte_equal(self):
        os.mkdir(os.path.dirname(self.target))
        with open(self.target, "wb") as stream:
            stream.write(OTHER)

        for mode in ((), ("--json",), ("--dry-run",)):
            with self.subTest(mode=mode):
                code, stdout, stderr = self.install(*mode)

                self.assertEqual(code, 12)
                self.assertEqual(read(self.target), OTHER)
                self.assertEqual(os.listdir(os.path.dirname(self.target)), ["SKILL.md"])
                if "--json" in mode:
                    self.assertEqual((json.loads(stdout)["error"]["code"], stderr), ("SKILL_TARGET_FOREIGN", ""))
                else:
                    self.assertEqual(stdout, "")
                    self.assertTrue(stderr.startswith("error: SKILL_TARGET_FOREIGN: "), stderr)


class RefusalTest(EndToEndCase):
    def assert_refused(self, directory, exit_code=11, code="SKILL_DIR_INVALID", cwd=None):
        for mode in ((), ("--json",)):
            before = tree(self.root)
            returned, stdout, stderr = self.run_command("--skill-dir", directory, *mode, cwd=cwd)

            self.assertEqual(returned, exit_code, (directory, mode, stdout, stderr))
            if mode:
                self.assertEqual((json.loads(stdout)["error"]["code"], stderr), (code, ""))
            else:
                self.assertEqual(stdout, "")
                self.assertTrue(stderr.startswith(f"error: {code}: "), stderr)
            self.assertEqual(tree(self.root), before)

    def test_a_relative_directory_is_refused_even_when_it_exists_in_the_working_directory(self):
        self.assert_refused("skills")
        self.assert_refused("./skills")

    def test_a_missing_directory_is_refused(self):
        self.assert_refused(os.path.join(self.root, "does-not-exist"))

    def test_a_symbolic_link_directory_is_refused(self):
        link = os.path.join(self.root, "link-to-skills")
        os.symlink(self.skills, link)

        self.assert_refused(link)

    def test_a_file_as_directory_and_other_odd_directories_are_refused(self):
        plain = os.path.join(self.root, "a-file")
        with open(plain, "wb") as stream:
            stream.write(b"x")

        for directory in (plain, "", "/", self.skills + "/", self.skills + "//x", self.skills + "/../skills", "~/skills"):
            with self.subTest(directory=directory):
                self.assert_refused(directory)

    def test_a_directory_name_that_is_not_valid_utf8_is_refused_without_a_crash(self):
        raw = os.fsencode(self.skills) + b"/bad-\xff"

        for mode in ((), ("--json",)):
            with self.subTest(mode=mode):
                command = [sys.executable, "-B", "-W", "error", "-m", "hermes_second_brain", "install-skill", "--skill-dir", raw, *mode]
                completed = subprocess.run(command, env=self.environment, capture_output=True, cwd=self.root, timeout=120)

                self.assertEqual(completed.returncode, 11, completed.stderr)
                self.assertNotIn(b"Traceback", completed.stderr)
                self.assertNotIn(b"\xff", completed.stdout + completed.stderr)
        self.assertEqual(os.listdir(self.skills), [])

    def test_a_second_brain_entry_that_is_not_a_plain_directory_is_refused(self):
        os.symlink(self.root, os.path.join(self.skills, "second-brain"))

        self.assert_refused(self.skills)

    def test_the_default_install_root_and_the_python_environment_are_refused(self):
        data_home = os.path.join(self.root, "data")
        install_root = os.path.join(data_home, "second-brain")
        os.makedirs(install_root)
        self.environment["XDG_DATA_HOME"] = data_home

        self.assert_refused(install_root)
        self.assert_refused(sys.prefix)


class OutputTest(EndToEndCase):
    def test_text_output_is_three_lines_on_stdout_and_nothing_on_stderr(self):
        code, stdout, stderr = self.install()

        self.assertEqual((code, stderr), (0, ""))
        expected = [f"install-skill: installed {self.target}", f"sha256: {SKILL_SHA256}", f"warning: {WARNING_CODE}: {WARNING_MESSAGE}"]
        self.assertEqual(stdout.splitlines(), expected)

    def test_json_output_is_one_document_in_key_order_with_the_warning(self):
        code, stdout, stderr = self.install("--json")

        self.assertEqual((code, stderr), (0, ""))
        self.assertTrue(stdout.endswith("}\n"))
        document = json.loads(stdout)
        keys = ["schema_version", "ok", "action", "dry_run", "skill_file", "sha256", "created_dir", "warnings"]
        self.assertEqual(list(document), keys)
        self.assertEqual(document["warnings"], [{"code": WARNING_CODE, "message": WARNING_MESSAGE}])
        self.assertEqual((document["skill_file"], document["sha256"], document["created_dir"]), (self.target, SKILL_SHA256, True))

    def test_the_warning_is_present_for_unchanged_and_for_dry_runs_in_both_modes(self):
        self.install()
        for extra in ((), ("--json",), ("--dry-run",), ("--dry-run", "--json")):
            with self.subTest(extra=extra):
                code, stdout, stderr = self.install(*extra)

                self.assertEqual((code, stderr), (0, ""))
                self.assertIn(WARNING_CODE, stdout)

    def test_usage_errors_exit_2_with_a_usage_line_on_stderr_and_no_document(self):
        flawed = ((), ("--json",), ("--skill-dir",), ("--skill-dir", self.skills, "--force"),
                  ("--skill-dir", self.skills, "--config", "x"), ("--skill-dir", self.skills, "stray"))
        for arguments in flawed:
            with self.subTest(arguments=arguments):
                before = tree(self.root)

                code, stdout, stderr = self.run_command(*arguments)

                self.assertEqual((code, stdout), (2, ""))
                self.assertIn("usage:", stderr)
                self.assertEqual(tree(self.root), before)

    def test_the_command_works_with_no_config_file_and_a_config_variable_naming_a_missing_file(self):
        self.assertFalse(os.path.exists(self.environment["SECOND_BRAIN_CONFIG"]))

        code, _, stderr = self.install("--json")

        self.assertEqual((code, stderr), (0, ""))

    def test_the_help_exits_zero_and_names_the_honest_limits(self):
        code, stdout, _ = self.run_command("--help")

        self.assertEqual(code, 0)
        text = " ".join(stdout.split())
        for phrase in ("--skill-dir", "never replaces", "not proof"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
