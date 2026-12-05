"""The install-skill receipt checker enforces its rules (WV2-13).

The checker `lifecycle.skill_receipts_check` compares the rows of `docs/lifecycle/SUPPORT_MATRIX.md` section 10 with the harness
receipts of `docs/lifecycle/RECORDED_HOST_RESULTS.md` section 10. The negative tests use a small synthetic fixture: the unmutated
fixture must be clean first, so each negative test is about its own mutation. Installing a skill file proves installation only:
host skill loading stays NOT RUN. Standard library only.
"""

import copy
import os
import tempfile
import unittest

from lifecycle import skill_receipts_check as src

V2 = "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
V3 = "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
PYZ = "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b"
SKILL = "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
R312, R314 = "H-t-cp3.12.3", "H-t-cp3.14.9"


def receipt(receipt_id, cpython, digest):
    return {"id": receipt_id, "kind": "install-skill-run", "path": "A", "mode": "--pyz", "os": "Linux", "os_version": "6.8.0-147-generic",
            "arch": "x86_64", "cpython": cpython, "python_used": "fixture", "label": receipt_id,
            "wheel": {"name": "hermes_second_brain-0.1.0-py3-none-any.whl", "sha256": V2}, "bundle": {"pyz": PYZ, "skill": SKILL},
            "harness": {"verdict": "PASS", "exit_code": 0, "scenarios": {name: "pass" for name in src.SCENARIOS}, "report_sha256": digest,
                        "cli_version": "second-brain 0.1.0", "support_claim": "none"},
            "source": {"card": "t_81731bd7", "comment": 600}, "date_utc": "2026-11-29", "operator": "default", "commands": ["cmd"],
            "observed": {"note": "seen"}, "not_run_reason": None}


def row(receipt_id, cpython, generation="wheel v2"):
    return {"row_id": "skill-linux-x86_64-cp%s-pathA%s" % (cpython, "-wv3" if generation == "wheel v3" else ""), "os": "Linux", "arch": "x86_64",
            "cpython": cpython, "path": "A",
            "status": "TESTED-PASS", "receipt": receipt_id, "scenarios_passed": 15, "scenarios_total": 15,
            "host_skill_loading": {"status": "NOT RUN"}, "support_claim": "none", "not_run_reason": "host skill loading is NOT RUN",
            "date_utc": "2026-11-29", "recorded_by": "sbimplementer (WV2-13)", "wheel_generation": generation}


def fixture():
    receipts = {"schema_version": 1, "receipts": [receipt(R312, "3.12.3", "4" * 64), receipt(R314, "3.14.9", "2" * 64)]}
    matrix = {"schema_version": 1, "rows": [row(R312, "3.12.3"), row(R314, "3.14.9")]}
    return matrix, receipts


class RuleTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = fixture()

    def rec(self, receipt_id=R312):
        return next(item for item in self.receipts["receipts"] if item["id"] == receipt_id)

    def row(self, cpython="3.12.3"):
        return next(item for item in self.matrix["rows"] if item["cpython"] == cpython)

    def found(self, *needles):
        problems = src.check(self.matrix, self.receipts)
        for needle in needles:
            self.assertTrue(any(needle in line for line in problems), "no violation naming %r in %r" % (needle, problems))

    def test_the_unmutated_fixture_is_clean_so_every_negative_test_below_is_about_its_own_mutation(self):
        self.assertEqual(src.check(self.matrix, self.receipts), [])

    def test_a_pass_without_a_harness_report_digest_is_caught(self):
        self.rec()["harness"]["report_sha256"] = None
        self.found("digest is missing")

    def test_a_pass_with_a_malformed_digest_is_caught(self):
        self.rec()["harness"]["report_sha256"] = "xyz"
        self.found("digest is missing")

    def test_a_pass_row_from_an_incomplete_run_is_caught(self):
        self.rec()["harness"]["verdict"] = "INCOMPLETE"
        self.rec()["harness"]["scenarios"] = {name: "not_run" for name in src.SCENARIOS}
        self.found("expected NOT RUN")

    def test_a_pass_row_from_a_failed_run_is_caught(self):
        self.rec()["harness"]["verdict"] = "FAIL"
        self.rec()["harness"]["scenarios"]["S05"] = "fail"
        self.found("expected TESTED-FAIL")

    def test_a_verdict_pass_with_a_scenario_that_is_not_pass_is_caught(self):
        self.rec()["harness"]["scenarios"]["A03"] = "not_run"
        self.found("a scenario is not pass")

    def test_a_missing_scenario_is_caught(self):
        del self.rec()["harness"]["scenarios"]["S09"]
        self.found("harness scenarios must be exactly")

    def test_a_row_that_claims_support_is_caught(self):
        self.row()["support_claim"] = "supported"
        self.found("support_claim")

    def test_a_row_without_the_support_claim_key_is_caught(self):
        del self.row()["support_claim"]
        self.found("missing keys support_claim")

    def test_host_skill_loading_turned_into_a_pass_is_caught(self):
        self.row()["host_skill_loading"]["status"] = "P1-B-PASS"
        self.found("host_skill_loading must be NOT RUN")

    def test_a_receipt_with_another_wheel_hash_is_caught(self):
        self.rec()["wheel"]["sha256"] = "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
        self.found("only for the wheel v2")

    def test_a_row_citing_the_receipt_of_another_interpreter_is_caught(self):
        self.row("3.12.3")["receipt"] = R314
        self.found("does not describe this row")

    def test_a_row_citing_an_unknown_receipt_or_none_is_caught(self):
        self.row()["receipt"] = "H-nope"
        self.found("unknown receipt")
        self.setUp()
        self.row()["receipt"] = None
        self.found("without a receipt")

    def test_a_sandbox_interpreter_is_never_a_row_or_a_receipt(self):
        row = self.row()
        self.rec()["cpython"] = "3.11.18"
        row["cpython"] = "3.11.18"
        row["row_id"] = "skill-linux-x86_64-cp3.11.18-pathA"
        self.found("3.11")

    def test_a_receipt_without_a_row_is_caught(self):
        self.matrix["rows"].pop()
        self.found("no row for receipt %s" % R314)

    def test_scenario_counts_must_equal_the_receipt(self):
        self.row()["scenarios_passed"] = 14
        self.found("scenarios 14/15 differ")

    def test_the_row_id_must_follow_the_pattern(self):
        self.row()["row_id"] = "skill-x"
        self.found("row_id must be")

    def test_duplicate_receipt_ids_and_row_ids_are_caught(self):
        self.receipts["receipts"].append(copy.deepcopy(self.rec()))
        self.matrix["rows"].append(copy.deepcopy(self.row()))
        self.found("receipt id %s is not unique" % R312, "row id")

    def test_a_harness_support_claim_other_than_none_is_caught(self):
        self.rec()["harness"]["support_claim"] = "yes"
        self.found("harness support_claim")

    def test_schema_version_must_be_1(self):
        self.matrix["schema_version"] = 2
        self.found("schema_version")

    def test_a_receipt_missing_a_key_is_named_not_a_crash(self):
        del self.rec()["harness"]
        self.found("missing keys harness")


class WheelGenerationTest(unittest.TestCase):
    """REL-5: the wheel v3 joins the wheel v2 as a known wheel; a row says which one it is, and an unknown wheel is still refused."""

    def setUp(self):
        self.matrix, self.receipts = fixture()
        self.receipts["receipts"].append(receipt("H-t3-cp3.12.3", "3.12.3", "7" * 64))
        self.receipts["receipts"][-1]["wheel"]["sha256"] = V3
        self.matrix["rows"].append(row("H-t3-cp3.12.3", "3.12.3", "wheel v3"))

    def test_a_wheel_v3_receipt_with_its_own_row_is_clean_next_to_the_wheel_v2_row(self):
        self.assertEqual(src.check(self.matrix, self.receipts), [])

    def test_a_wheel_v3_row_labelled_wheel_v2_is_caught(self):
        self.matrix["rows"][-1]["wheel_generation"] = "wheel v2"
        problems = src.check(self.matrix, self.receipts)
        self.assertTrue(any("wheel_generation" in line and "wheel v3" in line for line in problems), problems)

    def test_a_wheel_v3_row_id_without_the_suffix_is_caught(self):
        self.matrix["rows"][-1]["row_id"] = "skill-linux-x86_64-cp3.12.3-pathA"
        self.assertTrue(any("row_id must be" in line or "not unique" in line for line in src.check(self.matrix, self.receipts)))

    def test_a_receipt_of_neither_wheel_is_caught(self):
        self.receipts["receipts"][-1]["wheel"]["sha256"] = "1" * 64
        self.assertTrue(any("neither" in line for line in src.check(self.matrix, self.receipts)))

    def test_the_constants_name_the_current_wheel(self):
        self.assertEqual((src.CURRENT_WHEEL, src.WHEEL_V3_SHA256), ("wheel v3", V3))


class RenderTest(unittest.TestCase):
    def test_the_table_has_one_line_per_row_and_shows_status_not_run_loading_and_claim(self):
        matrix, _ = fixture()
        lines = src.render_table(matrix).splitlines()
        self.assertEqual(len(lines), 4)
        self.assertIn("| `skill-linux-x86_64-cp3.12.3-pathA` |", lines[2])
        self.assertIn("TESTED-PASS", lines[2])
        self.assertIn("15/15", lines[2])
        self.assertIn("| NOT RUN | none |", lines[2])

    def test_the_facts_line_is_derived_from_the_json(self):
        _, receipts = fixture()
        line = src.render_fact_line(receipts["receipts"][0])
        self.assertTrue(line.startswith("Facts: path A (--pyz); Linux x86_64; CPython 3.12.3; harness verdict PASS (exit 0), 15/15 scenarios pass;"))
        self.assertIn("host skill loading NOT RUN; support_claim none", line)


def write_documents(directory, matrix, receipts):
    matrix_text = "# m\n\n## 9. a\n\ntext\n\n%s\n\n```json\n%s```\n\n%s\n%s\n%s\n\n## 11. After\n" % (
        src.MATRIX_HEADING, src.dump_json(matrix), src.TABLE_BEGIN, src.render_table(matrix), src.TABLE_END)
    sections = "".join("\n### %s\n\n%s\n\nhost receipt\n" % (item["id"], src.render_fact_line(item)) for item in receipts["receipts"])
    receipts_text = "# r\n\n## 9. a\n\ntext\n\n%s\n\n```json\n%s```\n%s\n## 11. After\n\ntext\n" % (src.RECEIPTS_HEADING, src.dump_json(receipts), sections)
    with open(os.path.join(directory, src.MATRIX_DOC), "w", encoding="utf-8") as stream:
        stream.write(matrix_text)
    with open(os.path.join(directory, src.RECEIPTS_DOC), "w", encoding="utf-8") as stream:
        stream.write(receipts_text)


class DocumentTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        write_documents(self.directory.name, *fixture())

    def edit(self, name, old, new):
        path = os.path.join(self.directory.name, name)
        text = src.read(path)
        self.assertEqual(text.count(old), 1, old)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text.replace(old, new))

    def test_the_synthetic_documents_are_clean(self):
        self.assertEqual(src.check_documents(self.directory.name), [])
        self.assertEqual(src.check_receipt_narrative(self.directory.name), [])

    def test_an_edited_table_cell_is_caught(self):
        self.edit(src.MATRIX_DOC, "| `skill-linux-x86_64-cp3.12.3-pathA` | Linux x86_64 | 3.12.3 | A | TESTED-PASS |", "| `skill-linux-x86_64-cp3.12.3-pathA` | Linux x86_64 | 3.12.3 | A | TESTED-FAIL |")
        self.assertTrue(any("not the rendering" in line for line in src.check_documents(self.directory.name)))

    def test_missing_table_markers_are_caught(self):
        self.edit(src.MATRIX_DOC, src.TABLE_END, "")
        self.assertTrue(any("markers are missing" in line for line in src.check_documents(self.directory.name)))

    def test_an_edited_facts_line_is_caught(self):
        self.edit(src.RECEIPTS_DOC, "15/15 scenarios pass; report sha256 " + "4" * 64, "15/15 scenarios pass; report sha256 " + "5" * 64)
        self.assertTrue(any("Facts line differs" in line for line in src.check_receipt_narrative(self.directory.name)))

    def test_a_missing_receipt_section_is_caught(self):
        self.edit(src.RECEIPTS_DOC, "\n### %s\n" % R314, "\n### other\n")
        self.assertIn("no section for receipt %s" % R314, src.check_receipt_narrative(self.directory.name))

    def test_a_missing_heading_is_a_document_error(self):
        self.edit(src.MATRIX_DOC, src.MATRIX_HEADING, "## 10. Something else")
        with self.assertRaises(src.DocumentError):
            src.load_documents(self.directory.name)

    def test_write_documents_round_trips_and_rerenders_the_table(self):
        matrix, receipts = src.load_documents(self.directory.name)
        matrix["rows"][0]["status"] = "NOT RUN"
        src.write_documents(self.directory.name, matrix, receipts)
        self.assertTrue(any("expected TESTED-PASS" in line for line in src.check_documents(self.directory.name)))


if __name__ == "__main__":
    unittest.main()
