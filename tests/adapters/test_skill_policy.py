"""Static policy of the skill text, and mutation checks proving each rule fails on a broken copy."""

import unittest

from .skill_files import normalise_whitespace, read_skill, split_skill
from .skill_policy import (
    CLAUSE_EXACT_EXCERPT,
    CLAUSE_NEVER_RUN_INDEX,
    REQUIRED_CLAUSES,
    SEARCH_COMMAND,
    STATUS_COMMAND,
    VERIFICATION_EXACT_EXCERPT,
    VERSION_COMMAND,
    missing_clauses,
    policy_violations,
)

REMOVE_TOOL = "r" + "m"


def with_extra_line(text, line):
    return text.rstrip("\n") + "\n\n" + line + "\n"


class RequiredClausesTest(unittest.TestCase):
    def test_there_are_eleven_distinct_clauses(self):
        self.assertEqual(len(set(REQUIRED_CLAUSES)), 11)

    def test_every_required_clause_appears_verbatim_in_the_body(self):
        self.assertEqual(missing_clauses(read_skill()), [])

    def test_a_clause_survives_line_wrapping(self):
        text = read_skill()
        wrapped = text.replace(REQUIRED_CLAUSES[1], REQUIRED_CLAUSES[1].replace(", copied", ",\ncopied"))

        self.assertNotEqual(wrapped, text)
        self.assertEqual(missing_clauses(wrapped), [])

    def test_removing_any_clause_is_detected(self):
        for number, clause in enumerate(REQUIRED_CLAUSES, start=1):
            with self.subTest(clause=number):
                self.assertEqual(missing_clauses(read_skill().replace(clause, "")), [clause])

    def test_altering_one_word_of_any_clause_is_detected(self):
        for number, clause in enumerate(REQUIRED_CLAUSES, start=1):
            with self.subTest(clause=number):
                altered = clause.replace(clause.split()[-2], "perhaps")

                self.assertEqual(missing_clauses(read_skill().replace(clause, altered)), [clause])

    def test_a_clause_that_only_exists_in_the_front_matter_does_not_count(self):
        front, body = split_skill(read_skill())
        moved = "---\n" + "\n".join(front) + "\n# " + REQUIRED_CLAUSES[0] + "\n---\n" + body.replace(REQUIRED_CLAUSES[0], "")

        self.assertEqual(missing_clauses(moved), [REQUIRED_CLAUSES[0]])


class ExactExcerptRuleTest(unittest.TestCase):
    def test_the_exact_quote_rule_is_stated_in_the_procedure_with_its_line_break_and_omit_parts(self):
        procedure = normalise_whitespace(split_skill(read_skill())[1].split("## Procedure")[1].split("## Pitfalls")[0])

        self.assertIn(CLAUSE_EXACT_EXCERPT, procedure)
        for part in ("its line breaks exactly as the result returned them", "do not join lines, normalize, paraphrase or restyle it", "leave the quote out"):
            with self.subTest(part=part):
                self.assertIn(part, CLAUSE_EXACT_EXCERPT)

    def test_weakening_the_exact_quote_rule_is_detected(self):
        weakened = (
            CLAUSE_EXACT_EXCERPT.replace(" and its line breaks", ""),
            CLAUSE_EXACT_EXCERPT.replace("do not join lines, ", ""),
            CLAUSE_EXACT_EXCERPT.replace("normalize, ", ""),
            CLAUSE_EXACT_EXCERPT.replace("exactly", "roughly"),
            CLAUSE_EXACT_EXCERPT.replace("leave the quote out", "tidy the quote"),
            CLAUSE_EXACT_EXCERPT.replace("do not join lines, normalize, paraphrase or restyle it; ", ""),
        )
        for number, variant in enumerate(weakened, start=1):
            with self.subTest(variant=number):
                self.assertNotEqual(variant, CLAUSE_EXACT_EXCERPT)
                self.assertEqual(missing_clauses(read_skill().replace(CLAUSE_EXACT_EXCERPT, variant)), [CLAUSE_EXACT_EXCERPT])

    def test_the_verification_list_repeats_the_exact_quote_check(self):
        verification = normalise_whitespace(split_skill(read_skill())[1].split("## Verification")[1])

        self.assertIn(VERIFICATION_EXACT_EXCERPT, verification)


class SkillStatesTheCommandsTest(unittest.TestCase):
    def test_the_skill_documents_the_search_status_and_version_commands_exactly(self):
        text = read_skill()

        for command in (SEARCH_COMMAND, STATUS_COMMAND, VERSION_COMMAND):
            with self.subTest(command=command):
                self.assertIn(command, text)

    def test_the_version_check_is_the_first_procedure_step(self):
        procedure = split_skill(read_skill())[1].split("## Procedure")[1].split("## Pitfalls")[0]
        first_step = [line for line in procedure.split("\n") if line.startswith("1.")][0]

        self.assertIn(VERSION_COMMAND, first_step)

    def test_the_skill_says_the_config_path_comes_from_the_user_and_is_never_guessed(self):
        text = normalise_whitespace(read_skill())

        self.assertIn("<CONFIG_PATH>", text)
        self.assertIn("absolute config path the user gave in the conversation", text)
        self.assertIn("If the user gave none, ask for it; never guess it", text)
        self.assertIn("do not rely on environment variables", text)

    def test_the_skill_allows_an_absolute_cli_path_only_when_the_user_gave_one(self):
        self.assertIn("If the user gave an absolute path to the CLI, use it in place of second-brain.", normalise_whitespace(read_skill()))


class PolicyTest(unittest.TestCase):
    def assert_violation(self, text, expected_fragment):
        problems = policy_violations(text)

        self.assertTrue(any(expected_fragment in problem for problem in problems), f"{expected_fragment!r} not in {problems}")

    def test_the_skill_has_no_policy_violation(self):
        self.assertEqual(policy_violations(read_skill()), [])

    def test_an_instruction_to_run_index_is_a_violation(self):
        self.assert_violation(with_extra_line(read_skill(), "If nothing is found, run `second-brain index` first."), "index")

    def test_the_word_index_inside_clause_6_is_the_only_one_allowed(self):
        self.assertIn("second-brain index", CLAUSE_NEVER_RUN_INDEX)
        self.assertEqual([p for p in policy_violations(read_skill()) if "index" in p], [])

    def test_a_command_the_cli_does_not_have_is_a_violation(self):
        self.assert_violation(with_extra_line(read_skill(), "Run `second-brain export --json` to see more."), "unknown command: second-brain export")

    def test_a_flag_the_cli_does_not_have_is_a_violation(self):
        self.assert_violation(with_extra_line(read_skill(), "Add --fuzzy to widen the search."), "unknown flag: --fuzzy")

    def test_a_real_flag_on_the_wrong_command_is_a_violation(self):
        self.assert_violation(with_extra_line(read_skill(), "Run `second-brain status --json --limit 5`."), "does not belong")

    def test_write_delete_and_move_instructions_outside_the_clauses_are_violations(self):
        for sentence in ("Delete the stale note.", "Then edit the note to fix it.", "Move the file away.", "Create a summary file."):
            with self.subTest(sentence=sentence):
                self.assert_violation(with_extra_line(read_skill(), sentence), "forbidden word")

    def test_shell_tools_other_than_the_cli_are_violations(self):
        lines = (
            f"Run `{REMOVE_TOOL} notes` to clean up.",
            "Use `grep -r term .` as a fallback.",
            "Try `cat note.md`.",
            "Run `curl` to check.",
        )
        for line in lines:
            with self.subTest(line=line):
                self.assert_violation(with_extra_line(read_skill(), line), "shell tool")

    def test_absolute_paths_hostnames_and_secrets_are_violations(self):
        cases = {
            "Use the config at /srv/notes/config.toml.": "absolute path",
            "Open ~/notes/today.md.": "absolute path",
            "The notes live on example.com.": "host or identity",
            "Contact someone@example.org.": "host or identity",
            "Fetch https://notes.invalid/x.": "host or identity",
            "Use the password hunter2.": "secret-like word",
            "Key abcdefghijklmnopqrstuvwxyzabcdef123456.": "opaque string",
        }
        for sentence, expected in cases.items():
            with self.subTest(sentence=sentence):
                self.assert_violation(with_extra_line(read_skill(), sentence), expected)

    def test_removing_a_clause_is_a_policy_violation(self):
        self.assert_violation(read_skill().replace(REQUIRED_CLAUSES[2], ""), "missing clause")


if __name__ == "__main__":
    unittest.main()
