"""sample order and quotas (contract 8): the hash key, 15/15/10, the query cut, determinism and the tree digest."""

import hashlib
import os
import unittest

from sb_provenance import manifest, sample
from sbprovenance.test_sample_candidates import SampleWorld, assign, sized
from sbprovenance.tree_support import snapshot, td_digest_gnu

ITEM_KEYS = ["kind", "length", "line", "path", "query"]


def key_of(tree_digest, kind, text):
    return hashlib.sha256(("%s|%s|%s" % (tree_digest, kind, text)).encode("utf-8")).hexdigest()


def first_by_key(tree_digest, kind, texts, count):
    return sorted(texts, key=lambda text: key_of(tree_digest, kind, text))[:count]


def string_text(index):
    return "entry %03d %s" % (index, sized(70, 6, "w"))


def identifier_text(index):
    return "ident_%03d_with_long_name_x" % index


def sentence_text(index):
    return "Sentence %03d %s." % (index, sized(80, 8, "d"))


class OrderKeyTests(unittest.TestCase):
    def test_the_key_is_sha256_hex_of_digest_kind_and_text_joined_by_bars(self):
        self.assertEqual(sample.order_key("T" * 64, "string", "some text"), key_of("T" * 64, "string", "some text"))
        self.assertEqual(sample.order_key("d", "identifier", "x"), hashlib.sha256(b"d|identifier|x").hexdigest())

    def test_each_part_of_the_key_matters(self):
        base = sample.order_key("d", "string", "t")
        self.assertNotEqual(base, sample.order_key("e", "string", "t"))
        self.assertNotEqual(base, sample.order_key("d", "doc_sentence", "t"))
        self.assertNotEqual(base, sample.order_key("d", "string", "u"))

    def test_the_key_is_lower_case_hex_of_64_characters(self):
        key = sample.order_key("d", "string", "t")
        self.assertEqual((len(key), key == key.lower(), set(key) <= set("0123456789abcdef")), (64, True, True))

    def test_non_ascii_text_is_hashed_as_utf_8(self):
        text = "caf\u00e9 \u4e2d"
        self.assertEqual(sample.order_key("d", "string", text), hashlib.sha256("d|string|caf\u00e9 \u4e2d".encode("utf-8")).hexdigest())

    def test_a_lone_surrogate_in_a_string_does_not_stop_the_run(self):
        text = "caf\ud800 text"
        self.assertEqual(len(sample.order_key("d", "string", text)), 64)

    def test_the_quotas_are_the_contract_numbers_in_contract_order(self):
        self.assertEqual(sample.KINDS, ("string", "identifier", "doc_sentence"))
        self.assertEqual(list(sample.QUOTAS.items()), [("string", 15), ("identifier", 15), ("doc_sentence", 10)])


class QueryCutTests(unittest.TestCase):
    def test_a_text_of_at_most_one_hundred_characters_is_its_own_query(self):
        for length in (1, 60, 99, 100):
            text = sized(length, 1) if length < 5 else sized(length, max(2, length // 8))
            with self.subTest(length=length):
                self.assertEqual(sample.cut_query(text), text)

    def test_a_longer_text_is_cut_at_the_last_space_within_the_first_hundred_characters(self):
        text = sized(60, 6, "a") + " " + sized(60, 6, "b")
        cut = text[:100].rfind(" ")
        self.assertGreater(cut, 0)
        self.assertEqual(sample.cut_query(text), text[:cut])
        self.assertLessEqual(len(sample.cut_query(text)), 100)

    def test_a_space_at_index_one_hundred_is_not_looked_at(self):
        head = sized(100, 10, "a")
        self.assertEqual(len(head), 100)
        text = head + " " + sized(30, 3, "b")
        cut = text[:100].rfind(" ")
        self.assertEqual(sample.cut_query(text), text[:cut])
        self.assertNotEqual(sample.cut_query(text), head)

    def test_a_space_at_index_ninety_nine_gives_ninety_nine_characters(self):
        text = "a" * 99 + " " + "b" * 50
        self.assertEqual(sample.cut_query(text), "a" * 99)

    def test_without_a_space_in_the_first_hundred_characters_the_cut_is_hard(self):
        text = "a" * 150 + " tail words"
        self.assertEqual(sample.cut_query(text), "a" * 100)

    def test_a_leading_space_is_not_a_cut_point_that_leaves_nothing(self):
        text = " " + "a" * 150
        self.assertEqual(sample.cut_query(text), text[:100])

    def test_trailing_spaces_before_the_cut_are_removed(self):
        text = "a" * 90 + "   " + "b" * 50
        self.assertEqual(sample.cut_query(text), "a" * 90)

    def test_only_the_space_character_is_a_cut_point(self):
        text = "a" * 95 + "\n" + "b" * 50
        self.assertEqual(sample.cut_query(text), text[:100])

    def test_the_limit_is_one_hundred(self):
        self.assertEqual(sample.QUERY_LIMIT, 100)


class BuiltWorld(SampleWorld):
    def build(self, strings, identifiers, sentences):
        self.put("src/strings.py", "".join(assign("S%03d" % i, string_text(i)) for i in range(strings)) or "\n")
        self.put("installer/idents.py", "".join("def %s():\n    pass\n" % identifier_text(i) for i in range(identifiers)) or "\n")
        self.put("docs/doc.md", "".join(sentence_text(i) + "\n\n" for i in range(sentences)) or "\n")


class QuotaTests(BuiltWorld):
    def test_more_candidates_than_the_quotas_gives_fifteen_fifteen_ten(self):
        self.build(40, 20, 15)
        result = sample.build_result(self.root)
        counts = [sum(1 for item in result["sample"] if item["kind"] == kind) for kind in sample.KINDS]
        self.assertEqual(counts, [15, 15, 10])
        self.assertEqual(len(result["sample"]), 40)
        self.assertEqual(result["candidates_kept"], {"string": 40, "identifier": 20, "doc_sentence": 15})
        self.assertEqual(result["quotas"], {"string": 15, "identifier": 15, "doc_sentence": 10})

    def test_fewer_candidates_than_the_quotas_gives_all_of_them(self):
        self.build(3, 2, 1)
        result = sample.build_result(self.root)
        counts = [sum(1 for item in result["sample"] if item["kind"] == kind) for kind in sample.KINDS]
        self.assertEqual(counts, [3, 2, 1])

    def test_exactly_the_quota_gives_all_and_one_more_gives_the_quota(self):
        self.build(15, 15, 10)
        result = sample.build_result(self.root)
        self.assertEqual(len(result["sample"]), 40)
        self.build(16, 16, 11)
        result = sample.build_result(self.root)
        self.assertEqual(len(result["sample"]), 40)

    def test_no_candidates_gives_an_empty_sample(self):
        result = sample.build_result(self.root)
        self.assertEqual(result["sample"], [])
        self.assertEqual(result["candidates_found"], {"string": 0, "identifier": 0, "doc_sentence": 0})

    def test_each_kind_holds_the_texts_with_the_smallest_keys(self):
        self.build(40, 20, 15)
        result = sample.build_result(self.root)
        digest = result["tree_digest"]
        wanted = {
            "string": first_by_key(digest, "string", [string_text(i) for i in range(40)], 15),
            "identifier": first_by_key(digest, "identifier", [identifier_text(i) for i in range(20)], 15),
            "doc_sentence": first_by_key(digest, "doc_sentence", [sentence_text(i) for i in range(15)], 10),
        }
        for kind in sample.KINDS:
            with self.subTest(kind=kind):
                got = [item["query"] for item in result["sample"] if item["kind"] == kind]
                self.assertEqual(got, wanted[kind])

    def test_the_sample_lists_strings_then_identifiers_then_sentences_each_in_ascending_key_order(self):
        self.build(40, 20, 15)
        result = sample.build_result(self.root)
        self.assertEqual([item["kind"] for item in result["sample"]], ["string"] * 15 + ["identifier"] * 15 + ["doc_sentence"] * 10)
        for kind in sample.KINDS:
            keys = [key_of(result["tree_digest"], kind, item["query"]) for item in result["sample"] if item["kind"] == kind]
            self.assertEqual(keys, sorted(keys))
            self.assertEqual(len(set(keys)), len(keys))

    def test_the_selection_is_not_the_first_in_file_order(self):
        self.build(40, 0, 0)
        result = sample.build_result(self.root)
        picked = [item["query"] for item in result["sample"]]
        self.assertNotEqual(picked, [string_text(i) for i in range(15)])
        self.assertNotEqual(sorted(picked), [string_text(i) for i in range(15)])

    def test_an_item_has_exactly_the_five_fields_with_path_line_query_and_length(self):
        self.build(1, 1, 1)
        result = sample.build_result(self.root)
        for item in result["sample"]:
            self.assertEqual(sorted(item), ITEM_KEYS)
        by_kind = {item["kind"]: item for item in result["sample"]}
        self.assertEqual(by_kind["string"], {"kind": "string", "path": "src/strings.py", "line": 1,
                                             "query": string_text(0), "length": len(string_text(0))})
        self.assertEqual(by_kind["identifier"], {"kind": "identifier", "path": "installer/idents.py", "line": 1,
                                                 "query": identifier_text(0), "length": len(identifier_text(0))})
        self.assertEqual(by_kind["doc_sentence"], {"kind": "doc_sentence", "path": "docs/doc.md", "line": 1,
                                                   "query": sentence_text(0), "length": len(sentence_text(0))})

    def test_the_line_of_each_kind_is_where_the_text_is_defined(self):
        self.put("src/a.py", "\n\n" + assign("S", string_text(1)) + "\n\ndef %s():\n    pass\n" % identifier_text(1))
        self.put("docs/a.md", "# Title\n\nText.\n\n" + sentence_text(1) + "\n")
        lines = {item["kind"]: item["line"] for item in sample.build_result(self.root)["sample"]}
        self.assertEqual(lines, {"string": 3, "identifier": 6, "doc_sentence": 5})

    def test_a_long_text_has_a_cut_query_and_its_full_length(self):
        text = " ".join(["word%02d" % i for i in range(40)])
        self.put("src/a.py", assign("LONG", text))
        item = sample.build_result(self.root)["sample"][0]
        self.assertEqual(item["length"], len(text))
        self.assertEqual(item["query"], sample.cut_query(text))
        self.assertLessEqual(len(item["query"]), 100)
        self.assertTrue(text.startswith(item["query"]))
        self.assertEqual(text[len(item["query"])], " ")

    def test_an_identifier_is_its_own_query_even_when_it_is_longer_than_one_hundred_characters(self):
        name = "_".join(["part%02d" % i for i in range(20)])
        self.assertGreater(len(name), 100)
        self.put("src/a.py", "def %s():\n    pass\n" % name)
        item = sample.build_result(self.root)["sample"][0]
        self.assertEqual((item["query"], item["length"]), (name, len(name)))

    def test_the_same_text_in_two_files_is_one_candidate_from_the_first_path(self):
        text = string_text(5)
        self.put("src/b.py", assign("B", text))
        self.put("src/a.py", "\n" + assign("A", text))
        self.put("scripts/c.py", assign("C", text))
        result = sample.build_result(self.root)
        self.assertEqual([(item["path"], item["line"]) for item in result["sample"]], [("scripts/c.py", 1)])
        self.assertEqual(result["candidates_found"]["string"], 3)
        self.assertEqual(result["duplicates_removed"]["string"], 2)
        self.assertEqual(result["candidates_kept"]["string"], 1)

    def test_the_copy_on_the_first_line_is_kept_even_when_the_tree_visits_another_copy_first(self):
        text = string_text(5)
        self.put("src/a.py", "@decorator(%r)\ndef f():\n    x = %r\n" % (text, text))
        result = sample.build_result(self.root)
        self.assertEqual([(item["path"], item["line"]) for item in result["sample"]], [("src/a.py", 1)])
        self.assertEqual(result["duplicates_removed"]["string"], 1)

    def test_the_same_text_as_a_string_and_as_a_sentence_is_two_candidates(self):
        text = sentence_text(7)
        self.put("src/a.py", assign("A", text))
        self.put("docs/a.md", text + "\n")
        kinds_found = sorted(item["kind"] for item in sample.build_result(self.root)["sample"])
        self.assertEqual(kinds_found, ["doc_sentence", "string"])

    def test_the_kind_is_part_of_the_key(self):
        text = sentence_text(7)
        self.assertNotEqual(sample.order_key("d", "string", text), sample.order_key("d", "doc_sentence", text))


class DigestAndDeterminismTests(BuiltWorld):
    def test_the_result_records_the_manifest_tree_digest_of_the_whole_tree(self):
        self.build(5, 2, 2)
        self.put("tests/t.py", "x = 1\n")
        self.put("README.md", "top\n")
        result = sample.build_result(self.root)
        self.assertEqual(result["tree_digest"], manifest.build_result(self.root)["tree_digest"])

    def test_the_digest_equals_the_gnu_recipe_td(self):
        self.build(5, 2, 2)
        self.put("tests/t.py", "x = 1\n")
        gnu = td_digest_gnu(self.root)
        if gnu is None:
            self.skipTest("GNU find, sort, xargs or sha256sum is not installed")
        self.assertEqual(sample.build_result(self.root)["tree_digest"], gnu)

    def test_the_same_tree_gives_the_same_sample_and_the_same_bytes(self):
        self.build(40, 20, 15)
        first, second = os.path.join(self.base, "o1"), os.path.join(self.base, "o2")
        self.assertEqual(self.sample(first)[0:1], (0,))
        self.assertEqual(self.sample(second)[0:1], (0,))
        for name in ("sample.json", "sample.md"):
            self.assertEqual(self.read(name, first), self.read(name, second))
        self.assertEqual(sample.build_result(self.root), sample.build_result(self.root))

    def test_changing_one_file_changes_the_digest_and_the_sample(self):
        self.build(40, 20, 15)
        before = sample.build_result(self.root)
        self.put("README.md", "a file outside every sampled place\n")
        outside = sample.build_result(self.root)
        self.assertNotEqual(outside["tree_digest"], before["tree_digest"])
        self.assertNotEqual(outside["sample"], before["sample"])
        self.put("tests/changed.py", "x = 1\n")
        again = sample.build_result(self.root)
        self.assertNotEqual(again["tree_digest"], outside["tree_digest"])
        self.assertNotEqual(again["sample"], outside["sample"])

    def test_changing_one_sampled_file_changes_the_digest(self):
        self.build(40, 20, 15)
        before = sample.build_result(self.root)
        self.put("docs/doc.md", "Another document text of some length that is no sentence candidate at all\n")
        self.assertNotEqual(sample.build_result(self.root)["tree_digest"], before["tree_digest"])

    def test_a_sample_is_a_function_of_digest_and_text_only(self):
        self.build(40, 0, 0)
        result = sample.build_result(self.root)
        digest = result["tree_digest"]
        self.assertEqual([item["query"] for item in result["sample"]],
                         first_by_key(digest, "string", [string_text(i) for i in range(40)], 15))

    def test_running_the_tool_does_not_modify_the_tree(self):
        self.build(40, 20, 15)
        self.put("tests/t.py", "x = 1\n")
        os.symlink("src", os.path.join(self.root, "link"))
        before = snapshot(self.root)
        code = self.sample()[0]
        self.assertEqual(code, 0)
        self.assertEqual(snapshot(self.root), before)


if __name__ == "__main__":
    unittest.main()
