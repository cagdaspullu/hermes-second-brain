"""Policy for how the state directory may relate to the source root."""

from pathlib import PurePosixPath

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError


def state_overlaps_source(source_root, state_dir):
    """True when the state dir equals, lies under or contains the source root (canonical paths)."""
    source, state = PurePosixPath(source_root), PurePosixPath(state_dir)
    return source == state or source in state.parents or state in source.parents


def state_overlap_error():
    return SecondBrainError(
        ErrorCode.CONFIG_INVALID,
        "state.dir must not equal, lie under or contain source.root",
    )
