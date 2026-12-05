"""Pins of every fixed constant of the similarity command (contract 7 and 1); a change must be a deliberate edit here.

Each value is pinned twice: as a literal in this file and against the text of docs/provenance/TOOL_CONTRACT.md.
"""

import hashlib
import os
import re
import unittest

from sb_provenance import kinds, limits, similarity
from sbprovenance import REPO_ROOT

DOC_PATH = os.path.join(REPO_ROOT, "docs", "provenance", "TOOL_CONTRACT.md")

TOKEN_PATTERN_LITERAL = (
    "\"(?:\\\\.|[^\"\\\\\\n])*\"|'(?:\\\\.|[^'\\\\\\n])*'|[A-Za-z_][A-Za-z0-9_]*|[0-9][0-9A-Za-z_.]*|\\S"
)


def contract_text():
    with open(DOC_PATH, encoding="utf-8") as handle:
        return handle.read()


def section_seven():
    text = contract_text()
    start = text.index("## 7. `similarity`")
    return text[start:text.index("## 8. `sample`")]


def backticked_after(text, marker):
    start = text.index(marker) + len(marker)
    return text[start:text.index("`", start)]


class ConstantLiteralTests(unittest.TestCase):
    def test_k_and_w(self):
        self.assertEqual((similarity.K_CODE, similarity.W_CODE), (12, 8))
        self.assertEqual((similarity.K_DOCS, similarity.W_DOCS), (8, 6))

    def test_hash_construction(self):
        self.assertEqual((similarity.HASH_BYTES, similarity.TOKEN_SEPARATOR), (8, "\x1f"))

    def test_flag_thresholds(self):
        self.assertEqual(tuple(similarity.THRESHOLDS["exact"]), (20, 0.30, 60))
        self.assertEqual(tuple(similarity.THRESHOLDS["normalized"]), (40, 0.50, 120))
        self.assertEqual(sorted(similarity.THRESHOLDS), ["exact", "normalized"])
        self.assertEqual(similarity.VIEWS, ("exact", "normalized"))

    def test_common_filter_limits(self):
        self.assertEqual(similarity.COMMON_SUBJECT_FILES, 4)
        self.assertEqual(similarity.COMMON_REFERENCE_FILES, 20)

    def test_report_limits(self):
        self.assertEqual(similarity.TOP_PAIRS, 25)
        self.assertEqual(similarity.PER_SUBJECT_MIN_CONTAINMENT, 0.05)
        self.assertEqual(similarity.MAX_SPANS, 5)
        self.assertEqual(similarity.ROUND_DIGITS, 4)

    def test_file_size_limit_is_one_mebibyte_and_comes_from_the_limits_module(self):
        self.assertEqual(similarity.MAX_FILE_BYTES, 1024 * 1024)
        self.assertEqual(limits.MAX_SIMILARITY_BYTES, 1024 * 1024)

    def test_extension_sets(self):
        self.assertEqual(sorted(similarity.CODE_EXTENSIONS), sorted(
            "py js ts tsx jsx mjs cjs go rs java kt rb sh bash zsh ps1 c h cpp hpp cs php lua sql toml yaml yml json".split()))
        self.assertEqual(sorted(similarity.DOCS_EXTENSIONS), ["md", "rst", "txt"])
        self.assertEqual(similarity.CODE_EXTENSIONS & similarity.DOCS_EXTENSIONS, frozenset())

    def test_excluded_directory_names(self):
        self.assertEqual(sorted(similarity.EXCLUDED_DIRS), sorted(
            ".git node_modules dist build __pycache__ .venv venv vendor .next coverage target".split()))

    def test_skip_reasons(self):
        self.assertEqual(similarity.SKIP_REASONS, ("binary", "empty", "excluded_dirs", "extension", "large", "odd_name",
                                                   "small", "special", "symlink", "unreadable"))
        self.assertEqual(sorted(similarity.empty_skips()), sorted(similarity.SKIP_REASONS))
        self.assertEqual(set(similarity.empty_skips().values()), {0})

    def test_token_pattern_literal_and_digest(self):
        self.assertEqual(similarity.TOKEN_PATTERN, TOKEN_PATTERN_LITERAL)
        self.assertEqual(hashlib.sha256(similarity.TOKEN_PATTERN.encode("utf-8")).hexdigest(),
                         hashlib.sha256(TOKEN_PATTERN_LITERAL.encode("utf-8")).hexdigest())
        self.assertEqual(similarity.DOC_WORD_RE.pattern, "[a-z0-9]+")

    def test_normalized_marks(self):
        self.assertEqual((similarity.TOKEN_STRING, similarity.TOKEN_NAME, similarity.TOKEN_NUMBER), ("S", "N", "0"))

    def test_the_similarity_sentence_is_appended_last_for_this_command_only(self):
        self.assertEqual(limits.limits_for("similarity"),
                         [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR, limits.LIM_SIMILARITY])
        self.assertEqual(limits.limits_for("textscan"), [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR])

    def test_parameters_block_of_each_view(self):
        common = {
            "code": {"k": 12, "w": 8},
            "docs": {"k": 8, "w": 6},
            "common_limits": {"subject_files_at_least": 4, "reference_files_more_than": 20},
            "top_pairs": 25,
            "per_subject_min_containment": 0.05,
            "max_spans": 5,
            "max_file_bytes": 1048576,
        }
        self.assertEqual(similarity.parameters("exact"), dict(
            common, thresholds={"shared_with_containment": 20, "containment": 0.3, "shared_alone": 60}))
        self.assertEqual(similarity.parameters("normalized"), dict(
            common, thresholds={"shared_with_containment": 40, "containment": 0.5, "shared_alone": 120}))


class ConstantsAgainstTheContractTextTests(unittest.TestCase):
    def setUp(self):
        self.text = section_seven()

    def test_token_pattern_and_view_names(self):
        start_mark, end_mark = "`TOKEN_RE` = `", "` over the whole file"
        start = self.text.index(start_mark) + len(start_mark)
        self.assertEqual(self.text[start:self.text.index(end_mark, start)], similarity.TOKEN_PATTERN)
        self.assertIn("`exact` (tokens as they are) and `normalized`", self.text)

    def test_k_and_w_in_the_text(self):
        self.assertIn("lower-cased words `[a-z0-9]+`, `k=%d`, `w=%d`" % (similarity.K_DOCS, similarity.W_DOCS), self.text)
        self.assertIn("over the whole file, `k=%d`, `w=%d`" % (similarity.K_CODE, similarity.W_CODE), self.text)

    def test_flag_rule_in_the_text(self):
        for view in similarity.VIEWS:
            limit = similarity.THRESHOLDS[view]
            sentence = "view `%s`: `shared >= %d and containment >= %.2f`, or `shared >= %d`" % (
                view, limit.shared_with_containment, limit.containment, limit.shared_alone)
            self.assertIn(sentence, self.text)

    def test_common_filter_in_the_text(self):
        self.assertIn("present in %d or more DISTINCT subject files, or in more than %d reference files of one reference"
                      % (similarity.COMMON_SUBJECT_FILES, similarity.COMMON_REFERENCE_FILES), self.text)

    def test_report_limits_in_the_text(self):
        self.assertIn("the %d highest `shared` pairs" % similarity.TOP_PAIRS, self.text)
        self.assertIn("containment >= %.2f)" % similarity.PER_SUBJECT_MIN_CONTAINMENT, self.text)
        self.assertIn("up to %d largest merged line spans" % similarity.MAX_SPANS, self.text)
        self.assertIn("rounded with `round(x, %d)`" % similarity.ROUND_DIGITS, self.text)
        self.assertIn("text files of at most 1 MiB", self.text)

    def test_hash_in_the_text(self):
        self.assertIn("first %d bytes (big-endian integer) of sha256 of the tokens joined by `\\x1f`" % similarity.HASH_BYTES,
                      self.text)
        self.assertIn("a file with fewer than `k+w-1` tokens is `skipped_small`", self.text)

    def test_extensions_and_directories_in_the_text(self):
        code = backticked_after(self.text, "with a lower-case extension in code `")
        docs = backticked_after(self.text, "or docs `")
        names = backticked_after(self.text, "names of directories never entered: `")
        self.assertEqual(sorted(code.split()), sorted(similarity.CODE_EXTENSIONS))
        self.assertEqual(sorted(docs.split()), sorted(similarity.DOCS_EXTENSIONS))
        self.assertEqual(sorted(names.split()), sorted(similarity.EXCLUDED_DIRS))

    def test_limit_sentence_in_section_one(self):
        marker = "LIM_SIMILARITY (only the `similarity` command, appended): `"
        self.assertEqual(backticked_after(contract_text(), marker), limits.LIM_SIMILARITY)

    def test_extension_rule_is_the_lower_case_of_the_last_suffix(self):
        self.assertEqual(kinds.extension("a/B.PY"), "py")
        self.assertEqual(kinds.extension("a/archive.tar.json"), "json")


if __name__ == "__main__":
    unittest.main()
