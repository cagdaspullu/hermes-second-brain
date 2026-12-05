"""Uninstall (D8, R10): remove exactly the manifest-listed items that still match; preserve and report everything else.

Version trees are not backed up, so an uninstall cannot be rolled back once it deleted something: the journal says `deleting`
before the first deletion, and from then on recovery always rolls forward from the backed-up manifest.
"""

from sb_installer.domain import crash_points as cp
from sb_installer.domain.environment import check_environment
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.journal import new_journal
from sb_installer.domain.layout import Layout
from sb_installer.domain.plan import REMOVE_MANIFEST
from sb_installer.domain.report import Notice, Report
from sb_installer.domain.tree import DIR
from sb_installer.usecases.guards import require_manifest_apart_from_user_data, require_plain_root_entries, require_root_apart_from_user_data
from sb_installer.usecases.inspection import read_state
from sb_installer.usecases.lockfile import acquire_lock
from sb_installer.usecases.outcome import Outcome
from sb_installer.usecases.records import BackupSource
from sb_installer.usecases.recovery import Recovery, RepairFailed
from sb_installer.usecases.removal import Removal
from sb_installer.usecases.requests import UninstallRequest  # noqa: F401  (re-exported request model)
from sb_installer.usecases.txn_base import SwitchTransaction, describe

COMMAND = "uninstall"
NOTHING_TO_DO = Notice("not_installed", "no manifest.json under the install root; nothing to do")


class UninstallTransaction(SwitchTransaction):
    what = "uninstall"

    def __init__(self, fs, faults, layout, txn_id, manifest, manifest_bytes):
        super().__init__(fs, faults, layout, txn_id, ())
        self._manifest = manifest
        self._manifest_bytes = manifest_bytes

    def run_after_lock(self):
        """Journal, backup, then delete. Before the first deletion a failure is undone; after it, recovery finishes the job."""
        try:
            self._prepare()
        except Exception as error:
            raise self._abort(error) from None
        try:
            self._delete()
        except Exception as error:
            raise InstallerError("inconsistent_state", f"the uninstall stopped after it started deleting ({describe(error)}); "
                                                      "run recover to finish it") from None

    def _prepare(self):
        manifest = self._manifest
        skill = manifest.skill
        self._records.begin(new_journal(
            self._layout.root, self._txn, "uninstall", manifest.version_id, None, bin_link=manifest.bin_link,
            skill_dir=None if skill is None else skill.dir, skill_sha256=None if skill is None else skill.sha256,
            skill_dir_created=skill is not None and skill.created_dir, bin_link_created=False, version_ids=manifest.retained_ids()))
        self._fire(cp.AFTER_JOURNAL)
        self._records.backup(BackupSource(
            txn=self._txn, operation="uninstall", from_id=manifest.version_id, to_id=None, manifest_bytes=self._manifest_bytes,
            current_target=None, skill_bytes=None, skill_owned_before=skill is not None, skill_dir_created=False, bin_link_created=False))
        self._fire(cp.AFTER_BACKUP)
        self._records.verify_backup()
        self._records.mark_deleting()

    def _delete(self):
        def after_each(action):
            """After the commit: end the journal; if that fails the backup stays (recover needs it) and the plan stops here."""
            if action.op != REMOVE_MANIFEST:
                return False
            self._best_effort(lambda: self._fire(cp.AFTER_MANIFEST), "a step after the commit failed")
            return not self._journal_ended()

        Removal(self._fs, self._layout, self._manifest, self.outcome).run(after_each=after_each)
        self._best_effort(lambda: self._fire(cp.AFTER_CLEANUP), "a step after the cleanup failed")

    def _journal_ended(self):
        try:
            self.end_journal()
        except Exception:
            self.outcome.warnings.append(Notice("cleanup_incomplete", "journal.json could not be removed; the next command finishes the uninstall"))
            return False
        return True


class UninstallUseCase:
    def __init__(self, fs, lock, host, clock, random, faults, policy):
        self._fs = fs
        self._lock = lock
        self._host = host
        self._clock = clock
        self._random = random
        self._faults = faults
        self._policy = policy
        self._recovery = Recovery(fs, lock, host, faults, policy, clock, random)

    def execute(self, request):
        try:
            settled = () if request.dry_run else self._recovery.settle(request.locations)
            found = self._inspect(request.locations)
            if found is None:
                return Report(command=COMMAND, result="unchanged", dry_run=request.dry_run, warnings=tuple(settled) + (NOTHING_TO_DO,))
            if request.dry_run:
                return Report(command=COMMAND, result="dry_run", dry_run=True, actions=found["plan"], preserved=found["preserved"])
            return self._uninstall(request, found, settled)
        except RepairFailed as stopped:
            failed = stopped.report
            return Report.from_error(COMMAND, failed.error, False, actions=failed.actions, preserved=failed.preserved)
        except InstallerError as error:
            return Report.from_error(COMMAND, error, request.dry_run)
        except Exception as error:
            failure = InstallerError("io_error", f"reading the installation state failed: {type(error).__name__}")
            return Report.from_error(COMMAND, failure, request.dry_run)

    def _inspect(self, locations):
        """Read-only: the manifest and what may be removed; None when there is no installation (nothing to do)."""
        check_environment(self._policy, self._host.facts(), for_install=False)
        entry = self._fs.lstat(locations.root)
        if entry is None:
            return None
        if entry.kind != DIR:
            raise InstallerError("root_invalid", f"the install root {locations.root} exists but is not a plain directory")
        layout = Layout(locations.root)
        require_root_apart_from_user_data(self._fs, locations)
        require_plain_root_entries(self._fs, layout)
        state = read_state(self._fs, locations.root)
        if state.manifest is None:
            return None
        require_manifest_apart_from_user_data(self._fs, locations, state.manifest)
        inspection = Removal(self._fs, layout, state.manifest, Outcome()).inspect()
        return {"manifest": state.manifest, "bytes": state.manifest_bytes, "plan": inspection.plan, "preserved": inspection.preserved}

    def _uninstall(self, request, found, settled):
        layout = Layout(request.locations.root)
        txn_id = f"{self._clock.utc_stamp()}-{self._random.hex(4)}"
        handle = acquire_lock(self._lock, self._host, layout, txn_id)
        transaction = UninstallTransaction(self._fs, self._faults, layout, txn_id, found["manifest"], found["bytes"])
        try:
            self._faults.reach(cp.AFTER_LOCK)
            fresh = self._inspect(request.locations)
            if fresh is None or fresh["bytes"] != found["bytes"]:
                raise InstallerError("state_changed", "the installation changed between the preflight and the lock; nothing was changed")
            transaction.run_after_lock()
        except InstallerError as error:
            return Report.from_error(COMMAND, error, False, actions=tuple(transaction.outcome.actions), preserved=tuple(transaction.outcome.preserved))
        finally:
            handle.release()
        outcome = transaction.outcome
        return Report(command=COMMAND, result="uninstalled", dry_run=False, actions=tuple(outcome.actions), preserved=tuple(outcome.preserved),
                      warnings=tuple(settled) + tuple(outcome.warnings))
