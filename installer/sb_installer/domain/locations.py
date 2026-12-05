"""Where the installer lives and the user-owned directories it must never touch (D3, D4)."""

import posixpath
from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError

APP_DIR = "second-brain"


@dataclass(frozen=True)
class Locations:
    root: str
    bin_dir: str
    config_dir: str
    state_dir: str


def resolve_locations(environment, home, prefix=None, bin_dir=None):
    """XDG rules: an unset, empty or non-absolute XDG variable is ignored; `~` is never expanded."""
    _require_absolute(home, "the home directory")
    root = prefix if prefix is not None else _xdg(environment, "XDG_DATA_HOME", home, ".local/share")
    bin_path = bin_dir if bin_dir is not None else posixpath.join(home, ".local", "bin")
    _require_normalised(root, "the prefix")
    _require_normalised(bin_path, "the bin dir")
    return Locations(
        root=root,
        bin_dir=bin_path,
        config_dir=_xdg(environment, "XDG_CONFIG_HOME", home, ".config"),
        state_dir=_xdg(environment, "XDG_STATE_HOME", home, ".local/state"),
    )


def _xdg(environment, variable, home, fallback):
    value = environment.get(variable, "")
    base = value if posixpath.isabs(value) else posixpath.join(home, fallback)
    return posixpath.join(base, APP_DIR)


def _require_absolute(path, what):
    if not path or not posixpath.isabs(path):
        raise InstallerError("path_invalid", f"{what} must be an absolute path")


def _require_normalised(path, what):
    """The manifest records these paths and reads them back with the same rule: `..`, `.` and doubled or trailing slashes are refused."""
    _require_absolute(path, what)
    if posixpath.normpath(path) != path:
        raise InstallerError("path_invalid", f"{what} must be a normalised absolute path (no `..` or `.` segments, no doubled or trailing slash)")
