"""Ports the use cases depend on. Concrete implementations live in adapters/; tests inject fakes.

Structural interfaces only (documented, not enforced at runtime):

FileSystem
    lstat(path) -> TreeEntry | None            kind/mode/link target, never follows links, no hashing
    hash_file(path, follow_symlinks=False)     sha256 hex of a regular file
    read_limited(path, limit, follow_symlinks=True) -> bytes   raises FileTooLargeError above `limit`
    observe_tree(path) -> list[TreeEntry]      recursive, hashes files, skips __pycache__ directories
    list_names(path) -> list[str] | None
    is_dir(path) -> bool                       follows links (a symlinked bin dir is fine)
    resolves(path) -> bool                     os.path.exists semantics (follows links)
    realpath(path) -> str                      containment/aliasing checks only
    make_dir(path, mode) / write_new_file(path, data, mode) / copy_file(src, dst, mode)   exclusive create
    symlink(target, path) / replace(src, dst) / remove_file(path) / remove_dir(path) / remove_tree(path)
    fsync_file(path) / fsync_dir(path)         every fsync goes through here so a fake can record the order

ProcessRunner
    create_venv(venv_dir, child) / install_wheel(venv_dir, requirements_path, child) -> None  (InstallerError on failure)
    run_installed(venv_dir, args, child) -> ProcessResult

LockPort.acquire(lock_path, diagnostic) -> handle with release(); raises InstallerError("lock_busy")
LockPort.is_held(lock_path) -> bool        optional read-only probe used by `status` (a lock without it is treated as never held)
HostPort.facts() -> EnvironmentFacts; HostPort.identity() -> (pid, host)
Clock.utc_stamp() -> str; RandomSource.hex(nbytes) -> str
"""

from dataclasses import dataclass

from sb_installer.domain.crash_points import CRASH_POINTS


class FileTooLargeError(Exception):
    """A file read through the filesystem port exceeded its size limit."""


@dataclass(frozen=True)
class ChildDirs:
    """Private, empty HOME and TMPDIR for child processes (created 0700 under the transaction's staging dir)."""

    home: str
    tmpdir: str


@dataclass(frozen=True)
class ProcessResult:
    returncode: int
    stdout: str


class FaultPlan:
    """Port that lets a test stop the installer at a named crash point. The default does nothing."""

    def reach(self, point):
        if point not in CRASH_POINTS:
            raise ValueError(f"unknown crash point {point!r}")
