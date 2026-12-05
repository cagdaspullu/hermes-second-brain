"""Helpers for the real-filesystem, real-venv, real-pip integration tests (CPython 3.11 sandbox evidence only).

Wheels are built offline from temp copies of the repository (never from the worktree itself) with
`--ignore-requires-python`, because the sandbox interpreter is older than the package's `>=3.12`.
"""

import atexit
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass

from lifecycle.toolchain_support import require_toolchain

TESTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(TESTS_DIR)
INSTALLER_DIR = os.path.join(REPO_ROOT, "installer")
COPY_ITEMS = ("pyproject.toml", "README.md", "src")
BUILD_TIMEOUT = 300
INSTALL_TIMEOUT = 600
_cache = {}
_scratch_root = []


@dataclass(frozen=True)
class BuiltWheel:
    path: str
    sha256: str
    version: str


def _scratch():
    if not _scratch_root:
        _scratch_root.append(tempfile.mkdtemp(prefix="sb-wheels-"))
        atexit.register(_forget, _scratch_root[0])
    return _scratch_root[0]


def _forget(path):
    shutil.rmtree(path, ignore_errors=True)


def build_wheel(version="0.1.0", tamper_version_output=False):
    """Build (and cache) a wheel of the package from a temp copy whose __version__ is `version`."""
    key = (version, tamper_version_output)
    if key not in _cache:
        _cache[key] = _build(version, tamper_version_output)
    return _cache[key]


def build_whole_tree_wheel():
    """A wheel built from a copy of the WHOLE repository (installer/ and tests/ included) to prove they are not packaged."""
    work = tempfile.mkdtemp(dir=_scratch())
    copy = os.path.join(work, "tree")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "build", "dist", "*.egg-info", ".venv")
    shutil.copytree(REPO_ROOT, copy, ignore=ignore)
    return _run_pip_wheel(work, copy, "0.1.0")


def _build(version, tamper):
    work = tempfile.mkdtemp(dir=_scratch())
    copy = os.path.join(work, "tree")
    os.mkdir(copy)
    for item in COPY_ITEMS:
        source = os.path.join(REPO_ROOT, item)
        if os.path.isdir(source):
            shutil.copytree(source, os.path.join(copy, item), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy(source, copy)
    package = os.path.join(copy, "src", "hermes_second_brain")
    _replace_once(os.path.join(package, "__init__.py"), '__version__ = "0.1.0"', f'__version__ = "{version}"')
    if tamper:
        _replace_once(os.path.join(package, "cli.py"), 'version=f"%(prog)s {version}"', 'version="%(prog)s 9.9.9"')
    return _run_pip_wheel(work, copy, version)


def _replace_once(path, old, new):
    with open(path, encoding="utf-8") as stream:
        text = stream.read()
    if text.count(old) != 1:
        raise AssertionError(f"{old!r} must occur exactly once in {path}")
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text.replace(old, new))


def _run_pip_wheel(work, copy, version):
    require_toolchain()
    out = os.path.join(work, "out")
    os.mkdir(out)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": work, "PYTHONDONTWRITEBYTECODE": "1"}
    argv = [sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index", "--ignore-requires-python",
            "--disable-pip-version-check", "-w", out, copy]
    result = subprocess.run(argv, env=env, cwd=work, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    if result.returncode != 0:
        raise AssertionError("offline wheel build failed:\n" + result.stdout[-2000:] + result.stderr[-2000:])
    (name,) = os.listdir(out)
    path = os.path.join(out, name)
    with open(path, "rb") as stream:
        return BuiltWheel(path, hashlib.sha256(stream.read()).hexdigest(), version)


def wheel_members(path):
    with zipfile.ZipFile(path) as archive:
        return archive.namelist()


def installer_env(workspace, strict=False):
    """Hermetic environment for an installer subprocess: HOME and XDG_* all inside the workspace."""
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": workspace.home,
        "XDG_DATA_HOME": workspace.path("xdg", "data"),
        "XDG_CONFIG_HOME": os.path.dirname(workspace.config_dir),
        "XDG_STATE_HOME": os.path.dirname(workspace.state_dir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": INSTALLER_DIR if strict else TESTS_DIR,
    }


def run_installer(workspace, argv, strict=False):
    """Run the installer CLI as a subprocess. strict=True runs the production entry point of the package."""
    module = "sb_installer" if strict else "lifecycle.installer_test_runner"
    command = [sys.executable, "-B", "-W", "error", "-m", module] + list(argv)
    result = subprocess.run(command, env=installer_env(workspace, strict), cwd=workspace.top, capture_output=True, text=True,
                            timeout=INSTALL_TIMEOUT)
    return result.returncode, result.stdout, result.stderr


def run_installed_cli(workspace, script, args):
    """Run an installed console script with an empty HOME, so no user config can change its result."""
    clean_home = workspace.path("clean-home")
    os.makedirs(clean_home, exist_ok=True)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": clean_home, "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run([script] + list(args), env=env, cwd=workspace.top, capture_output=True, text=True, timeout=120)
    return result.returncode, result.stdout, result.stderr
