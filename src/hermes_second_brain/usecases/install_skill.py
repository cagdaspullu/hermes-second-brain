"""Install the skill text packaged with this program into a directory the owner names.

The use case owns the order of the checks and of the write protocol; the ports below do the single filesystem or
package operations. It names only DIR (lstat and realpath), `<DIR>/second-brain`, the target below it and one temp
name, and it never lists a directory. Messages come from the domain rules or are fixed text.
"""

from dataclasses import dataclass
from typing import Optional, Protocol, Sequence, Tuple

from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

IO_FAILURE_MESSAGE = "the skill file could not be installed because of an input/output error; nothing else was changed"
INTEGRITY_UNREADABLE_MESSAGE = "the packaged skill text could not be read; nothing was written"
FACT_FAILURE_MESSAGE = "the skill directory could not be inspected because of an input/output error; nothing was written"


class SkillPortError(Exception):
    """A port could not do its single operation (permission, I/O, missing resource). The use case maps it to a code."""


@dataclass(frozen=True)
class TargetRead:
    """`state` is one of rules.TARGET_*; `data` holds the bytes only for a regular file within the size bound."""

    state: str
    data: Optional[bytes] = None


@dataclass(frozen=True)
class SkillWarning:
    code: str
    message: str


@dataclass(frozen=True)
class InstallSkillRequest:
    skill_dir: str
    dry_run: bool = False


@dataclass(frozen=True)
class InstallSkillResponse:
    action: str
    dry_run: bool
    skill_file: str
    sha256: str
    created_dir: bool
    warnings: Tuple[SkillWarning, ...]


class SkillPackage(Protocol):
    def read_skill(self) -> bytes:
        """The skill text packaged with the program (read only); SkillPortError when it cannot be read."""


class ProtectedLocations(Protocol):
    def protected_locations(self) -> Sequence[Tuple[str, str]]:
        """(label, resolved real path) of every location that must not hold the skill; locations that cannot be derived are left out."""


class SkillDirectory(Protocol):
    def lstat_kind(self, path: str) -> str:
        """rules.KIND_*: what lstat shows (a link is never followed)."""

    def realpath(self, path: str) -> str:
        """Non-strict resolved path."""

    def read_target(self, path: str, max_bytes: int) -> TargetRead:
        """Bounded read without following links and without blocking: absent, a regular file within the bound, or other."""

    def new_temp_identity(self) -> Tuple[int, str]:
        """(pid, eight lowercase hex digits) for the temp file name."""

    def make_dir(self, path: str) -> None:
        """Create one directory (mode 0o755 before umask); fails when it exists."""

    def create_temp(self, path: str, data: bytes) -> None:
        """Create the temp file exclusively (no links followed), write `data`, flush it to disk."""

    def link_no_clobber(self, temp_path: str, target_path: str) -> bool:
        """Hard-link the temp file to the target; False (and nothing changed) when the target already exists."""

    def remove_file(self, path: str) -> None:
        """Remove one file; an absent file is not an error."""

    def remove_empty_dir(self, path: str) -> None:
        """Remove one directory; fails when it is not empty."""

    def fsync_dir(self, path: str) -> None:
        """Flush the directory entry to disk."""


class InstallSkill:
    def __init__(self, package: SkillPackage, locations: ProtectedLocations, directory: SkillDirectory):
        self._package = package
        self._locations = locations
        self._directory = directory

    def execute(self, request: InstallSkillRequest) -> InstallSkillResponse:
        skill_dir = rules.validate_skill_dir_text(request.skill_dir)
        data = self._read_packaged_skill()
        self._require_usable_dir(skill_dir)
        subdir = rules.skill_subdir_path(skill_dir)
        target = rules.skill_file_path(skill_dir)
        subdir_kind = self._fact(self._directory.lstat_kind, subdir)
        target_state, target_sha = self._read_target(target) if subdir_kind == rules.KIND_DIR else (rules.TARGET_ABSENT, None)
        decision = rules.decide_install(subdir_kind, target_state, target_sha)
        created_dir = subdir_kind == rules.KIND_ABSENT
        if request.dry_run or decision == rules.DECISION_UNCHANGED:
            return self._response(decision, request.dry_run, target, created_dir)
        decision, created_dir = self._write(skill_dir, subdir, target, data, created_dir)
        return self._response(decision, request.dry_run, target, created_dir)

    def _read_packaged_skill(self):
        try:
            data = self._package.read_skill()
        except (SkillPortError, OSError, ImportError):
            raise SecondBrainError(ErrorCode.SKILL_INTEGRITY, INTEGRITY_UNREADABLE_MESSAGE) from None
        return rules.verify_packaged_bytes(data)

    def _require_usable_dir(self, skill_dir):
        rules.require_existing_plain_directory(self._fact(self._directory.lstat_kind, skill_dir))
        rules.require_not_filesystem_root(skill_dir)
        protected = self._fact(self._locations.protected_locations)
        inspected = (
            self._fact(self._directory.realpath, skill_dir),
            self._fact(self._directory.realpath, rules.skill_subdir_path(skill_dir)),
        )
        rules.require_no_overlap(inspected, protected)

    def _read_target(self, target):
        read = self._fact(self._directory.read_target, target, rules.SKILL_MAX_BYTES)
        if read.state == rules.TARGET_REGULAR and read.data is None:
            return rules.TARGET_OTHER, None
        if read.state == rules.TARGET_REGULAR:
            return rules.TARGET_REGULAR, rules.sha256_hex(read.data)
        return read.state, None

    @staticmethod
    def _fact(operation, *arguments):
        try:
            return operation(*arguments)
        except (SkillPortError, OSError):
            raise SecondBrainError(ErrorCode.IO_ERROR, FACT_FAILURE_MESSAGE) from None

    def _write(self, skill_dir, subdir, target, data, subdir_absent):
        """mkdir when absent; temp file; no-clobber link; unlink temp; fsync dir. Returns (decision, created_dir)."""
        directory = self._directory
        created_dir = False
        temp_path = None
        try:
            pid, token = directory.new_temp_identity()
            planned_temp = rules.temp_file_path(skill_dir, pid, token)
            if subdir_absent:
                directory.make_dir(subdir)
                created_dir = True
            temp_path = planned_temp  # from here on a temp file may exist and cleanup removes it
            directory.create_temp(temp_path, data)
            if not directory.link_no_clobber(temp_path, target):
                state, sha = self._read_target(target)
                decision = rules.decide_after_race(state, sha)
                directory.remove_file(temp_path)
                temp_path = None
                return decision, created_dir
            directory.remove_file(temp_path)
            temp_path = None
            directory.fsync_dir(subdir)
            return rules.DECISION_INSTALL, created_dir
        except SecondBrainError:
            self._clean_up(temp_path, subdir if created_dir else None)
            raise
        except (SkillPortError, OSError):
            self._clean_up(temp_path, subdir if created_dir else None)
            raise SecondBrainError(ErrorCode.IO_ERROR, IO_FAILURE_MESSAGE) from None
        except BaseException:
            self._clean_up(temp_path, subdir if created_dir else None)
            raise

    def _clean_up(self, temp_path, created_subdir):
        """Best effort: remove the temp file, then the directory this run created when it is empty."""
        for remove, path in ((self._directory.remove_file, temp_path), (self._directory.remove_empty_dir, created_subdir)):
            if path is None:
                continue
            try:
                remove(path)
            except (SkillPortError, OSError):
                pass

    @staticmethod
    def _response(decision, dry_run, target, created_dir):
        return InstallSkillResponse(
            action=rules.action_for(decision, dry_run),
            dry_run=dry_run,
            skill_file=target,
            sha256=rules.SKILL_SHA256,
            created_dir=created_dir,
            warnings=(SkillWarning(rules.WARNING_CODE, rules.WARNING_MESSAGE),),
        )
