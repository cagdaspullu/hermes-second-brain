"""Where the Hermes skill adapter lives and how its text is read (shared by the adapter tests)."""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ADAPTER_ROOT = PROJECT_ROOT / "adapters" / "hermes"
SKILL_DIRECTORY = ADAPTER_ROOT / "skills" / "second-brain"
SKILL_FILE = SKILL_DIRECTORY / "SKILL.md"
ADAPTER_DOC = PROJECT_ROOT / "docs" / "HERMES_ADAPTER.md"

FRONT_MATTER_DELIMITER = "---"


def read_skill():
    return SKILL_FILE.read_text(encoding="utf-8")


def split_skill(text):
    """(front matter lines without the delimiters, body text) of a SKILL.md text."""
    lines = text.split("\n")
    if not lines or lines[0] != FRONT_MATTER_DELIMITER or FRONT_MATTER_DELIMITER not in lines[1:]:
        raise ValueError("the text does not start with a front matter block")
    end = lines.index(FRONT_MATTER_DELIMITER, 1)
    return lines[1:end], "\n".join(lines[end + 1 :])


def normalise_whitespace(text):
    return re.sub(r"\s+", " ", text).strip()
