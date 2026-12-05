import unittest

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.source_root import (
    SourceFacts,
    ensure_agent_mode_allowed,
    ensure_source_usable,
)


def facts(**changes):
    values = dict(
        canonical_root="/notes",
        exists=True,
        is_directory=True,
        readable=True,
        writable_by_process=False,
        mount_read_only=True,
    )
    values.update(changes)
    return SourceFacts(**values)


class SourceUsableTest(unittest.TestCase):
    def test_accepts_a_readable_directory(self):
        ensure_source_usable(facts())

    def test_rejects_a_missing_root(self):
        self.assert_rejected(facts(canonical_root=None, exists=False, is_directory=False, readable=False), "does not exist")

    def test_rejects_a_root_that_is_not_a_directory(self):
        self.assert_rejected(facts(is_directory=False), "not a directory")

    def test_rejects_an_unreadable_root(self):
        self.assert_rejected(facts(readable=False), "not readable")

    def assert_rejected(self, source_facts, fragment):
        with self.assertRaises(SecondBrainError) as caught:
            ensure_source_usable(source_facts)
        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)
        self.assertIn("source.root", caught.exception.message)
        self.assertIn(fragment, caught.exception.message)

    def test_writability_by_the_process_does_not_make_a_root_unusable(self):
        ensure_source_usable(facts(writable_by_process=True))


class AgentModeRuleTest(unittest.TestCase):
    def test_agent_mode_requires_a_read_only_mount(self):
        ensure_agent_mode_allowed("agent", facts(mount_read_only=True))

    def test_agent_mode_fails_closed_when_the_mount_is_writable(self):
        self.assert_not_read_only(facts(mount_read_only=False))

    def test_agent_mode_fails_closed_when_the_signal_is_unavailable(self):
        self.assert_not_read_only(facts(mount_read_only=None))

    def assert_not_read_only(self, source_facts):
        with self.assertRaises(SecondBrainError) as caught:
            ensure_agent_mode_allowed("agent", source_facts)
        self.assertIs(caught.exception.code, ErrorCode.SOURCE_NOT_READ_ONLY)

    def test_standalone_mode_needs_no_read_only_mount(self):
        for mount_read_only in (True, False, None):
            with self.subTest(mount_read_only=mount_read_only):
                ensure_agent_mode_allowed("standalone", facts(mount_read_only=mount_read_only))


if __name__ == "__main__":
    unittest.main()
