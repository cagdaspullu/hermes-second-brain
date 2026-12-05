import unittest

from hermes_second_brain.domain.config import MODES, validate_config
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

DEFAULT_STATE = "/home/u/.local/state/second-brain"


def minimal():
    return {"schema_version": 1, "source": {"root": "/notes"}}


def with_changes(**tables):
    raw = minimal()
    for key, value in tables.items():
        raw[key] = value
    return raw


def validate(raw, default_state_dir=DEFAULT_STATE):
    return validate_config(raw, default_state_dir)


class ValidConfigTest(unittest.TestCase):
    def test_minimal_config_gets_the_documented_defaults(self):
        config = validate(minimal())

        self.assertEqual(config.source_root, "/notes")
        self.assertEqual(config.state_dir, DEFAULT_STATE)
        self.assertEqual(config.scan.exclude, ())
        self.assertTrue(config.scan.use_default_excludes)
        self.assertEqual(config.mode, "standalone")

    def test_minimal_config_marks_defaults_and_file_values_in_provenance(self):
        provenance = dict(validate(minimal()).provenance)

        self.assertEqual(
            provenance,
            {
                "source.root": "file",
                "state.dir": "default",
                "scan.exclude": "default",
                "scan.use_default_excludes": "default",
                "security.mode": "default",
            },
        )

    def test_full_config_uses_every_value_from_the_file(self):
        raw = {
            "schema_version": 1,
            "source": {"root": "/notes"},
            "state": {"dir": "/var/sb"},
            "scan": {"exclude": ["drafts", "a/**/b"], "use_default_excludes": False},
            "security": {"mode": "agent"},
        }

        config = validate(raw)

        self.assertEqual(config.state_dir, "/var/sb")
        self.assertEqual(config.scan.exclude, ("drafts", "a/**/b"))
        self.assertFalse(config.scan.use_default_excludes)
        self.assertEqual(config.mode, "agent")
        self.assertEqual(set(dict(config.provenance).values()), {"file"})

    def test_modes_are_standalone_and_agent(self):
        self.assertEqual(set(MODES), {"standalone", "agent"})

    def test_a_configured_state_dir_needs_no_default(self):
        config = validate({**minimal(), "state": {"dir": "/x"}}, default_state_dir=None)

        self.assertEqual(config.state_dir, "/x")


class InvalidConfigTest(unittest.TestCase):
    def assert_rejected(self, raw, expected_key, default_state_dir=DEFAULT_STATE):
        with self.assertRaises(SecondBrainError) as caught:
            validate(raw, default_state_dir)
        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)
        self.assertIn(expected_key, caught.exception.message)

    def test_rejects_missing_or_wrong_schema_version(self):
        cases = (
            ({"source": {"root": "/n"}}, "schema_version"),
            ({"schema_version": 2, "source": {"root": "/n"}}, "schema_version"),
            ({"schema_version": 0, "source": {"root": "/n"}}, "schema_version"),
            ({"schema_version": "1", "source": {"root": "/n"}}, "schema_version"),
            ({"schema_version": 1.0, "source": {"root": "/n"}}, "schema_version"),
            ({"schema_version": True, "source": {"root": "/n"}}, "schema_version"),
        )
        for raw, key in cases:
            with self.subTest(raw=raw):
                self.assert_rejected(raw, key)

    def test_rejects_unknown_top_level_keys_and_tables(self):
        self.assert_rejected({**minimal(), "extra": 1}, "extra")
        self.assert_rejected({**minimal(), "network": {"enabled": True}}, "network")

    def test_rejects_unknown_keys_inside_known_tables(self):
        self.assert_rejected(with_changes(source={"root": "/n", "mirror": "/m"}), "source.mirror")
        self.assert_rejected(with_changes(state={"dir": "/s", "x": 1}), "state.x")
        self.assert_rejected(with_changes(scan={"include": []}), "scan.include")
        self.assert_rejected(with_changes(security={"mode": "agent", "x": 1}), "security.x")

    def test_rejects_a_table_that_is_not_a_table(self):
        for table in ("source", "state", "scan", "security"):
            with self.subTest(table=table):
                self.assert_rejected(with_changes(**{table: "text"}), table)

    def test_requires_source_table_and_root(self):
        self.assert_rejected({"schema_version": 1}, "source.root")
        self.assert_rejected(with_changes(source={}), "source.root")

    def test_rejects_relative_empty_non_string_or_nul_paths(self):
        for root in ("notes", "./notes", "", "~/notes", 5, ["/a"], "/a\x00b", True):
            with self.subTest(root=root):
                self.assert_rejected(with_changes(source={"root": root}), "source.root")
        for state in ("state", "", 5, "/a\x00b"):
            with self.subTest(state=state):
                self.assert_rejected(with_changes(state={"dir": state}), "state.dir")

    def test_rejects_a_missing_state_dir_when_no_default_can_be_derived(self):
        self.assert_rejected(minimal(), "state.dir", default_state_dir=None)

    def test_rejects_bad_mode(self):
        for mode in ("root", "", "AGENT", 1, True, ["agent"]):
            with self.subTest(mode=mode):
                self.assert_rejected(with_changes(security={"mode": mode}), "security.mode")

    def test_rejects_wrong_types_in_scan(self):
        self.assert_rejected(with_changes(scan={"exclude": "drafts"}), "scan.exclude")
        self.assert_rejected(with_changes(scan={"exclude": ["a", 3]}), "scan.exclude")
        self.assert_rejected(with_changes(scan={"exclude": {"a": 1}}), "scan.exclude")
        self.assert_rejected(with_changes(scan={"use_default_excludes": 1}), "scan.use_default_excludes")
        self.assert_rejected(with_changes(scan={"use_default_excludes": "yes"}), "scan.use_default_excludes")

    def test_rejects_unsafe_exclude_globs(self):
        unsafe = ("", "a" * 257, "a\x00b", "a\\b", "/abs", "!negated", "..", "a/../b", "../a", "a/..")
        for glob in unsafe:
            with self.subTest(glob=glob):
                self.assert_rejected(with_changes(scan={"exclude": [glob]}), "scan.exclude")

    def test_accepts_globs_at_the_limits(self):
        raw = with_changes(scan={"exclude": ["a" * 256] + ["x"] * 255, })

        self.assertEqual(len(validate(raw).scan.exclude), 256)

    def test_rejects_more_than_256_globs(self):
        self.assert_rejected(with_changes(scan={"exclude": ["x"] * 257}), "scan.exclude")

    def test_accepts_dots_inside_a_component(self):
        self.assertEqual(validate(with_changes(scan={"exclude": ["a..b", "...", ".hidden"]})).scan.exclude, ("a..b", "...", ".hidden"))

    def test_messages_escape_hostile_key_names(self):
        with self.assertRaises(SecondBrainError) as caught:
            validate({**minimal(), "bad\x1b[31mkey": 1})

        self.assertNotIn("\x1b", caught.exception.message)
        self.assertLess(len(caught.exception.message), 200)

    def test_messages_never_echo_rejected_values(self):
        with self.assertRaises(SecondBrainError) as caught:
            validate(with_changes(security={"mode": "TOPSECRETVALUE"}))

        self.assertNotIn("TOPSECRETVALUE", caught.exception.message)


if __name__ == "__main__":
    unittest.main()
