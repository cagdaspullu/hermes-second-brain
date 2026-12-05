"""Error mapping of the file state store: every refusal is a `ProcessingError`, an OSError is STATE_IO with its errno NAME only."""

import contextlib
import errno

from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode


def unsafe(message):
    return ProcessingError(ProcessingErrorCode.STATE_UNSAFE, message)


def too_large(message):
    return ProcessingError(ProcessingErrorCode.STATE_TOO_LARGE, message)


def locked(message):
    return ProcessingError(ProcessingErrorCode.STATE_LOCKED, message)


def io_error(error):
    """STATE_IO from an OSError: the errno name only, never a path, an OS message or content."""
    name = errno.errorcode.get(error.errno, "UNKNOWN")
    return ProcessingError(ProcessingErrorCode.STATE_IO, f"the processing state could not be accessed: {name}")


@contextlib.contextmanager
def translating_os_errors():
    try:
        yield
    except OSError as error:
        raise io_error(error) from None
