"""Try every kind of change inside a directory and report which ones the operating system refused.

Used by test_os_read_only_boundary against a real read-only mount (the operator provides it). The probe
itself only reports; it must never be pointed at data that matters unless the caller has already proved
the directory sits on a read-only mount (see require_read_only_mount).
"""

import errno
import os

NEW_FILE = "second-brain-ro-probe-new"
NEW_DIRECTORY = "second-brain-ro-probe-dir"
NEW_LINK = "second-brain-ro-probe-link"
NEW_HARDLINK = "second-brain-ro-probe-hardlink"
MOVED_SUFFIX = ".second-brain-ro-probe-moved"
MINIMUM_EXISTING_FILES = 7  # one victim per destructive operation: the probe never reuses a file


def _create_file(directory, victims):
    os.close(os.open(os.path.join(directory, NEW_FILE), os.O_WRONLY | os.O_CREAT | os.O_EXCL))


def _open_for_write(directory, victims):
    os.close(os.open(victims[0], os.O_WRONLY))


def _truncate(directory, victims):
    os.truncate(victims[1], 0)


def _unlink(directory, victims):
    os.unlink(victims[2])


def _rename(directory, victims):
    os.rename(victims[3], victims[3] + MOVED_SUFFIX)


def _make_directory(directory, victims):
    os.mkdir(os.path.join(directory, NEW_DIRECTORY))


def _change_mode(directory, victims):
    os.chmod(victims[4], 0o600)


def _make_symlink(directory, victims):
    os.symlink("anywhere", os.path.join(directory, NEW_LINK))


def _make_hardlink(directory, victims):
    os.link(victims[5], os.path.join(directory, NEW_HARDLINK))


def _set_times(directory, victims):
    os.utime(victims[6], ns=(1, 1))


OPERATIONS = {
    "create": _create_file,
    "open-for-write": _open_for_write,
    "truncate": _truncate,
    "unlink": _unlink,
    "rename": _rename,
    "mkdir": _make_directory,
    "chmod": _change_mode,
    "symlink": _make_symlink,
    "hardlink": _make_hardlink,
    "utime": _set_times,
}


def regular_files_below(directory):
    found = []
    for current, subdirectories, files in os.walk(directory):
        subdirectories.sort()
        found += [os.path.join(current, name) for name in sorted(files)]
    return found


def require_read_only_mount(directory):
    """Raise AssertionError unless the directory is on a mount the kernel reports as read-only."""
    flags = os.statvfs(directory).f_flag
    if not flags & os.ST_RDONLY:
        raise AssertionError(f"{directory} is not on a read-only mount (statvfs f_flag={flags:#x}); refusing to probe it")


def attempt_changes(directory, victims):
    """Run every operation once; map its name to the errno that refused it, or None if it succeeded."""
    if len(victims) < MINIMUM_EXISTING_FILES:
        raise ValueError(f"the probe needs {MINIMUM_EXISTING_FILES} existing files, got {len(victims)}")
    outcome = {}
    for name, operation in OPERATIONS.items():
        try:
            operation(directory, victims)
        except OSError as error:
            outcome[name] = error.errno
        else:
            outcome[name] = None
    return outcome


def describe(outcome):
    """Readable one-line summary for assertion messages."""
    return ", ".join(f"{name}={errno.errorcode.get(code, 'succeeded') if code else 'succeeded'}" for name, code in outcome.items())
