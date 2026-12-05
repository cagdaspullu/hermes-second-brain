"""The Path B checker enforces its rules (PB-3).

The checker `lifecycle.path_b_check` compares the rows of `docs/lifecycle/SUPPORT_MATRIX.md` section 9 with the receipts of
`docs/lifecycle/RECORDED_HOST_RESULTS.md` section 9. These tests use a small synthetic fixture (not the real documents), so
each negative test mutates one fact and requires the checker to name the exact rule that broke; a test cannot pass for an
unrelated reason, because the unmutated fixture must be clean first. Standard library only.
"""

import copy
import os
import tempfile
import unittest

from lifecycle import path_b_check as pbc

HOST = {"os": "Linux", "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic", "arch": "x86_64"}
WHEEL = {"name": "hermes_second_brain-0.1.0-py3-none-any.whl",
         "sha256": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"}
P1_HANDSHAKE = "P1-B-linux-x86_64-cp3.14.9-20261124"
R_PIP, R_UV, R_PIPX, R_FAILED = "PB-T-pip-cp3.14.9", "PB-T-uv-cp3.14.9", "PB-T-pipx-notrun", "PB-T-pip-cp3.12.3"
PASS6 = {name: "pass" for name in pbc.CHECK_NAMES}
NOT_RUN6 = {name: "not_run" for name in pbc.CHECK_NAMES}
UV_CHECKS = dict(PASS6, hash_pinned_install="not_run", skill_manual_copy="not_run")
FAILED_CHECKS = dict(NOT_RUN6, install="fail")
NOT_PROVIDED = {"manifest": "no", "rollback_target": "no", "drift_detection": "no", "ownership_rule": "no"}
PIPX_REASON = "pipx is not obtainable: no executable, no module, no local wheelhouse. Result not inferred."


def run_header():
    return {"run": 1, "date_utc": "2026-11-28T20:52:28Z", "operator": "default (trusted orchestrator)", "wheel": dict(WHEEL),
            "script": {"name": "pb2_host_l.sh", "sha256": "6" * 64}, "host": dict(HOST), "network_enforcement": "not enforced",
            "network_enforcement_detail": "unshare failed; flags only", "source": {"card": "t_8d621bdd", "comment": 551}}


def receipt(receipt_id, tool, cpython, checks, kind="path-b-run", reason=None, tool_version=None):
    ran = cpython is not None
    return {"id": receipt_id, "kind": kind, "run": 1, "os": HOST["os"], "os_version": HOST["os_version"], "arch": HOST["arch"],
            "wheel": dict(WHEEL), "tool": tool, "tool_version": tool_version, "tool_location_class": "test fixture",
            "cpython": cpython, "interpreter_path": "/usr/bin/python3" if ran else None, "pip": None,
            "sqlite": "3.45.1" if ran else None, "fts5": True if ran else None, "checks": dict(checks),
            "commands": ["a command"], "observed": {"note": "an observation"}, "not_run_reason": reason}


def cells(receipt_id, statuses):
    return {name: {"status": status, "receipt": receipt_id} for name, status in zip(pbc.CHECK_NAMES, statuses)}


def row(row_id, cpython, tool, tool_version, receipt_id, statuses, reason="host skill loading is NOT RUN"):
    return {"row_id": row_id, "os": HOST["os"], "os_version": HOST["os_version"], "arch": HOST["arch"], "cpython": cpython,
            "tool": tool, "tool_version": tool_version, "checks": cells(receipt_id, statuses), "not_provided": dict(NOT_PROVIDED),
            "host_skill_loading": {"status": "NOT RUN", "p1_handshake_cited_not_reused": P1_HANDSHAKE},
            "support_claim": "none", "latest_receipt": receipt_id, "evidence": [receipt_id], "not_run_reason": reason,
            "date_utc": "2026-11-28T20:52:28Z", "recorded_by": "sbimplementer (PB-3)"}


def fixture():
    receipts = {"schema_version": 1, "runs": [run_header()], "receipts": [
        receipt(R_PIP, "pip", "3.14.9", PASS6, tool_version="pip 26.2.2"),
        receipt(R_UV, "uv", "3.14.9", UV_CHECKS, tool_version="uv 0.13.5"),
        receipt(R_PIPX, "pipx", None, NOT_RUN6, kind="path-b-not-run", reason=PIPX_REASON),
        receipt(R_FAILED, "pip", "3.12.3", FAILED_CHECKS, tool_version="pip 24.0"),
    ]}
    matrix = {"schema_version": 1, "rows": [
        row("pathb-linux-x86_64-cp3.14.9-pip", "3.14.9", "pip", "pip 26.2.2", R_PIP, ["TESTED-PASS"] * 6),
        row("pathb-linux-x86_64-cp3.14.9-uv", "3.14.9", "uv", "uv 0.13.5", R_UV,
            ["TESTED-PASS", "TESTED-PASS", "TESTED-PASS", "NOT RUN", "TESTED-PASS", "NOT RUN"]),
        row("pathb-linux-x86_64-none-pipx", None, "pipx", None, R_PIPX, ["NOT RUN"] * 6, reason="host skill loading is NOT RUN. " + PIPX_REASON),
        row("pathb-linux-x86_64-cp3.12.3-pip", "3.12.3", "pip", "pip 24.0", R_FAILED,
            ["TESTED-FAIL", "NOT RUN", "NOT RUN", "NOT RUN", "NOT RUN", "NOT RUN"]),
    ]}
    return matrix, receipts


def row_of(matrix, row_id):
    return next(item for item in matrix["rows"] if item["row_id"] == row_id)


def receipt_of(receipts, receipt_id):
    return next(item for item in receipts["receipts"] if item["id"] == receipt_id)


PIP_ROW = "pathb-linux-x86_64-cp3.14.9-pip"
UV_ROW = "pathb-linux-x86_64-cp3.14.9-uv"
PIPX_ROW = "pathb-linux-x86_64-none-pipx"
FAILED_ROW = "pathb-linux-x86_64-cp3.12.3-pip"


class CheckerRulesTest(unittest.TestCase):
    def violations(self, mutate):
        matrix, receipts = fixture()
        mutate(matrix, receipts)
        return pbc.check(matrix, receipts)

    def assertCaught(self, mutate, fragment):
        found = self.violations(mutate)
        self.assertTrue(any(fragment in line for line in found), "expected a violation containing %r, got %r" % (fragment, found))

    def test_the_unmutated_fixture_is_clean_so_every_negative_test_below_is_about_its_own_mutation(self):
        self.assertEqual(pbc.check(*fixture()), [])

    def test_the_pb1_wheel_hash_and_the_fixed_texts_are_the_recorded_ones(self):
        # REL-5: the wheel v3 / README bundle joins the mapping; the wheel v2 (97b29bff...) and the old wheel stay as history
        self.assertEqual(pbc.PB1_WHEEL_SHA256, {WHEEL["sha256"]: "old wheel",
                                                "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d": "wheel v2",
                                                "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896": "wheel v3"})
        self.assertEqual(pbc.CURRENT_WHEEL, "wheel v3")
        self.assertEqual(pbc.NOT_PROVIDED, NOT_PROVIDED)
        self.assertEqual(pbc.CHECK_NAMES, ("install", "version", "doctor", "hash_pinned_install", "uninstall", "skill_manual_copy"))
        self.assertEqual(pbc.REQUIRED_CHECKS, ("install", "version", "doctor"))

    # TESTED-PASS / TESTED-FAIL / NOT RUN come from the receipt of the same tool, OS, arch and CPython
    def test_a_tested_pass_flipped_to_tested_fail_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"]["doctor"].update(status="TESTED-FAIL"), "expected TESTED-PASS")

    def test_a_not_run_check_turned_into_a_tested_pass_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, UV_ROW)["checks"]["hash_pinned_install"].update(status="TESTED-PASS"), "expected NOT RUN")
        self.assertCaught(lambda m, r: row_of(m, UV_ROW)["checks"]["skill_manual_copy"].update(status="TESTED-PASS"), "expected NOT RUN")

    def test_a_tested_pass_hidden_as_not_run_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"]["uninstall"].update(status="NOT RUN"), "expected TESTED-PASS")

    def test_a_tested_fail_without_a_fail_receipt_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, UV_ROW)["checks"]["install"].update(status="TESTED-FAIL"), "expected TESTED-PASS")
        self.assertCaught(lambda m, r: row_of(m, UV_ROW)["checks"]["hash_pinned_install"].update(status="TESTED-FAIL"), "expected NOT RUN")

    def test_a_fail_receipt_cannot_be_shown_as_a_pass_or_as_not_run(self):
        self.assertCaught(lambda m, r: row_of(m, FAILED_ROW)["checks"]["install"].update(status="TESTED-PASS"), "expected TESTED-FAIL")
        self.assertCaught(lambda m, r: row_of(m, FAILED_ROW)["checks"]["install"].update(status="NOT RUN"), "expected TESTED-FAIL")

    def test_a_status_outside_the_three_words_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"]["install"].update(status="PASS"), "is not one of")

    def test_a_pass_cannot_come_from_a_run_with_a_failed_required_check(self):
        for required in pbc.REQUIRED_CHECKS:
            def mutate(matrix, receipts, required=required):
                receipt_of(receipts, R_PIP)["checks"][required] = "fail"
                row_of(matrix, PIP_ROW)["checks"][required]["status"] = "TESTED-FAIL"
            with self.subTest(required=required):
                found = self.violations(mutate)
                self.assertTrue(any("uninstall" in line and "expected NOT RUN" in line for line in found), found)

    def test_a_failed_optional_check_does_not_turn_the_other_passes_into_not_run(self):
        def mutate(matrix, receipts):
            receipt_of(receipts, R_PIP)["checks"]["skill_manual_copy"] = "fail"
            row_of(matrix, PIP_ROW)["checks"]["skill_manual_copy"]["status"] = "TESTED-FAIL"
        self.assertEqual(self.violations(mutate), [])

    def test_a_cell_citing_a_receipt_of_another_tool_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, UV_ROW)["checks"]["skill_manual_copy"].update(status="TESTED-PASS", receipt=R_PIP),
                          "does not describe this row")

    def test_a_cell_citing_a_receipt_of_another_cpython_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"]["install"].update(receipt=R_FAILED), "does not describe this row")

    def test_a_cell_citing_a_receipt_of_another_os_or_arch_is_caught(self):
        def other_arch(matrix, receipts):
            receipt_of(receipts, R_PIP)["arch"] = "arm64"
        self.assertCaught(other_arch, "does not describe this row")

        def other_os(matrix, receipts):
            row_of(matrix, PIP_ROW)["os"] = "macOS"
        self.assertCaught(other_os, "does not describe this row")

    def test_a_cell_citing_an_unknown_receipt_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"]["install"].update(receipt="PB-T-nothing"), "unknown receipt PB-T-nothing")

    def test_a_cell_without_a_receipt_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"]["install"].update(receipt=None), "without a receipt")

    def test_a_missing_check_cell_or_an_extra_one_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"].pop("doctor"), "checks must be exactly")
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["checks"].update(extra={"status": "NOT RUN", "receipt": R_PIP}), "checks must be exactly")

    def test_a_not_run_cell_needs_a_reason(self):
        for reason in ("", "   ", None):
            with self.subTest(reason=reason):
                self.assertCaught(lambda m, r, reason=reason: row_of(m, UV_ROW).update(not_run_reason=reason), "not_run_reason must say why")

    def test_a_not_run_row_carries_the_receipts_own_reason(self):
        self.assertCaught(lambda m, r: row_of(m, PIPX_ROW).update(not_run_reason="host skill loading is NOT RUN"),
                          "must contain the not_run_reason of %s" % R_PIPX)

    # rows and receipts belong together
    def test_a_receipt_without_a_row_is_caught(self):
        self.assertCaught(lambda m, r: m["rows"].remove(row_of(m, UV_ROW)), "no row for receipt %s" % R_UV)

    def test_a_row_without_a_receipt_is_caught(self):
        def mutate(matrix, receipts):
            receipts["receipts"].remove(receipt_of(receipts, R_UV))
        found = self.violations(mutate)
        self.assertTrue(any("unknown receipt %s" % R_UV in line for line in found), found)
        self.assertTrue(any("row has no receipt of its own" in line for line in found), found)

    def test_an_unknown_latest_receipt_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(latest_receipt="PB-T-nothing"), "unknown receipt PB-T-nothing")

    def test_a_latest_receipt_outside_the_evidence_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(evidence=[]), "evidence must list exactly the receipts of this row")

    def test_evidence_from_another_row_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["evidence"].append(R_UV), "evidence must list exactly the receipts of this row")

    def test_an_unknown_receipt_in_the_evidence_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["evidence"].append("PB-T-nothing"), "unknown receipt PB-T-nothing")

    def test_a_latest_receipt_that_is_not_the_latest_run_is_caught(self):
        def mutate(matrix, receipts):
            older = receipt_of(receipts, R_PIP)
            newer = copy.deepcopy(older)
            newer["id"] = "PB-T-pip-cp3.14.9-run2"
            newer["run"] = 2
            receipts["runs"].append(dict(run_header(), run=2))
            receipts["receipts"].append(newer)
            row_of(matrix, PIP_ROW)["evidence"] = [R_PIP, newer["id"]]
        self.assertCaught(mutate, "is not the latest receipt")

    def test_a_duplicate_receipt_id_or_row_id_is_caught(self):
        self.assertCaught(lambda m, r: r["receipts"].append(copy.deepcopy(receipt_of(r, R_PIP))), "receipt id %s is not unique" % R_PIP)
        self.assertCaught(lambda m, r: m["rows"].append(copy.deepcopy(row_of(m, PIP_ROW))), "row id %s is not unique" % PIP_ROW)

    def test_a_row_id_that_does_not_follow_the_pattern_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(row_id="pathb-linux-x86_64-cp3.14.9-uv-copy"), "row_id must be")
        self.assertCaught(lambda m, r: row_of(m, PIPX_ROW).update(row_id="pathb-linux-x86_64-cp-none-pipx"), "row_id must be")

    # kinds, tools and states
    def test_an_unknown_receipt_kind_is_caught(self):
        for kind in ("sandbox", "lifecycle-gate", "path-b-guess", None):
            with self.subTest(kind=kind):
                self.assertCaught(lambda m, r, kind=kind: receipt_of(r, R_PIP).update(kind=kind), "unknown kind")

    def test_an_unknown_tool_or_a_tool_mismatch_between_row_and_receipt_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_PIP).update(tool="poetry"), "unknown tool")
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(tool="poetry"), "unknown tool")

    def test_a_receipt_state_outside_pass_fail_not_run_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_PIP)["checks"].update(install="passed"), "has state 'passed'")

    def test_a_receipt_with_missing_or_extra_checks_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_PIP)["checks"].pop("doctor"), "checks must be exactly")
        self.assertCaught(lambda m, r: receipt_of(r, R_PIP)["checks"].update(extra="pass"), "checks must be exactly")

    def test_a_not_run_receipt_cannot_record_a_pass_or_lack_its_reason(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_PIPX)["checks"].update(install="pass"), "must record every check as not_run")
        self.assertCaught(lambda m, r: receipt_of(r, R_PIPX).update(not_run_reason=None), "must carry a not_run_reason")
        self.assertCaught(lambda m, r: receipt_of(r, R_PIPX).update(not_run_reason="  "), "must carry a not_run_reason")
        self.assertCaught(lambda m, r: receipt_of(r, R_PIPX).update(cpython="3.14.9"), "must not name an interpreter")

    def test_a_run_receipt_needs_an_interpreter_and_no_not_run_reason(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_PIP).update(cpython=None), "must name its CPython")
        self.assertCaught(lambda m, r: receipt_of(r, R_PIP).update(not_run_reason="because"), "must not carry a not_run_reason")

    # the sandbox is never evidence
    def test_a_sandbox_interpreter_can_never_be_a_row(self):
        def mutate(matrix, receipts):
            row_of(matrix, PIP_ROW).update(cpython="3.11.18", row_id="pathb-linux-x86_64-cp3.11.18-pip")
            receipt_of(receipts, R_PIP)["cpython"] = "3.11.18"
        found = self.violations(mutate)
        self.assertTrue(any("a sandbox interpreter (CPython 3.11) is never a Path B row" in line for line in found), found)
        self.assertTrue(any("never host evidence" in line for line in found), found)

    def test_a_sandbox_cpython_in_a_receipt_alone_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_FAILED).update(cpython="3.11.18"), "never host evidence")

    # fixed texts
    def test_support_claim_must_be_the_string_none(self):
        for value in ("supported", "None", "none ", None, False, ""):
            with self.subTest(value=value):
                self.assertCaught(lambda m, r, value=value: row_of(m, PIP_ROW).update(support_claim=value), "support_claim must be the string \"none\"")

    def test_a_missing_support_claim_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).pop("support_claim"), "missing keys")

    def test_each_not_provided_value_is_fixed(self):
        for key in NOT_PROVIDED:
            with self.subTest(key=key):
                self.assertCaught(lambda m, r, key=key: row_of(m, PIP_ROW)["not_provided"].update({key: "yes"}), "not_provided.%s must be \"no\"" % key)
                self.assertCaught(lambda m, r, key=key: row_of(m, PIP_ROW)["not_provided"].pop(key), "not_provided must have exactly the keys")

    def test_an_extra_not_provided_key_or_a_changed_type_is_caught(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["not_provided"].update(signing="no"), "not_provided must have exactly the keys")
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(not_provided="no"), "not_provided must have exactly the keys")

    def test_host_skill_loading_is_not_run_for_every_path_b_row(self):
        for value in ({"status": "P1-B-PASS"}, {"status": "TESTED-PASS"}, "NOT RUN", {}):
            with self.subTest(value=value):
                self.assertCaught(lambda m, r, value=value: row_of(m, PIP_ROW).update(host_skill_loading=value), "host_skill_loading must be NOT RUN")

    def test_host_skill_loading_cites_the_p1_handshake_and_does_not_reuse_it(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW)["host_skill_loading"].update(p1_handshake_cited_not_reused="P1-B-other"),
                          "must cite %s" % P1_HANDSHAKE)

    def test_row_facts_must_equal_the_latest_receipt(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(tool_version="pip 99"), "tool_version")
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(os_version="Plan 9"), "os_version")
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(date_utc="2026-01-01T00:00:00Z"), "date_utc")

    def test_a_row_must_say_who_recorded_it(self):
        self.assertCaught(lambda m, r: row_of(m, PIP_ROW).update(recorded_by=""), "recorded_by")

    # wheel hash
    def test_one_receipt_with_another_wheel_hash_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_UV)["wheel"].update(sha256="0" * 64), "receipt %s: wheel sha256 differs from run 1" % R_UV)

    def test_a_run_header_with_another_wheel_hash_is_caught(self):
        self.assertCaught(lambda m, r: r["runs"][0]["wheel"].update(sha256="0" * 64), "is not in the known wheel mapping")

    def test_all_receipts_and_the_header_moved_together_still_differ_from_pb1(self):
        def mutate(matrix, receipts):
            receipts["runs"][0]["wheel"]["sha256"] = "0" * 64
            for item in receipts["receipts"]:
                item["wheel"]["sha256"] = "0" * 64
        self.assertCaught(mutate, "is not in the known wheel mapping")

    def test_a_receipt_without_a_wheel_or_with_another_wheel_name_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_UV).pop("wheel"), "missing keys")
        self.assertCaught(lambda m, r: receipt_of(r, R_UV)["wheel"].update(name="other.whl"), "wheel name differs")

    def test_a_receipt_of_an_unknown_run_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_UV).update(run=7), "unknown run 7")

    def test_a_receipt_whose_host_differs_from_its_run_is_caught(self):
        self.assertCaught(lambda m, r: receipt_of(r, R_UV).update(os_version="other"), "differs from the host of run 1")

    def test_a_run_header_must_state_how_the_network_was_handled(self):
        self.assertCaught(lambda m, r: r["runs"][0].update(network_enforcement="trust me"), "network_enforcement")

    def test_schema_version_must_be_1_in_both_blocks(self):
        self.assertCaught(lambda m, r: m.update(schema_version=2), "schema_version must be 1")
        self.assertCaught(lambda m, r: r.update(schema_version=2), "schema_version must be 1")

    def test_a_row_missing_a_key_is_named_not_a_crash(self):
        for key in pbc.ROW_KEYS:
            with self.subTest(key=key):
                self.assertCaught(lambda m, r, key=key: row_of(m, PIP_ROW).pop(key), "missing keys")

    def test_a_receipt_missing_a_key_is_named_not_a_crash(self):
        for key in pbc.RECEIPT_KEYS:
            with self.subTest(key=key):
                self.assertCaught(lambda m, r, key=key: receipt_of(r, R_PIP).pop(key), "missing keys")


class RenderingTest(unittest.TestCase):
    def test_the_table_has_one_line_per_row_and_shows_status_claim_and_not_provided(self):
        matrix, _ = fixture()
        lines = pbc.render_table(matrix, pbc.OLD_WHEEL).splitlines()

        self.assertEqual(len(lines), 2 + len(matrix["rows"]))
        self.assertIn("Support claim", lines[0])
        self.assertIn("Not provided", lines[0])
        self.assertIn("| `pathb-linux-x86_64-cp3.14.9-pip` |", lines[2])
        self.assertIn("TESTED-PASS", lines[2])
        self.assertIn("manifest: no", lines[2])
        self.assertIn("| none |", lines[2])
        self.assertIn("TESTED-FAIL", lines[5])

    def test_the_facts_line_is_derived_from_the_json(self):
        _, receipts = fixture()
        run = receipts["runs"][0]
        line = pbc.render_fact_line(receipt_of(receipts, R_PIP), run)

        self.assertTrue(line.startswith("Facts: run 1; Linux x86_64; pip 26.2.2; CPython 3.14.9;"))
        self.assertIn("install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=pass", line)
        self.assertIn("wheel sha256 " + WHEEL["sha256"], line)
        self.assertIn("network not enforced", line)
        self.assertIn("source t_8d621bdd comment 551", line)
        self.assertEqual(line.count("\n"), 0)

    def test_the_facts_line_of_a_not_run_receipt_says_not_run_and_the_reason(self):
        _, receipts = fixture()
        line = pbc.render_fact_line(receipt_of(receipts, R_PIPX), receipts["runs"][0])

        self.assertTrue(line.startswith("Facts: NOT RUN; pipx; Linux x86_64;"))
        self.assertIn(PIPX_REASON, line)
        self.assertNotIn("=pass", line)


def write_documents(directory, matrix, receipts):
    """Write minimal copies of the two documents (heading, one json block, markers, one section per receipt)."""
    matrix_text = "# m\n\n## 1. a\n\ntext\n\n%s\n\nprose\n\n```json\n%s```\n\n### 9.2 Table\n\n%s\n%s\n%s\n\n### 9.2a History of the wheel v2\n\n%s\n%s\n%s\n\n### 9.3 History\n\n%s\n%s\n%s\n\n### 9.4 Tail\n" % (
        pbc.MATRIX_HEADING, pbc.dump_json(matrix), pbc.TABLE_BEGIN, pbc.render_table(matrix, pbc.CURRENT_WHEEL), pbc.TABLE_END,
        pbc.HISTORY_V2_TABLE_BEGIN, pbc.render_table(matrix, pbc.WHEEL_V2), pbc.HISTORY_V2_TABLE_END,
        pbc.HISTORY_TABLE_BEGIN, pbc.render_table(matrix, pbc.OLD_WHEEL), pbc.HISTORY_TABLE_END)
    sections = "".join("\n### %s (old wheel)\n\n%s\n\nwheel_generation: old wheel\n\nhost receipt\n" % (item["id"], pbc.render_fact_line(item, receipts["runs"][0])) for item in receipts["receipts"])
    receipts_text = "# r\n\n## 1. a\n\ntext\n\n%s\n\n```json\n%s```\n%s\n## 10. After\n\ntext\n" % (pbc.RECEIPTS_HEADING, pbc.dump_json(receipts), sections)
    with open(os.path.join(directory, pbc.MATRIX_DOC), "w", encoding="utf-8") as stream:
        stream.write(matrix_text)
    with open(os.path.join(directory, pbc.RECEIPTS_DOC), "w", encoding="utf-8") as stream:
        stream.write(receipts_text)


class DocumentTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        write_documents(self.directory.name, *fixture())

    def path(self, name):
        return os.path.join(self.directory.name, name)

    def edit(self, name, old, new, count=1):
        text = pbc.read(self.path(name))
        self.assertEqual(text.count(old), count, "the mutation target %r must occur %d time(s)" % (old, count))
        with open(self.path(name), "w", encoding="utf-8") as stream:
            stream.write(text.replace(old, new))

    def test_the_synthetic_documents_are_clean(self):
        self.assertEqual(pbc.check_documents(self.directory.name), [])
        self.assertEqual(pbc.check_receipt_narrative(self.directory.name), [])

    def test_load_documents_returns_both_blocks(self):
        matrix, receipts = pbc.load_documents(self.directory.name)

        self.assertEqual((matrix, receipts), fixture())

    def test_an_edited_table_cell_is_caught(self):
        self.edit(pbc.MATRIX_DOC, "| TESTED-FAIL |", "| TESTED-PASS |")

        self.assertTrue(any("not the rendering of the JSON block" in line for line in pbc.check_documents(self.directory.name)))

    def test_an_edited_table_row_id_or_claim_is_caught(self):
        self.edit(pbc.MATRIX_DOC, "| none | `PB-T-pip-cp3.14.9` |", "| supported | `PB-T-pip-cp3.14.9` |")

        self.assertTrue(any("not the rendering of the JSON block" in line for line in pbc.check_documents(self.directory.name)))

    def test_a_json_change_without_the_table_is_caught(self):
        self.edit(pbc.MATRIX_DOC, '"status": "TESTED-FAIL"', '"status": "NOT RUN"')

        self.assertTrue(any("not the rendering of the JSON block" in line for line in pbc.check_documents(self.directory.name)))

    def test_missing_table_markers_are_caught(self):
        self.edit(pbc.MATRIX_DOC, pbc.TABLE_END, "")

        self.assertTrue(any("markers are missing" in line for line in pbc.check_documents(self.directory.name)))

    def test_an_edited_facts_line_is_caught(self):
        self.edit(pbc.RECEIPTS_DOC, "install=pass, version=pass, doctor=pass, hash_pinned_install=pass", "install=pass, version=pass, doctor=pass, hash_pinned_install=fail")

        self.assertTrue(any("the Facts line differs from the JSON" in line for line in pbc.check_receipt_narrative(self.directory.name)))

    def test_a_missing_receipt_section_is_caught(self):
        self.edit(pbc.RECEIPTS_DOC, "\n### %s (old wheel)\n" % R_UV, "\n### other\n")

        self.assertIn("no section for receipt %s" % R_UV, pbc.check_receipt_narrative(self.directory.name))

    def test_a_facts_line_in_another_receipts_section_is_caught(self):
        first, second = [pbc.render_fact_line(item, fixture()[1]["runs"][0]) for item in fixture()[1]["receipts"][:2]]
        self.edit(pbc.RECEIPTS_DOC, first, "TEMP")
        self.edit(pbc.RECEIPTS_DOC, second, first)
        self.edit(pbc.RECEIPTS_DOC, "TEMP", second)

        self.assertEqual(len(pbc.check_receipt_narrative(self.directory.name)), 2)

    def test_a_missing_heading_is_a_document_error(self):
        self.edit(pbc.MATRIX_DOC, pbc.MATRIX_HEADING, "## 9. Something else")

        with self.assertRaises(pbc.DocumentError):
            pbc.load_documents(self.directory.name)

    def test_a_duplicated_heading_is_a_document_error(self):
        self.edit(pbc.RECEIPTS_DOC, "## 10. After", pbc.RECEIPTS_HEADING)

        with self.assertRaises(pbc.DocumentError):
            pbc.load_documents(self.directory.name)

    def test_two_json_blocks_are_a_document_error(self):
        self.edit(pbc.MATRIX_DOC, "### 9.4 Tail", "```json\n{}\n```\n\n### 9.4 Tail")

        with self.assertRaises(pbc.DocumentError):
            pbc.load_documents(self.directory.name)

    def test_no_json_block_is_a_document_error(self):
        self.edit(pbc.RECEIPTS_DOC, "```json", "```text")

        with self.assertRaises(pbc.DocumentError):
            pbc.load_documents(self.directory.name)

    def test_invalid_json_is_a_document_error(self):
        self.edit(pbc.MATRIX_DOC, '"schema_version": 1,', '"schema_version": 1')

        with self.assertRaises(pbc.DocumentError):
            pbc.load_documents(self.directory.name)

    def test_a_json_block_outside_section_9_is_not_read(self):
        self.edit(pbc.MATRIX_DOC, "## 1. a\n\ntext\n", "## 1. a\n\ntext\n\n```json\n{\"rows\": 1}\n```\n")

        self.assertEqual(pbc.check_documents(self.directory.name), [])

    def test_write_documents_round_trips_the_blocks_and_rerenders_the_table(self):
        matrix, receipts = pbc.load_documents(self.directory.name)
        row_of(matrix, PIP_ROW)["checks"]["install"]["status"] = "TESTED-FAIL"

        pbc.write_documents(self.directory.name, matrix, receipts)

        self.assertEqual(pbc.load_documents(self.directory.name)[0], matrix)
        text = pbc.read(self.path(pbc.MATRIX_DOC))
        self.assertIn(pbc.render_table(matrix), text)


if __name__ == "__main__":
    unittest.main()
