import json
import unittest

from hermes_second_brain.adapters.json_presenter import JsonPresenter
from hermes_second_brain.adapters.text_presenter import TextPresenter
from hermes_second_brain.usecases.search_notes import Hit, SearchResponse

SHA = "ab" * 32
RESULT_KEYS = ["source_path", "source_sha256", "chunk_id", "excerpt", "line_start", "line_end", "rank", "score"]


def hit(rank=1, path="notes/a.md", excerpt="alpha line\nsecond line", score=1.5):
    return Hit(path, SHA, "c" * 32, excerpt, 3, 4, rank, score)


def response(*hits, query="alpha beta"):
    return SearchResponse(query, "sqlite-fts5", tuple(hits))


class JsonSearchTest(unittest.TestCase):
    def render(self, search_response):
        presentation = JsonPresenter().search(search_response)
        self.assertEqual(presentation.stderr, "")
        self.assertTrue(presentation.stdout.endswith("}\n"))
        return presentation.stdout

    def test_document_has_the_documented_top_level_keys_in_order(self):
        document = json.loads(self.render(response(hit())))

        self.assertEqual(list(document), ["schema_version", "query", "backend", "results"])
        self.assertEqual((document["schema_version"], document["query"], document["backend"]), (1, "alpha beta", "sqlite-fts5"))

    def test_each_result_has_exactly_the_documented_keys_in_order(self):
        document = json.loads(self.render(response(hit(), hit(rank=2, path="b.md", score=0.25))))

        self.assertEqual([list(result) for result in document["results"]], [RESULT_KEYS, RESULT_KEYS])
        self.assertEqual(
            document["results"][1],
            {
                "source_path": "b.md",
                "source_sha256": SHA,
                "chunk_id": "c" * 32,
                "excerpt": "alpha line\nsecond line",
                "line_start": 3,
                "line_end": 4,
                "rank": 2,
                "score": 0.25,
            },
        )

    def test_no_hits_is_an_empty_results_array(self):
        self.assertEqual(json.loads(self.render(response()))["results"], [])

    def test_is_pretty_printed_utf8_text_with_invisible_characters_escaped(self):
        text = self.render(response(hit(path="ş\u202e.md", excerpt="a\u2028b\x1b[31m\x7f"), query="ışık"))

        self.assertIn("ışık", text)
        self.assertIn("ş\\u202e.md", text)
        self.assertIn("a\\u2028b\\u001b[31m\\u007f", text)
        self.assertTrue(text.startswith('{\n  "schema_version": 1,\n  "query"'))
        self.assertEqual(json.loads(text)["results"][0]["excerpt"], "a\u2028b\x1b[31m\x7f")


class TextSearchTest(unittest.TestCase):
    def render(self, search_response):
        presentation = TextPresenter().search(search_response)
        self.assertEqual(presentation.stderr, "")
        return presentation.stdout

    def test_prints_a_header_line_then_the_excerpt_indented_four_spaces(self):
        text = self.render(response(hit(), hit(rank=2, path="sub/b.md", excerpt="only", score=0.000001234)))

        self.assertEqual(
            text,
            "1. notes/a.md:3-4  1.5\n    alpha line\n    second line\n2. sub/b.md:3-4  1.234e-06\n    only\n",
        )

    def test_blank_excerpt_lines_are_indented_too(self):
        self.assertEqual(self.render(response(hit(excerpt="a\n\nb"))), "1. notes/a.md:3-4  1.5\n    a\n    \n    b\n")

    def test_control_characters_in_the_excerpt_are_shown_as_visible_escapes(self):
        text = self.render(response(hit(excerpt="\x1b[31mred\x1b[0m\ttab\u202edrawol\x85\x7f\x00")))

        self.assertNotIn("\x1b", text)
        self.assertIn("    \\x1b[31mred\\x1b[0m\ttab\\u202edrawol\\x85\\x7f\\x00", text)

    def test_control_characters_in_the_path_are_escaped_in_the_header(self):
        text = self.render(response(hit(path="a\x1b[2J\u202eb.md")))

        self.assertTrue(text.startswith("1. a\\x1b[2J\\u202eb.md:3-4  1.5\n"), text)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\u202e", text)

    def test_a_newline_in_the_path_cannot_start_a_forged_result_line(self):
        text = self.render(response(hit(path="a.md\n2. forged.md:1-1  9.9")))

        self.assertEqual(text.split("\n")[0], "1. a.md\\n2. forged.md:1-1  9.9:3-4  1.5")
        self.assertEqual(len([line for line in text.split("\n") if not line.startswith("    ") and line]), 1)

    def test_an_excerpt_with_embedded_separators_stays_on_indented_lines(self):
        text = self.render(response(hit(excerpt="a\u2028b\u2029c")))

        self.assertEqual(text, "1. notes/a.md:3-4  1.5\n    a\\u2028b\\u2029c\n")

    def test_no_hits_prints_a_single_notice_line(self):
        self.assertEqual(self.render(response()), "no results\n")


if __name__ == "__main__":
    unittest.main()
