"""Finds anything in a directory tree that is not plain Markdown data (code, links, execute bits, network or process words)."""

import re
import stat
from pathlib import Path

MARKDOWN_SUFFIX = ".md"
SHEBANG = "#!"
_CAPABILITY_WORD = re.compile(
    r"\b(import\s+(socket|subprocess|ctypes|urllib|http)|from\s+(socket|subprocess|ctypes|urllib|http)\b|os\.system|os\.popen|curl|wget|ssh|scp|eval\(|exec\()"
    r"|https?://",
    re.IGNORECASE,
)
_EXECUTE_BITS = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH


def _file_findings(root, path):
    name = path.relative_to(root).as_posix()
    if path.is_symlink():
        return [f"{name}: is a symbolic link"]
    if not path.is_file():
        return []
    if path.suffix != MARKDOWN_SUFFIX:
        return [f"{name}: not a Markdown file"]
    findings = [f"{name}: has an execute permission bit"] if path.stat().st_mode & _EXECUTE_BITS else []
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines[0].startswith(SHEBANG):
        findings.append(f"{name}: starts with a shebang")
    findings += [f"{name}:{number}: {match.group(0)}" for number, line in enumerate(lines, start=1) for match in _CAPABILITY_WORD.finditer(line)]
    return findings


def tree_findings(root):
    """Sorted human-readable findings for every file below `root`; an empty list means plain Markdown data only."""
    root = Path(root)
    return sorted(finding for path in root.rglob("*") for finding in _file_findings(root, path))
