"""WV2-5: docs/CLI_CONTRACT_V1.md documents `install-skill` and agrees with the presenter and the error table.

The frozen tests/test_cli_contract_doc.py keeps its exact-equality check of the exit table against the enum; this
module adds what is specific to the new command: the command row, the section, the JSON example (key order and values
equal to what the presenter prints), the exit rows, the warning code and the stated limits.
"""

import json
import os
import re
import unittest

from hermes_second_brain.adapters.json_presenter import JsonPresenter
from hermes_second_brain.adapters.text_presenter import TextPresenter
from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.usecases.install_skill import InstallSkillResponse, SkillWarning

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOC_PATH = os.path.join(REPO_ROOT, "docs", "CLI_CONTRACT_V1.md")
HEADING = "### install-skill"
NEXT_HEADING = "### Error document"
COMMAND_ROW_START = "| `second-brain install-skill --skill-dir DIR [--dry-run] [--json]` |"
EXAMPLE_FILE = "/home/owner/skills/second-brain/SKILL.md"
EXIT_ROW = re.compile(r"^\| (\d+) \| `([A-Z0-9_]+)` \|", re.MULTILINE)


def read_doc():
    with open(DOC_PATH, encoding="utf-8") as stream:
        return stream.read()


def flat(text):
    return " ".join(text.split())


def section():
    text = read_doc()
    return text[text.index(HEADING): text.index(NEXT_HEADING)]


def example_response():
    warning = SkillWarning(rules.WARNING_CODE, rules.WARNING_MESSAGE)
    return InstallSkillResponse("installed", False, EXAMPLE_FILE, rules.SKILL_SHA256, True, (warning,))


def json_blocks(text):
    blocks, position = [], 0
    while True:
        start = text.find("```json\n", position)
        if start < 0:
            return blocks
        end = text.index("\n```", start)
        blocks.append(text[start + len("```json\n"): end])
        position = end + 4


class CommandRowTest(unittest.TestCase):
    def test_the_command_row_exists_and_is_marked_implemented(self):
        rows = [line for line in read_doc().splitlines() if line.startswith(COMMAND_ROW_START)]

        self.assertEqual(len(rows), 1)
        self.assertIn("| implemented |", rows[0])
        self.assertNotIn("NOT implemented", rows[0])

    def test_the_flag_table_documents_the_new_flags(self):
        text = read_doc()
        flags = text[text.index("| Flag | Meaning |"): text.index("## Config file location")]

        for flag in ("`--skill-dir DIR`", "`--dry-run`", "`--json`", "`--config PATH`"):
            with self.subTest(flag=flag):
                self.assertIn(flag, flags)
        row = next(line for line in flags.splitlines() if line.startswith("| `--config PATH`"))
        self.assertIn("Not accepted by `install-skill`", row)

    def test_the_intro_names_the_command_and_no_text_says_index_is_the_only_writer(self):
        text = read_doc()
        intro = flat(text[: text.index("## Commands")])

        self.assertIn("`install-skill`", intro)
        self.assertNotRegex(flat(text), r"(?i)no write command|only (write )?command that writes? is `index`")


class SectionTest(unittest.TestCase):
    def test_the_section_sits_before_the_error_document_and_after_search(self):
        text = read_doc()

        self.assertLess(text.index("### `search`"), text.index(HEADING))
        self.assertLess(text.index(HEADING), text.index(NEXT_HEADING))

    def test_it_states_what_is_written_and_what_never_happens(self):
        text = flat(section())

        for phrase in (
            "exactly one file", "`<DIR>/second-brain/SKILL.md`", "never lists `DIR`", "never replaces a file", "never reads a config",
            "never runs Hermes", "never detects a Hermes directory", "no `--config`", "`SECOND_BRAIN_CONFIG`", "no `--force`",
            "no uninstall", "removal is manual", "packaged in the wheel",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_it_states_the_path_rules(self):
        text = flat(section())

        for phrase in (
            "absolute", "no `.` or `..` segment", "doubled or trailing slash", "`~` is never expanded", "working directory is never used",
            "not a symbolic link", "not `/`", "install root", "config dir", "state dir", "Python environment", "`sys.prefix`",
            "not a plain directory",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_it_names_the_four_actions(self):
        text = section()

        for action in (rules.ACTION_INSTALLED, rules.ACTION_UNCHANGED, rules.ACTION_WOULD_INSTALL, rules.ACTION_WOULD_LEAVE_UNCHANGED):
            with self.subTest(action=action):
                self.assertIn(f"`{action}`", text)

    def test_it_states_the_path_a_interplay_and_the_one_path_rule(self):
        text = flat(section())

        for phrase in (
            "Path A", "installer", "choose one path per skill dir", "`skill_target_foreign`", "identical bytes", "`unchanged`",
            "never reads or writes the installer manifest, journal or lock",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_it_states_the_limits_and_that_installation_is_not_proof_of_loading(self):
        text = flat(section())

        for phrase in (
            "custom `state.dir`", "installer `--prefix`", "not known to this command", "not proof", "does not prove a host loaded it",
            "no home", "same-user",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_the_warning_code_appears_with_its_message_and_for_every_success(self):
        text = flat(section())

        self.assertIn(f"`{rules.WARNING_CODE}`", text)
        self.assertIn(rules.WARNING_MESSAGE, text)
        for phrase in ("also for `unchanged`", "dry run"):
            self.assertIn(phrase, text)


class JsonExampleTest(unittest.TestCase):
    def success_example(self):
        blocks = [json.loads(block) for block in json_blocks(section()) if '"action"' in block]
        self.assertEqual(len(blocks), 1)
        return blocks[0]

    def test_the_example_has_the_keys_the_presenter_emits_in_the_same_order(self):
        printed = json.loads(JsonPresenter().install_skill(example_response()).stdout)

        self.assertEqual(list(self.success_example()), list(printed))
        self.assertEqual(list(self.success_example()), ["schema_version", "ok", "action", "dry_run", "skill_file", "sha256", "created_dir", "warnings"])

    def test_the_example_equals_the_presenter_output_value_for_value(self):
        printed = json.loads(JsonPresenter().install_skill(example_response()).stdout)

        self.assertEqual(self.success_example(), printed)

    def test_the_example_warning_has_code_then_message(self):
        warning = self.success_example()["warnings"][0]

        self.assertEqual(list(warning), ["code", "message"])
        self.assertEqual(warning["code"], rules.WARNING_CODE)

    def test_the_documented_text_output_equals_the_text_presenter_output(self):
        text = section()
        block = text[text.index("```text\n") + len("```text\n"): text.index("\n```", text.index("```text\n"))] + "\n"

        self.assertEqual(block, TextPresenter().install_skill(example_response()).stdout)

    def test_the_failure_document_is_the_existing_error_document(self):
        text = flat(section())

        self.assertIn("existing error document", text)
        self.assertIn("`error: <CODE>: <message>` on stderr", text)


class ExitRowTest(unittest.TestCase):
    def rows(self):
        return {int(match.group(1)): line for line in read_doc().splitlines() for match in [EXIT_ROW.match(line)] if match}

    def test_the_exit_rows_11_12_13_exist_and_name_the_command(self):
        rows = self.rows()

        for status, code in ((11, "SKILL_DIR_INVALID"), (12, "SKILL_TARGET_FOREIGN"), (13, "SKILL_INTEGRITY")):
            with self.subTest(status=status):
                self.assertIn(f"| {status} | `{code}` |", rows[status])
                self.assertIn("`install-skill`", rows[status])

    def test_the_io_error_row_names_install_skill(self):
        self.assertIn("`install-skill`", self.rows()[8])

    def test_the_section_gives_one_sentence_for_each_of_the_exit_codes_8_11_12_13(self):
        lines = [line for line in section().splitlines() if line.startswith("- Exit ")]

        self.assertEqual(len(lines), 4)
        for status, code in ((8, "IO_ERROR"), (11, "SKILL_DIR_INVALID"), (12, "SKILL_TARGET_FOREIGN"), (13, "SKILL_INTEGRITY")):
            with self.subTest(status=status):
                matching = [line for line in lines if line.startswith(f"- Exit {status} ")]
                self.assertEqual(len(matching), 1)
                self.assertIn(f"`{code}`", matching[0])
        self.assertIn("exit 70", flat(section()))
        self.assertIn("exit 2", flat(section()))


if __name__ == "__main__":
    unittest.main()
