"""What install/upgrade and rollback transactions share: the undo stack, the in-process abort, the commit and the link/file helpers."""

import posixpath

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.plan import SWAP_CURRENT, WRITE_MANIFEST
from sb_installer.domain.report import Notice
from sb_installer.domain.tree import SYMLINK
from sb_installer.usecases.durable import PRIVATE_FILE, remove_if_present, write_durable
from sb_installer.usecases.outcome import Outcome
from sb_installer.usecases.records import Records

PRIVATE_DIR = 0o700
PUBLIC_DIR = 0o755
PUBLIC_FILE = 0o644
MAX_SKILL_BYTES = 1024 * 1024


class SwitchTransaction:
    """A failure before the commit is undone in-process (reverse order), then journal and backup are removed. A simulated crash is a
    BaseException: nothing here catches it, so the disk stays as it was and `recover` repairs it."""

    what = "install"  # used in messages: "the <what> stopped"

    def __init__(self, fs, faults, layout, txn_id, plan):
        self._fs = fs
        self._faults = faults
        self._layout = layout
        self._txn = txn_id
        self._plan = plan
        self._undo = []
        self._records = Records(fs, layout, txn_id)
        self.outcome = Outcome()

    # ---- hooks --------------------------------------------------------------------------------------------------------
    def _undo_extras(self):
        """Subclass hook: remove what the transaction built besides the switched paths (best effort)."""

    # ---- protocol helpers ---------------------------------------------------------------------------------------------------
    def _fire(self, point):
        self._faults.reach(point)

    def _planned(self, op, predicate=None):
        return [a for a in self._plan if a.op == op and (predicate is None or predicate(a))]

    def _record(self, action):
        self.outcome.actions.append(action)

    def _record_ops(self, op):
        for action in self._planned(op):
            self._record(action)

    def _best_effort(self, step, message):
        try:
            step()
        except Exception:
            if message:
                self.outcome.warnings.append(Notice("cleanup_incomplete", message))

    def _cleanup_in_order(self, steps):
        """Run the post-commit `steps` ((callable, warning) pairs) in order and stop at the first one that fails.

        Journal and backup go last, so a stopped cleanup leaves both for `recover`, which rolls forward and finishes it.
        """
        for step, warning in steps:
            try:
                step()
            except Exception:
                self.outcome.warnings.append(Notice("cleanup_incomplete", f"{warning}; the next command finishes the cleanup"))
                return

    def _commit(self, data):
        """Atomic replace of manifest.json: the commit point. The undo stack is dropped; nothing after this may undo it."""
        synced = write_durable(self._fs, self._layout.manifest, data, self._layout.temp_manifest(self._txn), PRIVATE_FILE,
                               best_effort_dir_sync=True)
        self._undo = []
        self._record_ops(WRITE_MANIFEST)
        if not synced:
            self.outcome.warnings.append(Notice("cleanup_incomplete", "the install root could not be fsynced after the commit"))

    def end_journal(self):
        self._records.journals.remove()

    # ---- failure handling ---------------------------------------------------------------------------------------------------
    def _abort(self, error):
        failures = 0
        for undo in reversed(self._undo):
            try:
                undo()
            except Exception:
                failures += 1
        if failures:
            return InstallerError("inconsistent_state", f"{failures} undo step(s) failed after: {describe(error)}; the installation may be inconsistent: run recover")
        self._undo_extras()
        try:
            self._records.discard()
        except Exception:
            return InstallerError("inconsistent_state", f"the {self.what} stopped ({describe(error)}) and was undone, but journal.json or the backup could not be removed: run recover")
        return error if isinstance(error, InstallerError) else InstallerError("step_failed", f"the {self.what} stopped: {describe(error)}")

    # ---- links and files ----------------------------------------------------------------------------------------------------
    def _swap_current(self, new_id, previous_id):
        new_target = self._layout.version_relative(new_id)
        previous = None if previous_id is None else self._layout.version_relative(previous_id)
        self._place_link(self._layout.current, new_target, previous, self._layout.temp_current(self._txn))
        self._undo.append(lambda: self._restore_current(previous, new_target))
        self._record_ops(SWAP_CURRENT)

    def _place_link(self, path, target, expected_current, temp_path):
        """First placement: a plain symlink (EEXIST = not free). Replacement: temp link + replace, only if the literal target matches."""
        if expected_current is None:
            try:
                self._fs.symlink(target, path)
            except FileExistsError:
                raise InstallerError("root_invalid", f"{path} appeared during the {self.what}") from None
            return
        found = self._fs.lstat(path)
        if found is None or found.kind != SYMLINK or found.target != expected_current:
            raise InstallerError("state_changed", f"{path} no longer points where the manifest says")
        self._fs.symlink(target, temp_path)
        self._undo.append(lambda: self._remove_if_present(temp_path))
        self._fs.replace(temp_path, path)

    def _restore_current(self, previous, new_target):
        if previous is None:
            self._remove_link_if(self._layout.current, new_target)
        else:
            temp = self._layout.temp_current(self._txn + ".undo")
            self._fs.symlink(previous, temp)
            self._fs.replace(temp, self._layout.current)

    def _restore_file(self, path, previous):
        if previous is None:
            self._remove_if_present(path)
            return
        temp = posixpath.join(posixpath.dirname(path), f".SKILL.md.tmp.{self._txn}.undo")
        self._fs.write_new_file(temp, previous, PUBLIC_FILE)
        self._fs.replace(temp, path)

    def _remove_if_present(self, path):
        remove_if_present(self._fs, path)

    def _remove_link_if(self, path, target):
        found = self._fs.lstat(path)
        if found is not None and found.kind == SYMLINK and found.target == target:
            self._fs.remove_file(path)


def describe(error):
    return error.message if isinstance(error, InstallerError) else type(error).__name__
