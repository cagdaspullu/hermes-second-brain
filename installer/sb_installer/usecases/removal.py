"""Uninstall (D8, R10): inspect what may be removed, then remove exactly that. Shared by `uninstall` and by recovery.

A path is removed only if the manifest lists it AND it still matches; everything else is preserved and reported. Every step
is idempotent (an absent path is skipped), so a recovery that rolls an interrupted uninstall forward can run the same code.
"""

import posixpath
from dataclasses import dataclass

from sb_installer.domain.drift import entry_matches
from sb_installer.domain.layout import SKILL_FILE, SKILL_SUBDIR, is_txn_dir_name
from sb_installer.domain.plan import (REMOVE_BACKUPS, REMOVE_BIN, REMOVE_CURRENT, REMOVE_DIR, REMOVE_LOCK, REMOVE_MANIFEST,
                                      REMOVE_ROOT, REMOVE_SKILL, REMOVE_TMP, REMOVE_VERSION)
from sb_installer.domain.removal import plan_tree_removal
from sb_installer.domain.report import Preserved
from sb_installer.domain.tree import DIR, FILE, SYMLINK, TreeEntry
from sb_installer.domain.uninstall import UninstallFacts, build_uninstall_plan
from sb_installer.usecases.cleanup import remove_txn_dirs
from sb_installer.usecases.durable import remove_if_present

ROOT_NAMES = ("manifest.json", "journal.json", "lock", "current", "versions", "backups", "tmp")
DERIVED = "__pycache__"


@dataclass(frozen=True)
class Inspection:
    plan: tuple
    preserved: tuple


class Removal:
    def __init__(self, fs, layout, manifest, out):
        self._fs = fs
        self._layout = layout
        self._manifest = manifest
        self._out = out

    # ---- read-only: what would be removed -----------------------------------------------------------------------
    def inspect(self):
        """The plan (same function the dry run prints) and the preserved paths found by the same matching rules."""
        preserved = []
        bin_path = self._removable_link(self._manifest.bin_link, preserved)
        skill_file, skill_dir = self._removable_skill(preserved)
        current = self._manifest_entry("current")
        has_current = current is not None and self._link_matches(self._layout.current, current, preserved)
        version_ids = tuple(v for v in self._manifest.retained_ids() if self._is_dir(self._layout.version_dir(v)))
        whole = True
        for version_id in version_ids:
            removal = self._tree_removal(version_id)
            preserved.extend(removal.preserved)
            whole = whole and removal.whole
        unknown = self._unknown_names(preserved)
        versions_dir = self._is_dir(self._layout.versions)
        facts = UninstallFacts(root=self._layout.root, bin_path=bin_path, skill_file=skill_file, skill_dir=skill_dir, has_current=has_current,
                               version_ids=version_ids, remove_versions_dir=versions_dir and whole and not unknown["versions"],
                               has_backups=True, has_tmp=self._is_dir(self._layout.tmp), remove_root=not preserved)
        return Inspection(build_uninstall_plan(facts), tuple(preserved))

    # ---- mutating: execute the plan -----------------------------------------------------------------------------
    def run(self, after_each=None, skip_ops=()):
        """Inspect, report what is preserved, then run the plan's removals in order (the caller holds the lock).

        `after_each(action)` runs after every action and returns True to stop the plan there; `skip_ops` leaves out actions the
        caller has done already (the lock).
        """
        inspection = self.inspect()
        for item in inspection.preserved:
            self._preserve(item.path, item.reason)
        self.execute([a for a in inspection.plan if a.op not in skip_ops], after_each)
        return inspection

    def execute(self, plan, after_each=None):
        """Run the removals of `plan` in order (stopping when `after_each` says so). Every handler checks again that the path still matches."""
        for action in plan:
            handler = self._handlers().get(action.op)
            if handler is not None:
                handler(action)
            self._out.actions.append(action)
            if after_each is not None and after_each(action):
                return

    def _preserve(self, path, reason):
        if all(p.path != path for p in self._out.preserved):
            self._out.preserved.append(Preserved(path, reason))

    def _handlers(self):
        return {REMOVE_BIN: self._remove_bin, REMOVE_SKILL: self._remove_skill, REMOVE_DIR: self._remove_empty_dir,
                REMOVE_CURRENT: self._remove_current, REMOVE_VERSION: self._remove_version, REMOVE_MANIFEST: self._remove_manifest,
                REMOVE_BACKUPS: self._remove_backups, REMOVE_TMP: self._remove_tmp, REMOVE_LOCK: self._remove_lock, REMOVE_ROOT: self._remove_root}

    def _remove_bin(self, action):
        self._remove_link_if_matching(action.path, self._manifest_entry(action.path))

    def _remove_current(self, action):
        self._remove_link_if_matching(action.path, self._manifest_entry("current"))

    def _remove_skill(self, action):
        entry = self._manifest_entry(action.path)
        if self._is_unmodified_file(action.path, entry):
            self._fs.remove_file(action.path)
        elif self._fs.lstat(action.path) is not None:
            self._preserve(action.path, "modified since install")

    def _remove_empty_dir(self, action):
        if self._fs.list_names(action.path) == []:
            self._fs.remove_dir(action.path)
        elif self._fs.lstat(action.path) is not None:
            self._preserve(action.path, "holds files the installer did not write")

    def _remove_version(self, action):
        version_id = posixpath.basename(action.path)
        if not self._is_dir(action.path):
            return
        removal = self._tree_removal(version_id)
        if removal.whole:
            self._fs.remove_tree(action.path)
            return
        for path in removal.delete:
            self._delete_item(path)
        for item in removal.preserved:
            self._preserve(item.path, item.reason)

    def _remove_manifest(self, action):
        remove_if_present(self._fs, action.path)
        self._fs.fsync_dir(self._layout.root)

    def _remove_backups(self, action):
        self._remove_txn_dirs(action.path)

    def _remove_tmp(self, action):
        self._remove_txn_dirs(action.path)

    def _remove_lock(self, action):
        remove_if_present(self._fs, action.path)

    def _remove_root(self, action):
        if self._fs.list_names(action.path) == []:
            self._fs.remove_dir(action.path)
        else:
            self._preserve(action.path, "not empty; kept")

    # ---- helpers --------------------------------------------------------------------------------------------------
    def _tree_removal(self, version_id):
        directory = self._layout.version_dir(version_id)
        expected = {self._manifest.absolute(e): e for e in self._manifest.entries_of_version(version_id)}
        return plan_tree_removal(expected, self._fs.observe_tree(directory))

    def _delete_item(self, path):
        entry = self._fs.lstat(path)
        if entry is None:
            return
        if entry.kind != DIR:
            self._fs.remove_file(path)
            return
        derived = posixpath.join(path, DERIVED)
        if self._is_dir(derived):
            self._fs.remove_tree(derived)
        self._fs.remove_dir(path)

    def _remove_txn_dirs(self, directory):
        """Remove the transaction directories inside `directory` and the directory itself when nothing else is left."""
        if self._is_dir(directory) and remove_txn_dirs(self._fs, directory):
            self._preserve(directory, "holds entries the installer did not create; kept")

    def _removable_link(self, path, preserved):
        entry = None if path is None else self._manifest_entry(path)
        if entry is None or self._fs.lstat(path) is None:
            return None
        return path if self._link_matches(path, entry, preserved) else None

    def _link_matches(self, path, entry, preserved):
        found = self._fs.lstat(path)
        if found is not None and found.kind == SYMLINK and found.target == entry.target:
            return True
        if found is not None:
            preserved.append(Preserved(path, "does not match the manifest"))
        return False

    def _removable_skill(self, preserved):
        skill = self._manifest.skill
        if skill is None:
            return None, None
        subdir = posixpath.join(skill.dir, SKILL_SUBDIR)
        file_path = posixpath.join(subdir, SKILL_FILE)
        entry = self._manifest_entry(file_path)
        removable_file = None
        if self._fs.lstat(file_path) is not None:
            if self._is_unmodified_file(file_path, entry):
                removable_file = file_path
            else:
                preserved.append(Preserved(file_path, "modified since install"))
        remaining = [n for n in self._fs.list_names(subdir) or [] if n != SKILL_FILE or removable_file is None]
        removable_dir = subdir if skill.created_dir and self._is_dir(subdir) and not remaining else None
        if skill.created_dir and self._is_dir(subdir) and remaining and removable_file is not None:
            preserved.append(Preserved(subdir, "holds files the installer did not write"))
        return removable_file, removable_dir

    def _unknown_names(self, preserved):
        """Preserve every name the installer did not create; returns, per directory, whether it holds such a name."""
        found = {}
        for label, directory, is_ours in (("root", self._layout.root, lambda n: n in ROOT_NAMES),
                                          ("versions", self._layout.versions, lambda n: n in self._manifest.retained_ids()),
                                          ("backups", self._layout.backups, is_txn_dir_name), ("tmp", self._layout.tmp, is_txn_dir_name)):
            foreign = [n for n in self._fs.list_names(directory) or [] if not is_ours(n)]
            preserved.extend(Preserved(posixpath.join(directory, n), "not created by the installer") for n in foreign)
            found[label] = bool(foreign)
        return found

    def _is_unmodified_file(self, path, entry):
        found = self._fs.lstat(path)
        if entry is None or found is None or found.kind != FILE:
            return False
        try:
            digest = self._fs.hash_file(path)
        except OSError:
            return False
        return entry_matches(entry, TreeEntry(path, FILE, found.mode, digest))

    def _remove_link_if_matching(self, path, entry):
        found = self._fs.lstat(path)
        if found is None:
            return
        if entry is not None and found.kind == SYMLINK and found.target == entry.target:
            self._fs.remove_file(path)
        else:
            self._preserve(path, "does not match the manifest")

    def _manifest_entry(self, path):
        for entry in self._manifest.entries:
            if self._manifest.absolute(entry) == (path if posixpath.isabs(path) else posixpath.join(self._layout.root, path)):
                return entry
        return None

    def _is_dir(self, path):
        found = self._fs.lstat(path)
        return found is not None and found.kind == DIR
