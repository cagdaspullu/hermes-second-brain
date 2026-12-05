"""An exact, non-following picture of a directory tree (types, SHA-256, modes, mtimes, inodes)."""

import hashlib
import os
import stat


def _file_digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _describe(path, relative):
    """One snapshot row; never follows a symlink and never opens anything but regular files."""
    info = os.lstat(path)
    mode = info.st_mode
    if stat.S_ISLNK(mode):
        kind, content = "symlink", os.readlink(path)
    elif stat.S_ISDIR(mode):
        kind, content = "dir", None
    elif stat.S_ISREG(mode):
        kind, content = "file", _file_digest(path)
    else:
        kind, content = "special", None
    return (relative, kind, content, stat.S_IMODE(mode), info.st_mtime_ns, info.st_ino, info.st_nlink)


def exact_snapshot(root):
    """Sorted rows for `root` itself and everything below it, byte names as the OS stores them."""
    rows = [_describe(root, ".")]
    pending = [""]
    while pending:
        relative_directory = pending.pop()
        directory = os.path.join(root, relative_directory)
        with os.scandir(directory) as scanner:
            for entry in scanner:
                relative = os.path.join(relative_directory, entry.name)
                rows.append(_describe(entry.path, relative))
                if entry.is_dir(follow_symlinks=False):
                    pending.append(relative)
    return sorted(rows, key=lambda row: os.fsencode(row[0]))
