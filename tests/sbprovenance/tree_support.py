"""Synthetic trees and read-only evidence helpers for the provenance tool tests (standard library only)."""

import hashlib
import os
import shutil
import subprocess

TD_SCRIPT = (
    "find . -type f -not -path './.git/*' -not -name '*.pyc' -not -path '*/__pycache__/*' -print0 "
    "| LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum"
)


def write(base, rel, data):
    path = os.path.join(base, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def build_synthetic_tree(base):
    """A tree with names that exercise ordering, exclusions, symlinks and every file kind. Returns its root."""
    root = os.path.join(base, "tree")
    os.makedirs(root)
    write(root, "B.txt", b"upper\n")
    write(root, "a.txt", b"lower\n")
    write(root, "\u00e9.txt", "caf\u00e9 without newline".encode("utf-8"))
    write(root, "a b.txt", b"space name\n")
    write(root, "a/x.txt", b"nested\n")
    write(root, "sub/x.py", b"import os\nprint(1)\n")
    write(root, "sub/deep/__init__.py", b"")
    write(root, "sub/__pycache__/x.cpython-311.pyc", b"\x00\x01cache")
    write(root, "sub/__pycache__/notes.txt", b"not bytecode, still inside a cache directory\n")
    write(root, "__pycache__/top.cpython-311.pyc", b"\x00\x02cache")
    write(root, "stray.pyc", b"\x00stray")
    write(root, ".git/config", b"[core]\n")
    write(root, ".git/objects/ab/cdef", b"\x00object")
    write(root, "bin/data.dat", b"\x00\x01\x02")
    write(root, "bin/blob.bin", b"\xff\xfe")
    write(root, "empty.txt", b"")
    os.symlink("a.txt", os.path.join(root, "link_file"))
    os.symlink("sub", os.path.join(root, "link_dir"))
    os.symlink("nowhere/at/all", os.path.join(root, "dangling"))
    return root


def td_digest_gnu(root):
    """Recipe TD with GNU tools. Returns the hex digest, or None when a tool is missing."""
    for tool in ("find", "sort", "xargs", "sha256sum"):
        if shutil.which(tool) is None:
            return None
    done = subprocess.run(
        ["sh", "-c", TD_SCRIPT], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True
    )
    return done.stdout.decode("ascii").split()[0]


def snapshot(root):
    """Everything observable about a tree without following links: names, kinds, modes, mtimes, bytes, targets."""
    seen = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in sorted(dirnames + filenames):
            path = os.path.join(dirpath, name)
            info = os.lstat(path)
            entry = [info.st_mode, info.st_mtime_ns, info.st_size]
            if os.path.islink(path):
                entry.append(os.readlink(path))
            elif os.path.isfile(path):
                with open(path, "rb") as handle:
                    entry.append(hashlib.sha256(handle.read()).hexdigest())
            seen[os.path.relpath(path, root)] = entry
    top = os.lstat(root)
    seen["."] = [top.st_mode, top.st_mtime_ns]
    return seen


def listing(path):
    return sorted(os.listdir(path)) if os.path.isdir(path) else None
