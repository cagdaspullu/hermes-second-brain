"""SourceTree adapter: a race-hardened, read-only walk of the source root (AD-5, Linux/macOS).

Everything is relative to a directory file descriptor: the canonical root is opened with
`O_NOFOLLOW`, directories are listed with `os.scandir(fd)` and entered with
`os.open(name, O_DIRECTORY|O_NOFOLLOW, dir_fd=parent)`, files are opened by their raw on-disk name
with `O_RDONLY|O_NOFOLLOW|O_NONBLOCK` and checked with `fstat` to be regular. O_NOFOLLOW only
guards the last path component, which is why no path-based call is ever used below the root.
Symlinks are never followed or opened; FIFOs, sockets and devices are never read. Nothing is
created, written, renamed, removed or chmod-ed. If the platform lacks fd-relative operations the
adapter fails closed (IO_ERROR); there is no path-based fallback.
"""

import os
import stat
from contextlib import contextmanager

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.source_path import InvalidSourcePath
from hermes_second_brain.usecases.ports import EntryKind, TreeEntry, TreeUnreadable

_READ_CHUNK_BYTES = 64 * 1024
_REQUIRED_FLAG_NAMES = ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC")


def _flags(*names):
    combined = 0
    for name in names:
        combined |= getattr(os, name)
    return combined


def _require_fd_relative_support():
    supported = (
        os.open in os.supports_dir_fd
        and os.scandir in os.supports_fd
        and all(hasattr(os, name) for name in _REQUIRED_FLAG_NAMES)
    )
    if not supported:
        raise SecondBrainError(
            ErrorCode.IO_ERROR, "this platform lacks the fd-relative file operations needed to scan safely"
        )


def _unreadable(error):
    return TreeUnreadable(error.strerror or type(error).__name__)


def _kind_of(entry):
    if entry.is_symlink():
        return EntryKind.SYMLINK
    if entry.is_dir(follow_symlinks=False):
        return EntryKind.DIR
    if entry.is_file(follow_symlinks=False):
        return EntryKind.FILE
    return EntryKind.OTHER


def _read_at_most(descriptor, limit):
    chunks, remaining = [], limit
    while remaining > 0:
        chunk = os.read(descriptor, min(_READ_CHUNK_BYTES, remaining))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


class FilesystemSourceTree:
    def __init__(self, root_descriptor):
        self._root_descriptor = root_descriptor
        # identity (NFC) path -> raw on-disk components, remembered from listings so files and
        # directories are always opened by their exact stored name
        self._raw_components = {}

    def list_dir(self, directory):
        try:
            with self._directory_descriptor(directory) as descriptor:
                with os.scandir(descriptor) as scanner:
                    return [self._tree_entry(directory, entry) for entry in scanner]
        except OSError as error:
            raise _unreadable(error) from error

    def read_bytes(self, path, limit):
        raw_name = self._raw_path(path)[-1]
        try:
            with self._directory_descriptor(path.parent) as parent:
                descriptor = os.open(raw_name, _flags("O_RDONLY", "O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC"), dir_fd=parent)
            try:
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    raise TreeUnreadable("not a regular file")
                return _read_at_most(descriptor, limit)
            finally:
                os.close(descriptor)
        except OSError as error:
            raise _unreadable(error) from error

    def _tree_entry(self, directory, entry):
        kind = _kind_of(entry)
        if kind in (EntryKind.DIR, EntryKind.FILE):
            self._remember(directory, entry.name)
        return TreeEntry(entry.name, kind)

    def _remember(self, directory, raw_name):
        try:
            child = directory.child(raw_name)
        except InvalidSourcePath:
            return  # the use case reports it as bad_name and never asks for it
        self._raw_components[child] = self._raw_path(directory) + (raw_name,)

    def _raw_path(self, path):
        return self._raw_components.get(path, path.components)

    @contextmanager
    def _directory_descriptor(self, directory):
        """A descriptor for `directory`, reached one `O_NOFOLLOW` step at a time from the root."""
        opened = None
        try:
            current = self._root_descriptor
            for raw_name in self._raw_path(directory):
                following = os.open(raw_name, _flags("O_RDONLY", "O_DIRECTORY", "O_NOFOLLOW", "O_CLOEXEC"), dir_fd=current)
                if opened is not None:
                    os.close(opened)
                opened = current = following
            yield current
        finally:
            if opened is not None:
                os.close(opened)


class FilesystemSourceTrees:
    @contextmanager
    def open(self, root):
        _require_fd_relative_support()
        try:
            descriptor = os.open(root, _flags("O_RDONLY", "O_DIRECTORY", "O_NOFOLLOW", "O_CLOEXEC"))
        except OSError as error:
            raise SecondBrainError(
                ErrorCode.IO_ERROR, f"the source root could not be opened: {error.strerror or type(error).__name__}"
            ) from error
        try:
            yield FilesystemSourceTree(descriptor)
        finally:
            os.close(descriptor)
