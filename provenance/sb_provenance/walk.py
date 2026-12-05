"""Read-only tree walk (contract 3.4) and path safety checks (contract 3.3).

The walk works on byte names so that its result does not depend on the locale: a name that is not strict UTF-8
is an odd name. Symlinks are recorded and never followed. Special files (fifo, socket, device) are not
regular files; like `find -type f` the walk ignores them. This module never writes.
"""

import errno
import hashlib
import os
import re
import stat
from dataclasses import dataclass

from . import kinds

CHUNK_SIZE = 1024 * 1024
ABSOLUTE_TARGET_LABEL = "(absolute target omitted)"
UNREADABLE_TARGET_LABEL = "(target unreadable)"
ROOT_LABEL = "(root)"
REFERENCE_NAME = re.compile(r"[A-Za-z0-9._-]+")

# Names that GNU sha256sum escapes in its output: a newline, a backslash and (coreutils 9.x) a carriage return.
_ESCAPED_BY_GNU = (b"\n", b"\\", b"\r")


class Refusal(Exception):
    """An unsafe path or input: exit 3, nothing written."""


@dataclass(frozen=True)
class FileRecord:
    path: str
    sha256: str
    size: int
    kind: str
    lines: object = None


@dataclass(frozen=True)
class SymlinkEntry:
    path: str
    target: str


@dataclass(frozen=True)
class Unreadable:
    path: str
    errno: str


@dataclass
class WalkResult:
    files: list
    symlinks: list
    odd_names: list
    unreadable: list
    excluded: dict


def errno_name(error):
    code = getattr(error, "errno", None)
    return errno.errorcode.get(code, "UNKNOWN") if code else "UNKNOWN"


def escape_bytes(raw):
    """ASCII text for a name: printable ASCII stays, a backslash and every other byte becomes \\xNN."""
    return "".join(chr(b) if 0x20 <= b < 0x7F and b != 0x5C else "\\x%02x" % b for b in raw)


def escape_name(text):
    try:
        raw = text.encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:
        raw = text.encode("utf-8", "surrogatepass")
    return escape_bytes(raw)


def open_file(path):
    """Open a regular file for reading (a seam for tests; the only place a scanned file is opened)."""
    return open(path, "rb")


def _is_odd(rel):
    if any(mark in rel for mark in _ESCAPED_BY_GNU):
        return True
    try:
        rel.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def _symlink_target(path):
    raw = os.readlink(path)
    if raw.startswith(b"/"):
        return ABSOLUTE_TARGET_LABEL
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return escape_bytes(raw)
    if "\\" in text or any(ord(c) < 0x20 or ord(c) == 0x7F for c in text):
        return escape_bytes(raw)
    return text


def _read_record(path, rel):
    analyzer = kinds.StreamAnalyzer()
    digest = hashlib.sha256()
    with open_file(path) as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
            analyzer.update(chunk)
    kind, lines = analyzer.finish()
    return FileRecord(rel.decode("utf-8"), digest.hexdigest(), analyzer.size, kind, lines)


def _list_directory(path):
    """[(name, type)] with type one of dir, symlink, file, other; raises OSError when the directory cannot be read."""
    found = []
    with os.scandir(path) as entries:
        for entry in entries:
            if entry.is_symlink():
                found.append((entry.name, "symlink"))
            elif entry.is_dir(follow_symlinks=False):
                found.append((entry.name, "dir"))
            elif entry.is_file(follow_symlinks=False):
                found.append((entry.name, "file"))
            else:
                found.append((entry.name, "other"))
    return found


def walk_tree(root):
    """Walk root (a directory path, str or bytes) and return a WalkResult sorted by the UTF-8 bytes of each path."""
    root_b = os.fsencode(root)
    files, symlinks, odd, unreadable = [], [], [], []
    excluded = {"git_dirs": 0, "pycache_dirs": 0, "bytecode_files": 0}
    stack = [(b"", False)]  # (relative directory, only counting bytecode inside a __pycache__ directory)
    while stack:
        rel_dir, counting = stack.pop()
        dir_path = os.path.join(root_b, rel_dir) if rel_dir else root_b
        try:
            entries = _list_directory(dir_path)
        except OSError as error:
            if not counting:
                unreadable.append((rel_dir or b".", errno_name(error)))
            continue
        for name, entry_type in entries:
            rel = rel_dir + b"/" + name if rel_dir else name
            if counting:
                if entry_type == "dir":
                    stack.append((rel, True))
                elif entry_type == "file" and name.endswith(b".pyc"):
                    excluded["bytecode_files"] += 1
                continue
            if entry_type == "dir":
                if name == b".git":
                    excluded["git_dirs"] += 1
                elif name == b"__pycache__":
                    excluded["pycache_dirs"] += 1
                    stack.append((rel, True))
                else:
                    stack.append((rel, False))
            elif entry_type == "symlink":
                if _is_odd(rel):
                    odd.append(rel)
                    continue
                try:
                    target = _symlink_target(os.path.join(root_b, rel))
                except OSError:
                    target = UNREADABLE_TARGET_LABEL
                symlinks.append((rel, target))
            elif entry_type == "file":
                if name.endswith(b".pyc"):
                    excluded["bytecode_files"] += 1
                elif _is_odd(rel):
                    odd.append(rel)
                else:
                    try:
                        files.append((rel, _read_record(os.path.join(root_b, rel), rel)))
                    except OSError as error:
                        unreadable.append((rel, errno_name(error)))
    files.sort(key=lambda item: item[0])
    symlinks.sort(key=lambda item: item[0])
    unreadable.sort(key=lambda item: item[0])
    return WalkResult(
        files=[record for _, record in files],
        symlinks=[SymlinkEntry(rel.decode("utf-8"), target) for rel, target in symlinks],
        odd_names=[escape_bytes(rel) for rel in sorted(odd)],
        unreadable=[Unreadable(_display(rel), name) for rel, name in unreadable],
        excluded=excluded,
    )


def _display(rel):
    try:
        return rel.decode("utf-8")
    except UnicodeDecodeError:
        return escape_bytes(rel)


# ---- path safety (contract 3.3) ----

def valid_reference_name(name):
    return REFERENCE_NAME.fullmatch(name) is not None


def paths_overlap(first, second):
    """True when the two normalised paths are equal or one lies inside the other."""
    if first == second or first == os.sep or second == os.sep:
        return True
    return first.startswith(second + os.sep) or second.startswith(first + os.sep)


def check_root(path):
    """A root must exist, be a directory and not be a symlink. Returns its real path."""
    if not isinstance(path, str) or path == "":
        raise Refusal("root path is empty")
    stripped = path.rstrip(os.sep) or os.sep
    try:
        info = os.lstat(stripped)
    except OSError as error:
        raise Refusal("root %r cannot be examined: %s" % (path, errno_name(error)))
    if stat.S_ISLNK(info.st_mode):
        raise Refusal("root %r is a symlink" % path)
    if not stat.S_ISDIR(info.st_mode):
        raise Refusal("root %r is not a directory" % path)
    return os.path.realpath(stripped)


def check_out(out, roots):
    """--out must be missing or an empty directory, and must neither lie inside nor contain an input root."""
    if not isinstance(out, str) or out == "":
        raise Refusal("--out path is empty")
    real = os.path.realpath(out)
    for root in roots:
        if real == root or real.startswith(root + os.sep) or root == os.sep:
            raise Refusal("--out %r is inside an input root" % out)
        if root.startswith(real + os.sep) or real == os.sep:
            raise Refusal("--out %r contains an input root" % out)
    if os.path.lexists(out):
        if not os.path.isdir(out):
            raise Refusal("--out %r exists and is not a directory" % out)
        try:
            names = os.listdir(out)
        except OSError as error:
            raise Refusal("--out %r cannot be listed: %s" % (out, errno_name(error)))
        if names:
            raise Refusal("--out %r exists and is not empty" % out)
    elif not os.path.isdir(os.path.dirname(real)):
        raise Refusal("the parent of --out %r is not a directory" % out)
    return real


def check_references(subject, specs):
    """Parse NAME=DIR specs. Returns [(name, real path)]; names are unique and the trees do not overlap the subject."""
    seen = set()
    parsed = []
    for spec in specs:
        name, separator, path = spec.partition("=")
        if not separator:
            raise Refusal("reference %r is not NAME=DIR" % spec)
        if not valid_reference_name(name):
            raise Refusal("reference name %r must match [A-Za-z0-9._-]+" % name)
        if name in seen:
            raise Refusal("reference name %r is used twice" % name)
        real = check_root(path)
        if paths_overlap(real, subject):
            raise Refusal("reference %r overlaps the subject tree" % name)
        seen.add(name)
        parsed.append((name, real))
    return parsed
