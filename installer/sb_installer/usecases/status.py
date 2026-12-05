"""Status: read-only report of the installation and its drift. No lock, no subprocess, no write."""

from sb_installer.domain.environment import check_environment
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import Layout
from sb_installer.domain.report import Action, Notice, Report
from sb_installer.usecases.guards import require_manifest_apart_from_user_data, require_plain_root_entries
from sb_installer.usecases.inspection import drift_of, read_state
from sb_installer.usecases.requests import StatusRequest  # noqa: F401  (re-exported request model)

COMMAND = "status"
IN_PROGRESS = Notice("transaction_in_progress", "another installer holds the lock; the state may change until it has finished")


class StatusUseCase:
    def __init__(self, fs, policy, host, lock=None):
        self._fs = fs
        self._policy = policy
        self._host = host
        self._probe = getattr(lock, "is_held", None)  # optional read-only lock probe; absent => "nobody holds the lock"

    def execute(self, request):
        try:
            check_environment(self._policy, self._host.facts(), for_install=False)
            return self._report(request)
        except InstallerError as error:
            return Report.from_error(COMMAND, error, False)
        except Exception as error:
            failure = InstallerError("io_error", f"reading the installation state failed: {type(error).__name__}")
            return Report.from_error(COMMAND, failure, False)

    def _report(self, request):
        root = request.locations.root
        busy = self._probe is not None and self._probe(Layout(root).lock)
        state = self._read_state(root, busy)
        progress = (IN_PROGRESS,) if busy else ()
        if state.root_exists:
            require_plain_root_entries(self._fs, Layout(root))  # a linked tmp/versions/backups/lock is never read through
        if state.manifest is None:
            return Report(command=COMMAND, result="unchanged", dry_run=False,
                          warnings=(Notice("not_installed", "no manifest.json under the install root"),) + progress)
        require_manifest_apart_from_user_data(self._fs, request.locations, state.manifest)
        findings = drift_of(self._fs, state.manifest)
        entry_path = state.manifest.bin_link or Layout(root).entry_script()
        if findings:
            actions = tuple(Action(f"drift_{f.kind}", f.path, f.detail) for f in findings)
            return Report(command=COMMAND, result="drift", dry_run=False, actions=actions, warnings=progress, entry_path=entry_path)
        return Report(command=COMMAND, result="unchanged", dry_run=False, warnings=progress, entry_path=entry_path)

    def _read_state(self, root, busy):
        try:
            return read_state(self._fs, root)
        except InstallerError as error:
            if error.code == "journal_present" and busy:
                raise InstallerError("journal_present", "a transaction is in progress: another installer holds the lock; wait until it has finished") from None
            raise
