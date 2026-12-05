import unittest

from fakes import (
    FakeConfigSource,
    FakeInspector,
    UnconfiguredSource,
    config_invalid,
    readable_source,
    valid_raw_config,
)
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.usecases.check_config import (
    STAGE_CONFIG,
    STAGE_SOURCE_ROOT,
    CheckConfig,
    CheckConfigRequest,
)


def check(source=None, inspector=None, config_path=None):
    use_case = CheckConfig(source or FakeConfigSource(), inspector or FakeInspector())
    return use_case.execute(CheckConfigRequest(config_path))


class NotConfiguredTest(unittest.TestCase):
    def test_reports_not_configured_without_touching_the_filesystem(self):
        inspector = FakeInspector()

        report = check(UnconfiguredSource(), inspector)

        self.assertFalse(report.configured)
        self.assertTrue(report.ok)
        self.assertIsNone(report.config)
        self.assertIsNone(report.source)
        self.assertEqual(inspector.inspected, [])

    def test_passes_the_explicit_path_to_the_config_source_and_reports_environment_consultation(self):
        source = UnconfiguredSource()

        report = check(source, config_path="/given.toml")

        self.assertEqual(source.located_with, ["/given.toml"])
        self.assertTrue(report.environment_consulted)


class ValidConfigTest(unittest.TestCase):
    def test_reports_the_effective_config_with_canonical_paths_and_source_facts(self):
        raw = valid_raw_config(source={"root": "/link/notes"}, state={"dir": "/link/state"})
        facts = readable_source(canonical_root="/real/notes")
        inspector = FakeInspector(facts, canonical_paths={"/link/state": "/real/state"})

        report = check(FakeConfigSource(raw), inspector)

        self.assertTrue(report.ok)
        self.assertTrue(report.configured)
        self.assertEqual(report.config_file, "/etc/sb/config.toml")
        self.assertEqual(report.config.source_root, "/real/notes")
        self.assertEqual(report.config.state_dir, "/real/state")
        self.assertIs(report.source, facts)
        self.assertEqual(inspector.inspected, ["/link/notes"])

    def test_uses_the_sources_default_state_dir_when_the_file_has_none(self):
        report = check(FakeConfigSource(default_state_dir="/xdg/state/second-brain"))

        self.assertEqual(report.config.state_dir, "/xdg/state/second-brain")
        self.assertEqual(dict(report.config.provenance)["state.dir"], "default")

    def test_carries_the_environment_consultation_flag(self):
        report = check(FakeConfigSource(environment_consulted=True))

        self.assertTrue(report.environment_consulted)


class ConfigStageFailureTest(unittest.TestCase):
    def assert_config_failure(self, report):
        self.assertFalse(report.ok)
        self.assertEqual(report.failure.stage, STAGE_CONFIG)
        self.assertIs(report.failure.error.code, ErrorCode.CONFIG_INVALID)
        self.assertIsNone(report.config)
        self.assertIsNone(report.source)

    def test_fails_when_the_source_cannot_read_the_file(self):
        inspector = FakeInspector()

        report = check(FakeConfigSource(read_error=config_invalid("config file not found")), inspector)

        self.assert_config_failure(report)
        self.assertEqual(report.failure.error.message, "config file not found")
        self.assertEqual(report.config_file, "/etc/sb/config.toml")
        self.assertEqual(inspector.inspected, [])

    def test_fails_when_the_structure_is_invalid(self):
        report = check(FakeConfigSource(valid_raw_config(surprise=1)))

        self.assert_config_failure(report)
        self.assertIn("surprise", report.failure.error.message)

    def test_fails_when_no_state_dir_is_set_and_no_default_exists(self):
        report = check(FakeConfigSource(default_state_dir=None))

        self.assert_config_failure(report)
        self.assertIn("state.dir", report.failure.error.message)


class SourceRootFailureTest(unittest.TestCase):
    def assert_source_failure(self, report, code=ErrorCode.CONFIG_INVALID):
        self.assertFalse(report.ok)
        self.assertEqual(report.failure.stage, STAGE_SOURCE_ROOT)
        self.assertIs(report.failure.error.code, code)
        self.assertIsNotNone(report.config)
        self.assertIsNotNone(report.source)

    def test_fails_closed_when_the_source_root_is_missing(self):
        facts = readable_source(canonical_root=None, exists=False, is_directory=False, readable=False)

        report = check(inspector=FakeInspector(facts))

        self.assert_source_failure(report)
        self.assertIn("does not exist", report.failure.error.message)
        self.assertEqual(report.config.source_root, "/notes")

    def test_fails_closed_when_the_source_root_is_not_a_directory(self):
        report = check(inspector=FakeInspector(readable_source(is_directory=False)))

        self.assert_source_failure(report)
        self.assertIn("not a directory", report.failure.error.message)

    def test_fails_closed_when_the_source_root_is_unreadable(self):
        report = check(inspector=FakeInspector(readable_source(readable=False)))

        self.assert_source_failure(report)
        self.assertIn("not readable", report.failure.error.message)

    def test_fails_closed_when_the_state_dir_equals_the_source_root(self):
        report = check(FakeConfigSource(valid_raw_config(state={"dir": "/notes"})))

        self.assert_source_failure(report)
        self.assertIn("state.dir", report.failure.error.message)

    def test_fails_closed_when_the_state_dir_lies_under_the_source_root(self):
        report = check(FakeConfigSource(valid_raw_config(state={"dir": "/notes/.state"})))

        self.assert_source_failure(report)

    def test_fails_closed_when_the_state_dir_contains_the_source_root(self):
        report = check(FakeConfigSource(valid_raw_config(state={"dir": "/"})))

        self.assert_source_failure(report)

    def test_compares_canonical_paths_so_a_symlinked_state_dir_inside_the_source_is_caught(self):
        raw = valid_raw_config(state={"dir": "/elsewhere/link"})
        inspector = FakeInspector(canonical_paths={"/elsewhere/link": "/notes/inside"})

        report = check(FakeConfigSource(raw), inspector)

        self.assert_source_failure(report)

    def test_fails_closed_when_the_adapter_reports_the_same_location_under_different_names(self):
        raw = valid_raw_config(state={"dir": "/Notes-alias"})
        inspector = FakeInspector(overlap=True)

        report = check(FakeConfigSource(raw), inspector)

        self.assert_source_failure(report)
        self.assertEqual(inspector.overlap_queries, [("/notes", "/Notes-alias")])

    def test_agent_mode_fails_closed_without_a_read_only_mount(self):
        raw = valid_raw_config(security={"mode": "agent"})
        for mount_read_only in (False, None):
            with self.subTest(mount_read_only=mount_read_only):
                inspector = FakeInspector(readable_source(mount_read_only=mount_read_only))

                report = check(FakeConfigSource(raw), inspector)

                self.assert_source_failure(report, ErrorCode.SOURCE_NOT_READ_ONLY)

    def test_agent_mode_passes_on_a_read_only_mount(self):
        raw = valid_raw_config(security={"mode": "agent"})

        report = check(FakeConfigSource(raw), FakeInspector(readable_source(mount_read_only=True)))

        self.assertTrue(report.ok)

    def test_reports_a_missing_source_before_the_agent_rule(self):
        raw = valid_raw_config(security={"mode": "agent"})
        facts = readable_source(canonical_root=None, exists=False, is_directory=False, readable=False, mount_read_only=None)

        report = check(FakeConfigSource(raw), FakeInspector(facts))

        self.assert_source_failure(report)

    def test_reports_the_layout_problem_before_the_agent_rule(self):
        raw = valid_raw_config(state={"dir": "/notes"}, security={"mode": "agent"})

        report = check(FakeConfigSource(raw), FakeInspector(readable_source(mount_read_only=False)))

        self.assert_source_failure(report)


class RequireTest(unittest.TestCase):
    def require(self, source, inspector=None):
        return CheckConfig(source, inspector or FakeInspector()).require(CheckConfigRequest(None))

    def test_returns_the_report_when_everything_checks_out(self):
        self.assertTrue(self.require(FakeConfigSource()).ok)

    def test_raises_the_failure_error(self):
        with self.assertRaises(SecondBrainError) as caught:
            self.require(FakeConfigSource(valid_raw_config(extra=1)))
        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)
        self.assertIn("extra", caught.exception.message)

    def test_raises_the_agent_mode_error_with_its_own_code(self):
        raw = valid_raw_config(security={"mode": "agent"})
        with self.assertRaises(SecondBrainError) as caught:
            self.require(FakeConfigSource(raw), FakeInspector(readable_source(mount_read_only=None)))
        self.assertIs(caught.exception.code, ErrorCode.SOURCE_NOT_READ_ONLY)

    def test_raises_config_invalid_when_no_config_can_be_found(self):
        with self.assertRaises(SecondBrainError) as caught:
            self.require(UnconfiguredSource())
        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)
        self.assertIn("no configuration found", caught.exception.message)
        self.assertIn("--config", caught.exception.message)


if __name__ == "__main__":
    unittest.main()
