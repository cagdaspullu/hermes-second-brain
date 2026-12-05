"""classify-check (contract 6.1): complete, missing, unknown, invalid, digest and finding handling."""

import json
import os
import unittest

from sb_provenance import textscan
from sbprovenance import test_textscan_rules as support
from sbprovenance.test_textscan_rules import run_cli
from sbprovenance.tree_support import snapshot

SCHEMA = "sb-provenance/classification/1"
CLASSES = ["SCANNER_DEFINITION", "POLICY_TEXT", "DOC_REFERENCE_URL", "SYNTHETIC_FIXTURE", "TEST_VECTOR", "DIGEST",
           "ENVIRONMENT_PATH_IN_DOC", "THIRD_PARTY_TEXT", "PERSONAL_DATA", "SECRET", "UNSURE"]
FINDINGS = ["THIRD_PARTY_TEXT", "PERSONAL_DATA", "SECRET", "UNSURE"]
BENIGN = CLASSES[:7]
REASON = "An invented value used by a test."


def canonical_line(**fields):
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


class ClassifyWorld(support.World):
    def setUp(self):
        super().setUp()
        self.put("a.txt", "MIT\nhttp://h.example/x\n")
        self.put("b/c.txt", "(c) 2024\n")
        self.put("fixtures/f.txt", "x\n")
        self.put("\u00e9.txt", "MIT\n")
        self.put("z.txt", "MIT\n")
        envelope = self.scan_ok()
        self.digest = envelope["content_digest"]
        self.scan_path = os.path.join(self.out, "textscan.json")
        self.ids = [g["group_id"] for g in envelope["result"]["groups"]]
        self.cls_path = os.path.join(self.base, "classification.json")

    def classification(self, groups=None, digest=None, schema=SCHEMA, raw=None):
        if raw is None:
            if groups is None:
                groups = {gid: {"class": "TEST_VECTOR", "reason": REASON} for gid in self.ids}
            raw = json.dumps({"schema": schema, "scan_content_digest": self.digest if digest is None else digest,
                              "groups": groups})
        with open(self.cls_path, "wb") as handle:
            handle.write(raw if isinstance(raw, bytes) else raw.encode("utf-8"))
        return self.cls_path

    def check(self, **kwargs):
        path = self.classification(**kwargs)
        before = snapshot(self.base)
        code, stdout, stderr = run_cli("classify-check", "--scan", self.scan_path, "--classification", path)
        self.assertEqual(snapshot(self.base), before)  # classify-check writes nothing
        return code, stdout, stderr

    def verdict(self, **kwargs):
        code, stdout, stderr = self.check(**kwargs)
        self.assertEqual(stderr, "")
        self.assertEqual(stdout.count("\n"), 1)
        return code, json.loads(stdout)


class CompleteTests(ClassifyWorld):
    def test_the_tree_has_the_groups_the_tests_rely_on(self):
        self.assertEqual(self.ids, ["L2_mit_word|a.txt", "U1_url|a.txt", "N1_copyright|b/c.txt",
                                    "F1_fixture_file|fixtures/f.txt", "L2_mit_word|z.txt", "L2_mit_word|\u00e9.txt"])

    def test_a_complete_classification_exits_0_with_the_exact_line(self):
        code, stdout, stderr = self.check()
        counts = {name: 0 for name in CLASSES}
        counts["TEST_VECTOR"] = len(self.ids)
        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(stdout, canonical_line(complete=True, missing=[], unknown=[], invalid=[], digest_ok=True,
                                                class_counts=counts, findings=[]))

    def test_every_class_is_accepted_and_counted(self):
        groups = {gid: {"class": CLASSES[n % 11], "reason": REASON} for n, gid in enumerate(self.ids)}
        code, found = self.verdict(groups=groups)
        self.assertEqual(code, 0)
        expected = {name: 0 for name in CLASSES}
        for n in range(len(self.ids)):
            expected[CLASSES[n % 11]] += 1
        self.assertEqual(found["class_counts"], expected)

    def test_the_class_table_is_the_contract_one(self):
        self.assertEqual(list(textscan.CLASSES), CLASSES)
        self.assertEqual(list(textscan.FINDING_CLASSES), FINDINGS)
        self.assertEqual(textscan.REASON_LIMIT, 300)
        self.assertEqual(textscan.CLASSIFICATION_SCHEMA, SCHEMA)

    def test_findings_are_the_groups_of_the_four_finding_classes_sorted(self):
        classes = ["SECRET", "TEST_VECTOR", "UNSURE", "PERSONAL_DATA", "THIRD_PARTY_TEXT", "DIGEST"]
        groups = {gid: {"class": classes[n], "reason": REASON} for n, gid in enumerate(self.ids)}
        code, found = self.verdict(groups=groups)
        self.assertEqual(code, 0)
        wanted = sorted(gid for n, gid in enumerate(self.ids) if classes[n] in FINDINGS)
        self.assertEqual(len(wanted), 4)
        self.assertEqual(found["findings"], wanted)
        self.assertEqual(found["class_counts"]["SECRET"], 1)
        self.assertEqual(found["class_counts"]["DIGEST"], 1)
        self.assertEqual(sum(found["class_counts"].values()), 6)

    def test_an_empty_scan_and_an_empty_classification_are_complete(self):
        empty = os.path.join(self.base, "emptytree")
        os.makedirs(empty)
        out = os.path.join(self.base, "out-empty")
        self.assertEqual(run_cli("textscan", empty, "--out", out)[0], 0)
        with open(os.path.join(out, "textscan.json"), encoding="ascii") as handle:
            digest = json.load(handle)["content_digest"]
        self.scan_path = os.path.join(out, "textscan.json")
        self.digest = digest
        code, found = self.verdict(groups={})
        self.assertEqual((code, found["complete"], found["missing"]), (0, True, []))


class IncompleteTests(ClassifyWorld):
    def good(self):
        return {gid: {"class": "POLICY_TEXT", "reason": REASON} for gid in self.ids}

    def test_missing_group(self):
        groups = self.good()
        gone = groups.pop(self.ids[2])
        code, found = self.verdict(groups=groups)
        self.assertEqual((code, found["complete"], found["missing"], found["unknown"], found["invalid"]),
                         (4, False, [self.ids[2]], [], []))
        self.assertTrue(found["digest_ok"])
        self.assertEqual(found["class_counts"]["POLICY_TEXT"], len(self.ids) - 1)
        self.assertEqual(gone["class"], "POLICY_TEXT")

    def test_unknown_group(self):
        groups = self.good()
        groups["S7_long_hex|nowhere.txt"] = {"class": "DIGEST", "reason": REASON}
        groups["A1_other|b"] = {"class": "DIGEST", "reason": REASON}
        code, found = self.verdict(groups=groups)
        self.assertEqual((code, found["complete"], found["unknown"]), (4, False, ["A1_other|b", "S7_long_hex|nowhere.txt"]))
        self.assertEqual(found["missing"], [])
        self.assertEqual(found["class_counts"]["DIGEST"], 0)  # a group the scan does not have is not counted
        self.assertEqual(found["class_counts"]["POLICY_TEXT"], len(self.ids))

    def test_invalid_class(self):
        for bad in ("secret", "NOT_A_CLASS", "", None, 7, ["SECRET"]):
            groups = self.good()
            groups[self.ids[1]] = {"class": bad, "reason": REASON}
            code, found = self.verdict(groups=groups)
            self.assertEqual((code, found["invalid"], found["complete"]), (4, [self.ids[1]], False), bad)
            self.assertEqual(sum(found["class_counts"].values()), len(self.ids) - 1)
            self.assertEqual(found["findings"], [])

    def test_empty_reason_and_other_bad_reasons(self):
        for bad in ("", "   ", "\t\n", None, 5, ["x"]):
            groups = self.good()
            groups[self.ids[0]] = {"class": "UNSURE", "reason": bad}
            code, found = self.verdict(groups=groups)
            self.assertEqual((code, found["invalid"]), (4, [self.ids[0]]), bad)
            self.assertEqual(found["findings"], [], bad)  # an invalid entry is not a counted finding
            self.assertEqual(found["class_counts"]["UNSURE"], 0, bad)

    def test_reason_longer_than_300_characters_is_invalid_and_300_is_fine(self):
        groups = self.good()
        groups[self.ids[0]] = {"class": "UNSURE", "reason": "r" * 300}
        code, found = self.verdict(groups=groups)
        self.assertEqual((code, found["invalid"], found["findings"]), (0, [], [self.ids[0]]))
        groups[self.ids[0]] = {"class": "UNSURE", "reason": "r" * 301}
        code, found = self.verdict(groups=groups)
        self.assertEqual((code, found["invalid"]), (4, [self.ids[0]]))
        groups[self.ids[0]] = {"class": "UNSURE", "reason": "\u00e9" * 300}  # characters, not bytes
        self.assertEqual(self.verdict(groups=groups)[0], 0)

    def test_entry_must_be_an_object_with_exactly_class_and_reason(self):
        for bad in ("SECRET", ["SECRET", REASON], None, {"class": "SECRET"}, {"reason": REASON},
                    {"class": "SECRET", "reason": REASON, "note": "x"}):
            groups = self.good()
            groups[self.ids[3]] = bad
            code, found = self.verdict(groups=groups)
            self.assertEqual((code, found["invalid"]), (4, [self.ids[3]]), bad)

    def test_wrong_or_missing_scan_content_digest(self):
        for digest in ("0" * 64, "", "x"):
            code, found = self.verdict(digest=digest)
            self.assertEqual((code, found["digest_ok"], found["complete"]), (4, False, False), digest)
            self.assertEqual((found["missing"], found["unknown"], found["invalid"]), ([], [], []))
        raw = json.dumps({"schema": SCHEMA, "groups": {}})
        code, found = self.verdict(raw=raw)
        self.assertEqual((code, found["digest_ok"]), (4, False))
        raw = json.dumps({"schema": SCHEMA, "scan_content_digest": 5, "groups": {}})
        self.assertEqual(self.verdict(raw=raw)[1]["digest_ok"], False)

    def test_a_duplicated_group_key_is_invalid_even_though_each_value_is_fine(self):
        entry = json.dumps({"class": "TEST_VECTOR", "reason": REASON})
        others = ",".join("%s:%s" % (json.dumps(g), entry) for g in self.ids[1:])
        raw = ('{"schema":"%s","scan_content_digest":"%s","groups":{%s:%s,%s,%s:%s}}'
               % (SCHEMA, self.digest, json.dumps(self.ids[0]), entry, others, json.dumps(self.ids[0]), entry))
        code, found = self.verdict(raw=raw)
        self.assertEqual((code, found["complete"], found["invalid"], found["missing"]), (4, False, [self.ids[0]], []))

    def test_a_duplicated_key_elsewhere_is_invalid_too(self):
        entry = json.dumps({"class": "TEST_VECTOR", "reason": REASON})
        groups = "{%s}" % ",".join("%s:%s" % (json.dumps(g), entry) for g in self.ids)
        raw = '{"schema":"%s","schema":"%s","scan_content_digest":"%s","groups":%s}' % (SCHEMA, SCHEMA, self.digest, groups)
        code, found = self.verdict(raw=raw)
        self.assertEqual((code, found["invalid"]), (4, ["(duplicate key) schema"]))
        raw = ('{"schema":"%s","scan_content_digest":"%s","groups":{%s:{"class":"DIGEST","class":"DIGEST","reason":"r"}}}'
               % (SCHEMA, self.digest, json.dumps(self.ids[0])))
        code, found = self.verdict(raw=raw)
        self.assertEqual(code, 4)
        self.assertIn("(duplicate key) class", found["invalid"])

    def test_a_file_that_is_not_json_is_incomplete_with_every_group_missing(self):
        for raw in (b"this is not json", b"", b"{", b"\xff\xfe\x00", b"\xef\xbb\xbf{}", b"[1, 2]", b"null", b'"text"'):
            code, found = self.verdict(raw=raw)
            self.assertEqual(code, 4, raw)
            self.assertEqual((found["complete"], found["digest_ok"], found["invalid"]), (False, False, ["(not a json object)"]), raw)
            self.assertEqual(found["missing"], sorted(self.ids))
            self.assertEqual((found["unknown"], found["findings"]), ([], []))
            self.assertEqual(sum(found["class_counts"].values()), 0)

    def test_wrong_schema_and_bad_groups_container(self):
        code, found = self.verdict(schema="sb-provenance/classification/2")
        self.assertEqual((code, found["invalid"]), (4, ["(schema)"]))
        code, found = self.verdict(raw=json.dumps({"scan_content_digest": self.digest, "groups": {}}))
        self.assertEqual(found["invalid"], ["(schema)"])
        for groups in ("x", [], None, 3):
            raw = json.dumps({"schema": SCHEMA, "scan_content_digest": self.digest, "groups": groups})
            code, found = self.verdict(raw=raw)
            self.assertEqual((code, found["invalid"], found["missing"]), (4, ["(groups)"], sorted(self.ids)), groups)
        code, found = self.verdict(raw=json.dumps({"schema": SCHEMA, "scan_content_digest": self.digest}))
        self.assertEqual(found["invalid"], ["(groups)"])

    def test_the_verdict_does_not_echo_reasons(self):
        groups = self.good()
        groups[self.ids[0]] = {"class": "SECRET", "reason": "unique-reason-marker-xyz"}
        code, stdout, stderr = self.check(groups=groups)
        self.assertEqual(code, 0)
        self.assertNotIn("unique-reason-marker-xyz", stdout + stderr)

    def test_missing_unknown_and_invalid_are_sorted(self):
        groups = {self.ids[5]: {"class": "BAD", "reason": REASON}, self.ids[1]: {"class": "BAD", "reason": REASON},
                  "Z9_x|q": {"class": "DIGEST", "reason": REASON}, "A9_x|q": {"class": "DIGEST", "reason": REASON}}
        code, found = self.verdict(groups=groups)
        self.assertEqual(found["invalid"], sorted([self.ids[5], self.ids[1]]))
        self.assertEqual(found["unknown"], ["A9_x|q", "Z9_x|q"])
        self.assertEqual(found["missing"], sorted(set(self.ids) - {self.ids[5], self.ids[1]}))


class UnreadableInputTests(ClassifyWorld):
    def assert_input_error(self, scan, cls):
        before = snapshot(self.base)
        code, stdout, stderr = run_cli("classify-check", "--scan", scan, "--classification", cls)
        self.assertEqual((code, stdout), (2, ""), (scan, cls))
        self.assertTrue(stderr.strip())
        self.assertEqual(snapshot(self.base), before)

    def test_unreadable_input_paths_exit_2_with_nothing_on_stdout(self):
        cls = self.classification()
        missing = os.path.join(self.base, "missing.json")
        self.assert_input_error(missing, cls)
        self.assert_input_error(self.scan_path, missing)
        self.assert_input_error(self.base, cls)
        self.assert_input_error(self.scan_path, self.base)

    def test_a_scan_file_that_is_not_a_textscan_output_exits_2(self):
        cls = self.classification()
        bad = {}
        bad["notjson.json"] = b"nope"
        bad["list.json"] = b"[]"
        bad["manifest.json"] = json.dumps({"command": "manifest", "content_digest": "x", "result": {"groups": []}}).encode()
        bad["nogroups.json"] = json.dumps({"command": "textscan", "content_digest": "x", "result": {}}).encode()
        bad["nodigest.json"] = json.dumps({"command": "textscan", "result": {"groups": []}}).encode()
        bad["badgroup.json"] = json.dumps({"command": "textscan", "content_digest": "x", "result": {"groups": [{}]}}).encode()
        bad["binary.json"] = b"\xff\xfe"
        for name, data in bad.items():
            path = os.path.join(self.base, name)
            with open(path, "wb") as handle:
                handle.write(data)
            self.assert_input_error(path, cls)

    def test_missing_arguments_are_usage_errors(self):
        for argv in (["classify-check"], ["classify-check", "--scan", self.scan_path],
                     ["classify-check", "--classification", self.cls_path]):
            code, stdout, stderr = run_cli(*argv)
            self.assertEqual((code, stdout), (2, ""), argv)


class PureFunctionTests(unittest.TestCase):
    def test_check_classification_on_bytes(self):
        raw = json.dumps({"schema": SCHEMA, "scan_content_digest": "d", "groups": {"R|p": {"class": "DIGEST", "reason": "r"}}})
        found = textscan.check_classification("d", ["R|p"], raw.encode())
        self.assertTrue(found["complete"])
        self.assertEqual(found["class_counts"]["DIGEST"], 1)
        self.assertEqual(sorted(found), ["class_counts", "complete", "digest_ok", "findings", "invalid", "missing", "unknown"])
        found = textscan.check_classification("other", ["R|p", "S|q"], raw.encode())
        self.assertEqual((found["complete"], found["digest_ok"], found["missing"]), (False, False, ["S|q"]))


if __name__ == "__main__":
    unittest.main()
