"""Read side and safety checks of the state directory (contract sections 6 and 9, decision D4).

Nothing here writes except through `durable_files`. Safe reads: no link is followed, only regular files are read,
at most MAX_STATE_BYTES + 1 bytes are read, and a FIFO never blocks.
"""

import errno
import os
import stat

from sb_processing.adapters import durable_files
from sb_processing.adapters.store_errors import too_large, unsafe
from sb_processing.domain.codec import MAX_STATE_BYTES
from sb_processing.usecases.ports import StoreListing

PROCESSING_NAME = "processing"
QUARANTINE_NAME = "quarantine"
STATE_NAME = "state.json"
PREVIOUS_NAME = "state.prev.json"
LOCK_NAME = "lock"
_GROUP_OTHER_WRITE = 0o022


def effective_user_id():
    return os.geteuid()


def is_temp_name(name):
    return name.startswith(durable_files.TEMP_PREFIX) and name.endswith(durable_files.TEMP_SUFFIX)


def is_regular_file(path):
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except FileNotFoundError:
        return False


def _is_within(path, parent):
    return os.path.commonpath([path, parent]) == parent


def refuse_forbidden_roots(state_dir, forbidden_roots):
    """The real state path may neither lie inside nor contain a forbidden root (the source tree). No root is named."""
    real_state = os.path.realpath(state_dir)
    for root in forbidden_roots:
        real_root = os.path.realpath(root)
        if _is_within(real_state, real_root) or _is_within(real_root, real_state):
            raise unsafe("the state directory must not lie inside, or contain, the source tree")


def require_private_directory(path):
    """lstat: a real directory owned by the effective user and not writable by group or others, else STATE_UNSAFE."""
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode):
        raise unsafe(f"{path} is not a real directory (links and other file types are refused)")
    if info.st_uid != effective_user_id():
        raise unsafe(f"{path} is not owned by the current user")
    if info.st_mode & _GROUP_OTHER_WRITE:
        raise unsafe(f"{path} is writable by group or others")


def check_private_directory(path):
    """False when `path` is absent, True when it is a safe directory, STATE_UNSAFE otherwise."""
    try:
        require_private_directory(path)
    except FileNotFoundError:
        return False
    return True


def _is_directory_path(path):
    """True/False for a state directory (links to directories are fine); None when absent; STATE_UNSAFE for a non-directory."""
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return None
    except NotADirectoryError:
        raise unsafe("a component of the state directory path is not a directory") from None
    if not stat.S_ISDIR(info.st_mode):
        raise unsafe(f"{path} exists but is not a directory")
    return True


def locate_processing(state_dir, forbidden_roots):
    """Lock-less and creating nothing: the processing directory path, or None when it does not exist yet."""
    durable_files.require_posix()
    refuse_forbidden_roots(state_dir, forbidden_roots)
    if _is_directory_path(state_dir) is None:
        return None
    processing = os.path.join(state_dir, PROCESSING_NAME)
    return processing if check_private_directory(processing) else None


def _create_missing_directories(path, fsync):
    missing = []
    current = path
    while _is_directory_path(current) is None:
        missing.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for directory in reversed(missing):
        try:
            durable_files.make_private_directory(directory)
        except FileExistsError:
            pass  # another process was first; the check below judges what is there
        durable_files.fsync_directory(os.path.dirname(directory), fsync)
        _is_directory_path(directory)


def ensure_private_directory(path, fsync):
    """Create `path` (0700) when absent, then require it to be a safe directory."""
    try:
        durable_files.make_private_directory(path)
        durable_files.fsync_directory(os.path.dirname(path), fsync)
    except FileExistsError:
        pass
    require_private_directory(path)


def prepare_processing(state_dir, forbidden_roots, fsync):
    """For the exclusive session only: create `<state.dir>` and `processing/` private when missing."""
    durable_files.require_posix()
    refuse_forbidden_roots(state_dir, forbidden_roots)
    _create_missing_directories(state_dir, fsync)
    processing = os.path.join(state_dir, PROCESSING_NAME)
    ensure_private_directory(processing, fsync)
    return processing


def read_state_file(directory, name):
    """The exact bytes of `directory/name`, or None when it is absent; STATE_UNSAFE / STATE_TOO_LARGE otherwise."""
    path = os.path.join(directory, name)
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise unsafe(f"{path} is a link (links are refused)") from None
        raise
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise unsafe(f"{path} is not a regular file")
        return _read_within_limit(descriptor, path)
    finally:
        os.close(descriptor)


def _read_within_limit(descriptor, path):
    data = bytearray()
    while len(data) <= MAX_STATE_BYTES:
        block = os.read(descriptor, MAX_STATE_BYTES + 1 - len(data))
        if not block:
            break
        data += block
    if len(data) > MAX_STATE_BYTES:
        raise too_large(f"{path} is larger than the limit of {MAX_STATE_BYTES} bytes")
    return bytes(data)


def list_store_names(processing):
    names = sorted(os.listdir(processing))
    temporaries = tuple(name for name in names if is_temp_name(name) and is_regular_file(os.path.join(processing, name)))
    quarantine = os.path.join(processing, QUARANTINE_NAME)
    quarantined = tuple(sorted(os.listdir(quarantine))) if check_private_directory(quarantine) else ()
    return StoreListing(temporaries, quarantined)
