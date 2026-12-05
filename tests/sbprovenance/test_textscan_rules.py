"""textscan rules (contract 6): every regex rule has positive and negative vectors; one hit per rule and line.

Secret-shaped, personal-data-shaped and licence-text-shaped vectors are assembled from fragments at run time, so
no such literal sits in this file. This module also holds the helpers that the other textscan test modules use.
"""

import contextlib
import io
import json
import os
import tempfile
import unittest

from sb_provenance import cli, textscan
from sbprovenance.tree_support import write


def j(*parts):
    return "".join(parts)


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class World(unittest.TestCase):
    """A temp directory with a subject tree (self.root) and a free output path (self.out)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.root = os.path.join(self.base, "subject")
        os.makedirs(self.root)
        self.out = os.path.join(self.base, "out")

    def put(self, rel, data):
        if isinstance(data, str):
            data = data.encode("utf-8")
        return write(self.root, rel, data)

    def scan(self, extra=(), out=None):
        """Run the CLI; returns (code, stdout, stderr)."""
        return run_cli("textscan", self.root, "--out", out or self.out, *extra)

    def scan_ok(self, extra=(), out=None):
        code, stdout, stderr = self.scan(extra, out)
        self.assertEqual((code, stderr), (0, ""))
        return self.load(out or self.out)

    def load(self, out=None):
        with open(os.path.join(out or self.out, "textscan.json"), encoding="ascii") as handle:
            return json.load(handle)

    def read(self, name, out=None):
        with open(os.path.join(out or self.out, name), "rb") as handle:
            return handle.read()


def hits_of(text, path="a.txt", matcher=None):
    return textscan.scan_text(path, text, matcher)[0]


def rules_in(line):
    return {hit["rule"] for hit in hits_of(line + "\n")}


A30 = "abcdefghijklmnopqrstuvwxyz0123456789"

POSITIVE = {
    "N1_copyright": [j("Copy", "right 2024 Example"), "\u00a9 2024", j("(", "c", ") 2024"), j("(C)", "1999"),
                     j("COPY", "RIGHT")],
    "N2_all_rights": [j("All rights ", "reserved"), j("ALL RIGHTS RESERVED", ".")],
    "N3_spdx": [j("SPDX-", "License-Identifier: X"), j("spdx-", "filecopyrighttext"), j("SPDX-", "FileContributor")],
    "N4_licence_grant": [j("This file is ", "licensed", " under the terms"), j("Permission is ", "hereby", " granted"),
                         j("WITHOUT WARRANTY ", "OF ANY KIND"), j("this program is ", "free software"),
                         j("Redistribution and ", "use in source form")],
    "L1_licence_name": ["GPL", "uses GPL-3.0 code", "GPL3", "LGPL-2.1-only", "AGPL-3.0-or-later", "GPL-2+ code",
                        "MPL-2.0", "EUPL", "CDDL", "EPL-1.0", j("Apache ", "License"), "apache-2.0",
                        j("MIT ", "License"), j("mit ", "license"), "BSD-3-Clause", "bsd 2-clause",
                        j("Mozilla Public ", "License"), "Creative Commons", "cc-by 4", "UNLICENSE", "ISC License",
                        "MIT-0"],
    "L2_mit_word": ["MIT", "under the MIT terms", "MIT-licensed"],
    "L3_licence_word": ["license", "licence", "Licenses", "licensed", "licensing", "LICENCE", "licences", "licenced"],
    "U1_url": ["http://a.example/x", "see https://b.example?q=1 now", "xhttp://a.example"],
    "S1_private_key": [j("-----BEGIN RSA ", "PRIVATE KEY-----"), j("-----BEGIN ", "PRIVATE KEY-----"),
                       j("-----BEGIN OPENSSH ", "PRIVATE KEY-----")],
    "S2_aws_key_id": [j("AK", "IA", "ABCDEFGHIJKLMNOP"), j("AS", "IA", "ABCDEFGHIJKLMNOP"),
                      j("key=", "AK", "IA", "ABCDEFGHIJKLMNOP")],
    "S3_github_token": [j("gh", "p_", A30[:30]), j("gh", "s_", A30[:30]), j("gh", "o_", A30[:30]),
                        j("gh", "u_", A30[:30]), j("gh", "r_", A30[:30]), j("github", "_pat_", A30[:30]),
                        j("github", "_pat_", "A_" * 15)],
    "S4_slack_token": [j("xo", "xb-", "1234567890"), j("xo", "xp-", "1234567890-abcdef"), j("xo", "xa-", "1234567890")],
    "S5_jwt": [j("ey", "J", "abcdefgh", ".", "abcdefgh", ".", "abcdefgh"),
               j("ey", "J", "a_-bcdefghi", ".", "ab-cdefghi", ".", "a_bcdefghi")],
    "S6_assigned_secret": [j('api_key = "', "abcdefgh", '"'), j("password: '", "p12345678", "'"),
                           j('Authorization = "', "xxxxxxxx", '"'), j('secret="', "abcdefgh", '"'),
                           j('TOKEN = "', "abcdefgh", '"'), j("bearer: '", "12345678", "'"),
                           j('passwd = "', "abcdefgh", '"'), j('api-key = "', "abcdefgh", '"'),
                           j('apikey="', "abcdefgh", '"')],
    "S7_long_hex": ["a1" * 20, "0123456789abcdef" * 4, "sha " + "a1" * 20],
    "S8_sk_style_key": [j("s", "k-") + "A" * 20, j("s", "k-", "proj_abcdefghij1234567890")],
    "E1_email": ["alice@example.com", "a.b+c@sub.example.org", "Mail: bob_x@ex-ample.co.uk"],
    "P1_abs_path": ["/home/alice/x", "/Users/alice/x", "C:\\Users\\alice", "/root/.ssh", "/srv/data", "/mnt/disk",
                    "/opt/app", "/Volumes/Disk", "/var/lib/x", "path=/home/x", "(/home/x)", "c:\\\\Users\\\\x",
                    "C:/Users/x"],
}

NEGATIVE = {
    "N1_copyright": [j("copy", "righted work"), j("copy", "rights"), "(c) 1899", "(c) 21", "the letter (c) alone"],
    "N2_all_rights": [j("all rights are ", "reserved"), j("all rights ", "reservedx")],
    "N3_spdx": ["SPDX license list", j("spdx-", "licence-identifier")],
    "N4_licence_grant": [j("un", "licensed", " under x"), j("permission is ", "granted"), "free software for all",
                         j("licensed ", "by x")],
    "L1_licence_name": ["GPLv3", "gpl", "mpl", "AGPLv3", "EPLX", j("apache ", "licensee"), "bsd-4-clause", "cc-bys",
                        "mit-1"],
    "L2_mit_word": ["SMITH", "mit", "Smit", "MITM", "submit"],
    "L3_licence_word": ["licensee", "sublicense", "licensor", "unlicensed", "licensure"],
    "U1_url": ["ftp://a.example", "http//a.example", "http:// a.example", "httpx://a.example", "http://"],
    "S1_private_key": ["-----BEGIN CERTIFICATE-----", "-----BEGIN PUBLIC KEY-----", j("BEGIN ", "PRIVATE KEY")],
    "S2_aws_key_id": [j("AK", "IA", "ABCDEFGHIJKLMNO"), j("AK", "IA", "ABCDEFGHIJKLMNOPQ"),
                      j("ak", "ia", "abcdefghijklmnop"), j("AK", "IA", "abcdefghijklmnop")],
    "S3_github_token": [j("gh", "p_", A30[:29]), j("gh", "x_", A30[:30]), j("github", "_pat_", A30[:29]),
                        j("gh", "p-", A30[:30])],
    "S4_slack_token": [j("xo", "xb-", "123456789"), j("xo", "xz-", "1234567890")],
    "S5_jwt": [j("ey", "J", "abcdefgh", ".", "abcdefg", ".", "abcdefgh"),
               j("ey", "J", "abcdefg", ".", "abcdefgh", ".", "abcdefgh"),
               j("ey", "K", "abcdefgh", ".", "abcdefgh", ".", "abcdefgh"),
               j("ey", "J", "abcdefgh", ".", "abcdefgh", ".", "abcdefg")],
    "S6_assigned_secret": [j('api_key = "', "abcdefg", '"'), j("api_key = ", "abcdefghij"),
                           j('api_key = "', "abcd efgh", '"'), j('tokens = "', "abcdefgh", '"'),
                           j('api_keys = "', "abcdefgh", '"'), j('notasecretword = "', "abcdefgh", '"'),
                           j('secret "', "abcdefgh", '"'), j('passwrd = "', "abcdefgh", '"')],
    "S7_long_hex": ["a1" * 19 + "a", "a1" * 20 + "g", "x" + "a1" * 20],
    "S8_sk_style_key": [j("s", "k-") + "A" * 19, j("ta", "sk-") + "A" * 20],
    "E1_email": ["@decorator", "user@localhost", "x@y.c", "foo @ bar.com", "email at example dot com"],
    "P1_abs_path": ["/tmp/x", "src/home/x", "./home/x", "x_/home/x", "/homes/x", "/home", "/usr/local/x", "D:Users",
                    "/var/log/x"],
}

REGEX_RULE_IDS = [rule.id for rule in textscan.RULES if rule.regex is not None]


class VectorTableTests(unittest.TestCase):
    def test_every_regex_rule_has_positive_and_negative_vectors(self):
        self.assertEqual(sorted(POSITIVE), sorted(REGEX_RULE_IDS))
        self.assertEqual(sorted(NEGATIVE), sorted(REGEX_RULE_IDS))
        for rule_id in REGEX_RULE_IDS:
            self.assertGreaterEqual(len(POSITIVE[rule_id]), 2, rule_id)
            self.assertGreaterEqual(len(NEGATIVE[rule_id]), 2, rule_id)

    def test_no_secret_or_licence_literal_sits_in_this_file(self):
        with open(os.path.abspath(__file__), encoding="utf-8") as handle:
            source = handle.read()
        for fragment in ("AK" + "IA", "gh" + "p_", "RSA " + "PRIVATE", "hereby " + "granted", "licensed " + "under",
                         "rights " + "reserved"):
            self.assertNotIn(fragment, source, fragment)


class PositiveAndNegativeTests(unittest.TestCase):
    def test_positive_vectors_hit_their_rule(self):
        for rule_id, lines in sorted(POSITIVE.items()):
            for line in lines:
                with self.subTest(rule=rule_id, line=line):
                    self.assertIn(rule_id, rules_in(line))

    def test_negative_vectors_do_not_hit_their_rule(self):
        for rule_id, lines in sorted(NEGATIVE.items()):
            for line in lines:
                with self.subTest(rule=rule_id, line=line):
                    self.assertNotIn(rule_id, rules_in(line))

    def test_the_word_copyrighted_is_not_a_notice_hit_but_copyright_and_c_year_are(self):
        # Pinned from the regex: the word boundary after "copyright" excludes "copyrighted" and "copyrights".
        self.assertNotIn("N1_copyright", rules_in(j("copy", "righted")))
        self.assertIn("N1_copyright", rules_in(j("copy", "right")))
        self.assertIn("N1_copyright", rules_in("(c) 2024"))
        self.assertNotIn("N1_copyright", rules_in("(c) 2124"))

    def test_mit_word_is_case_sensitive_and_needs_boundaries(self):
        self.assertIn("L2_mit_word", rules_in("MIT"))
        self.assertNotIn("L2_mit_word", rules_in("SMITH"))
        self.assertNotIn("L2_mit_word", rules_in("mit"))

    def test_s7_boundary_is_forty_hex_digits(self):
        self.assertIn("S7_long_hex", rules_in("f" * 40))
        self.assertNotIn("S7_long_hex", rules_in("f" * 39))

    def test_s6_value_boundary_is_eight_characters(self):
        self.assertIn("S6_assigned_secret", rules_in(j('api_key = "', "x" * 8, '"')))
        self.assertNotIn("S6_assigned_secret", rules_in(j('api_key = "', "x" * 7, '"')))

    def test_p1_requires_a_boundary_before_the_path(self):
        self.assertIn("P1_abs_path", rules_in("see /home/x"))
        self.assertNotIn("P1_abs_path", rules_in("src/home/x"))
        self.assertNotIn("P1_abs_path", rules_in("/tmp/x"))


class HitShapeTests(unittest.TestCase):
    def test_one_hit_per_rule_and_line_even_with_two_matches(self):
        line = j("AK", "IA", "ABCDEFGHIJKLMNOP", " ", "AS", "IA", "ABCDEFGHIJKLMNOP")
        found = [hit for hit in hits_of(line + "\n") if hit["rule"] == "S2_aws_key_id"]
        self.assertEqual(len(found), 1)

    def test_a_blank_text_has_no_hits(self):
        self.assertEqual(hits_of(""), [])
        self.assertEqual(hits_of("\n\n   \n"), [])

    def test_hits_have_exactly_the_documented_keys(self):
        hit = hits_of("http://a.example/x\n")[0]
        self.assertEqual(sorted(hit), ["excerpt", "hit_id", "line", "path", "rule"])
        self.assertEqual((hit["rule"], hit["path"], hit["line"]), ("U1_url", "a.txt", 1))


class TermRuleTests(unittest.TestCase):
    def matcher(self, *terms):
        return textscan.build_term_matcher(list(terms))

    def test_term_is_a_case_insensitive_substring(self):
        matcher = self.matcher("alice")
        for line in ("Hello Alice", "ALICE", "malice here"):
            self.assertIn("T1_user_term", {h["rule"] for h in hits_of(line + "\n", matcher=matcher)}, line)
        for line in ("alic e", "bob", "ali ce"):
            self.assertNotIn("T1_user_term", {h["rule"] for h in hits_of(line + "\n", matcher=matcher)}, line)

    def test_term_with_regex_characters_is_literal(self):
        matcher = self.matcher("a.c")
        self.assertEqual([h["rule"] for h in hits_of("abc\n", matcher=matcher)], [])
        self.assertEqual([h["rule"] for h in hits_of("a.c\n", matcher=matcher)], ["T1_user_term"])

    def test_no_matcher_means_no_t1_hit(self):
        self.assertIsNone(self.matcher())
        self.assertEqual(hits_of("alice\n", matcher=None), [])


if __name__ == "__main__":
    unittest.main()
