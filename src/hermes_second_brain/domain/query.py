"""Search query policy: validate user text, build the FTS5 MATCH expression, shape excerpt and score (AD-7).

Pure functions on values. The user's text is never passed to FTS5 as syntax: every term is folded
like the indexed text and quoted as an FTS5 string, so operators and special characters are literals.
"""

from dataclasses import dataclass

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.text_fold import fold_text

BACKEND_NAME = "sqlite-fts5"
DEFAULT_LIMIT = 10
MIN_LIMIT = 1
MAX_LIMIT = 50
MAX_QUERY_CODE_POINTS = 512
MAX_TERMS = 32
EXCERPT_CODE_POINTS = 600

_SURROGATES = range(0xD800, 0xE000)


@dataclass(frozen=True)
class Query:
    text: str  # the words as typed (not folded), joined by single spaces: what the response reports
    terms: tuple  # the whitespace-separated words, folded
    match_expression: str  # every term quoted as an FTS5 string, joined by spaces (implicit AND)


def _invalid(message):
    return SecondBrainError(ErrorCode.QUERY_INVALID, message)


def _has_forbidden_character(text):
    return any(character == "\x00" or ord(character) in _SURROGATES for character in text)


def _quoted(term):
    return '"' + term.replace('"', '""') + '"'


def parse_query(text):
    if len(text) > MAX_QUERY_CODE_POINTS:
        raise _invalid(f"the query is longer than {MAX_QUERY_CODE_POINTS} characters")
    if _has_forbidden_character(text):
        raise _invalid("the query contains a NUL or an invalid character")
    words = text.split()
    if not words:
        raise _invalid("the query is empty")
    if len(words) > MAX_TERMS:
        raise _invalid(f"the query has more than {MAX_TERMS} words")
    terms = tuple(fold_text(word) for word in words)
    return Query(" ".join(words), terms, " ".join(_quoted(term) for term in terms))


def require_limit(limit):
    if type(limit) is not int or not MIN_LIMIT <= limit <= MAX_LIMIT:
        raise _invalid(f"the limit must be an integer from {MIN_LIMIT} to {MAX_LIMIT}")
    return limit


def excerpt_of(chunk_text):
    return chunk_text[:EXCERPT_CODE_POINTS]


def score_of(rank):
    """Higher is better: the negated FTS5 bm25 rank, 9 significant digits, never -0.0."""
    return float(format(-rank, ".9g")) + 0.0
