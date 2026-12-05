"""The D6 transaction: every protocol step is a separately callable method; crash points fire between steps.

Preflight lives in preflight.py. Here: build, verify, journal, backup (verified before the first mutation), the switch steps, the
manifest commit and the post-commit cleanup. Failures before the commit are undone in-process with an undo stack, then the journal
and backup are removed; a simulated crash (a BaseException) is never caught here, so the state stays exactly as it was at the crash
and `recover` finishes the job.
"""

import posixpath

from sb_installer.domain import crash_points as cp
from sb_installer.domain.entries import entry_at, entry_below
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.fileuri import file_uri
from sb_installer.domain.journal import new_journal
from sb_installer.domain.layout import REQUIREMENTS, STAGING_HOME, STAGING_TMP, STAGING_WHEEL_DIR, Layout
from sb_installer.domain.manifest import Entry, Manifest, SkillOption, manifest_to_bytes
from sb_installer.domain.plan import CLEANUP_STAGING, CREATE_DIR, LINK_BIN, PRUNE_VERSION, STAGE_WHEEL, VERIFY_VERSION, WRITE_SKILL
from sb_installer.domain.tree import FILE, SYMLINK, TreeEntry
from sb_installer.domain.wheel import PACKAGE_NAME
from sb_installer.ports import ChildDirs
from sb_installer.usecases.cleanup import prune_if_unmodified, retain_backups
from sb_installer.usecases.durable import PRIVATE_FILE
from sb_installer.usecases.records import BackupSource
from sb_installer.usecases.txn_base import MAX_SKILL_BYTES, PRIVATE_DIR, PUBLIC_DIR, PUBLIC_FILE, SwitchTransaction


class Transaction(SwitchTransaction):
    def __init__(self, fs, runner, host, faults, request, assessment, txn_id):
        layout = Layout(request.locations.root)
        super().__init__(fs, faults, layout, txn_id, assessment.plan)
        self._runner = runner
        self._host = host
        self._request = request
        self._a = assessment
        self._staging = layout.staging(txn_id)
        self._child = ChildDirs(posixpath.join(self._staging, STAGING_HOME), posixpath.join(self._staging, STAGING_TMP))
        self._tree = ()
        self._version_dir_created = False

    # ---- orchestration ------------------------------------------------------------------------------------------------
    def run_after_lock(self):
        """Steps from `build` to the cleanup; the caller holds the lock. Raises InstallerError on any failure."""
        try:
            self._guarded_steps()
        except Exception as error:
            raise self._abort(error) from None
        self._finish()

    def _guarded_steps(self):
        self.create_dirs()
        self.stage_wheel()
        self.build_version()
        self._fire(cp.AFTER_VERSION_BUILT)
        self.verify_version()
        self._fire(cp.AFTER_VERIFY)
        self.begin_journal()
        self._fire(cp.AFTER_JOURNAL)
        self.take_backup()
        self._fire(cp.AFTER_BACKUP)
        self.verify_backup()
        self.write_skill()
        self._records.mark_done("write_skill")
        self._fire(cp.AFTER_SKILL)
        self.link_bin()
        self._records.mark_done("link_bin")
        self._fire(cp.AFTER_BIN)
        self.swap_current()
        self._records.mark_done("swap_current")
        self._fire(cp.AFTER_CURRENT)
        self.commit_manifest()

    def _finish(self):
        """After the commit: nothing here may undo it, so a failing step becomes a warning (a crash still propagates).

        The journal is removed last: a kill during the cleanup leaves a journal whose target equals the manifest, and recovery
        rolls forward and finishes the cleanup.
        """
        steps = [(lambda: self._records.mark_done("write_manifest"), "the journal could not be updated after the commit"),
                 (lambda: self._fire(cp.AFTER_MANIFEST), "a step after the commit failed"),
                 (self.cleanup_staging, "the staging directory could not be removed")]
        steps += [(lambda a=action: self.prune_version(a), f"{action.path} could not be pruned") for action in self._planned(PRUNE_VERSION)]
        steps += [(self.retain_backup, "the older backups could not be removed"),
                  (self.end_journal, "journal.json could not be removed"),
                  (lambda: self._fire(cp.AFTER_CLEANUP), "a step after the cleanup failed")]
        self._cleanup_in_order(steps)

    # ---- steps ---------------------------------------------------------------------------------------------------------
    def ensure_root(self):
        """Create the missing parents of the install root and the root itself (0700); this precedes the lock."""
        for action in self._planned(CREATE_DIR, self._is_root_or_parent):
            self._fs.make_dir(action.path, PRIVATE_DIR)
            self._record(action)

    def create_dirs(self):
        for action in self._planned(CREATE_DIR, lambda a: a.path in (self._layout.tmp, self._layout.versions)):
            self._fs.make_dir(action.path, PRIVATE_DIR if action.path == self._layout.tmp else PUBLIC_DIR)
            self._record(action)

    def stage_wheel(self):
        action = self._planned(STAGE_WHEEL)[0]
        self._make_private_dirs(self._staging, posixpath.join(self._staging, STAGING_WHEEL_DIR), self._child.home, self._child.tmpdir)
        self._fs.copy_file(self._a.wheel.path, action.path, PRIVATE_FILE)
        if self._fs.hash_file(action.path) != self._a.wheel.sha256:
            raise InstallerError("checksum_mismatch", "the wheel changed while it was being staged")
        self._fs.write_new_file(self._requirements_path(), self._requirement_line(action.path), PRIVATE_FILE)
        self._record(action)

    def build_version(self):
        version_dir = self._layout.version_dir(self._a.version_id)
        self._fs.make_dir(version_dir, PUBLIC_DIR)
        self._version_dir_created = True
        venv = self._layout.venv(self._a.version_id)
        self._runner.create_venv(venv, self._child)
        self._record_ops("build_venv")
        self._runner.install_wheel(venv, self._requirements_path(), self._child)
        self._record_ops("pip_install")

    def verify_version(self):
        venv = self._layout.venv(self._a.version_id)
        reported = self._runner.run_installed(venv, ["--version"], self._child)
        words = reported.stdout.split()
        if reported.returncode != 0 or len(words) != 2 or words[1] != self._a.wheel.name.version:
            raise InstallerError("verify_failed", f"the new CLI does not report version {self._a.wheel.name.version}")
        doctor = self._runner.run_installed(venv, ["doctor", "--json"], self._child)
        if doctor.returncode != 0:
            raise InstallerError("verify_failed", f"doctor --json exited with status {doctor.returncode} in the new version")
        self._tree = tuple(entry_below(self._layout.root, e) for e in self._fs.observe_tree(self._layout.version_dir(self._a.version_id)))
        self._record_ops(VERIFY_VERSION)

    def begin_journal(self):
        """Write journal.json (source, target, the paths outside the root and the temp names) before the first mutation."""
        a, old = self._a, self._a.manifest
        skill = a.skill
        journal = new_journal(
            self._layout.root, self._txn, "install" if old is None else "upgrade", None if old is None else old.version_id, a.version_id,
            bin_link=a.bin_path if a.create_bin else None, skill_dir=None if skill is None else skill.dir,
            skill_sha256=None if skill is None else skill.sha256, skill_dir_created=skill is not None and skill.create_dir,
            bin_link_created=a.create_bin, version_ids=())
        self._records.begin(journal)

    def take_backup(self):
        """Copy the previous manifest, the `current` link target and an owned SKILL.md into backups/<txn> (R7)."""
        a, old = self._a, self._a.manifest
        skill = a.skill
        owns_skill = old is not None and old.skill is not None
        self._records.backup(BackupSource(
            txn=self._txn, operation="install" if old is None else "upgrade", from_id=None if old is None else old.version_id,
            to_id=a.version_id, manifest_bytes=a.manifest_bytes, current_target=self._current_target(old),
            skill_bytes=self._owned_skill_bytes(old, skill), skill_owned_before=owns_skill,
            skill_dir_created=skill is not None and skill.create_dir, bin_link_created=a.create_bin))

    def verify_backup(self):
        """Re-read and re-hash the backup before the first mutation; a mismatch is `backup_invalid` and nothing was changed."""
        self._records.verify_backup()

    def write_skill(self):
        skill = self._a.skill
        if skill is None:
            return
        for action in self._planned(CREATE_DIR, lambda a: a.path == skill.subdir):
            self._fs.make_dir(skill.subdir, PUBLIC_DIR)
            self._undo.append(lambda: self._fs.remove_dir(skill.subdir))
            self._record(action)
        previous = self._read_existing(skill.file_path)
        temp = posixpath.join(skill.subdir, f".SKILL.md.tmp.{self._txn}")
        self._fs.write_new_file(temp, skill.data, PUBLIC_FILE)
        self._undo.append(lambda: self._remove_if_present(temp))
        self._fs.replace(temp, skill.file_path)
        self._undo.append(lambda: self._restore_file(skill.file_path, previous))
        self._record_ops(WRITE_SKILL)

    def link_bin(self):
        if not self._a.create_bin:
            return
        try:
            self._fs.symlink(self._layout.entry_script(), self._a.bin_path)
        except FileExistsError:
            raise InstallerError("bin_target_foreign", f"{self._a.bin_path} appeared during the install; it is never replaced") from None
        self._undo.append(lambda: self._remove_link_if(self._a.bin_path, self._layout.entry_script()))
        self._record_ops(LINK_BIN)

    def swap_current(self):
        self._swap_current(self._a.version_id, None if self._a.manifest is None else self._a.manifest.version_id)

    def commit_manifest(self):
        self._commit(manifest_to_bytes(self._build_manifest()))

    def retain_backup(self):
        """Keep exactly one backup: this transaction's, and only when a previous version is retained to roll back to."""
        keep = self._txn if self._a.manifest is not None else None
        retain_backups(self._fs, self._layout, keep)

    def cleanup_staging(self):
        self.remove_staging()
        self._record_ops(CLEANUP_STAGING)

    def remove_staging(self):
        self._fs.remove_tree(self._staging)

    def prune_version(self, action):
        manifest = self._a.manifest
        expected = {manifest.absolute(e): e for e in manifest.entries_of_version(posixpath.basename(action.path))}
        kept = prune_if_unmodified(self._fs, action.path, expected)
        if kept is not None:
            self.outcome.preserved.append(kept)
            return
        self._record(action)

    # ---- manifest ---------------------------------------------------------------------------------------------------------
    def _build_manifest(self):
        old = self._a.manifest
        facts = self._host.facts()
        entries = list(self._tree)
        entries.append(Entry("current", SYMLINK, target=self._layout.version_relative(self._a.version_id)))
        if old is not None:
            entries.extend(old.entries_of_version(old.version_id))
        bin_link, skill, skill_real = self._external_options(old)
        entries.extend(self._external_entries(old, bin_link, skill))
        wheel = self._a.wheel
        return Manifest(
            package_name=PACKAGE_NAME, package_version=wheel.name.version, wheel_file_name=wheel.name.file_name,
            wheel_sha256=wheel.sha256, version_id=self._a.version_id, previous_id=None if old is None else old.version_id,
            pip_version=str(facts.pip_version), python_version=".".join(str(p) for p in facts.python_version),
            root=self._layout.root, root_realpath_at_install=self._fs.realpath(self._layout.root), bin_link=bin_link,
            skill=skill, skill_dir_realpath_at_install=skill_real, entries=tuple(entries))

    def _external_options(self, old):
        bin_link = self._a.bin_path or (None if old is None else old.bin_link)
        if self._a.skill is not None:
            created = self._a.skill.create_dir or (old is not None and old.skill is not None and old.skill.created_dir)
            return bin_link, SkillOption(self._a.skill.dir, self._a.skill.sha256, created), self._fs.realpath(self._a.skill.dir)
        if old is not None:
            return bin_link, old.skill, old.skill_dir_realpath_at_install
        return bin_link, None, None

    def _external_entries(self, old, bin_link, skill):
        entries = []
        if bin_link is not None:
            entries.append(entry_at(self._fs.lstat(bin_link)))
        if self._a.skill is not None:
            if skill.created_dir:
                entries.append(entry_at(self._fs.lstat(self._a.skill.subdir)))
            entries.append(entry_at(self._observed_file(self._a.skill.file_path)))
        elif old is not None and old.skill is not None:
            entries.extend(e for e in old.entries if e.is_external and e.path != old.bin_link)
        return entries

    def _observed_file(self, path):
        found = self._fs.lstat(path)
        return TreeEntry(path, FILE, found.mode, self._fs.hash_file(path))

    # ---- helpers ----------------------------------------------------------------------------------------------------------------
    def _undo_extras(self):
        self._best_effort(self._remove_new_version_dir, "")
        self._best_effort(self.remove_staging, "")

    def _remove_new_version_dir(self):
        if self._version_dir_created:
            self._fs.remove_tree(self._layout.version_dir(self._a.version_id))

    def _is_root_or_parent(self, action):
        return action.path == self._layout.root or self._layout.root.startswith(action.path.rstrip("/") + "/")

    def _make_private_dirs(self, *paths):
        for path in paths:
            self._fs.make_dir(path, PRIVATE_DIR)

    def _requirements_path(self):
        return posixpath.join(self._staging, REQUIREMENTS)

    def _requirement_line(self, staged_wheel):
        name = self._a.wheel.name.distribution.replace("_", "-")
        uri = file_uri(staged_wheel)
        return f"{name} @ {uri} --hash=sha256:{self._a.wheel.sha256}\n".encode("utf-8")

    def _current_target(self, old):
        if old is None:
            return None
        found = self._fs.lstat(self._layout.current)
        if found is None or found.kind != SYMLINK:
            raise InstallerError("state_changed", f"{self._layout.current} is not the link the manifest describes")
        return found.target

    def _owned_skill_bytes(self, old, skill):
        """The bytes of the SKILL.md this install will overwrite, only when the manifest owns it (never a foreign file)."""
        if skill is None or old is None or old.skill is None or old.skill.dir != skill.dir:
            return None
        found = self._fs.lstat(skill.file_path)
        if found is None or found.kind != FILE:
            return None
        return self._fs.read_limited(skill.file_path, MAX_SKILL_BYTES, follow_symlinks=False)

    def _read_existing(self, path):
        if self._fs.lstat(path) is None:
            return None
        return self._fs.read_limited(path, 1024 * 1024)
