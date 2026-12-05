"""In-memory fakes for the ports owned by the use-case layer (no filesystem, no sqlite)."""

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.source_root import SourceFacts
from hermes_second_brain.usecases.ports import ConfigLocation


def valid_raw_config(**changes):
    raw = {"schema_version": 1, "source": {"root": "/notes"}}
    raw.update(changes)
    return raw


def readable_source(canonical_root="/notes", **changes):
    values = dict(
        canonical_root=canonical_root,
        exists=True,
        is_directory=True,
        readable=True,
        writable_by_process=False,
        mount_read_only=True,
    )
    values.update(changes)
    return SourceFacts(**values)


class FakeConfigSource:
    def __init__(
        self,
        raw=None,
        path="/etc/sb/config.toml",
        environment_consulted=False,
        default_state_dir="/state/default",
        read_error=None,
    ):
        self.raw = valid_raw_config() if raw is None else raw
        self.path = path
        self.environment_consulted = environment_consulted
        self.state_default = default_state_dir
        self.read_error = read_error
        self.located_with = []
        self.read_paths = []

    def locate(self, explicit_path):
        self.located_with.append(explicit_path)
        return ConfigLocation(self.path, self.environment_consulted)

    def read(self, path):
        self.read_paths.append(path)
        if self.read_error:
            raise self.read_error
        return self.raw

    def default_state_dir(self):
        return self.state_default


class UnconfiguredSource(FakeConfigSource):
    def locate(self, explicit_path):
        self.located_with.append(explicit_path)
        return ConfigLocation(None, True)


class FakeInspector:
    def __init__(self, facts=None, canonical_paths=None, overlap=False):
        self.facts = facts or readable_source()
        self.canonical_paths = canonical_paths or {}
        self.overlap = overlap
        self.inspected = []
        self.overlap_queries = []

    def inspect_source(self, root):
        self.inspected.append(root)
        return self.facts

    def canonicalize(self, path):
        return self.canonical_paths.get(path, path)

    def locations_overlap(self, source_root, state_dir):
        self.overlap_queries.append((source_root, state_dir))
        return self.overlap


def config_invalid(message="config file could not be read"):
    return SecondBrainError(ErrorCode.CONFIG_INVALID, message)
