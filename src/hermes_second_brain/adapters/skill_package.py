"""Packaged skill adapter: reads the skill text that ships inside this package. Read only, nothing else.

The bytes come from `importlib.resources`. Any failure to find or read them (missing resource, permission, a broken
installation) becomes a SkillPortError with fixed text; the use case turns it into its integrity failure.
"""

from importlib.resources import files

from hermes_second_brain.usecases.install_skill import SkillPortError

SKILL_DATA_PACKAGE = "hermes_second_brain.skill_data"
SKILL_RESOURCE = "SKILL.md"
UNREADABLE_MESSAGE = "the packaged skill text could not be read"


class PackagedSkill:
    def __init__(self, resource_files=None):
        self._files = files if resource_files is None else resource_files

    def read_skill(self):
        try:
            return self._files(SKILL_DATA_PACKAGE).joinpath(SKILL_RESOURCE).read_bytes()
        except Exception:
            raise SkillPortError(UNREADABLE_MESSAGE) from None
