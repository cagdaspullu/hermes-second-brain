"""docs/provenance/README.md: the usage document of the six commands and its non-claims (contract 2 and 1).

The approach follows tests/lifecycle/test_support_docs.py: required headings and sentences are pinned, and a
wording check proves that no sentence claims support, release, safety or ownership except in negated form. The
check itself is tested with sentences that must pass and sentences that must be caught. Standard library only.
"""

import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest

from sb_provenance import cli, limits, manifest, sample, textscan
from sbprovenance import REPO_ROOT
from sbprovenance.tree_support import TD_SCRIPT

README_PATH = os.path.join(REPO_ROOT, "docs", "provenance", "README.md")
CONTRACT_PATH = os.path.join(REPO_ROOT, "docs", "provenance", "TOOL_CONTRACT.md")

TITLE = "# sb_provenance: usage"
HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. Invocation",
    "## 3. The commands and what each output contains",
    "## 4. Comparing a host run with a sandbox run",
    "## 5. Verifying tree_digest with the GNU recipe TD",
    "## 6. Running classify-check",
    "## 7. Reading rules",
    "## 8. Evidence labelling",
    "## 9. Non-claims",
)
COMMAND_HEADINGS = ("### manifest", "### inventory", "### textscan", "### classify-check", "### similarity", "### sample")
INVOCATION = "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=provenance python3 -B -W error -m sb_provenance COMMAND ..."
FLAGS = ("--out", "--bundle", "--terms-file", "--scan", "--classification", "--subject", "--reference")
LIMIT_SENTENCES = (limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR, limits.LIM_SIMILARITY, limits.LIM_SAMPLE)
NON_CLAIMS = (
    "This document makes no support claim and no release claim.",
    "Nothing in this tool or in its outputs says that code is safe, approved or cleared, and nothing says who owns it.",
    "No LICENSE or NOTICE file is created by these tools, and nothing in this tree is licensed by running them.",
    "MIT is only a recorded owner preference until the owner finalizes it after the review.",
    "This is not a legal opinion.",
    "No support claim is made for any interpreter, operating system or host.",
    "No release claim is made; this tool does not build, sign, publish or deploy anything.",
    "Nothing is licensed by this tool or by this document, and no LICENSE or NOTICE file is created.",
    "Nothing is declared safe, approved, cleared or certified, and no statement is made about who owns the code.",
)
GUARDED_WORDS = ("supported", "certified", "safe", "approved", "owned", "cleared", "licensed")
CLAIM_WORDS = ("support", "supports", "release", "released")
ALLOWED_RELEASE_PHRASES = ("release blocker", "release bundle")
NEGATION = re.compile(r"\b(?:no|not|nothing|never|none|neither|nor|cannot|without)\b|n't", re.IGNORECASE)
# The result keys of each command that the README names; the contract fixes the keys of inventory and similarity.
INVENTORY_KEYS = ("pyproject", "imports", "license_named_files", "manifest_summary", "bundle")
INVENTORY_ENVIRONMENT = ("interpreter", "import_classification", "distributions", "build_tools", "vendored_distributions")
SIMILARITY_KEYS = ("exact", "normalized", "parameters", "references", "subject", "common_dropped", "pairs_flagged",
                   "top_pairs", "per_subject_max")
ENVELOPE_KEYS = ("schema", "command", "tool_version", "limits", "inputs", "result", "environment", "content_digest")
EVIDENCE_LABELS = ("sandbox, CPython 3.11.18", "host, <interpreter version>")
FORBIDDEN_TEXT = ("/home/", "/srv/", "/agent-output", "/workspace", ".hermes", "HERMES_HOME", "\t", "\r")


def squeeze(text):
    return " ".join(text.split())


def read_readme():
    with open(README_PATH, "rb") as handle:
        return handle.read().decode("utf-8")


def prose_sentences(text):
    """The sentences of the prose of a Markdown text: fenced blocks are left out, every line and every `;` or `.` ends one."""
    found, fenced = [], False
    for line in text.split("\n"):
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced or not line.strip() or line.startswith("#"):
            continue
        line = re.sub(r"^\s*[-*]\s+", "", line)
        found.extend(part.strip() for part in re.split(r"(?<=[.;!?])\s+|;\s+", line) if part.strip())
    return found


def _negated_before(sentence, start):
    return NEGATION.search(sentence[:start]) is not None


def guarded_wording(text):
    """[(word, sentence)] for every guarded word that stands in a sentence without an earlier negation."""
    found = []
    for sentence in prose_sentences(text):
        for word in GUARDED_WORDS:
            for match in re.finditer(r"\b%s\b" % word, sentence, re.IGNORECASE):
                if not _negated_before(sentence, match.start()):
                    found.append((word, sentence))
    return found


def claim_wording(text):
    """[(word, sentence)] for support or release words outside a negation (release blocker and release bundle excepted)."""
    found = []
    for sentence in prose_sentences(text):
        cleaned = sentence
        for phrase in ALLOWED_RELEASE_PHRASES:
            cleaned = re.sub(phrase, " ", cleaned, flags=re.IGNORECASE)
        for word in CLAIM_WORDS:
            for match in re.finditer(r"\b%s\b" % word, cleaned, re.IGNORECASE):
                if not _negated_before(cleaned, match.start()):
                    found.append((word, sentence))
    return found


def section(text, heading):
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


class ReadmeFileTests(unittest.TestCase):
    def setUp(self):
        self.text = read_readme()

    def test_the_file_exists_in_the_provenance_docs_folder_and_is_plain_ascii_text(self):
        self.assertTrue(os.path.isfile(README_PATH))
        self.text.encode("ascii")
        self.assertEqual(self.text.count("\r"), 0)
        self.assertEqual(self.text.count("\t"), 0)

    def test_one_final_newline_and_no_trailing_white_space(self):
        self.assertTrue(self.text.endswith("\n") and not self.text.endswith("\n\n"))
        for number, line in enumerate(self.text.split("\n"), 1):
            self.assertEqual(line, line.rstrip(), "trailing white space on line %d" % number)

    def test_title_and_the_numbered_headings_are_exactly_these_in_order(self):
        self.assertTrue(self.text.startswith(TITLE + "\n"))
        self.assertEqual(re.findall(r"^#{1,2} .+$", self.text, re.MULTILINE), [TITLE] + list(HEADINGS))

    def test_every_command_has_a_third_level_heading_in_order(self):
        self.assertEqual(re.findall(r"^### .+$", self.text, re.MULTILINE), list(COMMAND_HEADINGS))
        commands = section(self.text, HEADINGS[2])
        for heading in COMMAND_HEADINGS:
            self.assertIn("\n" + heading + "\n", commands)

    def test_the_command_headings_are_the_commands_of_the_cli(self):
        self.assertEqual([heading[4:] for heading in COMMAND_HEADINGS], list(cli.COMMANDS))

    def test_no_path_of_a_host_or_a_profile_and_no_tab_is_named(self):
        for forbidden in FORBIDDEN_TEXT:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)

    def test_the_readme_is_not_part_of_the_pinned_contract_file(self):
        with open(CONTRACT_PATH, "rb") as handle:
            contract = handle.read().decode("utf-8")
        self.assertNotEqual(self.text, contract)
        self.assertIn("docs/provenance/README.md", contract)


class ReadmeUsageTests(unittest.TestCase):
    def setUp(self):
        self.text = read_readme()
        self.flat = squeeze(self.text)

    def test_the_exact_invocation_of_section_2_of_the_contract_is_given(self):
        self.assertIn(INVOCATION, self.text)
        with open(CONTRACT_PATH, encoding="utf-8") as handle:
            self.assertIn("`%s`" % INVOCATION, handle.read())

    def test_every_command_line_of_the_contract_appears_verbatim(self):
        for name in cli.COMMANDS:
            with self.subTest(command=name):
                self.assertIn(cli.COMMAND_USAGE[name], self.text)
                self.assertIn(name, self.text)

    def test_every_flag_of_the_contract_appears_and_the_flags_are_those_of_the_cli(self):
        used = sorted({flag for usage in cli.COMMAND_USAGE.values() for flag in re.findall(r"--[a-z-]+", usage)})
        self.assertEqual(used, sorted(FLAGS))
        for flag in FLAGS:
            with self.subTest(flag=flag):
                self.assertIn(flag, self.text)

    def test_every_command_line_stands_in_the_invocation_section(self):
        block = section(self.text, HEADINGS[1])
        for name in cli.COMMANDS:
            self.assertIn(cli.COMMAND_USAGE[name], block)

    def test_the_envelope_keys_and_the_labels_only_rule_are_described(self):
        part = section(self.text, HEADINGS[2])
        for key in ENVELOPE_KEYS:
            self.assertIn("`%s`" % key, part)
        self.assertIn("labels only", part)
        self.assertIn("`sb-provenance/1`", part)

    def test_the_result_keys_of_each_command_are_named_in_its_part(self):
        parts = {}
        body = section(self.text, HEADINGS[2])
        names = [heading[4:] for heading in COMMAND_HEADINGS]
        for index, name in enumerate(names):
            start = body.index("\n### %s\n" % name)
            end = body.index("\n### %s\n" % names[index + 1]) if index + 1 < len(names) else len(body)
            parts[name] = body[start:end]
        for key in manifest.RESULT_KEYS:
            self.assertIn("`%s`" % key, parts["manifest"], key)
        for key in textscan.RESULT_KEYS:
            self.assertIn("`%s`" % key, parts["textscan"], key)
        for key in sample.RESULT_KEYS:
            self.assertIn("`%s`" % key, parts["sample"], key)
        for key in INVENTORY_KEYS:
            self.assertIn("`%s`" % key, parts["inventory"], key)
        for key in SIMILARITY_KEYS:
            self.assertIn("`%s`" % key, parts["similarity"], key)
        self.assertIn("`--bundle`", parts["inventory"])
        self.assertIn("--terms-file", parts["textscan"])

    def test_the_quotas_and_the_query_limit_of_sample_are_the_code_constants(self):
        part = section(self.text, HEADINGS[2])
        self.assertEqual(sample.QUOTAS, {"string": 15, "identifier": 15, "doc_sentence": 10})
        self.assertIn("at most 15 strings, 15 identifiers and 10 document sentences", part)
        self.assertIn("at most %d characters" % sample.QUERY_LIMIT, part)

    def test_the_host_versus_sandbox_comparison_rule_is_stated(self):
        part = squeeze(section(self.text, HEADINGS[3]))
        self.assertIn("`content_digest` must be equal", part)
        self.assertIn("`environment` may differ", part)
        self.assertIn("Compare `content_digest`, not the file hash, across interpreters.", part)

    def test_the_base_name_rule_of_the_comparison_is_stated(self):
        part = squeeze(section(self.text, HEADINGS[3]))
        self.assertIn("`inputs` holds the base name of ROOT, so the base name is part of `content_digest`.", part)
        self.assertIn("For an equal `content_digest`, run both sides on trees with the same base name", part)
        self.assertIn("If the base names differ, `content_digest` differs although the findings are equal: compare "
                      "`tree_digest`, the `result` block and the `limits` block instead, and record that the base names differ.", part)
        self.assertIn("`content_digest` must be equal if the base name of ROOT is the same on both sides", part)
        self.assertNotIn("`content_digest` must be equal. It covers", part)

    def test_the_gnu_recipe_td_is_given_exactly_as_the_contract_and_the_test_helper_have_it(self):
        part = section(self.text, HEADINGS[4])
        recipe = ("find . -type f -not -path './.git/*' -not -name '*.pyc' -not -path '*/__pycache__/*' -print0 "
                  "| LC_ALL=C sort -z | xargs -0 sha256sum > LIST")
        self.assertIn(recipe, part)
        self.assertTrue(TD_SCRIPT.startswith(recipe.split(" > ")[0]))
        self.assertIn("sha256sum LIST", part)
        self.assertIn("wc -l LIST", part)
        with open(CONTRACT_PATH, encoding="utf-8") as handle:
            contract = handle.read()
        self.assertIn(recipe.split(" > ")[0], contract)

    def test_classify_check_is_explained_with_its_classes_exit_codes_and_the_json_line(self):
        part = squeeze(section(self.text, HEADINGS[5]))
        for name in textscan.CLASSES:
            self.assertIn("`%s`" % name, part)
        self.assertIn("sb-provenance/classification/1", part)
        self.assertIn("exits 0 when", part)
        self.assertIn("exits 4", part)
        self.assertIn("exits 2", part)
        self.assertEqual((cli.EXIT_OK, cli.EXIT_CLASSIFY, textscan.EXIT_UNREADABLE), (0, 4, 2))
        for key in ("complete", "missing", "unknown", "invalid", "digest_ok", "class_counts", "findings"):
            self.assertIn("`%s`" % key, part)
        self.assertIn("The last four are findings", part)

    def test_the_exit_codes_are_those_of_the_cli(self):
        part = squeeze(section(self.text, HEADINGS[1]))
        self.assertEqual((cli.EXIT_OK, cli.EXIT_INTERNAL, cli.EXIT_USAGE, cli.EXIT_REFUSAL, cli.EXIT_CLASSIFY), (0, 1, 2, 3, 4))
        for fragment in ("0 done", "1 unexpected internal error", "2 usage error", "3 refusal", "4 `classify-check` found the classification"):
            self.assertIn(fragment, part)

    def test_the_stdout_line_format_and_the_out_rules_are_stated(self):
        part = squeeze(section(self.text, HEADINGS[1]))
        self.assertIn("`<filename> <sha256 of the file> <bytes>`", part)
        self.assertIn("missing directory or an empty directory", part)
        self.assertIn("never follows a symlink", part)
        self.assertIn("`[A-Za-z0-9._-]+`", part)


class ReadmeLimitsAndNonClaimsTests(unittest.TestCase):
    def setUp(self):
        self.text = read_readme()
        self.flat = squeeze(self.text)

    def test_the_four_limit_sentences_and_the_sample_sentence_appear_verbatim_in_the_reading_rules(self):
        part = squeeze(section(self.text, HEADINGS[6]))
        for sentence in LIMIT_SENTENCES:
            with self.subTest(sentence=sentence[:40]):
                self.assertIn(sentence, part)
        positions = [part.index(sentence) for sentence in LIMIT_SENTENCES]
        self.assertEqual(positions, sorted(positions))

    def test_the_limit_sentences_equal_the_contract_text(self):
        with open(CONTRACT_PATH, encoding="utf-8") as handle:
            contract = squeeze(handle.read())
        for sentence in LIMIT_SENTENCES:
            self.assertIn(sentence, contract)

    def test_the_reading_rules_say_that_no_finding_is_not_proof_and_that_this_is_not_a_legal_opinion(self):
        part = squeeze(section(self.text, HEADINGS[6]))
        self.assertIn("An empty list of hits, flagged pairs or findings is a statement about what the scan looked at, not a conclusion.", part)
        self.assertIn("None of the outputs is a legal opinion.", part)

    def test_the_non_claims_are_present_word_for_word(self):
        for sentence in NON_CLAIMS:
            with self.subTest(sentence=sentence[:40]):
                self.assertIn(sentence, self.flat)

    def test_the_non_claims_stand_in_the_status_section_and_in_the_non_claims_section(self):
        status = squeeze(section(self.text, HEADINGS[0]))
        last = squeeze(section(self.text, HEADINGS[8]))
        for sentence in NON_CLAIMS[:5]:
            self.assertIn(sentence, status)
        for sentence in NON_CLAIMS[5:]:
            self.assertIn(sentence, last)

    def test_the_evidence_labelling_rule_is_stated(self):
        part = squeeze(section(self.text, HEADINGS[7]))
        for label in EVIDENCE_LABELS:
            self.assertIn("`%s`" % label, part)
        self.assertIn("never mix the two in one table cell", part)
        self.assertIn("Never present a host fact from a sandbox run.", part)
        for word in ("VERIFIED", "PARTIAL", "NOT RUN", "FAIL"):
            self.assertIn("`%s`" % word, part)

    def test_the_status_says_what_the_tool_is_and_that_the_contract_wins(self):
        status = squeeze(section(self.text, HEADINGS[0]))
        self.assertIn("read-only analysis", status)
        self.assertIn("it is not in the wheel and not in the installer", status)
        self.assertIn("where this text and the contract differ, the contract wins", squeeze(self.text))

    def test_no_sentence_claims_safety_approval_ownership_or_a_licence_except_in_negated_form(self):
        self.assertEqual(guarded_wording(self.text), [])

    def test_no_sentence_claims_support_or_a_release_except_in_negated_form(self):
        self.assertEqual(claim_wording(self.text), [])

    def test_no_licence_or_notice_file_is_promised(self):
        for line in prose_sentences(self.text):
            if re.search(r"\b(?:creates?|adds?|writes?|provides?)\b[^.]*\b(?:LICENSE|NOTICE)\b", line):
                self.assertTrue(NEGATION.search(line), line)


class WordingCheckTests(unittest.TestCase):
    """The checks above must catch what they claim to catch (and let negated sentences through)."""

    def test_a_guarded_word_in_a_positive_sentence_is_caught_for_every_word(self):
        samples = {
            "supported": "The interpreter is supported by this tool.",
            "certified": "The tree is certified by the review.",
            "safe": "The code is safe to run.",
            "approved": "The release was approved by the owner.",
            "owned": "The module is owned by the project.",
            "cleared": "The tree is cleared of findings.",
            "licensed": "The code is licensed to everyone.",
        }
        self.assertEqual(sorted(samples), sorted(GUARDED_WORDS))
        for word, sentence in samples.items():
            with self.subTest(word=word):
                self.assertEqual([found for found, _ in guarded_wording(sentence + "\n")], [word])
                self.assertEqual([found for found, _ in guarded_wording(sentence.upper() + "\n")], [word])

    def test_the_same_words_are_accepted_after_a_negation_in_the_same_sentence(self):
        for word in GUARDED_WORDS:
            for lead in ("Nothing is %s.", "This is not %s.", "No file is %s.", "It is never %s.", "None of it is %s."):
                with self.subTest(word=word, lead=lead):
                    self.assertEqual(guarded_wording((lead % word) + "\n"), [])

    def test_a_negation_in_another_sentence_does_not_count(self):
        self.assertEqual([w for w, _ in guarded_wording("Nothing is claimed. The code is safe.\n")], ["safe"])

    def test_a_negation_after_the_word_does_not_count(self):
        self.assertEqual([w for w, _ in guarded_wording("The code is safe, not risky.\n")], ["safe"])

    def test_words_inside_other_words_and_code_blocks_are_not_prose(self):
        self.assertEqual(guarded_wording("An unsafe path is refused. The tree is unlicensed.\n"), [])
        self.assertEqual(guarded_wording("```\nthe code is safe\n```\n"), [])
        self.assertEqual(guarded_wording("# Heading with safe\n"), [])

    def test_support_and_release_words_are_caught_unless_negated_or_part_of_the_allowed_phrases(self):
        for sentence in ("The tool provides support for CPython 3.12.", "This is a release.", "The release is ready.",
                         "It supports macOS.", "The tool released it."):
            with self.subTest(sentence=sentence):
                self.assertTrue(claim_wording(sentence + "\n"))
        for sentence in ("This makes no support claim.", "No release claim is made.", "It is not a release.",
                         "See release blocker B1.", "The release bundle files are read."):
            with self.subTest(sentence=sentence):
                self.assertEqual(claim_wording(sentence + "\n"), [])

    def test_the_sentence_splitter_splits_lines_semicolons_and_full_stops_and_ignores_fences(self):
        text = "- One. Two; three\n```\nfour. five\n```\nSix.\n"
        self.assertEqual([s.rstrip(";.") for s in prose_sentences(text)], ["One", "Two", "three", "Six"])

    def test_a_removed_non_claim_is_noticed(self):
        text = read_readme()
        for sentence in NON_CLAIMS:
            self.assertNotIn(sentence, squeeze(text.replace(sentence, "")))


class BaseNameRuleBehaviourTests(unittest.TestCase):
    """The rule of section 4 is true of the code: the base name of ROOT is part of content_digest, its place is not."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.source = os.path.join(self.base, "source")
        os.makedirs(os.path.join(self.source, "sub"))
        for rel, data in (("a.txt", b"one\n"), ("sub/b.py", b"print(1)\n")):
            with open(os.path.join(self.source, *rel.split("/")), "wb") as handle:
                handle.write(data)

    def run_manifest(self, parent, name):
        os.makedirs(os.path.join(self.base, parent), exist_ok=True)
        root = os.path.join(self.base, parent, name)
        shutil.copytree(self.source, root)
        out = os.path.join(self.base, "out-%s-%s" % (parent, name))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["manifest", root, "--out", out])
        self.assertEqual(code, 0)
        with open(os.path.join(out, "manifest.json"), "rb") as handle:
            return json.loads(handle.read().decode("ascii"))

    def test_two_base_names_give_one_tree_digest_one_result_and_two_content_digests(self):
        first = self.run_manifest("p1", "workspace")
        second = self.run_manifest("p2", "other")
        self.assertEqual(first["result"], second["result"])
        self.assertEqual(first["limits"], second["limits"])
        self.assertEqual(first["result"]["tree_digest"], second["result"]["tree_digest"])
        self.assertEqual(first["inputs"]["root"], "workspace")
        self.assertEqual(second["inputs"]["root"], "other")
        self.assertNotEqual(first["content_digest"], second["content_digest"])

    def test_the_same_base_name_in_another_place_gives_the_same_content_digest(self):
        first = self.run_manifest("p1", "workspace")
        second = self.run_manifest("p2", "workspace")
        self.assertEqual(first["content_digest"], second["content_digest"])


if __name__ == "__main__":
    unittest.main()
