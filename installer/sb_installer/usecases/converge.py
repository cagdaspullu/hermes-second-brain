"""Rolling an interrupted install, upgrade or rollback back (R11): bring the paths it may have touched to what the manifest says.

The committed manifest says which state to return to. Every step looks at the disk first and changes only what
differs, so running it twice (or after a partial run) is harmless.
"""

import hashlib
import posixpath

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import SKILL_FILE, SKILL_SUBDIR
from sb_installer.domain.plan import REMOVE_BIN, REMOVE_CURRENT, REMOVE_DIR, REMOVE_SKILL, REMOVE_TEMP, REMOVE_VERSION, RESTORE_BIN, RESTORE_SKILL, SWAP_CURRENT
from sb_installer.domain.report import Action, Preserved
from sb_installer.domain.tree import DIR, FILE, SYMLINK
from sb_installer.usecases.durable import remove_if_present

PUBLIC_DIR = 0o755
PUBLIC_FILE = 0o644


class Converger:
    def __init__(self, fs, layout, backups, out):
        self._fs = fs
        self._layout = layout
        self._backups = backups
        self._out = out

    def roll_back(self, journal, manifest):
        """Undo whatever `journal` had done outside the manifest: current, bin link, skill file, the new version dir, temp files."""
        restore = self._skill_restore_data(journal, manifest)  # first of all: an unusable backup stops the repair before anything changes
        self.remove_temp_paths(journal)  # a temp file inside the skill directory would keep it from being seen as empty
        self._current(journal, manifest)
        self._bin_link(journal, manifest)
        self._skill(journal, manifest, restore)
        self._new_version_dir(journal, manifest)

    def remove_temp_paths(self, journal):
        for path in journal.temp_paths:
            entry = self._fs.lstat(path)
            if entry is not None and entry.kind in (FILE, SYMLINK):
                self._fs.remove_file(path)
                self._act(REMOVE_TEMP, path, "a temporary file of the interrupted transaction")

    # ---- current -------------------------------------------------------------------------------------------------------
    def _current(self, journal, manifest):
        desired = None if manifest is None else self._layout.version_relative(manifest.version_id)
        found = self._fs.lstat(self._layout.current)
        if found is None:
            if desired is not None:
                self._fs.symlink(desired, self._layout.current)
                self._act(SWAP_CURRENT, self._layout.current, f"point current at {manifest.version_id}")
            return
        if found.kind != SYMLINK:
            raise InstallerError("inconsistent_state", f"{self._layout.current} is not a link; recover leaves it alone")
        if found.target == desired:
            return
        ours = {self._layout.version_relative(i) for i in (journal.from_id, journal.to_id) if i is not None}
        if found.target not in ours:
            raise InstallerError("inconsistent_state", f"{self._layout.current} points somewhere the interrupted transaction never wrote")
        if desired is None:
            self._fs.remove_file(self._layout.current)
            self._act(REMOVE_CURRENT, self._layout.current, "a first install that did not commit has no current")
            return
        temp = self._layout.temp_current(journal.txn + ".undo")
        remove_if_present(self._fs, temp)
        self._fs.symlink(desired, temp)
        self._fs.replace(temp, self._layout.current)
        self._act(SWAP_CURRENT, self._layout.current, f"point current back at {manifest.version_id}")

    # ---- bin link ------------------------------------------------------------------------------------------------------
    def _bin_link(self, journal, manifest):
        path = journal.bin_link
        if path is None:
            return
        script = self._layout.entry_script()
        found = self._fs.lstat(path)
        if manifest is not None and manifest.bin_link == path:
            if found is None:
                self._fs.symlink(script, path)
                self._act(RESTORE_BIN, path, "the bin link belongs to the restored state")
        elif found is not None and found.kind == SYMLINK and found.target == script:
            self._fs.remove_file(path)
            self._act(REMOVE_BIN, path, "the interrupted transaction created this link")

    # ---- skill file ------------------------------------------------------------------------------------------------------
    def _skill(self, journal, manifest, restore):
        if journal.skill_dir is None:
            return
        subdir = posixpath.join(journal.skill_dir, SKILL_SUBDIR)
        file_path = posixpath.join(subdir, SKILL_FILE)
        entry = None if manifest is None else next((e for e in manifest.entries if e.path == file_path), None)
        if entry is not None:
            self._restore_skill(journal, subdir, file_path, entry, restore)
        else:
            self._remove_skill(journal, subdir, file_path)

    def _skill_restore_data(self, journal, manifest):
        """The backed-up SKILL.md, verified against the manifest entry, when the repair has to put it back; None when it does not.

        The backup is untrusted: bytes whose sha256 differs from what the committed manifest lists are never written (backup_invalid).
        """
        if journal.skill_dir is None or manifest is None:
            return None
        file_path = posixpath.join(journal.skill_dir, SKILL_SUBDIR, SKILL_FILE)
        entry = next((e for e in manifest.entries if e.path == file_path), None)
        if entry is None or self._file_digest(file_path) == entry.sha256:
            return None
        data = self._backups.read_item(journal.txn, SKILL_FILE)
        if hashlib.sha256(data).hexdigest() != entry.sha256:
            raise InstallerError("backup_invalid", f"the backed-up {SKILL_FILE} is not the file the manifest lists; nothing was changed")
        return data

    def _restore_skill(self, journal, subdir, file_path, entry, data):
        if self._fs.lstat(subdir) is None:
            self._fs.make_dir(subdir, PUBLIC_DIR)
        if self._file_digest(file_path) == entry.sha256:
            return
        temp = posixpath.join(subdir, f".{SKILL_FILE}.tmp.{journal.txn}.undo")
        remove_if_present(self._fs, temp)
        self._fs.write_new_file(temp, data, PUBLIC_FILE)
        self._fs.replace(temp, file_path)
        self._act(RESTORE_SKILL, file_path, "put back the previous skill file")

    def _remove_skill(self, journal, subdir, file_path):
        found = self._fs.lstat(file_path)
        if found is not None:
            if self._file_digest(file_path) == journal.skill_sha256:
                self._fs.remove_file(file_path)
                self._act(REMOVE_SKILL, file_path, "the interrupted transaction wrote this file")
            else:
                self._out.preserved.append(Preserved(file_path, "differs from what the interrupted transaction wrote; kept"))
                return
        directory = self._fs.lstat(subdir)
        if journal.skill_dir_created and directory is not None and directory.kind == DIR and self._fs.list_names(subdir) == []:
            self._fs.remove_dir(subdir)
            self._act(REMOVE_DIR, subdir, "the interrupted transaction created this directory")

    def _file_digest(self, path):
        found = self._fs.lstat(path)
        if found is None or found.kind != FILE:
            return None
        return self._fs.hash_file(path)

    # ---- the new version directory --------------------------------------------------------------------------------------
    def _new_version_dir(self, journal, manifest):
        target = journal.to_id
        if target is None or (manifest is not None and target in manifest.retained_ids()):
            return
        path = self._layout.version_dir(target)
        found = self._fs.lstat(path)
        if found is not None and found.kind == DIR:
            self._fs.remove_tree(path)
            self._act(REMOVE_VERSION, path, "built by the interrupted transaction, never switched to")

    def _act(self, op, path, reason):
        self._out.actions.append(Action(op, path, reason))
