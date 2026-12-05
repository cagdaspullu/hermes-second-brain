"""The command line the conformance tests run is read from the skill text itself, not retyped."""

import sys
import unittest

from .skill_command import CLI_PREFIX, command_argv, read_template
from .skill_policy import SEARCH_COMMAND, STATUS_COMMAND, VERSION_COMMAND


class SkillCommandTest(unittest.TestCase):
    def test_the_search_template_is_the_one_documented_in_the_skill(self):
        self.assertEqual(read_template("search"), SEARCH_COMMAND)

    def test_the_status_and_version_templates_are_read_from_the_skill(self):
        self.assertEqual(read_template("status"), STATUS_COMMAND)
        self.assertEqual(read_template("--version"), VERSION_COMMAND)

    def test_the_program_name_maps_to_the_module_entry_point(self):
        self.assertEqual(CLI_PREFIX[0], sys.executable)
        self.assertEqual(CLI_PREFIX[-2:], ["-m", "hermes_second_brain"])

    def test_the_search_argument_vector_keeps_the_double_dash_and_a_single_query_argument(self):
        argv = command_argv("search", config_path="/c/config.toml", query="two words")

        self.assertEqual(argv[len(CLI_PREFIX) :], ["search", "--json", "--config", "/c/config.toml", "--", "two words"])

    def test_the_optional_limit_is_added_only_when_given(self):
        argv = command_argv("search", config_path="/c/config.toml", query="q", limit=7)

        self.assertEqual(argv[len(CLI_PREFIX) :], ["search", "--json", "--config", "/c/config.toml", "--limit", "7", "--", "q"])

    def test_a_query_with_spaces_and_a_leading_dash_stays_one_argument(self):
        argv = command_argv("search", config_path="c.toml", query="-odd  query")

        self.assertEqual(argv[-2:], ["--", "-odd  query"])

    def test_status_and_version_vectors(self):
        self.assertEqual(command_argv("status", config_path="c.toml")[len(CLI_PREFIX) :], ["status", "--json", "--config", "c.toml"])
        self.assertEqual(command_argv("--version")[len(CLI_PREFIX) :], ["--version"])

    def test_a_command_the_skill_does_not_document_is_rejected(self):
        with self.assertRaises(LookupError):
            read_template("index")


if __name__ == "__main__":
    unittest.main()
