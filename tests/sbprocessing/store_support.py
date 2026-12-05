"""Shared helpers for the state-store adapter tests, plus the TEST-ONLY lock probe child process (not shipped).

Run as a file the module is the probe: `store_support.py try <state_dir>` or `store_support.py hold <state_dir>`.
Synthetic temporary directories only. Standard library only.
"""

import contextlib
import hashlib
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
PROCESSING_DIR = os.path.join(REPO_ROOT, "processing")
SOURCE_DIR = os.path.join(REPO_ROOT, "src")

POINTS = (
    "after_lock",
    "before_prev_replace",
    "after_prev_replace",
    "after_state_temp_written",
    "after_commit_replace",
    "after_commit_dirsync",
)
GEN1 = b'{"generation":1}\n'
GEN2 = b'{"generation":2}\n'
GEN3 = b'{"generation":3}\n'
PROBE_LOCKED = 3
PROBE_OTHER = 4
PROBE_DIED = 7


class HardCrash(BaseException):
    """Simulates a process death: a BaseException that no `except Exception` clean-up may swallow."""


def crash_at(point, exception):
    def hook(name):
        if name == point:
            raise exception

    return hook


@contextlib.contextmanager
def umask(mask):
    previous = os.umask(mask)
    try:
        yield
    finally:
        os.umask(previous)


def sha256_of(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(path):
    """Everything below `path` as {relative name: (kind, mode, size, sha256 or target)}; None when `path` is absent."""
    if not os.path.lexists(path):
        return None
    result = {}
    for directory, subdirectories, files in os.walk(path):
        for name in subdirectories + files:
            full = os.path.join(directory, name)
            info = os.lstat(full)
            if stat.S_ISLNK(info.st_mode):
                detail = os.readlink(full)
            elif stat.S_ISREG(info.st_mode):
                detail = sha256_of(read_file(full))
            else:
                detail = ""
            result[os.path.relpath(full, path)] = (stat.S_IFMT(info.st_mode), stat.S_IMODE(info.st_mode), info.st_size, detail)
    return result


def read_file(path):
    with open(path, "rb") as stream:
        return stream.read()


def write_file(path, data, mode=0o600):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        os.write(descriptor, data)
    finally:
        os.close(descriptor)
    os.chmod(path, mode)


def mode_of(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


class StoreCase(unittest.TestCase):
    """A fresh synthetic state directory (not yet created) under a private temporary root."""

    def setUp(self):
        from sb_processing.adapters.state_store import FileStateStore

        self._store_class = FileStateStore
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = os.path.realpath(holder.name)
        self.state_dir = os.path.join(self.root, "state", "second-brain")
        self.processing = os.path.join(self.state_dir, "processing")
        self.state_path = os.path.join(self.processing, "state.json")
        self.prev_path = os.path.join(self.processing, "state.prev.json")
        self.quarantine_dir = os.path.join(self.processing, "quarantine")
        self.lock_path = os.path.join(self.processing, "lock")

    def store(self, **options):
        return self._store_class(self.state_dir, **options)

    def commit(self, new, previous=None, **options):
        with self.store(**options).exclusive() as session:
            return session.commit(new, previous)

    def current_files(self):
        if not os.path.isdir(self.processing):
            return None
        return sorted(os.listdir(self.processing))

    def temp_names(self):
        return [name for name in (self.current_files() or []) if name.startswith(".state-") and name.endswith(".tmp")]

    def lock_is_taken(self):
        """True when a second, independent store instance is refused the lock right now (STATE_LOCKED)."""
        from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode

        try:
            with self.store().exclusive():
                return False
        except ProcessingError as error:
            self.assertIs(ProcessingErrorCode.STATE_LOCKED, error.code)
            return True

    def make_processing(self, mode=0o700):
        os.makedirs(self.processing)
        os.chmod(self.processing, mode)

    def assertCode(self, code_name, callable_, *args):
        from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode

        with self.assertRaises(ProcessingError) as caught:
            callable_(*args)
        self.assertIs(ProcessingErrorCode[code_name], caught.exception.code, str(caught.exception))
        return caught.exception


# ---- the probe child process -----------------------------------------------------------------------------------------

def probe_environment():
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join([PROCESSING_DIR, SOURCE_DIR])
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def run_probe(*arguments, timeout=30):
    return subprocess.run(
        [sys.executable, "-B", os.path.abspath(__file__), *arguments],
        env=probe_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def start_holder(state_dir):
    """Start a child that holds the exclusive lock; returns the Popen once it reported `held`."""
    child = subprocess.Popen(
        [sys.executable, "-B", os.path.abspath(__file__), "hold", state_dir],
        env=probe_environment(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    line = child.stdout.readline()
    if line.strip() != b"held":
        child.kill()
        child.communicate()
        raise AssertionError(f"holder did not report 'held': {line!r}")
    return child


def stop_holder(child, command):
    child.stdin.write(command + b"\n")
    child.stdin.flush()
    child.stdin.close()
    child.stdout.close()
    child.stderr.close()
    return child.wait(timeout=30)


def probe_main(arguments):
    sys.path[:0] = [PROCESSING_DIR, SOURCE_DIR]
    from sb_processing.adapters.state_store import FileStateStore
    from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode

    mode, state_dir = arguments[0], arguments[1]
    store = FileStateStore(state_dir)
    try:
        with store.exclusive():
            if mode == "try":
                print("acquired")
                return 0
            print("held", flush=True)
            if sys.stdin.readline().strip() == "die":
                os._exit(PROBE_DIED)
            return 0
    except ProcessingError as error:
        print(error.code.value)
        return PROBE_LOCKED if error.code is ProcessingErrorCode.STATE_LOCKED else PROBE_OTHER


if __name__ == "__main__":
    sys.exit(probe_main(sys.argv[1:]))
