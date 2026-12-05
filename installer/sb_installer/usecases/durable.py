"""The one durable writer: temp file in the same directory, fsync it, atomic replace, fsync the directory (R5).

manifest.json, journal.json and backup.json all go through here; every call is a call on the filesystem port, so a fake sees the order.
"""

import posixpath

PRIVATE_FILE = 0o600


def write_durable(fs, path, data, temp_path, mode=PRIVATE_FILE, best_effort_dir_sync=False):
    """Write `data` to `path` atomically. A failing directory sync after the replace is raised, unless `best_effort_dir_sync`
    (the manifest commit: the replace has happened, the new state stands). Returns whether the directory was synced."""
    fs.write_new_file(temp_path, data, mode)
    try:
        fs.fsync_file(temp_path)
        fs.replace(temp_path, path)
    except Exception:
        remove_if_present(fs, temp_path)
        raise
    if best_effort_dir_sync:
        try:
            fs.fsync_dir(posixpath.dirname(path))
        except Exception:
            return False
        return True
    fs.fsync_dir(posixpath.dirname(path))
    return True


def remove_if_present(fs, path):
    """Remove a file or link; absent is fine. Never follows a link and never removes a directory."""
    if fs.lstat(path) is not None:
        fs.remove_file(path)
