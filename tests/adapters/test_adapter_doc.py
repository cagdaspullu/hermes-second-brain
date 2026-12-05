"""docs/HERMES_ADAPTER.md: what the adapter is, how a host operator installs and proves it, and what is not claimed."""

import re
import unittest

from .skill_files import ADAPTER_DOC, PROJECT_ROOT, normalise_whitespace
from .skill_policy import REQUIRED_CLAUSES, SEARCH_COMMAND, unknown_commands_and_flags

HEADINGS = (
    "## What the adapter is and is not",
    "## Install into a disposable test root",
    "## Host handshake runbook",
    "### Level 1: installed",
    "### Level 2: loaded",
    "### Level 3: called",
    "### Receipt template",
    "## Cleanup",
    "## Non-claims",
)
RECEIPT_FIELDS = (
    "Date (UTC):",
    "Hermes version (hermes --version):",
    "Disposable root label:",
    "Python version:",
    "SQLite version:",
    "Commands run:",
    "Outputs kept:",
    "Level 1 installed:",
    "Level 2 loaded:",
    "Level 3 called:",
    "Quote fidelity (excerpt in the final answer):",
    "Cleanup done:",
)
CODE_SPAN = re.compile(r"`([^`\n]+)`")
SECOND_BRAIN_INVOCATION = re.compile(r"^\"?[^ ]*second-brain\"? ")
LEVEL_FIELDS = ("Level 1 installed:", "Level 2 loaded:", "Level 3 called:")
QUOTE_FIELD = "Quote fidelity (excerpt in the final answer):"
REQUIRED_TEXT = (
    "HERMES_HOME=",
    "$HERMES_HOME/skills/second-brain/",
    "hermes gateway status",
    "backend: local",
    "hermes skills list",
    "sha256sum",
    "hermes chat --oneshot -q",
    "--format stream-json",
    "skill_view",
    "hermes sessions export",
    "resolve_citation",
    "hermes --version",
    "hermes <command> --help",
    "tool_use",
    "tool_result",
    "nonce",
)
# Assembled from parts so that this file does not itself contain a runnable lifecycle command.
GATEWAY_VERBS = ("restart", "start", "stop")
FORBIDDEN_TEXT = (
    *(" ".join(("hermes", "gateway", verb)) for verb in GATEWAY_VERBS),
    "systemctl",
    "launchctl",
    "hermes profile",
    "hermes -s second-brain",
    "--skills second-brain",
    " ".join(("git", "commit")),
    " ".join(("git", "push")),
)


def read_doc():
    return ADAPTER_DOC.read_text(encoding="utf-8")


class DocStructureTest(unittest.TestCase):
    def test_the_document_has_every_required_section_in_order(self):
        headings = [line for line in read_doc().split("\n") if line.startswith("## ") or line.startswith("### ")]

        self.assertEqual(headings, list(HEADINGS))

    def test_the_receipt_template_has_every_required_field_once(self):
        template = read_doc().split("### Receipt template")[1].split("## Cleanup")[0]

        for field in RECEIPT_FIELDS:
            with self.subTest(field=field):
                self.assertEqual(template.count(field), 1)

    def test_each_level_field_offers_the_three_outcomes_and_is_left_unfilled(self):
        template = read_doc().split("### Receipt template")[1].split("## Cleanup")[0]

        for field in LEVEL_FIELDS:
            with self.subTest(field=field):
                line = [line for line in template.split("\n") if field in line][0]
                self.assertTrue(line.rstrip().endswith("PASS / FAIL / NOT RUN"), line)


class DocQuoteFidelityTest(unittest.TestCase):
    def level_3(self):
        return normalise_whitespace(read_doc().split("### Level 3: called")[1].split("### Receipt template")[0])

    def test_level_3_requires_a_quoted_excerpt_to_match_the_returned_excerpt_verbatim(self):
        text = self.level_3()

        self.assertIn("If the final answer quotes an excerpt", text)
        self.assertIn("exactly the returned `excerpt`, character for character, line breaks included", text)
        self.assertIn("joined, normalized, paraphrased or restyled", text)

    def test_level_3_records_quote_fidelity_separately_from_the_citation_checks(self):
        text = self.level_3()

        self.assertIn("Record quote fidelity separately", text)
        self.assertIn("citation that resolves does not make an altered quote pass", text)

    def test_level_3_keeps_every_citation_source_hash_and_backend_check(self):
        text = self.level_3()

        for kept in ("resolve_citation", "source_sha256", "an exact substring of the lines", "sqlite-fts5", "nothing invented or altered"):
            with self.subTest(kept=kept):
                self.assertIn(kept, text)

    def test_the_receipt_has_a_quote_fidelity_field_that_is_left_unfilled(self):
        template = read_doc().split("### Receipt template")[1].split("## Cleanup")[0]

        line = [line for line in template.split("\n") if QUOTE_FIELD in line][0]
        self.assertTrue(line.rstrip().endswith("PASS / FAIL / NO QUOTE / NOT RUN"), line)

    def test_level_3_passes_only_when_quote_fidelity_passes_or_there_is_no_quote(self):
        self.assertIn("and quote fidelity PASS or NO QUOTE", self.level_3())

    def test_level_3_records_no_quote_when_the_final_answer_quotes_no_excerpt(self):
        self.assertIn("If the final answer quotes no excerpt, record NO QUOTE", self.level_3())


class DocClauseCountTest(unittest.TestCase):
    def test_the_document_states_the_number_of_required_skill_clauses_the_policy_enforces(self):
        count_word = {10: "ten", 11: "eleven", 12: "twelve"}[len(REQUIRED_CLAUSES)]

        self.assertIn(f"the front matter and the {count_word} required clauses", normalise_whitespace(read_doc()))


class DocContentTest(unittest.TestCase):
    def test_the_runbook_names_every_command_and_event_the_decision_requires(self):
        text = read_doc()

        for needle in REQUIRED_TEXT:
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_the_document_never_tells_the_operator_to_touch_the_gateway_a_profile_or_git(self):
        text = read_doc()

        for needle in FORBIDDEN_TEXT:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, text)

    def test_the_document_states_the_never_rules_in_words(self):
        text = normalise_whitespace(read_doc())

        for sentence in (
            "Never use the default or production profile",
            "Never restart or stop the Gateway",
            "Do not preload the skill with a command line option",
            "Do not put bot tokens in the disposable root",
        ):
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, text)

    def test_the_document_quotes_the_exact_search_command_of_the_skill(self):
        self.assertIn(SEARCH_COMMAND, read_doc())

    def test_every_second_brain_invocation_in_the_document_uses_an_existing_command_and_flags(self):
        invocations = [span.replace('"', "") for span in CODE_SPAN.findall(read_doc()) if SECOND_BRAIN_INVOCATION.match(span)]

        self.assertGreaterEqual(len(invocations), 3)
        for invocation in invocations:
            with self.subTest(invocation=invocation):
                self.assertEqual(unknown_commands_and_flags(invocation), [])

    def test_the_document_has_no_production_path_host_or_hash(self):
        text = read_doc()

        for pattern in (r"/home/", r"/srv/", r"/Users/", r"/root\b", r"\b[0-9a-f]{64}\b"):
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, text))
        for line in text.split("\n"):
            if "~/.hermes" in line:
                self.assertRegex(line, r"(?i)never|not")

    def test_the_document_says_the_adapter_is_not_a_security_boundary_and_the_mount_is(self):
        text = normalise_whitespace(read_doc())

        self.assertIn("not a security boundary", text)
        self.assertIn("read-only mount", text)

    def test_the_levels_are_recorded_separately(self):
        text = normalise_whitespace(read_doc())

        self.assertIn("Record each level separately", text)
        self.assertIn("A later level never stands in for an earlier one", text)


class DocClaimsNothingTest(unittest.TestCase):
    def test_the_non_claims_say_no_handshake_has_been_run(self):
        non_claims = normalise_whitespace(read_doc().split("## Non-claims")[1])

        self.assertIn("No Hermes host handshake has been run for this adapter", non_claims)
        self.assertIn("pre-1.0", non_claims)
        self.assertIn("not a CPython 3.12 or later result", non_claims)

    def test_no_sentence_claims_that_a_handshake_passed_or_was_verified(self):
        text = normalise_whitespace(read_doc())

        self.assertIsNone(re.search(r"(?i)handshake (has )?(passed|succeeded|was (run|verified|completed))", text))
        self.assertIsNone(re.search(r"(?i)verified on (a )?(real )?hermes", text))


class PointerTest(unittest.TestCase):
    def test_the_cli_contract_points_to_the_adapter_document_and_the_readme_does_not_name_it(self):
        # Owner decision B11 (2026-12-05): README.md is the only user-facing document and names no document under docs/.
        self.assertIn("HERMES_ADAPTER.md", (PROJECT_ROOT / "docs/CLI_CONTRACT_V1.md").read_text(encoding="utf-8"))
        self.assertNotIn("HERMES_ADAPTER.md", (PROJECT_ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertTrue((PROJECT_ROOT / "docs" / "HERMES_ADAPTER.md").is_file())


if __name__ == "__main__":
    unittest.main()
