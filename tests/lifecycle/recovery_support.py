"""Shared helpers for the P2.3 tests: readers for the journal and backups, state views and crash helpers."""

import hashlib
import json
import os
import re
import shutil
import tempfile

from sb_installer.domain.backup_record import record_from_bytes
from sb_installer.domain.journal import journal_from_bytes
from sb_installer.domain.manifest import manifest_from_bytes

from lifecycle.installer_fakes import CrashAt, Harness, SimulatedCrash, Workspace

__all__ = ["Harness", "CrashAt", "SimulatedCrash", "Workspace"]

TXN_TOKEN = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


def read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def journal_of(ws):
    return journal_from_bytes(read_bytes(os.path.join(ws.root, "journal.json")), ws.root)


def manifest_of(ws):
    return manifest_from_bytes(read_bytes(os.path.join(ws.root, "manifest.json")))


def backup_names(ws):
    path = os.path.join(ws.root, "backups")
    return sorted(os.listdir(path)) if os.path.isdir(path) else []


def backup_record_of(ws, txn):
    return record_from_bytes(read_bytes(os.path.join(ws.root, "backups", txn, "backup.json")))


def exists(ws, *parts):
    return os.path.lexists(os.path.join(ws.root, *parts))


def bin_link(ws):
    return os.path.join(ws.bin_dir, "second-brain")


def skill_file(ws):
    return os.path.join(ws.skill_dir, "second-brain", "SKILL.md")


def sentinel_view(ws):
    """Bytes, mode and mtime of every sentinel the installer must never touch."""
    view = {}
    for path in ws.sentinels:
        info = os.stat(path)
        view[path] = (read_bytes(path), info.st_mode, info.st_mtime_ns)
    return view


def crash_run(ws, point, request, policy=None):
    """Run an install until the crash point; returns the harness that crashed."""
    faults = CrashAt(point)
    harness = Harness(ws, faults=faults)
    try:
        harness.install(request)
    except SimulatedCrash:
        return harness
    raise AssertionError(f"the run never reached {point}")


def view_of(ws):
    """The install-relevant state, comparable between runs: content hash or link target per path; txn ids normalised;
    the lock file and empty skeleton directories are left out."""
    result = {}
    for base in (ws.root, ws.bin_dir, ws.skill_dir):
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            for name in dirnames + filenames:
                path = os.path.join(dirpath, name)
                key = TXN_TOKEN.sub("<txn>", path)
                if path == os.path.join(ws.root, "lock"):
                    continue
                if os.path.islink(path):
                    result[key] = ("symlink", TXN_TOKEN.sub("<txn>", os.readlink(path)))
                elif os.path.isdir(path):
                    result[key] = ("dir",)
                else:
                    data = read_bytes(path)
                    result[key] = ("file", hashlib.sha256(TXN_TOKEN.sub("<txn>", data.decode("latin-1")).encode("latin-1")).hexdigest(),
                                   os.stat(path).st_mode & 0o777)
    skeleton = {os.path.join(ws.root, name) for name in ("tmp", "versions", "backups")} | {ws.root}
    for path in sorted(skeleton, reverse=True):
        if result.get(path, ("dir",)) == ("dir",) and not any(k.startswith(path + "/") for k in result):
            result.pop(path, None)
    return result


class Stash:
    """A copy of the whole workspace (links kept as links), so a run can be repeated from exactly the same state."""

    def __init__(self, testcase, ws):
        holder = tempfile.TemporaryDirectory()
        testcase.addCleanup(holder.cleanup)
        self._ws = ws
        self._copy = os.path.join(holder.name, "copy")
        shutil.copytree(ws.top, self._copy, symlinks=True)

    def restore(self):
        shutil.rmtree(self._ws.top)
        shutil.copytree(self._copy, self._ws.top, symlinks=True)
