"""Resolve, validate and verify the configuration, including the read-only look at the source root."""

from dataclasses import dataclass, replace
from typing import Optional

from hermes_second_brain.domain.config import Config, validate_config
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.layout import state_overlap_error, state_overlaps_source
from hermes_second_brain.domain.source_root import SourceFacts, ensure_agent_mode_allowed, ensure_source_usable

STAGE_CONFIG = "config"
STAGE_SOURCE_ROOT = "source_root"

NO_CONFIG_MESSAGE = (
    "no configuration found: pass --config PATH, set SECOND_BRAIN_CONFIG, "
    "or create the default config file"
)


@dataclass(frozen=True)
class CheckConfigRequest:
    config_path: Optional[str] = None


@dataclass(frozen=True)
class ConfigFailure:
    stage: str
    error: SecondBrainError


@dataclass(frozen=True)
class ConfigReport:
    environment_consulted: bool
    config_file: Optional[str]
    config: Optional[Config] = None
    source: Optional[SourceFacts] = None
    failure: Optional[ConfigFailure] = None

    @property
    def configured(self):
        return self.config_file is not None

    @property
    def ok(self):
        return self.failure is None


class CheckConfig:
    def __init__(self, config_source, path_inspector):
        self._config_source = config_source
        self._inspector = path_inspector

    def execute(self, request):
        """Report on the configuration; problems are returned in the report, not raised."""
        location = self._config_source.locate(request.config_path)
        if location.path is None:
            return ConfigReport(location.environment_consulted, None)
        base = ConfigReport(location.environment_consulted, location.path)
        try:
            config = self._load(location.path)
        except SecondBrainError as error:
            return replace(base, failure=ConfigFailure(STAGE_CONFIG, error))
        return self._verify_source_root(base, config)

    def require(self, request):
        """Like execute, but a missing config or any failure is raised (fail closed)."""
        report = self.execute(request)
        if not report.configured:
            raise SecondBrainError(ErrorCode.CONFIG_INVALID, NO_CONFIG_MESSAGE)
        if report.failure:
            raise report.failure.error
        return report

    def _load(self, path):
        raw = self._config_source.read(path)
        return validate_config(raw, self._config_source.default_state_dir())

    def _verify_source_root(self, base, config):
        facts = self._inspector.inspect_source(config.source_root)
        effective = replace(
            config,
            source_root=facts.canonical_root or config.source_root,
            state_dir=self._inspector.canonicalize(config.state_dir),
        )
        report = replace(base, config=effective, source=facts)
        try:
            ensure_source_usable(facts)
            self._ensure_state_outside_source(effective)
            ensure_agent_mode_allowed(effective.mode, facts)
        except SecondBrainError as error:
            return replace(report, failure=ConfigFailure(STAGE_SOURCE_ROOT, error))
        return report

    def _ensure_state_outside_source(self, config):
        overlaps = state_overlaps_source(config.source_root, config.state_dir)
        if overlaps or self._inspector.locations_overlap(config.source_root, config.state_dir):
            raise state_overlap_error()
