"""Configuration value objects and validation of the raw TOML mapping (schema v1)."""

from dataclasses import dataclass
from pathlib import PurePosixPath

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

SCHEMA_VERSION = 1
MODES = ("standalone", "agent")
DEFAULT_MODE = "standalone"
MAX_GLOB_CHARS = 256
MAX_GLOBS = 256
MAX_KEY_LABEL_CHARS = 64

PROVENANCE_FILE = "file"
PROVENANCE_DEFAULT = "default"

_TOP_LEVEL_KEYS = ("schema_version", "source", "state", "scan", "security")
_TABLE_KEYS = {
    "source": ("root",),
    "state": ("dir",),
    "scan": ("exclude", "use_default_excludes"),
    "security": ("mode",),
}


@dataclass(frozen=True)
class ScanSettings:
    exclude: tuple
    use_default_excludes: bool


@dataclass(frozen=True)
class Config:
    source_root: str
    state_dir: str
    scan: ScanSettings
    mode: str
    provenance: tuple  # ((field name, "file" | "default"), ...) in a fixed order


def _reject(message):
    raise SecondBrainError(ErrorCode.CONFIG_INVALID, message)


def _label(key):
    """Render a file-supplied key so it cannot carry control characters or flood a message."""
    return ascii(str(key))[1:-1][:MAX_KEY_LABEL_CHARS]


def _reject_unknown_keys(mapping, allowed, prefix):
    for key in mapping:
        if key not in allowed:
            _reject(f"unknown key '{prefix}{_label(key)}'")


def _check_schema_version(raw):
    if "schema_version" not in raw:
        _reject("schema_version is required")
    if type(raw["schema_version"]) is not int or raw["schema_version"] != SCHEMA_VERSION:
        _reject(f"schema_version must be the integer {SCHEMA_VERSION}")


def _table(raw, name):
    table = raw.get(name, {})
    if not isinstance(table, dict):
        _reject(f"{name} must be a table")
    _reject_unknown_keys(table, _TABLE_KEYS[name], f"{name}.")
    return table


def _absolute_path(value, key):
    valid = type(value) is str and "\x00" not in value and PurePosixPath(value).is_absolute()
    if not valid:
        _reject(f"{key} must be an absolute path string")
    return value


def _glob_problem(glob):
    if type(glob) is not str:
        return "must be a string"
    if glob == "":
        return "must not be empty"
    if len(glob) > MAX_GLOB_CHARS:
        return f"must be at most {MAX_GLOB_CHARS} characters"
    if "\x00" in glob:
        return "must not contain NUL"
    if "\\" in glob:
        return "must not contain a backslash"
    if glob.startswith(("/", "!")):
        return "must not start with '/' or '!'"
    if ".." in glob.split("/"):
        return "must not contain a '..' component"
    return None


def _exclude_globs(value):
    if not isinstance(value, list):
        _reject("scan.exclude must be a list of strings")
    if len(value) > MAX_GLOBS:
        _reject(f"scan.exclude must hold at most {MAX_GLOBS} globs")
    for index, glob in enumerate(value):
        problem = _glob_problem(glob)
        if problem:
            _reject(f"scan.exclude[{index}] {problem}")
    return tuple(value)


def _mode(value):
    if type(value) is not str or value not in MODES:
        _reject(f"security.mode must be one of: {', '.join(MODES)}")
    return value


def _flag(value, key):
    if type(value) is not bool:
        _reject(f"{key} must be true or false")
    return value


def _source_root(raw):
    source = _table(raw, "source")
    if "root" not in source:
        _reject("source.root is required")
    return _absolute_path(source["root"], "source.root")


def _state_dir(raw, default_state_dir):
    state = _table(raw, "state")
    if "dir" in state:
        return _absolute_path(state["dir"], "state.dir"), PROVENANCE_FILE
    if default_state_dir is None:
        _reject("state.dir is not set and no default state directory can be derived")
    return default_state_dir, PROVENANCE_DEFAULT


def _optional(table, key, convert, default):
    if key in table:
        return convert(table[key]), PROVENANCE_FILE
    return default, PROVENANCE_DEFAULT


def validate_config(raw, default_state_dir):
    """Turn the raw TOML mapping into a Config, or raise CONFIG_INVALID naming the offending key.

    `default_state_dir` is the absolute default, or None when it cannot be derived.
    """
    _reject_unknown_keys(raw, _TOP_LEVEL_KEYS, "")
    _check_schema_version(raw)
    source_root = _source_root(raw)
    state_dir, state_origin = _state_dir(raw, default_state_dir)
    scan = _table(raw, "scan")
    exclude, exclude_origin = _optional(scan, "exclude", _exclude_globs, ())
    defaults_flag, defaults_origin = _optional(
        scan, "use_default_excludes", lambda v: _flag(v, "scan.use_default_excludes"), True
    )
    mode, mode_origin = _optional(_table(raw, "security"), "mode", _mode, DEFAULT_MODE)
    return Config(
        source_root=source_root,
        state_dir=state_dir,
        scan=ScanSettings(exclude, defaults_flag),
        mode=mode,
        provenance=(
            ("source.root", PROVENANCE_FILE),
            ("state.dir", state_origin),
            ("scan.exclude", exclude_origin),
            ("scan.use_default_excludes", defaults_origin),
            ("security.mode", mode_origin),
        ),
    )
