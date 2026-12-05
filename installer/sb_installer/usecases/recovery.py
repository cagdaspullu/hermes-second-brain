"""`recover`, and the settle step that runs first in every mutating command (R1).

take the lock -> repair the interrupted transaction named by journal.json (D6 rule) -> sweep debris -> release.
Nothing is written, not even the lock file, when there is nothing to repair.
"""

import posixpath

from sb_installer.domain import crash_points as cp
from sb_installer.domain.environment import check_environment
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import Layout, is_version_dir_name
from sb_installer.domain.manifest import manifest_from_bytes
from sb_installer.domain.plan import (ACQUIRE_LOCK, CLEANUP_STAGING, PRUNE_VERSION, REMOVE_BACKUPS, REMOVE_JOURNAL, REMOVE_LOCK, REMOVE_MANIFEST,
                                      REMOVE_ROOT, REMOVE_TEMP, REMOVE_TMP, REMOVE_VERSION)
from sb_installer.domain.recovery import ROLL_BACK, ROLL_FORWARD, UNINSTALL_ROLL_BACK, decide_recovery
from sb_installer.domain.report import Action, Notice, Preserved, Report
from sb_installer.domain.tree import DIR
from sb_installer.usecases.cleanup import prune_if_unmodified, remove_txn_dirs, retain_backups
from sb_installer.usecases.durable import remove_if_present
from sb_installer.usecases.converge import Converger
from sb_installer.usecases.debris import find_debris
from sb_installer.usecases.guards import (require_manifest_apart_from_user_data, require_plain_root_entries, require_root_apart_from_user_data,
                                          require_skill_dir_apart_from_user_data)
from sb_installer.usecases.inspection import read_manifest_state
from sb_installer.usecases.lockfile import acquire_lock
from sb_installer.usecases.outcome import Outcome
from sb_installer.usecases.records import BackupStore, JournalStore
from sb_installer.usecases.removal import Removal
from sb_installer.usecases.requests import RecoverRequest  # noqa: F401  (re-exported request model)

COMMAND = "recover"


class RepairFailed(Exception):
    """The automatic recovery step failed; its report says why (lock_busy, journal_invalid, ...)."""

    def __init__(self, report):
        super().__init__(report.error.code)
        self.report = report


class Recovery:
    def __init__(self, fs, lock, host, faults, policy, clock, random):
        self._fs = fs
        self._lock = lock
        self._host = host
        self._faults = faults
        self._policy = policy
        self._clock = clock
        self._random = random

    def execute(self, request):
        """The `recover` command."""
        return self.run(request.locations, explicit=True)

    def settle(self, locations):
        """The automatic step before a mutating command: the notices to carry, or RepairFailed when it could not finish."""
        report = self.run(locations, explicit=False)
        if report.error is not None:
            raise RepairFailed(report)
        return (settle_notice(),) if report.result == "recovered" else ()

    def run(self, locations, explicit):
        """Repair and sweep. `explicit` is the recover command (it fires the after_lock crash point); the automatic step is silent."""
        try:
            check_environment(self._policy, self._host.facts(), for_install=False)
            return self._run(locations, explicit)
        except InstallerError as error:
            return Report.from_error(COMMAND, error, False)
        except Exception as error:
            return Report.from_error(COMMAND, InstallerError("io_error", f"reading the installation state failed: {type(error).__name__}"), False)

    def _run(self, locations, explicit):
        layout = Layout(locations.root)
        entry = self._fs.lstat(locations.root)
        if entry is None:
            return Report(command=COMMAND, result="unchanged", dry_run=False)
        if entry.kind != DIR:
            raise InstallerError("root_invalid", f"the install root {locations.root} exists but is not a plain directory")
        require_root_apart_from_user_data(self._fs, locations)
        require_plain_root_entries(self._fs, layout)
        journals = JournalStore(self._fs, layout)
        journal, state = journals.read(), read_manifest_state(self._fs, locations.root)
        if state.manifest is not None:
            require_manifest_apart_from_user_data(self._fs, locations, state.manifest)
        if journal is not None:
            decide_recovery(journal, None if state.manifest is None else state.manifest.version_id)  # an invalid journal stops here, unlocked
            if journal.skill_dir is not None:
                require_skill_dir_apart_from_user_data(self._fs, locations, journal.skill_dir)
        debris = find_debris(self._fs, layout, state.manifest)
        if journal is None and debris.is_empty:
            return Report(command=COMMAND, result="unchanged", dry_run=False, preserved=_foreign(layout, debris))
        return self._repair_locked(locations, layout, journals, explicit)

    def _repair_locked(self, locations, layout, journals, explicit):
        handle = acquire_lock(self._lock, self._host, layout, f"{self._clock.utc_stamp()}-{self._random.hex(4)}")
        out = Outcome()
        try:
            if explicit:
                self._faults.reach(cp.AFTER_LOCK)
            journal, state = journals.read(), read_manifest_state(self._fs, locations.root)
            self._repair(layout, journals, journal, state, out)
            debris = self._sweep(layout, read_manifest_state(self._fs, locations.root).manifest, out)
        except InstallerError as error:
            return Report.from_error(COMMAND, error, False, actions=tuple(out.actions), preserved=tuple(out.preserved))
        except Exception as error:
            failure = InstallerError("inconsistent_state", f"recovery stopped: {type(error).__name__}; run recover again")
            return Report.from_error(COMMAND, failure, False, actions=tuple(out.actions), preserved=tuple(out.preserved))
        finally:
            handle.release()
        result = "recovered" if out.actions else "unchanged"
        known = {p.path for p in out.preserved}
        preserved = tuple(out.preserved) + tuple(p for p in _foreign(layout, debris) if p.path not in known)
        return Report(command=COMMAND, result=result, dry_run=False, actions=tuple(out.actions), preserved=preserved, warnings=tuple(out.warnings))

    # ---- the interrupted transaction --------------------------------------------------------------------------------
    def _repair(self, layout, journals, journal, state, out):
        if journal is None:
            return
        manifest = state.manifest
        decision = decide_recovery(journal, None if manifest is None else manifest.version_id)
        backups = BackupStore(self._fs, layout)
        converger = Converger(self._fs, layout, backups, out)
        if decision.action == ROLL_BACK:
            converger.roll_back(journal, manifest)
            self._discard(layout, journals, backups, journal, out)
        elif decision.action == ROLL_FORWARD:
            self._roll_forward(layout, journals, backups, converger, journal, manifest, out)
        elif decision.action == UNINSTALL_ROLL_BACK:
            self._discard(layout, journals, backups, journal, out)
        elif manifest is None:
            self._finish_committed_uninstall(layout, journals, out)
        else:
            self._finish_uninstall(layout, journals, backups, journal, out)

    def _discard(self, layout, journals, backups, journal, out):
        """Remove the transaction's staging, its backup and, last, its journal."""
        staging = layout.staging(journal.txn)
        if self._is_dir(staging):
            self._fs.remove_tree(staging)
            out.actions.append(Action(CLEANUP_STAGING, staging, "staging of the interrupted transaction"))
        if self._is_dir(layout.backup_dir(journal.txn)):
            backups.remove(journal.txn)
            out.actions.append(Action(REMOVE_BACKUPS, layout.backup_dir(journal.txn), "backup of the interrupted transaction"))
        journals.remove()
        out.actions.append(Action(REMOVE_JOURNAL, layout.journal, "the interrupted transaction is settled"))

    def _roll_forward(self, layout, journals, backups, converger, journal, manifest, out):
        previous = self._backed_up_manifest(backups, journal.txn)
        for name in self._unretained_versions(layout, manifest):
            expected = {} if previous is None else {previous.absolute(e): e for e in previous.entries_of_version(name)}
            if not expected:
                continue
            kept = prune_if_unmodified(self._fs, layout.version_dir(name), expected)
            if kept is not None:
                out.preserved.append(kept)
            else:
                out.actions.append(Action(PRUNE_VERSION, layout.version_dir(name), "older than the retained previous version"))
        converger.remove_temp_paths(journal)
        keep = journal.txn if manifest.previous_id is not None else None
        retain_backups(self._fs, layout, keep)
        self._discard_staging_only(layout, journal, out)
        journals.remove()
        out.actions.append(Action(REMOVE_JOURNAL, layout.journal, "the interrupted transaction had committed; its cleanup is finished"))

    def _discard_staging_only(self, layout, journal, out):
        staging = layout.staging(journal.txn)
        if self._is_dir(staging):
            self._fs.remove_tree(staging)
            out.actions.append(Action(CLEANUP_STAGING, staging, "staging of the interrupted transaction"))

    def _finish_uninstall(self, layout, journals, backups, journal, out):
        previous = self._backed_up_manifest(backups, journal.txn)
        if previous is None:
            raise InstallerError("inconsistent_state", "the uninstall had started deleting but the backup of its manifest is unusable; "
                                                      "nothing more was deleted; the files that are left are yours to remove")
        def after_each(action):
            if action.op != REMOVE_MANIFEST:
                return False
            journals.remove()
            out.actions.append(Action(REMOVE_JOURNAL, layout.journal, "the interrupted uninstall is finished"))
            return False

        Removal(self._fs, layout, previous, out).run(after_each=after_each, skip_ops=(ACQUIRE_LOCK,))

    def _finish_committed_uninstall(self, layout, journals, out):
        """manifest.json is gone: the commit passed and nothing is manifest-listed any more, so no backup is needed.

        Only installer-made names are removed (transaction directories, lock, the journal, the root when empty); the journal goes last
        among the data so a stopped recovery is finished by the next one.
        """
        for directory, op in ((layout.backups, REMOVE_BACKUPS), (layout.tmp, REMOVE_TMP)):
            if self._is_dir(directory):
                if remove_txn_dirs(self._fs, directory):
                    out.preserved.append(Preserved(directory, "holds entries the installer did not create; kept"))
                out.actions.append(Action(op, directory, "leftovers of the committed uninstall"))
        journals.remove()
        out.actions.append(Action(REMOVE_JOURNAL, layout.journal, "the interrupted uninstall is finished"))
        remove_if_present(self._fs, layout.lock)
        out.actions.append(Action(REMOVE_LOCK, layout.lock, "the lock file is removed while it is still held"))
        if self._fs.list_names(layout.root) == []:
            self._fs.remove_dir(layout.root)
            out.actions.append(Action(REMOVE_ROOT, layout.root, "the install root is empty"))
        else:
            out.preserved.append(Preserved(layout.root, "not empty; kept"))

    def _backed_up_manifest(self, backups, txn):
        try:
            backups.verify(txn)
            return manifest_from_bytes(backups.read_item(txn, "manifest.json"))
        except InstallerError:
            return None

    # ---- debris -------------------------------------------------------------------------------------------------------
    def _sweep(self, layout, manifest, out):
        debris = find_debris(self._fs, layout, manifest)
        for name in debris.version_dirs:
            self._remove_tree(layout.version_dir(name), REMOVE_VERSION, "built by an interrupted transaction", out)
        for name in debris.staging_dirs:
            self._remove_tree(layout.staging(name), CLEANUP_STAGING, "staging of an interrupted transaction", out)
        for name in debris.root_temps:
            self._fs.remove_file(posixpath.join(layout.root, name))
            out.actions.append(Action(REMOVE_TEMP, posixpath.join(layout.root, name), "a temporary file of an interrupted transaction"))
        for name in debris.extra_backups:
            self._remove_tree(layout.backup_dir(name), REMOVE_BACKUPS, "a backup that rollback would not use", out)
        return debris

    def _remove_tree(self, path, op, reason, out):
        self._fs.remove_tree(path)
        out.actions.append(Action(op, path, reason))

    def _unretained_versions(self, layout, manifest):
        names = self._fs.list_names(layout.versions) or []
        return [n for n in names if is_version_dir_name(n) and n not in manifest.retained_ids() and self._is_dir(layout.version_dir(n))]

    def _is_dir(self, path):
        entry = self._fs.lstat(path)
        return entry is not None and entry.kind == DIR


def _foreign(layout, debris):
    versions = tuple(Preserved(layout.version_dir(n), "not in the manifest and not a leftover of an interrupted transaction; kept")
                     for n in debris.foreign_versions)
    backups = tuple(Preserved(layout.backup_dir(n), "backup.json is missing or invalid; kept, never deleted by a sweep") for n in debris.unreadable_backups)
    return versions + backups


def settle_notice():
    return Notice("recovered_interrupted_transaction", "an interrupted transaction was repaired before this command ran")
