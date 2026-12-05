"""Deterministic Markdown chunking (AD-6, docs/INDEX_CONTRACT.md 'Chunking')."""

import hashlib
from dataclasses import dataclass

MAX_CHUNK_CODE_POINTS = 1100
WINDOW_OVERLAP_CODE_POINTS = 140
WINDOW_CUT_SEARCH_FLOOR = 800  # a window may end early only after this many code points


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    text: str
    line_start: int  # 1-based, inclusive
    line_end: int  # 1-based, inclusive


class _NoteLines:
    """The note as lines; cuts the exact source text of a run of lines."""

    def __init__(self, lines):
        self._lines = lines
        self._joined = "\n".join(lines)
        self._starts = []
        offset = 0
        for line in lines:
            self._starts.append(offset)
            offset += len(line) + 1

    def text(self, first, last):
        return self._joined[self._starts[first] : self._starts[last] + len(self._lines[last])]

    def length(self, first, last):
        return self._starts[last] + len(self._lines[last]) - self._starts[first]

    def paragraph_spans(self):
        """(first, last) 0-based line indexes of each maximal run of non-blank lines."""
        spans = []
        first = None
        for index, line in enumerate(self._lines):
            if line.strip() == "":
                if first is not None:
                    spans.append((first, index - 1))
                    first = None
            elif first is None:
                first = index
        if first is not None:
            spans.append((first, len(self._lines) - 1))
        return spans


def _window_bounds(paragraph):
    """(start, end) code-point offsets of the overlapping windows of an over-long paragraph."""
    length = len(paragraph)
    start = 0
    while True:
        end = min(start + MAX_CHUNK_CODE_POINTS, length)
        if end < length:
            end = _end_after_last_whitespace(paragraph, start, end)
        yield start, end
        if end == length:
            return
        start = end - WINDOW_OVERLAP_CODE_POINTS


def _end_after_last_whitespace(paragraph, start, hard_end):
    for end in range(hard_end, start + WINDOW_CUT_SEARCH_FLOOR, -1):
        if paragraph[end - 1].isspace():
            return end
    return hard_end


def _window_pieces(paragraph, first_line):
    """(text, line_start, line_end) per window; first_line is the paragraph's 0-based first line."""
    for start, end in _window_bounds(paragraph):
        line_start = first_line + 1 + paragraph.count("\n", 0, start)
        line_end = first_line + 1 + paragraph.count("\n", 0, end - 1)
        yield paragraph[start:end], line_start, line_end


def _pieces(lines):
    """(text, line_start, line_end) in note order: packed paragraphs and windows."""
    pending = None  # (first, last) line indexes of the chunk being packed

    def packed(run):
        return lines.text(*run), run[0] + 1, run[1] + 1

    for first, last in lines.paragraph_spans():
        if lines.length(first, last) > MAX_CHUNK_CODE_POINTS:
            if pending:
                yield packed(pending)
                pending = None
            yield from _window_pieces(lines.text(first, last), first)
        elif pending and lines.length(pending[0], last) <= MAX_CHUNK_CODE_POINTS:
            pending = (pending[0], last)
        else:
            if pending:
                yield packed(pending)
            pending = (first, last)
    if pending:
        yield packed(pending)


def chunk_note(text):
    lines = _NoteLines(_normalise_line_endings(text).split("\n"))
    return tuple(
        Chunk(ordinal, piece_text, line_start, line_end)
        for ordinal, (piece_text, line_start, line_end) in enumerate(_pieces(lines))
    )


def _normalise_line_endings(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def make_chunk_id(source_path, ordinal, text):
    identity = f"{source_path}\0{ordinal}\0{text}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
