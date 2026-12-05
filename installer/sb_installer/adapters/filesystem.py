"""Real filesystem adapter. The only module of the installer that mutates files (besides the lock)."""

import errno
import hashlib
import os
import shutil
import stat

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.tree import DIR, FILE, OTHER, SYMLINK, TreeEntry
from sb_installer.ports import FileTooLargeError

DERIVED_DIR_NAME = "__pycache__"
_BLOCK = 1 << 16
_UNSUPPORTED_FSYNC = (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP)


class RealFileSystem:
    def __init__(self, fsync=None):
        self._fsync = _platform_fsync if fsync is None else fsync

    # ---- reads -------------------------------------------------------------------------------------------
    def lstat(self, path):
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            return None
        return self._entry(path, info)

    def hash_file(self, path, follow_symlinks=False):
        flags = os.O_RDONLY | os.O_NONBLOCK | (0 if follow_symlinks else os.O_NOFOLLOW)
        fd = os.open(path, flags)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL, "not a regular file")
            digest = hashlib.sha256()
            for block in iter(lambda: os.read(fd, _BLOCK), b""):
                digest.update(block)
            return digest.hexdigest()
        finally:
            os.close(fd)

    def read_limited(self, path, limit, follow_symlinks=True):
        flags = os.O_RDONLY | os.O_NONBLOCK | (0 if follow_symlinks else os.O_NOFOLLOW)
        fd = os.open(path, flags)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL, "not a regular file")
            data = os.read(fd, limit + 1)
            while len(data) <= limit:
                block = os.read(fd, limit + 1 - len(data))
                if not block:
                    break
                data += block
            if len(data) > limit:
                raise FileTooLargeError(path)
            return data
        finally:
            os.close(fd)

    def observe_tree(self, path):
        entries = []
        self._walk(path, entries)
        return entries

    def list_names(self, path):
        try:
            return sorted(os.listdir(path))
        except (FileNotFoundError, NotADirectoryError):
            return None

    def is_dir(self, path):
        return os.path.isdir(path)

    def resolves(self, path):
        return os.path.exists(path)

    def realpath(self, path):
        return os.path.realpath(path)

    # ---- writes ------------------------------------------------------------------------------------------
    def make_dir(self, path, mode):
        os.mkdir(path, mode)
        os.chmod(path, mode)

    def write_new_file(self, path, data, mode):
        fd = self._open_new(path, mode)
        try:
            _write_all(fd, data)
        finally:
            os.close(fd)

    def copy_file(self, source, destination, mode):
        reader = os.open(source, os.O_RDONLY)
        try:
            writer = self._open_new(destination, mode)
            try:
                for block in iter(lambda: os.read(reader, _BLOCK), b""):
                    _write_all(writer, block)
            finally:
                os.close(writer)
        finally:
            os.close(reader)

    def symlink(self, target, path):
        os.symlink(target, path)

    def replace(self, source, destination):
        os.replace(source, destination)

    def remove_file(self, path):
        os.unlink(path)

    def remove_dir(self, path):
        os.rmdir(path)

    def remove_tree(self, path):
        entry = self.lstat(path)
        if entry is None:
            return
        if entry.kind != DIR:
            raise InstallerError("path_invalid", f"refusing to remove a tree at a path that is not a plain directory: {path}")
        shutil.rmtree(path)

    def fsync_file(self, path):
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            self._fsync(fd)
        finally:
            os.close(fd)

    def fsync_dir(self, path):
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            self._fsync(fd)
        except OSError as error:
            if error.errno not in _UNSUPPORTED_FSYNC:
                raise
        finally:
            os.close(fd)

    # ---- helpers -----------------------------------------------------------------------------------------
    def _open_new(self, path, mode):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
        os.fchmod(fd, mode)
        return fd

    def _walk(self, path, entries):
        info = os.lstat(path)
        entry = self._entry(path, info, hash_content=True)
        entries.append(entry)
        if entry.kind != DIR:
            return
        for child in sorted(os.listdir(path)):
            child_path = os.path.join(path, child)
            if child == DERIVED_DIR_NAME and stat.S_ISDIR(os.lstat(child_path).st_mode):
                continue
            self._walk(child_path, entries)

    def _entry(self, path, info, hash_content=False):
        mode = format(stat.S_IMODE(info.st_mode), "04o")
        if stat.S_ISLNK(info.st_mode):
            return TreeEntry(path, SYMLINK, None, None, os.readlink(path))
        if stat.S_ISDIR(info.st_mode):
            return TreeEntry(path, DIR, mode)
        if stat.S_ISREG(info.st_mode):
            return TreeEntry(path, FILE, mode, self.hash_file(path) if hash_content else None)
        return TreeEntry(path, OTHER, mode)


def _write_all(fd, data):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def _platform_fsync(fd):
    try:
        import fcntl
    except ImportError:
        os.fsync(fd)
        return
    full_fsync = getattr(fcntl, "F_FULLFSYNC", None)
    if full_fsync is None:
        os.fsync(fd)
    else:
        fcntl.fcntl(fd, full_fsync)
