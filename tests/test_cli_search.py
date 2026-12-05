import hashlib
import json
import os
import shutil
from unittest import mock

from cli_harness import run_cli
from fake_index import FakeFts5Probe
from hermes_second_brain import composition
from hermes_second_brain.adapters.sqlite_connection import open_database
from index_helpers import index_path
from search_harness import SearchWorkspace
from support.result_shape import document_problems, error_document_problems

NOTES = {
    "a.md": "# alpha\n\nzebrafish swims here\n",
    "sub/b.md": "# beta\n\nxylophone with zebrafish\n",
    "sub/deeper/ç.md": "gamma line one\ngamma kestane line two\n",
}


class SearchCliCase(SearchWorkspace):
    def setUp(self):
        super().setUp()
        self.replace_notes(NOTES)
        self.build_index()

    def assert_usage_error(self, *args):
        with self.assertRaises(SystemExit) as caught:
            self.search(*args)
        self.assertEqual(caught.exception.code, 2)

    def assert_error(self, args, exit_code, code, **options):
        actual_exit, document, stderr = self.search_json(*args, **options)
        self.assertEqual((actual_exit, stderr), (exit_code, ""))
        self.assertEqual(error_document_problems(document), [])
        self.assertEqual(document["error"]["code"], code)
        return document["error"]["message"]


class SearchSuccessTest(SearchCliCase):
    def test_json_search_returns_the_evidence_document_for_a_hit(self):
        exit_code, document, stderr = self.search_json("xylophone")

        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertEqual(document_problems(document), [])
        (result,) = document["results"]
        self.assertEqual(
            (document["query"], document["backend"], result["source_path"], result["line_start"], result["line_end"]),
            ("xylophone", "sqlite-fts5", "sub/b.md", 1, 3),
        )
        self.assertEqual(result["source_sha256"], hashlib.sha256(NOTES["sub/b.md"].encode()).hexdigest())
        self.assertEqual(result["excerpt"], "# beta\n\nxylophone with zebrafish")
        self.assertEqual((result["rank"], result["score"] > 0), (1, True))

    def test_the_reported_query_is_the_words_joined_by_one_space(self):
        _, document, _ = self.search_json("zebrafish", "  swims ")

        self.assertEqual(document["query"], "zebrafish swims")

    def test_a_single_argument_with_irregular_whitespace_is_reported_normalised(self):
        _, document, _ = self.search_json("--", "  zebrafish \t\u00a0 swims\n")

        self.assertEqual(document["query"], "zebrafish swims")

    def test_several_words_are_all_required(self):
        _, document, _ = self.search_json("zebrafish", "xylophone")

        self.assertEqual([r["source_path"] for r in document["results"]], ["sub/b.md"])

    def test_a_query_with_no_match_exits_zero_with_an_empty_results_array(self):
        exit_code, document, stderr = self.search_json("nonexistentword")

        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertEqual(document, {"schema_version": 1, "query": "nonexistentword", "backend": "sqlite-fts5", "results": []})

    def test_limit_caps_the_result_count_and_ranks_stay_consecutive(self):
        _, document, _ = self.search_json("zebrafish", "--limit", "1")

        self.assertEqual([r["rank"] for r in document["results"]], [1])
        _, both, _ = self.search_json("--limit", "5", "zebrafish")
        self.assertEqual([r["rank"] for r in both["results"]], [1, 2])

    def test_a_query_starting_with_a_dash_works_after_a_double_dash(self):
        exit_code, document, _ = self.search_json("--", "-zebrafish")

        self.assertEqual((exit_code, document["query"]), (0, "-zebrafish"))
        self.assertEqual(len(document["results"]), 2)

    def test_a_dash_query_without_the_double_dash_is_a_usage_error(self):
        self.assert_usage_error("-zebrafish")

    def test_text_mode_prints_header_and_excerpt_lines_and_nothing_on_stderr(self):
        exit_code, stdout, stderr = self.search("xylophone", json_mode=False)

        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertTrue(stdout.startswith("1. sub/b.md:1-3  "), stdout)
        self.assertEqual(stdout.splitlines()[1:], ["    # beta", "    ", "    xylophone with zebrafish"])
        self.assertNotIn(self.root, stdout)

    def test_text_mode_without_a_match_says_so(self):
        self.assertEqual(self.search("nonexistentword", json_mode=False), (0, "no results\n", ""))

    def test_results_contain_no_absolute_source_path(self):
        _, stdout, _ = self.search("zebrafish")

        self.assertNotIn(self.root, stdout)

    def test_a_turkish_letter_in_a_path_is_returned_as_text(self):
        _, document, _ = self.search_json("KESTANE")

        self.assertEqual([r["source_path"] for r in document["results"]], ["sub/deeper/ç.md"])


class SearchUsageErrorTest(SearchCliCase):
    def test_a_missing_query_is_an_argparse_error_without_a_json_document(self):
        self.assert_usage_error()

    def test_a_non_integer_limit_is_an_argparse_error(self):
        for value in ("abc", "1.5", ""):
            with self.subTest(value=value):
                self.assert_usage_error("zebrafish", "--limit", value)


class SearchInvalidQueryTest(SearchCliCase):
    def test_empty_whitespace_and_oversized_queries_are_query_invalid(self):
        for words in ([""], ["   "], ["", " "], ["a" * 513], ["w"] * 33):
            with self.subTest(words=[w[:5] for w in words]):
                self.assert_error(words, 7, "QUERY_INVALID")

    def test_the_limit_must_be_between_one_and_fifty(self):
        for value in ("0", "-3", "51"):
            with self.subTest(limit=value):
                self.assert_error(["zebrafish", "--limit", value], 7, "QUERY_INVALID")

    def test_text_mode_names_the_code_on_stderr_only(self):
        exit_code, stdout, stderr = self.search("   ", json_mode=False)

        self.assertEqual((exit_code, stdout), (7, ""))
        self.assertTrue(stderr.startswith("error: QUERY_INVALID: "), stderr)

    def test_a_query_with_a_nul_character_is_query_invalid(self):
        self.assert_error(["a\x00b"], 7, "QUERY_INVALID")


class SearchOperatorLiteralTest(SearchCliCase):
    def test_operator_syntax_never_fails_and_matches_only_literally(self):
        queries = ["AND", "OR", "NOT", "NEAR(", '"', "*", "-x", "title:foo", "(", ")", "^x", "zebrafish OR xylophone", "a NOT b"]
        for query in queries:
            with self.subTest(query=query):
                exit_code, document, stderr = self.search_json("--", *query.split(" "))

                self.assertEqual((exit_code, stderr, document["results"]), (0, "", []))

    def test_or_is_not_a_disjunction(self):
        _, document, _ = self.search_json("xylophone", "OR", "gamma")

        self.assertEqual(document["results"], [])

    def test_a_wildcard_asterisk_is_not_a_prefix_match(self):
        _, document, _ = self.search_json("zebra*")

        self.assertEqual(document["results"], [])

    def test_a_query_of_only_tokenizer_empty_terms_exits_zero_with_no_results(self):
        for words in (["*"], ["-"], ["...", "*"]):
            with self.subTest(words=words):
                exit_code, document, _ = self.search_json("--", *words)

                self.assertEqual((exit_code, document["results"]), (0, []))


class SearchConfigAndIndexErrorTest(SearchCliCase):
    def test_a_missing_index_is_exit_5_and_creates_nothing(self):
        shutil.rmtree(self.state)

        message = self.assert_error(["zebrafish"], 5, "INDEX_MISSING")

        self.assertIn("second-brain index", message)
        self.assertFalse(os.path.lexists(self.state))

    def test_a_missing_state_dir_is_not_created_by_a_text_search_either(self):
        shutil.rmtree(self.state)

        exit_code, stdout, stderr = self.search("zebrafish", json_mode=False)

        self.assertEqual((exit_code, stdout), (5, ""))
        self.assertTrue(stderr.startswith("error: INDEX_MISSING: "))
        self.assertFalse(os.path.lexists(self.state))

    def test_a_garbage_index_is_exit_6_and_asks_for_a_rebuild(self):
        with open(index_path(self.state), "wb") as handle:
            handle.write(b"not a database " * 100)

        message = self.assert_error(["zebrafish"], 6, "INDEX_CORRUPT")

        self.assertIn("second-brain index", message)

    def test_an_index_with_an_unsupported_schema_version_is_exit_6(self):
        with open_database(index_path(self.state)) as connection:
            connection.execute("UPDATE meta SET value='2' WHERE key='schema_version'")

        self.assert_error(["zebrafish"], 6, "INDEX_CORRUPT")

    def test_an_index_built_for_another_source_root_is_exit_6(self):
        elsewhere = self.make_dir("elsewhere")
        shutil.copy(os.path.join(self.source, "a.md"), elsewhere)
        other_config = self.write_config(self.config_text(source=elsewhere), name="other.toml")
        self.build_index(other_config)

        message = self.assert_error(["zebrafish"], 6, "INDEX_CORRUPT")

        self.assertIn("different source root", message)
        self.assertNotIn(self.root, message)

    def test_a_missing_source_root_is_config_invalid_even_with_a_good_index(self):
        shutil.rmtree(self.source)

        self.assert_error(["zebrafish"], 3, "CONFIG_INVALID")

    def test_no_discoverable_config_is_config_invalid(self):
        exit_code, stdout, _ = run_cli(["search", "--json", "zebrafish"], self.environment)

        self.assertEqual(exit_code, 3)
        self.assertEqual(json.loads(stdout)["error"]["code"], "CONFIG_INVALID")

    def test_agent_mode_without_a_read_only_mount_is_exit_9(self):
        agent_config = self.write_config(self.config_text(extra='[security]\nmode = "agent"\n'), name="agent.toml")

        self.assert_error(["zebrafish"], 9, "SOURCE_NOT_READ_ONLY", config=agent_config)

    def test_unavailable_fts5_is_exit_4_with_a_truthful_error_and_no_backend_claim(self):
        with mock.patch.object(composition, "SqliteFts5Probe", lambda: FakeFts5Probe(available=False)):
            exit_code, stdout, stderr = self.search("zebrafish")

        document = json.loads(stdout)
        self.assertEqual((exit_code, stderr), (4, ""))
        self.assertEqual(list(document), ["schema_version", "error"])
        self.assertEqual(document["error"]["code"], "FTS5_UNAVAILABLE")
        self.assertNotIn("results", document)
        self.assertNotIn("backend", document)

    def test_a_query_error_wins_over_every_later_check(self):
        shutil.rmtree(self.state)
        with mock.patch.object(composition, "SqliteFts5Probe", lambda: FakeFts5Probe(available=False)):
            exit_code, stdout, _ = self.search("   ")



class SearchHostileOutputTest(SearchWorkspace):
    """Names and text that would act on a terminal or a reader must come out as inert data."""

    NAME = "we\x1b[2Jird\u202eeman.md"
    TEXT = "# hostile\n\nzzvisible \x1b[31mred\x1b[0m \x07bell \u2028 text\n"

    def setUp(self):
        super().setUp()
        self.replace_notes({self.NAME: self.TEXT})
        self.build_index()

    def test_json_keeps_the_exact_values_but_escapes_the_invisible_characters(self):
        exit_code, stdout, stderr = self.search("zzvisible")

        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["results"][0]["source_path"], self.NAME)
        self.assertEqual(json.loads(stdout)["results"][0]["excerpt"], self.TEXT.rstrip("\n"))
        for raw in ("\x1b", "\u202e", "\u2028", "\x07"):
            self.assertNotIn(raw, stdout)
        for escaped in ("\\u001b", "\\u202e", "\\u2028", "\\u0007"):
            self.assertIn(escaped, stdout)

    def test_text_mode_shows_visible_escapes_and_no_raw_control_characters(self):
        exit_code, stdout, stderr = self.search("zzvisible", json_mode=False)

        self.assertEqual((exit_code, stderr), (0, ""))
        lines = stdout.split("\n")
        self.assertEqual(lines[0], "1. we\\x1b[2Jird\\u202eeman.md:1-3  " + lines[0].rsplit("  ", 1)[1])
        self.assertIn("    zzvisible \\x1b[31mred\\x1b[0m \\x07bell \\u2028 text", lines)
        for raw in ("\x1b", "\u202e", "\u2028", "\x07"):
            self.assertNotIn(raw, stdout)


if __name__ == "__main__":
    import unittest

    unittest.main()
