"""sample filters (contract 8): a candidate that matches a dropped rule family, a backslash path or a hex digest.

Every vector is assembled from fragments at run time (no secret-shaped, personal-data-shaped or licence-text-shaped
literal in this file).
"""

import unittest

from sb_provenance import sample, textscan
from sbprovenance.test_sample_candidates import FAMILY_VECTORS, SampleWorld, assign, filler, sized
from sbprovenance.test_textscan_rules import j

CONTRACT_DROP_ORDER = (
    "N1_copyright", "N2_all_rights", "N3_spdx", "N4_licence_grant", "L1_licence_name", "L2_mit_word",
    "S1_private_key", "S2_aws_key_id", "S3_github_token", "S4_slack_token", "S5_jwt", "S6_assigned_secret",
    "S7_long_hex", "S8_sk_style_key", "E1_email", "P1_abs_path", "U1_url",
)


def around(vector, label="x"):
    """A string candidate (>= 60 characters, >= 6 words) that carries the vector."""
    return "%s %s %s" % (filler(label), vector, filler(label + "z"))


class DropRuleListTests(unittest.TestCase):
    def test_the_dropped_rule_ids_are_exactly_the_contract_families_in_contract_order(self):
        self.assertEqual(sample.DROP_RULE_IDS, CONTRACT_DROP_ORDER)

    def test_every_dropped_id_is_a_textscan_regex_rule_and_l3_is_not_dropped(self):
        known = {rule.id for rule in textscan.REGEX_RULES}
        self.assertTrue(set(CONTRACT_DROP_ORDER) <= known)
        self.assertNotIn("L3_licence_word", sample.DROP_RULE_IDS)
        self.assertEqual(sorted(known - set(CONTRACT_DROP_ORDER)), ["L3_licence_word"])

    def test_the_drop_reasons_are_the_rules_then_the_two_extra_reasons(self):
        self.assertEqual(sample.DROP_REASONS, CONTRACT_DROP_ORDER + ("backslash_path", "hex_digest"))

    def test_the_vector_table_covers_every_family(self):
        self.assertEqual(sorted(FAMILY_VECTORS), sorted(CONTRACT_DROP_ORDER))


class DropByRuleFamilyTests(unittest.TestCase):
    def test_each_family_vector_is_a_textscan_hit_of_its_own_rule(self):
        for rule_id, vector in FAMILY_VECTORS.items():
            with self.subTest(rule=rule_id):
                found = {hit["rule"] for hit in textscan.scan_text("a.txt", around(vector) + "\n")[0]}
                self.assertIn(rule_id, found)

    def test_a_candidate_with_a_family_vector_is_dropped_for_that_reason(self):
        for rule_id, vector in FAMILY_VECTORS.items():
            for where in ("start", "middle", "end"):
                text = {"start": vector + " " + filler() + " " + filler("b"), "middle": around(vector),
                        "end": filler() + " " + filler("b") + " " + vector}[where]
                with self.subTest(rule=rule_id, where=where):
                    self.assertGreaterEqual(len(text), 60)
                    self.assertEqual(sample.drop_reason(text), rule_id)

    def test_the_same_vector_in_upper_or_lower_case_follows_the_rule_flags(self):
        self.assertEqual(sample.drop_reason(around(j("COP", "YRIGHT"))), "N1_copyright")
        self.assertEqual(sample.drop_reason(around(j("copy", "right"))), "N1_copyright")
        self.assertEqual(sample.drop_reason(around(j("m", "it"))), None)
        self.assertEqual(sample.drop_reason(around(j("M", "IT"))), "L2_mit_word")

    def test_plain_text_is_not_dropped(self):
        for text in (filler(), around("nothing to see"), sized(80, 8), "Close the connection before the end of the run."):
            with self.subTest(text=text[:30]):
                self.assertIsNone(sample.drop_reason(text))

    def test_the_licence_word_alone_is_kept_because_l3_is_not_a_dropped_family(self):
        self.assertIsNone(sample.drop_reason(around(j("a licen", "se file"))))
        self.assertIsNone(sample.drop_reason(around(j("the licen", "sing question"))))

    def test_near_misses_of_the_rules_are_kept(self):
        misses = (
            j("AK", "IA", "A" * 15),            # one character short of S2
            j("gh", "p_", "a" * 29),            # one short of S3
            j("s", "k-", "a" * 19),             # one short of S8
            "a1b2c3d4" * 4 + "a1b2c3d",         # 39 hex characters, one short of S7
            j("someone", "@", "localhost"),     # no top-level domain
            j("/te", "mp/someone/file"),        # not one of the P1 roots
            j("ht", "tp:/", "missing-slash"),   # one slash short of a URL
            j("ad", "mit the facts"),           # M-I-T inside a word
            j("sub", "MIT", "ted by hand"),
        )
        for text in misses:
            with self.subTest(text=text[:25]):
                self.assertIsNone(sample.drop_reason(around(text)))

    def test_the_first_matching_reason_in_contract_order_is_the_reason(self):
        both = around(FAMILY_VECTORS["E1_email"] + " " + FAMILY_VECTORS["U1_url"])
        self.assertEqual(sample.drop_reason(both), "E1_email")
        both = around(FAMILY_VECTORS["N1_copyright"] + " " + FAMILY_VECTORS["S2_aws_key_id"])
        self.assertEqual(sample.drop_reason(both), "N1_copyright")
        both = around(FAMILY_VECTORS["P1_abs_path"] + " " + FAMILY_VECTORS["U1_url"])
        self.assertEqual(sample.drop_reason(both), "P1_abs_path")

    def test_a_vector_on_a_later_line_of_a_multi_line_text_is_found(self):
        self.assertEqual(sample.drop_reason(filler() + "\n" + filler("b") + "\n" + FAMILY_VECTORS["E1_email"]), "E1_email")

    def test_a_long_run_of_local_part_characters_is_handled_in_linear_time(self):
        text = around("z" * 200000 + " " + "y" * 10)
        self.assertIsNone(sample.drop_reason(text))
        self.assertEqual(sample.drop_reason(text + " " + FAMILY_VECTORS["E1_email"]), "E1_email")


class BackslashPathTests(unittest.TestCase):
    def test_paths_with_backslashes_are_dropped(self):
        back = "\\"
        for path in (j("src", back, "pkg", back, "mod.py"), j("C:", back, "work", back, "x"), j("..", back, "up", back, "x"),
                     j(back, back, "server", back, "share"), j("dir", back, back, "file"), j("a.b", back, "c-d")):
            with self.subTest(path=path):
                self.assertEqual(sample.drop_reason(around(path)), "backslash_path")

    def test_a_unc_start_in_the_middle_of_a_text_is_a_path(self):
        back = "\\"
        self.assertEqual(sample.drop_reason(around(back + back + "server")), "backslash_path")
        self.assertEqual(sample.drop_reason(back + back + "server " + filler() + " " + filler("b")), "backslash_path")

    def test_a_drive_letter_with_a_backslash_is_a_path_even_when_nothing_follows(self):
        back = "\\"
        self.assertEqual(sample.drop_reason(around("C:" + back)), "backslash_path")
        self.assertEqual(sample.drop_reason(around("open d:" + back + " now")), "backslash_path")
        self.assertIsNone(sample.drop_reason(around("C: and D: are drives")))

    def test_a_dot_tilde_or_dash_next_to_the_backslash_is_part_of_a_path(self):
        back = "\\"
        for path in (".\\x", "~\\x", "-\\x", "x\\.hidden", "x\\~y", "x\\-y"):
            with self.subTest(path=path):
                self.assertEqual(sample.drop_reason(around(path)), "backslash_path")

    def test_a_lone_backslash_before_white_space_or_a_punctuation_mark_is_not_a_path(self):
        back = "\\"
        for text in (back + " " + back, "(" + back + ")", "end " + back, back + back + back):
            with self.subTest(text=text):
                self.assertIsNone(sample.drop_reason(around(text)))

    def test_forward_slash_paths_are_not_backslash_paths(self):
        self.assertIsNone(sample.drop_reason(around("src/pkg/mod.py and docs/readme.md")))

    def test_a_windows_user_path_is_still_reported_as_its_textscan_rule_first(self):
        text = around(j("C:", "\\", "Users", "\\", "someone"))
        self.assertEqual(sample.drop_reason(text), "P1_abs_path")


class HexDigestTests(unittest.TestCase):
    def test_a_text_that_is_entirely_hex_digits_is_dropped(self):
        words = " ".join(["0123456789ab"] * 6)
        self.assertEqual((len(words) >= 60, len(words.split())), (True, 6))
        self.assertEqual(sample.drop_reason(words), "hex_digest")

    def test_separators_between_the_digits_do_not_help(self):
        for sep in (" ", ":", "-", "\n", " : "):
            text = sep.join(["deadbeef"] * 8)
            with self.subTest(sep=repr(sep)):
                self.assertEqual(sample.drop_reason(text), "hex_digest")

    def test_one_non_hex_letter_makes_it_a_normal_text(self):
        words = " ".join(["0123456789ab"] * 5 + ["0123456789ag"])
        self.assertIsNone(sample.drop_reason(words))

    def test_a_short_hex_text_is_not_a_digest(self):
        self.assertTrue(sample.is_hex_digest("a" * 32))
        self.assertFalse(sample.is_hex_digest("a" * 31))

    def test_forty_hex_digits_in_a_row_are_reported_as_the_s7_rule_before_the_hex_reason(self):
        self.assertEqual(sample.drop_reason(" ".join(["a1b2c3d4" * 6] * 2)), "S7_long_hex")

    def test_an_empty_text_is_not_a_hex_digest(self):
        self.assertFalse(sample.is_hex_digest(""))
        self.assertFalse(sample.is_hex_digest(" : - "))


class DropCountingTests(SampleWorld):
    """Dropped candidates are counted by reason in the result; found = removed + dropped + kept for every kind."""

    def build(self):
        lines = []
        for index, (rule_id, vector) in enumerate(sorted(FAMILY_VECTORS.items())):
            lines.append(assign("V%02d" % index, around(vector, "v%d" % index)))
        lines.append(assign("BACK", around(j("dir", "\\", "sub", "\\", "file"), "bk")))
        lines.append(assign("HEX", " ".join(["0123456789ab"] * 6)))
        lines.append(assign("KEEP_ONE", sized(80, 8, "k")))
        lines.append(assign("KEEP_TWO", sized(80, 8, "l")))
        self.put("src/vectors.py", "".join(lines))
        self.put("docs/vectors.md", "%s.\n\n%s.\n" % (sized(90, 9, "m"), around(FAMILY_VECTORS["U1_url"], "doc")))

    def test_every_reason_is_counted_once_and_unused_reasons_are_zero(self):
        self.build()
        result = sample.build_result(self.root)
        expected = {reason: 0 for reason in sample.DROP_REASONS}
        for rule_id in FAMILY_VECTORS:
            expected[rule_id] = 1
        expected["U1_url"] = 2  # one string and one document sentence
        expected["backslash_path"] = 1
        expected["hex_digest"] = 1
        self.assertEqual(result["dropped"], expected)
        self.assertEqual(list(result["dropped"]), list(sample.DROP_REASONS))

    def test_the_counts_add_up_per_kind(self):
        self.build()
        result = sample.build_result(self.root)
        for kind in sample.KINDS:
            with self.subTest(kind=kind):
                found = result["candidates_found"][kind]
                self.assertEqual(found, result["duplicates_removed"][kind] + result["dropped_by_kind"][kind]
                                 + result["candidates_kept"][kind])
        self.assertEqual(sum(result["dropped"].values()), sum(result["dropped_by_kind"].values()))
        self.assertEqual(result["dropped_by_kind"], {"string": 19, "identifier": 0, "doc_sentence": 1})
        self.assertEqual(result["candidates_kept"], {"string": 2, "identifier": 0, "doc_sentence": 1})

    def test_dropped_candidates_never_reach_the_sample_and_the_kept_ones_do(self):
        self.build()
        result = sample.build_result(self.root)
        queries = sorted(item["query"] for item in result["sample"])
        self.assertEqual(queries, sorted([sized(80, 8, "k"), sized(80, 8, "l"), sized(90, 9, "m") + "."]))

    def test_a_dropped_text_is_not_printed_anywhere_in_the_outputs(self):
        self.build()
        code, stdout, stderr = self.sample()
        self.assertEqual((code, stderr), (0, ""))
        for name in ("sample.json", "sample.md"):
            data = self.read(name).decode("ascii")
            for vector in FAMILY_VECTORS.values():
                self.assertNotIn(vector, data, name)

    def test_the_dropped_candidates_of_a_family_do_not_count_as_duplicates(self):
        text = around(FAMILY_VECTORS["E1_email"])
        self.put("src/a.py", assign("A", text) + assign("B", text))
        result = sample.build_result(self.root)
        self.assertEqual(result["duplicates_removed"]["string"], 1)
        self.assertEqual(result["dropped"]["E1_email"], 1)
        self.assertEqual(result["candidates_found"]["string"], 2)


if __name__ == "__main__":
    unittest.main()
