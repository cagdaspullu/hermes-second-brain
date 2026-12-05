"""The owner-supplied macOS Path B result for the wheel v2 (card t_aecb1b3e): receipts, rows, checker rules and wording.

Every fact below is typed here independently from the owner's result file (read by `default` and posted as the card comment
`MACOS PATH B RESULT (owner-supplied, verbatim)`), so a copying slip in a document fails a test. The result is evidence for one
machine only: it is not a support claim, and no agent ran anything on macOS. The mutation tests edit in-memory copies of the
parsed documents. Standard library only.
"""

import copy
import os
import re
import unittest

from lifecycle import path_b_check as pbc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")

V2 = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
RESULT_SHA256 = "832dae030e48568fe0fec7be3a51ad86910f87ea68e92882855a556d3846c718"
SCRIPT_SHA256 = "71cd31a01ad61bb7ad574a891059c631aa89881d8f7d509ef0957a564c26f63f"
HARNESS_SCRIPT_SHA256 = "07a4de1213f311a879dc6c9eeeeac2e95fe6465d369a5da256b7cd5954f432dd"
HARNESS_REPORT_SHA256 = "9e2a1f18f6710b5a0e0d2c327d29a41c719eb21dd3ce03d3901e254ac7e81f41"
OS_VERSION = "macOS 26.5 build 25F71 (Darwin 25.5.0)"
PIP, UV, PIPX = "PB-M-v2-pip-cp3.13.5", "PB-M-v2-uv-notrun", "PB-M-v2-pipx-notrun"
ROW_PIP, ROW_UV, ROW_PIPX = "pathb-macos-arm64-cp3.13.5-pip-wv2", "pathb-macos-arm64-none-uv-wv2", "pathb-macos-arm64-none-pipx-wv2"
UV_REASON = "uv not on PATH (command -v uv: nothing); not installed by this script"
PIPX_REASON = "pipx not on PATH (command -v pipx: nothing); not installed by this script; this branch has never been exercised on any host"
SEVEN = ("install", "version", "doctor", "hash_pinned_install", "uninstall", "skill_manual_copy", "install_skill")
FORBIDDEN_WORDS = re.compile(r"\b(supported|certified|safe|approved)\b", re.IGNORECASE)
HOST_PATH_FRAGMENTS = ("/Users", "/home/hermes", "/agent-output", "/srv/", ".hermes/")


def text_of(name):
    return pbc.read(os.path.join(DOCS, name))


def squeeze(text):
    return " ".join(text.split())


class MacosReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = pbc.load_documents(DOCS)
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}
        self.rows = {row["row_id"]: row for row in self.matrix["rows"]}
        self.run = next(item for item in self.receipts["runs"] if item["run"] == 3)

    def test_the_real_documents_pass_the_checker_and_the_narrative_check(self):
        self.assertEqual(pbc.check_documents(DOCS) + pbc.check_receipt_narrative(DOCS), [])

    def test_the_new_receipts_are_appended_after_the_linux_receipts_in_order(self):
        ids = [item["id"] for item in self.receipts["receipts"]]
        # REL-5 (card t_866dca52): the six Linux receipts of run 4 (wheel v3 / README bundle) sit between the Linux receipts of run 2 and these three
        self.assertEqual(ids[-3:], [PIP, UV, PIPX])
        self.assertEqual(ids[:10], [item for item in ids if item.startswith(("PB-L-v1", "PB-L-v2"))])
        self.assertEqual(ids[10:16], [item for item in ids if item.startswith("PB-L-v3")])
        self.assertEqual([item["run"] for item in self.receipts["runs"]], [1, 2, 3, 4])

    def test_the_run_header_is_the_owner_supplied_run_with_its_file_hashes(self):
        run = self.run
        self.assertEqual(run["date_utc"], "2026-12-05T09:13:17Z")
        self.assertEqual(run["origin"], "owner-supplied")
        self.assertIn("owner-supplied", run["operator"])
        self.assertIn("not reproduced by any agent", run["operator"])
        self.assertEqual(run["wheel"], {"name": "hermes_second_brain-0.1.0-py3-none-any.whl", "sha256": V2})
        self.assertEqual(run["script"], {"name": "run_pathb_macos.sh", "sha256": SCRIPT_SHA256})
        self.assertEqual(run["harness_script"], {"name": "skill_command_check.py", "sha256": HARNESS_SCRIPT_SHA256})
        self.assertEqual(run["result_file"], {"name": "pathb-result-20261205T091317Z.txt", "bytes": 13285, "sha256": RESULT_SHA256})
        self.assertEqual(run["host"], {"os": "macOS", "os_version": OS_VERSION, "arch": "arm64"})
        self.assertEqual(run["network_enforcement"], "not enforced")
        self.assertEqual(run["source"], {"card": "t_aecb1b3e", "comment": None})

    def test_the_pip_receipt_records_the_facts_of_the_result_file(self):
        item = self.by_id[PIP]
        self.assertEqual((item["kind"], item["origin"], item["run"]), ("path-b-run", "owner-supplied", 3))
        self.assertEqual((item["os"], item["os_version"], item["arch"]), ("macOS", OS_VERSION, "arm64"))
        self.assertEqual((item["tool"], item["tool_version"], item["pip"]), ("pip", "pip 25.1.1", "pip 25.1.1"))
        self.assertEqual((item["cpython"], item["sqlite"], item["fts5"]), ("3.13.5", "3.50.2", True))
        self.assertEqual(item["wheel"], {"name": "hermes_second_brain-0.1.0-py3-none-any.whl", "sha256": V2})
        self.assertEqual(item["checks"], dict.fromkeys(SEVEN, "pass"))
        self.assertIsNone(item["not_run_reason"])
        self.assertIn("conda", item["tool_location_class"])
        self.assertIn("conda", item["interpreter_path"])

    def test_the_pip_receipt_observed_facts(self):
        observed = self.by_id[PIP]["observed"]
        self.assertIn("pass (rc 0", observed["hash_pinned_install"])
        self.assertIn("--no-index --no-deps --require-hashes", observed["hash_pinned_install"])
        self.assertIn("second-brain 0.1.0", observed["version"])
        self.assertIn("ok=true", observed["doctor"])
        self.assertIn("SQLite 3.50.2; Python 3.13.5", observed["doctor"])
        self.assertIn("pass (rc 1", observed["wrong_hash_refusal"])
        self.assertIn("nothing installed", observed["wrong_hash_refusal"])
        self.assertIn("pip show rc 1", observed["uninstall"])
        self.assertIn("equals the SKILL.md line", observed["skill_manual_copy"])
        self.assertIn("second `mkdir` refused", observed["skill_manual_copy"])
        self.assertIn("5 files OK", observed["bundle_shasum_c"])
        self.assertTrue(observed["bundle_shasum_c"].startswith("pass"))
        self.assertIn("/usr/bin/shasum", observed["bundle_shasum_c"])
        self.assertIn("BSD stat", observed["host_facts"])
        self.assertIn("bash 3.2.57", observed["host_facts"])
        self.assertIn("python3.13", observed["interpreters"])
        self.assertIn("no CPython 3.12 or 3.14 on PATH", observed["interpreters"])
        self.assertIn("same interpreter", observed["interpreters"])
        self.assertIn("16 pass", observed["result_lines"])
        self.assertIn("2 not_run", observed["result_lines"])
        self.assertIn("0 fail", observed["result_lines"])
        self.assertIn("removed", observed["cleanup"])

    def test_the_install_cell_is_the_hash_pinned_command_and_the_receipt_says_so(self):
        self.assertIn("same command as hash_pinned_install", self.by_id[PIP]["observed"]["install"])
        self.assertIn("no separate plain", self.by_id[PIP]["observed"]["install"])

    def test_the_harness_block_has_the_digest_the_owner_reported(self):
        harness = self.by_id[PIP]["harness"]
        self.assertEqual((harness["verdict"], harness["exit_code"], harness["scenarios_passed"], harness["scenarios_total"]), ("PASS", 0, 10, 10))
        self.assertEqual(harness["report_sha256"], HARNESS_REPORT_SHA256)
        self.assertEqual((harness["cli_version"], harness["support_claim"]), ("second-brain 0.1.0", "none"))
        self.assertIn("S09", harness["scenario_note"])
        self.assertIn("permission bits", harness["scenario_note"])

    def test_the_bundle_hashes_equal_the_six_the_harness_report_lists(self):
        bundle = self.by_id[PIP]["observed"]["bundle"]
        for digest in (V2, "0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36",
                       "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
                       "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
                       "0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf",
                       "8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb"):
            self.assertIn(digest, bundle)

    def test_uv_and_pipx_are_not_run_receipts_with_the_exact_reasons(self):
        for receipt_id, tool, reason in ((UV, "uv", UV_REASON), (PIPX, "pipx", PIPX_REASON)):
            item = self.by_id[receipt_id]
            with self.subTest(receipt=receipt_id):
                self.assertEqual((item["kind"], item["origin"], item["run"], item["tool"]), ("path-b-not-run", "owner-supplied", 3, tool))
                self.assertEqual((item["os"], item["os_version"], item["arch"]), ("macOS", OS_VERSION, "arm64"))
                self.assertEqual(item["not_run_reason"], reason)
                self.assertEqual(set(item["checks"].values()), {"not_run"})
                self.assertEqual(sorted(item["checks"]), sorted(SEVEN))
                self.assertIsNone(item["cpython"])

    def test_exactly_three_rows_are_macos_and_only_the_pip_row_has_tested_pass_cells(self):
        macos = [row["row_id"] for row in self.matrix["rows"] if row["os"] == "macOS"]
        self.assertEqual(macos, [ROW_PIP, ROW_UV, ROW_PIPX])
        self.assertEqual([row["row_id"] for row in self.matrix["rows"]][-3:], macos)
        pip = self.rows[ROW_PIP]
        self.assertEqual({cell["status"] for cell in pip["checks"].values()}, {"TESTED-PASS"})
        self.assertEqual({cell["receipt"] for cell in pip["checks"].values()}, {PIP})
        for row_id, receipt_id in ((ROW_UV, UV), (ROW_PIPX, PIPX)):
            with self.subTest(row=row_id):
                row = self.rows[row_id]
                self.assertEqual({cell["status"] for cell in row["checks"].values()}, {"NOT RUN"})
                self.assertEqual((row["latest_receipt"], row["evidence"], row["cpython"], row["tool_version"]), (receipt_id, [receipt_id], None, None))
        for row in self.matrix["rows"]:
            if row["os"] != "macOS":
                self.assertEqual(row["os"], "Linux")

    def test_every_macos_row_says_support_claim_none_wheel_v2_and_host_skill_loading_not_run(self):
        for row_id in (ROW_PIP, ROW_UV, ROW_PIPX):
            row = self.rows[row_id]
            with self.subTest(row=row_id):
                self.assertEqual((row["support_claim"], row["wheel_generation"]), ("none", "wheel v2"))
                self.assertEqual(row["host_skill_loading"], {"status": "NOT RUN", "p1_handshake_cited_not_reused": pbc.P1_HANDSHAKE_RECEIPT})
                self.assertEqual(row["not_provided"], {"manifest": "no", "rollback_target": "no", "drift_detection": "no", "ownership_rule": "no"})
                self.assertEqual((row["os"], row["os_version"], row["arch"], row["date_utc"]), ("macOS", OS_VERSION, "arm64", "2026-12-05T09:13:17Z"))
                self.assertIn("owner-supplied", row["recorded_by"])
                self.assertIn("t_aecb1b3e", row["recorded_by"])

    def test_the_pip_row_names_everything_that_stays_not_run_on_macos(self):
        reason = squeeze(self.rows[ROW_PIP]["not_run_reason"])
        for fragment in ("Path A (the installer) on macOS for the wheel v2", "macOS CPython 3.12", "python.org and Homebrew", "host skill loading",
                         "power loss", "real read-only mount", "upgrade and rollback on macOS", "uv and pipx", "old wheel only", "NOT RUN"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, reason)
        self.assertEqual(self.rows[ROW_PIP]["tool_version"], "pip 25.1.1")
        self.assertEqual(self.rows[ROW_PIP]["cpython"], "3.13.5")

    def test_the_uv_and_pipx_rows_carry_the_receipt_reason(self):
        self.assertIn(UV_REASON, self.rows[ROW_UV]["not_run_reason"])
        self.assertIn(PIPX_REASON, self.rows[ROW_PIPX]["not_run_reason"])

    def test_the_linux_rows_and_receipts_are_unchanged_in_status(self):
        expected = {
            "pathb-linux-x86_64-cp3.14.9-pip-wv2": ["TESTED-PASS"] * 5 + ["NOT RUN", "TESTED-PASS"],
            "pathb-linux-x86_64-cp3.12.3-pip-wv2": ["TESTED-PASS"] * 5 + ["NOT RUN", "TESTED-PASS"],
            "pathb-linux-x86_64-cp3.14.9-uv-wv2": ["TESTED-PASS"] * 3 + ["NOT RUN", "TESTED-PASS", "NOT RUN", "TESTED-PASS"],
            "pathb-linux-x86_64-cp3.12.3-uv-wv2": ["TESTED-PASS"] * 3 + ["NOT RUN", "TESTED-PASS", "NOT RUN", "TESTED-PASS"],
            "pathb-linux-x86_64-none-pipx-wv2": ["NOT RUN"] * 7,
        }
        for row_id, statuses in expected.items():
            with self.subTest(row=row_id):
                self.assertEqual([self.rows[row_id]["checks"][name]["status"] for name in SEVEN], statuses)
        for receipt_id in ("PB-L-v2-pip-cp3.14.9", "PB-L-v2-pip-cp3.12.3"):
            self.assertEqual(self.by_id[receipt_id]["checks"]["skill_manual_copy"], "not_run")

    def test_the_linux_wheel_v2_rows_no_longer_say_that_no_macos_row_exists(self):
        for row in self.matrix["rows"]:
            if row["os"] == "Linux" and row.get("wheel_generation") == "wheel v2":
                with self.subTest(row=row["row_id"]):
                    reason = row["not_run_reason"]
                    self.assertNotIn("no macOS Path B row exists", reason)
                    self.assertNotIn("exists only as a staged kit", reason)
                    self.assertIn(ROW_PIP, reason)
                    self.assertIn("no Linux result is carried over to macOS", reason)


class OwnerSuppliedRulesTest(unittest.TestCase):
    """The checker rules for an owner-supplied run; each negative test starts from the clean real documents."""

    def setUp(self):
        matrix, receipts = pbc.load_documents(DOCS)
        self.matrix, self.receipts = copy.deepcopy(matrix), copy.deepcopy(receipts)
        self.run = next(item for item in self.receipts["runs"] if item["run"] == 3)
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}
        self.rows = {row["row_id"]: row for row in self.matrix["rows"]}

    def found(self, fragment):
        problems = pbc.check(self.matrix, self.receipts)
        self.assertTrue(any(fragment in line for line in problems), "no violation names %r in %r" % (fragment, problems))

    def test_the_unmutated_copy_is_clean(self):
        self.assertEqual(pbc.check(self.matrix, self.receipts), [])

    def test_a_macos_run_that_is_not_owner_supplied_is_caught(self):
        del self.run["origin"]
        self.found("a macOS run can only be owner-supplied")

    def test_a_macos_run_labelled_operator_supplied_is_caught(self):
        self.run["origin"] = "operator-supplied"
        self.found("a macOS run can only be owner-supplied")

    def test_an_unknown_origin_is_caught(self):
        self.run["origin"] = "agent-reproduced"
        self.found("origin must be one of")

    def test_an_owner_supplied_run_without_the_not_reproduced_wording_is_caught(self):
        self.run["operator"] = "the owner (owner-supplied)"
        self.found("not reproduced by any agent")

    def test_an_owner_supplied_run_that_does_not_say_owner_supplied_is_caught(self):
        self.run["operator"] = "default; not reproduced by any agent"
        self.found("the operator text must say owner-supplied")

    def test_an_owner_supplied_run_without_its_result_file_is_caught(self):
        del self.run["result_file"]
        self.found("result_file")

    def test_an_owner_supplied_run_with_a_result_file_digest_that_is_not_a_sha256_is_caught(self):
        self.run["result_file"]["sha256"] = "abc"
        self.found("result_file")

    def test_a_result_file_without_a_positive_size_is_caught(self):
        for wrong in (0, -1, "13285", True, None):
            self.run["result_file"]["bytes"] = wrong
            with self.subTest(wrong=wrong):
                self.found("result_file")

    def test_a_receipt_of_an_owner_supplied_run_without_the_origin_is_caught(self):
        del self.by_id[PIP]["origin"]
        self.found("origin")

    def test_a_receipt_whose_origin_differs_from_its_run_is_caught(self):
        self.by_id[UV]["origin"] = "operator-supplied"
        self.found("origin")

    def test_a_linux_receipt_claiming_owner_supplied_against_an_operator_run_is_caught(self):
        self.by_id["PB-L-v2-pip-cp3.14.9"]["origin"] = "owner-supplied"
        self.found("origin")

    def test_a_support_claim_on_a_macos_row_is_caught(self):
        self.rows[ROW_PIP]["support_claim"] = "macos-arm64"
        self.found("support_claim must be the string")

    def test_host_skill_loading_pass_on_a_macos_row_is_caught(self):
        self.rows[ROW_PIP]["host_skill_loading"]["status"] = "P1-B-PASS"
        self.found("host_skill_loading")

    def test_a_macos_cell_that_says_more_than_its_receipt_is_caught(self):
        self.by_id[PIP]["checks"]["skill_manual_copy"] = "not_run"
        self.found("TESTED-PASS but %s records skill_manual_copy=not_run" % PIP)

    def test_a_macos_uv_cell_hand_set_to_tested_pass_is_caught(self):
        self.rows[ROW_UV]["checks"]["install"]["status"] = "TESTED-PASS"
        self.found("expected NOT RUN")

    def test_the_macos_pip_row_cannot_cite_a_linux_receipt(self):
        self.rows[ROW_PIP]["checks"]["install"]["receipt"] = "PB-L-v2-pip-cp3.14.9"
        self.found("is not the row's latest receipt")

    def test_a_macos_row_without_its_receipt_is_caught(self):
        self.receipts["receipts"] = [item for item in self.receipts["receipts"] if item["id"] != PIPX]
        self.found("unknown receipt %s" % PIPX)

    def test_a_receipt_without_its_row_is_caught(self):
        self.matrix["rows"] = [row for row in self.matrix["rows"] if row["row_id"] != ROW_UV]
        self.found("no row for receipt %s" % UV)

    def test_the_old_wheel_cannot_be_used_for_a_macos_row(self):
        self.run["wheel"]["sha256"] = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
        for item in self.receipts["receipts"]:
            if item["run"] == 3:
                item["wheel"]["sha256"] = self.run["wheel"]["sha256"]
        self.found("old wheel receipt must not have the check install_skill")


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = pbc.load_documents(DOCS)
        self.runs = {run["run"]: run for run in self.receipts["runs"]}

    def test_the_facts_line_of_an_owner_supplied_receipt_names_the_origin(self):
        for item in self.receipts["receipts"]:
            line = pbc.render_fact_line(item, self.runs[item["run"]])
            if item["run"] == 3:
                with self.subTest(receipt=item["id"]):
                    self.assertTrue(line.endswith("; origin owner-supplied (not reproduced by any agent)"), line)
            else:
                self.assertNotIn("owner-supplied", line)

    def test_the_current_table_has_eight_rows_with_the_three_macos_rows_last(self):
        lines = pbc.render_table(self.matrix, pbc.WHEEL_V2).splitlines()
        self.assertEqual(len(lines), 2 + 8)
        for line, row_id in zip(lines[-3:], (ROW_PIP, ROW_UV, ROW_PIPX)):
            self.assertIn("`%s`" % row_id, line)
            self.assertIn("macOS arm64", line)
        self.assertNotIn("macOS", "\n".join(pbc.render_table(self.matrix, pbc.OLD_WHEEL).splitlines()))


class DocumentsTest(unittest.TestCase):
    def test_no_document_of_docs_lifecycle_names_a_user_home_or_a_host_path(self):
        for name in sorted(item for item in os.listdir(DOCS) if item.endswith(".md")):
            with self.subTest(document=name):
                # a named path under /Users would be the owner's user name (F11 lesson); the bare pattern `/Users/` may be quoted
                self.assertIsNone(re.search(r"/Users/[A-Za-z0-9_.-]", text_of(name)))
        for name in (pbc.MATRIX_DOC, pbc.RECEIPTS_DOC, "INSTALL.md"):
            for fragment in HOST_PATH_FRAGMENTS:
                with self.subTest(document=name, fragment=fragment):
                    self.assertNotIn(fragment, text_of(name))

    def test_the_new_receipts_use_only_the_redaction_placeholders_for_paths(self):
        _, receipts = pbc.load_documents(DOCS)
        blob = "\n".join(str(item) for item in receipts["receipts"] if item["run"] == 3) + str(receipts["runs"][2])
        self.assertIn("<home>", blob)
        self.assertIn("<tmp>", blob)
        self.assertIn("<kit>", blob)
        self.assertIsNone(re.search(r"(?<![<\w])/(Users|home|private|var)/", blob))

    def test_the_new_receipts_and_rows_use_none_of_the_four_forbidden_words(self):
        matrix, receipts = pbc.load_documents(DOCS)
        blob = "\n".join(pbc.dump_json(item) for item in receipts["receipts"] if item["run"] == 3) + pbc.dump_json(receipts["runs"][2])
        blob += "\n".join(pbc.dump_json(row) for row in matrix["rows"] if row["os"] == "macOS")
        self.assertIsNone(FORBIDDEN_WORDS.search(blob), FORBIDDEN_WORDS.search(blob))

    def test_the_receipt_section_is_labelled_owner_supplied_and_never_says_an_agent_ran_it(self):
        text = text_of(pbc.RECEIPTS_DOC)
        start = text.index("\n### 9.8 ")
        end = text.index("\n## 10. ", start)
        body = squeeze(text[start:end])
        for fragment in ("owner-supplied", "not reproduced by any agent", "no agent ran anything on macOS", RESULT_SHA256, "13285 B",
                         "`default`", "wheel_generation: wheel v2", "support_claim none"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)
        for forbidden in ("the agent ran", "reproduced by the agent", "we ran", "I ran"):
            self.assertNotIn(forbidden, body)
        self.assertIsNone(FORBIDDEN_WORDS.search(body), FORBIDDEN_WORDS.search(body))

    def test_the_receipt_section_keeps_the_ids_in_the_existing_style(self):
        text = text_of(pbc.RECEIPTS_DOC)
        for receipt_id in (PIP, UV, PIPX):
            with self.subTest(receipt=receipt_id):
                self.assertEqual(text.count("\n### %s\n" % receipt_id), 1)

    def test_the_matrix_section_records_run_3_and_no_longer_says_no_macos_row_exists_without_a_date(self):
        text = squeeze(text_of(pbc.MATRIX_DOC))
        start = text.index("## 9. Machine-readable Path B rows")
        nine = text[start:text.index("## 10. Install-skill receipts (wheel v3 current, wheel v2 history)")]
        for fragment in ("macOS, run 3 (owner-supplied, 2026-12-05)", RESULT_SHA256, ROW_PIP, "TESTED-PASS for exactly one row",
                         "NOT RUN on macOS", "no agent ran anything on macOS", "support_claim none",
                         "recorded on 2026-11-29, before the owner-supplied macOS run of 2026-12-05"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, nine)
        self.assertNotIn("exists only as a staged kit", nine)
        self.assertNotIn("it has not been run and no macOS result is recorded", nine)

    def test_b7_and_b8_record_the_result_and_stay_partial(self):
        text = text_of("RELEASE_BLOCKERS.md")
        rows = {}
        for line in text.splitlines():
            if line.startswith("| B"):
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                rows[cells[0]] = cells
        for name in ("B5", "B6", "B7", "B8"):
            self.assertEqual(rows[name][2], {"B6": "NOT RUN"}.get(name, "PARTIAL"), name)
        b7, b8 = squeeze(rows["B7"][4]), squeeze(rows["B8"][4])
        for fragment in (PIP, "owner-supplied", "not reproduced by any agent", "support_claim none", "old wheel",
                         "Path A (the installer) on macOS for the wheel v2", "NOT RUN"):
            with self.subTest(row="B7", fragment=fragment):
                self.assertIn(fragment, b7)
        for fragment in (PIP, "owner-supplied", "`shasum -a 256 -c SHA256SUMS`", "5 files OK", "first recorded", "no production-entry receipt exists for the wheel v2"):
            with self.subTest(row="B8", fragment=fragment):
                self.assertIn(fragment, b8)
        self.assertNotIn("the wheel v2 was not run on macOS (NOT RUN)", b7)
        self.assertNotIn("neither macOS receipt, run 1 or run 2, shows a run of it", b8)
        self.assertIn("The zipapp run outside the gate on CPython 3.12.3 is now recorded once, inside the install-skill harness only", b8)
        self.assertEqual(len(rows), 15)
        self.assertEqual(rows["B1"][2], "OWNER-ACCEPTED")


if __name__ == "__main__":
    unittest.main()
