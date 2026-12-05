"""Rollback (D7, R8): go back to the retained previous version. Preflight is read-only; the change is one locked transaction."""

import hashlib
import posixpath
from dataclasses import dataclass

from sb_installer.domain import crash_points as cp
from sb_installer.domain.backup_record import SKILL_ITEM, MANIFEST_ITEM
from sb_installer.domain.environment import check_environment
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import SKILL_FILE, SKILL_SUBDIR, Layout, is_txn_dir_name
from sb_installer.domain.manifest import manifest_from_bytes
from sb_installer.domain.plan import REMOVE_SKILL, RESTORE_SKILL
from sb_installer.domain.report import Report
from sb_installer.domain.rollback import build_rollback_plan, retained_version_agrees
from sb_installer.domain.tree import DIR
from sb_installer.usecases.guards import require_manifest_apart_from_user_data, require_plain_root_entries, require_root_apart_from_user_data
from sb_installer.usecases.inspection import drift_of, read_state
from sb_installer.usecases.lockfile import acquire_lock
from sb_installer.usecases.records import BackupStore
from sb_installer.usecases.recovery import RepairFailed, Recovery
from sb_installer.usecases.requests import RollbackRequest  # noqa: F401  (re-exported request model)
from sb_installer.usecases.rollback_txn import RollbackTransaction

COMMAND = "rollback"


@dataclass(frozen=True)
class SkillChange:
    """How the rollback changes the SKILL.md: put back `restore_bytes`, or remove the file (and its directory if `remove_dir`)."""

    action: str
    dir: str
    subdir: str
    file_path: str
    restore_bytes: object
    remove_dir: bool


@dataclass(frozen=True)
class RollbackAssessment:
    manifest: object
    manifest_bytes: bytes
    previous: object
    target_txn: str
    skill: object
    remove_bin: object
    plan: tuple

    @property
    def fingerprint(self):
        return (self.manifest_bytes, self.target_txn)


class RollbackPreflight:
    def __init__(self, fs, host, policy):
        self._fs = fs
        self._host = host
        self._policy = policy

    def assess(self, locations):
        check_environment(self._policy, self._host.facts(), for_install=False)
        layout = Layout(locations.root)
        state = read_state(self._fs, locations.root)
        if state.manifest is None or state.manifest.previous_id is None:
            raise InstallerError("no_rollback_target", "there is no retained previous version to roll back to")
        require_root_apart_from_user_data(self._fs, locations)
        require_plain_root_entries(self._fs, layout)
        manifest = state.manifest
        require_manifest_apart_from_user_data(self._fs, locations, manifest)
        findings = drift_of(self._fs, manifest)
        if findings:
            raise InstallerError("drift_present", f"{len(findings)} managed path(s) differ from the manifest (first: {findings[0].kind} "
                                                  f"{findings[0].path}); read `status`; nothing was changed")
        store = BackupStore(self._fs, layout)
        txn = self._find_target(store, layout, manifest)
        record = store.verify(txn)
        previous = self._previous_manifest(store, txn, manifest)
        skill = self._skill_change(manifest, previous, record, store, txn)
        remove_bin = self._bin_to_remove(manifest, previous)
        plan = build_rollback_plan(
            layout.root, manifest.version_id, previous.version_id, None if skill is None else skill.file_path,
            None if skill is None else skill.action, skill.subdir if skill is not None and skill.remove_dir else None, remove_bin)
        return RollbackAssessment(manifest, state.manifest_bytes, previous, txn, skill, remove_bin, plan)

    def _find_target(self, store, layout, manifest):
        matches = []
        for name in self._fs.list_names(layout.backups) or []:
            entry = self._fs.lstat(layout.backup_dir(name))
            if not is_txn_dir_name(name) or entry is None or entry.kind != DIR:
                continue
            record = store.read_record(name)
            if (record.to_id, record.from_id) == (manifest.version_id, manifest.previous_id):
                matches.append(name)
        if not matches:
            raise InstallerError("no_rollback_target", "no backup describes the step back to the retained previous version")
        if len(matches) > 1:
            raise InstallerError("backup_invalid", f"{len(matches)} backups qualify as the rollback target; refusing to guess")
        return matches[0]

    def _previous_manifest(self, store, txn, manifest):
        previous = manifest_from_bytes(store.read_item(txn, MANIFEST_ITEM))
        if previous.root != manifest.root or not retained_version_agrees(manifest, previous):
            raise InstallerError("backup_invalid", "the backed-up manifest and the retained version disagree; nothing was changed")
        return previous

    def _skill_change(self, manifest, previous, record, store, txn):
        current, old = manifest.skill, previous.skill
        if old is not None and current is None:
            raise InstallerError("backup_invalid", "the backed-up manifest owns a skill file the current one does not")
        if current is None or (old is not None and old.sha256 == current.sha256):
            return None
        subdir = posixpath.join(current.dir, SKILL_SUBDIR)
        file_path = posixpath.join(subdir, SKILL_FILE)
        if old is None:
            empty_after = self._fs.list_names(subdir) == [SKILL_FILE]
            return SkillChange(REMOVE_SKILL, current.dir, subdir, file_path, None, current.created_dir and empty_after)
        data = store.read_item(txn, SKILL_ITEM) if record.item(SKILL_ITEM) is not None else b""
        if hashlib.sha256(data).hexdigest() != old.sha256:
            raise InstallerError("backup_invalid", "the backed-up SKILL.md is not the file the previous manifest lists")
        return SkillChange(RESTORE_SKILL, current.dir, subdir, file_path, data, False)

    def _bin_to_remove(self, manifest, previous):
        if previous.bin_link is None and manifest.bin_link is not None:
            return manifest.bin_link
        if previous.bin_link is not None and previous.bin_link != manifest.bin_link:
            raise InstallerError("backup_invalid", "the backed-up manifest owns a bin link the current one does not")
        return None


class RollbackUseCase:
    def __init__(self, fs, lock, host, clock, random, faults, policy):
        self._fs = fs
        self._lock = lock
        self._host = host
        self._clock = clock
        self._random = random
        self._faults = faults
        self._preflight = RollbackPreflight(fs, host, policy)
        self._recovery = Recovery(fs, lock, host, faults, policy, clock, random)

    def execute(self, request):
        try:
            settled = () if request.dry_run else self._recovery.settle(request.locations)
            assessment = self._preflight.assess(request.locations)
            if request.dry_run:
                return Report(command=COMMAND, result="dry_run", dry_run=True, actions=assessment.plan)
            return self._rollback(request, assessment, settled)
        except RepairFailed as stopped:
            failed = stopped.report
            return Report.from_error(COMMAND, failed.error, False, actions=failed.actions, preserved=failed.preserved)
        except InstallerError as error:
            return Report.from_error(COMMAND, error, request.dry_run)
        except Exception as error:
            failure = InstallerError("io_error", f"reading the installation state failed: {type(error).__name__}")
            return Report.from_error(COMMAND, failure, request.dry_run)

    def _rollback(self, request, assessment, settled):
        txn_id = f"{self._clock.utc_stamp()}-{self._random.hex(4)}"
        layout = Layout(request.locations.root)
        handle = acquire_lock(self._lock, self._host, layout, txn_id)
        transaction = RollbackTransaction(self._fs, self._faults, layout, txn_id, assessment)
        try:
            self._faults.reach(cp.AFTER_LOCK)
            transaction.outcome.actions.append(assessment.plan[0])  # the lock is held
            if self._preflight.assess(request.locations).fingerprint != assessment.fingerprint:
                raise InstallerError("state_changed", "the installation changed between the preflight and the lock; nothing was changed")
            transaction.run_after_lock()
        except InstallerError as error:
            return Report.from_error(COMMAND, error, False, actions=tuple(transaction.outcome.actions), preserved=tuple(transaction.outcome.preserved))
        finally:
            handle.release()
        outcome = transaction.outcome
        return Report(command=COMMAND, result="rolled_back", dry_run=False, actions=tuple(outcome.actions), preserved=tuple(outcome.preserved),
                      warnings=tuple(settled) + tuple(outcome.warnings), entry_path=assessment.previous.bin_link or layout.entry_script())
