import os
import unittest

from hermes_second_brain.adapters.sqlite_index_reader import SEARCH_SQL
from hermes_second_brain.adapters.sqlite_index_schema import SCHEMA_STATEMENTS, meta_rows
from hermes_second_brain.domain import chunking, query
from hermes_second_brain.domain.index_snapshot import INDEX_TOKENIZER, IndexMeta

DOC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "docs", "INDEX_CONTRACT.md")


def read_doc():
    with open(DOC_PATH, encoding="utf-8") as doc:
        return doc.read()


class ChunkingSectionTest(unittest.TestCase):
    def test_document_has_chunking_and_text_folding_sections(self):
        doc = read_doc()

        self.assertIn("\n## Chunking\n", doc)
        self.assertIn("\n## Text folding\n", doc)

    def test_documented_numbers_match_the_chunking_constants(self):
        doc = read_doc()
        floor, limit = chunking.WINDOW_CUT_SEARCH_FLOOR, chunking.MAX_CHUNK_CODE_POINTS

        self.assertIn(f"**{limit:,} Unicode code points**", doc)
        self.assertIn(f"`(start + {floor}, start + {limit}]`", doc)
        self.assertIn(f"`start = end - {chunking.WINDOW_OVERLAP_CODE_POINTS}`", doc)
        self.assertIn(f"whitespace at paragraph offset `start + {floor}` gives `e = start + {floor + 1}`", " ".join(doc.split()))


def section(doc, title):
    start = doc.index(f"\n## {title}\n")
    following = doc.find("\n## ", start + 1)
    return doc[start : following if following != -1 else len(doc)]


def normalised(text):
    return " ".join(text.split())


class IndexSectionsTest(unittest.TestCase):
    def test_document_has_the_schema_build_and_equivalence_sections(self):
        doc = read_doc()

        for title in ("Schema", "Build and replace", "Logical equivalence"):
            with self.subTest(title=title):
                self.assertIn(f"\n## {title}\n", doc)

    def test_schema_section_shows_the_ddl_the_builder_runs(self):
        schema = normalised(section(read_doc(), "Schema"))

        for statement in SCHEMA_STATEMENTS:
            with self.subTest(statement=statement[:30]):
                self.assertIn(normalised(statement), schema)

    def test_schema_section_lists_every_meta_key_and_the_tokenizer(self):
        schema = section(read_doc(), "Schema")

        for key, _ in meta_rows(IndexMeta("v", "r", True, 0)):
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", schema)
        self.assertIn(INDEX_TOKENIZER, schema)

    def test_schema_section_states_what_the_index_never_stores(self):
        schema = normalised(section(read_doc(), "Schema"))

        for phrase in ("never stores the absolute source root", "no timestamps", "relative", "INDEX_CORRUPT"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, schema)

    def test_build_section_describes_the_protocol_and_its_failure_guarantees(self):
        build = normalised(section(read_doc(), "Build and replace"))

        for phrase in (
            "0700",
            "temporary",
            "PRAGMA integrity_check",
            "integrity-check",
            "os.replace",
            "byte-identical",
            "journal_mode=DELETE",
            "never WAL",
            "FTS5_UNAVAILABLE",
            "INDEX_INCOMPLETE",
            "root_id",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, build)

    def test_equivalence_section_names_the_dump_helper_and_what_it_covers(self):
        equivalence = normalised(section(read_doc(), "Logical equivalence"))

        for phrase in ("dump_logical_index", "SELECT rowid, folded_text FROM chunk_fts", "re-created", "mtime"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, equivalence)


class SearchSectionTest(unittest.TestCase):
    def search_section(self):
        return normalised(section(read_doc(), "Search"))

    def test_document_has_a_search_section(self):
        self.assertIn("\n## Search\n", read_doc())

    def test_search_section_shows_the_query_the_adapter_runs(self):
        self.assertIn(normalised(SEARCH_SQL), self.search_section())

    def test_search_section_documents_query_construction_and_ranking(self):
        search = self.search_section()

        for phrase in (
            "MAX_QUERY_CODE_POINTS",
            "512",
            "32 words",
            "NUL",
            "fold_text",
            'doubling every `"`',
            "implicit AND",
            "literal",
            "NEAR",
            "ORDER BY f.rank, c.path, c.ordinal",
            ".9g",
            "never rounded to 6 decimals",
            "first 600 code points",
            "root_id",
            "mode=ro",
            "PRAGMA query_only=ON",
            "INDEX_MISSING",
            "INDEX_CORRUPT",
            "FTS5_UNAVAILABLE",
            "QUERY_INVALID",
            "tokenizes to nothing",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, search)

    def test_documented_numbers_match_the_query_policy_constants(self):
        search = self.search_section()

        self.assertIn(f"{query.MAX_QUERY_CODE_POINTS} code points", search)
        self.assertIn(f"{query.MAX_TERMS} words", search)
        self.assertIn(f"first {query.EXCERPT_CODE_POINTS} code points", search)
        self.assertIn(f"{query.MIN_LIMIT} to {query.MAX_LIMIT}", search)
        self.assertIn(f"`{query.BACKEND_NAME}`", search)


if __name__ == "__main__":
    unittest.main()
