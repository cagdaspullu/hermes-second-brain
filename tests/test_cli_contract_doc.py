import argparse
import json
import os
import re
import unittest

from hermes_second_brain.cli import build_parser
from hermes_second_brain.domain.errors import ErrorCode, exit_code_for

DOC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "docs", "CLI_CONTRACT_V1.md")
EXIT_ROW = re.compile(r"^\| (\d+) \| `([A-Z0-9_]+)` \|", re.MULTILINE)
CONFIG_BLOCK_KEYS = [
    "configured", "file", "config_env_var_consulted", "source_root", "state_dir",
    "scan", "mode", "provenance", "source",
]


def read_doc():
    with open(DOC_PATH, encoding="utf-8") as doc:
        return doc.read()


class ContractDocumentTest(unittest.TestCase):
    def test_exit_code_table_matches_the_error_code_mapping(self):
        documented = {code: int(status) for status, code in EXIT_ROW.findall(read_doc())}

        self.assertEqual(documented, {code.value: exit_code_for(code) for code in ErrorCode})

    def test_documented_config_block_example_has_the_keys_the_presenter_emits_in_order(self):
        text = read_doc()
        start = text.index('  "configured": true,')
        block = "{\n" + text[start: text.index("\n}\n```", start) + 2]

        self.assertEqual(list(json.loads(block)), CONFIG_BLOCK_KEYS)

    def test_documents_the_search_command_as_implemented_with_its_flags(self):
        row = next(line for line in read_doc().splitlines() if line.startswith("| `second-brain search"))

        self.assertIn("`second-brain search [--config PATH] [--json] [--limit N] [--] QUERY...`", row)
        self.assertIn("implemented", row)
        self.assertNotIn("NOT implemented", row)

    def test_documents_the_index_command_as_implemented(self):
        row = next(line for line in read_doc().splitlines() if line.startswith("| `second-brain index"))

        self.assertIn("implemented", row)
        self.assertNotIn("NOT implemented", row)



class StatusScanDocumentationTest(unittest.TestCase):
    def test_documents_the_status_source_scan_counts(self):
        text = read_doc()
        status_section = text[text.index("### `status`"): text.index("### Error document")]

        self.assertIn('"scan": {"notes": 2, "errors": 0}', status_section)
        for term in ("read-only scan", "has_nul", "bad_name", "IO_ERROR", "symlink", "8 MiB", "NFC", "hardlink"):
            with self.subTest(term=term):
                self.assertIn(term, status_section)

    def test_documented_status_source_example_lists_the_facts_then_the_scan_counts(self):
        text = read_doc()
        status_section = text[text.index("### `status`"): text.index("### Error document")]
        start = status_section.index('{\n  "exists"')
        document = json.loads(status_section[start: status_section.index("\n}\n```", start) + 2])

        self.assertEqual(
            list(document),
            ["exists", "is_directory", "readable", "source_writable_by_process", "source_mount_read_only", "scan"],
        )
        self.assertEqual(list(document["scan"]), ["notes", "errors"])


def json_block_after(text, marker):
    start = text.index(marker)
    start = text.index("{", start)
    end = text.index("\n```", start)
    return json.loads(text[start:end])


class IndexCommandDocumentationTest(unittest.TestCase):
    def index_section(self):
        text = read_doc()
        return text[text.index("### `index`"): text.index("### Error document")]

    def test_documents_the_complete_and_the_incomplete_index_documents_with_their_key_order(self):
        section = self.index_section()

        complete = json_block_after(section, "Complete build")
        incomplete = json_block_after(section, "Incomplete build")

        self.assertEqual(list(complete), ["schema_version", "ok", "notes", "chunks", "complete", "errors"])
        self.assertEqual(list(incomplete), ["schema_version", "ok", "notes", "chunks", "complete", "errors", "error"])
        self.assertEqual(list(incomplete["errors"][0]), ["source_path", "reason"])
        self.assertEqual(incomplete["error"]["code"], "INDEX_INCOMPLETE")

    def test_documents_the_failure_modes_of_index(self):
        section = " ".join(self.index_section().split())

        for term in ("INDEX_INCOMPLETE", "SOURCE_NOT_READ_ONLY", "FTS5_UNAVAILABLE", "IO_ERROR", "0700", "replaced", "exit 10"):
            with self.subTest(term=term):
                self.assertIn(term, section)

    def test_documents_the_status_index_section_for_a_built_index(self):
        text = read_doc()
        status_section = text[text.index("### `status`"): text.index("### `index`")]

        built = json_block_after(status_section, "With an index it has these keys")

        self.assertEqual(
            list(built),
            ["present", "state", "schema_version", "built_by_version", "notes", "chunks", "complete", "added", "updated", "deleted"],
        )
        for term in ("not_built", "fresh", "stale", "INDEX_CORRUPT"):
            with self.subTest(term=term):
                self.assertIn(term, status_section)


SEARCH_DOCUMENT_KEYS = ["schema_version", "query", "backend", "results"]
SEARCH_RESULT_KEYS = ["source_path", "source_sha256", "chunk_id", "excerpt", "line_start", "line_end", "rank", "score"]
README_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "README.md")


class SearchCommandDocumentationTest(unittest.TestCase):
    def search_section(self):
        text = read_doc()
        return text[text.index("### `search`"): text.index("### Error document")]

    def test_documents_the_search_document_and_its_result_with_their_key_order(self):
        section = self.search_section()

        document = json_block_after(section, "Document with hits")
        empty = json_block_after(section, "No hits")

        self.assertEqual(list(document), SEARCH_DOCUMENT_KEYS)
        self.assertEqual(list(document["results"][0]), SEARCH_RESULT_KEYS)
        self.assertEqual((document["schema_version"], document["backend"]), (1, "sqlite-fts5"))
        self.assertEqual(empty["results"], [])
        self.assertEqual(list(empty), SEARCH_DOCUMENT_KEYS)

    def test_documents_the_rules_a_client_relies_on(self):
        section = " ".join(self.search_section().split())

        for term in (
            "first 600 code points", "no ellipsis", "may not contain the matched words",
            "score = float(format(-rank", "higher is better", "1-based", "source_path` (UTF-8 byte order)",
            "literal", "AND, OR, NOT, NEAR", "implicit AND", "`--`", "1 to 50", "default 10", "512",
            "never absolute", "exit 0", "no fallback", "FTS5_UNAVAILABLE", "INDEX_MISSING",
            "INDEX_CORRUPT", "QUERY_INVALID", "different source root", "never reads note files",
            "never writes", "stale", "resolve", "visible `\\xNN`", "no results",
        ):
            with self.subTest(term=term):
                self.assertIn(term, section)

    def test_the_exit_table_rows_for_search_errors_no_longer_point_at_a_later_card(self):
        rows = {}
        for line in read_doc().splitlines():
            match = EXIT_ROW.match(line)
            if match:
                rows[match.group(2)] = line

        for code in ("FTS5_UNAVAILABLE", "INDEX_MISSING", "INDEX_CORRUPT", "QUERY_INVALID"):
            with self.subTest(code=code):
                self.assertIn("`search`", rows[code])
                self.assertNotIn("later card", rows[code])
                self.assertNotIn("Defined now", rows[code])

    def test_the_later_cards_section_no_longer_promises_search(self):
        text = read_doc()
        later = text[text.index("## What later cards add"):]

        self.assertNotIn("The `search` command with its JSON document", later)

    def test_the_readme_lists_search_and_no_longer_says_it_is_missing(self):
        # The README no longer prints the usage line; it shows `second-brain search sqlite keyword` and names `--json` and
        # `--limit N`. Those two flags must be options of the real `search` parser (tests/lifecycle/test_wv2_readme.py checks
        # every command and flag of the README against the parser).
        with open(README_PATH, encoding="utf-8") as readme:
            text = " ".join(readme.read().split())
        search = next(a for a in build_parser("0")._actions if isinstance(a, argparse._SubParsersAction)).choices["search"]
        options = {option for action in search._actions for option in action.option_strings}

        self.assertIn("second-brain search sqlite keyword", text)
        self.assertIn("`--json`", text)
        self.assertIn("`--limit N` (1 to 50, default 10)", text)
        self.assertTrue({"--config", "--json", "--limit"} <= options)
        self.assertNotIn("Search is not implemented yet", text)


if __name__ == "__main__":
    unittest.main()
