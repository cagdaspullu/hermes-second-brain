"""Pure rules of the skill installation: constants, DIR text rules, overlap predicate and the install decision.

No input or output happens here. The use case observes the world through ports and hands the observations to these
functions. Messages are fixed text: they never carry the given path, an environment value or file contents.

Edit rule for the skill text, three steps: (1) edit the skill file of the Hermes adapter folder (the file the adapter tests
pin), (2) copy it byte for byte to src/hermes_second_brain/skill_data/SKILL.md, (3) update SKILL_SHA256 below. A test
(tests/lifecycle/test_wv2_skill_data.py) guards all three and names the exact paths in its failure message.
"""

import hashlib
import re
from pathlib import PurePosixPath

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

SKILL_SUBDIR = "second-brain"
SKILL_FILE = "SKILL.md"
SKILL_SHA256 = "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
SKILL_MAX_BYTES = 1024 * 1024

WARNING_CODE = "skill_installed_not_proof_of_host_loading"
WARNING_MESSAGE = "the skill file is installed; that does not prove a host loaded it"

ACTION_INSTALLED = "installed"
ACTION_UNCHANGED = "unchanged"
ACTION_WOULD_INSTALL = "would_install"
ACTION_WOULD_LEAVE_UNCHANGED = "would_leave_unchanged"

DECISION_INSTALL = "install"
DECISION_UNCHANGED = "unchanged"

# What an lstat of a path shows (the use case never follows a link).
KIND_ABSENT = "absent"
KIND_DIR = "dir"
KIND_SYMLINK = "symlink"
KIND_FILE = "file"
KIND_OTHER = "other"

# What the bounded no-follow read of the target shows: a regular file within the size bound, nothing, or anything else
# (link, directory, FIFO, device, oversize).
TARGET_ABSENT = "absent"
TARGET_REGULAR = "regular"
TARGET_OTHER = "other"

LABEL_INSTALL_ROOT = "install root"
LABEL_CONFIG_DIR = "config dir"
LABEL_STATE_DIR = "state dir"
LABEL_PYTHON_ENVIRONMENT = "python environment"

TEMP_NAME_PATTERN = re.compile(r"\.SKILL\.md\.tmp\.[0-9]+\.[0-9a-f]{8}")
_TOKEN_PATTERN = re.compile(r"[0-9a-f]{8}")


def _dir_invalid(message):
    return SecondBrainError(ErrorCode.SKILL_DIR_INVALID, message)


def _foreign(message):
    return SecondBrainError(ErrorCode.SKILL_TARGET_FOREIGN, message)


def validate_skill_dir_text(text):
    """DIR as given: non-empty, no NUL, UTF-8, absolute and normalised. `~` is never expanded, nothing is made absolute."""
    if not isinstance(text, str):
        raise _dir_invalid("the skill directory must be given as text")
    if text == "":
        raise _dir_invalid("the skill directory must not be empty")
    if "\x00" in text:
        raise _dir_invalid("the skill directory must not contain a NUL character")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise _dir_invalid("the skill directory must be valid UTF-8") from None
    if text.startswith("~"):
        raise _dir_invalid("the skill directory must be an absolute path; a home shorthand is never expanded")
    if not text.startswith("/"):
        raise _dir_invalid("the skill directory must be an absolute path; the working directory is never used")
    if text == "/":
        return text
    if "//" in text:
        raise _dir_invalid("the skill directory must not contain a doubled slash")
    if text.endswith("/"):
        raise _dir_invalid("the skill directory must not end with a slash")
    if any(segment in (".", "..") for segment in text.split("/")[1:]):
        raise _dir_invalid("the skill directory must not contain a . or .. segment")
    return text


def require_not_filesystem_root(text):
    if text == "/":
        raise _dir_invalid("the skill directory must not be the filesystem root")


def require_existing_plain_directory(kind):
    """DIR itself: an existing directory that is not a link (what lstat shows)."""
    if kind == KIND_DIR:
        return
    if kind == KIND_ABSENT:
        raise _dir_invalid("the skill directory does not exist")
    if kind == KIND_SYMLINK:
        raise _dir_invalid("the skill directory is a symbolic link; name the real directory")
    raise _dir_invalid("the skill directory is not a directory")


def skill_subdir_path(skill_dir):
    return str(PurePosixPath(skill_dir, SKILL_SUBDIR))


def skill_file_path(skill_dir):
    return str(PurePosixPath(skill_dir, SKILL_SUBDIR, SKILL_FILE))


def temp_file_name(pid, token):
    """`.SKILL.md.tmp.<pid>.<8 hex>`; the pid and the token come from the outside world, so they are checked."""
    if type(pid) is not int or pid < 1 or not isinstance(token, str) or _TOKEN_PATTERN.fullmatch(token) is None:
        raise ValueError("a temp file identity needs a positive integer pid and eight lowercase hex digits")
    name = f".{SKILL_FILE}.tmp.{pid}.{token}"
    if TEMP_NAME_PATTERN.fullmatch(name) is None:
        raise ValueError("malformed temp file name")
    return name


def temp_file_path(skill_dir, pid, token):
    return str(PurePosixPath(skill_dir, SKILL_SUBDIR, temp_file_name(pid, token)))


def within(path, base):
    """True when `path` equals `base` or lies below it (whole segments)."""
    return path == base or path.startswith(base.rstrip("/") + "/")


def protected_overlap(inspected, protected):
    """Label of the first protected location that any inspected real path is, or lies inside; None when there is none.

    `inspected` is (realpath(DIR), realpath(DIR/second-brain)); `protected` is a sequence of (label, real path).
    """
    for label, location in protected:
        if any(within(path, location) for path in inspected):
            return label
    return None


def require_no_overlap(inspected, protected):
    label = protected_overlap(inspected, protected)
    if label is not None:
        raise _dir_invalid(f"the skill directory is, or lies inside, the {label}; choose another directory")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def verify_packaged_bytes(data):
    """The packaged skill text must hash to SKILL_SHA256; anything else writes nothing."""
    if not isinstance(data, bytes) or sha256_hex(data) != SKILL_SHA256:
        raise SecondBrainError(ErrorCode.SKILL_INTEGRITY, "the packaged skill text does not match its recorded hash; nothing was written")
    return data


def decide_install(subdir_kind, target_state, target_sha256):
    """DECISION_INSTALL or DECISION_UNCHANGED from what was observed; raises when the state may not be touched.

    `subdir_kind` is the lstat kind of `<DIR>/second-brain`; `target_state` and `target_sha256` come from the bounded
    no-follow read of the target (the hash only for a regular file). An absent subdir means an absent target.
    """
    if subdir_kind == KIND_ABSENT:
        return DECISION_INSTALL
    if subdir_kind != KIND_DIR:
        raise _dir_invalid("the second-brain entry below the skill directory is not a plain directory")
    if target_state == TARGET_ABSENT:
        return DECISION_INSTALL
    if target_state == TARGET_REGULAR and target_sha256 == SKILL_SHA256:
        return DECISION_UNCHANGED
    raise _foreign("the skill file already exists with other content or of another kind; it was not replaced")


def decide_after_race(target_state, target_sha256):
    """A racing writer created the target between the check and the link: equal bytes are fine, anything else is foreign."""
    if target_state == TARGET_ABSENT:
        raise SecondBrainError(ErrorCode.IO_ERROR, "the skill file changed while it was being installed")
    return decide_install(KIND_DIR, target_state, target_sha256)


def action_for(decision, dry_run):
    if decision == DECISION_INSTALL:
        return ACTION_WOULD_INSTALL if dry_run else ACTION_INSTALLED
    return ACTION_WOULD_LEAVE_UNCHANGED if dry_run else ACTION_UNCHANGED
