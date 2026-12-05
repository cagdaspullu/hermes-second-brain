"""What an interrupted transaction leaves behind, found by installer-made names only (R1). Read-only.

Nothing is guessed: a path is debris only if its name matches a pattern the installer itself generates and, for version
directories, only if a staging directory of an interrupted transaction names that version. Every other name is user-owned.
"""

import posixpath
import re
from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import is_root_temp_name, is_txn_dir_name, is_version_dir_name, REQUIREMENTS
from sb_installer.domain.tree import DIR, FILE, SYMLINK
from sb_installer.domain.wheel import make_version_id, parse_wheel_file_name
from sb_installer.usecases.records import BackupStore

MAX_REQUIREMENTS_BYTES = 4096
_REQUIREMENT = re.compile(r"[A-Za-z0-9_.-]+ @ file://(?P<path>\S+) --hash=sha256:(?P<sha>[0-9a-f]{64})\n?")


@dataclass(frozen=True)
class Debris:
    staging_dirs: tuple
    root_temps: tuple
    version_dirs: tuple
    extra_backups: tuple
    foreign_versions: tuple
    unreadable_backups: tuple = ()

    @property
    def is_empty(self):
        """No work to do. Foreign version directories are only reported, never removed, so they do not count."""
        return not (self.staging_dirs or self.root_temps or self.version_dirs or self.extra_backups)


def find_debris(fs, layout, manifest):
    staging = _plain_dirs(fs, layout.tmp, is_txn_dir_name)
    retained = set() if manifest is None else set(manifest.retained_ids())
    linked = {i for i in (_staged_version_id(fs, layout, name) for name in staging) if i is not None}
    unretained = [n for n in _plain_dirs(fs, layout.versions, is_version_dir_name) if n not in retained]
    return Debris(
        staging_dirs=tuple(staging), root_temps=_root_temps(fs, layout),
        version_dirs=tuple(n for n in unretained if n in linked), extra_backups=tuple(_extra_backups(fs, layout, manifest)),
        foreign_versions=tuple(n for n in unretained if n not in linked), unreadable_backups=tuple(_unreadable_backups(fs, layout)))


def _plain_dirs(fs, directory, accepts):
    base = fs.lstat(directory)
    if base is None or base.kind != DIR:
        return []
    return [n for n in fs.list_names(directory) or [] if accepts(n) and _is_dir(fs, posixpath.join(directory, n))]


def _is_dir(fs, path):
    entry = fs.lstat(path)
    return entry is not None and entry.kind == DIR


def _root_temps(fs, layout):
    names = []
    for name in fs.list_names(layout.root) or []:
        entry = fs.lstat(posixpath.join(layout.root, name))
        if is_root_temp_name(name) and entry is not None and entry.kind in (FILE, SYMLINK):
            names.append(name)
    return tuple(names)


def _staged_version_id(fs, layout, txn):
    """The version id the staging directory of `txn` was building (from its requirements.txt), or None."""
    path = posixpath.join(layout.staging(txn), REQUIREMENTS)
    entry = fs.lstat(path)
    if entry is None or entry.kind != FILE:
        return None
    try:
        text = fs.read_limited(path, MAX_REQUIREMENTS_BYTES, follow_symlinks=False).decode("utf-8")
        match = _REQUIREMENT.fullmatch(text)
        name = parse_wheel_file_name(posixpath.basename(match.group("path")))
        return make_version_id(name.version, match.group("sha"))
    except (OSError, UnicodeDecodeError, AttributeError, InstallerError):
        return None


def _extra_backups(fs, layout, manifest):
    """Readable backup directories other than the one rollback would use (kept: to_id and from_id match the manifest).

    A backup directory that HAS a backup.json which cannot be read or validated is not swept as `extra`: it is reported
    (`_unreadable_backups`) and kept, because a tampered record is evidence, not debris. A directory without any backup.json is an
    unfinished backup (the record is written last) and is swept.
    """
    keep = set()
    store = BackupStore(fs, layout)
    candidates = _plain_dirs(fs, layout.backups, is_txn_dir_name)
    extra = []
    for name in candidates:
        record = _record_or_none(store, name)
        keeps = manifest is not None and manifest.previous_id is not None and record is not None and \
            (record.to_id, record.from_id) == (manifest.version_id, manifest.previous_id)
        if not keeps and (record is not None or fs.lstat(layout.backup_record(name)) is None):
            extra.append(name)
    return extra


def _unreadable_backups(fs, layout):
    store = BackupStore(fs, layout)
    return [n for n in _plain_dirs(fs, layout.backups, is_txn_dir_name)
            if _record_or_none(store, n) is None and fs.lstat(layout.backup_record(n)) is not None]


def _record_or_none(store, name):
    try:
        return store.read_record(name)
    except InstallerError:
        return None
