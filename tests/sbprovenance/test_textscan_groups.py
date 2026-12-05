"""textscan hits and groups (contract 6): line numbers, order, hit_id, excerpts, text shapes, grouping."""

import hashlib
import random
import re
import time
import unittest

from sb_provenance import textscan
from sbprovenance import test_textscan_rules as support
from sbprovenance.test_textscan_rules import hits_of, j

URL = "http://host.example/p"


def hit_id(rule, path, line, stripped):
    return "H" + hashlib.sha256(("%s|%s|%d|%s" % (rule, path, line, stripped)).encode("utf-8")).hexdigest()[:10]


def digest_of(ids):
    return hashlib.sha256(",".join(sorted(ids)).encode("ascii")).hexdigest()


class LineShapeTests(unittest.TestCase):
    def lines_of(self, text, rule="L2_mit_word"):
        return [(h["line"], h["excerpt"]) for h in hits_of(text) if h["rule"] == rule]

    def test_lines_are_counted_from_one_and_blank_lines_count(self):
        self.assertEqual(self.lines_of("MIT\n"), [(1, "MIT")])
        self.assertEqual(self.lines_of("x\n\nMIT\n"), [(3, "MIT")])
        self.assertEqual(self.lines_of("MIT\nx\nMIT\n"), [(1, "MIT"), (3, "MIT")])

    def test_crlf_input_has_the_same_lines_and_no_carriage_return_in_the_excerpt(self):
        hits = hits_of("one\r\nMIT here\r\nlast MIT\r\n")
        self.assertEqual([(h["line"], h["excerpt"]) for h in hits], [(2, "MIT here"), (3, "last MIT")])
        self.assertEqual(hits[0]["hit_id"], hit_id("L2_mit_word", "a.txt", 2, "MIT here"))

    def test_a_file_without_final_newline_still_counts_its_last_line(self):
        self.assertEqual(self.lines_of("x\nMIT"), [(2, "MIT")])
        self.assertEqual(self.lines_of("MIT"), [(1, "MIT")])

    def test_only_line_feed_splits_lines(self):
        self.assertEqual(self.lines_of("a\rMIT\n"), [(1, "a\rMIT")])
        self.assertEqual(self.lines_of("a\u2028MIT\x0cb\nx\nMIT\n"), [(1, "a\u2028MIT\x0cb"), (3, "MIT")])

    def test_utf8_text_with_non_ascii_characters(self):
        text = "caf\u00e9 \u00a9 2024\nna\u00efve MIT\n\u65e5\u672c\u8a9e http://host.example/\u00e9\n"
        found = {(h["line"], h["rule"], h["excerpt"]) for h in hits_of(text)}
        self.assertEqual(found, {
            (1, "N1_copyright", "caf\u00e9 \u00a9 2024"),
            (2, "L2_mit_word", "na\u00efve MIT"),
            (3, "U1_url", "\u65e5\u672c\u8a9e http://host.example/\u00e9"),
        })

    def test_several_rules_on_one_line_each_give_one_hit_in_rule_order(self):
        line = j("(c) 2024 MIT ", "licensed", " http://host.example/x")
        hits = hits_of(line + "\n")
        self.assertEqual([h["rule"] for h in hits], ["L2_mit_word", "L3_licence_word", "N1_copyright", "U1_url"])
        self.assertEqual(len({h["hit_id"] for h in hits}), 4)
        for h in hits:
            self.assertEqual(h["hit_id"], hit_id(h["rule"], "a.txt", 1, line))

    def test_hit_id_uses_the_stripped_line_not_the_excerpt(self):
        long_line = "http://host.example/" + "p" * 300
        (hit,) = hits_of("   " + long_line + "  \t\n")
        self.assertEqual(hit["hit_id"], hit_id("U1_url", "a.txt", 1, long_line))
        self.assertEqual(len(hit["excerpt"]), 120)
        self.assertRegex(hit["hit_id"], r"^H[0-9a-f]{10}$")

    def test_a_very_long_line_is_scanned_in_linear_time(self):
        started = time.monotonic()
        hits = hits_of("x" * 1500000 + " MIT\n")
        self.assertEqual([h["rule"] for h in hits], ["L2_mit_word"])
        self.assertEqual(hits[0]["excerpt"], "x" * 120)
        hits = hits_of("x" * 200000 + "@b\n")
        self.assertEqual(hits, [])
        hits = hits_of("x" * 5000 + "@example.com\n")
        self.assertEqual([h["rule"] for h in hits], ["E1_email"])
        self.assertLess(time.monotonic() - started, 20)

    def test_email_windows_pin_the_documented_limits(self):
        for local, whole in ((256, True), (257, False)):
            line = "x" * local + "@example.com"
            (start, end), = textscan.email_spans(line)
            self.assertEqual((start == 0, end), (whole, len(line)), local)
        for label, found in ((256, True), (258, False)):
            line = "u@" + "a" * label + ".com"
            self.assertEqual(textscan.email_spans(line), [(0, len(line))] if found else [], label)

    def test_windowed_email_search_equals_the_plain_regex_on_ordinary_lines(self):
        plain = re.compile(next(rule.pattern for rule in textscan.RULES if rule.id == "E1_email"))
        pieces = ["a", "b", "1", ".", "@", "-", "_", " ", "com", "x.y", "+", "%", "org", "..", "@@"]
        generator = random.Random(7)
        for _ in range(4000):
            line = "".join(generator.choice(pieces) for _ in range(generator.randint(0, 14)))
            self.assertEqual(textscan.email_spans(line), [m.span() for m in plain.finditer(line)], line)


class OrderingAndGroupTests(support.World):
    def build(self):
        self.put("b.txt", "MIT\n")
        self.put("a/z.txt", "MIT\n")
        self.put("a.txt", "x\n" + URL + "\nMIT licensed\n" + URL + "/2\n\nMIT\n")
        self.put("c/d.txt", "(c) 2024\nMIT\n")
        return self.scan_ok()["result"]

    def test_hits_are_sorted_by_path_bytes_then_line_then_rule(self):
        result = self.build()
        keys = [(h["path"], h["line"], h["rule"]) for h in result["hits"]]
        self.assertEqual(keys, sorted(keys, key=lambda k: (k[0].encode("utf-8"), k[1], k[2])))
        self.assertEqual([k[0] for k in keys][:1], ["a.txt"])
        paths = []
        for k in keys:
            if k[0] not in paths:
                paths.append(k[0])
        self.assertEqual(paths, ["a.txt", "a/z.txt", "b.txt", "c/d.txt"])
        a_lines = [(k[1], k[2]) for k in keys if k[0] == "a.txt"]
        self.assertEqual(a_lines, [(2, "U1_url"), (3, "L2_mit_word"), (3, "L3_licence_word"), (4, "U1_url"),
                                   (6, "L2_mit_word")])

    def test_every_hit_id_follows_the_formula(self):
        result = self.build()
        stripped = {("a.txt", 2): URL, ("a.txt", 3): "MIT licensed", ("a.txt", 4): URL + "/2", ("a.txt", 6): "MIT",
                    ("b.txt", 1): "MIT", ("a/z.txt", 1): "MIT", ("c/d.txt", 1): "(c) 2024", ("c/d.txt", 2): "MIT"}
        for h in result["hits"]:
            self.assertEqual(h["hit_id"], hit_id(h["rule"], h["path"], h["line"], stripped[(h["path"], h["line"])]))

    def test_groups_are_one_per_rule_and_path_with_count_first_line_and_digest(self):
        result = self.build()
        groups = result["groups"]
        self.assertEqual(sorted(groups[0]), ["count", "first_line", "group_id", "hit_ids_digest", "path", "rule"])
        expected = {}
        for h in result["hits"]:
            expected.setdefault((h["rule"], h["path"]), []).append(h)
        self.assertEqual(len(groups), len(expected))
        for group in groups:
            members = expected[(group["rule"], group["path"])]
            self.assertEqual(group["group_id"], "%s|%s" % (group["rule"], group["path"]))
            self.assertEqual(group["count"], len(members))
            self.assertEqual(group["first_line"], min(m["line"] for m in members))
            self.assertEqual(group["hit_ids_digest"], digest_of([m["hit_id"] for m in members]))
        by_id = {g["group_id"]: g for g in groups}
        self.assertEqual(by_id["U1_url|a.txt"]["count"], 2)
        self.assertEqual(by_id["U1_url|a.txt"]["first_line"], 2)
        self.assertEqual(by_id["L2_mit_word|a.txt"]["count"], 2)
        self.assertEqual(by_id["L2_mit_word|a.txt"]["first_line"], 3)

    def test_groups_are_sorted_by_path_then_rule(self):
        groups = self.build()["groups"]
        self.assertEqual(
            [g["group_id"] for g in groups],
            ["L2_mit_word|a.txt", "L3_licence_word|a.txt", "U1_url|a.txt", "L2_mit_word|a/z.txt", "L2_mit_word|b.txt",
             "L2_mit_word|c/d.txt", "N1_copyright|c/d.txt"],
        )

    def test_digest_joins_the_sorted_hit_ids_not_the_line_order(self):
        text = "".join("MIT %d\n" % n for n in range(8))
        self.put("m.txt", text)
        result = self.scan_ok()["result"]
        ids = [h["hit_id"] for h in result["hits"]]
        self.assertNotEqual(ids, sorted(ids))  # the case is only meaningful when line order differs from id order
        (group,) = result["groups"]
        self.assertEqual(group["hit_ids_digest"], digest_of(ids))
        self.assertNotEqual(group["hit_ids_digest"], hashlib.sha256(",".join(ids).encode("ascii")).hexdigest())
        self.assertEqual(group["count"], 8)

    def test_rule_counts_count_hits_and_agree_with_the_groups(self):
        result = self.build()
        counts = result["rule_counts"]
        self.assertEqual(sum(counts.values()), len(result["hits"]))
        self.assertEqual(sum(g["count"] for g in result["groups"]), len(result["hits"]))
        self.assertEqual(counts["L2_mit_word"], 5)
        self.assertEqual(counts["U1_url"], 2)
        self.assertEqual(counts["N1_copyright"], 1)

    def test_an_empty_tree_has_no_hits_and_all_zero_counts(self):
        result = self.scan_ok()["result"]
        self.assertEqual((result["hits"], result["groups"], result["scanned_files"]), ([], [], 0))
        self.assertEqual(sorted(result["rule_counts"]), sorted(rule.id for rule in textscan.RULES))
        self.assertEqual(set(result["rule_counts"].values()), {0})


class UrlHostTests(support.World):
    def test_url_hosts_are_lower_case_sorted_and_count_every_url(self):
        self.put("a.txt", "see HTTP://x and http://Zeta.Example/a and https://alpha.example:8443/b?c=1\n"
                          "http://zeta.example/c, http://user:pw@Alpha.Example/d. https://[::1]:80/x http:///nohost\n")
        hosts = self.scan_ok()["result"]["url_hosts"]
        self.assertEqual(hosts, {"(empty)": 1, "::1": 1, "alpha.example": 2, "zeta.example": 2})
        self.assertEqual(list(hosts), sorted(hosts))

    def test_sentence_punctuation_after_a_host_is_not_part_of_it(self):
        self.put("a.txt", "visit http://omega.example. then http://omega.example, and http://omega.example; or http://omega.example!\n")
        self.assertEqual(self.scan_ok()["result"]["url_hosts"], {"omega.example": 4})

    def test_a_backslash_ends_the_host(self):
        self.put("a.py", 'text = "see http://psi.example\\n"\nother = "http://psi.example\\tx"\n')
        self.assertEqual(self.scan_ok()["result"]["url_hosts"], {"psi.example": 2})

    def test_two_urls_on_one_line_are_one_hit_but_two_counts(self):
        self.put("a.txt", "http://one.example/ http://one.example/\n")
        result = self.scan_ok()["result"]
        self.assertEqual(result["rule_counts"]["U1_url"], 1)
        self.assertEqual(result["url_hosts"], {"one.example": 2})

    def test_no_url_gives_an_empty_mapping(self):
        self.put("a.txt", "nothing\n")
        self.assertEqual(self.scan_ok()["result"]["url_hosts"], {})


if __name__ == "__main__":
    unittest.main()
