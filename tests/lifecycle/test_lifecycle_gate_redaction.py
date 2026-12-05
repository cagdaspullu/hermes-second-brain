"""Failure output that scripts/lifecycle_gate.py stores in a report carries no machine path (LIFECYCLE_GATE.md, runbook s5).

Every child output text that reaches a report's `reason` or `evidence` is first redacted (`<repo>`, `<work>`, `<world>`, `<bundle>`,
`<python>`) and only then cut to the tail window: a path that straddles the window start must not survive as a fragment.
"""

import json
import unittest
from pathlib import Path

from lifecycle.lifecycle_gate_support import FakeRun, GOOD_ENVIRONMENT, REPO_ROOT, lg, new_dir
from lifecycle.test_lifecycle_gate_checks import FIXTURE, NEEDS_CHECKSUM_TOOL, make_bundle, make_context

UNIQUE_END = "zq9xk"  # the last characters of the fake repository path; a fragment of the path would show them


class RedactionTest(unittest.TestCase):
    def context(self, run, **options):
        options.setdefault("bundle", make_bundle(new_dir(self) / "given"))
        return make_context(self, run=run, repo=new_dir(self) / ("repo-" + UNIQUE_END), **options)

    def machine_paths(self, context):
        return [str(context.repo), str(context.work_dir), str(context.bundle_dir), context.python]

    def assert_clean(self, text, context, tokens=()):
        for path in self.machine_paths(context):
            self.assertFalse(path in text, f"the machine path {path!r} survived")  # the text itself can be long: keep it out of the message
        for token in tokens:
            self.assertIn(token, text)

    def unit_outcome(self, text_for):
        holder = {}

        def answer(argv):
            context = holder["context"]
            return 1, "", text_for(context)

        context = holder["context"] = self.context(FakeRun(answer))
        return context, lg.run_check(context, "LG-UNIT", lg.unit_body, with_world=False)

    def test_a_failing_unit_suite_keeps_the_tokens_and_none_of_the_machine_paths_in_output_tail(self):
        context, outcome = self.unit_outcome(lambda c: f"ERROR: test_a\n  File \"{c.repo}/tests/t.py\", line 3\n  home {c.work_dir}/home\n  run {c.python} -B\n  from {c.bundle_dir}/SHA256SUMS\nFAILED (errors=1)\n")

        self.assertEqual(outcome.status, "fail")
        self.assert_clean(outcome.evidence["output_tail"], context, tokens=("<repo>/tests/t.py", "<work>/home", "<python> -B", "<bundle>/SHA256SUMS"))

    def test_a_path_cut_by_the_tail_window_leaves_no_fragment_because_redaction_comes_first(self):
        # raw text = path + padding: the raw tail window would begin five characters before the end of the path
        context, outcome = self.unit_outcome(lambda c: str(c.repo) + "Q" * (lg.OUTPUT_TAIL_CHARS - len(UNIQUE_END)))

        tail = outcome.evidence["output_tail"]

        self.assertFalse(UNIQUE_END in tail, "a fragment of the path survived the tail window")
        self.assertTrue(tail.endswith("Q"), "the window still shows the end of the output")

    def test_the_output_tail_is_still_bounded_by_the_window_and_keeps_the_end(self):
        context, outcome = self.unit_outcome(lambda c: "A" * (3 * lg.OUTPUT_TAIL_CHARS) + f"{c.repo}/end\n")

        tail = outcome.evidence["output_tail"]

        self.assertLessEqual(len(tail), lg.OUTPUT_TAIL_CHARS)
        self.assertTrue(tail.endswith("<repo>/end\n"), tail[-40:])

    def test_a_whole_report_dump_in_json_and_markdown_carries_no_machine_path(self):
        context, outcome = self.unit_outcome(lambda c: f"File \"{c.repo}/tests/t.py\" {c.work_dir} {c.python} {c.bundle_dir}\nFAILED (errors=1)\n")
        verdict = lg.compute_verdict([outcome], GOOD_ENVIRONMENT)
        report = lg.build_report(GOOD_ENVIRONMENT, [outcome], verdict, "2026-11-26T00:00:00Z", {"run_label": "x"})

        for dump in (json.dumps(report), lg.render_markdown(report)):
            self.assert_clean(dump, context)

    def test_a_failed_bundle_build_reason_is_redacted(self):
        context = self.context(FakeRun(lambda argv: (1, "", "boom")), bundle=None)
        context.run = FakeRun(lambda argv: (1, "", f"boom in {context.repo}/scripts and {context.work_dir}/bundle with {context.python}"))

        outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "fail")
        self.assert_clean(outcome.reason, context, tokens=("<repo>/scripts", "<work>/bundle", "<python>"))

    def test_the_stdout_kept_for_a_bundle_build_verify_and_tampered_verify_is_redacted(self):
        holder = {}

        def answer(argv):
            if argv[3:4] == ["build"]:
                make_bundle(Path(argv[5]))
                return 0, f"built into {argv[5]} by {holder['context'].python}\n", ""
            if argv[3:4] == ["verify"]:
                return (1 if "bundle-tampered" in argv[4] else 0), f"checked {argv[4]} from {holder['context'].repo}\n", ""
            return 0, "", ""

        context = holder["context"] = self.context(FakeRun(answer), bundle=None, base_environment={"PATH": str(new_dir(self))})
        context.bundle_dir = None

        outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "pass", outcome.reason)
        steps = {step["step"]: step["stdout"] for step in outcome.evidence["steps"] if "stdout" in step}
        self.assertEqual(sorted(steps), ["build", "tampered_verify", "verify"])
        for text in steps.values():
            self.assertNotIn(str(context.repo), text)
            self.assertNotIn(str(context.work_dir), text)
            self.assertNotIn(context.python, text)
        self.assertIn("<work>/bundle", steps["build"])
        self.assertIn("<repo>", steps["verify"])

    def test_a_failed_bundle_verify_reason_is_redacted(self):
        context = self.context(FakeRun())
        context.run = FakeRun(lambda argv: (1, f"{context.bundle_dir}/SKILL.md differs; repo {context.repo}\n", ""))

        outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("verify exited 1", outcome.reason)
        self.assert_clean(outcome.reason, context, tokens=("<bundle>/SKILL.md", "<repo>"))

    @NEEDS_CHECKSUM_TOOL
    def test_the_platform_checksum_tool_reason_is_redacted(self):
        context = self.context(FakeRun(), bundle=make_bundle(new_dir(self) / "given"))
        tool_says = f"{context.bundle_dir}/SKILL.md: FAILED\n"
        context.run = FakeRun(lambda argv: (1, tool_says, "") if argv[0] != context.python else (1 if "bundle-tampered" in argv[4] else 0, "ok", ""))

        outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "fail")
        self.assert_clean(outcome.reason, context, tokens=("<bundle>/SKILL.md",))

    def test_a_failed_forged_wheel_build_reason_is_redacted(self):
        context = make_context(self, run=FakeRun(), bundle=make_bundle(new_dir(self) / "given"))
        context.run = FakeRun(lambda argv: (1, "", f"cannot build {context.work_dir}/forged/tree with {context.python}"))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg.forged_wheel(lg.Session(context))

        self.assert_clean(str(caught.exception), context, tokens=("<work>/forged/tree", "<python>"))

    def test_a_failed_expectation_message_is_redacted(self):
        context = self.context(FakeRun())
        session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))
        outcome = lg.Outcome(3, "", f"failed in {context.repo}/x using {context.python}", None)

        with self.assertRaises(lg.CheckFailure) as caught:
            session.expect(outcome, 0, what="the step")

        self.assert_clean(str(caught.exception), context, tokens=("<repo>/x", "<python>"))

    def test_a_failed_installed_index_message_is_redacted(self):
        context = self.context(FakeRun())
        session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))
        context.run = FakeRun(lambda argv: (1, "", f"index failed in {context.repo}/notes via {context.python}"))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._index_and_search(session)

        self.assert_clean(str(caught.exception), context, tokens=("<repo>/notes", "<python>"))

    @NEEDS_CHECKSUM_TOOL
    def test_the_platform_tool_output_kept_for_the_p1_baseline_is_redacted(self):
        repo = new_dir(self) / ("repo-" + UNIQUE_END)
        (repo / "docs" / "lifecycle").mkdir(parents=True)
        (repo / "a.py").write_bytes(b"a")
        (repo / "docs" / "lifecycle" / "P1_BASELINE.sha256").write_text(f"{lg._sha256(b'a')}  a.py\n", encoding="utf-8")
        context = make_context(self, repo=repo)
        context.run = FakeRun(lambda argv: (1, f"{context.repo}/a.py: FAILED\n", ""))

        outcome = lg.run_check(context, "LG-P1FROZEN", lg.p1frozen_body, with_world=False)

        step = [step for step in outcome.evidence["steps"] if step["step"] == "platform_tool"][0]
        self.assertNotIn(str(repo), step["output"])
        self.assertIn("<repo>/a.py", step["output"])

    def test_a_failed_production_entry_reason_is_redacted(self):
        context = self.context(FakeRun())
        session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))
        context.run = FakeRun(lambda argv: (1, "", f"Traceback in {context.bundle_dir}/second-brain-installer.pyz run by {context.python} from {context.repo}"))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._observe_production_entry(session)

        self.assert_clean(str(caught.exception), context, tokens=("<bundle>/second-brain-installer.pyz", "<python>", "<repo>"))

    def test_the_production_entry_stderr_kept_as_a_note_is_redacted(self):
        context = self.context(FakeRun())
        session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))
        context.run = FakeRun(lambda argv: (3, "", f"{context.bundle_dir}/second-brain-installer.pyz requires CPython 3.12 or newer, found {context.python}"))

        lg._observe_production_entry(session)

        stderr = [step for step in session.evidence["steps"] if step["step"] == "production_entry_observed"][0]["stderr"]
        self.assert_clean(stderr, context, tokens=("<bundle>/second-brain-installer.pyz", "<python>"))

    def test_a_wrong_installed_version_reason_is_redacted(self):
        context = self.context(FakeRun())
        session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))
        context.run = FakeRun(lambda argv: (0, f"second-brain from {context.repo}/src via {context.python}\n", ""))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._installed_version(session, "9.9.9", "fresh install")

        self.assert_clean(str(caught.exception), context, tokens=("<repo>/src", "<python>"))

    def test_the_skip_reasons_listed_in_the_unit_evidence_are_redacted(self):
        holder = {}

        def answer(argv):
            c = holder["context"]
            return 0, "", (f"test_a (lifecycle.test_x.A.test_a) ... ok\n"
                           f"test_b (test_y.B.test_b) ... skipped '{c.repo}/data missing for {c.python}'\n"
                           "Ran 2 tests in 0.1s\n\nOK (skipped=1)\n")

        context = holder["context"] = self.context(FakeRun(answer))

        outcome = lg.run_check(context, "LG-UNIT", lg.unit_body, with_world=False)

        self.assertEqual(outcome.status, "pass", outcome.reason)
        self.assert_clean(outcome.evidence["skipped"][0]["reason"], context, tokens=("<repo>/data missing for <python>",))


class RedactionDocTest(unittest.TestCase):
    def test_the_gate_document_states_that_failure_tails_are_redacted_before_the_window_is_cut(self):
        text = " ".join((REPO_ROOT / "docs" / "lifecycle" / "LIFECYCLE_GATE.md").read_text(encoding="utf-8").split())

        self.assertIn("applied, before the tail window is cut, to every child output text kept in a `reason` or in `evidence`", text)


if __name__ == "__main__":
    unittest.main()
