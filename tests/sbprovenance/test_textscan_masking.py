"""textscan masking (contract 6 and 3.3): secrets, emails and user terms never reach the output unmasked."""

import json
import os
import unittest

from sb_provenance import textscan
from sbprovenance import test_textscan_rules as support
from sbprovenance.test_textscan_rules import POSITIVE, hits_of, j

ELLIPSIS = "\u2026"
SECRET_RULES = sorted(rule_id for rule_id in POSITIVE if rule_id.startswith("S"))
SAMPLES = {  # one distinctive secret-shaped value per rule, each the whole line (and the whole match)
    "S1_private_key": j("-----BEGIN OPENSSH ", "PRIVATE KEY-----"),
    "S2_aws_key_id": j("AK", "IA", "QWERTYUIOPASDFGH"),
    "S3_github_token": j("gh", "p_", "Zx9Yw8Vu7Ts6Rq5Po4Nm3Lk2Jh1Gf0"),
    "S4_slack_token": j("xo", "xb-", "9876543210-QwErTy"),
    "S5_jwt": j("ey", "J", "Hdr1234567", ".", "Pld1234567", ".", "Sig1234567"),
    "S6_assigned_secret": j('api_key = "', "Zebra9876", '"'),
    "S7_long_hex": "9f8e7d6c5b" * 4,
    "S8_sk_style_key": j("s", "k-", "Kq3Lm9Zx2Vb7Nc4Qw8Er"),
}
HEX40 = "0123456789abcdef" * 2 + "01234567"
TERM = "Zq7Wvx"


def masked(secret):
    return secret[:4] + ELLIPSIS + "[len=%d]" % len(secret)


class SecretMaskTests(support.World):
    def test_every_secret_rule_masks_to_first_four_characters_and_length(self):
        self.assertEqual(len(SECRET_RULES), 8)
        for rule_id in SECRET_RULES:
            secret = SAMPLES[rule_id]
            found = hits_of("  " + secret + "\t\n")
            self.assertIn(rule_id, {hit["rule"] for hit in found})
            for hit in found:
                with self.subTest(rule=rule_id, hit=hit["rule"]):
                    self.assertEqual(hit["excerpt"], masked(secret))

    def test_secret_is_absent_from_json_md_and_stdout(self):
        for index, rule_id in enumerate(SECRET_RULES):
            self.put("d%d/v.txt" % index, "line one\n" + SAMPLES[rule_id] + "\n")
        code, stdout, stderr = self.scan()
        self.assertEqual(code, 0)
        texts = [self.read("textscan.json").decode("ascii"), self.read("textscan.md").decode("ascii"), stdout, stderr]
        envelope = self.load()
        for rule_id in SECRET_RULES:
            secret = SAMPLES[rule_id]
            for text in texts:
                self.assertNotIn(secret, text, rule_id)
                self.assertNotIn(secret[4:], text, rule_id)
                if rule_id != "S1_private_key":  # its tail is also the tail of the rule text that is printed
                    self.assertNotIn(secret.rstrip("\"'")[-8:], text, rule_id)
            found = [h for h in envelope["result"]["hits"] if h["rule"] == rule_id]
            self.assertEqual([h["excerpt"] for h in found], [masked(secret)], rule_id)

    def test_secret_does_not_leak_through_another_rules_excerpt(self):
        secret = SAMPLES["S7_long_hex"]
        line = "see http://a.example/x MIT " + secret + " and alice@example.com"
        hits = hits_of(line + "\n")
        self.assertEqual({"U1_url", "L2_mit_word", "S7_long_hex", "E1_email"}, {h["rule"] for h in hits})
        expected = "see http://a.example/x MIT " + masked(secret) + " and a***@example.com"
        for hit in hits:
            self.assertEqual(hit["excerpt"], expected, hit["rule"])
            self.assertNotIn(secret[4:], hit["excerpt"])

    def test_two_secrets_on_one_line_are_both_masked(self):
        first, second = SAMPLES["S2_aws_key_id"], SAMPLES["S8_sk_style_key"]
        (hit,) = [h for h in hits_of("a %s b %s c\n" % (first, second)) if h["rule"] == "S2_aws_key_id"]
        self.assertEqual(hit["excerpt"], "a %s b %s c" % (masked(first), masked(second)))

    def test_the_mask_is_applied_before_the_cut_at_120(self):
        line = "x" * 114 + " " + HEX40
        (hit,) = [h for h in hits_of(line + "\n") if h["rule"] == "S7_long_hex"]
        self.assertEqual(len(hit["excerpt"]), 120)
        self.assertEqual(hit["excerpt"], ("x" * 114 + " " + masked(HEX40))[:120])
        self.assertNotIn(HEX40[4:], hit["excerpt"])

    def test_excerpt_is_the_stripped_line_cut_at_120_characters(self):
        line = "\t  http://a.example/" + "p" * 200 + "  \r"
        (hit,) = hits_of(line + "\n")
        self.assertEqual(hit["excerpt"], line.strip()[:120])
        self.assertEqual(len(hit["excerpt"]), 120)
        (short,) = hits_of("  http://a.example/p  \n")
        self.assertEqual(short["excerpt"], "http://a.example/p")
        exactly = "http://a.example/" + "p" * 103
        (hit,) = hits_of(exactly + "\n")
        self.assertEqual((len(exactly), hit["excerpt"]), (120, exactly))

    def test_a_secret_inside_an_email_shaped_value_is_masked_as_a_secret(self):
        line = j('password = "', "x@example.com1", '"')
        for hit in hits_of(line + "\n"):
            self.assertEqual(hit["excerpt"], masked(line), hit["rule"])


class EmailMaskTests(support.World):
    def test_email_keeps_first_character_of_local_part_and_the_domain(self):
        (hit,) = hits_of("alice@example.com\n")
        self.assertEqual(hit["excerpt"], "a***@example.com")
        (hit,) = hits_of("contact Zorbulon.Q+tag@Mail.Example.org now\n")
        self.assertEqual(hit["excerpt"], "contact Z***@Mail.Example.org now")

    def test_two_emails_on_one_line(self):
        (hit,) = hits_of("a.b@x.example and c.d@y.example\n")
        self.assertEqual(hit["excerpt"], "a***@x.example and c***@y.example")

    def test_email_is_masked_in_other_rules_excerpts(self):
        hits = hits_of("see http://a.example/?to=zorbulon.q@example.org\n")
        self.assertEqual({h["rule"] for h in hits}, {"U1_url", "E1_email"})
        for hit in hits:
            self.assertNotIn("orbulon", hit["excerpt"])

    def test_local_part_never_reaches_the_files(self):
        self.put("a.txt", "mail zorbulon.q@example.org please\n")
        code, stdout, stderr = self.scan()
        self.assertEqual(code, 0)
        for text in (self.read("textscan.json"), self.read("textscan.md"), stdout.encode(), stderr.encode()):
            self.assertNotIn(b"orbulon", text)
        (hit,) = self.load()["result"]["hits"]
        self.assertEqual(hit["excerpt"], "mail z***@example.org please")


class TermTests(support.World):
    def terms_file(self, text, name="terms-file-name-marker.txt"):
        path = os.path.join(self.base, name)
        with open(path, "wb") as handle:
            handle.write(text if isinstance(text, bytes) else text.encode("utf-8"))
        return path

    def test_t1_excerpt_is_a_fixed_text_and_the_term_is_never_printed(self):
        self.put("a.txt", "first\nnote about %s here\nlast\n" % TERM.lower())
        path = self.terms_file(TERM + "\n")
        code, stdout, stderr = self.scan(["--terms-file", path])
        self.assertEqual((code, stderr), (0, ""))
        envelope = self.load()
        (hit,) = [h for h in envelope["result"]["hits"] if h["rule"] == "T1_user_term"]
        self.assertEqual((hit["excerpt"], hit["line"], hit["path"]), ("[term hit]", 2, "a.txt"))
        for text in (self.read("textscan.json"), self.read("textscan.md"), stdout.encode()):
            self.assertNotIn(TERM.lower().encode(), text.lower())

    def test_terms_file_is_read_but_its_path_is_not_printed(self):
        self.put("a.txt", "x %s y\n" % TERM)
        path = self.terms_file(TERM)
        code, stdout, stderr = self.scan(["--terms-file", path])
        self.assertEqual(code, 0)
        self.assertEqual(self.load()["result"]["terms_count"], 1)
        for text in (self.read("textscan.json"), self.read("textscan.md"), stdout.encode(), stderr.encode()):
            self.assertNotIn(b"terms-file-name-marker", text)
            self.assertNotIn(self.base.encode(), text)
        self.assertEqual(self.load()["inputs"], {"root": "subject", "terms_file": True})

    def test_term_is_masked_in_other_rules_excerpts(self):
        matcher = textscan.build_term_matcher([TERM])
        (hit,) = [h for h in hits_of("see http://a.example/%s now\n" % TERM, matcher=matcher) if h["rule"] == "U1_url"]
        self.assertEqual(hit["excerpt"], "see http://a.example/[term hit] now")

    def test_term_inside_an_email_hides_the_whole_address(self):
        matcher = textscan.build_term_matcher(["example"])
        hits = hits_of("mail alice@example.com\n", matcher=matcher)
        self.assertEqual({h["rule"]: h["excerpt"] for h in hits},
                         {"E1_email": "mail [term hit]", "T1_user_term": "[term hit]"})

    def test_term_inside_a_secret_is_masked_as_the_secret(self):
        matcher = textscan.build_term_matcher(["qwert"])
        secret = SAMPLES["S2_aws_key_id"]
        for hit in hits_of(secret + "\n", matcher=matcher):
            if hit["rule"] == "T1_user_term":
                self.assertEqual(hit["excerpt"], "[term hit]")
            else:
                self.assertEqual(hit["excerpt"], masked(secret))

    def test_blank_and_comment_lines_are_ignored_and_terms_are_stripped(self):
        self.assertEqual(textscan.parse_terms("\n# a comment\n   \n  alpha  \r\n\t# indented comment\nBeta\n"),
                         ["alpha", "Beta"])
        self.assertEqual(textscan.parse_terms("\ufeffalpha\n"), ["alpha"])
        self.assertEqual(textscan.parse_terms(""), [])
        self.assertEqual(textscan.parse_terms("a\nA\n"), ["a", "A"])
        self.assertEqual(textscan.parse_terms("#hash\nx#y\n"), ["x#y"])

    def test_terms_count_is_recorded_and_zero_terms_give_no_t1_hit(self):
        self.put("a.txt", "alpha beta\n")
        path = self.terms_file("# nothing here\n\n   \n")
        envelope = self.scan_ok(["--terms-file", path])
        self.assertEqual(envelope["result"]["terms_count"], 0)
        self.assertEqual(envelope["result"]["rule_counts"]["T1_user_term"], 0)
        self.assertEqual(envelope["result"]["hits"], [])
        self.assertEqual(envelope["inputs"]["terms_file"], True)

    def test_without_a_terms_file_there_are_no_terms(self):
        self.put("a.txt", "alpha beta\n")
        envelope = self.scan_ok()
        self.assertEqual(envelope["result"]["terms_count"], 0)
        self.assertEqual(envelope["inputs"], {"root": "subject", "terms_file": False})

    def test_several_terms_one_hit_per_line_and_count_of_terms(self):
        self.put("a.txt", "alpha and beta\nnone\nBETA\n")
        path = self.terms_file("alpha\nbeta\n")
        envelope = self.scan_ok(["--terms-file", path])
        self.assertEqual(envelope["result"]["terms_count"], 2)
        found = [(h["line"], h["excerpt"]) for h in envelope["result"]["hits"] if h["rule"] == "T1_user_term"]
        self.assertEqual(found, [(1, "[term hit]"), (3, "[term hit]")])

    def test_a_terms_file_of_exactly_two_mib_is_read(self):
        self.put("a.txt", "alpha\n")
        path = self.terms_file(b"alpha\n" * (2 * 1024 * 1024 // 6) + b"x" * (2 * 1024 * 1024 % 6))
        self.assertEqual(os.path.getsize(path), 2 * 1024 * 1024)
        envelope = self.scan_ok(["--terms-file", path])
        self.assertEqual(envelope["result"]["terms_count"], 2 * 1024 * 1024 // 6 + 1)

    def test_a_terms_file_that_cannot_be_used_is_a_refusal_and_writes_nothing(self):
        self.put("a.txt", "x\n")
        directory = os.path.join(self.base, "adir")
        os.makedirs(directory)
        cases = [os.path.join(self.base, "missing.txt"), directory, self.terms_file(b"\xff\xfe\x00bad\n", "bad.txt"),
                 self.terms_file(b"x" * (2 * 1024 * 1024 + 1), "big.txt")]
        for path in cases:
            code, stdout, stderr = self.scan(["--terms-file", path])
            self.assertEqual((code, stdout), (3, ""), path)
            self.assertTrue(stderr.strip(), path)
            self.assertFalse(os.path.exists(self.out), path)


class UrlHostMaskTests(support.World):
    """url_hosts is built from the same masked view as the excerpts: no term or secret-shaped host is printed."""

    MASKED_HOST = "(masked)"

    def assert_absent(self, needles, argv=(), out=None):
        code, stdout, stderr = self.scan(argv, out)
        self.assertEqual((code, stderr), (0, ""))
        for text in (self.read("textscan.json", out), self.read("textscan.md", out), stdout.encode()):
            for needle in needles:
                self.assertNotIn(needle.lower().encode(), text.lower())
        return self.load(out)["result"]["url_hosts"]

    def test_a_term_inside_a_host_is_not_printed_in_url_hosts(self):
        self.put("a.txt", "see https://%s.github.io/page\nsee https://plain.example/x\n" % TERM.lower())
        path = os.path.join(self.base, "terms.txt")
        with open(path, "w") as handle:
            handle.write(TERM + "\n")
        hosts = self.assert_absent([TERM], ["--terms-file", path])
        self.assertEqual(hosts, {self.MASKED_HOST: 1, "plain.example": 1})

    def test_a_secret_shaped_host_is_not_printed_in_url_hosts(self):
        for name, host in (("hex", HEX40), ("aws", j("AK", "IA", "QWERTYUIOPASDFGH"))):
            with self.subTest(name):
                self.put("%s.txt" % name, "see https://%s/x\n" % host)
                hosts = self.assert_absent([host, host[4:]], out=os.path.join(self.base, "out-" + name))
                self.assertNotIn(host.lower(), hosts)
                self.assertEqual(hosts.get(self.MASKED_HOST), 1)
                os.remove(os.path.join(self.root, "%s.txt" % name))

    def test_an_email_shaped_user_info_does_not_hide_the_real_host_and_is_not_printed(self):
        self.put("a.txt", "see https://orbulon@host.example/x\n")
        hosts = self.assert_absent(["orbulon"])
        self.assertEqual(hosts, {"host.example": 1})

    def hosts_with_terms(self, terms, text):
        self.put("a.txt", text)
        path = os.path.join(self.base, "terms-%d.txt" % len(os.listdir(self.base)))
        with open(path, "w") as handle:
            handle.write("\n".join(terms) + "\n")
        return self.assert_absent(terms, ["--terms-file", path], out=os.path.join(self.base, "out-%d" % len(os.listdir(self.base))))

    def test_a_term_before_the_url_on_the_same_line_does_not_hide_its_host(self):
        self.assertEqual(self.hosts_with_terms([TERM], "%s says see http://a.example/p\n" % TERM), {"a.example": 1})

    def test_a_term_after_the_url_on_the_same_line_does_not_hide_its_host(self):
        self.assertEqual(self.hosts_with_terms([TERM], "see http://a.example/p then %s\n" % TERM), {"a.example": 1})

    def test_a_term_that_ends_exactly_where_the_url_starts_does_not_hide_its_host(self):
        self.assertEqual(self.hosts_with_terms([TERM], "%shttp://a.example/p\n" % TERM), {"a.example": 1})

    def test_a_term_that_starts_exactly_where_the_url_ends_does_not_hide_its_host(self):
        self.assertEqual(self.hosts_with_terms([")" + TERM], "http://a.example/p)%s\n" % TERM), {"a.example": 1})

    def test_a_secret_that_starts_before_the_url_and_covers_it_hides_its_host(self):
        host = "zebrahost.example"
        self.put("a.txt", j('api_key = "', "https://", host, '/abc"') + "\n")
        hosts = self.assert_absent([host, "zebrahost"])
        self.assertEqual(hosts, {self.MASKED_HOST: 1})

    def test_a_term_that_starts_before_the_scheme_and_ends_inside_the_url_hides_its_host(self):
        self.put("a.txt", "see https://lead.example/p\n")
        path = os.path.join(self.base, "terms-lead.txt")
        with open(path, "w") as handle:
            handle.write("e https://lead\n")
        hosts = self.assert_absent(["e https://lead", "lead.example"], ["--terms-file", path])
        self.assertEqual(hosts, {self.MASKED_HOST: 1})

    def test_longest_term_wins_when_one_term_is_a_prefix_of_another(self):
        matcher = textscan.build_term_matcher(["ali", "alice"])
        (hit,) = [h for h in hits_of("see http://a.example/alice now\n", matcher=matcher) if h["rule"] == "U1_url"]
        self.assertEqual(hit["excerpt"], "see http://a.example/[term hit] now")


if __name__ == "__main__":
    unittest.main()
