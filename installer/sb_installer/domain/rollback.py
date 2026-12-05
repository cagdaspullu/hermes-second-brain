"""Rollback (D7, R8): the manifest that results from going back one version, and the plan. Pure."""

import posixpath
from dataclasses import replace

from sb_installer.domain.plan import (ACQUIRE_LOCK, PRUNE_VERSION, REMOVE_BIN, REMOVE_DIR, SWAP_CURRENT, WRITE_MANIFEST)
from sb_installer.domain.report import Action


def build_rollback_manifest(previous):
    """The manifest after a rollback, built from the backed-up previous manifest.

    The old version becomes current, nothing is retained as previous, and every entry of the version the upgrade pruned is dropped:
    a verbatim copy would list a version that no longer exists and would show permanent drift.
    """
    keep = tuple(e for e in previous.entries if _belongs_to_current_state(previous, e))
    return replace(previous, previous_id=None, entries=keep)


def _belongs_to_current_state(previous, entry):
    if entry.is_external or entry.path == "current":
        return True
    return entry in previous.entries_of_version(previous.version_id)


def retained_version_agrees(current, previous):
    """True when `previous` (the backed-up manifest) is the retained version of `current` and both list it identically."""
    if current.previous_id is None or previous.version_id != current.previous_id:
        return False
    return set(current.entries_of_version(current.previous_id)) == set(previous.entries_of_version(previous.version_id))


def build_rollback_plan(root, from_id, to_id, skill_file, skill_action, skill_dir, remove_bin):
    """Actions in protocol order. `skill_action` is restore_skill or remove_skill (with `skill_file`), `skill_dir` is the directory
    to remove, `remove_bin` the bin link to remove; None leaves the step out."""
    actions = [Action(ACQUIRE_LOCK, posixpath.join(root, "lock"), "serialise installers with an exclusive flock")]
    if skill_action is not None:
        reason = "put back the SKILL.md of the previous version" if skill_action == "restore_skill" else "the upgrade created SKILL.md; remove it"
        actions.append(Action(skill_action, skill_file, reason))
    if skill_dir is not None:
        actions.append(Action(REMOVE_DIR, skill_dir, "the upgrade created the skill directory and it is empty"))
    if remove_bin is not None:
        actions.append(Action(REMOVE_BIN, remove_bin, "the upgrade created the bin link; remove it if it still points at the entry script"))
    actions.append(Action(SWAP_CURRENT, posixpath.join(root, "current"), f"point current back at {to_id}"))
    actions.append(Action(WRITE_MANIFEST, posixpath.join(root, "manifest.json"), "atomic replace of the manifest (commit point)"))
    actions.append(Action(PRUNE_VERSION, posixpath.join(root, "versions", from_id), "remove the version rolled back from if it still matches"))
    return tuple(actions)
