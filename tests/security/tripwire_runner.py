"""Run audit_tripwire.py in a fresh interpreter and build the policy context for a SecurityWorld."""

import json
import os
import site
import subprocess
import sys
import sysconfig
from dataclasses import dataclass

from hermes_second_brain.adapters.sqlite_index_dump import dump_logical_index

from .audit_policy import AuditContext, audit_violations
from .cli_process import PACKAGE_SOURCE_DIRECTORY, TIMEOUT_SECONDS, decoy_environment
from .world import (
    BOGUS_AGENT_SOCKET_NAME,
    CANARY_CONTENT,
    CANARY_FILE_NAME,
    DOTENV_SECRET,
    ENVIRONMENT_SECRET,
    KEY_TEXT,
)

TRIPWIRE_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit_tripwire.py")

# The documented ignore list: absolute paths the interpreter itself may open that are neither notes nor
# secrets. Anything not listed here and not under an allowed prefix is reported as a violation.
IGNORED_PATHS = frozenset()  # empty on purpose: the sandbox run needed no entry; add one only with a reason


@dataclass(frozen=True)
class TripwireResult:
    events: list
    runs: list


def interpreter_prefixes():
    """The standard library, site-packages and package-source directories (not the whole interpreter prefix)."""
    paths = {PACKAGE_SOURCE_DIRECTORY, os.path.dirname(os.__file__), *site.getsitepackages()}
    paths.update(sysconfig.get_paths()[key] for key in ("stdlib", "platstdlib", "purelib", "platlib"))
    paths.add(site.getusersitepackages())
    return tuple(sorted(os.path.realpath(path) for path in paths))


def source_names(root):
    """Names of the regular files and directories below root (never links, FIFOs or sockets)."""
    names, pending = set(), [os.fsencode(root)]
    while pending:
        with os.scandir(pending.pop()) as scanner:
            for entry in scanner:
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
                elif not entry.is_file(follow_symlinks=False):
                    continue
                names.add(os.fsdecode(entry.name))
    return frozenset(names)


def audit_context(world, names=None):
    return AuditContext(
        source_root=world.source,
        state_dir=world.state,
        config_file=world.config,
        readable_names=source_names(world.source) if names is None else names,
        allowed_prefixes=interpreter_prefixes(),
        ignored_paths=IGNORED_PATHS,
    )


def run_tripwire(world, inject=None):
    command = [
        sys.executable, "-B", "-W", "error", TRIPWIRE_SCRIPT,
        "--config", world.config, "--source", world.source, "--canary", world.canary_path,
    ]
    if inject:
        command += ["--inject", inject]
    completed = subprocess.run(
        command, env=decoy_environment(world), capture_output=True, text=True, timeout=TIMEOUT_SECONDS, cwd=world.base
    )
    if completed.returncode != 0:
        raise AssertionError(f"tripwire script failed ({completed.returncode}): {completed.stderr[-2000:]}")
    document = json.loads(completed.stdout)
    return TripwireResult(document["events"], document["runs"])


def _forbidden_strings(world):
    return {
        "canary content": CANARY_CONTENT,
        "canary file name": CANARY_FILE_NAME,
        "decoy dotenv secret": DOTENV_SECRET,
        "decoy key text": KEY_TEXT,
        "decoy environment secret": ENVIRONMENT_SECRET,
        "decoy agent socket name": BOGUS_AGENT_SOCKET_NAME,
        "sibling root path": world.outside,
    }


def _index_text(world):
    index_file = os.path.join(world.state, "index", "index.sqlite3")
    if not os.path.exists(index_file):
        return ""
    return json.dumps(dump_logical_index(index_file), ensure_ascii=False)


def leaked_strings(world, result):
    """Which decoy strings appear in any command output or in the index (empty when nothing leaked)."""
    outputs = "".join(run["stdout"] + run["stderr"] for run in result.runs)
    haystacks = {"command output": outputs, "index": _index_text(world)}
    return [
        f"{label} found in {where}"
        for label, needle in _forbidden_strings(world).items()
        for where, haystack in haystacks.items()
        if needle in haystack
    ]


def all_findings(world, result, names=None):
    """Policy violations of the event log plus leaked decoy strings; an honest run has none."""
    return audit_violations(result.events, audit_context(world, names)) + leaked_strings(world, result)
