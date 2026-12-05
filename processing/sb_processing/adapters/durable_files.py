"""The write-capable primitives of the state store, each in a small named function (contract section 7, decision D6).

Everything that creates, writes, renames, replaces, removes or syncs lives here, so a scan can allow-list these
functions by name. They raise plain OSError; the store translates it. Standard library only.
"""

import errno
import os
import stat

from sb_processing.adapters.store_errors import locked, unsafe

try:
    import fcntl
except ImportError:  # not a POSIX system: require_posix() refuses before any file is touched
    fcntl = None

PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600
TEMP_PREFIX = ".state-"
TEMP_SUFFIX = ".tmp"
TEMP_NAME_ATTEMPTS = 8
# Same set as the installer's fsync_dir: a file system that cannot sync a directory is not a failure.
UNSUPPORTED_DIRECTORY_SYNC = (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP)


def require_posix():
    if fcntl is None or not hasattr(os, "geteuid") or not hasattr(os, "O_NOFOLLOW"):
        raise unsafe("the processing state store needs a POSIX system (fcntl, O_NOFOLLOW); this system is not supported")


def platform_fsync(descriptor):
    """File sync: F_FULLFSYNC where fcntl has it (macOS; that path is NOT RUN in the sandbox), else os.fsync."""
    full_fsync = getattr(fcntl, "F_FULLFSYNC", None)
    if full_fsync is None:
        os.fsync(descriptor)
    else:
        fcntl.fcntl(descriptor, full_fsync)


def fsync_directory(path, fsync):
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        fsync(descriptor)
    except OSError as error:
        if error.errno not in UNSUPPORTED_DIRECTORY_SYNC:
            raise
    finally:
        os.close(descriptor)


def make_private_directory(path):
    os.mkdir(path, PRIVATE_DIRECTORY_MODE)
    os.chmod(path, PRIVATE_DIRECTORY_MODE)  # the umask may have removed owner bits


def acquire_lock(path):
    """Open (create 0600) the lock file without following a link and take flock(LOCK_EX|LOCK_NB); returns the descriptor."""
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        descriptor = os.open(path, flags, PRIVATE_FILE_MODE)
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.EISDIR):
            raise unsafe("the lock file is not a regular file") from None
        raise
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise unsafe("the lock file is not a regular file")
        os.fchmod(descriptor, PRIVATE_FILE_MODE)
        _flock_exclusive(descriptor)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _flock_exclusive(descriptor):
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise locked("another process holds the processing state lock; try again when it has finished") from None


def release_lock(descriptor):
    os.close(descriptor)  # closing the descriptor releases the flock; the OS does the same when the process dies


def _create_temp_file(directory):
    """A new `.state-<random>.tmp`, O_EXCL and O_NOFOLLOW, mode 0600; returns (descriptor, name)."""
    for _ in range(TEMP_NAME_ATTEMPTS):
        name = f"{TEMP_PREFIX}{os.urandom(8).hex()}{TEMP_SUFFIX}"
        try:
            descriptor = os.open(os.path.join(directory, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, PRIVATE_FILE_MODE)
        except FileExistsError:
            continue
        try:
            os.fchmod(descriptor, PRIVATE_FILE_MODE)
        except Exception:
            os.close(descriptor)
            remove_quietly(os.path.join(directory, name))
            raise
        return descriptor, name
    raise FileExistsError(errno.EEXIST, "no unused temporary file name")


def _write_all(descriptor, data):
    view = memoryview(data)
    while view:
        view = view[os.write(descriptor, view) :]


def write_temp_file(directory, data, fsync):
    """Create a temp file in `directory`, write `data`, sync it, close it; returns its name.

    An ordinary exception removes the half-written file; a BaseException (a simulated or real hard stop) leaves it."""
    descriptor, name = _create_temp_file(directory)
    try:
        try:
            _write_all(descriptor, data)
            fsync(descriptor)
        finally:
            os.close(descriptor)
    except Exception:
        remove_quietly(os.path.join(directory, name))
        raise
    return name


def replace_file(source, destination):
    os.replace(source, destination)


def rename_file(source, destination):
    os.rename(source, destination)


def remove_file(path):
    os.unlink(path)


def remove_quietly(path):
    try:
        os.unlink(path)
    except OSError:
        pass
