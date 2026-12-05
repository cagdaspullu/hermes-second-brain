"""Shared helpers for the release-bundle tests (P2.4a). Standard library only.

`load_script()` loads scripts/release_bundle.py by file path (it is an outer-layer tool, not part of the wheel).
`real_bundle()` runs ONE real sandbox build per test process (the build compiles the wheel twice, so it is slow)
and hands out the same read-only bundle directory; tests that mutate a bundle work on `copy_of_real_bundle()`.
"""

import atexit
import importlib.util
import io
import os
import shutil
import sys
import tempfile

from lifecycle.toolchain_support import require_toolchain

TESTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(TESTS_DIR)
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "release_bundle.py")
EPOCH = 1700000000

_module = None
_bundle_dir = None
_scratch_roots = []


def load_script():
    global _module
    if _module is None:
        spec = importlib.util.spec_from_file_location("release_bundle", SCRIPT_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules["release_bundle"] = module
        spec.loader.exec_module(module)
        _module = module
    return _module


def scratch_dir():
    """A fresh temporary directory outside the repository, removed when the test process exits."""
    path = tempfile.mkdtemp(prefix="rb-test-")
    _scratch_roots.append(path)
    return path


def _cleanup():
    for path in _scratch_roots:
        shutil.rmtree(path, ignore_errors=True)


atexit.register(_cleanup)


def real_bundle():
    """Directory of the one real bundle built (CPython sandbox) with the fixed test epoch."""
    global _bundle_dir
    require_toolchain()
    if _bundle_dir is None:
        out = os.path.join(scratch_dir(), "bundle")
        stdout, stderr = io.StringIO(), io.StringIO()
        status = load_script().main(["build", "--out", out, "--source-date-epoch", str(EPOCH)], stdout, stderr)
        if status != 0:
            raise RuntimeError("the real test build failed with exit status %d: %s" % (status, stderr.getvalue()))
        _bundle_dir = out
    return _bundle_dir


def copy_of_real_bundle():
    destination = os.path.join(scratch_dir(), "copy")
    shutil.copytree(real_bundle(), destination)
    return destination


def run_main(*argv):
    """Run the script's main() in-process; returns (exit status, stdout text, stderr text)."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = load_script().main(list(argv), stdout, stderr)
    return status, stdout.getvalue(), stderr.getvalue()
