"""Subprocess adapter: the only module of the installer that starts processes.

argv lists only (never a shell), an explicit timeout on every call and an allow-listed child environment.
"""

import os
import subprocess
from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError
from sb_installer.ports import ProcessResult

DEFAULT_PATH = "/usr/bin:/bin"
MAX_CAPTURED_OUTPUT = 64 * 1024


class ProcessTimeout(Exception):
    """The child exceeded its timeout and was killed."""


@dataclass(frozen=True)
class Timeouts:
    venv: int = 120
    pip: int = 300
    verify: int = 60


def build_child_env(parent, child_dirs, pip=False):
    """The only environment a child process gets; nothing else is inherited from the parent."""
    env = {"PATH": parent.get("PATH") or DEFAULT_PATH}
    for name in ("LANG", "LC_ALL"):
        if name in parent:
            env[name] = parent[name]
    env.update({"HOME": child_dirs.home, "TMPDIR": child_dirs.tmpdir, "PYTHONDONTWRITEBYTECODE": "1"})
    if pip:
        env["PIP_CONFIG_FILE"] = os.devnull
    return env


class SubprocessExecutor:
    def __call__(self, argv, env, timeout, cwd):
        try:
            completed = subprocess.run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, timeout=timeout, shell=False, check=False)
        except subprocess.TimeoutExpired:
            raise ProcessTimeout() from None
        text = completed.stdout[:MAX_CAPTURED_OUTPUT].decode("utf-8", errors="replace")
        return ProcessResult(completed.returncode, text)


class VenvPipRunner:
    """Builds a venv, installs the staged wheel with pip, and runs the installed CLI."""

    def __init__(self, interpreter, parent_environment, executor=None, ignore_requires_python=False, timeouts=None):
        self._interpreter = interpreter
        self._parent = dict(parent_environment)
        self._execute = SubprocessExecutor() if executor is None else executor
        self._ignore_requires_python = ignore_requires_python
        self._timeouts = Timeouts() if timeouts is None else timeouts

    def create_venv(self, venv_dir, child):
        argv = [self._interpreter, "-I", "-m", "venv", "--without-pip", venv_dir]
        self._require_success(argv, child, self._timeouts.venv, "creating the venv", pip=False)

    def install_wheel(self, venv_dir, requirements_path, child):
        argv = [self._interpreter, "-I", "-m", "pip", "--python", os.path.join(venv_dir, "bin", "python"), "install"]
        if self._ignore_requires_python:
            argv.append("--ignore-requires-python")
        argv += ["--no-index", "--no-deps", "--isolated", "--no-cache-dir", "--no-compile", "--disable-pip-version-check",
                 "--require-hashes", "-r", requirements_path]
        self._require_success(argv, child, self._timeouts.pip, "installing the wheel with pip", pip=True)

    def run_installed(self, venv_dir, args, child):
        argv = [os.path.join(venv_dir, "bin", "second-brain")] + list(args)
        try:
            return self._run(argv, child, self._timeouts.verify, pip=False)
        except ProcessTimeout:
            raise InstallerError("verify_failed", f"the installed CLI timed out after {self._timeouts.verify} s") from None
        except OSError:
            raise InstallerError("verify_failed", "the installed CLI could not be started") from None

    def _require_success(self, argv, child, timeout, what, pip):
        try:
            result = self._run(argv, child, timeout, pip)
        except ProcessTimeout:
            raise InstallerError("build_failed", f"{what} timed out after {timeout} s") from None
        except OSError:
            raise InstallerError("build_failed", f"{what} could not start the interpreter") from None
        if result.returncode != 0:
            raise InstallerError("build_failed", f"{what} failed with exit status {result.returncode}")

    def _run(self, argv, child, timeout, pip):
        return self._execute(argv, build_child_env(self._parent, child, pip=pip), timeout, child.home)
