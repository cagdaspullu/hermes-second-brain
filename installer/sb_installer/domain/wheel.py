"""Wheel file names and version ids."""

import re
from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError

PACKAGE_DISTRIBUTION = "hermes_second_brain"
PACKAGE_NAME = "hermes-second-brain"
ID_HEX_LENGTH = 12

_WHEEL = re.compile(r"(?P<dist>[A-Za-z0-9_]+)-(?P<version>[^-/\\]+)-py3-none-any\.whl")
_VERSION_ID = re.compile(r"[0-9a-z._+-]+")


@dataclass(frozen=True)
class WheelName:
    """The parts of `<dist>-<version>-py3-none-any.whl` the installer relies on."""

    distribution: str
    version: str
    file_name: str


def parse_wheel_file_name(file_name):
    match = _WHEEL.fullmatch(file_name)
    if match is None or match.group("dist") != PACKAGE_DISTRIBUTION:
        raise InstallerError("wheel_name_invalid", f"the wheel must be named {PACKAGE_DISTRIBUTION}-<version>-py3-none-any.whl")
    return WheelName(match.group("dist"), match.group("version"), file_name)


def make_version_id(version, wheel_sha256):
    version_id = f"{version}-{wheel_sha256[:ID_HEX_LENGTH]}"
    if _VERSION_ID.fullmatch(version_id) is None or version in ("", ".", ".."):
        raise InstallerError("bad_version_id", "the version id may contain only [0-9a-z._+-]")
    return version_id
