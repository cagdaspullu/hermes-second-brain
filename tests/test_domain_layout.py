import unittest

from hermes_second_brain.domain.errors import ErrorCode
from hermes_second_brain.domain.layout import state_overlap_error, state_overlaps_source


class StateOverlapPolicyTest(unittest.TestCase):
    def test_flags_state_equal_to_source(self):
        self.assertTrue(state_overlaps_source("/notes", "/notes"))

    def test_flags_state_inside_source(self):
        self.assertTrue(state_overlaps_source("/notes", "/notes/.state"))
        self.assertTrue(state_overlaps_source("/notes", "/notes/a/b/c"))

    def test_flags_state_containing_source(self):
        self.assertTrue(state_overlaps_source("/data/notes", "/data"))
        self.assertTrue(state_overlaps_source("/data/notes", "/"))

    def test_flags_a_root_source_because_every_state_dir_lies_under_it(self):
        self.assertTrue(state_overlaps_source("/", "/var/state"))

    def test_ignores_trailing_and_duplicate_slashes(self):
        self.assertTrue(state_overlaps_source("/notes/", "/notes//x/"))

    def test_accepts_siblings_even_when_one_name_prefixes_the_other(self):
        self.assertFalse(state_overlaps_source("/notes", "/notes-state"))
        self.assertFalse(state_overlaps_source("/data/notes", "/data/notes2"))
        self.assertFalse(state_overlaps_source("/srv/notes", "/var/state/second-brain"))

    def test_is_case_sensitive_on_canonical_strings(self):
        # Case aliases are caught by the adapter's identity fact, not by this pure string policy.
        self.assertFalse(state_overlaps_source("/Notes", "/notes"))


class StateOverlapErrorTest(unittest.TestCase):
    def test_is_a_config_invalid_error_naming_both_keys(self):
        error = state_overlap_error()

        self.assertIs(error.code, ErrorCode.CONFIG_INVALID)
        self.assertIn("state.dir", error.message)
        self.assertIn("source.root", error.message)


if __name__ == "__main__":
    unittest.main()
