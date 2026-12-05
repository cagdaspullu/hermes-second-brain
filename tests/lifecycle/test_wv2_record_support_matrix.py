"""The wheel v2 Path A receipts (P2-L-v5-*) are recorded as received and the old wheel stays as labelled history (WV2-13).

Facts below are copied from the host comments `WV2 HOST-A RECEIPTS FULL TEXT` (comment 600), `WV2 HOST-A RECEIPTS v2 FULL TEXT`
(comment 602, correction 603) and the BUILD card (six hashes). The negative tests mutate a copy of the two documents and require
the checker to name the exact rule that broke. Standard library only.
"""

import os
import shutil
import tempfile
import unittest

from lifecycle import support_matrix_check as smc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
OLD = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
V2 = {"wheel": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d",
      "sdist": "0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36",
      "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
      "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"}
# receipt id -> (row id, verdict, exit code, tests, skips, failures, errors, previous latest)
V5 = {
    "P2-L-v5-cp3.12.3-plain": ("linux-x86_64-cp3.12.3-plain", "INCOMPLETE", 3, 5204, 221, 0, 0, "P2-L-v4-cp3.12.3-plain"),
    "P2-L-v5-cp3.12.3-overlay": ("linux-x86_64-cp3.12.3-overlay", "PASS", 0, 5204, 35, 0, 0, "P2-L-v4-cp3.12.3-overlay"),
    "P2-L-v5-cp3.14.9-plain": ("linux-x86_64-cp3.14.9-plain", "INCOMPLETE", 3, 5204, 217, 0, 0, "P2-L-v4-cp3.14.9-plain"),
    "P2-L-v5-cp3.14.9-overlay": ("linux-x86_64-cp3.14.9-overlay", "PASS", 0, 5204, 37, 0, 0, "P2-L-v4-cp3.14.9-overlay"),
}


V3 = {"wheel": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896",
      "sdist": "b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108",
      "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
      "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"}
# REL-5: run 6 (wheel v3 / README bundle) is the latest run of each Linux row; run 5 (wheel v2, the table above) is its last history entry
V6 = {receipt_id.replace("-v5-", "-v6-"): (row_id, verdict, receipt_id) for receipt_id, (row_id, verdict, *_rest) in V5.items()}


def row_of(matrix, row_id):
    return next(row for row in matrix["rows"] if row["row_id"] == row_id)


def receipt_of(receipts, receipt_id):
    return next(item for item in receipts["receipts"] if item["id"] == receipt_id)


class V5ReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = smc.load_documents(DOCS)

    def test_the_real_documents_pass_the_checker_and_the_narrative_check(self):
        self.assertEqual(smc.check_documents(DOCS), [])
        self.assertEqual(smc.check_receipt_narrative(DOCS), [])

    def test_the_four_receipts_carry_the_verdicts_exit_codes_and_unit_counts_of_the_host_comment(self):
        for receipt_id, (_, verdict, exit_code, tests, skips, failures, errors, _) in V5.items():
            with self.subTest(receipt=receipt_id):
                item = receipt_of(self.receipts, receipt_id)
                self.assertEqual((item["kind"], item["run"], item["verdict"], item["exit_code"]), ("lifecycle-gate", 5, verdict, exit_code))
                self.assertEqual(item["unit"], {"tests": tests, "skips": skips, "failures": failures, "errors": errors})
                self.assertEqual(item["source"]["card"], "t_81731bd7")
                self.assertEqual(item["source"]["comment"], 602)
                self.assertEqual(item["os"], "Linux")
                self.assertEqual(item["arch"], "x86_64")

    def test_the_plain_rows_are_incomplete_with_no_gate_built_bundle_and_the_overlay_rows_pass_13_of_13(self):
        for receipt_id in V5:
            item = receipt_of(self.receipts, receipt_id)
            if item["verdict"] == "PASS":
                self.assertEqual(sorted(set(item["checks"].values())), ["pass"])
                self.assertEqual(len(item["checks"]), 13)
                self.assertEqual({key: item["bundle"][key] for key in ("wheel", "sdist", "pyz", "skill")}, V2)
            else:
                self.assertIsNone(item["bundle"])
                self.assertEqual(item["checks"]["LG-ENV"], "pass")
                self.assertEqual(item["checks"]["LG-UNIT"], "pass")
                self.assertEqual(item["checks"]["LG-BUNDLE"], "not_run")

    def test_the_gate_built_sums_and_provenance_hashes_are_the_ones_each_overlay_run_reported(self):
        for receipt_id, sums, provenance in (
                ("P2-L-v5-cp3.12.3-overlay", "34d61481e975911bf877d4cc6190a2a46c7e3cf60e2c11e218cfaba8184f370b",
                 "3fe3a018452dafdbba38e99eb71c7ce99e51c3d670d60653bb1ee2b4a804fab8"),
                ("P2-L-v5-cp3.14.9-overlay", "9ad15d31ee8fbb692e6c69fa509e3a16216027c5da5b4c4e8dcf473fb1ee18ed",
                 "d356eada7a8c4205a7b233451b6b5ee5dd5615726cbe13074c42431ac1ea412b")):
            bundle = receipt_of(self.receipts, receipt_id)["bundle"]
            self.assertEqual((bundle["sums"], bundle["provenance"]), (sums, provenance))

    def test_each_linux_row_keeps_its_v5_receipt_as_the_last_history_entry_and_cites_run_six_as_wheel_v3(self):
        for receipt_id, (row_id, verdict, previous) in V6.items():
            with self.subTest(row=row_id):
                row = row_of(self.matrix, row_id)
                self.assertEqual(row["latest_receipt"], receipt_id)
                self.assertEqual(row["run_verdict"], verdict)
                self.assertEqual(row["history"][-1], {"receipt": previous, "verdict": receipt_of(self.receipts, previous)["verdict"]})
                self.assertEqual(row["evidence"][0], receipt_id)
                self.assertIn(previous, row["evidence"])
                self.assertEqual(row["wheel_generation"], "wheel v3")
                self.assertEqual(row["support_claim"], "none")
                # unchanged P1 receipt B (CPython 3.14.9 only, the P1 wheel); no wheel v2 run changed host skill loading
                self.assertEqual(row["host_skill_loading"]["status"] == "P1-B-PASS", "cp3.14.9" in row_id)

    def test_the_overlay_rows_carry_the_wheel_v3_bundle_prefixes_including_the_sdist_and_the_plain_rows_carry_none(self):
        for receipt_id, (row_id, *_rest) in V6.items():
            bundle = row_of(self.matrix, row_id)["bundle"]
            full = receipt_of(self.receipts, receipt_id)["bundle"]
            if full is None:
                self.assertEqual(bundle, {"wheel_sha256_12": None, "sdist_sha256_12": None, "pyz_sha256_12": None, "sums_sha256_12": None})
            else:
                self.assertEqual({key: full[key] for key in V3}, V3)
                self.assertEqual(bundle, {"wheel_sha256_12": V3["wheel"][:12], "sdist_sha256_12": V3["sdist"][:12],
                                          "pyz_sha256_12": V3["pyz"][:12], "sums_sha256_12": full["sums"][:12]})

    def test_no_current_row_or_table_line_shows_the_old_wheel_hash_as_current(self):
        text = smc.read(os.path.join(DOCS, "SUPPORT_MATRIX.md"))
        shown = text[text.index(smc.TABLE_BEGIN):text.index(smc.TABLE_END)]
        self.assertNotIn(OLD[:12], shown)
        self.assertNotIn(V2["wheel"][:12], shown)  # REL-5: the wheel v2 is history too
        for row in self.matrix["rows"]:
            if row["row_id"].startswith("linux-x86_64-cp3.1") and row["latest_receipt"].startswith("P2-L-v6-"):
                self.assertNotIn(row["bundle"]["wheel_sha256_12"], (OLD[:12], V2["wheel"][:12]))

    def test_the_macos_conda_row_is_unchanged_in_content_and_labelled_old_wheel_and_b7_b8_stay_not_run(self):
        row = row_of(self.matrix, "macos-arm64-cp3.13")
        self.assertEqual((row["latest_receipt"], row["run_verdict"], row["wheel_generation"]), ("P2-M-v2-cp3.13.5-conda-plain", "PASS", "old wheel"))
        self.assertEqual(row["host_skill_loading"]["status"], "NOT RUN")
        item = receipt_of(self.receipts, "P2-M-v2-cp3.13.5-conda-plain")
        self.assertNotEqual(item["bundle"]["wheel"], V2["wheel"])
        text = smc.read(os.path.join(DOCS, "RECORDED_HOST_RESULTS.md"))
        self.assertIn("\n### P2-M-v2-cp3.13.5-conda-plain (old wheel)\n", text)

    def test_every_old_lifecycle_receipt_section_carries_the_old_wheel_label_and_the_note(self):
        text = smc.read(os.path.join(DOCS, "RECORDED_HOST_RESULTS.md"))
        old = [item["id"] for item in self.receipts["receipts"] if smc.generation_of_receipt(item) == "old wheel"]
        self.assertGreaterEqual(len(old), 17)
        for receipt_id in old:
            self.assertIn("\n### %s (old wheel)\n" % receipt_id, text)
        # the 19 gate and macOS receipts of section 4 and 5 plus the five Path B receipts of run 1 (section 9)
        self.assertEqual(text.count("\nwheel_generation: old wheel"), len(old) + 5)
        # four gate receipts, the five Path B receipts of run 2 and the three owner-supplied macOS Path B receipts of run 3 (card t_aecb1b3e)
        self.assertEqual(text.count("\nwheel_generation: wheel v2"), 4 + 5 + 3)
        # REL-5: four gate receipts (run 6), six Path B receipts (run 4) and two install-skill receipts of the wheel v3 / README bundle
        self.assertEqual(text.count("\nwheel_generation: wheel v3"), 4 + 6 + 2)

    def test_the_first_run_failures_stay_recorded_in_the_receipt_notes(self):
        item = receipt_of(self.receipts, "P2-L-v5-cp3.14.9-overlay")
        joined = " ".join(item["notes"])
        for fragment in ("comment 600", "FAIL", "GzipContainerTest", "5203", "failures 1", "t_e256fd6f"):
            self.assertIn(fragment, joined)
        self.assertIn("63c1719e2e072f92b0eae73d4bcf8a2a9574d1cb59b8aedfa6d5413f7cb19852", joined)
        plain = " ".join(receipt_of(self.receipts, "P2-L-v5-cp3.14.9-plain")["notes"])
        self.assertIn("fd4c5ed101a33d8d35dcb563cd3c19703d62cbf26a5a577ec7327c58dc18fee5", plain)

    def test_the_four_receipts_cite_report_digests_of_the_rerun(self):
        for receipt_id, digest in (("P2-L-v5-cp3.12.3-plain", "77e1cde1286bcb3f30971ad5aecdb015b6e8b80f93ae7b996666c714491f520a"),
                                   ("P2-L-v5-cp3.12.3-overlay", "3adf4e2494ccd7afe0c193ad20a733b50dfeed957e0fab35b99dc7a77a3b22e5"),
                                   ("P2-L-v5-cp3.14.9-plain", "7644c8f79015cca843a95018147ed17d5bbb74e2592e71d621cdfcf3a27c8719"),
                                   ("P2-L-v5-cp3.14.9-overlay", "7c7746bd923af2be50b8b2352a4eaedebb7831d28415c6c801b5ecd0fe410b2d")):
            self.assertIn(digest, " ".join(receipt_of(self.receipts, receipt_id)["notes"]))


class MutatedV5Test(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.mkdtemp(prefix="wv2-matrix-copy-")
        self.addCleanup(shutil.rmtree, self.scratch, True)
        for name in ("SUPPORT_MATRIX.md", "RECORDED_HOST_RESULTS.md"):
            shutil.copy(os.path.join(DOCS, name), os.path.join(self.scratch, name))
        self.matrix, self.receipts = smc.load_documents(self.scratch)

    def violations(self):
        smc.write_documents(self.scratch, self.matrix, self.receipts)
        return smc.check_documents(self.scratch) + smc.check_receipt_narrative(self.scratch)

    def assertCaught(self, fragment):
        found = self.violations()
        self.assertTrue(any(fragment in line for line in found), "no violation names %r; got %s" % (fragment, found))

    def test_the_unmutated_copy_is_clean(self):
        self.assertEqual(self.violations(), [])

    def test_an_sdist_prefix_that_is_not_a_prefix_of_the_receipt_sdist_is_caught(self):
        row_of(self.matrix, "linux-x86_64-cp3.12.3-overlay")["bundle"]["sdist_sha256_12"] = "000000000000"
        self.assertCaught("bundle.sdist_sha256_12 does not match")

    def test_a_wheel_prefix_of_the_old_wheel_on_a_v5_row_is_caught(self):
        row_of(self.matrix, "linux-x86_64-cp3.14.9-overlay")["bundle"]["wheel_sha256_12"] = OLD[:12]
        self.assertCaught("bundle.wheel_sha256_12 does not match")

    def test_a_v6_row_citing_the_old_wheel_receipt_as_latest_is_caught(self):
        row = row_of(self.matrix, "linux-x86_64-cp3.12.3-overlay")
        row["latest_receipt"] = "P2-L-v4-cp3.12.3-overlay"
        self.assertCaught("wheel_generation 'wheel v3' must be 'old wheel'")

    def test_a_v6_row_citing_the_wheel_v2_receipt_as_latest_is_caught(self):
        row = row_of(self.matrix, "linux-x86_64-cp3.12.3-overlay")
        row["latest_receipt"] = "P2-L-v5-cp3.12.3-overlay"
        self.assertCaught("wheel_generation 'wheel v3' must be 'wheel v2'")

    def test_a_row_without_the_wheel_generation_label_is_caught(self):
        del row_of(self.matrix, "linux-x86_64-cp3.12.3-overlay")["wheel_generation"]
        self.assertCaught("wheel_generation None must be 'wheel v3'")

    def test_a_row_labelled_old_wheel_or_wheel_v2_on_a_v6_receipt_is_caught(self):
        row_of(self.matrix, "linux-x86_64-cp3.12.3-overlay")["wheel_generation"] = "old wheel"
        self.assertCaught("wheel_generation 'old wheel' must be 'wheel v3'")
        row_of(self.matrix, "linux-x86_64-cp3.12.3-overlay")["wheel_generation"] = "wheel v2"
        self.assertCaught("wheel_generation 'wheel v2' must be 'wheel v3'")

    def test_the_macos_row_without_the_old_wheel_label_is_caught(self):
        del row_of(self.matrix, "macos-arm64-cp3.13")["wheel_generation"]
        self.assertCaught("wheel_generation None must be 'old wheel'")

    def test_a_v5_receipt_with_the_old_wheel_hash_is_caught(self):
        receipt_of(self.receipts, "P2-L-v5-cp3.12.3-overlay")["bundle"]["wheel"] = OLD
        self.assertCaught("a wheel v2 receipt carries the wheel hash")

    def test_a_v6_receipt_with_the_wheel_v2_hash_is_caught(self):
        receipt_of(self.receipts, "P2-L-v6-cp3.12.3-overlay")["bundle"]["wheel"] = V2["wheel"]
        self.assertCaught("a wheel v3 receipt carries the wheel hash")

    def test_an_old_receipt_with_the_hash_of_a_later_wheel_is_caught(self):
        receipt_of(self.receipts, "P2-L-v4-cp3.12.3-overlay")["bundle"]["wheel"] = V2["wheel"]
        self.assertCaught("an old wheel receipt carries the hash of a later wheel")
        receipt_of(self.receipts, "P2-L-v4-cp3.12.3-overlay")["bundle"]["wheel"] = V3["wheel"]
        self.assertCaught("an old wheel receipt carries the hash of a later wheel")

    def test_a_pass_taken_from_an_incomplete_v5_run_is_caught(self):
        row = row_of(self.matrix, "linux-x86_64-cp3.12.3-plain")
        row["package_install_lifecycle"]["install"]["status"] = "TESTED-PASS"
        self.assertCaught("expected NOT RUN")

    def test_a_row_that_claims_support_is_caught(self):
        row_of(self.matrix, "linux-x86_64-cp3.14.9-overlay")["support_claim"] = "supported"
        self.assertCaught("support_claim must be the string")

    def test_the_old_receipt_section_heading_without_the_label_is_caught(self):
        path = os.path.join(self.scratch, "RECORDED_HOST_RESULTS.md")
        text = smc.read(path)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text.replace("\n### P2-L-v4-cp3.12.3-overlay (old wheel)\n", "\n### P2-L-v4-cp3.12.3-overlay\n"))
        found = smc.check_receipt_narrative(self.scratch)
        self.assertIn("receipt P2-L-v4-cp3.12.3-overlay: the section heading must carry the label (old wheel)", found)

    def test_the_old_receipt_section_without_the_wheel_generation_note_is_caught(self):
        path = os.path.join(self.scratch, "RECORDED_HOST_RESULTS.md")
        text = smc.read(path)
        marker = "\n### P2-L-v4-cp3.12.3-overlay (old wheel)\n"
        head, tail = text.split(marker)
        tail = tail.replace("\nwheel_generation: old wheel", "\nwheel generation: old", 1)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(head + marker + tail)
        found = smc.check_receipt_narrative(self.scratch)
        self.assertTrue(any("P2-L-v4-cp3.12.3-overlay: the section must carry the line" in line for line in found), found)

    def test_a_v5_receipt_without_a_row_is_caught_when_its_row_is_removed(self):
        self.matrix["rows"] = [row for row in self.matrix["rows"] if row["row_id"] != "linux-x86_64-cp3.14.9-overlay"]
        self.assertCaught("no matrix row for receipt P2-L-v5-cp3.14.9-overlay")

    def test_a_v6_receipt_without_a_row_is_caught_when_its_row_is_removed(self):
        self.matrix["rows"] = [row for row in self.matrix["rows"] if row["row_id"] != "linux-x86_64-cp3.14.9-overlay"]
        self.assertCaught("no matrix row for receipt P2-L-v6-cp3.14.9-overlay")

    def test_a_pass_row_of_a_numbered_wheel_without_its_bundle_is_caught(self):
        receipt_of(self.receipts, "P2-L-v6-cp3.12.3-overlay")["bundle"] = None
        self.assertCaught("must carry the bundle the gate built")

    def test_the_history_must_keep_the_previous_latest_in_order(self):
        row_of(self.matrix, "linux-x86_64-cp3.14.9-overlay")["history"].pop()
        self.assertCaught("history must list the earlier runs")


if __name__ == "__main__":
    unittest.main()
