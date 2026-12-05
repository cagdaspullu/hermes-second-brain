"""Names and paths inside the install root (D3). Pure string work."""

import posixpath
import re

SKILL_SUBDIR = "second-brain"
SKILL_FILE = "SKILL.md"
BIN_NAME = "second-brain"
CURRENT = "current"
STAGING_WHEEL_DIR = "wheel"
STAGING_HOME = "home"
STAGING_TMP = "tmp"
REQUIREMENTS = "requirements.txt"
BACKUP_RECORD = "backup.json"
SKELETON_NAMES = ("lock", "tmp", "versions", "backups")  # what a dedicated root may hold without a manifest

_TXN_PATTERN = r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}"
_TXN_DIR_NAME = re.compile(_TXN_PATTERN)
_ROOT_TEMP_NAME = re.compile(r"\.(current|manifest\.json|journal\.json)\.tmp\." + _TXN_PATTERN + r"(\.undo)?")
_VERSION_DIR_NAME = re.compile(r"[0-9a-z._+-]+-[0-9a-f]{12}")


def is_txn_dir_name(name):
    """True for the name of a transaction directory: `<UTC stamp>-<8 hex>`."""
    return _TXN_DIR_NAME.fullmatch(name) is not None


def is_version_dir_name(name):
    """True for the name of a version directory: `<package version>-<12 hex>` (see make_version_id)."""
    return _VERSION_DIR_NAME.fullmatch(name) is not None


def is_root_temp_name(name):
    """True for a root-level temp name the installer derives from a txn id (`.current.tmp.<txn>`, `.manifest.json.tmp.<txn>`, ...)."""
    return _ROOT_TEMP_NAME.fullmatch(name) is not None


def txn_temp_paths(root, txn_id, skill_dir):
    """Every temp path a transaction may leave behind: root-level names and, with a skill dir, the SKILL.md temp names."""
    layout = Layout(root)
    paths = [layout.temp_current(txn_id), layout.temp_current(txn_id + ".undo"), layout.temp_manifest(txn_id), layout.temp_journal(txn_id)]
    if skill_dir is not None:
        subdir = posixpath.join(skill_dir, SKILL_SUBDIR)
        paths.extend(posixpath.join(subdir, f".{SKILL_FILE}.tmp.{txn_id}{suffix}") for suffix in ("", ".undo"))
    return tuple(paths)


class Layout:
    def __init__(self, root):
        self.root = root

    @property
    def lock(self):
        return posixpath.join(self.root, "lock")

    @property
    def manifest(self):
        return posixpath.join(self.root, "manifest.json")

    @property
    def journal(self):
        return posixpath.join(self.root, "journal.json")

    @property
    def current(self):
        return posixpath.join(self.root, CURRENT)

    @property
    def tmp(self):
        return posixpath.join(self.root, "tmp")

    @property
    def backups(self):
        return posixpath.join(self.root, "backups")

    def backup_dir(self, txn_id):
        return posixpath.join(self.backups, txn_id)

    def backup_record(self, txn_id):
        return posixpath.join(self.backup_dir(txn_id), BACKUP_RECORD)

    def backup_file(self, txn_id, name):
        return posixpath.join(self.backup_dir(txn_id), name)

    @property
    def versions(self):
        return posixpath.join(self.root, "versions")

    def staging(self, txn_id):
        return posixpath.join(self.tmp, txn_id)

    def version_dir(self, version_id):
        return posixpath.join(self.versions, version_id)

    def venv(self, version_id):
        return posixpath.join(self.version_dir(version_id), "venv")

    def version_relative(self, version_id):
        return posixpath.join("versions", version_id)

    def entry_script(self):
        return posixpath.join(self.current, "venv", "bin", BIN_NAME)

    def temp_current(self, txn_id):
        return posixpath.join(self.root, f".current.tmp.{txn_id}")

    def temp_manifest(self, txn_id):
        return posixpath.join(self.root, f".manifest.json.tmp.{txn_id}")

    def temp_journal(self, txn_id):
        return posixpath.join(self.root, f".journal.json.tmp.{txn_id}")
