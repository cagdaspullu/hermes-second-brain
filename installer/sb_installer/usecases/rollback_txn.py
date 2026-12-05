"""The rollback transaction (D7): skill file, bin link, `current`, manifest commit, then cleanup; journaled and backed up like an upgrade."""

import posixpath

from sb_installer.domain import crash_points as cp
from sb_installer.domain.journal import new_journal
from sb_installer.domain.manifest import manifest_to_bytes
from sb_installer.domain.plan import PRUNE_VERSION, REMOVE_BIN, REMOVE_DIR, REMOVE_SKILL, RESTORE_SKILL
from sb_installer.domain.rollback import build_rollback_manifest
from sb_installer.domain.tree import FILE
from sb_installer.usecases.cleanup import prune_if_unmodified, retain_backups
from sb_installer.usecases.records import BackupSource
from sb_installer.usecases.txn_base import MAX_SKILL_BYTES, PUBLIC_DIR, PUBLIC_FILE, SwitchTransaction


class RollbackTransaction(SwitchTransaction):
    what = "rollback"

    def __init__(self, fs, faults, layout, txn_id, assessment):
        super().__init__(fs, faults, layout, txn_id, assessment.plan)
        self._a = assessment

    def run_after_lock(self):
        """Raises InstallerError on any failure; the caller holds the lock."""
        try:
            self._guarded_steps()
        except Exception as error:
            raise self._abort(error) from None
        self._finish()

    def _guarded_steps(self):
        self.begin_journal()
        self._fire(cp.AFTER_JOURNAL)
        self.take_backup()
        self._fire(cp.AFTER_BACKUP)
        self._records.verify_backup()
        self.change_skill()
        self._records.mark_done("write_skill")
        self._fire(cp.AFTER_SKILL)
        self.remove_bin()
        self._records.mark_done("link_bin")
        self._fire(cp.AFTER_BIN)
        self._swap_current(self._a.previous.version_id, self._a.manifest.version_id)
        self._records.mark_done("swap_current")
        self._fire(cp.AFTER_CURRENT)
        self._commit(manifest_to_bytes(build_rollback_manifest(self._a.previous)))

    def _finish(self):
        steps = [(lambda: self._records.mark_done("write_manifest"), "the journal could not be updated after the commit"),
                 (lambda: self._fire(cp.AFTER_MANIFEST), "a step after the commit failed")]
        steps += [(lambda a=action: self.prune_version(a), f"{action.path} could not be pruned") for action in self._planned(PRUNE_VERSION)]
        steps += [(lambda: retain_backups(self._fs, self._layout, None), "the backups could not be removed"),
                  (self.end_journal, "journal.json could not be removed"),
                  (lambda: self._fire(cp.AFTER_CLEANUP), "a step after the cleanup failed")]
        self._cleanup_in_order(steps)

    # ---- steps ----------------------------------------------------------------------------------------------------------
    def begin_journal(self):
        a, skill = self._a, self._a.skill
        self._records.begin(new_journal(
            self._layout.root, self._txn, "rollback", a.manifest.version_id, a.previous.version_id, bin_link=a.remove_bin,
            skill_dir=None if skill is None else skill.dir, skill_sha256=None, skill_dir_created=False, bin_link_created=False, version_ids=()))

    def take_backup(self):
        a = self._a
        current = self._fs.lstat(self._layout.current)
        self._records.backup(BackupSource(
            txn=self._txn, operation="rollback", from_id=a.manifest.version_id, to_id=a.previous.version_id, manifest_bytes=a.manifest_bytes,
            current_target=current.target, skill_bytes=self._current_skill_bytes(), skill_owned_before=a.manifest.skill is not None,
            skill_dir_created=False, bin_link_created=False))

    def change_skill(self):
        skill = self._a.skill
        if skill is None:
            return
        current = self._read(skill.file_path)
        if skill.action == RESTORE_SKILL:
            temp = posixpath.join(skill.subdir, f".SKILL.md.tmp.{self._txn}")
            self._fs.write_new_file(temp, skill.restore_bytes, PUBLIC_FILE)
            self._undo.append(lambda: self._remove_if_present(temp))
            self._fs.replace(temp, skill.file_path)
        else:
            self._fs.remove_file(skill.file_path)
        self._undo.append(lambda: self._restore_file(skill.file_path, current))
        self._record_ops(skill.action)
        if skill.action == REMOVE_SKILL and skill.remove_dir:
            self._fs.remove_dir(skill.subdir)
            self._undo.append(lambda: self._fs.make_dir(skill.subdir, PUBLIC_DIR))
            self._record_ops(REMOVE_DIR)

    def remove_bin(self):
        path = self._a.remove_bin
        if path is None:
            return
        entry_script = self._layout.entry_script()
        self._remove_link_if(path, entry_script)
        self._undo.append(lambda: self._restore_link(path, entry_script))
        self._record_ops(REMOVE_BIN)

    def prune_version(self, action):
        manifest = self._a.manifest
        expected = {manifest.absolute(e): e for e in manifest.entries_of_version(posixpath.basename(action.path))}
        kept = prune_if_unmodified(self._fs, action.path, expected)
        if kept is not None:
            self.outcome.preserved.append(kept)
            return
        self._record(action)

    # ---- helpers ----------------------------------------------------------------------------------------------------------
    def _restore_link(self, path, target):
        if self._fs.lstat(path) is None:
            self._fs.symlink(target, path)

    def _current_skill_bytes(self):
        skill = self._a.skill
        return None if skill is None else self._read(skill.file_path)

    def _read(self, path):
        found = self._fs.lstat(path)
        if found is None or found.kind != FILE:
            return None
        return self._fs.read_limited(path, MAX_SKILL_BYTES, follow_symlinks=False)
