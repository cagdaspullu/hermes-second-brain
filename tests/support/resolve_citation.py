"""Check a search result against the source file it cites (reused by later cards and the quality gate).

A citation is trustworthy only if the cited file exists below the source root, still has the SHA-256
the index recorded, and the excerpt is an exact substring of the cited lines (line endings normalised
to LF). The verdict says which of these failed; checks run in that order.
"""

import hashlib
import os
from dataclasses import dataclass

OK = "ok"
STALE_HASH = "stale_hash"
MISSING_FILE = "missing_file"
EXCERPT_MISMATCH = "excerpt_mismatch"


@dataclass(frozen=True)
class Citation:
    verdict: str
    detail: str

    @property
    def ok(self):
        return self.verdict == OK


def _is_safe_relative_path(path):
    components = path.split("/")
    return bool(path) and "\x00" not in path and not path.startswith("/") and all(c not in ("", "..") for c in components)


def _read_note(source_root, source_path):
    """The raw bytes of the cited note, or None if it is not a regular file below the root."""
    if not _is_safe_relative_path(source_path):
        return None
    path = os.path.join(source_root, *source_path.split("/"))
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as handle:
        return handle.read()


def _lines_of(raw):
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def _cited_text(raw, line_start, line_end):
    """The cited lines, each followed by its LF, or None when the range does not fit the file."""
    try:
        lines = _lines_of(raw)
    except UnicodeDecodeError:
        return None
    if type(line_start) is not int or type(line_end) is not int or not 1 <= line_start <= line_end <= len(lines):
        return None
    return "".join(line + "\n" for line in lines[line_start - 1 : line_end])


def resolve_citation(source_root, result):
    path = result["source_path"]
    raw = _read_note(source_root, path)
    if raw is None:
        return Citation(MISSING_FILE, f"{path!r} is not a note file below the source root")
    if hashlib.sha256(raw).hexdigest() != result["source_sha256"]:
        return Citation(STALE_HASH, f"{path} changed since it was indexed")
    cited = _cited_text(raw, result["line_start"], result["line_end"])
    excerpt = result["excerpt"]
    if cited is None or not excerpt or excerpt not in cited:
        return Citation(EXCERPT_MISMATCH, f"the excerpt is not in lines {result['line_start']}-{result['line_end']} of {path}")
    return Citation(OK, f"{path}:{result['line_start']}-{result['line_end']} confirmed")
