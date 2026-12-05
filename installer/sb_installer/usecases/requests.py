"""Plain request models crossing the use-case boundary."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SkillRequest:
    source: str
    dir: str
    sha256: object = None


@dataclass(frozen=True)
class InstallRequest:
    wheel_path: str
    sha256: object
    checksums_path: object
    locations: object
    bin_link: bool
    skill: object
    dry_run: bool
    search_path: tuple = ()


@dataclass(frozen=True)
class StatusRequest:
    locations: object


@dataclass(frozen=True)
class RecoverRequest:
    locations: object


@dataclass(frozen=True)
class RollbackRequest:
    locations: object
    dry_run: bool


@dataclass(frozen=True)
class UninstallRequest:
    locations: object
    dry_run: bool
