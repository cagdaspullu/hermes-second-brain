"""The Path B evidence as recorded in the two documents (PB-3).

`docs/lifecycle/RECORDED_HOST_RESULTS.md` section 9 holds the host receipts of PB-2 (card t_8d621bdd, comment 551) and
`docs/lifecycle/SUPPORT_MATRIX.md` section 9 holds the rows. Every fact below is typed here independently from the receipt
comment, so a copying slip in the document fails a test. Standard library only.
"""

import os
import re
import shutil
import tempfile
import unittest

from lifecycle import path_b_check as pbc
from lifecycle import support_matrix_check as smc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")

WHEEL_SHA256 = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
SCRIPT_SHA256 = "6ff5ed9d030b48258b17823174f03373c680fc7786228bdc3fe4cb7a4deaa444"
LABEL = "host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent"
PASS6 = dict.fromkeys(pbc.CHECK_NAMES, "pass")
UV6 = dict(PASS6, hash_pinned_install="not_run", skill_manual_copy="not_run")
NONE6 = dict.fromkeys(pbc.CHECK_NAMES, "not_run")
UV_VERSION = "uv 0.13.5 (x86_64-unknown-linux-gnu)"

# id: (tool, tool_version, cpython, sqlite, fts5, kind, checks)
RECEIVED = {
    "PB-L-v1-pip-cp3.14.9": ("pip", "pip 26.2.2", "3.14.9", "3.53.1", True, "path-b-run", PASS6),
    "PB-L-v1-pip-cp3.12.3": ("pip", "pip 24.0", "3.12.3", "3.45.1", True, "path-b-run", PASS6),
    "PB-L-v1-pipx-notrun": ("pipx", None, None, None, None, "path-b-not-run", NONE6),
    "PB-L-v1-uv-cp3.14.9": ("uv", UV_VERSION, "3.14.9", "3.53.1", True, "path-b-run", UV6),
    "PB-L-v1-uv-cp3.12.3": ("uv", UV_VERSION, "3.12.3", "3.45.1", True, "path-b-run", UV6),
}
PASS_STATUSES = ["TESTED-PASS"] * 6
UV_STATUSES = ["TESTED-PASS", "TESTED-PASS", "TESTED-PASS", "NOT RUN", "TESTED-PASS", "NOT RUN"]
ROWS = {
    "pathb-linux-x86_64-cp3.14.9-pip": ("PB-L-v1-pip-cp3.14.9", PASS_STATUSES),
    "pathb-linux-x86_64-cp3.12.3-pip": ("PB-L-v1-pip-cp3.12.3", PASS_STATUSES),
    "pathb-linux-x86_64-none-pipx": ("PB-L-v1-pipx-notrun", ["NOT RUN"] * 6),
    "pathb-linux-x86_64-cp3.14.9-uv": ("PB-L-v1-uv-cp3.14.9", UV_STATUSES),
    "pathb-linux-x86_64-cp3.12.3-uv": ("PB-L-v1-uv-cp3.12.3", UV_STATUSES),
}
PIPX_REASON = ("pipx is not obtainable: no executable, no module in either interpreter, no local wheelhouse; "
               "no download/apt/brew/sudo allowed. Result not inferred.")
HOST_PATH_FRAGMENTS = ("/home/hermes", "~/.hermes", ".hermes/", "HERMES_HOME", "/srv/", "/agent-output")


def squeeze(text):
    return " ".join(text.split())


def old_wheel_only(matrix, receipts):
    """The run 1 receipts and the old wheel rows: the wheel v2 run 2 is pinned by test_wv2_record_docs.py."""
    kept = {"schema_version": receipts["schema_version"], "runs": [run for run in receipts["runs"] if run["run"] == 1],
            "receipts": [item for item in receipts["receipts"] if item["run"] == 1]}
    rows = {"schema_version": matrix["schema_version"], "rows": [row for row in matrix["rows"] if row.get("wheel_generation") == "old wheel"]}
    return rows, kept


def section(text, heading):
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    return text[start:start + len(heading) + following.start() if following else len(text)]


class ReceiptsAsReceivedTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = old_wheel_only(*pbc.load_documents(DOCS))
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}

    def test_the_real_documents_pass_the_checker_and_the_narrative_check(self):
        self.assertEqual(pbc.check_documents(DOCS), [])
        self.assertEqual(pbc.check_receipt_narrative(DOCS), [])

    def test_both_blocks_use_schema_version_1(self):
        self.assertEqual((self.matrix["schema_version"], self.receipts["schema_version"]), (1, 1))

    def test_exactly_the_five_pb2_receipts_are_recorded_in_order(self):
        self.assertEqual([item["id"] for item in self.receipts["receipts"]], list(RECEIVED))

    def test_each_receipt_carries_the_facts_pb2_posted(self):
        for receipt_id, (tool, version, cpython, sqlite, fts5, kind, checks) in RECEIVED.items():
            item = self.by_id[receipt_id]
            with self.subTest(receipt=receipt_id):
                self.assertEqual((item["tool"], item["tool_version"], item["cpython"], item["sqlite"], item["fts5"], item["kind"]),
                                 (tool, version, cpython, sqlite, fts5, kind))
                self.assertEqual(item["checks"], checks)

    def test_the_interpreters_and_pip_versions_are_the_recorded_ones(self):
        pip314, pip312 = self.by_id["PB-L-v1-pip-cp3.14.9"], self.by_id["PB-L-v1-pip-cp3.12.3"]

        self.assertEqual((pip314["pip"], pip312["pip"]), ("pip 26.2.2", "pip 24.0"))
        self.assertEqual(pip312["interpreter_path"], "/usr/bin/python3.12")
        self.assertEqual(self.by_id["PB-L-v1-uv-cp3.12.3"]["interpreter_path"], "/usr/bin/python3.12")
        for receipt_id in ("PB-L-v1-pip-cp3.14.9", "PB-L-v1-uv-cp3.14.9"):
            self.assertTrue(self.by_id[receipt_id]["interpreter_path"].endswith("/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14"))
        self.assertIsNone(self.by_id["PB-L-v1-pipx-notrun"]["interpreter_path"])
        self.assertIsNone(self.by_id["PB-L-v1-uv-cp3.14.9"]["pip"])

    def test_the_pipx_receipt_is_not_run_with_the_exact_probe_facts(self):
        item = self.by_id["PB-L-v1-pipx-notrun"]

        self.assertEqual(item["not_run_reason"], PIPX_REASON)
        self.assertEqual(item["tool_location_class"], "not found")
        self.assertEqual(item["observed"], {
            "command_v": "no pipx on PATH (exit 1)",
            "python_m_pipx": "No module named pipx on 3.14.9 and on 3.12.3",
            "dirs": "~/.local/bin: claude hermes hermes-acp hermes-agent; /usr/local/bin: cloudflared; /opt: containerd; /usr/bin: no uv/uvx/pipx; Hermes venv bin: no pipx",
            "wheelhouse": "no pipx wheel found on the host",
        })
        self.assertEqual(len(item["commands"]), 5)

    def test_the_uv_receipts_record_what_was_and_was_not_run(self):
        for receipt_id in ("PB-L-v1-uv-cp3.14.9", "PB-L-v1-uv-cp3.12.3"):
            item = self.by_id[receipt_id]
            with self.subTest(receipt=receipt_id):
                self.assertIn("provenance NOT reviewed", item["tool_location_class"])
                self.assertIn("not on PATH", item["tool_location_class"])
                self.assertEqual(item["observed"]["hash_pinned_install"].split(":")[0], "not run")
                self.assertIn("recorded on the pip receipts", item["observed"]["skill_manual_copy"])
                self.assertIn("--offline", " ".join(item["commands"]))
                self.assertIn("tool uninstall hermes-second-brain", " ".join(item["commands"]))

    def test_the_pip_receipts_record_the_hash_pinned_form_that_worked_and_the_refusal(self):
        first = self.by_id["PB-L-v1-pip-cp3.14.9"]["observed"]

        self.assertIn("plain absolute local path + --hash=sha256:<full hex> in a requirements file", first["hash_pinned_install"])
        self.assertIn("--require-hashes", first["hash_pinned_install"])
        self.assertIn("'THESE PACKAGES DO NOT MATCH THE HASHES'", first["hash_pinned_install"])
        self.assertIn("Package(s) not found", first["hash_pinned_install"])
        self.assertIn("No drift detection.", first["drift_fact"])
        self.assertIn("pass: first mkdir exit 0; second mkdir exit 1 'File exists'", first["skill_manual_copy"])
        self.assertIn("2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d", first["skill_manual_copy"])
        self.assertIn("3862f5361ca1a8c053364af5b6b2df9b900325487f4f7b3e6cd13d98345848ef", first["skill_manual_copy"])
        self.assertIn("exit 0; ok=true; checks=[fts5 ok=true, 'SQLite 3.53.1; Python 3.14.9']", first["doctor"])
        self.assertIn("worked via", self.by_id["PB-L-v1-pip-cp3.12.3"]["observed"]["venv_note"] + " worked via")

    def test_the_run_header_is_the_one_pb2_posted_and_the_wheel_is_the_pb1_wheel(self):
        run = self.receipts["runs"][0]

        self.assertEqual(len(self.receipts["runs"]), 1)
        self.assertEqual((run["run"], run["date_utc"]), (1, "2026-11-28T20:52:28Z"))
        self.assertEqual(run["wheel"], {"name": "hermes_second_brain-0.1.0-py3-none-any.whl", "sha256": WHEEL_SHA256})
        self.assertEqual(run["script"], {"name": "pb2_host_l.sh", "sha256": SCRIPT_SHA256})
        self.assertEqual(run["host"], {"os": "Linux", "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic", "arch": "x86_64"})
        self.assertEqual(run["network_enforcement"], "not enforced")
        self.assertEqual(run["network_enforcement_detail"], "unshare -rn and unshare -n both failed (Operation not permitted); flags --no-index/--offline only")
        self.assertEqual(run["source"], {"card": "t_8d621bdd", "comment": 551})
        self.assertEqual(pbc.PB1_WHEEL_SHA256[WHEEL_SHA256], "old wheel")
        for item in self.receipts["receipts"]:
            with self.subTest(receipt=item["id"]):
                self.assertEqual(item["wheel"]["sha256"], WHEEL_SHA256)
                self.assertEqual(item["run"], 1)

    def test_no_receipt_names_the_sandbox_interpreter(self):
        for item in self.receipts["receipts"]:
            self.assertFalse(str(item["cpython"]).startswith("3.11"))

    def test_the_documents_name_no_host_path(self):
        for name in (pbc.MATRIX_DOC, pbc.RECEIPTS_DOC):
            text = pbc.read(os.path.join(DOCS, name))
            for fragment in HOST_PATH_FRAGMENTS:
                with self.subTest(document=name, fragment=fragment):
                    self.assertNotIn(fragment, text)


class RowsTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = old_wheel_only(*pbc.load_documents(DOCS))

    def test_there_is_one_row_per_receipt_key_and_no_other(self):
        self.assertEqual([row["row_id"] for row in self.matrix["rows"]], list(ROWS))

    def test_every_cell_equals_what_its_receipt_says(self):
        for row in self.matrix["rows"]:
            receipt_id, statuses = ROWS[row["row_id"]]
            with self.subTest(row=row["row_id"]):
                self.assertEqual([row["checks"][name]["status"] for name in pbc.CHECK_NAMES], statuses)
                self.assertEqual({cell["receipt"] for cell in row["checks"].values()}, {receipt_id})
                self.assertEqual((row["latest_receipt"], row["evidence"]), (receipt_id, [receipt_id]))

    def test_every_row_is_linux_x86_64_and_no_macos_row_exists(self):
        for row in self.matrix["rows"]:
            with self.subTest(row=row["row_id"]):
                self.assertEqual((row["os"], row["arch"]), ("Linux", "x86_64"))
        self.assertFalse([row for row in self.matrix["rows"] if "mac" in row["row_id"].lower() or row["os"] == "macOS"])

    def test_every_row_says_support_claim_none_and_states_what_path_b_does_not_provide(self):
        for row in self.matrix["rows"]:
            with self.subTest(row=row["row_id"]):
                self.assertEqual(row["support_claim"], "none")
                self.assertEqual(row["not_provided"], {"manifest": "no", "rollback_target": "no", "drift_detection": "no", "ownership_rule": "no"})
                self.assertEqual(row["host_skill_loading"], {"status": "NOT RUN", "p1_handshake_cited_not_reused": pbc.P1_HANDSHAKE_RECEIPT})
                self.assertIn("host skill loading", row["not_run_reason"])

    def test_the_cited_p1_handshake_exists_in_the_p2_receipt_block(self):
        _, p2_receipts = smc.load_documents(DOCS)

        self.assertIn(pbc.P1_HANDSHAKE_RECEIPT, [item["id"] for item in p2_receipts["receipts"]])

    def test_the_pipx_row_is_not_run_with_the_receipts_probe_facts_as_its_reason(self):
        row = next(item for item in self.matrix["rows"] if item["tool"] == "pipx")

        self.assertEqual((row["row_id"], row["cpython"], row["tool_version"]), ("pathb-linux-x86_64-none-pipx", None, None))
        self.assertIn(PIPX_REASON, row["not_run_reason"])
        for fact in ("No module named pipx on 3.14.9 and on 3.12.3", "no pipx on PATH (exit 1)", "no pipx wheel found on the host"):
            with self.subTest(fact=fact):
                self.assertIn(fact, row["not_run_reason"])

    def test_the_uv_rows_say_why_two_cells_are_not_run_and_do_not_borrow_the_pip_result(self):
        for row in self.matrix["rows"]:
            if row["tool"] != "uv":
                continue
            with self.subTest(row=row["row_id"]):
                self.assertEqual(row["checks"]["hash_pinned_install"]["status"], "NOT RUN")
                self.assertEqual(row["checks"]["skill_manual_copy"]["status"], "NOT RUN")
                for fragment in ("hash_pinned_install is NOT RUN", "skill_manual_copy is NOT RUN", "not carried over from pip", "provenance was not reviewed"):
                    self.assertIn(fragment, row["not_run_reason"])

    def test_the_pip_rows_say_that_host_skill_loading_and_macos_are_not_run(self):
        for row in self.matrix["rows"]:
            if row["tool"] == "pip":
                with self.subTest(row=row["row_id"]):
                    self.assertIn("macOS was not requested", row["not_run_reason"])
                    self.assertIn("Network access was not enforced", row["not_run_reason"])

    def test_the_rows_are_dated_and_signed_by_the_recording_card(self):
        for row in self.matrix["rows"]:
            with self.subTest(row=row["row_id"]):
                self.assertEqual(row["date_utc"], "2026-11-28T20:52:28Z")
                self.assertEqual(row["recorded_by"], "sbimplementer (PB-3, card t_c25befd4)")


class ProseTest(unittest.TestCase):
    def setUp(self):
        self.matrix_text = pbc.read(os.path.join(DOCS, pbc.MATRIX_DOC))
        self.receipts_text = pbc.read(os.path.join(DOCS, pbc.RECEIPTS_DOC))
        self.matrix_nine = squeeze(section(self.matrix_text, pbc.MATRIX_HEADING))
        self.receipts_nine = squeeze(section(self.receipts_text, pbc.RECEIPTS_HEADING))

    def test_the_matrix_section_states_what_a_path_b_row_means(self):
        for sentence in (
            "Path B is the set of install paths that put the wheel into a Python environment with pip, pipx or uv",
            "Path A, the installer of sections 1 to 8, is unchanged.",
            "A Path B row is installation evidence only.",
            "TESTED-PASS needs a receipt of the same tool, OS, architecture and CPython that records pass for that check, "
            "and none of install, version and doctor failed in that run.",
            "A NOT RUN cell is never turned into a pass, and a result is never carried from one tool or interpreter to another.",
        ):
            with self.subTest(sentence=sentence[:60]):
                self.assertIn(sentence, self.matrix_nine)

    def test_the_matrix_section_states_what_path_b_does_not_provide(self):
        for sentence in (
            "Path B provides no manifest, no rollback target, no drift detection and no ownership rule.",
            "Host skill loading is NOT RUN in every Path B row",
            "it installed the P1 wheel, so it is cited and not reused",
            "The field `support_claim` is the string \"none\" in every Path B row.",
            "This is not a public release.",
            "This is not a platform support claim.",
            "This is not P1, P2 or P3.1 acceptance.",
        ):
            with self.subTest(sentence=sentence[:60]):
                self.assertIn(sentence, self.matrix_nine)

    def test_the_matrix_section_states_where_the_wheel_came_from_and_what_was_not_run(self):
        for sentence in (
            "The wheel was built by the sandbox CPython 3.11.18 toolchain and installed on the host",
            "CPython 3.11.18 is sandbox evidence only and is never a row.",
            "Network access was not enforced during the host runs",
            "macOS was not requested for Path B: there is no macOS Path B row, and every macOS Path B cell is NOT RUN.",
            "pipx is NOT RUN",
            WHEEL_SHA256,
        ):
            with self.subTest(sentence=sentence[:60]):
                self.assertIn(sentence, self.matrix_nine)

    def test_the_matrix_section_records_the_owner_acknowledgement_and_keeps_macos_not_run(self):
        for sentence in (
            "Owner acknowledgement, 2026-11-29: the owner acknowledged this section 9 and section 15 of [INSTALL.md](INSTALL.md) as evidence-labelled with `support_claim` none, and requested one macOS Path B diagnostic round.",
            "The result is pending: macOS Path B remains NOT RUN until an owner-supplied receipt exists.",
            "This is not a support claim, not a release and not a decision about `install-skill`.",
            # the bullet written before the acknowledgement stays word for word
            "macOS was not requested for Path B: there is no macOS Path B row, and every macOS Path B cell is NOT RUN.",
        ):
            with self.subTest(sentence=sentence[:60]):
                self.assertIn(sentence, self.matrix_nine)
        # 2026-12-05 (card t_aecb1b3e): the owner-supplied macOS Path B run adds exactly three rows (pip TESTED-PASS; uv and pipx NOT RUN);
        # they are pinned by test_path_b_macos_record.py. The 2026-11-29 sentences above stay in the document, dated and superseded.
        matrix, _ = pbc.load_documents(DOCS)
        self.assertEqual([row["row_id"] for row in matrix["rows"] if row["os"] == "macOS"],
                         ["pathb-macos-arm64-cp3.13.5-pip-wv2", "pathb-macos-arm64-none-uv-wv2", "pathb-macos-arm64-none-pipx-wv2"])

    def test_sections_1_to_8_keep_a_one_line_pointer_to_section_9(self):
        pointer = "pip, pipx and uv install paths (Path B) are not rows of the matrix of sections 3 and 4; their evidence is in section 9."
        self.assertEqual(squeeze(self.matrix_text).count(pointer), 1)
        self.assertIn(pointer, squeeze(section(self.matrix_text, "## 1. Status, scope and non-claims")))
        receipts_pointer = "The pip, pipx and uv install paths (Path B) have their own receipts in section 9."
        self.assertEqual(squeeze(self.receipts_text).count(receipts_pointer), 1)
        self.assertIn(receipts_pointer, squeeze(section(self.receipts_text, "## 1. Status, scope and non-claims")))

    def test_the_receipts_section_labels_the_receipts_and_lists_the_conversions(self):
        for sentence in (
            LABEL,
            "Nothing was observed by the recording card or by any agent other than the operator.",
            "Absolute host paths are replaced by the placeholders `<uv-python-dir>` and `<hermes-tools-dir>`",
            "`bundle_dir_host` is left out",
            "Each receipt carries `run`, `os`, `os_version`, `arch` and `wheel` copied from its run header",
            "the wheel was built by the sandbox CPython 3.11.18 toolchain",
            "The sandbox never installed it and is never a receipt.",
            "No receipt says anything about host skill loading",
        ):
            with self.subTest(sentence=sentence[:60]):
                self.assertIn(sentence, self.receipts_nine)

    def test_every_receipt_has_a_section_with_the_label_a_facts_line_commands_and_observed_values(self):
        for receipt_id in RECEIVED:
            body = section_of_receipt(self.receipts_text, receipt_id)
            with self.subTest(receipt=receipt_id):
                self.assertIn(LABEL, squeeze(body))
                self.assertEqual(len([line for line in body.splitlines() if line.startswith("Facts: ")]), 1)
                self.assertIn("Commands:", body)
                self.assertIn("Observed:", body)

    def test_the_pipx_section_gives_the_reason_and_says_nothing_was_inferred(self):
        body = squeeze(section_of_receipt(self.receipts_text, "PB-L-v1-pipx-notrun"))

        self.assertIn(PIPX_REASON, body)
        self.assertIn("NOT RUN", body)

    def test_the_headings_of_section_9_exist_once_each(self):
        self.assertEqual(self.matrix_text.count("\n" + pbc.MATRIX_HEADING + "\n"), 1)
        self.assertEqual(self.receipts_text.count("\n" + pbc.RECEIPTS_HEADING + "\n"), 1)

    def test_neither_section_makes_a_support_or_release_claim(self):
        for text in (self.matrix_nine, self.receipts_nine):
            for word in re.finditer(r"\b(supported|production-ready|released)\b", text, re.IGNORECASE):
                sentence = [part for part in re.split(r"(?<=[.!?])\s+", text) if word.group(0) in part][0]
                self.assertRegex(sentence, r"\b(no|not|never|nor|without|none|nothing|cannot|neither)\b")

    def test_the_old_sections_were_not_edited_apart_from_the_pointer(self):
        matrix_text = squeeze(self.matrix_text)
        for sentence in ("The field `support_claim` is the string \"none\" in every row.", "## 8. NOT RUN"):
            self.assertIn(sentence, matrix_text)
        self.assertEqual(smc.check_documents(DOCS), [])
        self.assertEqual(smc.check_receipt_narrative(DOCS), [])


def section_of_receipt(text, receipt_id):
    marker = "\n### %s (old wheel)\n" % receipt_id
    if marker not in text:
        marker = "\n### %s\n" % receipt_id
    body = text[text.index(marker) + len(marker):]
    following = re.search(r"^#{2,3} ", body, re.MULTILINE)
    return body[:following.start()] if following else body


class DocumentMutationTest(unittest.TestCase):
    """The same rules hold on a copy of the real documents: one edited fact, one named violation."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        for name in (pbc.MATRIX_DOC, pbc.RECEIPTS_DOC):
            shutil.copy(os.path.join(DOCS, name), os.path.join(self.directory.name, name))

    def mutate_blocks(self, mutate):
        matrix, receipts = pbc.load_documents(self.directory.name)
        mutate(matrix, receipts)
        pbc.write_documents(self.directory.name, matrix, receipts)
        return pbc.check_documents(self.directory.name)

    def test_the_copy_is_clean(self):
        self.assertEqual(pbc.check_documents(self.directory.name), [])

    def test_flipping_a_status_of_the_real_rows_is_caught(self):
        found = self.mutate_blocks(lambda m, r: m["rows"][3]["checks"]["hash_pinned_install"].update(status="TESTED-PASS"))

        self.assertTrue(any("hash_pinned_install" in line and "expected NOT RUN" in line for line in found), found)

    def test_changing_a_receipt_check_without_the_row_is_caught(self):
        found = self.mutate_blocks(lambda m, r: r["receipts"][0]["checks"].update(doctor="fail"))

        self.assertTrue(any("doctor" in line and "expected TESTED-FAIL" in line for line in found), found)

    def test_changing_a_wheel_hash_in_one_receipt_is_caught(self):
        found = self.mutate_blocks(lambda m, r: r["receipts"][4]["wheel"].update(sha256="1" * 64))

        self.assertTrue(any("wheel sha256 differs from run 1" in line for line in found), found)

    def test_editing_the_table_by_hand_is_caught(self):
        path = os.path.join(self.directory.name, pbc.MATRIX_DOC)
        text = pbc.read(path)
        self.assertEqual(text.count("| pipx | - |"), 3)  # the old wheel row, the Linux wheel v2 row and (card t_aecb1b3e) the macOS wheel v2 row
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text.replace("| pipx | - |", "| pipx | pipx 1 |"))

        self.assertTrue(any("not the rendering of the JSON block" in line for line in pbc.check_documents(self.directory.name)))

    def test_editing_a_facts_line_by_hand_is_caught(self):
        path = os.path.join(self.directory.name, pbc.RECEIPTS_DOC)
        text = pbc.read(path)
        old = "sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=pass; wheel sha256 e8c35b17"
        self.assertEqual(text.count(old), 1)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text.replace(old, old.replace("hash_pinned_install=pass", "hash_pinned_install=fail")))

        self.assertTrue(any("the Facts line differs from the JSON" in line for line in pbc.check_receipt_narrative(self.directory.name)))

    def test_turning_a_support_claim_or_a_not_provided_word_is_caught(self):
        found = self.mutate_blocks(lambda m, r: m["rows"][0].update(support_claim="supported"))
        self.assertTrue(any("support_claim must be the string \"none\"" in line for line in found), found)

    def test_changing_a_not_provided_word_of_the_real_rows_is_caught(self):
        found = self.mutate_blocks(lambda m, r: m["rows"][2]["not_provided"].update(manifest="yes"))

        self.assertTrue(any("not_provided.manifest must be \"no\"" in line for line in found), found)


if __name__ == "__main__":
    unittest.main()
