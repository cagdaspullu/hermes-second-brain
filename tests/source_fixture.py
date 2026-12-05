"""Synthetic source trees on a real temporary filesystem, plus a canary directory outside the root."""

import os
import sys
import tempfile
import threading
import unittest
from contextlib import contextmanager

CANARY_FILE_NAME = "CANARY-7f3a91c2-secret.md"
CANARY_TEXT = "CANARY-CONTENT-must-never-be-read-7f3a91c2\n"

_recorders = []


def _record_open(event, arguments):
    if event == "open" and _recorders and isinstance(arguments[0], (str, bytes)):
        _recorders[-1].append(os.fsdecode(arguments[0]))


sys.addaudithook(_record_open)  # audit hooks cannot be removed; recording is switched on per `recorded_opens`


@contextmanager
def recorded_opens():
    """Collect the `path` of every `open` audit event raised inside the block (with dir_fd: the relative name)."""
    names = []
    _recorders.append(names)
    try:
        yield names
    finally:
        _recorders.pop()


def run_with_deadline(function, seconds=15):
    """Run `function` in a daemon thread and fail instead of hanging if it does not return."""
    outcome = {}

    def target():
        try:
            outcome["value"] = function()
        except BaseException as error:  # re-raised in the calling thread
            outcome["error"] = error

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise AssertionError(f"call did not finish within {seconds}s (blocked on a special file?)")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


class SourceFixture(unittest.TestCase):
    """`self.root` is the source root; `self.outside` is a sibling directory holding a canary note."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = os.path.realpath(temporary.name)
        self.root = self.make_dir("root")
        self.outside = self.make_dir("outside")
        self.write(os.path.join("outside", CANARY_FILE_NAME), CANARY_TEXT)

    def path(self, relative):
        return os.path.join(self.base, relative)

    def make_dir(self, relative):
        path = self.path(relative)
        os.makedirs(path, exist_ok=True)
        return path

    def write(self, relative, content):
        """Write text (str) or bytes below the base directory; `relative` starts with root/ or outside/."""
        path = self.path(relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        mode, data = ("wb", content) if isinstance(content, bytes) else ("w", content)
        with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as handle:
            handle.write(data)
        return path

    def write_in_root(self, relative, content):
        return self.write(os.path.join("root", relative), content)

    def symlink(self, target, relative_in_root):
        link = os.path.join(self.root, relative_in_root)
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(target, link)
        return link

    def make_fifo(self, relative_in_root):
        if not hasattr(os, "mkfifo"):
            self.skipTest("os.mkfifo is not supported on this platform")
        path = os.path.join(self.root, relative_in_root)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.mkfifo(path)
        return path
