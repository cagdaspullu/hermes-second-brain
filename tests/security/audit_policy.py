"""Judge a log of Python audit events against the read-only boundary (AD-8).

This is a regression tripwire, not proof: the audit hook cannot see SQLite's own file opens, stat and
lstat calls or ctypes use, it is process-wide, and events for dir_fd opens carry only the relative name.
The policy therefore works with what the hook does see:

- an absolute-path open may only lie under the source root, the state dir, the config file, the
  interpreter/stdlib/package-source prefixes or the documented ignore list;
- a relative-name open (the scanner opens notes and directories through dir_fd) must be the name of a
  regular file or directory that exists inside the source root;
- a write-type open or filesystem change may only touch the state dir (os.makedirs may also mkdir the
  missing parents of the configured state dir);
- socket, subprocess, exec, spawn, fork, ctypes and the network client modules must raise no event;
- sqlite3 may connect only to ':memory:' or a database under the state dir.
"""

import os
from dataclasses import dataclass

_WRITE_MODE_CHARACTERS = "wax+"
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_CHANGE_EVENTS = (
    "os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.truncate", "os.chmod", "os.chown", "os.link",
    "os.symlink", "os.utime", "os.mkfifo", "os.mknod", "tempfile.mkstemp", "tempfile.mkdtemp",
    "shutil.copyfile", "shutil.copymode", "shutil.copystat", "shutil.copytree", "shutil.move",
    "shutil.rmtree", "shutil.chown",
)
_SYMLINK_EVENT = "os.symlink"  # its first argument is the target text, not a path that is touched
_FORBIDDEN_EVENT_PREFIXES = (
    "socket.", "subprocess.", "os.exec", "os.system", "os.posix_spawn", "os.spawn", "os.fork", "pty.",
    "ctypes.", "urllib.", "http.", "ftplib.", "smtplib.", "xmlrpc.",
)
_SQLITE_CONNECT_EVENT = "sqlite3.connect"
_MEMORY_DATABASE = ":memory:"
_SQLITE_URI_PREFIX = "file:"


@dataclass(frozen=True)
class AuditContext:
    source_root: str
    state_dir: str
    config_file: str
    readable_names: frozenset  # names of regular files and directories that exist inside the source root
    allowed_prefixes: tuple  # interpreter, stdlib, site-packages and package-source directories
    ignored_paths: frozenset  # the documented ignore list (exact paths)


def _is_under(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def _as_text(value):
    if isinstance(value, bytes):
        return os.fsdecode(value)
    return value if isinstance(value, str) else None


def _absolute(path):
    return os.path.normpath(path) if os.path.isabs(path) else None


def _is_write_open(mode, flags):
    writes_by_mode = isinstance(mode, str) and any(letter in mode for letter in _WRITE_MODE_CHARACTERS)
    writes_by_flags = isinstance(flags, int) and bool(flags & _WRITE_FLAGS)
    return writes_by_mode or writes_by_flags


def _may_read(path, context):
    places = (context.source_root, context.state_dir, *context.allowed_prefixes)
    return path == context.config_file or path in context.ignored_paths or any(_is_under(path, place) for place in places)


def _open_violation(arguments, context):
    path = _as_text(arguments[0])
    if path is None:  # an integer file descriptor: nothing to judge
        return None
    writing = _is_write_open(arguments[1], arguments[2])
    absolute = _absolute(path)
    if absolute is None:
        if writing:
            return f"write-type open of the relative name {path!r}"
        return None if path in context.readable_names else f"open of the relative name {path!r}, which is not a note or directory of the source root"
    if writing:
        return None if _is_under(absolute, context.state_dir) else f"write-type open outside the state dir: {absolute}"
    return None if _may_read(absolute, context) else f"open outside every allowed place: {absolute}"


def _touched_paths(name, arguments):
    candidates = arguments[1:2] if name == _SYMLINK_EVENT else arguments[:2]
    return [text for text in map(_as_text, candidates) if text is not None]


def _change_violations(name, arguments, context):
    violations = []
    for path in _touched_paths(name, arguments):
        absolute = _absolute(path)
        if absolute is None:
            violations.append(f"{name} on the relative name {path!r}")
        elif not _may_change(name, absolute, context):
            violations.append(f"{name} outside the state dir: {absolute}")
    return violations


def _may_change(name, absolute, context):
    """Only the state dir may change; os.makedirs may also create its missing parents (mkdir only)."""
    creates_a_parent_of_the_state_dir = name == "os.mkdir" and _is_under(context.state_dir, absolute)
    return _is_under(absolute, context.state_dir) or creates_a_parent_of_the_state_dir


def _database_path(target):
    if not target.startswith(_SQLITE_URI_PREFIX):
        return target
    return target[len(_SQLITE_URI_PREFIX):].split("?", 1)[0]


def _connect_violation(arguments, context):
    target = _as_text(arguments[0])
    if target is None or target == _MEMORY_DATABASE:
        return None
    absolute = _absolute(_database_path(target))
    if absolute is not None and _is_under(absolute, context.state_dir):
        return None
    return f"sqlite3 connection outside the state dir: {target}"


def _violations_of_event(name, arguments, context):
    if name.startswith(_FORBIDDEN_EVENT_PREFIXES):
        return [f"forbidden capability event {name}"]
    if name == "open":
        message = _open_violation(arguments, context)
        return [message] if message else []
    if name in _CHANGE_EVENTS:
        return _change_violations(name, arguments, context)
    if name == _SQLITE_CONNECT_EVENT:
        message = _connect_violation(arguments, context)
        return [message] if message else []
    return []


def audit_violations(events, context):
    """One message per rule broken by the events ({'event': name, 'args': [...]}); empty when clean."""
    violations = []
    for recorded in events:
        violations += _violations_of_event(recorded["event"], recorded["args"], context)
    return violations
