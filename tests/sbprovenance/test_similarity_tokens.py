"""similarity tokenizer (contract 7): TOKEN_RE tokens, the normalized mapping S/N/0 and docs word tokens.

Every text in this module is invented on the spot; nothing is copied from any project.
"""

import os
import re
import unittest

from sb_provenance import similarity
from sbprovenance import REPO_ROOT

DOC_PATH = os.path.join(REPO_ROOT, "docs", "provenance", "TOOL_CONTRACT.md")


def code(text):
    return similarity.tokenize_code(text).tokens


def docs(text):
    return similarity.tokenize_docs(text).tokens


def normalized(text):
    return similarity.normalized_tokens(code(text))


class TokenPatternTests(unittest.TestCase):
    def test_pattern_text_is_the_contract_text_character_by_character(self):
        with open(DOC_PATH, encoding="utf-8") as handle:
            text = handle.read()
        start_mark, end_mark = "`TOKEN_RE` = `", "` over the whole file"
        start = text.index(start_mark) + len(start_mark)
        self.assertEqual(similarity.TOKEN_PATTERN, text[start:text.index(end_mark, start)])

    def test_compiled_pattern_is_built_from_the_pattern_text(self):
        self.assertEqual(similarity.TOKEN_RE.pattern, similarity.TOKEN_PATTERN)
        self.assertEqual(similarity.TOKEN_RE.flags & re.IGNORECASE, 0)


class StringTokenTests(unittest.TestCase):
    def test_double_quoted_string_is_one_token(self):
        self.assertEqual(code('x = "two words"'), ["x", "=", '"two words"'])

    def test_single_quoted_string_is_one_token(self):
        self.assertEqual(code("x = 'two words'"), ["x", "=", "'two words'"])

    def test_other_quote_inside_a_string_does_not_end_it(self):
        self.assertEqual(code("""a = "it's" + 'say "hi"'"""), ["a", "=", '"it\'s"', "+", """'say "hi"'"""])

    def test_escaped_quote_does_not_end_a_string(self):
        self.assertEqual(code('s = "a\\"b" + t'), ["s", "=", '"a\\"b"', "+", "t"])
        self.assertEqual(code("s = 'a\\'b' + t"), ["s", "=", "'a\\'b'", "+", "t"])

    def test_escaped_backslash_before_the_closing_quote(self):
        self.assertEqual(code('s = "a\\\\" + t'), ["s", "=", '"a\\\\"', "+", "t"])

    def test_empty_strings(self):
        self.assertEqual(code("a = '' + \"\""), ["a", "=", "''", "+", '""'])

    def test_unterminated_string_gives_a_lone_quote_and_the_rest_as_tokens(self):
        self.assertEqual(code('x = "abc def'), ["x", "=", '"', "abc", "def"])
        self.assertEqual(code("x = 'abc"), ["x", "=", "'", "abc"])

    def test_a_string_never_crosses_a_line(self):
        self.assertEqual(code('"abc\ndef"'), ['"', "abc", "def", '"'])

    def test_a_backslash_before_a_newline_does_not_continue_the_string(self):
        self.assertEqual(code('"abc\\\ndef"'), ['"', "abc", "\\", "def", '"'])

    def test_a_quote_inside_a_comment_is_just_text_to_the_tokenizer(self):
        self.assertEqual(code("# it's fine\nx = 1"), ["#", "it", "'", "s", "fine", "x", "=", "1"])


class WordAndNumberTokenTests(unittest.TestCase):
    def test_identifiers(self):
        self.assertEqual(code("foo_bar1 _x X9 a"), ["foo_bar1", "_x", "X9", "a"])

    def test_numbers_swallow_letters_digits_underscores_and_dots(self):
        self.assertEqual(code("0x1F 1.5e3 10_000 3.foo 7"), ["0x1F", "1.5e3", "10_000", "3.foo", "7"])

    def test_a_number_stops_at_punctuation(self):
        self.assertEqual(code("f(10)+2"), ["f", "(", "10", ")", "+", "2"])

    def test_a_digit_starts_a_number_not_an_identifier(self):
        self.assertEqual(code("9lives"), ["9lives"])

    def test_punctuation_is_one_character_per_token(self):
        self.assertEqual(code("a+=b->c{}"), ["a", "+", "=", "b", "-", ">", "c", "{", "}"])

    def test_non_ascii_characters_are_single_tokens(self):
        self.assertEqual(code("caf\u00e9 = \u2192"), ["caf", "\u00e9", "=", "\u2192"])

    def test_whitespace_of_every_kind_separates_and_is_dropped(self):
        self.assertEqual(code("a\tb\r\nc  d\n\n"), ["a", "b", "c", "d"])

    def test_empty_and_blank_text_have_no_tokens(self):
        self.assertEqual(code(""), [])
        self.assertEqual(code(" \n\t\r\n"), [])


class OffsetAndLineTests(unittest.TestCase):
    def test_offsets_are_token_start_positions(self):
        text = 'x = "a b"\n  y(10)\n'
        found = similarity.tokenize_code(text)
        self.assertEqual(len(found.tokens), len(found.offsets))
        for token, offset in zip(found.tokens, found.offsets):
            self.assertEqual(text[offset:offset + len(token)], token)

    def test_line_of_counts_newlines_before_the_token(self):
        found = similarity.tokenize_code("a b\nc\n\n\nd e\n")
        self.assertEqual(found.tokens, ["a", "b", "c", "d", "e"])
        self.assertEqual([similarity.line_of(found, i) for i in range(5)], [1, 1, 2, 5, 5])

    def test_a_file_without_a_final_newline_and_with_crlf(self):
        found = similarity.tokenize_code("a\r\nb\r\nc")
        self.assertEqual([similarity.line_of(found, i) for i in range(3)], [1, 2, 3])

    def test_first_token_on_a_later_line_after_blank_lines(self):
        found = similarity.tokenize_code("\n\n\nz")
        self.assertEqual(similarity.line_of(found, 0), 4)


class NormalizedViewTests(unittest.TestCase):
    def test_strings_become_S_identifiers_N_numbers_0_and_punctuation_stays(self):
        self.assertEqual(normalized("total = count + 12 * 'tag' - \"x\""),
                         ["N", "=", "N", "+", "0", "*", "S", "-", "S"])

    def test_every_identifier_shape_is_N(self):
        self.assertEqual(normalized("a _ _x X1 foo_bar"), ["N", "N", "N", "N", "N"])

    def test_every_number_shape_is_0(self):
        self.assertEqual(normalized("0 7 0x1F 1.5e3 10_000 3.foo"), ["0"] * 6)

    def test_empty_and_escaped_strings_are_S(self):
        self.assertEqual(normalized("'' \"\" 'a\\'b'"), ["S", "S", "S"])

    def test_a_lone_quote_from_an_unterminated_string_is_not_a_string(self):
        self.assertEqual(normalized('"abc'), ['"', "N"])
        self.assertEqual(normalized("'"), ["'"])

    def test_non_ascii_characters_and_punctuation_are_unchanged(self):
        self.assertEqual(normalized("\u00e9 \u2192 ( ) ;"), ["\u00e9", "\u2192", "(", ")", ";"])

    def test_renamed_variables_give_the_same_normalized_tokens_but_different_exact_tokens(self):
        first, second = "alpha = beta + 1", "gamma = delta + 2"
        self.assertNotEqual(code(first), code(second))
        self.assertEqual(normalized(first), normalized(second))

    def test_the_mapping_keeps_the_token_count_and_the_input_is_not_changed(self):
        tokens = code("a = 'b' + 1")
        before = list(tokens)
        self.assertEqual(len(similarity.normalized_tokens(tokens)), len(tokens))
        self.assertEqual(tokens, before)


class DocsTokenTests(unittest.TestCase):
    def test_words_are_lower_cased_alphanumeric_runs(self):
        self.assertEqual(docs("Hello WORLD_x9 foo-bar, 42nd!"), ["hello", "world", "x9", "foo", "bar", "42nd"])

    def test_upper_and_lower_case_give_the_same_tokens(self):
        self.assertEqual(docs("The Quick BROWN fox"), docs("the quick brown FOX"))

    def test_non_ascii_letters_and_punctuation_are_not_tokens(self):
        self.assertEqual(docs("caf\u00e9 \u2192 ok"), ["caf", "ok"])

    def test_offsets_and_lines_of_doc_tokens(self):
        text = "First Line\n\nSecond line here\n"
        found = similarity.tokenize_docs(text)
        self.assertEqual(found.tokens, ["first", "line", "second", "line", "here"])
        self.assertEqual([similarity.line_of(found, i) for i in range(5)], [1, 1, 3, 3, 3])
        for token, offset in zip(found.tokens, found.offsets):
            self.assertEqual(text.lower()[offset:offset + len(token)], token)

    def test_a_character_that_changes_length_when_lower_cased_keeps_line_numbers_right(self):
        found = similarity.tokenize_docs("\u0130\u0130\u0130 a\nb\n")
        self.assertEqual(found.tokens[-2:], ["a", "b"])
        self.assertEqual(similarity.line_of(found, len(found.tokens) - 1), 2)


if __name__ == "__main__":
    unittest.main()
