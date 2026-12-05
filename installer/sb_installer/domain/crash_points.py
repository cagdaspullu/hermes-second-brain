"""Named crash points of the D6 transaction protocol, in protocol order. Used by the FaultPlan port."""

AFTER_LOCK = "after_lock"
AFTER_VERSION_BUILT = "after_version_built"
AFTER_VERIFY = "after_verify"
AFTER_JOURNAL = "after_journal"
AFTER_BACKUP = "after_backup"
AFTER_SKILL = "after_skill"
AFTER_BIN = "after_bin"
AFTER_CURRENT = "after_current"
AFTER_MANIFEST = "after_manifest"
AFTER_CLEANUP = "after_cleanup"

CRASH_POINTS = (AFTER_LOCK, AFTER_VERSION_BUILT, AFTER_VERIFY, AFTER_JOURNAL, AFTER_BACKUP, AFTER_SKILL, AFTER_BIN,
                AFTER_CURRENT, AFTER_MANIFEST, AFTER_CLEANUP)
