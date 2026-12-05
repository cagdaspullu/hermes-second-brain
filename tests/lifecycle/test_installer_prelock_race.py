"""R-PRELOCK (INSTALLER_CONTRACT.md, "Races before the lock"): what install/upgrade decides before it holds the lock is advisory.

A pre-lock failure of a race-sensitive kind is re-tried once, unless the lock is held: then the answer is lock_busy (exit 3).
Deterministic: the winner of each race is a scripted double. Evidence is CPython 3.11.18; no thread, no timing, no wait.
"""

import ast
import dataclasses
import json
import os
import shutil
import unittest
from unittest import mock

from sb_installer.domain.errors import ERROR_EXIT_CODES, InstallerError
from sb_installer.domain.layout import Layout
from sb_installer.domain.locations import Locations
from sb_installer.domain.plan import CREATE_DIR
from sb_installer.domain.report import Report
from sb_installer.usecases import install as install_module
from sb_installer.usecases.install import RACE_SENSITIVE
from sb_installer.usecases.recovery import RepairFailed

from lifecycle.installer_fakes import CrashAt, FakeLock, Harness, RecordingFileSystem, SimulatedCrash
from lifecycle.test_hostile_concurrency import EXIT_SECONDS, ChildCase
from lifecycle.prelock_race_support import (LOCK_BUSY_MESSAGE, SCENARIOS, BinTargetForeign, JournalVanishedWhileRead, RaceScenario, RootMkdirLost,
                                            lock_path, new_workspace)

EXPECTED_RACE_SENSITIVE = {"orphan_version_dir", "bin_target_foreign", "journal_present", "drift_present", "root_invalid",
                           "root_not_dedicated", "manifest_invalid", "options_changed", "state_changed", "version_already_retained",
                           "bad_version_id", "io_error", "journal_invalid"}


class RaceCase(unittest.TestCase):
    scenario_class = None  # a subclass below fixes it; the base class itself has no tests

    def setUp(self):
        self.ws, wheel, sha = new_workspace(self)
        self.scenario = self.scenario_class(self.ws, wheel, sha)

    def run_install(self, answers, hits=(1,), request=None, lock=None):
        self.scenario.arm(hits)
        usecase = self.scenario.usecase(answers, lock)
        return usecase.execute(request or self.scenario.request())

    def attempts(self):
        return self.scenario.settles

    def probes(self):
        return self.scenario.lock.probes


class PreLockRaceTests:
    """The same expectations for each of the four observed outcomes."""

    def test_a_held_lock_is_lock_busy_after_one_attempt_and_nothing_else_changes(self):
        report = self.run_install(["held"])

        self.assertEqual((report.exit_code, report.result, report.error.code, report.error.message), (3, "refused", "lock_busy", LOCK_BUSY_MESSAGE))
        self.assertEqual((self.attempts(), self.probes()), (1, [lock_path(self.ws.root)]))
        self.assertEqual(self.scenario.lock.acquired, [])
        self.assertEqual(self.scenario.runner.calls, [])
        self.assertEqual(self.ws.snapshot(self.ws.top), self.scenario.lock.seen_at_probe[0], "no write after the probe")
        self.assertFalse(os.path.lexists(Layout(self.ws.root).lock), "the loser never creates the lock file in a root it has not been given")

    def test_a_free_lock_and_a_vanished_interference_install_on_the_second_attempt(self):
        report = self.run_install(["vanish"])

        self.assertEqual((report.exit_code, report.result, report.error), (0, "installed", None))
        self.assertEqual((self.attempts(), len(self.probes())), (2, 1))
        self.assertEqual(Harness(self.ws).status().exit_code, 0)

    def test_a_free_lock_and_a_finished_winner_make_the_second_attempt_unchanged(self):
        report = self.run_install(["finish"])

        self.assertEqual((report.exit_code, report.result, report.error), (0, "unchanged", None))
        self.assertEqual((self.attempts(), len(self.probes())), (2, 1))
        self.assertEqual(self.scenario.runner.calls, [], "the loser built nothing")
        self.assertEqual(self.scenario.lock.acquired, [])

    def test_a_failure_that_persists_with_a_free_lock_is_reported_as_it_is_after_exactly_two_attempts(self):
        report = self.run_install(["vanish", "free"], hits=(1, 2, 3, 4))

        self.assertEqual((report.exit_code, report.result, report.error.code), (self.scenario.exit_code, report.result, self.scenario.code))
        self.assertIn(report.exit_code, (3, 5), "never exit 4 (failed and restored)")
        self.assertEqual((self.attempts(), len(self.probes())), (2, 2))
        self.assertEqual(self.scenario.lock.acquired, [])

    def test_a_lock_that_became_held_during_the_second_attempt_is_lock_busy(self):
        report = self.run_install(["vanish", "held"], hits=(1, 2, 3))

        self.assertEqual((report.exit_code, report.error.code, report.error.message), (3, "lock_busy", LOCK_BUSY_MESSAGE))
        self.assertEqual((self.attempts(), len(self.probes())), (2, 2))

    def test_a_dry_run_never_probes_and_never_retries(self):
        report = self.run_install([], request=self.scenario.request(dry_run=True))

        self.assertEqual((self.attempts(), self.scenario.clock.attempts, self.probes()), (0, 1, []), "one pass, no settle step, no probe")
        self.assertTrue(report.dry_run)
        self.assertEqual((report.exit_code, getattr(report.error, "code", None)), self.scenario.dry_run_outcome)

    def test_a_lock_without_the_probe_counts_as_free(self):
        report = self.run_install(None, hits=(1,), lock=FakeLock())

        self.assertEqual(self.attempts(), 2, "retried once, as if the lock were free")
        self.assertNotEqual(getattr(report.error, "code", None), "lock_busy")
        self.assertFalse(hasattr(self.scenario.lock, "is_held"))

    def test_a_race_failure_on_the_second_attempt_that_is_not_race_sensitive_is_reported_without_a_second_probe(self):
        def corrupt_the_wheel():
            self.scenario.vanish()
            with open(self.scenario.wheel, "ab") as stream:
                stream.write(b"changed")

        self.scenario.arm((1,))
        usecase = self.scenario.usecase([])
        self.scenario.lock.answers = [(False, corrupt_the_wheel)]
        report = usecase.execute(self.scenario.request())

        self.assertEqual((report.exit_code, report.error.code), (3, "checksum_mismatch"))
        self.assertEqual((self.attempts(), len(self.probes())), (2, 1))


class RootMkdirLostTest(PreLockRaceTests, RaceCase):
    scenario_class = SCENARIOS[0]

    def test_a_lock_without_the_probe_installs_when_the_second_attempt_finds_a_clean_root(self):
        report = self.run_install(None, lock=FakeLock())

        self.assertEqual((report.result, report.error, self.attempts()), ("installed", None, 2))

    def test_a_lost_mkdir_that_persists_is_state_changed_never_a_failed_step(self):
        report = self.run_install(["vanish", "free"], hits=(1, 2, 3))

        self.assertEqual((report.exit_code, report.error.code), (3, "state_changed"))
        self.assertEqual(report.error.message, "the install root appeared while it was being prepared; nothing else was changed; run the command again")
        self.assertNotIn(report.error.code, ("step_failed", "journal_present"))

    def test_parents_made_by_the_loser_are_reported_when_the_lock_is_held_and_kept_when_it_retries(self):
        deep = os.path.join(self.ws.top, "prefix", "deep")
        self.scenario.root = os.path.join(deep, "second-brain")
        locations = Locations(self.scenario.root, self.ws.bin_dir, self.ws.config_dir, self.ws.state_dir)
        request = dataclasses.replace(self.scenario.request(), locations=locations)

        held = self.run_install(["held"], request=request)
        self.assertEqual(held.error.code, "lock_busy")
        self.assertEqual([(a.op, a.path) for a in held.actions], [(CREATE_DIR, deep)], "what the loser did stays visible")
        self.assertTrue(os.path.isdir(deep))

        shutil.rmtree(deep)
        self.scenario.clock.attempts = self.scenario.settles = 0
        retried = self.run_install(["vanish"], request=request)
        self.assertEqual((retried.result, retried.error, self.attempts()), ("installed", None, 2))
        self.assertEqual([a.path for a in retried.actions if a.op == CREATE_DIR][:2], [deep, self.scenario.root], "made by attempt 1 and attempt 2, each once")

    def test_parents_made_by_the_loser_are_reported_when_the_second_attempt_finds_the_install_finished(self):
        deep = os.path.join(self.ws.top, "prefix", "deep")
        self.scenario.root = os.path.join(deep, "second-brain")
        locations = Locations(self.scenario.root, self.ws.bin_dir, self.ws.config_dir, self.ws.state_dir)
        request = dataclasses.replace(self.scenario.request(), locations=locations)

        self.scenario.request = lambda **kwargs: request  # the winner installs into the same root under `deep`
        report = self.run_install(["finish"], request=request)

        self.assertEqual((report.exit_code, report.result, report.error, self.attempts()), (0, "unchanged", None, 2))
        self.assertEqual([(a.op, a.path) for a in report.actions], [(CREATE_DIR, deep)], "the directory attempt 1 made is not hidden")
        self.assertTrue(os.path.isdir(deep))


class OrphanVersionDirTest(PreLockRaceTests, RaceCase):
    scenario_class = SCENARIOS[1]


class BinTargetForeignTest(PreLockRaceTests, RaceCase):
    scenario_class = SCENARIOS[2]


class JournalPresentTest(PreLockRaceTests, RaceCase):
    scenario_class = SCENARIOS[3]


class JournalVanishedWhileReadTest(unittest.TestCase):
    """Observed in the 3x25 stress: the winner removes journal.json between the loser's lstat and its read (journal_invalid, exit 5)."""

    def setUp(self):
        self.ws, wheel, sha = new_workspace(self)
        self.scenario = JournalVanishedWhileRead(self.ws, wheel, sha)

    def run_install(self, answers, lock=None):
        self.scenario.arm((1,))
        return self.scenario.usecase(answers, lock).execute(self.scenario.request())

    def test_a_held_lock_is_lock_busy_after_one_attempt(self):
        report = self.run_install(["held"])

        self.assertEqual((report.exit_code, report.error.code, self.scenario.settles, len(self.scenario.lock.probes)), (3, "lock_busy", 1, 1))

    def test_a_free_lock_makes_the_second_attempt_install(self):
        report = self.run_install(["free"])

        self.assertEqual((report.exit_code, report.result, report.error, self.scenario.settles), (0, "installed", None, 2))

    def test_a_journal_that_really_cannot_be_read_stays_journal_invalid_after_two_attempts(self):
        self.scenario.arm((1,))
        self.scenario.fs.vanishes = False  # the journal stays and its read keeps failing
        usecase = self.scenario.usecase(["free", "free"])

        report = usecase.execute(self.scenario.request())

        self.assertEqual((report.exit_code, report.error.code, self.scenario.settles, len(self.scenario.lock.probes)), (5, "journal_invalid", 2, 2))


class UnexpectedReadErrorTest(unittest.TestCase):
    """io_error (an unexpected exception while reading the state) is race-sensitive: a vanished file looks like one."""

    def setUp(self):
        self.ws, wheel, sha = new_workspace(self)
        self.scenario = RaceScenario(self.ws, wheel, sha)
        self.scenario.fs.fail_on("lstat", nth=1, error=PermissionError(13, "denied"))

    def test_a_one_time_read_error_is_absorbed_by_the_second_attempt(self):
        report = self.scenario.usecase(["free"]).execute(self.scenario.request())

        self.assertEqual((report.exit_code, report.result, report.error, self.scenario.settles), (0, "installed", None, 2))

    def test_a_read_error_with_a_held_lock_is_lock_busy(self):
        report = self.scenario.usecase(["held"]).execute(self.scenario.request())

        self.assertEqual((report.exit_code, report.error.code, self.scenario.settles), (3, "lock_busy", 1))

    def test_a_read_error_that_persists_is_io_error_after_two_attempts_and_two_probes(self):
        def refuse(*args):
            raise PermissionError(13, "denied")
        self.scenario.fs.lstat = refuse
        report = self.scenario.usecase(["free", "free"]).execute(self.scenario.request())

        self.assertEqual((report.exit_code, report.error.code, self.scenario.settles, len(self.scenario.lock.probes)), (3, "io_error", 2, 2))


class WhatAnEarlierAttemptDidIsReportedTest(unittest.TestCase):
    """Whatever the second attempt ends in, the directories and the repair of the first one are in the report (nothing is hidden)."""

    def setUp(self):
        self.ws, self.wheel, self.sha = new_workspace(self)

    def parents_then_orphan_on_the_second_attempt(self, second_probe, settle_fails=None):
        """Attempt 1 makes `deep` and loses the mkdir of the root; attempt 2 stops at preflight (or, when `settle_fails` is an
        exception, at its settle step), before it opens the root."""
        scenario = RootMkdirLost(self.ws, self.wheel, self.sha)
        deep = os.path.join(self.ws.top, "prefix", "deep")
        scenario.root = os.path.join(deep, "second-brain")
        request = dataclasses.replace(scenario.request(), locations=Locations(scenario.root, self.ws.bin_dir, self.ws.config_dir, self.ws.state_dir))
        scenario.arm((1,))
        usecase = scenario.usecase([])

        def another_installer_is_building():
            shutil.rmtree(scenario.root)
            os.makedirs(os.path.join(Layout(scenario.root).versions, scenario.version_id), mode=0o755)

        usecase._lock.answers = [(False, another_installer_is_building), (second_probe, None)]
        if settle_fails is not None:
            settle = usecase._recovery.settle
            calls = []

            def settle_then_fail(locations):
                calls.append(locations)
                if len(calls) == 2:
                    raise settle_fails
                return settle(locations)

            usecase._recovery.settle = settle_then_fail
        return deep, scenario, usecase.execute(request)

    def test_parents_made_by_the_first_attempt_are_listed_when_the_second_stops_before_the_root_and_the_lock_is_free(self):
        deep, scenario, report = self.parents_then_orphan_on_the_second_attempt(False)

        self.assertEqual((report.exit_code, report.error.code, scenario.settles), (3, "orphan_version_dir", 2))
        self.assertEqual([(a.op, a.path) for a in report.actions], [(CREATE_DIR, deep)])
        self.assertTrue(os.path.isdir(deep))

    def test_parents_made_by_the_first_attempt_are_listed_when_the_lock_turns_out_held_on_the_second_probe(self):
        deep, scenario, report = self.parents_then_orphan_on_the_second_attempt(True)

        self.assertEqual((report.exit_code, report.error.code, scenario.settles), (3, "lock_busy", 2))
        self.assertEqual([(a.op, a.path) for a in report.actions], [(CREATE_DIR, deep)])
        self.assertTrue(os.path.isdir(deep))

    def test_parents_made_by_the_first_attempt_are_listed_when_the_second_settle_step_fails_to_repair(self):
        failure = RepairFailed(Report.from_error("install", InstallerError("journal_invalid", "journal.json cannot be read"), False))

        deep, scenario, report = self.parents_then_orphan_on_the_second_attempt(False, settle_fails=failure)

        self.assertEqual((report.exit_code, report.error.code), (5, "journal_invalid"))
        self.assertEqual([(a.op, a.path) for a in report.actions], [(CREATE_DIR, deep)])

    def test_parents_made_by_the_first_attempt_are_listed_when_the_second_pass_fails_unexpectedly(self):
        deep, scenario, report = self.parents_then_orphan_on_the_second_attempt(False, settle_fails=RuntimeError("scripted"))

        self.assertEqual((report.exit_code, report.error.code), (3, "io_error"))
        self.assertEqual([(a.op, a.path) for a in report.actions], [(CREATE_DIR, deep)])

    def test_a_repair_done_by_a_first_attempt_that_also_lost_the_mkdir_is_still_a_warning_when_the_second_attempt_installs(self):
        harness = Harness(self.ws, faults=CrashAt("after_verify"))
        scenario = RootMkdirLost(self.ws, self.wheel, self.sha)
        with self.assertRaises(SimulatedCrash):
            harness.install(scenario.request())
        scenario.arm((2,))  # the repair reads the clock once, so the transaction id of attempt 1 is stamp 2
        usecase = scenario.usecase([])
        settle = usecase._recovery.settle
        calls = []

        def settle_then_lose_the_root(locations):
            notices = settle(locations)
            calls.append(notices)
            if len(calls) == 1:
                shutil.rmtree(scenario.root)  # the repaired root is gone before the preflight, so attempt 1 plans (and loses) the mkdir
            return notices

        usecase._recovery.settle = settle_then_lose_the_root
        usecase._lock.answers = [(False, scenario.vanish)]

        report = usecase.execute(scenario.request())

        self.assertEqual((report.exit_code, report.result, scenario.settles), (0, "installed", 2))
        self.assertEqual([w.code for w in report.warnings].count("recovered_interrupted_transaction"), 1)

    def test_a_repair_done_by_the_first_attempt_is_still_a_warning_when_the_second_attempt_installs(self):
        harness = Harness(self.ws, faults=CrashAt("after_verify"))
        scenario = BinTargetForeign(self.ws, self.wheel, self.sha)
        with self.assertRaises(SimulatedCrash):
            harness.install(scenario.request())
        scenario.arm((1,))
        usecase = scenario.usecase([])
        usecase._lock.answers = [(False, lambda: os.unlink(scenario.bin_path()))]  # the winner's link is gone again on attempt 2

        report = usecase.execute(scenario.request())

        self.assertEqual((report.exit_code, report.result, scenario.settles), (0, "installed", 2))
        self.assertEqual([w.code for w in report.warnings].count("recovered_interrupted_transaction"), 1)

    def test_a_repair_done_by_the_first_attempt_is_one_warning_not_two_when_the_second_attempt_is_unchanged(self):
        harness = Harness(self.ws, faults=CrashAt("after_verify"))
        scenario = BinTargetForeign(self.ws, self.wheel, self.sha)
        with self.assertRaises(SimulatedCrash):
            harness.install(scenario.request())
        scenario.arm((1,))
        usecase = scenario.usecase([])
        usecase._lock.answers = [(False, scenario.finish)]

        report = usecase.execute(scenario.request())

        self.assertEqual((report.exit_code, report.result, scenario.settles), (0, "unchanged", 2))
        self.assertEqual([w.code for w in report.warnings].count("recovered_interrupted_transaction"), 1)


class NotRaceSensitiveTest(unittest.TestCase):
    """Usage, input and environment refusals, and any other exception, are decided once and never probed."""

    def setUp(self):
        self.ws, self.wheel, self.sha = new_workspace(self)
        self.scenario = RootMkdirLost(self.ws, self.wheel, self.sha)

    def run_install(self, request, fs=None):
        if fs is not None:
            self.scenario.fs = fs
        return self.scenario.usecase([]).execute(request)

    def assert_decided_once(self, report, exit_code, code):
        self.assertEqual((report.exit_code, report.error.code), (exit_code, code), report.error)
        self.assertEqual((self.scenario.settles, self.scenario.lock.probes), (1, []))
        self.assertEqual(self.scenario.lock.acquired, [])

    def test_a_wrong_checksum_is_refused_after_one_attempt_and_no_probe(self):
        self.assert_decided_once(self.run_install(self.ws.install_request(self.wheel, "0" * 64)), 3, "checksum_mismatch")

    def test_a_missing_wheel_is_refused_after_one_attempt_and_no_probe(self):
        self.assert_decided_once(self.run_install(self.ws.install_request(os.path.join(os.path.dirname(self.wheel), "hermes_second_brain-9.9.9-py3-none-any.whl"), self.sha)), 3, "wheel_not_found")

    def test_a_root_on_user_data_is_refused_after_one_attempt_and_no_probe(self):
        locations = Locations(self.ws.config_dir, self.ws.bin_dir, self.ws.config_dir, self.ws.state_dir)
        request = dataclasses.replace(self.ws.install_request(self.wheel, self.sha), locations=locations)
        self.assert_decided_once(self.run_install(request), 3, "root_overlaps_user_data")

    def test_a_permission_error_while_preparing_the_root_stays_a_failed_step_after_one_attempt(self):
        fs = RecordingFileSystem()
        fs.fail_on("make_dir", error=PermissionError(13, "Permission denied"))

        report = self.run_install(self.ws.install_request(self.wheel, self.sha), fs)

        self.assert_decided_once(report, 4, "step_failed")
        self.assertEqual(report.error.message, "preparing the install root failed: PermissionError")

    def test_a_full_disk_while_preparing_the_root_stays_a_failed_step_after_one_attempt(self):
        fs = RecordingFileSystem()
        fs.fail_on("make_dir")

        self.assert_decided_once(self.run_install(self.ws.install_request(self.wheel, self.sha), fs), 4, "step_failed")


class RaceSensitiveSetTest(unittest.TestCase):
    def test_the_set_is_the_one_the_contract_lists(self):
        self.assertEqual(set(RACE_SENSITIVE), EXPECTED_RACE_SENSITIVE)
        self.assertTrue(set(RACE_SENSITIVE) <= set(ERROR_EXIT_CODES))

    def test_no_failed_or_busy_code_is_race_sensitive_and_every_code_refuses_or_is_inconsistent(self):
        self.assertNotIn("lock_busy", RACE_SENSITIVE)
        self.assertNotIn("step_failed", RACE_SENSITIVE)
        self.assertTrue({ERROR_EXIT_CODES[code] for code in RACE_SENSITIVE} <= {3, 5})


class NeverWaitsTest(unittest.TestCase):
    FORBIDDEN_IMPORTS = {"time", "os", "threading", "sched", "signal", "asyncio", "select", "subprocess", "socket"}

    def test_the_use_case_imports_nothing_that_could_wait_and_never_names_sleep(self):
        with open(install_module.__file__, encoding="utf-8") as stream:
            tree = ast.parse(stream.read())
        imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        imported |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertEqual(imported & self.FORBIDDEN_IMPORTS, set())
        self.assertEqual({name for name in names if "sleep" in name.lower() or "wait" in name.lower()}, set())

    def test_a_persisting_race_never_sleeps(self):
        ws, wheel, sha = new_workspace(self)
        scenario = RootMkdirLost(ws, wheel, sha)
        scenario.arm((1, 2, 3))
        usecase = scenario.usecase(["vanish", "free"])
        with mock.patch("time.sleep", side_effect=AssertionError("the installer must never wait")):
            report = usecase.execute(scenario.request())
        self.assertEqual(report.error.code, "state_changed")


class RepeatedRealRaceTest(ChildCase):
    """Real processes, real flock: four installers started together, ROUNDS times. The stress run of the acceptance card does 150 more."""

    ROUNDS = 10
    ACCEPTED_REFUSALS = ("lock_busy", "state_changed", "root_invalid", "root_not_dedicated")  # the set of RacingInstallersTest, unchanged

    def one_round(self):
        argv = self.install_argv("0.1.0")
        children = [self.spawn(argv, tag=f"racer{n}")[0] for n in range(4)]
        results = []
        for child in children:
            out, err = child.communicate(timeout=EXIT_SECONDS * 2)
            results.append((child.returncode, out.decode(), err.decode()))

        self.assertEqual({code for code, _, _ in results} - {0, 3}, set(), results)
        self.assertEqual([json.loads(out)["result"] for code, out, _ in results if code == 0].count("installed"), 1, results)
        for code, out, err in results:
            self.assertEqual(err, "")
            if code == 3:
                self.assertIn(json.loads(out)["error"]["code"], self.ACCEPTED_REFUSALS, out)
        self.assertEqual(Harness(self.ws).status().exit_code, 0)
        self.assertFalse(os.path.exists(os.path.join(self.ws.root, "journal.json")))
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])

    def test_repeated_races_end_in_one_installation_and_only_refusals_of_the_accepted_kinds(self):
        for number in range(self.ROUNDS):
            with self.subTest(round=number):
                self.setUp()
                self.one_round()


if __name__ == "__main__":
    unittest.main()
