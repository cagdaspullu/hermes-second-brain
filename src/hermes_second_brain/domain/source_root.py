"""Facts about the source root and the policy that decides whether it may be used."""

from dataclasses import dataclass

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

AGENT_MODE = "agent"


@dataclass(frozen=True)
class SourceFacts:
    canonical_root: object  # str, or None when the root does not exist
    exists: bool
    is_directory: bool
    readable: bool
    writable_by_process: bool  # advisory (os.access), never proof of safety
    mount_read_only: object  # True / False / None (signal unavailable)


def _invalid(detail):
    return SecondBrainError(ErrorCode.CONFIG_INVALID, f"source.root {detail}")


def ensure_source_usable(facts):
    if not facts.exists:
        raise _invalid("does not exist")
    if not facts.is_directory:
        raise _invalid("is not a directory")
    if not facts.readable:
        raise _invalid("is not readable")


def ensure_agent_mode_allowed(mode, facts):
    """Agent mode needs a read-only mount; an unknown signal fails closed like a writable mount."""
    if mode == AGENT_MODE and facts.mount_read_only is not True:
        raise SecondBrainError(
            ErrorCode.SOURCE_NOT_READ_ONLY,
            "security.mode 'agent' requires source.root to be on a read-only mount",
        )
