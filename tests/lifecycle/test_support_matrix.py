"""The compatibility matrix equals the tested matrix (P2.4c).

`docs/lifecycle/SUPPORT_MATRIX.md` carries a JSON block of rows; `docs/lifecycle/RECORDED_HOST_RESULTS.md` carries the
receipts as received. The checker in `lifecycle.support_matrix_check` compares them. The negative tests mutate a copy of the
two documents in a temporary directory and require the checker to name the exact rule that broke, so a test cannot pass for
an unrelated reason. Standard library only.
"""

import copy
import os
import shutil
import tempfile
import unittest

from lifecycle import support_matrix_check as smc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")

OVERLAY_314 = "linux-x86_64-cp3.14.9-overlay"
PLAIN_314 = "linux-x86_64-cp3.14.9-plain"
OVERLAY_312 = "linux-x86_64-cp3.12.3-overlay"
PLAIN_312 = "linux-x86_64-cp3.12.3-plain"
MACOS_312 = "macos-arm64-cp3.12"
MACOS_313 = "macos-arm64-cp3.13"
MACOS_RUN_1 = "P2-M-v1-cp3.13.5-conda-plain"
MACOS_RUN_2 = "P2-M-v2-cp3.13.5-conda-plain"
ONE_ROW = ("TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 "
           "(owner-supplied run 2; not reproduced by any agent); support_claim none")
LINUX_313 = "linux-x86_64-cp3.13"


def row_of(matrix, row_id):
    return next(row for row in matrix["rows"] if row["row_id"] == row_id)


def receipt_of(receipts, receipt_id):
    return next(item for item in receipts["receipts"] if item["id"] == receipt_id)


class RealDocumentsTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = smc.load_documents(DOCS)

    def test_the_checker_passes_on_the_real_documents(self):
        self.assertEqual(smc.check_documents(DOCS), [])

    def test_both_blocks_use_schema_version_1(self):
        self.assertEqual((self.matrix["schema_version"], self.receipts["schema_version"]), (1, 1))

    def test_every_row_states_support_claim_none(self):
        for row in self.matrix["rows"]:
            with self.subTest(row=row["row_id"]):
                self.assertEqual(row["support_claim"], "none")

    def test_the_targeted_os_and_interpreter_combinations_each_have_a_row(self):
        row_ids = {row["row_id"] for row in self.matrix["rows"]}

        for wanted in (LINUX_313, MACOS_312, MACOS_313, OVERLAY_312, PLAIN_312, OVERLAY_314, PLAIN_314):
            with self.subTest(row=wanted):
                self.assertIn(wanted, row_ids)

    def test_the_macos_runs_are_two_owner_supplied_receipts_run_1_fail_and_run_2_pass(self):
        runs = [item for item in self.receipts["receipts"] if item["os"] == "macOS" and item["kind"] != "not-run"]

        self.assertEqual([item["id"] for item in runs], [MACOS_RUN_1, MACOS_RUN_2])
        run, later = runs
        self.assertEqual((run["kind"], run["verdict"], run["exit_code"], run["run"]), ("lifecycle-gate", "FAIL", 1, 1))
        self.assertEqual(run["operator"], "owner (owner-supplied)")
        self.assertEqual(run["source"]["card"], "t_9a4d728b")
        self.assertEqual({name: state for name, state in run["checks"].items() if state != "pass"}, {"LG-UNIT": "fail"})
        self.assertEqual(len(run["checks"]), 13)
        self.assertEqual(run["unit"], {"tests": 2392, "skips": 35, "failures": 4, "errors": 0})
        self.assertEqual((run["cpython"], run["pip"], run["sqlite"], run["arch"]), ("3.13.5", "25.1", "3.50.2", "arm64"))
        self.assertTrue(run["toolchain"].startswith("plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1"))
        notes = " ".join(run["notes"])
        for fragment in ("OWNER-SUPPLIED", "not observed by any agent",
                         "diagnosis by sbarchitect from code and a sandbox reproduction; not observed on macOS", "NOT verified on macOS"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, notes)
        self.assertEqual((later["kind"], later["verdict"], later["exit_code"], later["run"]), ("lifecycle-gate", "PASS", 0, 2))
        self.assertEqual(later["operator"], "owner (owner-supplied)")
        self.assertEqual(later["source"]["card"], "t_2fc9111a")
        self.assertIn("t_3e40ad12", later["source"]["label"])
        self.assertEqual(len(later["checks"]), 13)
        self.assertEqual({state for state in later["checks"].values()}, {"pass"})
        self.assertEqual(later["unit"], {"tests": 2429, "skips": 35, "failures": 0, "errors": 0})
        for key in ("os", "os_version", "arch", "implementation", "cpython", "toolchain", "pip", "sqlite", "fts5", "bundle"):
            with self.subTest(key=key):
                self.assertEqual(later[key], run[key])
        for fragment in ("OWNER-SUPPLIED", "not observed by any agent", "comment 532 of t_3e40ad12", "NOT SHOWN", "UNKNOWN"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, " ".join(later["notes"]))

    def test_run_1_is_recorded_unchanged_as_a_fail_and_run_2_does_not_overwrite_it(self):
        run = receipt_of(self.receipts, MACOS_RUN_1)

        self.assertEqual((run["verdict"], run["exit_code"], run["unit"]), ("FAIL", 1, {"tests": 2392, "skips": 35, "failures": 4, "errors": 0}))
        self.assertEqual(run["checks"]["LG-UNIT"], "fail")
        self.assertEqual(run["source"]["card"], "t_9a4d728b")
        self.assertEqual(run["date_utc"], "2026-11-26")
        self.assertEqual(receipt_of(self.receipts, MACOS_RUN_2)["date_utc"], "2026-11-28")

    def test_exactly_one_macos_row_has_a_tested_pass_cell_and_it_is_the_conda_3_13_5_row(self):
        run = receipt_of(self.receipts, MACOS_RUN_2)
        passing = []
        for row in self.matrix["rows"]:
            if row["os"] != "macOS":
                continue
            statuses = {name: field["status"] for name, field in row["package_install_lifecycle"].items()}
            with self.subTest(row=row["row_id"]):
                self.assertEqual(row["support_claim"], "none")
                self.assertEqual(row["host_skill_loading"]["status"], "NOT RUN")
                self.assertEqual(row["host_skill_loading"]["evidence"], [])
                if "TESTED-PASS" in statuses.values():
                    passing.append(row["row_id"])
                    self.assertEqual(row["row_id"], MACOS_313)
                    self.assertEqual(row["run_verdict"], "PASS")
                    for name, field in row["package_install_lifecycle"].items():
                        self.assertEqual(field["receipt"], MACOS_RUN_2)
                        self.assertEqual(field["status"], smc._expected_status(run, field["check"]))
                        self.assertEqual(field["status"], "TESTED-PASS")
                else:
                    self.assertEqual((row["row_id"], row["latest_receipt"], row["run_verdict"]), (MACOS_312, "P2-M-NOTRUN", "NOT RUN"))
                    self.assertEqual(set(statuses.values()), {"NOT RUN"})
                    self.assertTrue(row["not_run_reason"].strip())
        self.assertEqual(passing, [MACOS_313])

    def test_the_macos_cp313_row_cites_run_2_keeps_run_1_as_history_and_says_what_stays_not_run(self):
        row = row_of(self.matrix, MACOS_313)

        self.assertEqual((row["latest_receipt"], row["run_verdict"]), (MACOS_RUN_2, "PASS"))
        self.assertEqual(row["history"], [{"receipt": MACOS_RUN_1, "verdict": "FAIL"}])
        self.assertEqual(row["evidence"], [MACOS_RUN_2, MACOS_RUN_1])
        self.assertEqual(row["toolchain"], "plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1")
        self.assertEqual(row["support_claim"], "none")
        self.assertEqual(row["host_skill_loading"], {"status": "NOT RUN", "evidence": [], "scope": "no P1 receipt B for this row"})
        self.assertEqual(row["bundle"], {"wheel_sha256_12": "aad660ef15c6", "pyz_sha256_12": "e45041fe14a7", "sums_sha256_12": "7f03cc3d0697"})
        reason = row["not_run_reason"]
        self.assertIn(ONE_ROW, reason)
        for fragment in ("host skill loading", "python.org and Homebrew CPython 3.12, 3.13 and 3.14", "`shasum -a 256 -c SHA256SUMS`",
                         "5 real read-only-mount tests", "power loss", "Run 1 (verdict FAIL"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, reason)
        self.assertEqual(row_of(self.matrix, MACOS_312)["latest_receipt"], "P2-M-NOTRUN")

    def test_a_tested_pass_field_comes_from_a_pass_run_of_the_same_row(self):
        for row in self.matrix["rows"]:
            for name, field in row["package_install_lifecycle"].items():
                if field["status"] != "TESTED-PASS":
                    continue
                receipt = receipt_of(self.receipts, field["receipt"])
                with self.subTest(row=row["row_id"], field=name):
                    self.assertEqual(receipt["verdict"], "PASS")
                    self.assertEqual(receipt["checks"][field["check"]], "pass")
                    for key in ("os", "arch", "cpython", "toolchain"):
                        self.assertEqual(receipt[key], row[key])

    def test_host_skill_loading_evidence_is_only_the_p1_handshake_receipt(self):
        for row in self.matrix["rows"]:
            loading = row["host_skill_loading"]
            with self.subTest(row=row["row_id"]):
                self.assertIn(loading["status"], ("P1-B-PASS", "NOT RUN"))
                if loading["status"] == "P1-B-PASS":
                    self.assertEqual([receipt_of(self.receipts, item)["kind"] for item in loading["evidence"]], ["host-handshake"])

    def test_the_human_table_equals_the_rendering_of_the_json_block(self):
        text = smc.read(os.path.join(DOCS, "SUPPORT_MATRIX.md"))

        self.assertIn(smc.render_table(self.matrix), text)

    def test_the_document_has_exactly_one_matrix_block_and_one_receipt_block(self):
        # Section 3 keeps its one block. Section 9 holds the one separate Path B block, which has its own checker (path_b_check).
        for name, p2_heading, path_b_heading in (("SUPPORT_MATRIX.md", smc.MATRIX_HEADING, "## 9. Machine-readable Path B rows"),
                                                 ("RECORDED_HOST_RESULTS.md", smc.RECEIPTS_HEADING, "## 9. Machine-readable Path B receipts")):
            text = smc.read(os.path.join(DOCS, name))
            self.assertEqual(text.count("```json"), 3)
            for heading in (p2_heading, path_b_heading):
                with self.subTest(document=name, heading=heading):
                    smc._json_block(text, heading)


class MutatedCopyTest(unittest.TestCase):
    """Each mutation is written into a temporary copy of the documents, with the table re-rendered, and must be caught."""

    def setUp(self):
        self.scratch = tempfile.mkdtemp(prefix="matrix-copy-")
        self.addCleanup(shutil.rmtree, self.scratch, True)
        for name in ("SUPPORT_MATRIX.md", "RECORDED_HOST_RESULTS.md"):
            shutil.copy(os.path.join(DOCS, name), os.path.join(self.scratch, name))
        self.matrix, self.receipts = smc.load_documents(self.scratch)

    def violations(self):
        smc.write_documents(self.scratch, self.matrix, self.receipts)
        return smc.check_documents(self.scratch)

    def assertCaught(self, fragment, row_id=None):
        found = self.violations()
        self.assertTrue(found, "the checker accepted a mutated copy")
        matching = [line for line in found if fragment in line and (row_id is None or line.startswith(row_id))]
        self.assertTrue(matching, "no violation names %r (row %s); got: %s" % (fragment, row_id, found))

    def test_the_unmutated_copy_is_accepted(self):
        self.assertEqual(self.violations(), [])

    def test_a_pass_without_a_receipt_is_caught(self):
        row_of(self.matrix, PLAIN_312)["package_install_lifecycle"]["install"].update(status="TESTED-PASS", receipt=None)

        self.assertCaught("TESTED-PASS without a receipt", PLAIN_312)

    def test_a_nonexistent_receipt_id_is_caught(self):
        row_of(self.matrix, OVERLAY_314)["package_install_lifecycle"]["upgrade"]["receipt"] = "P2-L-v9-does-not-exist"

        self.assertCaught("unknown receipt", OVERLAY_314)

    def test_a_nonexistent_evidence_id_is_caught(self):
        row_of(self.matrix, OVERLAY_314)["evidence"].append("P2-L-v9-does-not-exist")

        self.assertCaught("unknown receipt", OVERLAY_314)

    def test_a_row_that_claims_support_is_caught(self):
        row_of(self.matrix, OVERLAY_314)["support_claim"] = "linux-x86_64"

        self.assertCaught("support_claim", OVERLAY_314)

    def test_a_row_without_the_support_claim_key_is_caught(self):
        del row_of(self.matrix, OVERLAY_314)["support_claim"]

        self.assertCaught("support_claim", OVERLAY_314)

    def test_skill_loading_pass_on_a_row_the_p1_receipt_does_not_cover_is_caught(self):
        p1 = next(item["id"] for item in self.receipts["receipts"] if item["kind"] == "host-handshake")
        row_of(self.matrix, OVERLAY_312)["host_skill_loading"] = {"status": "P1-B-PASS", "evidence": [p1], "scope": "copied"}

        self.assertCaught("host_skill_loading", OVERLAY_312)

    def test_skill_loading_pass_on_a_macos_row_is_caught(self):
        p1 = next(item["id"] for item in self.receipts["receipts"] if item["kind"] == "host-handshake")
        row_of(self.matrix, MACOS_312)["host_skill_loading"] = {"status": "P1-B-PASS", "evidence": [p1], "scope": "copied"}

        self.assertCaught("host_skill_loading", MACOS_312)

    def test_skill_loading_pass_without_any_evidence_is_caught(self):
        row_of(self.matrix, OVERLAY_314)["host_skill_loading"]["evidence"] = []

        self.assertCaught("host_skill_loading", OVERLAY_314)

    def test_a_pass_taken_from_an_incomplete_run_is_caught(self):
        incomplete = row_of(self.matrix, PLAIN_314)["latest_receipt"]
        self.assertEqual(receipt_of(self.receipts, incomplete)["verdict"], "INCOMPLETE")
        row_of(self.matrix, PLAIN_314)["package_install_lifecycle"]["install"].update(status="TESTED-PASS", receipt=incomplete)

        self.assertCaught("INCOMPLETE", PLAIN_314)

    def test_a_pass_check_inside_an_incomplete_run_cannot_be_tested_pass(self):
        # The check itself says pass; only the run verdict (INCOMPLETE) forbids TESTED-PASS (amendment v2 item 5).
        incomplete = row_of(self.matrix, PLAIN_314)["latest_receipt"]
        receipt_of(self.receipts, incomplete)["checks"]["LG-FRESH"] = "pass"
        row_of(self.matrix, PLAIN_314)["package_install_lifecycle"]["install"].update(status="TESTED-PASS", receipt=incomplete)

        self.assertCaught("run verdict INCOMPLETE; expected NOT RUN", PLAIN_314)

    def test_a_field_citing_an_earlier_pass_receipt_of_the_same_row_is_caught(self):
        # v2 is a PASS run of exactly this row; it is still not the row's latest run (v4), so an earlier PASS cannot stand in.
        row = row_of(self.matrix, OVERLAY_314)
        earlier = receipt_of(self.receipts, "P2-L-v2-cp3.14.9-overlay")
        self.assertEqual((earlier["verdict"], earlier["checks"]["LG-UPGRADE"]), ("PASS", "pass"))
        self.assertNotEqual(row["latest_receipt"], earlier["id"])
        row["package_install_lifecycle"]["upgrade"]["receipt"] = earlier["id"]

        self.assertCaught("is not the row's latest receipt", OVERLAY_314)
        self.assertEqual(len(self.violations()), 1)

    def test_a_tested_pass_on_a_macos_row_is_caught(self):
        overlay = row_of(self.matrix, OVERLAY_314)["latest_receipt"]
        row_of(self.matrix, MACOS_312)["package_install_lifecycle"]["install"].update(status="TESTED-PASS", receipt=overlay)

        self.assertCaught("does not describe this row", MACOS_312)

    def test_a_pass_copied_from_another_interpreter_is_caught(self):
        donor = copy.deepcopy(row_of(self.matrix, OVERLAY_314))
        donor.update(row_id="linux-x86_64-cp3.13.1-overlay", cpython="3.13.1")
        self.matrix["rows"].append(donor)

        self.assertCaught("does not describe this row", "linux-x86_64-cp3.13.1-overlay")

    def test_a_row_for_an_os_without_receipt_or_not_run_marker_is_caught(self):
        donor = copy.deepcopy(row_of(self.matrix, OVERLAY_314))
        donor.update(row_id="linux-aarch64-cp3.14.9-overlay", arch="aarch64")
        self.matrix["rows"].append(donor)

        self.assertCaught("does not describe this row", "linux-aarch64-cp3.14.9-overlay")

    def test_citing_an_older_receipt_instead_of_the_latest_run_is_caught(self):
        row = row_of(self.matrix, OVERLAY_314)
        older = next(item["receipt"] for item in row["history"] if item["verdict"] == "FAIL")
        row["latest_receipt"] = older

        self.assertCaught("latest", OVERLAY_314)

    def test_a_receipt_without_a_matrix_row_is_caught(self):
        self.matrix["rows"] = [row for row in self.matrix["rows"] if row["row_id"] != OVERLAY_312]

        self.assertCaught("no matrix row")

    def test_a_sandbox_receipt_as_row_evidence_is_caught(self):
        sandbox = next(item["id"] for item in self.receipts["receipts"] if item["kind"] == "sandbox")
        row_of(self.matrix, OVERLAY_314)["evidence"].append(sandbox)

        self.assertCaught("sandbox", OVERLAY_314)

    def test_flipping_the_receipt_verdict_to_fail_breaks_the_tested_pass_rows(self):
        receipt_of(self.receipts, row_of(self.matrix, OVERLAY_314)["latest_receipt"])["verdict"] = "FAIL"

        self.assertCaught("verdict", OVERLAY_314)

    def test_a_check_that_failed_cannot_be_tested_pass(self):
        receipt = receipt_of(self.receipts, row_of(self.matrix, OVERLAY_314)["latest_receipt"])
        receipt["checks"]["LG-UPGRADE"] = "fail"

        self.assertCaught("LG-UPGRADE", OVERLAY_314)

    def test_a_tested_pass_on_a_macos_run_whose_verdict_is_fail_is_caught(self):
        receipt_of(self.receipts, MACOS_RUN_2)["verdict"] = "FAIL"
        receipt_of(self.receipts, MACOS_RUN_2)["checks"]["LG-UNIT"] = "fail"
        row_of(self.matrix, MACOS_313)["run_verdict"] = "FAIL"

        found = self.violations()
        for name, field in row_of(self.matrix, MACOS_313)["package_install_lifecycle"].items():
            with self.subTest(field=name):
                self.assertTrue([line for line in found if line.startswith(MACOS_313) and "run verdict FAIL; expected NOT RUN" in line and field["check"] in line], found)

    def test_a_second_macos_row_hand_set_to_tested_pass_is_caught(self):
        run = receipt_of(self.receipts, MACOS_RUN_2)["id"]
        row_of(self.matrix, MACOS_312)["package_install_lifecycle"]["install"].update(status="TESTED-PASS", receipt=run)

        self.assertCaught("does not describe this row", MACOS_312)

    def test_a_second_macos_row_hand_set_to_tested_pass_on_its_own_not_run_receipt_is_caught(self):
        row_of(self.matrix, MACOS_312)["package_install_lifecycle"]["install"]["status"] = "TESTED-PASS"

        self.assertCaught("which records no run", MACOS_312)

    def test_the_macos_cp313_history_emptied_or_run_1_listed_as_pass_is_caught(self):
        for wrong in ([], [{"receipt": MACOS_RUN_1, "verdict": "PASS"}]):
            row_of(self.matrix, MACOS_313)["history"] = wrong
            with self.subTest(history=wrong):
                self.assertCaught("history must list the earlier runs", MACOS_313)

    def test_host_skill_loading_pass_on_the_macos_cp313_row_is_caught(self):
        p1 = next(item["id"] for item in self.receipts["receipts"] if item["kind"] == "host-handshake")
        row_of(self.matrix, MACOS_313)["host_skill_loading"] = {"status": "P1-B-PASS", "evidence": [p1], "scope": "copied"}

        self.assertCaught("host_skill_loading", MACOS_313)

    def test_a_support_claim_on_the_macos_cp313_row_is_caught(self):
        for wrong in ("macos-arm64", "supported", None, ""):
            row_of(self.matrix, MACOS_313)["support_claim"] = wrong
            with self.subTest(value=wrong):
                self.assertCaught("support_claim", MACOS_313)

    def test_a_macos_wheel_prefix_that_is_not_a_prefix_of_the_receipt_hash_is_caught(self):
        row_of(self.matrix, MACOS_313)["bundle"]["wheel_sha256_12"] = "000000000000"

        self.assertCaught("bundle.wheel_sha256_12 does not match", MACOS_313)

    def test_a_macos_row_citing_a_receipt_id_that_is_not_in_the_block_is_caught(self):
        row = row_of(self.matrix, MACOS_313)
        row["latest_receipt"] = "P2-M-v9-cp3.13.5-conda-plain"

        self.assertCaught("unknown receipt P2-M-v9-cp3.13.5-conda-plain", MACOS_313)

    def test_a_macos_field_citing_an_id_that_is_not_in_the_block_is_caught(self):
        row_of(self.matrix, MACOS_313)["package_install_lifecycle"]["upgrade"]["receipt"] = "P2-M-v9-cp3.13.5-conda-plain"

        self.assertCaught("unknown receipt P2-M-v9-cp3.13.5-conda-plain", MACOS_313)

    def test_removing_the_not_run_reason_of_either_macos_row_is_caught(self):
        for row_id in (MACOS_312, MACOS_313):
            for emptied in ("", None, "   "):
                row_of(self.matrix, row_id)["not_run_reason"] = emptied
                with self.subTest(row=row_id, value=emptied):
                    self.assertCaught("not_run_reason", row_id)

    def test_flipping_the_macos_run_1_fail_verdict_to_pass_in_the_block_is_caught(self):
        receipt_of(self.receipts, MACOS_RUN_1)["verdict"] = "PASS"

        found = self.violations()
        self.assertTrue([line for line in found if line.startswith("receipt %s: verdict PASS but LG-UNIT is fail" % MACOS_RUN_1)], found)
        self.assertTrue([line for line in found if line.startswith(MACOS_313) and "history must list the earlier runs" in line], found)

    def test_flipping_the_macos_run_2_pass_verdict_to_fail_in_the_block_while_the_matrix_says_pass_is_caught(self):
        receipt_of(self.receipts, MACOS_RUN_2)["verdict"] = "FAIL"

        found = self.violations()
        self.assertTrue([line for line in found if line.startswith(MACOS_313) and "run_verdict PASS differs" in line], found)
        self.assertTrue([line for line in found if line.startswith(MACOS_313) and "expected NOT RUN" in line], found)

    def test_a_macos_check_recorded_fail_cannot_stay_tested_pass(self):
        receipt_of(self.receipts, MACOS_RUN_2)["checks"]["LG-UPGRADE"] = "fail"

        self.assertCaught("expected TESTED-FAIL", MACOS_313)

    def test_a_macos_check_recorded_not_run_cannot_stay_tested_pass(self):
        receipt_of(self.receipts, MACOS_RUN_2)["checks"]["LG-UPGRADE"] = "not_run"

        self.assertCaught("expected NOT RUN", MACOS_313)

    def test_the_macos_runs_cannot_be_recorded_without_their_matrix_row(self):
        self.matrix["rows"] = [row for row in self.matrix["rows"] if row["row_id"] != MACOS_313]

        self.assertCaught("no matrix row for receipt %s" % MACOS_RUN_1)
        self.assertCaught("no matrix row for receipt %s" % MACOS_RUN_2)

    def test_a_not_run_row_without_a_reason_is_caught(self):
        row_of(self.matrix, MACOS_313)["not_run_reason"] = ""

        self.assertCaught("not_run_reason", MACOS_313)

    def test_an_unknown_status_word_is_caught(self):
        row_of(self.matrix, MACOS_313)["package_install_lifecycle"]["rollback"]["status"] = "SUPPORTED"

        self.assertCaught("status", MACOS_313)

    def test_a_missing_matrix_block_is_caught(self):
        path = os.path.join(self.scratch, "SUPPORT_MATRIX.md")
        with open(path, encoding="utf-8") as stream:
            text = stream.read().replace("```json", "```text")
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)

        with self.assertRaises(smc.DocumentError):
            smc.check_documents(self.scratch)

    def test_a_stale_human_table_is_caught(self):
        path = os.path.join(self.scratch, "SUPPORT_MATRIX.md")
        with open(path, encoding="utf-8") as stream:
            lines = stream.read().split("\n")
        index = next(number for number, line in enumerate(lines) if line.startswith("| `linux-") and "TESTED-PASS" in line)
        lines[index] = lines[index].replace("TESTED-PASS", "TESTED-FAIL", 1)
        text = "\n".join(lines)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)

        self.assertTrue([line for line in smc.check_documents(self.scratch) if "table" in line])


if __name__ == "__main__":
    unittest.main()
