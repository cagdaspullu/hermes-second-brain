"""The expectations of the lifecycle checks, driven by scripted command answers (no installer, venv or pip is started).

Each test makes one expectation fail on purpose and asserts that the check says so; the real runs are in the end-to-end tests.
"""

import json
import unittest

from lifecycle.lifecycle_gate_support import GOOD_ENVIRONMENT, OLD_ENVIRONMENT, FakeRun, lg, new_dir
from lifecycle.test_lifecycle_gate_checks import FIXTURE, WHEEL, make_bundle, make_context


def reply(code=0, result=None, error_code=None, **extra):
    document = {"schema_version": 1, "result": result, "error": None if error_code is None else {"code": error_code, "message": "m"},
                "actions": [], "preserved": [], "warnings": [], "entry_path": None, **extra}
    return code, json.dumps(document), ""


class ScriptedSession:
    """A session over a real world whose installer commands are answered by a function of the argument list."""

    def __init__(self, testcase, answer, environment=OLD_ENVIRONMENT):
        self.run = FakeRun(answer)
        context = make_context(testcase, environment=environment, run=self.run, bundle=make_bundle(new_dir(testcase) / "bundle"))
        self.session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))
        self.world = self.session.world

    def command(self, call):
        """The installer sub-command of a recorded call (the word after the runner path)."""
        argv = call["argv"]
        words = [word for word in argv[3:] if word in ("install", "status", "rollback", "uninstall", "recover")]
        return words[0], argv


class DryRunExpectationTest(unittest.TestCase):
    def test_a_dry_run_that_writes_something_fails_the_check_and_names_the_file(self):
        holder = {}

        def answer(argv):
            (holder["scripted"].world.top / "leaked.txt").write_text("x", encoding="utf-8")
            return reply(0, "dry_run", dry_run=True)

        holder["scripted"] = scripted = ScriptedSession(self, answer)

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._dry_run(scripted.session, ["install", "--dry-run", "--json"], "dry-run install", result="dry_run")

        self.assertIn("dry-run install changed the tree", str(caught.exception))
        self.assertIn("added leaked.txt", str(caught.exception))

    def test_a_dry_run_with_the_wrong_result_fails(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "installed"))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._dry_run(scripted.session, ["install", "--dry-run", "--json"], "dry-run install", result="dry_run")

        self.assertIn("result 'installed', expected 'dry_run'", str(caught.exception))

    def test_a_clean_dry_run_passes_and_is_recorded(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "dry_run", dry_run=True))

        lg._dry_run(scripted.session, ["install", "--dry-run", "--json"], "dry-run install", result="dry_run")

        self.assertEqual(scripted.session.evidence["steps"][-1], {"step": "dry-run install", "exit_code": 0, "result": "dry_run", "tree_changes": 0})


class IdempotenceExpectationTest(unittest.TestCase):
    def body(self, second_result, touch=False):
        calls = []

        def answer(argv):
            calls.append(argv)
            if len(calls) == 2 and touch:
                (scripted.world.top / "touched.txt").write_text("x", encoding="utf-8")
            return reply(0, "installed" if len(calls) == 1 else second_result, entry_path="x")

        scripted = ScriptedSession(self, answer)
        return lg.idempotent_body(scripted.session)

    def test_a_repeat_install_that_is_not_unchanged_fails(self):
        with self.assertRaises(lg.CheckFailure) as caught:
            self.body("upgraded")

        self.assertIn("repeat install", str(caught.exception))

    def test_a_repeat_install_that_touches_the_tree_fails_even_if_it_says_unchanged(self):
        with self.assertRaises(lg.CheckFailure) as caught:
            self.body("unchanged", touch=True)

        self.assertIn("repeat install changed the tree", str(caught.exception))

    def test_the_status_command_must_be_read_only_too(self):
        calls = []

        def answer(argv):
            calls.append(argv)
            if len(calls) == 3:
                (scripted.world.top / "touched.txt").write_text("x", encoding="utf-8")
            return reply(0, "installed" if len(calls) == 1 else "unchanged", entry_path="x")

        scripted = ScriptedSession(self, answer)

        with self.assertRaises(lg.CheckFailure) as caught:
            lg.idempotent_body(scripted.session)

        self.assertIn("status changed the tree", str(caught.exception))


class NoClobberExpectationTest(unittest.TestCase):
    def case(self, index):
        return lg.REFUSAL_CASES[index]

    def test_every_refusal_case_names_the_documented_error_code(self):
        self.assertEqual([code for _, _, code in lg.REFUSAL_CASES],
                         ["root_overlaps_user_data", "root_not_dedicated", "bin_target_foreign", "skill_target_foreign"])

    def test_an_install_that_proceeds_instead_of_refusing_fails(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "installed"))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._refusal_case(scripted.session, 0, self.case(0))

        self.assertIn("prefix equal to the config dir", str(caught.exception))
        self.assertIn("exit 0, expected 3", str(caught.exception))

    def test_a_refusal_with_another_code_fails(self):
        scripted = ScriptedSession(self, lambda argv: reply(3, "refused", error_code="drift_present"))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._refusal_case(scripted.session, 1, self.case(1))

        self.assertIn("error code 'drift_present', expected 'root_not_dedicated'", str(caught.exception))

    def test_a_refusal_that_still_changed_something_fails(self):
        def answer(argv):
            (scripted.session.world.top / "side-effect.txt").write_text("x", encoding="utf-8")
            return reply(3, "refused", error_code="root_overlaps_user_data")

        scripted = ScriptedSession(self, answer)

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._refusal_case(scripted.session, 0, self.case(0))

        self.assertIn("the refusal changed the tree", str(caught.exception))

    def test_each_case_prepares_its_unsafe_target_in_a_world_of_its_own(self):
        for index, (name, prepare, _) in enumerate(lg.REFUSAL_CASES):
            with self.subTest(case=name):
                scripted = ScriptedSession(self, lambda argv, code=lg.REFUSAL_CASES[index][2]: reply(3, "refused", error_code=code))

                lg._refusal_case(scripted.session, index, lg.REFUSAL_CASES[index])

                world = scripted.session.world
                self.assertIsNot(world, scripted.world, "the case switched to a fresh world")
                if index == 0:
                    self.assertEqual(world.prefix, world.config_dir)
                if index == 1:
                    self.assertTrue((world.prefix / "notes.txt").is_file())
                if index == 2:
                    self.assertTrue((world.bin_dir / "second-brain").is_file())
                if index == 3:
                    self.assertTrue((world.skill_dir / "second-brain" / "SKILL.md").is_file())


class InterruptExpectationTest(unittest.TestCase):
    def test_a_process_that_was_not_killed_fails_the_check(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "upgraded"))
        session = scripted.session
        stash = lg.Stash(session.world, session.context.work_dir / "stash")

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._hard_kill(session, session.context.wheel_path(), stash, {}, {}, "after_journal", {"previous": "0.1.0", "new": "0.1.1"})

        self.assertIn("killed at after_journal: exit 0, expected 137", str(caught.exception))

    def test_a_kill_that_leaves_no_journal_fails_the_check(self):
        scripted = ScriptedSession(self, lambda argv: (lg.KILL_EXIT, "", ""))
        session = scripted.session
        stash = lg.Stash(session.world, session.context.work_dir / "stash")

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._hard_kill(session, session.context.wheel_path(), stash, {}, {}, "after_current", {"previous": "0.1.0", "new": "0.1.1"})

        self.assertIn("no journal.json", str(caught.exception))

    def test_a_status_that_does_not_report_exit_5_after_the_kill_fails_the_check(self):
        def answer(argv):
            if "--crash-at" in argv:
                (scripted.world.prefix).mkdir(parents=True, exist_ok=True)
                (scripted.world.prefix / "journal.json").write_text("{}", encoding="utf-8")
                return lg.KILL_EXIT, "", ""
            return reply(0, "unchanged")

        scripted = ScriptedSession(self, answer)
        session = scripted.session
        stash = lg.Stash(session.world, session.context.work_dir / "stash")

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._hard_kill(session, session.context.wheel_path(), stash, {}, {}, "after_manifest", {"previous": "0.1.0", "new": "0.1.1"})

        self.assertIn("status after the kill at after_manifest: exit 0, expected 5", str(caught.exception))

    def test_a_tree_that_is_neither_the_previous_nor_the_new_state_fails(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "x"))
        world = scripted.world
        (world.prefix / "versions" / "half-built").mkdir(parents=True)
        (world.prefix / "versions" / "half-built" / "file").write_text("x", encoding="utf-8")

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._settled_state(world, {}, {}, "after_current")

        self.assertIn("neither the whole previous nor the whole new state", str(caught.exception))

    def test_the_previous_state_is_recognised_exactly_and_the_new_state_apart_from_pips_own_records(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "x"))
        world = scripted.world
        (world.prefix / "versions" / "v1" / "venv").mkdir(parents=True)
        (world.prefix / "versions" / "v1" / "venv" / "pyvenv.cfg").write_text("a", encoding="utf-8")
        (world.prefix / "versions" / "v1" / "venv" / "direct_url.json").write_text("one", encoding="utf-8")
        view = world.view()
        other = dict(view)
        other[str(world.prefix / "versions" / "v1" / "venv" / "direct_url.json")] = ("file", "different", 0o644)

        self.assertEqual(lg._settled_state(world, view, {}, "p"), "previous")
        self.assertEqual(lg._settled_state(world, other, view, "p"), "new")
        with self.assertRaises(lg.CheckFailure):
            lg._settled_state(world, {}, {}, "p")

    def test_leftovers_after_recover_are_caught_one_by_one(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "x"))
        world = scripted.world
        (world.prefix / "versions" / "0.1.0-aaa").mkdir(parents=True)
        (world.prefix / "manifest.json").write_text(json.dumps({"version_id": "0.1.0-aaa", "previous_id": None}), encoding="utf-8")
        lg._assert_clean_root(world, "p")

        (world.prefix / "journal.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(lg.CheckFailure) as caught:
            lg._assert_clean_root(world, "p")
        self.assertIn("journal.json is still there", str(caught.exception))
        (world.prefix / "journal.json").unlink()

        (world.prefix / "tmp" / "20261126T080041Z-8e078197").mkdir(parents=True)
        with self.assertRaises(lg.CheckFailure) as caught:
            lg._assert_clean_root(world, "p")
        self.assertIn("staging debris", str(caught.exception))
        (world.prefix / "tmp" / "20261126T080041Z-8e078197").rmdir()

        (world.prefix / "versions" / "0.1.1-bbb").mkdir()
        with self.assertRaises(lg.CheckFailure) as caught:
            lg._assert_clean_root(world, "p")
        self.assertIn("outside the manifest", str(caught.exception))

    def test_the_stash_restores_the_world_byte_for_byte_including_links_and_times(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "x"))
        world = scripted.world
        (world.prefix).mkdir()
        (world.prefix / "current").symlink_to("versions/x")
        before = world.snapshot()
        stash = lg.Stash(world, scripted.session.context.work_dir / "stash")
        (world.prefix / "current").unlink()
        (world.top / "junk").write_text("x", encoding="utf-8")

        stash.restore()

        self.assertEqual(lg.snapshot_differences(before, world.snapshot()), [])
        self.assertTrue((world.prefix / "current").is_symlink())


class InstallAndRecoverExpectationTest(unittest.TestCase):
    def test_a_first_install_that_reports_anything_but_installed_fails(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "unchanged", entry_path="x"))

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._install_own_wheel(scripted.session)

        self.assertIn("result 'unchanged', expected 'installed'", str(caught.exception))

    def test_an_installed_skill_that_differs_from_the_bundle_skill_fails_and_a_missing_one_too(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "x"))
        session, world = scripted.session, scripted.world
        skill = world.skill_dir / "second-brain" / "SKILL.md"

        with self.assertRaises(lg.CheckFailure):
            lg._skill_bytes_equal(session, "after install")
        skill.parent.mkdir()
        skill.write_bytes(b"something else\n")
        with self.assertRaises(lg.CheckFailure) as caught:
            lg._skill_bytes_equal(session, "after install")
        self.assertIn("after install: the installed SKILL.md differs", str(caught.exception))
        skill.write_bytes(session.context.bundle_file("SKILL.md").read_bytes())
        lg._skill_bytes_equal(session, "after install")

    def test_a_recover_that_reports_nothing_to_repair_after_a_kill_fails(self):
        holder = {}

        def answer(argv):
            if "--crash-at" in argv:
                prefix = holder["scripted"].world.prefix
                prefix.mkdir(parents=True, exist_ok=True)
                (prefix / "journal.json").write_text("{}", encoding="utf-8")
                return lg.KILL_EXIT, "", ""
            if "status" in argv:
                return reply(5, "failed", error_code="journal_present")
            return reply(0, "unchanged")

        holder["scripted"] = scripted = ScriptedSession(self, answer)
        session = scripted.session
        stash = lg.Stash(session.world, session.context.work_dir / "stash")

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._hard_kill(session, session.context.wheel_path(), stash, {}, {}, "after_journal", {"previous": "0.1.0", "new": "0.1.1"})

        self.assertIn("recover after after_journal: result 'unchanged', expected 'recovered'", str(caught.exception))

    def test_a_rollback_that_is_not_refused_the_second_time_fails(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "rolled_back"))

        with self.assertRaises(lg.CheckFailure) as caught:
            scripted.session.expect(scripted.session.installer("rollback", "--json"), 3, result="refused", code="no_rollback_target", what="second rollback")

        self.assertIn("second rollback: exit 0, expected 3", str(caught.exception))


class ProductionEntryObservationTest(unittest.TestCase):
    def observe(self, code, err):
        scripted = ScriptedSession(self, lambda argv: (code, "", err))
        lg._observe_production_entry(scripted.session)
        return scripted.session

    def test_the_refusal_on_an_old_interpreter_is_recorded_as_observed(self):
        session = self.observe(3, "second-brain-installer requires CPython 3.12 or newer; this interpreter is 3.11.18\n")

        self.assertEqual(session.evidence["steps"][-1]["exit_code"], 3)
        self.assertEqual(session.commands[0].split()[:2], ["<python>", "-B"])
        self.assertFalse(session.relaxed, "observing the production entry is not a relaxed run")

    def test_a_production_entry_that_does_not_refuse_an_old_interpreter_fails(self):
        for code, err in ((0, ""), (2, "usage"), (3, "something else")):
            with self.subTest(code=code), self.assertRaises(lg.CheckFailure):
                self.observe(code, err)


class UninstallExpectationTest(unittest.TestCase):
    def test_user_data_that_vanished_fails(self):
        scripted = ScriptedSession(self, lambda argv: reply(0, "x"))
        world = scripted.world

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._assert_user_data_left(world, "uninstall")
        self.assertIn("the index in the state dir is gone", str(caught.exception))

        (world.state_dir / "index").mkdir()
        lg._assert_user_data_left(world, "uninstall")
        (world.config_dir / "config.toml").unlink()
        with self.assertRaises(lg.CheckFailure) as caught:
            lg._assert_user_data_left(world, "uninstall")
        self.assertIn("config.toml is gone", str(caught.exception))


class PrerequisiteTest(unittest.TestCase):
    def test_a_check_without_a_bundle_is_not_run_and_says_why(self):
        context = make_context(self)

        outcome = lg.run_check(context, "LG-FRESH", lg.fresh_body)

        self.assertEqual(outcome.status, "not_run")
        self.assertIn("no bundle", outcome.reason)

    def test_a_bundle_with_two_wheels_is_not_run(self):
        bundle = make_bundle(new_dir(self) / "bundle")
        (bundle / "hermes_second_brain-0.1.1-py3-none-any.whl").write_bytes(b"x")
        context = make_context(self, bundle=bundle)

        with self.assertRaises(lg.Unavailable):
            context.wheel_path()

    def test_the_wheel_version_comes_from_the_bundle_wheel_name(self):
        context = make_context(self, bundle=make_bundle(new_dir(self) / "bundle"))

        self.assertEqual(context.wheel_version(), "0.1.0")
        self.assertEqual(context.wheel_path().name, WHEEL)

    def test_a_production_interpreter_does_not_run_the_old_python_observation(self):
        calls = []
        scripted = ScriptedSession(self, lambda argv: calls.append(argv) or reply(1, "refused", error_code="x"), environment=GOOD_ENVIRONMENT)

        outcome = lg.run_check(scripted.session.context, "LG-FRESH", lg.fresh_body)

        self.assertEqual(outcome.status, "fail")
        self.assertEqual(len(calls), 1, "the first command is the install itself")
        self.assertIn("second-brain-installer.pyz", calls[0][2])


if __name__ == "__main__":
    unittest.main()
