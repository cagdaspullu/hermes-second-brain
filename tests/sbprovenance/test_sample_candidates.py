"""sample candidates (contract 8): each kind with its thresholds on both sides of the boundary, and the scope.

This module also holds the helpers of the other sample test modules: sized texts, vectors assembled from fragments
at run time (no secret-shaped or licence-text-shaped literal in the tree) and a temporary tree world.

Decisions where the contract is silent are pinned here (see the sample module docstring). All text is invented at
run time or plain words; secret-shaped text is not needed in this module.
"""

import json
import os
import unittest

from sb_provenance import sample
from sbprovenance.test_textscan_rules import World, j, run_cli


# ---- helpers that the other sample test modules import ----

def sized(chars, words, ch="q"):
    """A text of exactly `chars` characters made of exactly `words` words (single spaces), all of the letter `ch`."""
    assert words >= 1 and chars >= 2 * words - 1, (chars, words)
    letters = chars - (words - 1)
    base, extra = divmod(letters, words)
    text = " ".join(ch * (base + (1 if index < extra else 0)) for index in range(words))
    assert len(text) == chars and len(text.split()) == words
    return text


def filler(label="plain"):
    """Seven ordinary words (no rule matches them), different for each label."""
    return " ".join([label, "words", "that", "say", "nothing", "special", "here"])


def assign(name, text):
    return "%s = %r\n" % (name, text)


# One vector per dropped rule family of contract 8 (N1-N4 L1 L2 S1-S8 E1 P1 U1), each built from fragments.
FAMILY_VECTORS = {
    "N1_copyright": j("Cop", "yright 2020 somebody"),
    "N2_all_rights": j("All rights ", "reserved by someone"),
    "N3_spdx": j("SPDX-", "License-Identifier: something"),
    "N4_licence_grant": j("Permission is hereby ", "granted to anyone"),
    "L1_licence_name": j("under the G", "PL-3.0 terms"),
    "L2_mit_word": j("the M", "IT terms"),
    "S1_private_key": j("-----BEGIN ", "RSA PRIVATE KEY-----"),
    "S2_aws_key_id": j("AK", "IA", "A" * 16),
    "S3_github_token": j("gh", "p_", "a" * 36),
    "S4_slack_token": j("xo", "xb-", "1" * 12),
    "S5_jwt": j("ey", "J", "a" * 10, ".", "b" * 10, ".", "c" * 10),
    "S6_assigned_secret": j("api", "_key = \"", "x" * 10, "\""),
    "S7_long_hex": "a1b2c3d4" * 6,
    "S8_sk_style_key": j("s", "k-", "a" * 24),
    "E1_email": j("someone", "@", "example", ".org"),
    "P1_abs_path": j("/ho", "me/someone/file"),
    "U1_url": j("http", "s://", "example.org/page"),
}


class SampleWorld(World):
    """A temporary subject tree; `sample` runs through the command line."""

    def sample(self, out=None):
        return run_cli("sample", self.root, "--out", out or self.out)

    def sample_ok(self, out=None):
        code, stdout, stderr = self.sample(out)
        self.assertEqual((code, stderr), (0, ""))
        return self.load_sample(out)

    def load_sample(self, out=None):
        with open(os.path.join(out or self.out, "sample.json"), encoding="ascii") as handle:
            return json.load(handle)




def strings_of(source):
    return sample.string_candidates(sample.parse(source))


def definitions_of(source):
    return sample.definitions(sample.parse(source))


class ScopeTests(unittest.TestCase):
    def test_python_files_under_the_four_product_roots_are_in_scope(self):
        for path in ("src/a.py", "src/pkg/sub/a.py", "installer/x.py", "processing/y.py", "scripts/z.py"):
            with self.subTest(path=path):
                self.assertEqual(sample.scope_of(path), "python")

    def test_markdown_files_under_docs_are_in_scope(self):
        for path in ("docs/a.md", "docs/lifecycle/a.md", "docs/processing/deep/er/a.md"):
            with self.subTest(path=path):
                self.assertEqual(sample.scope_of(path), "markdown")

    def test_tests_provenance_and_docs_provenance_are_never_in_scope(self):
        for path in ("tests/a.py", "tests/lifecycle/a.py", "tests/sbprovenance/a.py", "provenance/sb_provenance/a.py",
                     "docs/provenance/README.md", "docs/provenance/TOOL_CONTRACT.md", "docs/provenance/x/y.md"):
            with self.subTest(path=path):
                self.assertIsNone(sample.scope_of(path))

    def test_everything_else_is_out_of_scope(self):
        for path in ("a.py", "README.md", "adapters/a.py", "docs/a.txt", "docs/a.py", "src/a.md", "src/a.txt",
                     "src/a.PY", "docs/a.MD", "srcx/a.py", "src", "docs", "scripts/run.sh", "installer/data.json",
                     "pyproject.toml"):
            with self.subTest(path=path):
                self.assertIsNone(sample.scope_of(path))

    def test_the_provenance_prefix_is_a_directory_prefix_not_a_name_prefix(self):
        self.assertEqual(sample.scope_of("docs/provenance_notes/a.md"), "markdown")
        self.assertIsNone(sample.scope_of("docs/provenance/a.md"))


class StringCandidateTests(unittest.TestCase):
    def test_sixty_characters_and_six_words_is_a_candidate(self):
        text = sized(60, 6)
        self.assertEqual(strings_of(assign("X", text)), [(1, text)])

    def test_fifty_nine_characters_is_not_a_candidate(self):
        self.assertEqual(strings_of(assign("X", sized(59, 6))), [])

    def test_sixty_one_characters_is_a_candidate(self):
        self.assertEqual(len(strings_of(assign("X", sized(61, 6)))), 1)

    def test_five_words_is_not_a_candidate_however_long(self):
        for chars in (60, 80, 200):
            with self.subTest(chars=chars):
                self.assertEqual(strings_of(assign("X", sized(chars, 5))), [])

    def test_six_words_with_plenty_of_characters_is_a_candidate(self):
        self.assertEqual(len(strings_of(assign("X", sized(300, 6)))), 1)

    def test_length_and_words_are_measured_after_strip(self):
        padded = "   " + sized(59, 6) + "\n\n  "
        self.assertEqual(strings_of(assign("X", padded)), [])
        exact = sized(60, 6)
        self.assertEqual(strings_of(assign("X", "  \n" + exact + "\t \n")), [(1, exact)])

    def test_words_are_separated_by_any_white_space(self):
        text = "aaaa\tbbbb\ncccc dddd  eeee\n\nffff " + "g" * 30
        self.assertEqual(len(text.split()), 7)
        self.assertGreaterEqual(len(text), 60)
        self.assertEqual(strings_of(assign("X", text)), [(1, text)])

    def test_the_text_of_a_candidate_is_the_stripped_value(self):
        text = sized(70, 7)
        self.assertEqual(strings_of(assign("X", " \n" + text + "\n ")), [(1, text)])

    def test_an_f_string_part_is_not_a_candidate(self):
        text = sized(80, 8)
        for source in (
            'X = f"%s {name}"\n' % text,
            'X = f"{name} %s"\n' % text,
            'X = f"%s"\n' % text,
            'X = f"{value:%s}"\n' % text.replace(" ", ""),
            'X = f"{\'%s\'}"\n' % text,
            'X = f"{name!r} and " "%s"\n' % text,
            'X = "%s" f"{name}"\n' % text,
        ):
            with self.subTest(source=source):
                self.assertEqual(strings_of(source), [])

    def test_a_plain_string_next_to_an_f_string_is_still_a_candidate(self):
        plain = sized(80, 8, "p")
        found = strings_of('A = f"%s {x}"\nB = %r\n' % (sized(80, 8, "f"), plain))
        self.assertEqual(found, [(2, plain)])

    def test_adjacent_plain_strings_are_one_constant(self):
        half = sized(30, 3, "a")
        other = sized(30, 3, "b")
        found = strings_of('X = (%r\n     %r)\n' % (half + " ", other))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][1], half + " " + other)

    def test_docstrings_are_strings(self):
        text = sized(90, 9)
        found = strings_of('"""%s"""\n\ndef f():\n    """%s"""\n' % (text, text.replace("q", "r")))
        self.assertEqual([line for line, _ in found], [1, 4])

    def test_the_line_is_the_first_line_of_a_multi_line_string(self):
        text = "\n".join(["line one words here"] * 4)
        found = strings_of("x = 1\nY = '''\n%s\n'''\n" % text)
        self.assertEqual(found, [(2, text)])

    def test_bytes_numbers_and_other_constants_are_not_strings(self):
        long_text = sized(90, 9)
        source = "A = %r\nB = 12345678901234567890123456789012345678901234567890123456789012345678\nC = None\nD = (1, 2)\n" % (
            long_text.encode("ascii"),)
        self.assertEqual(strings_of(source), [])

    def test_a_string_inside_a_call_or_a_default_argument_is_found(self):
        text = sized(70, 7, "m")
        found = strings_of("def f(a=%r):\n    return g(%r)\n" % (text, text.upper()))
        self.assertEqual([line for line, _ in found], [1, 2])

    def test_a_comment_is_not_a_string(self):
        self.assertEqual(strings_of("# %s\nX = 1\n" % sized(90, 9)), [])

    def test_every_string_of_one_file_is_reported_once(self):
        a, b = sized(70, 7, "a"), sized(70, 7, "b")
        found = strings_of(assign("A", a) + assign("B", b) + assign("C", a))
        self.assertEqual(sorted(text for _, text in found), sorted([a, b, a]))

    def test_the_thresholds_are_the_contract_numbers(self):
        self.assertEqual((sample.STRING_MIN_CHARS, sample.STRING_MIN_WORDS), (60, 6))


class IdentifierDefinitionTests(unittest.TestCase):
    def names(self, source):
        return [name for _, name in definitions_of(source)]

    def test_functions_classes_and_methods_are_definitions(self):
        source = "def top_level_function_name():\n    pass\n\nclass SomeClass:\n    def a_method(self):\n        def inner_one():\n            pass\n"
        self.assertEqual(sorted(self.names(source)), sorted(["top_level_function_name", "SomeClass", "a_method", "inner_one"]))

    def test_async_functions_are_definitions(self):
        self.assertEqual(self.names("async def fetch_all_the_things():\n    pass\n"), ["fetch_all_the_things"])

    def test_the_line_of_a_definition_is_its_def_line_even_with_a_decorator(self):
        self.assertEqual(definitions_of("@decorator\ndef some_decorated_function_x():\n    pass\n"),
                         [(2, "some_decorated_function_x")])

    def test_module_level_upper_case_names_are_constants(self):
        source = "SOME_LONG_CONSTANT_NAME = 1\nANOTHER_ONE: int = 2\nA, B_C = 1, 2\n"
        self.assertEqual(sorted(self.names(source)), ["A", "ANOTHER_ONE", "B_C", "SOME_LONG_CONSTANT_NAME"])

    def test_lower_case_and_mixed_case_module_variables_are_not_constants(self):
        self.assertEqual(self.names("some_long_variable_name = 1\nSome_Mixed_Name_Here = 2\n_private_long_name_x = 3\n"), [])

    def test_an_annotation_without_a_value_defines_nothing(self):
        self.assertEqual(self.names("SOME_LONG_CONSTANT_NAME: int\n"), [])

    def test_a_constant_inside_a_function_or_a_class_or_a_branch_is_not_module_level(self):
        source = ("def f():\n    INNER_LONG_CONSTANT_NAME = 1\n\nclass C:\n    CLASS_LONG_CONSTANT_NAME = 2\n\n"
                  "if True:\n    BRANCH_LONG_CONSTANT_NAME = 3\n")
        self.assertEqual(sorted(self.names(source)), ["C", "f"])

    def test_an_augmented_assignment_or_a_use_is_not_a_definition(self):
        self.assertEqual(self.names("SOME_LONG_CONSTANT_NAME += 1\nprint(OTHER_LONG_CONSTANT_NAME)\n"), [])

    def test_a_constant_name_must_start_with_a_letter_and_hold_no_lower_case(self):
        self.assertTrue(sample.is_constant_name("SOME_LONG_NAME_1"))
        self.assertTrue(sample.is_constant_name("A"))
        for name in ("_SOME_LONG_NAME", "Some_Long_Name", "some_long_name", "1_SOME_NAME", ""):
            with self.subTest(name=name):
                self.assertFalse(sample.is_constant_name(name))


class IdentifierThresholdTests(unittest.TestCase):
    def test_eighteen_characters_and_three_parts_qualifies(self):
        name = "abcdefg_hijklm_nop"
        self.assertEqual((len(name), len(name.split("_"))), (18, 3))
        self.assertTrue(sample.identifier_qualifies(name))

    def test_seventeen_characters_does_not(self):
        name = "abcdefg_hijklm_no"
        self.assertEqual(len(name), 17)
        self.assertFalse(sample.identifier_qualifies(name))

    def test_two_parts_do_not_however_long(self):
        self.assertFalse(sample.identifier_qualifies("abcdefghijklmnopqrstuvwxyz_abcdefghijklmnop"))
        self.assertTrue(sample.identifier_qualifies("abcdefghijklmnopqrstuvwxyz_abcd_e"))

    def test_empty_parts_made_by_leading_or_double_underscores_do_not_count(self):
        self.assertFalse(sample.identifier_qualifies("__abcdefghijklmnopqrstu__"))
        self.assertFalse(sample.identifier_qualifies("_abcdefghijklmnopqrst_uv"))
        self.assertTrue(sample.identifier_qualifies("__abcdefghijklm_nopq_rs__"))
        self.assertFalse(sample.identifier_qualifies("abcdefghijkl__mnopqrstuvw"))

    def test_the_thresholds_are_the_contract_numbers(self):
        self.assertEqual((sample.IDENTIFIER_MIN_CHARS, sample.IDENTIFIER_MIN_PARTS), (18, 3))


class SentenceTests(unittest.TestCase):
    def sentences(self, text):
        return sample.doc_sentences(text)

    def test_eighty_characters_is_a_candidate_and_seventy_nine_is_not(self):
        exact, short = sized(79, 12, "a") + ".", sized(78, 12, "b") + "."
        self.assertEqual((len(exact), len(short)), (80, 79))
        self.assertEqual(self.sentences(exact + "\n"), [(1, exact)])
        self.assertEqual(self.sentences(short + "\n"), [])

    def test_a_paragraph_is_joined_over_its_lines_and_starts_at_its_first_line(self):
        first, second = sized(50, 8, "a"), sized(50, 8, "b") + "."
        found = self.sentences("# Title\n\n%s\n%s\n" % (first, second))
        self.assertEqual(found, [(3, first + " " + second)])

    def test_a_paragraph_is_split_into_sentences_and_each_is_measured_alone(self):
        long_one, short_one, long_two = sized(89, 9, "a") + ".", "A short one.", sized(89, 9, "c") + "?"
        text = "%s %s\n%s\n" % (long_one, short_one, long_two)
        self.assertEqual(self.sentences(text), [(1, long_one), (2, long_two)])

    def test_a_sentence_reports_the_line_where_it_starts(self):
        one, two = sized(85, 8, "a") + ".", sized(85, 8, "b") + "."
        half = len(two) // 2
        cut = two.rfind(" ", 0, half)
        text = "%s %s\n%s\n" % (one, two[:cut], two[cut + 1:])
        self.assertEqual([line for line, _ in self.sentences(text)], [1, 1])
        self.assertEqual([line for line, _ in self.sentences("Tiny line.\n\n" + one + "\n")], [3])

    def test_a_split_needs_end_punctuation_followed_by_white_space(self):
        text = sized(40, 6, "a") + ".b" + sized(40, 6, "c") + "!x " + sized(30, 5, "d") + ".\n"
        found = self.sentences(text)
        self.assertEqual(len(found), 1)

    def test_the_last_sentence_may_lack_end_punctuation(self):
        text = sized(95, 9, "a")
        self.assertEqual(self.sentences(text + "\n"), [(1, text)])

    def test_headings_are_not_sentences(self):
        long_text = sized(90, 9)
        for heading in ("# " + long_text, "### " + long_text, "   ## " + long_text + " ##", "###### " + long_text):
            with self.subTest(heading=heading[:12]):
                self.assertEqual(self.sentences(heading + "\n"), [])

    def test_a_setext_heading_is_not_a_sentence(self):
        long_text = sized(90, 9)
        for underline in ("=" * 10, "-" * 10, "===", "---"):
            with self.subTest(underline=underline):
                self.assertEqual(self.sentences(long_text + "\n" + underline + "\n"), [])

    def test_a_hash_without_a_space_is_not_a_heading(self):
        text = "#" + sized(89, 9, "a") + "."
        self.assertEqual(self.sentences(text + "\n"), [(1, text)])

    def test_table_rows_are_not_sentences(self):
        cell = sized(90, 9)
        for table in ("| %s | b |\n|---|---|\n| %s | c |\n" % (cell, cell), "%s | b |\n--- | ---\n" % cell,
                      "| %s\n" % cell, "%s |\n" % cell, "a | b\n:--- | ---:\n"):
            with self.subTest(table=table[:20]):
                self.assertEqual(self.sentences(table), [])

    def test_a_table_does_not_leak_into_the_paragraph_after_it(self):
        text = "| a | b |\n|---|---|\n| %s | c |\n\n%s\n" % (sized(90, 9, "t"), sized(90, 9, "p") + ".")
        found = self.sentences(text)
        self.assertEqual(found, [(5, sized(90, 9, "p") + ".")])

    def test_a_table_row_directly_after_a_paragraph_line_ends_the_paragraph(self):
        para, row = sized(85, 9, "p") + ".", "| " + sized(90, 9, "t") + " |"
        self.assertEqual(self.sentences(para + "\n" + row + "\n"), [(1, para)])

    def test_code_fences_are_not_sentences(self):
        code = sized(90, 9)
        for fence in ("```", "~~~", "````", "```python", "  ```"):
            with self.subTest(fence=fence):
                closing = fence.strip().split()[0]
                self.assertEqual(self.sentences("%s\n%s\n%s\n" % (fence, code, closing)), [])

    def test_text_after_a_closed_fence_is_a_paragraph_again(self):
        after = sized(90, 9, "z") + "."
        self.assertEqual(self.sentences("```\n%s\n```\n%s\n" % (sized(90, 9), after)), [(4, after)])

    def test_an_unclosed_fence_hides_the_rest_of_the_file(self):
        self.assertEqual(self.sentences("```\n%s\n\n%s.\n" % (sized(90, 9), sized(90, 9, "b"))), [])

    def test_a_fence_is_closed_only_by_the_same_character_and_at_least_the_same_length(self):
        after = sized(90, 9, "z") + "."
        inside = sized(90, 9, "i") + "."
        self.assertEqual(self.sentences("````\n%s\n```\n%s\n````\n%s\n" % (inside, inside, after)), [(6, after)])
        self.assertEqual(self.sentences("~~~\n%s\n```\n%s\n~~~\n%s\n" % (inside, inside, after)), [(6, after)])

    def test_a_fence_interrupts_a_paragraph(self):
        before = sized(85, 9, "p") + "."
        self.assertEqual(self.sentences("%s\n```\ncode\n```\n" % before), [(1, before)])

    def test_list_item_markers_are_removed_and_each_item_is_its_own_paragraph(self):
        one, two, three = (sized(85, 9, c) + "." for c in "abc")
        text = "- %s\n* %s\n+ %s\n1. %s\n2) %s\n" % (one, two, three, one.upper(), two.upper())
        self.assertEqual(self.sentences(text), [(1, one), (2, two), (3, three), (4, one.upper()), (5, two.upper())])

    def test_a_list_continuation_line_joins_its_item(self):
        first, second = sized(50, 8, "a"), sized(50, 8, "b") + "."
        self.assertEqual(self.sentences("- %s\n  %s\n" % (first, second)), [(1, first + " " + second)])

    def test_block_quote_markers_are_removed(self):
        text = sized(90, 9, "q") + "."
        self.assertEqual(self.sentences("> %s\n" % text), [(1, text)])
        self.assertEqual(self.sentences(">%s\n" % text), [(1, text)])

    def test_a_horizontal_rule_only_ends_a_paragraph(self):
        after = sized(90, 9, "z") + "."
        self.assertEqual(self.sentences("***\n\n%s\n" % after), [(3, after)])

    def test_carriage_returns_do_not_change_the_text(self):
        text = sized(60, 6, "a") + " " + sized(30, 3, "b") + "."
        self.assertEqual(self.sentences(text.replace(" ", "\r\n", 1) + "\r\n"), [(1, text)])

    def test_empty_and_blank_documents_have_no_sentences(self):
        for text in ("", "\n", "   \n\n  \n"):
            self.assertEqual(self.sentences(text), [])

    def test_the_threshold_is_the_contract_number(self):
        self.assertEqual(sample.SENTENCE_MIN_CHARS, 80)


class TreeScopeTests(SampleWorld):
    """The scanned files of a whole tree: only product code and non-provenance documents."""

    def build(self):
        text = {name: sized(80, 8, letter) for name, letter in zip("abcdefghij", "ghijklmnop")}
        self.put("src/pkg/a.py", assign("A_TEXT", text["a"]))
        self.put("installer/b.py", assign("B_TEXT", text["b"]))
        self.put("processing/c.py", assign("C_TEXT", text["c"]))
        self.put("scripts/d.py", assign("D_TEXT", text["d"]))
        self.put("docs/lifecycle/e.md", text["e"] + ".\n")
        self.put("tests/f.py", assign("F_TEXT", text["f"]))
        self.put("tests/lifecycle/g.py", assign("G_TEXT", text["g"]))
        self.put("provenance/sb_provenance/h.py", assign("H_TEXT", text["h"]))
        self.put("docs/provenance/README.md", text["i"] + ".\n")
        self.put("docs/provenance/deep/j.md", text["j"] + ".\n")
        self.put("adapters/k.py", assign("K_TEXT", sized(80, 8, "q")))
        self.put("README.md", sized(80, 8, "r") + ".\n")
        return text

    def test_only_scoped_files_are_scanned_and_sampled(self):
        self.build()
        result = sample.build_result(self.root)
        self.assertEqual(result["scanned_files"], {"python": 4, "markdown": 1})
        paths = sorted(item["path"] for item in result["sample"])
        self.assertEqual(paths, ["docs/lifecycle/e.md", "installer/b.py", "processing/c.py", "scripts/d.py",
                                 "src/pkg/a.py"])

    def test_tests_provenance_and_docs_provenance_text_never_reaches_any_count(self):
        text = self.build()
        result = sample.build_result(self.root)
        found = sorted(item["query"] for item in result["sample"])
        self.assertEqual(found, sorted(text[name] + ("." if name == "e" else "") for name in "abcde"))
        self.assertEqual(result["candidates_found"]["string"], 4)
        self.assertEqual(result["candidates_found"]["doc_sentence"], 1)

    def test_identifiers_of_tests_and_provenance_do_not_make_a_name_defined_twice(self):
        self.put("src/a.py", "def a_function_name_here():\n    pass\n")
        self.put("tests/a.py", "def a_function_name_here():\n    pass\n")
        self.put("provenance/sb_provenance/a.py", "def a_function_name_here():\n    pass\n")
        result = sample.build_result(self.root)
        self.assertEqual([item["query"] for item in result["sample"]], ["a_function_name_here"])

    def test_a_symlink_is_not_followed_into_the_scope(self):
        import os
        self.put("elsewhere/x.py", assign("X", sized(80, 8, "x")))
        os.makedirs(os.path.join(self.root, "src"))
        os.symlink("../elsewhere/x.py", os.path.join(self.root, "src", "link.py"))
        result = sample.build_result(self.root)
        self.assertEqual((result["scanned_files"], result["sample"]), ({"python": 0, "markdown": 0}, []))

    def test_a_binary_file_with_a_scoped_name_is_not_scanned(self):
        self.put("src/blob.py", b"\xff\xfe\x00 not text")
        self.put("docs/blob.md", b"\x00\x01")
        result = sample.build_result(self.root)
        self.assertEqual((result["scanned_files"], result["unreadable"], result["parse_failures"]),
                         ({"python": 0, "markdown": 0}, [], []))

    def test_a_python_file_that_does_not_parse_is_recorded_and_the_run_goes_on(self):
        self.put("src/bad.py", "def (:\n")
        self.put("src/good.py", assign("G", sized(80, 8, "g")))
        result = sample.build_result(self.root)
        self.assertEqual(result["parse_failures"], [{"path": "src/bad.py", "error": "SyntaxError"}])
        self.assertEqual(result["scanned_files"]["python"], 2)
        self.assertEqual(len(result["sample"]), 1)

    def test_a_file_with_an_invalid_escape_parses_without_a_warning_error(self):
        self.put("src/esc.py", "X = '\\d+ %s'\n" % sized(80, 8, "e"))
        result = sample.build_result(self.root)
        self.assertEqual(result["parse_failures"], [])
        self.assertEqual(result["candidates_found"]["string"], 1)

    def test_a_byte_order_mark_does_not_break_parsing(self):
        self.put("src/bom.py", b"\xef\xbb\xbf" + assign("X", sized(80, 8, "b")).encode("ascii"))
        result = sample.build_result(self.root)
        self.assertEqual((result["parse_failures"], result["candidates_found"]["string"]), ([], 1))

    def test_a_python_file_over_two_mebibytes_is_skipped_and_reported(self):
        self.put("src/big.py", b"#" * (2 * 1024 * 1024 + 1) + b"\n")
        self.put("docs/big.md", b"z" * (2 * 1024 * 1024 - 1) + b"\n")
        result = sample.build_result(self.root)
        self.assertEqual(result["skipped_large"], [{"path": "src/big.py", "size": 2 * 1024 * 1024 + 2}])
        self.assertEqual(result["scanned_files"], {"python": 0, "markdown": 1})


class IdentifierDefinedOnceTests(SampleWorld):
    """An identifier is a candidate only when exactly one definition site of that name exists in the scanned code."""

    NAME = "a_function_name_that_is_long"

    def queries(self):
        return [item["query"] for item in sample.build_result(self.root)["sample"] if item["kind"] == "identifier"]

    def test_a_name_defined_once_is_a_candidate(self):
        self.put("src/a.py", "def %s():\n    pass\n" % self.NAME)
        self.assertEqual(self.queries(), [self.NAME])

    def test_a_name_defined_twice_in_one_file_is_not_a_candidate(self):
        self.put("src/a.py", "def %s():\n    pass\n\ndef %s():\n    pass\n" % (self.NAME, self.NAME))
        self.assertEqual(self.queries(), [])

    def test_a_name_defined_in_two_files_is_not_a_candidate(self):
        self.put("src/a.py", "def %s():\n    pass\n" % self.NAME)
        self.put("installer/b.py", "def %s():\n    pass\n" % self.NAME)
        self.assertEqual(self.queries(), [])

    def test_two_methods_of_different_classes_with_one_name_are_not_a_candidate(self):
        self.put("src/a.py", "class One:\n    def %s(self):\n        pass\n\nclass Two:\n    def %s(self):\n        pass\n"
                 % (self.NAME, self.NAME))
        self.assertEqual(self.queries(), [])

    def test_a_function_and_a_class_with_one_name_are_not_a_candidate(self):
        self.put("src/a.py", "def %s():\n    pass\n\nclass %s:\n    pass\n" % (self.NAME, self.NAME))
        self.assertEqual(self.queries(), [])

    def test_a_function_and_a_constant_with_one_name_are_not_a_candidate(self):
        name = self.NAME.upper()
        self.put("src/a.py", "def %s():\n    pass\n" % name)
        self.put("src/b.py", "%s = 1\n" % name)
        self.assertEqual(self.queries(), [])

    def test_a_constant_assigned_twice_at_module_level_is_not_a_candidate(self):
        name = self.NAME.upper()
        self.put("src/a.py", "%s = 1\n%s = 2\n" % (name, name))
        self.assertEqual(self.queries(), [])

    def test_a_name_defined_three_times_is_not_a_candidate(self):
        for index in range(3):
            self.put("src/m%d.py" % index, "def %s():\n    pass\n" % self.NAME)
        self.assertEqual(self.queries(), [])

    def test_async_and_nested_definitions_count_as_definitions(self):
        self.put("src/a.py", "async def %s():\n    pass\n" % self.NAME)
        self.put("src/b.py", "def outer():\n    def %s():\n        pass\n" % self.NAME)
        self.assertEqual(self.queries(), [])

    def test_only_the_defined_once_name_of_two_is_a_candidate(self):
        other = "another_function_name_long"
        self.put("src/a.py", "def %s():\n    pass\n\ndef %s():\n    pass\n" % (self.NAME, other))
        self.put("src/b.py", "def %s():\n    pass\n" % self.NAME)
        self.assertEqual(self.queries(), [other])

    def test_a_use_or_a_call_of_the_name_is_not_a_second_definition(self):
        self.put("src/a.py", "def %s():\n    pass\n\n%s()\nx = %s\n" % (self.NAME, self.NAME, self.NAME))
        self.assertEqual(self.queries(), [self.NAME])

    def test_a_short_name_defined_twice_does_not_matter_and_a_long_one_is_counted_across_scopes(self):
        self.put("src/a.py", "def tiny():\n    pass\n\ndef tiny():\n    pass\n\ndef %s():\n    pass\n" % self.NAME)
        self.assertEqual(self.queries(), [self.NAME])

    def test_the_parse_failure_of_one_file_does_not_hide_a_definition_of_another(self):
        self.put("src/bad.py", "def (:\n")
        self.put("src/a.py", "def %s():\n    pass\n" % self.NAME)
        self.assertEqual(self.queries(), [self.NAME])


class SentenceBlockTests(unittest.TestCase):
    """Block structure of Markdown: what ends a paragraph, fences, tables without edge pipes."""

    BEFORE = sized(50, 6, "a")
    AFTER = sized(50, 6, "b")

    def sentences(self, text):
        return sample.doc_sentences(text)

    def test_text_before_and_after_each_interrupting_block_is_never_joined(self):
        blocks = {
            "heading": "# Heading",
            "second level heading": "## Heading ##",
            "table row": "| a | b |",
            "fence": "```\ncode\n```",
            "tilde fence": "~~~\ncode\n~~~",
            "horizontal rule": "***",
            "underscore rule": "___",
            "blank line": "",
            "list item": "- item",
            "numbered item": "1. item",
        }
        for name, block in blocks.items():
            with self.subTest(block=name):
                text = self.BEFORE + "\n" + block + "\n" + self.AFTER + "\n"
                found = [sentence for _, sentence in self.sentences(text)]
                self.assertEqual([s for s in found if len(s) >= 80], [], found)

    def test_the_same_lines_joined_in_one_paragraph_are_a_sentence(self):
        found = self.sentences(self.BEFORE + "\n" + self.AFTER + "\n")
        self.assertEqual(found, [(1, self.BEFORE + " " + self.AFTER)])

    def test_a_sentence_is_split_after_a_full_stop_an_exclamation_mark_and_a_question_mark(self):
        one, two, three = (sized(85, 9, c) for c in "ghi")
        text = "%s. %s! %s?\n" % (one, two, three)
        self.assertEqual(self.sentences(text), [(1, one + "."), (1, two + "!"), (1, three + "?")])

    def test_a_fence_line_with_an_info_string_inside_a_fence_does_not_close_it(self):
        inside = sized(90, 9, "i") + "."
        after = sized(90, 9, "z") + "."
        text = "```\n```python\n%s\n```\n%s\n" % (inside, after)
        self.assertEqual(self.sentences(text), [(5, after)])

    def test_a_closing_fence_may_be_longer_and_indented(self):
        after = sized(90, 9, "z") + "."
        self.assertEqual(self.sentences("```\n%s\n`````\n%s\n" % (sized(90, 9, "i"), after)), [(4, after)])
        self.assertEqual(self.sentences("```\n%s\n  ```  \n%s\n" % (sized(90, 9, "i"), after)), [(4, after)])

    def test_a_shorter_closing_fence_does_not_close(self):
        after = sized(90, 9, "z") + "."
        self.assertEqual(self.sentences("`````\n%s\n```\n%s\n" % (sized(90, 9, "i"), after)), [])

    def test_a_table_whose_rows_have_no_pipe_at_the_edge_is_not_a_sentence(self):
        header = "Name | " + sized(90, 9, "h")
        row = "value | " + sized(90, 9, "r")
        for delimiter in ("--- | ---", ":--- | ---:", "---|---", "-- | :-:"):
            with self.subTest(delimiter=delimiter):
                self.assertEqual(self.sentences("%s\n%s\n%s\n%s\n" % (header, delimiter, row, row)), [])

    def test_the_paragraph_above_a_pipeless_table_is_kept_and_the_header_row_is_not(self):
        para = sized(85, 9, "p") + "."
        header = "Name | " + sized(90, 9, "h")
        found = self.sentences("%s\n%s\n--- | ---\nvalue | x\n" % (para, header))
        self.assertEqual(found, [(1, para)])

    def test_rows_without_edge_pipes_after_a_piped_row_belong_to_the_table_until_a_blank_line(self):
        row = "value | " + sized(90, 9, "r")
        after = sized(90, 9, "z") + "."
        self.assertEqual(self.sentences("| a | b |\n%s\n\n%s\n" % (row, after)), [(4, after)])

    def test_a_pipe_inside_a_sentence_does_not_make_a_table(self):
        text = "Use the a | b form to choose between the two choices when the first one is not available.\n"
        self.assertEqual(len(self.sentences(text)), 1)

    def test_a_delimiter_row_does_not_remove_a_line_that_holds_no_pipe(self):
        para = sized(85, 9, "p") + "."
        self.assertEqual(self.sentences("%s\n--- | ---\nvalue | x\n" % para), [(1, para)])

    def test_a_setext_heading_is_not_joined_with_the_paragraph_before_it(self):
        para = sized(85, 9, "p") + "."
        heading = sized(90, 9, "h")
        self.assertEqual(self.sentences("%s\n\n%s\n=====\n" % (para, heading)), [(1, para)])


if __name__ == "__main__":
    unittest.main()
