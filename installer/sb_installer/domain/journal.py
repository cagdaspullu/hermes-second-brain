"""The journal (schema 1): the record that makes an interrupted transaction recoverable. Pure; bytes in, bytes out."""

import json
import posixpath
import re
from dataclasses import dataclass, replace

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import is_txn_dir_name, is_version_dir_name, txn_temp_paths

SCHEMA_VERSION = 1
MAX_JOURNAL_BYTES = 1024 * 1024
MAX_VERSION_IDS = 8
MAX_TEMP_PATHS = 16
STEPS_BY_OPERATION = {
    "install": ("write_skill", "link_bin", "swap_current", "write_manifest"),
    "upgrade": ("write_skill", "link_bin", "swap_current", "write_manifest"),
    "rollback": ("write_skill", "link_bin", "swap_current", "write_manifest"),
    "uninstall": ("delete",),
}
_KEYS = {"schema_version", "txn", "operation", "from_id", "to_id", "steps", "temp_paths", "bin_link", "skill_dir", "skill_sha256",
         "skill_dir_created", "bin_link_created", "version_ids", "deleting"}
_HEX = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Step:
    name: str
    done: bool = False


@dataclass(frozen=True)
class Journal:
    """What a transaction intends to change; written before the first mutation.

    `bin_link` and `skill_dir` are the paths outside the root the transaction may touch (None: it touches neither).
    `*_created` say that an install or upgrade creates the link or the directory.
    """

    txn: str
    operation: str
    from_id: object
    to_id: object
    steps: tuple
    temp_paths: tuple
    bin_link: object
    skill_dir: object
    skill_sha256: object
    skill_dir_created: bool
    bin_link_created: bool
    version_ids: tuple
    deleting: bool = False

    def with_step_done(self, name):
        if name not in [step.name for step in self.steps]:
            raise ValueError(f"unknown step {name!r}")
        return replace(self, steps=tuple(Step(s.name, True) if s.name == name else s for s in self.steps))

    def with_deleting(self):
        return replace(self, deleting=True)


def new_journal(root, txn, operation, from_id, to_id, bin_link, skill_dir, skill_sha256, skill_dir_created, bin_link_created, version_ids):
    """A journal with nothing done yet; the temp paths follow from the txn id and the skill dir."""
    return Journal(txn=txn, operation=operation, from_id=from_id, to_id=to_id,
                   steps=tuple(Step(name) for name in STEPS_BY_OPERATION[operation]), temp_paths=txn_temp_paths(root, txn, skill_dir),
                   bin_link=bin_link, skill_dir=skill_dir, skill_sha256=skill_sha256, skill_dir_created=skill_dir_created,
                   bin_link_created=bin_link_created, version_ids=tuple(version_ids))


def journal_to_bytes(journal):
    document = {
        "schema_version": SCHEMA_VERSION, "txn": journal.txn, "operation": journal.operation, "from_id": journal.from_id,
        "to_id": journal.to_id, "steps": [{"name": s.name, "done": s.done} for s in journal.steps], "temp_paths": list(journal.temp_paths),
        "bin_link": journal.bin_link, "skill_dir": journal.skill_dir, "skill_sha256": journal.skill_sha256,
        "skill_dir_created": journal.skill_dir_created, "bin_link_created": journal.bin_link_created,
        "version_ids": list(journal.version_ids), "deleting": journal.deleting,
    }
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def journal_from_bytes(data, root):
    """Validate and parse journal.json for the install root `root`; anything unexpected is `journal_invalid` (exit 5)."""
    if len(data) > MAX_JOURNAL_BYTES:
        raise _invalid("it exceeds the size limit")
    document = _load(data)
    if set(document) != _KEYS or document["schema_version"] != SCHEMA_VERSION:
        raise _invalid("unknown or missing keys, or an unsupported schema_version")
    operation = document["operation"]
    if operation not in STEPS_BY_OPERATION:
        raise _invalid("unknown operation")
    journal = Journal(
        txn=_txn(document["txn"]), operation=operation, from_id=_optional_id(document["from_id"]), to_id=_optional_id(document["to_id"]),
        steps=_steps(document["steps"], operation), temp_paths=_paths(document["temp_paths"], MAX_TEMP_PATHS),
        bin_link=_optional_path(document["bin_link"]), skill_dir=_optional_path(document["skill_dir"]),
        skill_sha256=_optional_hex(document["skill_sha256"]), skill_dir_created=_flag(document["skill_dir_created"]),
        bin_link_created=_flag(document["bin_link_created"]), version_ids=_ids(document["version_ids"]), deleting=_flag(document["deleting"]))
    _check_consistency(journal, root)
    return journal


def _check_consistency(journal, root):
    if not set(journal.temp_paths) <= set(txn_temp_paths(root, journal.txn, journal.skill_dir)):
        raise _invalid("a temp path is not derived from the transaction id")
    operation = journal.operation
    if operation == "uninstall":
        if journal.to_id is not None or journal.from_id is None:
            raise _invalid("an uninstall needs a source version and no target")
    else:
        if journal.to_id is None or journal.deleting:
            raise _invalid("this operation needs a target version and cannot be deleting")
        if (operation == "install") != (journal.from_id is None):
            raise _invalid("a first install has no source version; every other operation has one")


def _load(data):
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise _invalid("it is not valid UTF-8 JSON") from None
    if not isinstance(document, dict):
        raise _invalid("it is not a JSON object")
    return document


def _txn(value):
    if not isinstance(value, str) or not is_txn_dir_name(value):
        raise _invalid("the transaction id is malformed")
    return value


def _optional_id(value):
    if value is None:
        return None
    if not isinstance(value, str) or not is_version_dir_name(value):
        raise _invalid("a version id is malformed")
    return value


def _ids(value):
    if not isinstance(value, list) or len(value) > MAX_VERSION_IDS:
        raise _invalid("version_ids must be a short list")
    return tuple(_optional_id(item) or _fail("a version id is missing") for item in value)


def _steps(value, operation):
    if not isinstance(value, list):
        raise _invalid("steps must be a list")
    steps = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"name", "done"} or not isinstance(item["done"], bool) or not isinstance(item["name"], str):
            raise _invalid("a step is malformed")
        steps.append(Step(item["name"], item["done"]))
    if [s.name for s in steps] != list(STEPS_BY_OPERATION[operation]):
        raise _invalid("the steps do not belong to the operation")
    return tuple(steps)


def _paths(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise _invalid("temp_paths must be a short list")
    return tuple(_path(item) for item in value)


def _optional_path(value):
    return None if value is None else _path(value)


def _path(value):
    if not isinstance(value, str) or not posixpath.isabs(value) or posixpath.normpath(value) != value:
        raise _invalid("a path is not a normalised absolute path")
    return value


def _optional_hex(value):
    if value is None:
        return None
    if not isinstance(value, str) or _HEX.fullmatch(value) is None:
        raise _invalid("a sha256 is not 64 lowercase hex digits")
    return value


def _flag(value):
    if not isinstance(value, bool):
        raise _invalid("a flag is not a boolean")
    return value


def _fail(reason):
    raise _invalid(reason)


def _invalid(reason):
    return InstallerError("journal_invalid", f"journal.json rejected: {reason}")
