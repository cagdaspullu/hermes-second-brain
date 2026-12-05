"""In-memory doubles for the install-skill use case tests (WV2-3). Standard library only.

Every port call is recorded, so a test can assert that a refusal made no mutating call and that no path other than
DIR, DIR/second-brain, the target and the temp name was ever named.
"""

import hashlib
import os
import re

from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.usecases.install_skill import SkillPortError, TargetRead

DIR = "/home/user/.hermes/skills"
SUBDIR = DIR + "/second-brain"
TARGET = SUBDIR + "/SKILL.md"
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
ADAPTER_SKILL = os.path.join(REPO_ROOT, "adapters", "hermes", "skills", "second-brain", "SKILL.md")
with open(ADAPTER_SKILL, "rb") as handle:
    GOOD_BYTES = handle.read()  # the real text: the use case checks the real constant
GOOD_SHA256 = hashlib.sha256(GOOD_BYTES).hexdigest()

PACKAGE_CALLS = ("read_skill",)
DIRECTORY_FACT_CALLS = ("lstat_kind", "realpath", "read_target")
LOCATION_CALLS = ("protected_locations",)
MUTATING_CALLS = ("make_dir", "create_temp", "link_no_clobber", "remove_file", "remove_empty_dir", "fsync_dir")
TEMP_PATH = re.compile(r"^" + re.escape(SUBDIR) + r"/\.SKILL\.md\.tmp\.[0-9]+\.[0-9a-f]{8}$")

PROTECTED = (
    (rules.LABEL_INSTALL_ROOT, "/home/user/.local/share/second-brain"),
    (rules.LABEL_CONFIG_DIR, "/home/user/.config/second-brain"),
    (rules.LABEL_STATE_DIR, "/home/user/.local/state/second-brain"),
    (rules.LABEL_PYTHON_ENVIRONMENT, "/opt/venv"),
)


class FakePackage:
    def __init__(self, data=GOOD_BYTES, error=None, journal=None):
        self.data = data
        self.error = error
        self.journal = journal
        self.calls = []

    def read_skill(self):
        self.calls.append(("read_skill", ()))
        if self.journal is not None:
            self.journal.append("read_skill")
        if self.error is not None:
            raise self.error
        return self.data


class FakeLocations:
    def __init__(self, protected=PROTECTED, error=None, journal=None):
        self.protected = protected
        self.error = error
        self.journal = journal
        self.calls = []

    def protected_locations(self):
        self.calls.append(("protected_locations", ()))
        if self.journal is not None:
            self.journal.append("protected_locations")
        if self.error is not None:
            raise self.error
        return list(self.protected)


class FakeDirectory:
    """A tiny filesystem: `entries` maps path -> (kind, bytes or None); `realpaths` maps path -> resolved path."""

    def __init__(self, entries=None, realpaths=None, race_target=None, race_vanish=False, fail_on=None, journal=None,
                 temp_identity=(4242, "0badc0de")):
        """`race_target`: (kind, data) that appears at the target when the no-clobber link is attempted (link reports EEXIST).

        `fail_on`: name -> exception, or name -> (exception, times) to fail only the first `times` calls.
        """
        self.entries = {DIR: (rules.KIND_DIR, None)}
        self.entries.update(entries or {})
        self.realpaths = dict(realpaths or {})
        self.race_target = race_target
        self.race_vanish = race_vanish
        self.fail_on = dict(fail_on or {})
        self.journal = journal
        self.temp_identity = temp_identity
        self.calls = []
        self.created_dirs = []

    # -- helpers for the tests ---------------------------------------------------------------------------------------
    def names(self):
        return [name for name, _ in self.calls]

    def mutating(self):
        return [call for call in self.calls if call[0] in MUTATING_CALLS]

    def paths_named(self):
        return {arg for _, args in self.calls for arg in args if isinstance(arg, str)}

    def leftover_temps(self):
        return [path for path in self.entries if path.startswith(SUBDIR + "/.SKILL.md.tmp.")]

    def _record(self, name, *args):
        self.calls.append((name, args))
        if self.journal is not None:
            self.journal.append(name)
        failure = self.fail_on.get(name)
        if failure is None:
            return
        if isinstance(failure, tuple):
            failure, remaining = failure
            if remaining <= 0:
                return
            self.fail_on[name] = (failure, remaining - 1)
        raise failure

    # -- the port ------------------------------------------------------------------------------------------------------
    def lstat_kind(self, path):
        self._record("lstat_kind", path)
        return self.entries.get(path, (rules.KIND_ABSENT, None))[0]

    def realpath(self, path):
        self._record("realpath", path)
        return self.realpaths.get(path, path)

    def read_target(self, path, max_bytes):
        self._record("read_target", path, max_bytes)
        kind, data = self.entries.get(path, (rules.KIND_ABSENT, None))
        if kind == rules.KIND_ABSENT:
            return TargetRead(rules.TARGET_ABSENT, None)
        if kind != rules.KIND_FILE or len(data) > max_bytes:
            return TargetRead(rules.TARGET_OTHER, None)
        return TargetRead(rules.TARGET_REGULAR, data)

    def new_temp_identity(self):
        self._record("new_temp_identity")
        return self.temp_identity

    def make_dir(self, path):
        self._record("make_dir", path)
        self.entries[path] = (rules.KIND_DIR, None)
        self.created_dirs.append(path)

    def create_temp(self, path, data):
        self._record("create_temp", path, data)
        self.entries[path] = (rules.KIND_FILE, data)

    def link_no_clobber(self, temp_path, target_path):
        self._record("link_no_clobber", temp_path, target_path)
        if self.race_target is not None:
            self.entries[target_path] = self.race_target
            return False
        if self.race_vanish:
            return False
        if target_path in self.entries:
            return False
        self.entries[target_path] = self.entries[temp_path]
        return True

    def remove_file(self, path):
        self._record("remove_file", path)
        self.entries.pop(path, None)

    def remove_empty_dir(self, path):
        self._record("remove_empty_dir", path)
        if any(other != path and other.startswith(path + "/") for other in self.entries):
            raise SkillPortError("directory not empty")
        self.entries.pop(path, None)

    def fsync_dir(self, path):
        self._record("fsync_dir", path)


def world_with_target(kind, data=None):
    """A directory fake whose DIR/second-brain is a plain directory holding a target of the given kind."""
    return FakeDirectory({SUBDIR: (rules.KIND_DIR, None), TARGET: (kind, data)})
