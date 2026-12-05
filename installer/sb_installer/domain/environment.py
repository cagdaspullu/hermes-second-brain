"""Environment policy: which hosts the installer accepts. Facts are injected; nothing is read here."""

import re
from dataclasses import dataclass

from sb_installer.domain.errors import InstallerError

MIN_PIP = (22, 3)
PIP_HINT = "install pip>=22.3 for this interpreter (for example the distro package python3-pip)"


@dataclass(frozen=True)
class EnvironmentPolicy:
    min_python: tuple = (3, 12)
    require_posix: bool = True


@dataclass(frozen=True)
class EnvironmentFacts:
    os_name: str
    python_version: tuple
    interpreter: str
    pip_version: object


def check_environment(policy, facts, for_install=True):
    """Raise InstallerError for the first unmet requirement; return None when the host is accepted.

    Read-only commands (`for_install=False`) need neither an interpreter to run children nor pip.
    """
    if policy.require_posix and facts.os_name != "posix":
        raise InstallerError("unsupported_platform", "the installer supports POSIX systems only")
    if tuple(facts.python_version[:2]) < tuple(policy.min_python):
        raise InstallerError(
            "unsupported_python",
            f"the installer requires CPython {_dotted(policy.min_python)} or newer; this interpreter is {_dotted(facts.python_version)}",
        )
    if not for_install:
        return
    if not facts.interpreter:
        raise InstallerError("no_interpreter", "cannot determine the Python interpreter that runs the installer")
    _check_pip(facts.pip_version)


def _check_pip(pip_version):
    numbers = _leading_numbers(pip_version)
    if numbers is None:
        raise InstallerError("pip_missing", f"pip is not available for this interpreter; {PIP_HINT}")
    if numbers < MIN_PIP:
        raise InstallerError("pip_too_old", f"pip {pip_version} is older than 22.3; {PIP_HINT}")


def _leading_numbers(version):
    match = re.match(r"(\d+)\.(\d+)", version or "")
    return None if match is None else (int(match.group(1)), int(match.group(2)))


def _dotted(parts):
    return ".".join(str(part) for part in parts)
