"""Error vocabulary of the processing module (contract section 12). No exit codes: there is no CLI."""

from enum import Enum


class ProcessingErrorCode(str, Enum):
    STATE_CORRUPT = "STATE_CORRUPT"
    STATE_UNSUPPORTED = "STATE_UNSUPPORTED"
    STATE_ROOT_MISMATCH = "STATE_ROOT_MISMATCH"
    STATE_LOCKED = "STATE_LOCKED"
    STATE_UNSAFE = "STATE_UNSAFE"
    STATE_TOO_LARGE = "STATE_TOO_LARGE"
    STATE_IO = "STATE_IO"
    UNKNOWN_NOTE = "UNKNOWN_NOTE"
    NOT_PENDING = "NOT_PENDING"
    STALE_FINGERPRINT = "STALE_FINGERPRINT"


class ProcessingError(Exception):
    """A refusal with a stable code. Messages never carry note content, environment values or the source root."""

    def __init__(self, code, message):
        if type(code) is not ProcessingErrorCode:
            raise TypeError("code must be a ProcessingErrorCode")
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self):
        return f"{self.code.value}: {self.message}"


def state_corrupt(message):
    return ProcessingError(ProcessingErrorCode.STATE_CORRUPT, message)
