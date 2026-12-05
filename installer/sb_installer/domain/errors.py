"""Error codes of the installer and the exit code each one maps to (INSTALLER_CONTRACT.md)."""

USAGE_EXIT = 2
REFUSED_EXIT = 3
FAILED_EXIT = 4
INCONSISTENT_EXIT = 5

ERROR_EXIT_CODES = {
    # 2: usage
    "usage_error": USAGE_EXIT,
    "skill_args_incomplete": USAGE_EXIT,
    # 3: refused, nothing changed
    "unsupported_platform": REFUSED_EXIT,
    "unsupported_python": REFUSED_EXIT,
    "no_interpreter": REFUSED_EXIT,
    "pip_missing": REFUSED_EXIT,
    "pip_too_old": REFUSED_EXIT,
    "path_invalid": REFUSED_EXIT,
    "wheel_not_found": REFUSED_EXIT,
    "wheel_name_invalid": REFUSED_EXIT,
    "checksum_missing": REFUSED_EXIT,
    "checksum_invalid": REFUSED_EXIT,
    "checksum_mismatch": REFUSED_EXIT,
    "checksums_malformed": REFUSED_EXIT,
    "checksums_unreadable": REFUSED_EXIT,
    "checksum_entry_missing": REFUSED_EXIT,
    "skill_checksum_missing": REFUSED_EXIT,
    "skill_checksum_mismatch": REFUSED_EXIT,
    "skill_source_invalid": REFUSED_EXIT,
    "skill_dir_invalid": REFUSED_EXIT,
    "skill_target_foreign": REFUSED_EXIT,
    "bin_dir_invalid": REFUSED_EXIT,
    "bin_target_foreign": REFUSED_EXIT,
    "root_invalid": REFUSED_EXIT,
    "root_overlaps_user_data": REFUSED_EXIT,
    "root_not_dedicated": REFUSED_EXIT,
    "bad_version_id": REFUSED_EXIT,
    "version_already_retained": REFUSED_EXIT,
    "orphan_version_dir": REFUSED_EXIT,
    "drift_present": REFUSED_EXIT,
    "options_changed": REFUSED_EXIT,
    "manifest_invalid": REFUSED_EXIT,
    "lock_busy": REFUSED_EXIT,
    "io_error": REFUSED_EXIT,
    "state_changed": REFUSED_EXIT,
    "no_rollback_target": REFUSED_EXIT,
    "backup_invalid": REFUSED_EXIT,
    # 4: failed, previous state restored
    "build_failed": FAILED_EXIT,
    "verify_failed": FAILED_EXIT,
    "step_failed": FAILED_EXIT,
    # 5: inconsistent, run recover
    "journal_present": INCONSISTENT_EXIT,
    "inconsistent_state": INCONSISTENT_EXIT,
    "journal_invalid": INCONSISTENT_EXIT,
}


def exit_code_for(code):
    return ERROR_EXIT_CODES[code]


class InstallerError(Exception):
    """A refusal or failure with a stable machine-readable code. Messages carry paths and counts only."""

    def __init__(self, code, message):
        exit_code_for(code)
        super().__init__(message)
        self.code = code
        self.message = message

    @property
    def exit_code(self):
        return exit_code_for(self.code)
