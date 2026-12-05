"""Shared helpers for the tests of scripts/lifecycle_gate.py (P2.4b). Standard library only.

The harness is an outer-layer script, not part of the wheel, so it is loaded by file path.
"""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = REPO_ROOT / "scripts" / "lifecycle_gate.py"
ACTIVE_VARIABLE = "SECOND_BRAIN_LG_ACTIVE"


def load_gate():
    name = "lifecycle_gate_under_test"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, SCRIPT)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


lg = load_gate()


def facts(version=(3, 12, 3), implementation="CPython", pip="24.0", fts5=True, os_name="posix", setuptools="79.0.1", wheel="0.46.3"):
    """Probe facts of a complete build toolchain by default; pass None to make a component absent."""
    return {
        "python_version": list(version), "python_implementation": implementation, "sqlite_version": "3.45.1",
        "platform": "Linux-6.8-x86_64", "system": "Linux", "machine": "x86_64", "os_name": os_name,
        "pip_version": pip, "setuptools_version": setuptools, "wheel_version": wheel, "fts5_available": fts5,
    }


GOOD_ENVIRONMENT = lg.describe_environment(facts())
OLD_ENVIRONMENT = lg.describe_environment(facts(version=(3, 11, 18)))


def result(check_id, status, reason="r"):
    return lg.CheckResult(check_id, status, reason)


def all_checks(status="pass", **overrides):
    return [result(check_id, overrides.get(check_id, status)) for check_id in lg.CHECK_IDS]


def new_dir(testcase):
    holder = tempfile.TemporaryDirectory()
    testcase.addCleanup(holder.cleanup)
    return Path(os.path.realpath(holder.name))


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class FakeRun:
    """A command runner that records every call and answers from a function of argv (no real process is started)."""

    def __init__(self, answer=None):
        self.calls = []
        self.answer = answer or (lambda argv: (0, "", ""))

    def __call__(self, argv, *, cwd, env, timeout):
        self.calls.append({"argv": list(argv), "cwd": str(cwd), "env": dict(env), "timeout": timeout})
        code, out, err = self.answer(list(argv))
        return lg.CommandResult(list(argv), code, out, err, 0.0, timed_out=code is None)


NESTED_SKIP_REASON = "nested in the LG-UNIT run of the lifecycle gate (no quote characters in this text on purpose)"


def skip_if_nested(testcase_class):
    """The real harness runs this whole suite (LG-UNIT); tests that start a real harness run skip when nested in it."""
    return unittest.skipIf(ACTIVE_VARIABLE in os.environ, NESTED_SKIP_REASON)(testcase_class)
