"""Helpers for the install-skill evidence harness tests (WV2-8). Standard library only.

`load_script()` loads scripts/skill_command_check.py by file path (an outer-layer tool, not part of the wheel).
`make_bundle()` writes a synthetic six-file bundle (the harness reads SKILL.md, SHA256SUMS and the wheel name only).
`write_shim()` writes an executable that runs the CLI of THIS source tree on the sandbox interpreter, so every result
obtained with it is "sandbox only" evidence. `FakePathA` stands in for the Path A installer and the interpreter probe:
it exercises the harness logic and is never evidence about the real installer.
"""

import hashlib
import importlib.util
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

TESTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(TESTS_DIR)
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "skill_command_check.py")
MUTANT_PATH = os.path.join(TESTS_DIR, "lifecycle", "skill_command_mutants.py")
SKILL_SOURCE = os.path.join(REPO_ROOT, "adapters", "hermes", "skills", "second-brain", "SKILL.md")
SRC_DIR = os.path.join(REPO_ROOT, "src")
SKILL_SHA256 = "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
WHEEL_NAME = "hermes_second_brain-0.1.0-py3-none-any.whl"

_module = None
_scratch_roots = []


def load_script():
    global _module
    if _module is None:
        spec = importlib.util.spec_from_file_location("skill_command_check", SCRIPT_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules["skill_command_check"] = module
        spec.loader.exec_module(module)
        _module = module
    return _module


_pycache = None


def pycache_dir():
    global _pycache
    if _pycache is None:
        _pycache = scratch_dir("scc-pyc-")
    return _pycache


def scratch_dir(prefix="scc-test-"):
    path = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    _scratch_roots.append(path)
    return path


def forget_scratch(path):
    """Remove one scratch directory now (it may hold read-only directories)."""
    for directory, names, _ in os.walk(path):
        for name in names:
            full = os.path.join(directory, name)
            if not os.path.islink(full):
                os.chmod(full, 0o755)
    os.chmod(path, 0o755)
    shutil.rmtree(path, ignore_errors=True)


def read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def write_bytes(path, data, mode=0o644):
    with open(path, "wb") as stream:
        stream.write(data)
    os.chmod(path, mode)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def make_bundle(directory, skill_bytes=None, version="0.1.0", sums_override=None):
    """A synthetic six-file bundle in `directory` (created). Returns the directory."""
    os.makedirs(directory, exist_ok=True)
    skill = read_bytes(SKILL_SOURCE) if skill_bytes is None else skill_bytes
    files = {
        "hermes_second_brain-%s-py3-none-any.whl" % version: b"synthetic wheel bytes\n",
        "hermes_second_brain-%s.tar.gz" % version: b"synthetic sdist bytes\n",
        "second-brain-installer.pyz": b"synthetic zipapp bytes\n",
        "SKILL.md": skill,
        "PROVENANCE.json": b"{}\n",
    }
    for name, data in files.items():
        write_bytes(os.path.join(directory, name), data)
    lines = "".join("%s  %s\n" % (sha256_bytes(files[name]), name) for name in sorted(files))
    write_bytes(os.path.join(directory, "SHA256SUMS"), (lines if sums_override is None else sums_override).encode("utf-8"))
    return directory


def write_shim(directory, mutant=None, name="second-brain"):
    """An executable that runs this tree's CLI (or a deliberately wrong variant of it) on the sandbox interpreter."""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, name)
    target = "-m hermes_second_brain" if mutant is None else "%s %s" % (shlex.quote(MUTANT_PATH), shlex.quote(mutant))
    # Test-speed variant: bytecode is cached in a scratch directory OUTSIDE the repository (the harness sets PYTHONDONTWRITEBYTECODE=1,
    # so without a cache every CLI start recompiles the whole package). Nothing is ever written into the source tree.
    body = ("#!/bin/sh\nunset PYTHONDONTWRITEBYTECODE\nPYTHONPYCACHEPREFIX=%s PYTHONPATH=%s exec python3 %s \"$@\"\n"
            % (shlex.quote(pycache_dir()), shlex.quote(SRC_DIR), target))
    write_bytes(path, body.encode("utf-8"), 0o755)
    return path


def harness_environment(tmpdir):
    """The environment of a harness subprocess in the tests: nothing but what the harness needs."""
    return {"PATH": os.path.dirname(sys.executable) + ":/usr/bin:/bin", "TMPDIR": tmpdir, "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C.UTF-8"}


def dropped_capabilities_prefix():
    """argv prefix that drops inheritable and ambient capabilities (so permission bits apply), or None."""
    tool = shutil.which("setpriv")
    if tool is None:
        return None
    prefix = [tool, "--inh-caps=-all", "--ambient-caps=-all"]
    try:
        probe = subprocess.run(prefix + ["true"], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return prefix if probe.returncode == 0 else None


def run_harness(arguments, scratch, drop_capabilities=False, timeout=600):
    """Run the harness as a real subprocess. Returns (CompletedProcess, report dict or None, report path)."""
    out_path = os.path.join(scratch, "report-%d.json" % len(os.listdir(scratch)))
    tmpdir = os.path.join(scratch, "tmp")
    os.makedirs(tmpdir, exist_ok=True)
    command = [sys.executable, "-B", "-W", "error", SCRIPT_PATH] + list(arguments)
    if "--json-out" not in command:
        command += ["--json-out", out_path]
    prefix = dropped_capabilities_prefix() if drop_capabilities else None
    if drop_capabilities and prefix is None:
        raise RuntimeError("capabilities cannot be dropped here")
    done = subprocess.run((prefix or []) + command, capture_output=True, text=True, timeout=timeout,
                          env=harness_environment(tmpdir), cwd=scratch)
    report_path = command[command.index("--json-out") + 1]
    report = None
    if os.path.isfile(report_path):
        with open(report_path, encoding="utf-8") as stream:
            report = json.load(stream)
    return done, report, report_path


def scenario_status(report):
    return {item["id"]: item["status"] for item in report["scenarios"]}


def failed_ids(report):
    return sorted(item["id"] for item in report["scenarios"] if item["status"] == "fail")


def mode_bits(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


class FakePathA:
    """A stand-in for the Path A installer (second-brain-installer.pyz) and for the interpreter probe.

    It is called like the harness's child runner: fake(argv, env, cwd, timeout). Calls of the installed CLI are handed to a real
    shim, everything else is simulated on the real file system of the temporary world. Flags in `bugs` make it misbehave:
    `overwrites_foreign`, `uninstall_removes_foreign`, `no_cli`, `wrong_refusal_code`, `skill_bytes_wrong`.
    """

    def __init__(self, scc, shim, python, version=(3, 12, 3), implementation="CPython", bugs=()):
        self.scc, self.shim, self.python = scc, shim, python
        self.version, self.implementation, self.bugs = version, implementation, set(bugs)
        self.calls = []
        self.owned = {}
        self.skill_dirs_seen = []

    def __call__(self, argv, env, cwd, timeout):
        self.calls.append({"argv": list(argv), "env": dict(env), "cwd": cwd, "timeout": timeout})
        if argv[0] == self.python and len(argv) > 1 and argv[1] == self.scc.INLINE_FLAG:
            return self.scc.Completed(0, "%s %d %d %d\n" % ((self.implementation,) + self.version), "", False)
        if argv[0] == self.python:
            return self._installer(argv[2:], env)
        if argv[0].endswith(os.path.join("current", "venv", "bin", "second-brain")):
            return self.scc.run_child([self.shim] + list(argv[1:]), env, cwd, timeout)
        raise AssertionError("unexpected child command %r" % (argv,))

    def installer_calls(self):
        return [call["argv"] for call in self.calls if call["argv"][0] == self.python and call["argv"][1] != self.scc.INLINE_FLAG]

    def _root(self, env):
        return os.path.join(env["XDG_DATA_HOME"], "second-brain")

    def _result(self, code, document):
        return self.scc.Completed(code, json.dumps(document) + "\n", "", False)

    def _installer(self, arguments, env):
        command, options = arguments[0], arguments[1:]
        root = self._root(env)
        if command == "install":
            return self._install(root, options)
        if command == "uninstall":
            return self._uninstall(root)
        raise AssertionError("unexpected installer command %r" % (arguments,))

    def _install(self, root, options):
        skill_dir = options[options.index("--skill-dir") + 1]
        source = options[options.index("--skill-source") + 1]
        self.skill_dirs_seen.append(skill_dir)
        target = os.path.join(skill_dir, "second-brain", "SKILL.md")
        if os.path.lexists(target) and target not in self.owned and "overwrites_foreign" not in self.bugs:
            code = "path_invalid" if "wrong_refusal_code" in self.bugs else "skill_target_foreign"
            return self._result(3, {"command": "install", "result": "refused", "error": {"code": code, "message": "x"}})
        if not os.path.isdir(os.path.join(root, "versions")):
            venv_bin = os.path.join(root, "versions", "0.1.0", "venv", "bin")
            os.makedirs(venv_bin)
            if "no_cli" not in self.bugs:
                write_bytes(os.path.join(venv_bin, "second-brain"), b"#!/bin/sh\n", 0o755)
            os.symlink(os.path.join("versions", "0.1.0"), os.path.join(root, "current"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        data = read_bytes(source) + (b"x" if "skill_bytes_wrong" in self.bugs else b"")
        write_bytes(target, data)
        self.owned[target] = True
        return self._result(0, {"command": "install", "result": "installed", "error": None})

    def _uninstall(self, root):
        victims = list(self.owned)
        if "uninstall_removes_foreign" in self.bugs:
            victims = [os.path.join(directory, "second-brain", "SKILL.md") for directory in self.skill_dirs_seen]
        for target in victims:
            if os.path.isfile(target):
                os.unlink(target)
                os.rmdir(os.path.dirname(target))
        self.owned = {}
        shutil.rmtree(root, ignore_errors=True)
        return self._result(0, {"command": "uninstall", "result": "uninstalled", "error": None})
