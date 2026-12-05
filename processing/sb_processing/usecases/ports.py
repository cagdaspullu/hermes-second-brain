"""Ports of the processing use cases (contract sections 6-9, 13). The state store speaks bytes and never decodes.

Decoding, validation and every decision stay in the domain and the use cases; the store only keeps two files
(current and previous generation), a lock, a quarantine area and the temporary files of an interrupted write.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ContextManager, Optional, Protocol, Tuple

CURRENT = "current"
PREVIOUS = "previous"


@dataclass(frozen=True)
class CommitResult:
    """`directory_synced` is False when the directory sync after the commit replace failed (the new state stands)."""

    directory_synced: bool


@dataclass(frozen=True)
class StoreListing:
    """File names only: regular `.state-*.tmp` files in the processing directory and everything in `quarantine/`."""

    temporaries: Tuple[str, ...]
    quarantine: Tuple[str, ...]


class StateSession(Protocol):
    """What the holder of the exclusive lock may do. Every failure is a `ProcessingError` (STATE_*)."""

    def read_current(self) -> Optional[bytes]: ...

    def read_previous(self) -> Optional[bytes]: ...

    def commit(self, new_bytes: bytes, previous_bytes: Optional[bytes]) -> CommitResult:
        """Write `previous_bytes` (the exact bytes of the valid current state, or None) to the previous generation,
        then `new_bytes` to the current state (the commit point is one atomic replace)."""
        ...

    def restore_previous(self, previous_bytes: bytes) -> CommitResult:
        """Write `previous_bytes` to the current state with the same durable write; the previous file is left as it is."""
        ...

    def quarantine(self, which: str) -> str:
        """Move the current (`CURRENT`) or previous (`PREVIOUS`) file into `quarantine/`; returns the new file name."""
        ...

    def remove_temporaries(self) -> Tuple[str, ...]:
        """Remove orphan `.state-*.tmp` regular files; returns the removed names, sorted."""
        ...


class StateStore(Protocol):
    """One store is bound to one state directory. Reads and listing take no lock and create nothing."""

    def read_current(self) -> Optional[bytes]: ...

    def read_previous(self) -> Optional[bytes]: ...

    def list_names(self) -> StoreListing: ...

    def exclusive(self) -> ContextManager[StateSession]:
        """Take the lock (STATE_LOCKED at once when it is held) and prepare the directory; release on exit."""
        ...
