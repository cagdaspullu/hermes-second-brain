"""Path B checker rules for the wheel v2 record (WV2-13): wheel mapping, install_skill, current rows versus old wheel rows.

The fixture is synthetic and mixed: one old-wheel row (history) and wheel v2 rows. The unmutated fixture must be clean
first, so each negative test is about its own mutation. Standard library only.
"""

import copy
import unittest

from lifecycle import path_b_check as pbc

OLD = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
V2 = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
HOST = {"os": "Linux", "os_version": "6.8.0-147-generic", "arch": "x86_64"}
P1 = "P1-B-linux-x86_64-cp3.14.9-20261124"
NOT_PROVIDED = {"manifest": "no", "rollback_target": "no", "drift_detection": "no", "ownership_rule": "no"}
WHEEL_NAME = "hermes_second_brain-0.1.0-py3-none-any.whl"
HARNESS = {"verdict": "PASS", "exit_code": 0, "scenarios_passed": 10, "scenarios_total": 10, "report_sha256": "a" * 64,
           "cli_version": "second-brain 0.1.0"}
V2_PIP, V2_UV, V2_PIPX, OLD_PIP = "PB-T-v2-pip-cp3.14.9", "PB-T-v2-uv-cp3.14.9", "PB-T-v2-pipx-notrun", "PB-T-v1-pip-cp3.14.9"
PIPX_REASON = "pipx is absent: no executable and no module. Result not inferred."


def header(number, sha):
    return {"run": number, "date_utc": "2026-11-29", "operator": "default", "wheel": {"name": WHEEL_NAME, "sha256": sha},
            "script": {"name": "run.sh", "sha256": None}, "host": dict(HOST), "network_enforcement": "not enforced",
            "source": {"card": "t_ade3d1c2", "comment": 604}}


def receipt(receipt_id, run, sha, tool, cpython, checks, kind="path-b-run", reason=None, harness=None, version=None):
    ran = cpython is not None
    item = {"id": receipt_id, "kind": kind, "run": run, "os": HOST["os"], "os_version": HOST["os_version"], "arch": HOST["arch"],
            "wheel": {"name": WHEEL_NAME, "sha256": sha}, "tool": tool, "tool_version": version, "tool_location_class": "fixture",
            "cpython": cpython, "interpreter_path": "/usr/bin/python3" if ran else None, "pip": None,
            "sqlite": "3.53.1" if ran else None, "fts5": True if ran else None, "checks": dict(checks), "commands": ["cmd"],
            "observed": {"note": "seen"}, "not_run_reason": reason}
    if harness is not None:
        item["harness"] = dict(harness)
    return item


def cells(receipt_id, checks):
    names = pbc.WV2_CHECK_NAMES if pbc.INSTALL_SKILL in checks else pbc.CHECK_NAMES
    word = {"pass": "TESTED-PASS", "fail": "TESTED-FAIL", "not_run": "NOT RUN"}
    return {name: {"status": word[checks[name]], "receipt": receipt_id} for name in names}


def row(row_id, cpython, tool, version, receipt_id, checks, generation=None, reason="host skill loading is NOT RUN"):
    item = {"row_id": row_id, "os": HOST["os"], "os_version": HOST["os_version"], "arch": HOST["arch"], "cpython": cpython,
            "tool": tool, "tool_version": version, "checks": cells(receipt_id, checks), "not_provided": dict(NOT_PROVIDED),
            "host_skill_loading": {"status": "NOT RUN", "p1_handshake_cited_not_reused": P1}, "support_claim": "none",
            "latest_receipt": receipt_id, "evidence": [receipt_id], "not_run_reason": reason, "date_utc": "2026-11-29",
            "recorded_by": "sbimplementer (WV2-13)"}
    if generation:
        item["wheel_generation"] = generation
    return item


PASS6 = {name: "pass" for name in pbc.CHECK_NAMES}
PASS7 = {name: "pass" for name in pbc.WV2_CHECK_NAMES}
UV7 = dict(PASS7, hash_pinned_install="not_run", skill_manual_copy="not_run")
NOT_RUN7 = {name: "not_run" for name in pbc.WV2_CHECK_NAMES}


def fixture():
    receipts = {"schema_version": 1, "runs": [header(1, OLD), header(2, V2)], "receipts": [
        receipt(OLD_PIP, 1, OLD, "pip", "3.14.9", PASS6, version="pip 26.2.2"),
        receipt(V2_PIP, 2, V2, "pip", "3.14.9", PASS7, harness=HARNESS, version="pip 26.2.2"),
        receipt(V2_UV, 2, V2, "uv", "3.14.9", UV7, harness=HARNESS, version="uv 0.13.5"),
        receipt(V2_PIPX, 2, V2, "pipx", None, NOT_RUN7, kind="path-b-not-run", reason=PIPX_REASON),
    ]}
    matrix = {"schema_version": 1, "rows": [
        row("pathb-linux-x86_64-cp3.14.9-pip", "3.14.9", "pip", "pip 26.2.2", OLD_PIP, PASS6, "old wheel"),
        row("pathb-linux-x86_64-cp3.14.9-pip-wv2", "3.14.9", "pip", "pip 26.2.2", V2_PIP, PASS7, "wheel v2"),
        row("pathb-linux-x86_64-cp3.14.9-uv-wv2", "3.14.9", "uv", "uv 0.13.5", V2_UV, UV7, "wheel v2"),
        row("pathb-linux-x86_64-none-pipx-wv2", None, "pipx", None, V2_PIPX, NOT_RUN7, "wheel v2", "host skill loading is NOT RUN. " + PIPX_REASON),
    ]}
    return matrix, receipts


class MappingTest(unittest.TestCase):
    def test_the_wheel_constant_is_a_mapping_of_known_hashes_to_labels(self):
        # REL-5: the wheel v3 / README bundle joins the mapping (wheel v2 and old wheel stay as history)
        self.assertEqual(pbc.PB1_WHEEL_SHA256, {OLD: "old wheel", V2: "wheel v2",
                                                "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896": "wheel v3"})

    def test_install_skill_is_a_check_name_only_of_the_wheel_v2_set(self):
        self.assertNotIn("install_skill", pbc.CHECK_NAMES)
        self.assertEqual(pbc.WV2_CHECK_NAMES, pbc.CHECK_NAMES + ("install_skill",))
        self.assertIn("skill_manual_copy", pbc.WV2_CHECK_NAMES)


class V2RuleTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = fixture()

    def found(self, *needles):
        problems = pbc.check(self.matrix, self.receipts)
        for needle in needles:
            self.assertTrue(any(needle in line for line in problems), "no violation naming %r in %r" % (needle, problems))
        return problems

    def rec(self, receipt_id):
        return next(item for item in self.receipts["receipts"] if item["id"] == receipt_id)

    def row(self, row_id):
        return next(item for item in self.matrix["rows"] if item["row_id"] == row_id)

    def test_the_mixed_fixture_is_clean_so_every_negative_test_is_about_its_own_mutation(self):
        self.assertEqual(pbc.check(self.matrix, self.receipts), [])

    def test_an_install_skill_pass_without_a_harness_report_digest_is_caught(self):
        del self.rec(V2_PIP)["harness"]["report_sha256"]
        self.found("install_skill", "digest")

    def test_an_install_skill_pass_with_a_short_or_blank_digest_is_caught(self):
        self.rec(V2_PIP)["harness"]["report_sha256"] = "abc"
        self.found("install_skill", "digest")

    def test_an_install_skill_pass_without_any_harness_block_is_caught(self):
        del self.rec(V2_UV)["harness"]
        self.found("install_skill")

    def test_an_install_skill_pass_from_an_incomplete_harness_run_is_caught(self):
        self.rec(V2_PIP)["harness"]["verdict"] = "INCOMPLETE"
        self.found("install_skill", "INCOMPLETE")

    def test_an_install_skill_pass_from_a_failed_harness_run_is_caught(self):
        self.rec(V2_PIP)["harness"]["verdict"] = "FAIL"
        self.found("install_skill")

    def test_an_install_skill_fail_needs_a_fail_verdict(self):
        self.rec(V2_PIP)["checks"]["install_skill"] = "fail"
        self.found("install_skill")

    def test_an_old_wheel_receipt_that_claims_install_skill_is_caught(self):
        self.rec(OLD_PIP)["checks"]["install_skill"] = "pass"
        self.found("install_skill", "old wheel")

    def test_an_old_wheel_row_with_an_install_skill_cell_is_caught(self):
        self.row("pathb-linux-x86_64-cp3.14.9-pip")["checks"]["install_skill"] = {"status": "TESTED-PASS", "receipt": OLD_PIP}
        self.found("install_skill")

    def test_a_wheel_v2_receipt_without_the_install_skill_check_is_caught(self):
        del self.rec(V2_PIP)["checks"]["install_skill"]
        self.found("install_skill")

    def test_a_wheel_v2_row_without_the_install_skill_cell_is_caught(self):
        del self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2")["checks"]["install_skill"]
        self.found("install_skill")

    def test_a_wheel_hash_outside_the_mapping_is_caught_in_a_receipt_and_in_a_header(self):
        self.rec(V2_PIP)["wheel"]["sha256"] = "f" * 64
        self.found("mapping")
        self.setUp()
        self.receipts["runs"][1]["wheel"]["sha256"] = "f" * 64
        self.found("mapping")

    def test_a_wheel_v2_row_citing_an_old_wheel_receipt_as_latest_is_caught(self):
        self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2").update(latest_receipt=OLD_PIP, evidence=[OLD_PIP])
        self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2")["checks"] = cells(OLD_PIP, PASS6)
        self.found("wheel v2", "old wheel")

    def test_a_row_labelled_old_wheel_whose_latest_receipt_is_wheel_v2_is_caught(self):
        self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2")["wheel_generation"] = "old wheel"
        self.found("wheel_generation")

    def test_a_row_that_claims_support_is_caught_in_a_wheel_v2_row(self):
        self.row("pathb-linux-x86_64-cp3.14.9-uv-wv2")["support_claim"] = "supported"
        self.found("support_claim")

    def test_a_pass_cell_without_a_receipt_is_caught_in_a_wheel_v2_row(self):
        self.row("pathb-linux-x86_64-cp3.14.9-uv-wv2")["checks"]["install_skill"]["receipt"] = None
        self.found("without a receipt")

    def test_a_wheel_v2_row_id_without_the_wv2_suffix_is_caught(self):
        self.row("pathb-linux-x86_64-cp3.14.9-uv-wv2")["row_id"] = "pathb-linux-x86_64-cp3.14.9-uv"
        self.found("row_id")

    def test_the_old_row_and_the_wheel_v2_row_of_one_tool_do_not_share_evidence(self):
        self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2")["evidence"] = [V2_PIP, OLD_PIP]
        self.found("evidence")

    def test_a_cell_of_the_wheel_v2_row_cannot_cite_the_old_receipt(self):
        self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2")["checks"]["install_skill"]["receipt"] = OLD_PIP
        self.found("latest receipt")

    def test_the_wheel_v2_pass_of_one_tool_does_not_stand_for_another_tool(self):
        self.row("pathb-linux-x86_64-cp3.14.9-uv-wv2")["checks"]["install_skill"]["receipt"] = V2_PIP
        self.found("latest receipt")

    def test_uv_hash_pinned_cells_stay_not_run_and_cannot_become_a_pass(self):
        self.row("pathb-linux-x86_64-cp3.14.9-uv-wv2")["checks"]["hash_pinned_install"]["status"] = "TESTED-PASS"
        self.found("hash_pinned_install")

    def test_host_skill_loading_stays_not_run_in_a_wheel_v2_row(self):
        self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2")["host_skill_loading"]["status"] = "P1-B-PASS"
        self.found("host_skill_loading")

    def test_a_sandbox_interpreter_is_never_a_wheel_v2_row(self):
        self.rec(V2_PIP)["cpython"] = "3.11.18"
        self.row("pathb-linux-x86_64-cp3.14.9-pip-wv2")["cpython"] = "3.11.18"
        self.found("3.11")


class RenderTest(unittest.TestCase):
    def test_the_current_table_shows_only_wheel_v2_rows_with_the_install_skill_column(self):
        matrix, _ = fixture()
        lines = pbc.render_table(matrix, pbc.WHEEL_V2).splitlines()
        self.assertIn("Install skill", lines[0])
        self.assertEqual(len(lines), 2 + 3)
        self.assertTrue(all("-wv2" in line for line in lines[2:]))

    def test_the_history_table_shows_only_old_wheel_rows_without_install_skill(self):
        matrix, _ = fixture()
        lines = pbc.render_table(matrix, pbc.OLD_WHEEL).splitlines()
        self.assertNotIn("Install skill", lines[0])
        self.assertEqual(len(lines), 2 + 1)
        self.assertIn("pathb-linux-x86_64-cp3.14.9-pip", lines[2])
        self.assertNotIn("-wv2", lines[2])

    def test_the_facts_line_of_a_wheel_v2_receipt_lists_install_skill(self):
        matrix, receipts = fixture()
        line = pbc.render_fact_line(receipts["receipts"][1], receipts["runs"][1])
        self.assertIn("install_skill=pass", line)
        self.assertIn(V2, line)
        old = pbc.render_fact_line(receipts["receipts"][0], receipts["runs"][0])
        self.assertNotIn("install_skill", old)


if __name__ == "__main__":
    unittest.main()
