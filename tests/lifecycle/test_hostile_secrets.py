"""S7: secret and output safety. Evidence: CPython 3.11.18 sandbox only.

Canary environment variables and canary file contents must appear in no stdout/stderr (text and JSON), no manifest, journal or
backup, and no child process environment; the installer never reads HERMES_HOME.
"""

import ast
import io
import json
import os
import re
import stat
import sys
import tempfile
import unittest

from sb_installer.adapters.process import build_child_env, VenvPipRunner
from sb_installer.cli import main
from sb_installer.ports import ChildDirs

from lifecycle.hostile_support import AuditRecorder, crashed_upgrade, install_versions, journal_mutations, read, skill_dir_violations, write
from lifecycle.installer_fakes import CrashAt, Harness, SimulatedCrash, Workspace, composition_for, sha256_bytes

PACKAGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "installer", "sb_installer")
CANARY_ENV = {"SB_TEST_SECRET": "CANARY-SB-TEST-SECRET-71", "ANTHROPIC_API_KEY": "CANARY-ANTHROPIC-KEY-72", "HERMES_HOME": "",
              "PIP_INDEX_URL": "http://CANARY-PIP-INDEX-73.invalid/simple", "PIP_CONFIG_FILE": "/CANARY-PIP-CONFIG-74/pip.conf",
              "PIP_FIND_LINKS": "/CANARY-FIND-LINKS-75", "PYTHONPATH": "/CANARY-PYTHONPATH-76", "GITHUB_TOKEN": "CANARY-GITHUB-77"}


class SecretCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.hermes_home = self.ws.path("hermes-home")
        os.makedirs(self.hermes_home)
        self.file_canaries = {os.path.join(self.hermes_home, "config.yaml"): b"api_key: CANARY-FILE-YAML-81\n",
                              os.path.join(self.hermes_home, ".env"): b"ANTHROPIC_API_KEY=CANARY-FILE-ENV-82\n",
                              os.path.join(self.hermes_home, "auth.json"): b'{"token": "CANARY-FILE-AUTH-83"}'}
        for path, data in self.file_canaries.items():
            write(path, data)
        self.env = dict(CANARY_ENV, HERMES_HOME=self.hermes_home)
        self.needles = ["CANARY-SB-TEST-SECRET-71", "CANARY-ANTHROPIC-KEY-72", "CANARY-PIP-INDEX-73", "CANARY-PIP-CONFIG-74", "CANARY-FIND-LINKS-75",
                        "CANARY-PYTHONPATH-76", "CANARY-GITHUB-77", "CANARY-FILE-YAML-81", "CANARY-FILE-ENV-82", "CANARY-FILE-AUTH-83"]
        self.harness = Harness(self.ws)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), composition=composition_for(self.harness, self.env), stdout=out, stderr=err)
        return code, out.getvalue() + err.getvalue()

    def root_files(self):
        """The text of every file the installer wrote that is not an installed payload: records, links, skill file."""
        texts = []
        for base in (self.ws.root, self.ws.bin_dir, self.ws.skill_dir):
            for dirpath, _, filenames in os.walk(base):
                for name in filenames:
                    path = os.path.join(dirpath, name)
                    if not os.path.islink(path) and os.path.getsize(path) < 1 << 20:
                        texts.append((path, read(path).decode("latin-1")))
                for name in os.listdir(dirpath):
                    if os.path.islink(os.path.join(dirpath, name)):
                        texts.append((os.path.join(dirpath, name), os.readlink(os.path.join(dirpath, name))))
        return texts

    def assert_clean(self, text, where):
        for needle in self.needles:
            self.assertNotIn(needle, text, f"{needle} leaked into {where}")


class OutputsAndRecordsTest(SecretCase):
    def test_no_canary_reaches_stdout_stderr_manifest_journal_backup_or_any_written_file_in_a_whole_lifecycle(self):
        wheel, sha = self.ws.wheel("0.1.0")
        wheel2, sha2 = self.ws.wheel("0.1.1")
        skill = ["--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir, "--skill-sha256", sha256_bytes(self.ws.skill_bytes)]
        base = ["--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir]
        outputs = []
        with AuditRecorder() as recorder:
            for argv in (["install", "--wheel", wheel, "--sha256", sha, *base, *skill, "--dry-run"], ["install", "--wheel", wheel, "--sha256", sha, *base, *skill],
                         ["install", "--wheel", wheel, "--sha256", sha, *base, *skill], ["install", "--wheel", wheel2, "--sha256", sha2, *base, *skill],
                         ["status", *base], ["rollback", "--prefix", self.ws.root, "--dry-run"], ["rollback", "--prefix", self.ws.root],
                         ["uninstall", "--prefix", self.ws.root, "--dry-run"], ["recover", "--prefix", self.ws.root], ["uninstall", "--prefix", self.ws.root],
                         ["uninstall", "--prefix", self.ws.root], ["install", "--wheel", wheel, "--sha256", "f" * 64, *base],
                         ["install", "--wheel", wheel, *base], ["install", "--bogus"], ["status", "--prefix", "relative/dir"], []):
                for mode in ([], ["--json"]) if "--bogus" not in argv else ([],):
                    code, text = self.run_cli(*argv, *mode)
                    outputs.append((" ".join(argv[:1] + mode), text))
                    self.assertNotIn("Traceback", text)

        for label, text in outputs:
            self.assert_clean(text, f"the output of {label}")
        self.assertEqual(skill_dir_violations(recorder.paths(), self.hermes_home), [], "HERMES_HOME is never opened, listed or written")

    def test_the_records_of_an_interrupted_upgrade_hold_no_canary_and_recover_and_status_never_print_their_content(self):
        ws, txn, wheel, sha = crashed_upgrade(self, "after_backup")
        self.ws, self.harness = ws, Harness(ws)
        records = {name: read(os.path.join(ws.root, name)).decode() for name in ("journal.json", "manifest.json")}
        records["backup.json"] = read(os.path.join(ws.root, "backups", txn, "backup.json")).decode()
        for name, text in records.items():
            self.assert_clean(text, name)
        outputs = [self.run_cli(*argv) for argv in (["status", "--prefix", ws.root], ["status", "--prefix", ws.root, "--json"],
                                                     ["recover", "--prefix", ws.root], ["recover", "--prefix", ws.root, "--json"])]
        for _, text in outputs:
            for name, content in records.items():
                for line in (line.strip() for line in content.splitlines() if len(line.strip()) > 24 and not line.strip().startswith(("{", "}", "[", "]"))):
                    self.assertNotIn(line, text, f"a line of {name} was printed")
            self.assertNotIn('"temp_paths"', text)
            self.assertNotIn('"skill_owned_before"', text)

    def test_a_tampered_record_with_a_canary_in_a_text_field_never_has_it_echoed_in_any_error(self):
        ws, txn, wheel, sha = crashed_upgrade(self, "after_backup")
        self.ws, self.harness = ws, Harness(ws)
        self.needles.append("CANARY-IN-RECORD-99")
        journal = json.loads(read(os.path.join(ws.root, "journal.json")))
        for label, mutate in (("txn", lambda d: d.update(txn="CANARY-IN-RECORD-99")), ("steps", lambda d: d.update(steps="CANARY-IN-RECORD-99")),
                              ("operation", lambda d: d.update(operation="CANARY-IN-RECORD-99")), ("key", lambda d: d.update({"CANARY-IN-RECORD-99": 1}))):
            document = json.loads(json.dumps(journal))
            mutate(document)
            write(os.path.join(ws.root, "journal.json"), json.dumps(document).encode())
            for argv in (["recover"], ["status"], ["uninstall"], ["rollback"]):
                _, text = self.run_cli(*argv, "--prefix", ws.root)
                _, text_json = self.run_cli(*argv, "--prefix", ws.root, "--json")
                self.assert_clean(text + text_json, f"{label} / {argv[0]}")
        write(os.path.join(ws.root, "journal.json"), json.dumps(journal).encode())
        manifest = json.loads(read(os.path.join(ws.root, "manifest.json")))
        for label, mutate in (("version", lambda d: d.update(version_id="CANARY-IN-RECORD-99")), ("extra key", lambda d: d.update({"CANARY-IN-RECORD-99": 1})),
                              ("schema", lambda d: d.update(schema_version="CANARY-IN-RECORD-99"))):
            document = json.loads(json.dumps(manifest))
            mutate(document)
            write(os.path.join(ws.root, "manifest.json"), json.dumps(document).encode())
            for argv in (["recover"], ["status"], ["uninstall"], ["rollback"]):
                _, text = self.run_cli(*argv, "--prefix", ws.root, "--json")
                self.assert_clean(text, f"manifest {label} / {argv[0]}")


class ChildEnvironmentTest(SecretCase):
    """A real subprocess runs in place of venv, pip and the installed CLI and dumps the environment it was given."""

    def make_script(self, path, body):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write(path, body.encode())
        os.chmod(path, 0o755)

    def test_venv_pip_and_the_installed_cli_get_only_the_allowlisted_environment(self):
        home = self.ws.path("child-home")
        tmpdir = self.ws.path("child-tmp")
        os.makedirs(home)
        os.makedirs(tmpdir)
        interpreter = self.ws.path("fake-bin", "python-dumper")
        dump = '#!/bin/sh\nenv | sort > "$HOME/dump.$$"\nexit 0\n'
        self.make_script(interpreter, dump)
        venv = self.ws.path("fake-venv")
        self.make_script(os.path.join(venv, "bin", "second-brain"), dump)
        parent = dict(self.env, PATH="/usr/bin:/bin", LANG="C.UTF-8", LC_ALL="C.UTF-8", HOME="/CANARY-REAL-HOME", TMPDIR="/CANARY-REAL-TMP", XDG_CONFIG_HOME="/CANARY-XDG-CONFIG")
        runner = VenvPipRunner(interpreter, parent)
        child = ChildDirs(home, tmpdir)

        runner.create_venv(self.ws.path("fake-venv-target"), child)
        runner.install_wheel(venv, self.ws.path("requirements.txt"), child)
        runner.run_installed(venv, ["--version"], child)

        dumps = sorted(os.listdir(home))
        self.assertEqual(len(dumps), 3)
        shared = {"PATH", "LANG", "LC_ALL", "HOME", "TMPDIR", "PYTHONDONTWRITEBYTECODE"}
        for index, name in enumerate(dumps):
            text = read(os.path.join(home, name)).decode()
            names = {line.split("=", 1)[0] for line in text.splitlines() if "=" in line}
            names.discard("PWD")      # set by the shell itself
            names.discard("SHLVL")
            names.discard("_")
            self.assert_clean(text, "a child environment")
            self.assertNotIn("CANARY-REAL", text)
            self.assertNotIn("CANARY-XDG", text)
            self.assertLessEqual(names, shared | {"PIP_CONFIG_FILE"}, names)
            self.assertIn(f"HOME={home}", text)
            self.assertIn(f"TMPDIR={tmpdir}", text)
            self.assertIn("PYTHONDONTWRITEBYTECODE=1", text)
            self.assertEqual("PIP_CONFIG_FILE=" + os.devnull in text, "PIP_CONFIG_FILE" in names)
        pip_dumps = [name for name in dumps if "PIP_CONFIG_FILE=" + os.devnull in read(os.path.join(home, name)).decode()]
        self.assertEqual(len(pip_dumps), 1, "only the pip child carries PIP_CONFIG_FILE, and it is /dev/null")

    def test_build_child_env_drops_every_pip_variable_and_everything_not_on_the_allowlist(self):
        parent = {name: "x" for name in ("PIP_INDEX_URL", "PIP_FIND_LINKS", "PIP_CONFIG_FILE", "PIP_REQUIRE_VIRTUALENV", "PYTHONPATH", "PYTHONHOME", "LD_PRELOAD",
                                         "HERMES_HOME", "ANTHROPIC_API_KEY", "XDG_DATA_HOME", "HOME", "TMPDIR", "SSH_AUTH_SOCK", "LC_ALL", "LANG", "LC_CTYPE", "PATH")}
        child = ChildDirs("/h", "/t")

        plain, pip = build_child_env(parent, child), build_child_env(parent, child, pip=True)

        self.assertEqual(set(plain), {"PATH", "LANG", "LC_ALL", "HOME", "TMPDIR", "PYTHONDONTWRITEBYTECODE"})
        self.assertEqual(set(pip), set(plain) | {"PIP_CONFIG_FILE"})
        self.assertEqual((pip["HOME"], pip["TMPDIR"], pip["PIP_CONFIG_FILE"]), ("/h", "/t", os.devnull))
        self.assertEqual({k: v for k, v in build_child_env({}, child).items()}, {"PATH": "/usr/bin:/bin", "HOME": "/h", "TMPDIR": "/t", "PYTHONDONTWRITEBYTECODE": "1"})


class StaticScanTest(unittest.TestCase):
    def sources(self):
        for dirpath, _, filenames in os.walk(PACKAGE_DIR):
            for name in sorted(filenames):
                path = os.path.join(dirpath, name)
                with open(path, encoding="utf-8") as stream:
                    yield os.path.relpath(path, PACKAGE_DIR), ast.parse(stream.read())

    def test_only_the_composition_root_reads_the_process_environment_and_nothing_reads_hermes_home(self):
        for relative, tree in self.sources():
            for node in ast.walk(tree):
                chain = _dotted(node) if isinstance(node, ast.Attribute) else ""
                if chain in ("os.environ", "os.getenv", "os.putenv", "os.unsetenv", "os.environb"):
                    self.assertEqual(relative, "composition.py", f"{relative}:{node.lineno} reads {chain}")
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotIn("HERMES_HOME", node.value.upper(), relative)

    def test_the_child_environment_function_names_only_allowlisted_variables_and_every_run_passes_env_explicitly(self):
        allowed = {"PATH", "LANG", "LC_ALL", "HOME", "TMPDIR", "PYTHONDONTWRITEBYTECODE", "PIP_CONFIG_FILE"}
        process = dict(self.sources())[os.path.join("adapters", "process.py")]
        function = next(n for n in ast.walk(process) if isinstance(n, ast.FunctionDef) and n.name == "build_child_env")
        names = {n.value for n in ast.walk(function) if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r"[A-Z][A-Z0-9_]+", n.value)}
        self.assertLessEqual(names, allowed)
        runs = [n for n in ast.walk(process) if isinstance(n, ast.Call) and _dotted(n.func) in ("subprocess.run", "subprocess.Popen")]
        self.assertTrue(runs)
        for call in runs:
            keywords = {k.arg: k.value for k in call.keywords}
            self.assertIn("env", keywords)
            self.assertIn("timeout", keywords)
            self.assertIsInstance(keywords["shell"], ast.Constant)
            self.assertIs(keywords["shell"].value, False)
            self.assertIsNotNone(keywords["stdin"], "no stdin: a child cannot read what the operator typed")


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


if __name__ == "__main__":
    unittest.main()
