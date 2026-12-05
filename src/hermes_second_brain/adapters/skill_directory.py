"""Skill directory adapter: the only module of the program that writes outside the state directory.

It implements the directory port and the protected-locations port of the skill installer use case. The paths it can
ever touch are exactly four: the skill DIR (lstat and realpath only), `<DIR>/second-brain`, the target
`<DIR>/second-brain/SKILL.md`, and one temp file `<DIR>/second-brain/.SKILL.md.tmp.<pid>.<8 hex>`. It never lists a
directory: there is no listing, walking or globbing call in this module, and a test proves it.

Write protocol (the use case orders the calls): mkdir `<DIR>/second-brain` (mode 0o755, only when absent), create the
temp file exclusively (O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW, mode 0o644), write all bytes, fsync, hard-link the temp file
to the target (the link never replaces an existing target), unlink the temp file, fsync the directory. The umask applies
to both modes. The adapter removes only a temp file it created itself.

Same-user threat model, as in the installer: a hostile concurrent process of the same user is out of scope.
"""

import errno
import os
import stat
import sys

from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.usecases.install_skill import SkillPortError, TargetRead

APP_DIR = "second-brain"
DIRECTORY_MODE = 0o755
TEMP_FILE_MODE = 0o644
_READ_FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
_LINK_OR_NODE_REFUSED = (errno.ELOOP, errno.EMLINK, errno.ENXIO)  # a link (never followed) or a node that cannot be opened for reading
_UNSUPPORTED_FSYNC = (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP)
_ABSENT = (errno.ENOENT, errno.ENOTDIR)
_XDG_LOCATIONS = (
    (rules.LABEL_INSTALL_ROOT, "XDG_DATA_HOME", ".local/share"),
    (rules.LABEL_CONFIG_DIR, "XDG_CONFIG_HOME", ".config"),
    (rules.LABEL_STATE_DIR, "XDG_STATE_HOME", ".local/state"),
)
NOT_CREATED_HERE_MESSAGE = "refusing to remove a path this adapter did not create"
NO_PROGRESS_MESSAGE = "a write made no progress"


def _read_at_most(descriptor, limit):
    chunks, total = [], 0
    while total < limit:
        block = os.read(descriptor, limit - total)
        if not block:
            break
        chunks.append(block)
        total += len(block)
    return b"".join(chunks)


def _write_all(descriptor, data):
    view = memoryview(data)
    while view:
        written = os.write(descriptor, view)
        if written <= 0:
            raise OSError(errno.EIO, NO_PROGRESS_MESSAGE)
        view = view[written:]


def _kind_of(info):
    mode = info.st_mode
    if stat.S_ISLNK(mode):
        return rules.KIND_SYMLINK
    if stat.S_ISDIR(mode):
        return rules.KIND_DIR
    if stat.S_ISREG(mode):
        return rules.KIND_FILE
    return rules.KIND_OTHER


class FilesystemSkillDirectory:
    """`fsync`, `link`, `getpid` and `random_bytes` can be injected by tests; the defaults are the real ones."""

    def __init__(self, fsync=None, link=None, getpid=None, random_bytes=None):
        self._fsync = os.fsync if fsync is None else fsync
        self._link = os.link if link is None else link
        self._getpid = os.getpid if getpid is None else getpid
        self._random_bytes = os.urandom if random_bytes is None else random_bytes
        self._owned_temps = set()

    # ---- facts (no write) -------------------------------------------------------------------------------------------
    def lstat_kind(self, path):
        try:
            return _kind_of(os.lstat(path))
        except OSError as error:
            if error.errno in _ABSENT:
                return rules.KIND_ABSENT
            raise

    def realpath(self, path):
        return os.path.realpath(path)

    def read_target(self, path, max_bytes):
        """Bounded read without following links and without blocking (a FIFO is reported as `other`, never waited for)."""
        try:
            descriptor = os.open(path, _READ_FLAGS)
        except FileNotFoundError:
            return TargetRead(rules.TARGET_ABSENT, None)
        except OSError as error:
            if error.errno in _LINK_OR_NODE_REFUSED:
                return TargetRead(rules.TARGET_OTHER, None)
            raise
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                return TargetRead(rules.TARGET_OTHER, None)
            data = _read_at_most(descriptor, max_bytes + 1)
        finally:
            os.close(descriptor)
        if len(data) > max_bytes:
            return TargetRead(rules.TARGET_OTHER, None)
        return TargetRead(rules.TARGET_REGULAR, data)

    def new_temp_identity(self):
        return self._getpid(), self._random_bytes(4).hex()

    # ---- writes (only the paths of the module docstring) -------------------------------------------------------------
    def make_dir(self, path):
        os.mkdir(path, DIRECTORY_MODE)

    def create_temp(self, path, data):
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, TEMP_FILE_MODE)
        self._owned_temps.add(path)
        try:
            _write_all(descriptor, data)
            self._fsync(descriptor)
        finally:
            os.close(descriptor)

    def link_no_clobber(self, temp_path, target_path):
        try:
            self._link(temp_path, target_path)
        except FileExistsError:
            return False
        return True

    def remove_file(self, path):
        if path not in self._owned_temps:
            raise SkillPortError(NOT_CREATED_HERE_MESSAGE)
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass  # absent is not an error; the name stays known so a repeated removal is also fine

    def remove_empty_dir(self, path):
        os.rmdir(path)

    def fsync_dir(self, path):
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            self._fsync(descriptor)
        except OSError as error:
            if error.errno not in _UNSUPPORTED_FSYNC:
                raise
        finally:
            os.close(descriptor)


def _is_usable_absolute_text(value):
    return isinstance(value, str) and value != "" and "\x00" not in value and value.startswith("/")


class XdgProtectedLocations:
    """Where the skill must never go: the program's own XDG directories and the Python environment it runs from.

    Reads only the environment mapping it is given (HOME and the three XDG variables) and never prints a value. The
    XDG rule is the installer's: an unset, empty or relative variable is ignored, `~` is never expanded, and a location
    that cannot be derived (no known home) is left out. `python_prefix` defaults to `sys.prefix`; `realpath` is injectable.
    """

    def __init__(self, environment, python_prefix=None, realpath=None):
        self._environment = environment
        self._python_prefix = python_prefix
        self._realpath = os.path.realpath if realpath is None else realpath

    def protected_locations(self):
        candidates = [(label, path) for label, path in self._xdg_candidates() if path is not None]
        prefix = self._prefix()
        if _is_usable_absolute_text(prefix):
            candidates.append((rules.LABEL_PYTHON_ENVIRONMENT, prefix))
        return [resolved for resolved in (self._resolved(label, path) for label, path in candidates) if resolved is not None]

    def _xdg_candidates(self):
        home = self._environment.get("HOME")
        for label, variable, home_relative in _XDG_LOCATIONS:
            base = self._environment.get(variable)
            if not _is_usable_absolute_text(base):
                base = os.path.join(home, home_relative) if _is_usable_absolute_text(home) else None
            yield label, None if base is None else os.path.join(base, APP_DIR)

    def _prefix(self):
        return sys.prefix if self._python_prefix is None else self._python_prefix

    def _resolved(self, label, path):
        try:
            return label, self._realpath(path)
        except (OSError, ValueError):
            return None
