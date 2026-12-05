"""backup.json (schema 1): the hashed index of everything a transaction copied before it changed anything."""

import json
import re
from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import is_txn_dir_name, is_version_dir_name
from sb_installer.domain.tree import FILE, SYMLINK

SCHEMA_VERSION = 1
MAX_RECORD_BYTES = 1024 * 1024
OPERATIONS = ("install", "upgrade", "rollback", "uninstall")
MANIFEST_ITEM, CURRENT_ITEM, SKILL_ITEM = "manifest.json", "current", "SKILL.md"
ITEM_KINDS = {MANIFEST_ITEM: FILE, CURRENT_ITEM: SYMLINK, SKILL_ITEM: FILE}
ITEM_SIZE_LIMITS = {MANIFEST_ITEM: 5 * 1024 * 1024, SKILL_ITEM: 1024 * 1024}
_KEYS = {"schema_version", "txn", "operation", "from_id", "to_id", "skill_owned_before", "skill_dir_created", "bin_link_created", "items"}
_FILE_KEYS = {"name", "kind", "sha256", "mode", "size"}
_LINK_KEYS = {"name", "kind", "target"}
_HEX = re.compile(r"[0-9a-f]{64}")
_MODE = re.compile(r"[0-7]{4}")


@dataclass(frozen=True)
class BackupItem:
    name: str
    kind: str
    sha256: object = None
    mode: object = None
    size: object = None
    target: object = None


@dataclass(frozen=True)
class BackupRecord:
    txn: str
    operation: str
    from_id: object
    to_id: object
    skill_owned_before: bool
    skill_dir_created: bool
    bin_link_created: bool
    items: tuple

    def item(self, name):
        return next((item for item in self.items if item.name == name), None)


def record_to_bytes(record):
    document = {
        "schema_version": SCHEMA_VERSION, "txn": record.txn, "operation": record.operation, "from_id": record.from_id, "to_id": record.to_id,
        "skill_owned_before": record.skill_owned_before, "skill_dir_created": record.skill_dir_created,
        "bin_link_created": record.bin_link_created, "items": [_item_to_dict(item) for item in record.items],
    }
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def record_from_bytes(data):
    """Parse and validate backup.json; anything unexpected is `backup_invalid` (exit 3)."""
    if len(data) > MAX_RECORD_BYTES:
        raise _invalid("it exceeds the size limit")
    document = _load(data)
    if set(document) != _KEYS or document["schema_version"] != SCHEMA_VERSION:
        raise _invalid("unknown or missing keys, or an unsupported schema_version")
    operation = document["operation"]
    if operation not in OPERATIONS:
        raise _invalid("unknown operation")
    record = BackupRecord(
        txn=_txn(document["txn"]), operation=operation, from_id=_optional_id(document["from_id"]), to_id=_optional_id(document["to_id"]),
        skill_owned_before=_flag(document["skill_owned_before"]), skill_dir_created=_flag(document["skill_dir_created"]),
        bin_link_created=_flag(document["bin_link_created"]), items=_items(document["items"]))
    _check_ids(record)
    return record


def _check_ids(record):
    if (record.operation == "install") != (record.from_id is None):
        raise _invalid("a first install has no source version; every other operation has one")
    if (record.operation == "uninstall") != (record.to_id is None):
        raise _invalid("only an uninstall has no target version")


def _items(value):
    if not isinstance(value, list) or len(value) > len(ITEM_KINDS):
        raise _invalid("items must be a short list")
    items = tuple(_item_from_dict(entry) for entry in value)
    if len({item.name for item in items}) != len(items):
        raise _invalid("two items have the same name")
    return items


def _item_from_dict(entry):
    if not isinstance(entry, dict) or entry.get("name") not in ITEM_KINDS or entry.get("kind") != ITEM_KINDS[entry["name"]]:
        raise _invalid("an item has an unknown name or the wrong kind")
    name, kind = entry["name"], entry["kind"]
    if kind == SYMLINK:
        if set(entry) != _LINK_KEYS or not isinstance(entry["target"], str) or not entry["target"]:
            raise _invalid("a link item needs exactly name, kind and a target")
        return BackupItem(name, kind, target=entry["target"])
    if set(entry) != _FILE_KEYS or not _is_hex(entry["sha256"]) or not _is_mode(entry["mode"]) or not _is_size(entry["size"], name):
        raise _invalid("a file item needs a sha256, a mode and a size within its limit")
    return BackupItem(name, kind, sha256=entry["sha256"], mode=entry["mode"], size=entry["size"])


def _item_to_dict(item):
    if item.kind == SYMLINK:
        return {"name": item.name, "kind": item.kind, "target": item.target}
    return {"name": item.name, "kind": item.kind, "sha256": item.sha256, "mode": item.mode, "size": item.size}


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
    if value is not None and (not isinstance(value, str) or not is_version_dir_name(value)):
        raise _invalid("a version id is malformed")
    return value


def _flag(value):
    if not isinstance(value, bool):
        raise _invalid("a flag is not a boolean")
    return value


def _is_hex(value):
    return isinstance(value, str) and _HEX.fullmatch(value) is not None


def _is_mode(value):
    return isinstance(value, str) and _MODE.fullmatch(value) is not None


def _is_size(value, name):
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= ITEM_SIZE_LIMITS[name]


def _invalid(reason):
    return InstallerError("backup_invalid", f"backup.json rejected: {reason}")
