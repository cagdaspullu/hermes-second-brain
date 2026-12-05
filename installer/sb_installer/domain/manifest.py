"""The manifest (schema_version 1): every path the installer owns, with kind, hash or link target, and mode."""

import json
import posixpath
import re
from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.layout import BIN_NAME
from sb_installer.domain.tree import DIR, FILE, SYMLINK

SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 5 * 1024 * 1024
MAX_ENTRIES = 20000
SKILL_SUBDIR = "second-brain"
SKILL_FILE = "SKILL.md"

_ID = re.compile(r"[0-9a-z._+-]+")
_HEX = re.compile(r"[0-9a-f]{64}")
_MODE = re.compile(r"[0-7]{4}")
_KINDS = (FILE, SYMLINK, DIR)
_TOP_KEYS = {"schema_version", "package", "wheel", "version_id", "previous_id", "pip_version", "python_version", "root",
             "root_realpath_at_install", "options", "skill_dir_realpath_at_install", "entries"}
_ENTRY_KEYS = {FILE: {"path", "kind", "mode", "sha256"}, SYMLINK: {"path", "kind", "target"}, DIR: {"path", "kind", "mode"}}


@dataclass(frozen=True)
class Entry:
    """One managed path: relative to root, or absolute for paths outside root (bin link, skill file)."""

    path: str
    kind: str
    mode: object = None
    sha256: object = None
    target: object = None

    @property
    def is_external(self):
        return self.path.startswith("/")


@dataclass(frozen=True)
class SkillOption:
    dir: str
    sha256: str
    created_dir: bool


@dataclass(frozen=True)
class Manifest:
    package_name: str
    package_version: str
    wheel_file_name: str
    wheel_sha256: str
    version_id: str
    previous_id: object
    pip_version: str
    python_version: str
    root: str
    root_realpath_at_install: str
    bin_link: object
    skill: object
    skill_dir_realpath_at_install: object
    entries: tuple

    def absolute(self, entry):
        return entry.path if entry.is_external else posixpath.join(self.root, entry.path)

    def retained_ids(self):
        return tuple(i for i in (self.version_id, self.previous_id) if i is not None)

    def entries_of_version(self, version_id):
        prefix = f"versions/{version_id}"
        return tuple(e for e in self.entries if e.path == prefix or e.path.startswith(prefix + "/"))


def manifest_to_bytes(manifest):
    _check_entry_count(len(manifest.entries))
    document = {
        "schema_version": SCHEMA_VERSION,
        "package": {"name": manifest.package_name, "version": manifest.package_version},
        "wheel": {"file_name": manifest.wheel_file_name, "sha256": manifest.wheel_sha256},
        "version_id": manifest.version_id,
        "previous_id": manifest.previous_id,
        "pip_version": manifest.pip_version,
        "python_version": manifest.python_version,
        "root": manifest.root,
        "root_realpath_at_install": manifest.root_realpath_at_install,
        "options": {
            "bin_link": None if manifest.bin_link is None else {"path": manifest.bin_link},
            "skill": None if manifest.skill is None else {
                "dir": manifest.skill.dir, "sha256": manifest.skill.sha256, "created_dir": manifest.skill.created_dir},
        },
        "skill_dir_realpath_at_install": manifest.skill_dir_realpath_at_install,
        "entries": [_entry_to_dict(e) for e in sorted(manifest.entries, key=lambda e: e.path)],
    }
    data = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if len(data) > MAX_MANIFEST_BYTES:
        raise _invalid("the manifest would exceed the size limit")
    return data


def manifest_from_bytes(data):
    if len(data) > MAX_MANIFEST_BYTES:
        raise _invalid("the manifest exceeds the size limit")
    document = _load_object(data)
    _require_keys(document, _TOP_KEYS, "manifest")
    if document["schema_version"] != SCHEMA_VERSION:
        raise _invalid("unsupported schema_version")
    options = _object(document["options"], "options", {"bin_link", "skill"})
    entries_raw = document["entries"]
    if not isinstance(entries_raw, list):
        raise _invalid("entries must be a list")
    _check_entry_count(len(entries_raw))
    manifest = _build(document, options, tuple(_entry_from_dict(item) for item in entries_raw))
    _check_entry_paths(manifest)
    return manifest


def _build(document, options, entries):
    package = _object(document["package"], "package", {"name", "version"})
    wheel = _object(document["wheel"], "wheel", {"file_name", "sha256"})
    version_id = _plain_id(document["version_id"])
    previous_id = None if document["previous_id"] is None else _plain_id(document["previous_id"])
    if not _is_hex(wheel["sha256"]):
        raise _invalid("wheel sha256 is not 64 lowercase hex digits")
    bin_link = None if options["bin_link"] is None else _absolute(_object(options["bin_link"], "bin_link", {"path"})["path"])
    return Manifest(
        package_name=_text(package["name"]), package_version=_text(package["version"]),
        wheel_file_name=_text(wheel["file_name"]), wheel_sha256=wheel["sha256"],
        version_id=version_id, previous_id=previous_id,
        pip_version=_text(document["pip_version"]), python_version=_text(document["python_version"]),
        root=_absolute(document["root"]), root_realpath_at_install=_absolute(document["root_realpath_at_install"]),
        bin_link=bin_link, skill=_skill(options["skill"]),
        skill_dir_realpath_at_install=document["skill_dir_realpath_at_install"], entries=entries)


def _skill(raw):
    if raw is None:
        return None
    skill = _object(raw, "skill", {"dir", "sha256", "created_dir"})
    if not _is_hex(skill["sha256"]) or not isinstance(skill["created_dir"], bool):
        raise _invalid("skill option is malformed")
    return SkillOption(dir=_absolute(skill["dir"]), sha256=skill["sha256"], created_dir=skill["created_dir"])


def _entry_from_dict(item):
    if not isinstance(item, dict) or item.get("kind") not in _KINDS:
        raise _invalid("an entry has no valid kind")
    kind = item["kind"]
    _require_keys(item, _ENTRY_KEYS[kind], "entry")
    path = _text(item["path"])
    if kind == FILE:
        if not _is_hex(item["sha256"]):
            raise _invalid("a file entry needs a 64 digit sha256")
        return Entry(path, kind, _mode(item["mode"]), sha256=item["sha256"])
    if kind == SYMLINK:
        return Entry(path, kind, target=_text(item["target"]))
    return Entry(path, kind, _mode(item["mode"]))


def _entry_to_dict(entry):
    if entry.kind == FILE:
        return {"path": entry.path, "kind": FILE, "mode": entry.mode, "sha256": entry.sha256}
    if entry.kind == SYMLINK:
        return {"path": entry.path, "kind": SYMLINK, "target": entry.target}
    return {"path": entry.path, "kind": DIR, "mode": entry.mode}


def _check_entry_paths(manifest):
    seen = set()
    allowed_external = _allowed_external(manifest)
    for entry in manifest.entries:
        if entry.path in seen:
            raise _invalid("two entries have the same path")
        seen.add(entry.path)
        if entry.is_external:
            if entry.path not in allowed_external:
                raise _invalid("an entry names an absolute path that is not the bin link or the skill file")
        elif not _relative_path_allowed(entry.path, manifest.retained_ids()):
            raise _invalid("an entry path is outside current and the retained versions")
    _check_owned_links(manifest)


def _check_owned_links(manifest):
    """The links and files outside the versions are the ones the installer makes: nothing else can be named for removal."""
    if manifest.bin_link is not None and posixpath.basename(manifest.bin_link) != BIN_NAME:
        raise _invalid(f"the bin link is not named {BIN_NAME}")
    entry_script = posixpath.join(manifest.root, "current", "venv", "bin", BIN_NAME)
    skill_dir = None if manifest.skill is None else posixpath.join(manifest.skill.dir, SKILL_SUBDIR)
    expected = {"current": (SYMLINK, f"versions/{manifest.version_id}"), manifest.bin_link: (SYMLINK, entry_script),
                skill_dir: (DIR, None), None if skill_dir is None else posixpath.join(skill_dir, SKILL_FILE): (FILE, None)}
    for entry in manifest.entries:
        if entry.path in expected:
            kind, target = expected[entry.path]
            if entry.kind != kind or (target is not None and entry.target != target):
                raise _invalid(f"the entry {entry.path} is not what the installer makes there")


def _allowed_external(manifest):
    allowed = set()
    if manifest.bin_link:
        allowed.add(manifest.bin_link)
    if manifest.skill:
        skill_dir = posixpath.join(manifest.skill.dir, SKILL_SUBDIR)
        allowed.update({skill_dir, posixpath.join(skill_dir, SKILL_FILE)})
    return allowed


def _relative_path_allowed(path, retained_ids):
    parts = path.split("/")
    if any(part in ("", ".", "..") or "\x00" in part for part in parts):
        return False
    return parts == ["current"] or (len(parts) >= 2 and parts[0] == "versions" and parts[1] in retained_ids)


def _load_object(data):
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise _invalid("the manifest is not valid UTF-8 JSON") from None
    if not isinstance(document, dict):
        raise _invalid("the manifest is not a JSON object")
    return document


def _require_keys(document, keys, what):
    if not isinstance(document, dict) or set(document) != keys:
        raise _invalid(f"{what} must have exactly the keys {sorted(keys)}")


def _object(value, what, keys):
    _require_keys(value, keys, what)
    return value


def _text(value):
    if not isinstance(value, str) or not value:
        raise _invalid("a text field is missing or empty")
    return value


def _absolute(value):
    if not isinstance(value, str) or posixpath.normpath(value) != value or not posixpath.isabs(value):
        raise _invalid("a path field is not a normalised absolute path")
    return value


def _plain_id(value):
    if not isinstance(value, str) or _ID.fullmatch(value) is None or value in (".", ".."):
        raise _invalid("a version id is not a plain name")
    return value


def _mode(value):
    if not isinstance(value, str) or _MODE.fullmatch(value) is None:
        raise _invalid("a mode is not four octal digits")
    return value


def _is_hex(value):
    return isinstance(value, str) and _HEX.fullmatch(value) is not None


def _check_entry_count(count):
    if count > MAX_ENTRIES:
        raise _invalid(f"the manifest has more than {MAX_ENTRIES} entries")


def _invalid(reason):
    return InstallerError("manifest_invalid", f"manifest.json rejected: {reason}")
