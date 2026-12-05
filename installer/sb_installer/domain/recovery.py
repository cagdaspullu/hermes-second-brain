"""The recovery decision: journal + id of the committed manifest -> what recovery does. Pure; the table is the contract."""

from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError

ROLL_BACK = "roll_back"
ROLL_FORWARD = "roll_forward"
UNINSTALL_ROLL_BACK = "uninstall_roll_back"
UNINSTALL_ROLL_FORWARD = "uninstall_roll_forward"
INVALID = "journal_invalid"


@dataclass(frozen=True)
class RecoveryRow:
    """One row of the recovery table in INSTALLER_CONTRACT.md."""

    number: int
    operation: str
    found: str
    action: str
    resulting_state: str


RECOVERY_TABLE = (
    RecoveryRow(1, "install", "no manifest", ROLL_BACK, "nothing installed: bin link, skill file, current and the new version dir removed"),
    RecoveryRow(2, "install", "manifest id equals the target", ROLL_FORWARD, "the new install: journal, staging and backups cleaned up"),
    RecoveryRow(3, "upgrade", "manifest id equals the source", ROLL_BACK, "the previous version: skill, bin link and current restored, the new version dir removed"),
    RecoveryRow(4, "upgrade", "manifest id equals the target", ROLL_FORWARD, "the new version: older versions pruned, one backup kept"),
    RecoveryRow(5, "rollback", "manifest id equals the source", ROLL_BACK, "the version before the rollback: skill, bin link and current restored"),
    RecoveryRow(6, "rollback", "manifest id equals the target", ROLL_FORWARD, "the rolled-back version: the version rolled back from is pruned, no backup kept"),
    RecoveryRow(7, "uninstall", "deleting is false", UNINSTALL_ROLL_BACK, "the install intact: only journal, backup and staging debris removed"),
    RecoveryRow(8, "uninstall", "deleting is true, any manifest", UNINSTALL_ROLL_FORWARD, "uninstalled: the deletion is finished from the backed-up manifest"),
    RecoveryRow(9, "install, upgrade or rollback", "manifest id is neither source nor target", INVALID, "nothing deleted; exit 5"),
    RecoveryRow(10, "uninstall", "deleting is false and the manifest id is not the source", INVALID, "nothing deleted; exit 5"),
    RecoveryRow(11, "install", "a manifest that is not the target", INVALID, "nothing deleted; exit 5"),
)


@dataclass(frozen=True)
class Decision:
    action: str
    reason: str


def decide_recovery(journal, manifest_version_id):
    """`manifest_version_id` is the version id of the committed manifest, or None when there is no manifest."""
    if journal.operation == "uninstall":
        return _decide_uninstall(journal, manifest_version_id)
    if manifest_version_id == journal.to_id:
        return Decision(ROLL_FORWARD, f"the {journal.operation} had committed; finishing its cleanup")
    if manifest_version_id == journal.from_id:
        return Decision(ROLL_BACK, f"the {journal.operation} had not committed; restoring the previous state")
    raise InstallerError("journal_invalid", "the manifest names a version that is neither the source nor the target of the interrupted "
                                            f"{journal.operation}; nothing was changed")


def _decide_uninstall(journal, manifest_version_id):
    if journal.deleting:
        return Decision(UNINSTALL_ROLL_FORWARD, "the uninstall had started deleting; finishing it from the backed-up manifest")
    if manifest_version_id != journal.from_id:
        raise InstallerError("journal_invalid", "the manifest does not belong to the interrupted uninstall; nothing was changed")
    return Decision(UNINSTALL_ROLL_BACK, "the uninstall had not deleted anything; removing its journal and backup")
