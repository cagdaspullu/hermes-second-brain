"""Error vocabulary shared by every layer (the codes of the CLI v1 contract)."""

from enum import Enum


class ErrorCode(Enum):
    CONFIG_INVALID = "CONFIG_INVALID"
    FTS5_UNAVAILABLE = "FTS5_UNAVAILABLE"
    INDEX_MISSING = "INDEX_MISSING"
    INDEX_CORRUPT = "INDEX_CORRUPT"
    QUERY_INVALID = "QUERY_INVALID"
    IO_ERROR = "IO_ERROR"
    SOURCE_NOT_READ_ONLY = "SOURCE_NOT_READ_ONLY"
    INDEX_INCOMPLETE = "INDEX_INCOMPLETE"
    SKILL_DIR_INVALID = "SKILL_DIR_INVALID"
    SKILL_TARGET_FOREIGN = "SKILL_TARGET_FOREIGN"
    SKILL_INTEGRITY = "SKILL_INTEGRITY"
    INTERNAL_ERROR = "INTERNAL_ERROR"


_EXIT_CODES = {
    ErrorCode.CONFIG_INVALID: 3,
    ErrorCode.FTS5_UNAVAILABLE: 4,
    ErrorCode.INDEX_MISSING: 5,
    ErrorCode.INDEX_CORRUPT: 6,
    ErrorCode.QUERY_INVALID: 7,
    ErrorCode.IO_ERROR: 8,
    ErrorCode.SOURCE_NOT_READ_ONLY: 9,
    ErrorCode.INDEX_INCOMPLETE: 10,
    ErrorCode.SKILL_DIR_INVALID: 11,
    ErrorCode.SKILL_TARGET_FOREIGN: 12,
    ErrorCode.SKILL_INTEGRITY: 13,
    ErrorCode.INTERNAL_ERROR: 70,
}


def exit_code_for(code):
    return _EXIT_CODES[code]


class SecondBrainError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message
