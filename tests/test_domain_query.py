import unittest

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.query import (
    BACKEND_NAME,
    DEFAULT_LIMIT,
    EXCERPT_CODE_POINTS,
    MAX_LIMIT,
    MAX_QUERY_CODE_POINTS,
    MAX_TERMS,
    excerpt_of,
    parse_query,
    require_limit,
    score_of,
)


def invalid(test, function, *arguments):
    with test.assertRaises(SecondBrainError) as caught:
        function(*arguments)
    test.assertIs(caught.exception.code, ErrorCode.QUERY_INVALID)
    return caught.exception


class ConstantsTest(unittest.TestCase):
    def test_the_documented_limits(self):
        self.assertEqual(
            (BACKEND_NAME, DEFAULT_LIMIT, MAX_LIMIT, MAX_QUERY_CODE_POINTS, MAX_TERMS, EXCERPT_CODE_POINTS),
            ("sqlite-fts5", 10, 50, 512, 32, 600),
        )


class ParseQueryTest(unittest.TestCase):
    def test_splits_on_whitespace_and_quotes_every_term(self):
        query = parse_query("  alpha \t beta\nGamma ")

        self.assertEqual(query.terms, ("alpha", "beta", "Gamma"))
        self.assertEqual(query.match_expression, '"alpha" "beta" "Gamma"')

    def test_text_is_the_words_joined_by_single_spaces_without_folding(self):
        cases = (
            ("alpha beta", "alpha beta"),
            ("  alpha   beta  ", "alpha beta"),
            ("alpha\tbeta\nGamma", "alpha beta Gamma"),
            ("alpha\u00a0\u00a0beta", "alpha beta"),
            ("\u0130stanbul   ISPARTA \u0131\u015f\u0131k", "\u0130stanbul ISPARTA \u0131\u015f\u0131k"),
        )
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(parse_query(raw).text, expected)

    def test_folds_the_turkish_dotted_and_dotless_i_before_quoting(self):
        self.assertEqual(parse_query("İstanbul ISPARTA ısparta ışık").match_expression, '"istanbul" "ISPARTA" "isparta" "işik"')

    def test_doubles_embedded_double_quotes(self):
        self.assertEqual(parse_query('say "hi" a"b').match_expression, '"say" """hi""" "a""b"')

    def test_operators_and_syntax_characters_are_literal_quoted_terms(self):
        words = ["AND", "OR", "NOT", "NEAR(", '"', "*", "-x", "title:foo", "(", ")", "^x", "x-y", "NEAR/2"]

        query = parse_query(" ".join(words))

        self.assertEqual(query.match_expression, " ".join('"' + word.replace('"', '""') + '"' for word in words))

    def test_a_term_is_never_empty_after_folding(self):
        self.assertTrue(all(term for term in parse_query("a \u0307 b").terms))

    def test_rejects_empty_and_whitespace_only_text(self):
        for text in ("", " ", " \t\n ", "\u00a0\u2003"):
            with self.subTest(text=text):
                invalid(self, parse_query, text)

    def test_rejects_more_than_512_code_points_but_accepts_exactly_512(self):
        self.assertEqual(len(parse_query("a" * 512).terms), 1)
        invalid(self, parse_query, "a" * 513)

    def test_the_length_limit_counts_code_points_not_bytes(self):
        self.assertEqual(len(parse_query("ş" * 512).terms), 1)

    def test_rejects_more_than_32_terms_but_accepts_exactly_32(self):
        self.assertEqual(len(parse_query(" ".join(["w"] * 32)).terms), 32)
        invalid(self, parse_query, " ".join(["w"] * 33))

    def test_rejects_nul_and_lone_surrogates(self):
        for text in ("a\x00b", "\x00", "a\ud800b", "\udfff"):
            with self.subTest(text=repr(text)):
                invalid(self, parse_query, text)

    def test_keeps_other_control_characters_as_term_text(self):
        self.assertEqual(parse_query("a\x1bb").terms, ("a\x1bb",))

    def test_the_error_message_names_the_problem_without_echoing_the_query(self):
        error = invalid(self, parse_query, "x" * 600)

        self.assertIn("512", error.message)
        self.assertNotIn("xxxx", error.message)


class RequireLimitTest(unittest.TestCase):
    def test_accepts_the_range_one_to_fifty(self):
        for limit in (1, 10, 50):
            with self.subTest(limit=limit):
                self.assertEqual(require_limit(limit), limit)

    def test_rejects_values_outside_the_range(self):
        for limit in (0, -1, 51, 10**9):
            with self.subTest(limit=limit):
                invalid(self, require_limit, limit)

    def test_rejects_booleans_and_non_integers(self):
        for limit in (True, False, 1.5, "5", None):
            with self.subTest(limit=limit):
                invalid(self, require_limit, limit)


class ExcerptTest(unittest.TestCase):
    def test_short_text_is_returned_unchanged(self):
        self.assertEqual(excerpt_of("kısa\nmetin"), "kısa\nmetin")

    def test_long_text_is_cut_at_600_code_points_without_an_ellipsis(self):
        text = "ş" * 599 + "ab" + "tail"

        excerpt = excerpt_of(text)

        self.assertEqual(excerpt, text[:600])
        self.assertEqual(len(excerpt), 600)
        self.assertTrue(text.startswith(excerpt))

    def test_exactly_600_code_points_is_kept_whole(self):
        self.assertEqual(excerpt_of("x" * 600), "x" * 600)


class ScoreTest(unittest.TestCase):
    def test_score_is_the_negated_rank_with_nine_significant_digits(self):
        table = [
            (-1.0, 1.0),
            (-2.5, 2.5),
            (-1.23456789012, 1.23456789),
            (-0.00000123456789012, 0.00000123456789),
            (-0.0, 0.0),
            (0.0, 0.0),
        ]
        for rank, expected in table:
            with self.subTest(rank=rank):
                self.assertEqual(score_of(rank), expected)

    def test_a_zero_rank_never_gives_negative_zero(self):
        self.assertEqual(repr(score_of(0.0)), "0.0")
        self.assertEqual(repr(score_of(-0.0)), "0.0")

    def test_small_scores_stay_distinct(self):
        self.assertLess(score_of(-1.0e-6), score_of(-2.0e-6))


if __name__ == "__main__":
    unittest.main()
