"""Requests, results and the one extra port of the processing use cases (plain frozen dataclasses, no behaviour).

`config_path` resolves like P1 (`--config`, `SECOND_BRAIN_CONFIG`, the default file); `None` means "not given".
No result ever holds the absolute source root or any note content: paths are root-relative source paths.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Protocol, Tuple

from sb_processing.domain.state import NoteStatus
from sb_processing.usecases.ports import StateStore


@dataclass(frozen=True)
class RefreshRequest:
    config_path: Optional[str] = None


@dataclass(frozen=True)
class RecoverRequest:
    config_path: Optional[str] = None


@dataclass(frozen=True)
class RebuildRequest:
    config_path: Optional[str] = None


@dataclass(frozen=True)
class ShowRequest:
    config_path: Optional[str] = None


@dataclass(frozen=True)
class MarkDoneRequest:
    config_path: Optional[str]
    source_path: str
    sha256: str


@dataclass(frozen=True)
class StatusCounts:
    pending: int
    done: int
    blocked: int
    missing: int

    @classmethod
    def of_state(cls, state):
        counts = state.counts()
        return cls(
            counts[NoteStatus.PENDING], counts[NoteStatus.DONE], counts[NoteStatus.BLOCKED], counts[NoteStatus.MISSING]
        )


@dataclass(frozen=True)
class RefreshResult:
    """`generation` is 0 when no state exists (an empty source never creates one); `directory_synced` is False only
    when the directory sync after a commit failed (the new state stands)."""

    changed: bool
    generation: int
    counts: StatusCounts
    transitions: Tuple  # sb_processing.domain.reconcile.Transition, in path order
    directory_synced: bool


class RecoveryAction(str, Enum):
    NONE = "none"
    RESTORED_FROM_PREVIOUS = "restored_from_previous"
    REBUILT_EMPTY = "rebuilt_empty"
    ABSENT = "absent"


@dataclass(frozen=True)
class RecoveryReport:
    action: RecoveryAction
    quarantined: Tuple[str, ...]
    removed_temporaries: Tuple[str, ...]


@dataclass(frozen=True)
class StateSummary:
    """What `show` sees. `root_matches` is None when there is no state; `generation` 0 and zero counts then."""

    present: bool
    generation: int
    counts: StatusCounts
    root_matches: Optional[bool]
    previous_present: bool


@dataclass(frozen=True)
class MarkDoneResult:
    generation: int
    directory_synced: bool


class StateStores(Protocol):
    """How a use case obtains the store of the configured state directory (the composition binds the file store)."""

    def open(self, state_dir: str, forbidden_roots: Tuple[str, ...]) -> StateStore:
        """A store for `state_dir`; it refuses (STATE_UNSAFE) a state directory inside or around a forbidden root."""
        ...
