"""The wheel v2 record in the documents (WV2-13): Path B run 2, install-skill section 10, old wheel kept as labelled history.

Every fact below is typed here independently from the host comments (HOST-A comments 600 and 602, HOST-B comment 604, the BUILD
card), so a copying slip in a document fails a test. The mutation tests edit a copy of the documents. Standard library only.
"""

import os
import re
import shutil
import tempfile
import unittest

from lifecycle import path_b_check as pbc
from lifecycle import skill_receipts_check as src

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
OLD = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
V2 = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
V3 = "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"  # REL-5: the current wheel; V2 is history
V2_ROWS = {
    "pathb-linux-x86_64-cp3.14.9-pip-wv2": ("PB-L-v2-pip-cp3.14.9", "pip 26.2.2", "0edc689dcc29aa9cd19c612108004a909ecda951c1e1c7f52ab9f12cb3e4a983", "3.14.9"),
    "pathb-linux-x86_64-cp3.12.3-pip-wv2": ("PB-L-v2-pip-cp3.12.3", "pip 24.0", "ae03ff20e3ed4dc513ee66ebc2cfaf1961107ce8d7111332d61025f98f71a6b7", "3.12.3"),
    "pathb-linux-x86_64-cp3.14.9-uv-wv2": ("PB-L-v2-uv-cp3.14.9", "uv 0.13.5 (x86_64-unknown-linux-gnu)", "6dacc3821f6784663a0442098378b33c4863e92c17d1103aee6ad3c6f1cc4359", "3.14.9"),
    "pathb-linux-x86_64-cp3.12.3-uv-wv2": ("PB-L-v2-uv-cp3.12.3", "uv 0.13.5 (x86_64-unknown-linux-gnu)", "1ac5d10087c80762612d63dc688d6b23300a0f444ae19aa4fd53e15e18d7c2bf", "3.12.3"),
}
HARNESS_A = {"H-cp3.12.3": ("3.12.3", "4b6a108ffad86a96745a76ba883e8cb8191de3eb126a7a1b23eeec6e21eff1a9"),
             "H-cp3.14.9": ("3.14.9", "235074666699279e76539b15305f06f5723860396bdea65acb254db54903746a")}


def text_of(name):
    return pbc.read(os.path.join(DOCS, name))


class PathBRunTwoTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = pbc.load_documents(DOCS)
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}
        self.rows = {row["row_id"]: row for row in self.matrix["rows"]}

    def test_the_real_documents_pass_the_path_b_checker_and_the_skill_checker(self):
        self.assertEqual(pbc.check_documents(DOCS) + pbc.check_receipt_narrative(DOCS), [])
        self.assertEqual(src.check_documents(DOCS) + src.check_receipt_narrative(DOCS), [])

    def test_the_run_two_header_is_the_one_host_b_posted(self):
        run = next(item for item in self.receipts["runs"] if item["run"] == 2)
        self.assertEqual(run["wheel"], {"name": "hermes_second_brain-0.1.0-py3-none-any.whl", "sha256": V2})
        self.assertEqual(run["source"], {"card": "t_ade3d1c2", "comment": 604})
        self.assertEqual((run["network_enforcement"], run["host"]["arch"]), ("not enforced", "x86_64"))
        self.assertEqual(run["host"]["os_version"], "6.8.0-147-generic")
        self.assertIsNone(run["script"]["sha256"])

    def test_the_four_installs_pass_with_the_harness_digests_of_the_host_comment(self):
        for row_id, (receipt_id, version, digest, cpython) in V2_ROWS.items():
            with self.subTest(receipt=receipt_id):
                item = self.by_id[receipt_id]
                self.assertEqual((item["run"], item["tool_version"], item["cpython"]), (2, version, cpython))
                self.assertEqual(item["wheel"]["sha256"], V2)
                self.assertEqual(item["harness"]["report_sha256"], digest)
                self.assertEqual((item["harness"]["verdict"], item["harness"]["scenarios_passed"], item["harness"]["scenarios_total"]), ("PASS", 10, 10))
                self.assertEqual(item["checks"]["install_skill"], "pass")
                self.assertEqual(item["checks"]["skill_manual_copy"], "not_run")
                for name in ("install", "version", "doctor", "uninstall"):
                    self.assertEqual(item["checks"][name], "pass")
                self.assertEqual(self.rows[row_id]["latest_receipt"], receipt_id)
                self.assertEqual(self.rows[row_id]["wheel_generation"], "wheel v2")

    def test_pip_has_the_hash_pinned_pass_and_uv_has_none_and_does_not_borrow_it(self):
        for receipt_id in ("PB-L-v2-pip-cp3.14.9", "PB-L-v2-pip-cp3.12.3"):
            self.assertEqual(self.by_id[receipt_id]["checks"]["hash_pinned_install"], "pass")
            self.assertIn("pass (rc 1", self.by_id[receipt_id]["observed"]["wrong_hash_refusal"])
        self.assertIn("THESE PACKAGES DO NOT MATCH THE HASHES", self.by_id["PB-L-v2-pip-cp3.14.9"]["observed"]["wrong_hash_refusal"])
        self.assertIn("pip show rc 1", self.by_id["PB-L-v2-pip-cp3.12.3"]["observed"]["wrong_hash_refusal"])
        for receipt_id in ("PB-L-v2-uv-cp3.14.9", "PB-L-v2-uv-cp3.12.3"):
            self.assertEqual(self.by_id[receipt_id]["checks"]["hash_pinned_install"], "not_run")
            self.assertIn("NOT RUN", self.by_id[receipt_id]["observed"]["wrong_hash_refusal"])
        row = self.rows["pathb-linux-x86_64-cp3.14.9-uv-wv2"]
        self.assertEqual(row["checks"]["hash_pinned_install"]["status"], "NOT RUN")
        self.assertIn("uv hash_pinned_install is NOT RUN", row["not_run_reason"])

    def test_pipx_stays_not_run_with_the_probe_facts(self):
        item = self.by_id["PB-L-v2-pipx-notrun"]
        self.assertEqual(item["kind"], "path-b-not-run")
        self.assertEqual(set(item["checks"].values()), {"not_run"})
        for fragment in ("rc 1", "No module named pipx", "pipx absent", "Nothing installed, no network"):
            self.assertIn(fragment, item["not_run_reason"])
        self.assertNotIn("PB-L-v2-pipx-cp3.14.9", self.by_id)

    def test_no_row_claims_support_or_host_skill_loading_and_only_the_owner_supplied_rows_are_macos(self):
        # card t_aecb1b3e: the three owner-supplied macOS rows of run 3 are the only rows that are not Linux (pinned by test_path_b_macos_record.py)
        for row in self.matrix["rows"]:
            self.assertEqual(row["support_claim"], "none")
            self.assertEqual(row["host_skill_loading"]["status"], "NOT RUN")
            if row["os"] == "macOS":
                self.assertEqual(self.by_id[row["latest_receipt"]]["origin"], "owner-supplied")
            else:
                self.assertEqual(row["os"], "Linux")
        self.assertEqual(len([row for row in self.matrix["rows"] if row["os"] == "macOS"]), 3)

    def test_the_path_b_tables_split_current_rows_from_the_old_wheel_history(self):
        text = text_of("SUPPORT_MATRIX.md")
        current = text[text.index(pbc.TABLE_BEGIN):text.index(pbc.TABLE_END)]
        history_v2 = text[text.index(pbc.HISTORY_V2_TABLE_BEGIN):text.index(pbc.HISTORY_V2_TABLE_END)]
        history = text[text.index(pbc.HISTORY_TABLE_BEGIN):text.index(pbc.HISTORY_TABLE_END)]
        # REL-5: the current table holds the six Linux rows of the wheel v3; the five Linux rows (run 2) and the three owner-supplied macOS
        # rows (run 3) of the wheel v2 moved to their own history table
        self.assertEqual(current.count("-wv3"), 6)
        self.assertNotIn("-wv2", current)
        self.assertEqual(history_v2.count("-wv2"), 5 + 3)
        self.assertIn("Install skill", current)
        self.assertIn("Install skill", history_v2)
        self.assertNotIn("-wv2", history)
        self.assertNotIn("Install skill", history)
        self.assertEqual(history.count("PB-L-v1-"), 5)
        self.assertIn("### 9.6 Path B rows of the old wheel (history)", text)
        self.assertIn("labelled **old wheel**", text)

    def test_every_old_path_b_receipt_section_has_the_old_wheel_label_and_is_otherwise_unchanged(self):
        text = text_of("RECORDED_HOST_RESULTS.md")
        for item in self.receipts["receipts"]:
            if item["run"] == 1:
                self.assertIn("\n### %s (old wheel)\n" % item["id"], text)
                self.assertNotIn("\n### %s\n" % item["id"], text)
        self.assertIn("form that worked: plain absolute local path + --hash=sha256:<full hex> in a requirements file", text)

    def test_twine_is_not_run_and_the_sdist_rebuild_is_recorded_as_observed(self):
        text = " ".join(text_of("RECORDED_HOST_RESULTS.md").split())
        for fragment in ("TWINE-PROBE: NOT RUN", "No module named twine", "No `twine check` result exists",
                         "check-sdist-rebuild: IDENTICAL: the wheel rebuilt offline from the sdist is byte-for-byte the bundle wheel (sha256 97b29bff6eb2)",
                         "Differences: none", "6cfcfe743e9f387e...afc5bf", "b9a52e55046ffdb7...a856f514", "not a defect claim"):
            self.assertIn(fragment, text)

    def test_the_wheel_provenance_is_stated_in_both_documents(self):
        for name in ("RECORDED_HOST_RESULTS.md", "SUPPORT_MATRIX.md"):
            text = " ".join(text_of(name).split())
            for fragment in ("sandbox CPython 3.11.18 toolchain", "setuptools 79.0.1", V2, "private-blocked", "not signed", "not published"):
                with self.subTest(document=name, fragment=fragment):
                    self.assertIn(fragment, text)

    def test_the_macos_kit_was_run_by_the_owner_and_is_never_described_as_run_or_verified_by_an_agent(self):
        # Since 2026-12-05 (card t_aecb1b3e) the staged kit has an owner-supplied result: "exists only as a staged kit" must be gone.
        for name in ("RECORDED_HOST_RESULTS.md", "SUPPORT_MATRIX.md"):
            text = " ".join(text_of(name).split())
            self.assertNotIn("exists only as a staged kit", text)
            self.assertNotIn("has not been run and no macOS result is recorded", text)
            self.assertIn("The owner ran the staged macOS Path B kit" if name == "SUPPORT_MATRIX.md" else "the staged macOS Path B kit for the wheel v2", text)
            self.assertNotRegex(text, r"macOS Path B kit[^.]*\b(passed|PASS|verified on macOS)")
            self.assertNotRegex(text, r"(?i)\b(an|the) agent (ran|reproduced|verified)[^.]*macOS")


class PathBWordingPinTest(unittest.TestCase):
    """The JSON of PB-L-v2-* says what comment 604 says for that row, no more (review round 1).

    Comment 604 gives the full detail for PB-L-v2-pip-cp3.14.9 only; the other rows state less. The strings below are the wording
    of the comment for those rows, typed here independently of the document.
    """

    def setUp(self):
        _, receipts = pbc.load_documents(DOCS)
        self.by_id = {item["id"]: item for item in receipts["receipts"]}

    def test_only_the_pip_cp3_14_9_row_states_a_cli_version_and_the_s09_note(self):
        full = self.by_id["PB-L-v2-pip-cp3.14.9"]["harness"]
        self.assertEqual(full["cli_version"], "second-brain 0.1.0")
        self.assertIn("S09 ran, not root", full["scenario_note"])
        for receipt_id in ("PB-L-v2-pip-cp3.12.3", "PB-L-v2-uv-cp3.14.9", "PB-L-v2-uv-cp3.12.3"):
            with self.subTest(receipt=receipt_id):
                harness = self.by_id[receipt_id]["harness"]
                self.assertIsNone(harness["cli_version"])
                self.assertNotIn("S09", harness["scenario_note"])
                self.assertTrue(harness["scenario_note"].startswith("S01-S10 all pass; "))

    def test_pip_cp3_12_3_observed_is_the_wording_of_the_comment(self):
        observed = self.by_id["PB-L-v2-pip-cp3.12.3"]["observed"]
        self.assertEqual(observed["install"], "pass (rc 0)")
        self.assertEqual(observed["version"], "pass (second-brain 0.1.0)")
        self.assertEqual(observed["doctor"], "pass (rc 0, ok=true, configured=false)")
        self.assertEqual(observed["hash_pinned_install"], "pass (rc 0, version rc 0)")
        self.assertEqual(observed["uninstall"], "pass (rc 0; pip show rc 1; entry point gone)")

    def test_uv_cp3_12_3_observed_is_the_wording_of_the_comment(self):
        observed = self.by_id["PB-L-v2-uv-cp3.12.3"]["observed"]
        self.assertEqual(observed["install"], "pass (rc 0, Installed 1 executable)")
        self.assertEqual(observed["version"], "pass")
        self.assertEqual(observed["doctor"], "pass (ok=true, configured=false)")
        self.assertEqual(observed["uninstall"], "pass (No tools installed)")
        self.assertNotIn("uv tool env python", observed["metadata"])
        self.assertNotIn("accepted", observed["uv_note"])

    def test_uv_cp3_14_9_observed_keeps_the_detail_the_comment_gives_for_that_row(self):
        observed = self.by_id["PB-L-v2-uv-cp3.14.9"]["observed"]
        self.assertIn("Installed 1 executable: second-brain", observed["install"])
        self.assertIn("UV_PYTHON_DOWNLOADS=never", observed["install"])
        self.assertIn("No tools installed", observed["uninstall"])

    def test_section_two_maps_run_five_path_b_run_two_and_the_install_skill_ids_to_their_comments(self):
        text = " ".join(text_of("RECORDED_HOST_RESULTS.md").split())
        head = text[text.index("**Receipt ids.**"):text.index("**Counts.**")]
        for fragment in ("P2-L-v5-cp<version>-<toolchain>", "PB-L-v2-", "H-cp3.12.3", "H-cp3.14.9", "t_81731bd7", "600", "602", "603",
                         "t_ade3d1c2", "604", "operator's folder"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, head)


class SkillSectionTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = src.load_documents(DOCS)

    def test_the_two_harness_reports_are_recorded_with_their_digests(self):
        # REL-5: the two receipts of the wheel v3 (H-v3-*) follow the two of the wheel v2
        self.assertEqual([item["id"] for item in self.receipts["receipts"]], list(HARNESS_A) + ["H-v3-cp3.12.3", "H-v3-cp3.14.9"])
        for item in self.receipts["receipts"][:2]:
            cpython, digest = HARNESS_A[item["id"]]
            self.assertEqual((item["cpython"], item["harness"]["report_sha256"], item["harness"]["verdict"], item["harness"]["exit_code"]), (cpython, digest, "PASS", 0))
            self.assertEqual(item["source"], {"card": "t_81731bd7", "comment": 600, "label": item["source"]["label"]})
            self.assertEqual(sorted(item["harness"]["scenarios"]), sorted(src.SCENARIOS))
            self.assertEqual(set(item["harness"]["scenarios"].values()), {"pass"})
        self.assertEqual(self.receipts["receipts"][0]["harness"]["cli_version"], "second-brain 0.1.0")
        self.assertIsNone(self.receipts["receipts"][1]["harness"]["cli_version"])
        self.assertIn("first run of the installer zipapp second-brain-installer.pyz outside the gate on CPython 3.12.3", self.receipts["receipts"][0]["observed"]["first_run"])

    def test_the_rows_are_interpreter_by_path_with_host_skill_loading_not_run_and_no_support_claim(self):
        self.assertEqual([row["row_id"] for row in self.matrix["rows"]], ["skill-linux-x86_64-cp3.12.3-pathA", "skill-linux-x86_64-cp3.14.9-pathA",
                                                                           "skill-linux-x86_64-cp3.12.3-pathA-wv3", "skill-linux-x86_64-cp3.14.9-pathA-wv3"])
        for row in self.matrix["rows"]:
            self.assertEqual((row["status"], row["scenarios_passed"], row["scenarios_total"], row["support_claim"]), ("TESTED-PASS", 15, 15, "none"))
            self.assertEqual(row["host_skill_loading"]["status"], "NOT RUN")

    def test_the_section_says_installation_only_and_not_host_loading(self):
        for name in ("RECORDED_HOST_RESULTS.md", "SUPPORT_MATRIX.md"):
            text = " ".join(text_of(name).split())
            self.assertIn("Installing a skill file proves installation only", text)
            self.assertIn("`host_skill_loading` ", text)
            self.assertIn("## 10. Install-skill receipts (wheel v3 current, wheel v2 history)", text)


class OldHashAsHistoryTest(unittest.TestCase):
    def test_the_old_hash_stays_only_in_the_known_documents(self):
        holders = sorted(name for name in os.listdir(DOCS) if name.endswith(".md") and OLD[:16] in text_of(name))
        self.assertEqual(holders, ["HOST_EVIDENCE_RUNBOOK_P2.md", "INSTALL.md", "RECORDED_HOST_RESULTS.md", "SUPPORT_MATRIX.md", "WHEEL_V2_CONTRACT.md"])

    def test_in_the_matrix_and_install_every_line_with_the_old_hash_says_old_wheel(self):
        for name in ("SUPPORT_MATRIX.md", "INSTALL.md"):
            for number, line in enumerate(text_of(name).splitlines(), 1):
                if OLD[:12] in line:
                    with self.subTest(document=name, line=number):
                        self.assertIn("old wheel", line.lower())

    def test_the_matrix_rows_carry_no_old_wheel_prefix_as_a_current_bundle_hash(self):
        text = text_of("SUPPORT_MATRIX.md")
        self.assertNotIn('"wheel_sha256_12": "e8c35b173347"', text)

    def test_the_new_hash_is_the_current_wheel_in_the_install_and_matrix_documents_and_the_wheel_v2_hash_is_history(self):
        for name in ("INSTALL.md", "SUPPORT_MATRIX.md", "RECORDED_HOST_RESULTS.md"):
            self.assertIn(V3, text_of(name))
            self.assertIn(V2, text_of(name))  # kept as history
        for name in ("INSTALL.md", "SUPPORT_MATRIX.md"):
            self.assertIn("The current wheel is the wheel v3 / README bundle (wheel sha256 %s" % V3, " ".join(text_of(name).split()))

    def test_the_p2_runbook_is_kept_as_v4_history_and_points_to_the_wheel_v2_runbook(self):
        head = " ".join(text_of("HOST_EVIDENCE_RUNBOOK_P2.md").split()[:80])
        self.assertIn("This is the v4 runbook of the old wheel and is kept as history.", head)
        self.assertIn("The v5 runs on the wheel v2 follow [HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md](HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md)", head)

    def test_the_path_b_checker_holds_the_mapping_not_a_single_current_hash(self):
        self.assertEqual(pbc.PB1_WHEEL_SHA256, {OLD: "old wheel", V2: "wheel v2", V3: "wheel v3"})

    def test_release_blockers_is_not_edited_by_the_record_card(self):
        # WV2-14 (the DOCS card) is the card that edits RELEASE_BLOCKERS.md: PB-L-v2 appears there only in the row B9 (test_wv2_docs.py).
        text = text_of("RELEASE_BLOCKERS.md")
        rows = [line for line in text.splitlines() if "PB-L-v2" in line]

        self.assertEqual([line.split("|")[1].strip() for line in rows], ["B9"])


class MutatedCopyTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.mkdtemp(prefix="wv2-record-copy-")
        self.addCleanup(shutil.rmtree, self.scratch, True)
        for name in (pbc.MATRIX_DOC, pbc.RECEIPTS_DOC):
            shutil.copy(os.path.join(DOCS, name), os.path.join(self.scratch, name))

    def edit(self, name, old, new):
        path = os.path.join(self.scratch, name)
        text = pbc.read(path)
        self.assertEqual(text.count(old), 1, old)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text.replace(old, new))

    def mutate(self, function):
        matrix, receipts = pbc.load_documents(self.scratch)
        function(matrix, receipts)
        pbc.write_documents(self.scratch, matrix, receipts)
        return pbc.check_documents(self.scratch) + pbc.check_receipt_narrative(self.scratch)

    def assertCaught(self, found, fragment):
        self.assertTrue(any(fragment in line for line in found), "no violation names %r in %r" % (fragment, found))

    def test_the_copy_is_clean(self):
        self.assertEqual(pbc.check_documents(self.scratch) + pbc.check_receipt_narrative(self.scratch), [])

    def test_an_install_skill_pass_without_the_report_digest_in_the_real_documents_is_caught(self):
        found = self.mutate(lambda m, r: r["receipts"][5]["harness"].pop("report_sha256"))
        self.assertCaught(found, "install_skill")

    def test_an_old_receipt_claiming_install_skill_in_the_real_documents_is_caught(self):
        found = self.mutate(lambda m, r: r["receipts"][0]["checks"].update(install_skill="pass"))
        self.assertCaught(found, "old wheel receipt must not have the check install_skill")

    def test_a_wheel_hash_outside_the_mapping_in_the_real_documents_is_caught(self):
        found = self.mutate(lambda m, r: r["receipts"][6]["wheel"].update(sha256="a" * 64))
        self.assertCaught(found, "known wheel mapping")

    def test_a_wheel_v2_row_citing_an_old_wheel_receipt_in_the_real_documents_is_caught(self):
        def mutate(matrix, receipts):
            row = next(item for item in matrix["rows"] if item["row_id"] == "pathb-linux-x86_64-cp3.14.9-pip-wv2")
            row["latest_receipt"] = "PB-L-v1-pip-cp3.14.9"
        self.assertCaught(self.mutate(mutate), "wheel_generation 'wheel v2' differs from the wheel of its latest receipt PB-L-v1-pip-cp3.14.9")

    def test_an_install_skill_pass_from_an_incomplete_harness_in_the_real_documents_is_caught(self):
        found = self.mutate(lambda m, r: r["receipts"][7]["harness"].update(verdict="INCOMPLETE"))
        self.assertCaught(found, "INCOMPLETE")

    def test_a_row_that_claims_support_in_the_real_documents_is_caught(self):
        found = self.mutate(lambda m, r: m["rows"][6].update(support_claim="supported"))
        self.assertCaught(found, "support_claim must be the string")

    def test_an_old_receipt_heading_without_the_label_is_caught(self):
        self.edit(pbc.RECEIPTS_DOC, "\n### PB-L-v1-uv-cp3.12.3 (old wheel)\n", "\n### PB-L-v1-uv-cp3.12.3\n")
        self.assertCaught(pbc.check_receipt_narrative(self.scratch), "the section heading must carry the label (old wheel)")

    def test_an_old_receipt_section_without_the_wheel_generation_line_is_caught(self):
        path = os.path.join(self.scratch, pbc.RECEIPTS_DOC)
        text = pbc.read(path)
        marker = "\n### PB-L-v1-uv-cp3.12.3 (old wheel)\n"
        head, tail = text.split(marker)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(head + marker + tail.replace("\nwheel_generation: old wheel", "\nwheel generation: old", 1))
        self.assertCaught(pbc.check_receipt_narrative(self.scratch), "receipt PB-L-v1-uv-cp3.12.3: the section must carry the line `wheel_generation: old wheel`")

    def test_a_wheel_v2_receipt_section_without_the_wheel_generation_line_is_caught(self):
        path = os.path.join(self.scratch, pbc.RECEIPTS_DOC)
        text = pbc.read(path)
        marker = "\n### PB-L-v2-uv-cp3.12.3\n"
        head, tail = text.split(marker)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(head + marker + tail.replace("\nwheel_generation: wheel v2", "\nwheel generation: v2", 1))
        self.assertCaught(pbc.check_receipt_narrative(self.scratch), "the section must carry the line `wheel_generation: wheel v2`")

    def test_a_missing_history_table_marker_is_caught(self):
        self.edit(pbc.MATRIX_DOC, pbc.HISTORY_TABLE_END, "")
        self.assertCaught(pbc.check_documents(self.scratch), "history table markers")

    def test_a_hand_edited_history_table_is_caught(self):
        self.edit(pbc.MATRIX_DOC, "| `PB-L-v1-pip-cp3.14.9` |", "| `PB-L-v1-pip-cp3.12.3` |")
        self.assertCaught(pbc.check_documents(self.scratch), "history table (old wheel)")


if __name__ == "__main__":
    unittest.main()
