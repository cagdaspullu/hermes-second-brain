"""Filesystem helpers shared by adapter and CLI tests (synthetic temp trees only)."""

import contextlib
import errno
import hashlib
import os
import stat
import tempfile
import unicodedata
from unittest import mock

PERMISSION_BYPASS_REASON = "process bypasses file permission bits (root or CAP_DAC_OVERRIDE)"


def _probe_in_new_directory(prepare, attempt):
    with tempfile.TemporaryDirectory() as directory:
        target = os.path.join(directory, "probe")
        prepare(target)
        os.chmod(target, 0)
        try:
            return attempt(target)
        finally:
            os.chmod(target, 0o700)


def _make_file(path):
    open(path, "w").close()


def _can_open(path):
    try:
        open(path, "rb").close()
    except OSError:
        return False
    return True


def open_ignores_permission_bits():
    """True when open() succeeds on a mode-000 file (root or CAP_DAC_OVERRIDE)."""
    return _probe_in_new_directory(_make_file, _can_open)


def access_ignores_permission_bits():
    """True when os.access(R_OK|X_OK) still says yes for a mode-000 directory."""
    return _probe_in_new_directory(os.mkdir, lambda path: os.access(path, os.R_OK | os.X_OK))


def snapshot_tree(root):
    """Sorted (relative path, kind, sha256 or link target, mode, mtime_ns) for everything below root."""
    entries = []
    for directory, subdirectories, files in os.walk(root):
        for name in subdirectories + files:
            path = os.path.join(directory, name)
            info = os.lstat(path)
            relative = os.path.relpath(path, root)
            if os.path.islink(path):
                entries.append((relative, "link", os.readlink(path), info.st_mode, info.st_mtime_ns))
            elif os.path.isdir(path):
                entries.append((relative, "dir", None, info.st_mode, info.st_mtime_ns))
            elif not stat.S_ISREG(info.st_mode):
                entries.append((relative, "special", None, info.st_mode, info.st_mtime_ns))
            else:
                with open(path, "rb") as handle:
                    digest = hashlib.sha256(handle.read()).hexdigest()
                entries.append((relative, "file", digest, info.st_mode, info.st_mtime_ns))
    return sorted(entries)


RAW_NAME_UNSUPPORTED_ERRNOS = frozenset({errno.EILSEQ, errno.EINVAL})  # compared by symbol: EILSEQ is 84 on Linux, 92 on macOS


def create_raw_named_file(directory, raw_name, data):
    """Create directory/raw_name (bytes) holding data. Return None when created, else why it cannot exist here.

    Only a refusal of the creating open itself, with an errno in RAW_NAME_UNSUPPORTED_ERRNOS, means "this
    filesystem cannot hold such a name" (APFS: EILSEQ). Every other OSError, and any error after the file was
    created, propagates unchanged.
    """
    try:
        handle = open(os.fsencode(directory) + b"/" + raw_name, "wb")
    except OSError as error:
        if error.errno not in RAW_NAME_UNSUPPORTED_ERRNOS:
            raise
        return f"this filesystem rejects non-UTF-8 file names (errno {error.errno} {errno.errorcode[error.errno]}: {error.strerror})"
    with handle as created:
        created.write(data)
    return None


def _is_valid_utf8(raw):
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


@contextlib.contextmanager
def rejecting_raw_names(error_number=errno.EILSEQ):
    """Simulate a filesystem that refuses to open a non-UTF-8 path name with error_number; all else opens normally.

    Only the Python-level open() of this process is affected (child processes are untouched), so a test wraps
    just the building of a tree and runs the real CLI afterwards.
    """
    real_open = open

    def open_refusing_raw_names(file, *arguments, **options):
        if isinstance(file, bytes) and not _is_valid_utf8(file):
            raise OSError(error_number, os.strerror(error_number), os.fsdecode(file))
        return real_open(file, *arguments, **options)

    with mock.patch("builtins.open", open_refusing_raw_names):
        yield


def _identity_on_a_case_and_normalisation_insensitive_filesystem(relative_path):
    return tuple(unicodedata.normalize("NFC", component.casefold()) for component in relative_path.split("/"))


def case_alias_groups(relative_paths):
    """Groups of distinct spellings that name one file on a case/normalisation-insensitive filesystem (default APFS).

    Pure: nothing is created. A fixture whose paths give [] never needs two such spellings to coexist.
    Members and groups are sorted by their UTF-8 bytes.
    """
    spellings_by_identity = {}
    for spelling in set(relative_paths):
        spellings_by_identity.setdefault(_identity_on_a_case_and_normalisation_insensitive_filesystem(spelling), []).append(spelling)
    groups = [sorted(spellings, key=_utf8_bytes) for spellings in spellings_by_identity.values() if len(spellings) > 1]
    return sorted(groups, key=lambda group: _utf8_bytes(group[0]))


def _utf8_bytes(text):
    return text.encode("utf-8")
