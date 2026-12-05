"""The install plan: an ordered tuple of immutable Actions. Pure; the same facts give the same plan."""

import posixpath
from dataclasses import dataclass

from sb_installer.domain.report import Action

CREATE_DIR = "create_dir"
ACQUIRE_LOCK = "acquire_lock"
STAGE_WHEEL = "stage_wheel"
BUILD_VENV = "build_venv"
PIP_INSTALL = "pip_install"
VERIFY_VERSION = "verify_version"
WRITE_SKILL = "write_skill"
LINK_BIN = "link_bin"
SWAP_CURRENT = "swap_current"
WRITE_MANIFEST = "write_manifest"
CLEANUP_STAGING = "cleanup_staging"
PRUNE_VERSION = "prune_version"
RESTORE_SKILL = "restore_skill"
REMOVE_SKILL = "remove_skill"
REMOVE_DIR = "remove_dir"
REMOVE_BIN = "remove_bin"
REMOVE_CURRENT = "remove_current"
REMOVE_VERSION = "remove_version"
REMOVE_MANIFEST = "remove_manifest"
REMOVE_BACKUPS = "remove_backups"
REMOVE_TMP = "remove_tmp"
REMOVE_LOCK = "remove_lock"
REMOVE_ROOT = "remove_root"
REMOVE_TEMP = "remove_temp"
REMOVE_JOURNAL = "remove_journal"
RESTORE_BIN = "restore_bin"


@dataclass(frozen=True)
class SkillTarget:
    dir_path: str
    file_path: str
    create_dir: bool


@dataclass(frozen=True)
class PlanFacts:
    root: str
    txn_id: str
    version_id: str
    wheel_file_name: str
    root_exists: bool
    tmp_exists: bool
    versions_exists: bool
    bin_link_path: object
    skill: object
    prune_ids: tuple
    missing_parents: tuple = ()


def build_install_plan(facts):
    root = facts.root
    venv = posixpath.join(root, "versions", facts.version_id, "venv")
    staging = posixpath.join(root, "tmp", facts.txn_id)
    actions = [Action(CREATE_DIR, parent, "a parent of the install root does not exist (mode 0700; never removed by the installer)")
               for parent in facts.missing_parents]
    if not facts.root_exists:
        actions.append(Action(CREATE_DIR, root, "the install root does not exist yet (mode 0700)"))
    actions.append(Action(ACQUIRE_LOCK, posixpath.join(root, "lock"), "serialise installers with an exclusive flock"))
    if not facts.tmp_exists:
        actions.append(Action(CREATE_DIR, posixpath.join(root, "tmp"), "staging area for transactions (mode 0700)"))
    if not facts.versions_exists:
        actions.append(Action(CREATE_DIR, posixpath.join(root, "versions"), "holds one directory per retained version"))
    actions.extend([
        Action(STAGE_WHEEL, posixpath.join(staging, "wheel", facts.wheel_file_name), "private copy of the checksum-verified wheel (mode 0600)"),
        Action(BUILD_VENV, venv, "build the new version off to the side with venv --without-pip"),
        Action(PIP_INSTALL, venv, "install the staged wheel with pip --no-index --no-deps --require-hashes"),
        Action(VERIFY_VERSION, venv, "the new CLI must report the wheel version and doctor --json must exit 0"),
    ])
    actions.extend(_skill_actions(facts.skill))
    if facts.bin_link_path is not None:
        actions.append(Action(LINK_BIN, facts.bin_link_path, "symlink to <root>/current/venv/bin/second-brain (never replaces a foreign path)"))
    actions.append(Action(SWAP_CURRENT, posixpath.join(root, "current"), "point current at the new version"))
    actions.append(Action(WRITE_MANIFEST, posixpath.join(root, "manifest.json"), "atomic replace of the manifest (commit point)"))
    actions.append(Action(CLEANUP_STAGING, staging, "remove the transaction's staging directory"))
    actions.extend(Action(PRUNE_VERSION, posixpath.join(root, "versions", old), "keep only the previous version as rollback target")
                   for old in facts.prune_ids)
    return tuple(actions)


def _skill_actions(skill):
    if skill is None:
        return []
    actions = []
    if skill.create_dir:
        actions.append(Action(CREATE_DIR, skill.dir_path, "the skill directory is created by the installer"))
    actions.append(Action(WRITE_SKILL, skill.file_path, "write SKILL.md (temp file + replace); the only file written there"))
    return actions
