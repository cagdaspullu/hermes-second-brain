"""Journal and backup stores over the filesystem port, and the per-transaction bookkeeping that uses them."""

import hashlib
from dataclasses import dataclass

from sb_installer.domain.backup_record import (CURRENT_ITEM, ITEM_SIZE_LIMITS, MANIFEST_ITEM, MAX_RECORD_BYTES, SKILL_ITEM, BackupItem,
                                               BackupRecord, record_from_bytes, record_to_bytes)
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.journal import MAX_JOURNAL_BYTES, journal_from_bytes, journal_to_bytes
from sb_installer.domain.tree import DIR, FILE, SYMLINK
from sb_installer.ports import FileTooLargeError
from sb_installer.usecases.durable import PRIVATE_FILE, remove_if_present, write_durable

PRIVATE_DIR = 0o700
BACKUP_TEMP = ".backup.json.tmp"


@dataclass(frozen=True)
class BackupSource:
    """What a transaction saves before it changes anything. `skill_bytes` only for a SKILL.md the manifest owned and still matched."""

    txn: str
    operation: str
    from_id: object
    to_id: object
    manifest_bytes: object
    current_target: object
    skill_bytes: object
    skill_owned_before: bool
    skill_dir_created: bool
    bin_link_created: bool


class JournalStore:
    def __init__(self, fs, layout):
        self._fs = fs
        self._layout = layout

    def write(self, journal):
        write_durable(self._fs, self._layout.journal, journal_to_bytes(journal), self._layout.temp_journal(journal.txn))

    def read(self):
        """The journal, or None when there is none. A journal that cannot be read or fails validation is `journal_invalid`."""
        entry = self._fs.lstat(self._layout.journal)
        if entry is None:
            return None
        if entry.kind != FILE:
            raise InstallerError("journal_invalid", "journal.json is not a regular file")
        try:
            data = self._fs.read_limited(self._layout.journal, MAX_JOURNAL_BYTES, follow_symlinks=False)
        except FileTooLargeError:
            raise InstallerError("journal_invalid", "journal.json exceeds the size limit") from None
        except OSError:
            raise InstallerError("journal_invalid", "journal.json cannot be read") from None
        return journal_from_bytes(data, self._layout.root)

    def remove(self):
        remove_if_present(self._fs, self._layout.journal)
        self._fs.fsync_dir(self._layout.root)


class BackupStore:
    def __init__(self, fs, layout):
        self._fs = fs
        self._layout = layout

    def create(self, source):
        """Copy the sources into backups/<txn>/ (0700, files 0600) and write the hashed index. Raises on any failure."""
        layout, fs = self._layout, self._fs
        if fs.lstat(layout.backups) is None:
            fs.make_dir(layout.backups, PRIVATE_DIR)
        fs.make_dir(layout.backup_dir(source.txn), PRIVATE_DIR)
        items = []
        if source.manifest_bytes is not None:
            items.append(self._store_file(source.txn, MANIFEST_ITEM, source.manifest_bytes))
        if source.current_target is not None:
            items.append(BackupItem(CURRENT_ITEM, SYMLINK, target=source.current_target))
        if source.skill_bytes is not None:
            items.append(self._store_file(source.txn, SKILL_ITEM, source.skill_bytes))
        record = BackupRecord(source.txn, source.operation, source.from_id, source.to_id, source.skill_owned_before,
                              source.skill_dir_created, source.bin_link_created, tuple(items))
        temp = layout.backup_file(source.txn, BACKUP_TEMP)
        write_durable(fs, layout.backup_record(source.txn), record_to_bytes(record), temp)
        return record

    def verify(self, txn):
        """Re-read and re-hash every stored item against backup.json; any difference is `backup_invalid` (exit 3)."""
        record = self.read_record(txn)
        for item in record.items:
            if item.kind == SYMLINK:
                continue
            data = self._read_item(txn, item.name)
            if hashlib.sha256(data).hexdigest() != item.sha256 or len(data) != item.size:
                raise InstallerError("backup_invalid", f"the backup item {item.name} of {txn} differs from backup.json")
        return record

    def read_record(self, txn):
        path = self._layout.backup_record(txn)
        entry = self._fs.lstat(path)
        if entry is None or entry.kind != FILE:
            raise InstallerError("backup_invalid", f"backups/{txn}/backup.json is missing or not a regular file")
        try:
            data = self._fs.read_limited(path, MAX_RECORD_BYTES, follow_symlinks=False)
        except (FileTooLargeError, OSError):
            raise InstallerError("backup_invalid", f"backups/{txn}/backup.json cannot be read") from None
        record = record_from_bytes(data)
        if record.txn != txn:
            raise InstallerError("backup_invalid", f"backups/{txn}/backup.json names another transaction")
        return record

    def read_item(self, txn, name):
        """The stored bytes of an item, read without following links and within the item's size limit."""
        return self._read_item(txn, name)

    def remove(self, txn):
        directory = self._layout.backup_dir(txn)
        entry = self._fs.lstat(directory)
        if entry is not None and entry.kind == DIR:
            self._fs.remove_tree(directory)

    def _store_file(self, txn, name, data):
        self._fs.write_new_file(self._layout.backup_file(txn, name), data, PRIVATE_FILE)
        return BackupItem(name, FILE, sha256=hashlib.sha256(data).hexdigest(), mode="0600", size=len(data))

    def _read_item(self, txn, name):
        path = self._layout.backup_file(txn, name)
        entry = self._fs.lstat(path)
        if entry is None or entry.kind != FILE:
            raise InstallerError("backup_invalid", f"the backup item {name} of {txn} is missing or not a regular file")
        try:
            return self._fs.read_limited(path, ITEM_SIZE_LIMITS[name], follow_symlinks=False)
        except (FileTooLargeError, OSError):
            raise InstallerError("backup_invalid", f"the backup item {name} of {txn} cannot be read") from None


class Records:
    """The journal and backup of ONE transaction: what it wrote, so that an in-process abort can discard exactly that."""

    def __init__(self, fs, layout, txn):
        self._fs = fs
        self._layout = layout
        self._txn = txn
        self.journals = JournalStore(fs, layout)
        self.backups = BackupStore(fs, layout)
        self._journal = None
        self._backup_started = False

    def begin(self, journal):
        self.journals.write(journal)
        self._journal = journal

    def mark_done(self, step):
        self._journal = self._journal.with_step_done(step)
        self.journals.write(self._journal)

    def mark_deleting(self):
        self._journal = self._journal.with_deleting()
        self.journals.write(self._journal)

    def backup(self, source):
        self._backup_started = True
        return self.backups.create(source)

    def verify_backup(self):
        return self.backups.verify(self._txn)

    def discard(self):
        """Remove this transaction's backup, then its journal. Raises when either cannot be removed."""
        if self._backup_started:
            self.backups.remove(self._txn)
        if self._journal is not None:
            self.journals.remove()
