"""Install / upgrade use case: preflight, then (unless dry-run or unchanged) one locked transaction.

Everything before the lock is advisory (R-PRELOCK, INSTALLER_CONTRACT.md 11.2): a race-sensitive failure there is looked at once
more, or answered `lock_busy` when another installer holds the lock. The command never waits.
"""

from dataclasses import dataclass, replace

from sb_installer.domain import crash_points as cp
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import Layout
from sb_installer.domain.plan import ACQUIRE_LOCK
from sb_installer.domain.report import Report
from sb_installer.usecases.preflight import INSTALL, UNCHANGED, Preflight
from sb_installer.usecases.lockfile import acquire_lock
from sb_installer.usecases.recovery import RepairFailed, Recovery
from sb_installer.usecases.requests import InstallRequest, SkillRequest, StatusRequest  # noqa: F401  (re-exported request models)
from sb_installer.usecases.transaction import Transaction

COMMAND = "install"

# R-PRELOCK: what is decided before the lock is held is advisory. A pre-lock failure with one of these codes may be the
# trace of a racing installer, so it is looked at once more (unless the lock is held). Usage, environment and input
# refusals (checksum_*, wheel_*, bin_dir_invalid, root_overlaps_user_data, ...) and any other exception are never retried.
RACE_SENSITIVE = frozenset({"orphan_version_dir", "bin_target_foreign", "journal_present", "drift_present", "root_invalid",
                            "root_not_dedicated", "manifest_invalid", "options_changed", "state_changed", "version_already_retained",
                            "bad_version_id", "io_error", "journal_invalid"})
PRELOCK_ATTEMPTS = 2
LOCK_BUSY = InstallerError("lock_busy", "another installer holds the lock; try again when it has finished")
ROOT_APPEARED = InstallerError("state_changed", "the install root appeared while it was being prepared; nothing else was changed; run the command again")


@dataclass(frozen=True)
class _Prepared:
    """A pre-lock attempt that went through: the settle notices, the assessment and (when it will install) the transaction."""
    settled: tuple
    txn_id: str
    assessment: object
    transaction: object = None
    actions: tuple = ()  # what earlier passes already did (directories of a lost root race); an install carries them in its transaction


@dataclass(frozen=True)
class _Trail:
    """What the earlier pre-lock attempts of one run already did: it must reach the report whatever the last attempt ends in."""
    actions: tuple = ()
    settled: tuple = ()


@dataclass(frozen=True)
class _Stopped:
    """A pre-lock attempt that ended in an error, with what the attempt had already done."""
    error: InstallerError
    actions: tuple = ()
    preserved: tuple = ()
    settled: tuple = ()  # settle notices of the attempts so far

    @property
    def race_sensitive(self):
        return self.error.code in RACE_SENSITIVE

    def as_lock_busy(self):
        return replace(self, error=LOCK_BUSY)

    def report(self, dry_run):
        return Report.from_error(COMMAND, self.error, dry_run, actions=self.actions, preserved=self.preserved)


class InstallUseCase:
    def __init__(self, fs, runner, lock, host, clock, random, faults, policy):
        self._fs = fs
        self._runner = runner
        self._lock = lock
        self._host = host
        self._clock = clock
        self._random = random
        self._faults = faults
        self._preflight = Preflight(fs, host, policy)
        self._recovery = Recovery(fs, lock, host, faults, policy, clock, random)
        self._probe = getattr(lock, "is_held", None)  # optional read-only lock probe; absent => "nobody holds the lock"

    def execute(self, request):
        try:
            prepared = self._prepare(request)
            if isinstance(prepared, _Stopped):
                return prepared.report(request.dry_run)
            if prepared.assessment.verdict == UNCHANGED:
                return self._report("unchanged", request, prepared.assessment, prepared.actions, None, prepared.settled)
            if request.dry_run:
                return self._report("dry_run", request, prepared.assessment, prepared.assessment.plan)
            return self._install(request, prepared)
        except InstallerError as error:
            return Report.from_error(COMMAND, error, request.dry_run)
        except Exception as error:
            return Report.from_error(COMMAND, _unexpected("io_error", "reading the installation state failed", error), request.dry_run)

    # ---- before the lock: R-PRELOCK -------------------------------------------------------------------------------------
    def _prepare(self, request):
        """Up to PRELOCK_ATTEMPTS passes of settle + preflight + root; a race-sensitive stop is re-tried unless the lock is held."""
        if request.dry_run:
            return self._attempt(request)
        trail = _Trail()
        for _ in range(PRELOCK_ATTEMPTS):
            outcome = self._attempt(request, trail)
            if not isinstance(outcome, _Stopped) or not outcome.race_sensitive:
                return outcome
            if self._lock_is_held(request):
                return outcome.as_lock_busy()
            trail = _Trail(outcome.actions, outcome.settled)
        return outcome  # still failing with a free lock: the failure is what it is

    def _lock_is_held(self, request):
        return self._probe is not None and bool(self._probe(Layout(request.locations.root).lock))

    def _attempt(self, request, trail=None):
        """One pass. `trail` is what the earlier passes of this run already did: it stays in every outcome of this pass."""
        trail = trail or _Trail()
        settled = trail.settled
        try:
            if not request.dry_run:
                settled += self._recovery.settle(request.locations)
            txn_id = f"{self._clock.utc_stamp()}-{self._random.hex(4)}"
            assessment = self._preflight.assess(request, txn_id)
        except RepairFailed as stopped:
            return _Stopped(stopped.report.error, trail.actions + tuple(stopped.report.actions), tuple(stopped.report.preserved), settled)
        except InstallerError as error:
            return _Stopped(error, trail.actions, settled=settled)
        except Exception as error:
            return _Stopped(_unexpected("io_error", "reading the installation state failed", error), trail.actions, settled=settled)
        prepared = _Prepared(settled, txn_id, assessment, actions=trail.actions)
        if assessment.verdict == UNCHANGED or request.dry_run:
            return prepared
        return self._open_root(request, prepared, trail.actions)

    def _open_root(self, request, prepared, carried):
        transaction = Transaction(self._fs, self._runner, self._host, self._faults, request, prepared.assessment, prepared.txn_id)
        transaction.outcome.actions[:0] = carried  # what an earlier attempt of this same run already did stays in the report
        try:
            transaction.ensure_root()
        except InstallerError as error:
            failure = error
        except FileExistsError:  # lost the mkdir to a racing installer: state_changed, which is race-sensitive
            failure = ROOT_APPEARED
        except Exception as error:
            failure = _unexpected("step_failed", "preparing the install root failed", error)
        else:
            return replace(prepared, transaction=transaction)
        return _Stopped(failure, tuple(transaction.outcome.actions), settled=prepared.settled)

    # ---- under the lock -------------------------------------------------------------------------------------------------
    def _install(self, request, prepared):
        transaction, assessment = prepared.transaction, prepared.assessment
        try:
            handle = self._acquire(request, prepared.txn_id)
        except InstallerError as error:
            return Report.from_error(COMMAND, error, False, actions=tuple(transaction.outcome.actions))
        except Exception as error:
            return Report.from_error(COMMAND, _unexpected("step_failed", "preparing the install root failed", error), False,
                                     actions=tuple(transaction.outcome.actions))
        try:
            self._faults.reach(cp.AFTER_LOCK)
            self._require_unchanged_state(request, assessment, prepared.txn_id)
            self._record_lock_action(transaction, assessment)
            transaction.run_after_lock()
        except InstallerError as error:
            return Report.from_error(COMMAND, error, False, actions=tuple(transaction.outcome.actions),
                                     preserved=tuple(transaction.outcome.preserved))
        finally:
            handle.release()
        result = "installed" if assessment.verdict == INSTALL else "upgraded"
        return self._report(result, request, assessment, tuple(transaction.outcome.actions), transaction.outcome, prepared.settled)

    def _acquire(self, request, txn_id):
        return acquire_lock(self._lock, self._host, Layout(request.locations.root), txn_id)

    def _require_unchanged_state(self, request, assessment, txn_id):
        fresh = self._preflight.assess(request, txn_id)
        if fresh.fingerprint != assessment.fingerprint:
            raise InstallerError("state_changed", "the installation changed between the preflight and the lock; nothing was changed")

    def _record_lock_action(self, transaction, assessment):
        for action in assessment.plan:
            if action.op == ACQUIRE_LOCK:
                transaction.outcome.actions.append(action)

    def _report(self, result, request, assessment, actions, outcome=None, settled=()):
        extra = () if outcome is None else outcome.warnings
        preserved = () if outcome is None else tuple(outcome.preserved)
        return Report(command=COMMAND, result=result, dry_run=request.dry_run, actions=tuple(actions), preserved=preserved,
                      warnings=tuple(settled) + tuple(assessment.warnings) + tuple(extra), entry_path=assessment.entry_path)


def _unexpected(code, what, error):
    """Paths and exception class only: an exception's own text may carry anything."""
    return InstallerError(code, f"{what}: {type(error).__name__}")
