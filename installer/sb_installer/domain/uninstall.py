"""The uninstall plan (D8, R10): an ordered tuple of Actions computed from facts. Pure."""

import posixpath
from dataclasses import dataclass

from sb_installer.domain.plan import (ACQUIRE_LOCK, REMOVE_BACKUPS, REMOVE_BIN, REMOVE_CURRENT, REMOVE_DIR, REMOVE_LOCK, REMOVE_MANIFEST,
                                      REMOVE_ROOT, REMOVE_SKILL, REMOVE_TMP, REMOVE_VERSION)
from sb_installer.domain.report import Action


@dataclass(frozen=True)
class UninstallFacts:
    """What the preflight found. A path is given only when the manifest lists it and the disk still matches."""

    root: str
    bin_path: object
    skill_file: object
    skill_dir: object
    has_current: bool
    version_ids: tuple
    remove_versions_dir: bool
    has_backups: bool
    has_tmp: bool
    remove_root: bool


def build_uninstall_plan(facts):
    root = facts.root
    actions = [Action(ACQUIRE_LOCK, posixpath.join(root, "lock"), "serialise installers with an exclusive flock")]
    if facts.bin_path is not None:
        actions.append(Action(REMOVE_BIN, facts.bin_path, "the bin link points at the entry script as recorded"))
    if facts.skill_file is not None:
        actions.append(Action(REMOVE_SKILL, facts.skill_file, "SKILL.md still has the recorded content"))
    if facts.skill_dir is not None:
        actions.append(Action(REMOVE_DIR, facts.skill_dir, "the installer created this directory and it is empty afterwards"))
    if facts.has_current:
        actions.append(Action(REMOVE_CURRENT, posixpath.join(root, "current"), "the link still points where the manifest says"))
    actions.extend(Action(REMOVE_VERSION, posixpath.join(root, "versions", version_id), "remove the listed files that still match")
                   for version_id in facts.version_ids)
    if facts.remove_versions_dir:
        actions.append(Action(REMOVE_DIR, posixpath.join(root, "versions"), "no version is left in it"))
    actions.append(Action(REMOVE_MANIFEST, posixpath.join(root, "manifest.json"), "commit point of the uninstall"))
    if facts.has_backups:
        actions.append(Action(REMOVE_BACKUPS, posixpath.join(root, "backups"), "remove the backup of the last change"))
    if facts.has_tmp:
        actions.append(Action(REMOVE_TMP, posixpath.join(root, "tmp"), "remove leftover staging directories"))
    actions.append(Action(REMOVE_LOCK, posixpath.join(root, "lock"), "the lock file is removed while it is still held"))
    if facts.remove_root:
        actions.append(Action(REMOVE_ROOT, root, "the install root is empty afterwards"))
    return tuple(actions)
