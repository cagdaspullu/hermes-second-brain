"""Every single filesystem mutation of an operation is failed (F1) or crashed (F2) in turn; `recover` then ends in the whole
previous or the whole new state, never in between, and a second recover has nothing to do."""

import os
import unittest

from lifecycle.crash_matrix import prepare
from lifecycle.installer_fakes import MUTATING_CALLS, RecordingFileSystem, SimulatedCrash, Workspace
from lifecycle.recovery_support import (Harness, Stash, backup_names, bin_link, exists, journal_of, sentinel_view, skill_file,
                                        view_of)

OPERATIONS = ("first_install", "upgrade", "rollback", "uninstall")


class CrashingFileSystem(RecordingFileSystem):
    """Raises SimulatedCrash (a BaseException: process death) before or after the n-th mutating call."""

    def __init__(self, nth, after):
        super().__init__()
        self._nth, self._after, self._seen = nth, after, 0

    def __getattr__(self, name):
        inner = super().__getattr__(name)
        if name not in MUTATING_CALLS:
            return inner

        def call(*args, **kwargs):
            self._seen += 1
            hit = self._seen == self._nth
            if hit and not self._after:
                raise SimulatedCrash(f"before mutation {self._nth}")
            result = inner(*args, **kwargs)
            if hit and self._after:
                raise SimulatedCrash(f"after mutation {self._nth}")
            return result
        return call


class Sweep(unittest.TestCase):
    def prepared(self, operation):
        ws = Workspace(self)
        run = prepare(operation, ws, Harness(ws))
        stash = Stash(self, ws)
        previous = view_of(ws)
        counting = Harness(ws)
        self.assertIn(run(counting).exit_code, (0,))
        new = view_of(ws)
        stash.restore()
        return ws, run, stash, previous, new, len(counting.fs.mutations())

    def assert_recover_settles(self, ws, previous, new, sentinels):
        first = Harness(ws).recover()
        self.assertEqual((first.exit_code, first.error), (0, None), first)
        self.assertIn(view_of(ws), (previous, new))
        self.assertEqual(sentinel_view(ws), sentinels)
        self.assertEqual(Harness(ws).recover().result, "unchanged")
        self.assertEqual(Harness(ws).status().exit_code, 0)


class EveryFailedWriteOfAnOperationTest(Sweep):
    def test_recover_settles_after_any_single_failed_write_of_any_operation(self):
        for operation in OPERATIONS:
            ws, run, stash, previous, new, writes = self.prepared(operation)
            for nth in range(1, writes + 1):
                with self.subTest(operation=operation, failing_write=nth):
                    stash.restore()
                    sentinels = sentinel_view(ws)
                    failing = Harness(ws)
                    failing.fs.fail_on_mutation(nth)

                    outcome = run(failing)

                    self.assertIn(outcome.exit_code, (0, 3, 4, 5), outcome)
                    self.assert_recover_settles(ws, previous, new, sentinels)


class EveryCrashDuringAnOperationTest(Sweep):
    def test_recover_settles_after_a_crash_before_or_after_any_single_write_of_any_operation(self):
        for operation in OPERATIONS:
            ws, run, stash, previous, new, writes = self.prepared(operation)
            for nth in range(1, writes + 1):
                for after in (False, True):
                    with self.subTest(operation=operation, crashing_write=nth, after=after):
                        stash.restore()
                        sentinels = sentinel_view(ws)
                        with self.assertRaises(SimulatedCrash):
                            run(Harness(ws, fs=CrashingFileSystem(nth, after)))

                        self.assert_recover_settles(ws, previous, new, sentinels)


class AnUninstallWhoseJournalCannotBeRemovedTest(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.run_uninstall = prepare("uninstall", self.ws, Harness(self.ws))

    def journal_removal(self):
        """Index (1-based) of the mutation of a normal uninstall that removes journal.json."""
        probe = Harness(self.ws)
        stash = Stash(self, self.ws)
        self.run_uninstall(probe)
        stash.restore()
        journal = os.path.join(self.ws.root, "journal.json")
        removals = [i for i, call in enumerate(probe.fs.mutations(), 1) if call[0] == "remove_file" and call[1] == journal]
        self.assertEqual(len(removals), 1)
        return removals[0]

    def test_the_uninstall_reports_the_leftover_and_keeps_the_backup_until_the_journal_is_gone(self):
        nth = self.journal_removal()
        failing = Harness(self.ws)
        failing.fs.fail_on_mutation(nth)

        report = self.run_uninstall(failing)

        self.assertEqual((report.result, report.exit_code), ("uninstalled", 0))
        self.assertIn("cleanup_incomplete", [w.code for w in report.warnings])
        self.assertTrue(exists(self.ws, "journal.json"))
        self.assertIn(journal_of(self.ws).txn, backup_names(self.ws), "the backup must outlive the journal")

    def test_the_next_recover_finishes_the_uninstall_and_a_second_one_has_nothing_to_do(self):
        nth = self.journal_removal()
        failing = Harness(self.ws)
        failing.fs.fail_on_mutation(nth)
        self.run_uninstall(failing)
        sentinels = sentinel_view(self.ws)

        recovered = Harness(self.ws).recover()

        self.assertEqual((recovered.result, recovered.exit_code), ("recovered", 0))
        self.assertFalse(os.path.lexists(self.ws.root))
        self.assertFalse(os.path.lexists(bin_link(self.ws)) or os.path.lexists(skill_file(self.ws)))
        self.assertEqual(sentinel_view(self.ws), sentinels)
        again = Harness(self.ws).recover()
        self.assertEqual((again.result, again.exit_code, again.actions), ("unchanged", 0, ()))

    def test_recover_finishes_a_committed_uninstall_even_when_its_backup_is_gone(self):
        nth = self.journal_removal()
        failing = Harness(self.ws)
        failing.fs.fail_on_mutation(nth)
        self.run_uninstall(failing)
        backups = os.path.join(self.ws.root, "backups")
        for name in os.listdir(backups):
            Harness(self.ws).fs.remove_tree(os.path.join(backups, name))

        recovered = Harness(self.ws).recover()

        self.assertEqual((recovered.result, recovered.exit_code, recovered.error), ("recovered", 0, None))
        self.assertFalse(os.path.lexists(self.ws.root))


def mutation_number(harness, name, path_part):
    """1-based index of the first mutating call `name` whose first argument contains `path_part`."""
    for index, call in enumerate(harness.fs.mutations(), 1):
        if call[0] == name and path_part in call[1]:
            return index
    raise AssertionError(f"no {name} on {path_part}")


class NamedFailuresTest(Sweep):
    def test_an_uninstall_that_stops_while_deleting_leaves_manifest_and_a_deleting_journal_and_recover_finishes_it(self):
        ws, run, stash, previous, new, _ = self.prepared("uninstall")
        probe = Harness(ws)
        run(probe)
        nth = mutation_number(probe, "remove_file", os.sep + "current")
        stash.restore()
        failing = Harness(ws)
        failing.fs.fail_on_mutation(nth)

        report = run(failing)

        self.assertEqual((report.exit_code, report.error.code), (5, "inconsistent_state"))
        self.assertTrue(exists(ws, "manifest.json"))
        self.assertTrue(journal_of(ws).deleting)
        self.assert_recover_settles(ws, previous, new, sentinel_view(ws))
        self.assertEqual(view_of(ws), new)

    def test_a_first_install_that_dies_after_writing_the_skill_temp_file_leaves_no_skill_directory(self):
        ws, run, stash, previous, new, _ = self.prepared("first_install")
        probe = Harness(ws)
        run(probe)
        nth = mutation_number(probe, "write_new_file", ".SKILL.md.tmp.")
        stash.restore()
        with self.assertRaises(SimulatedCrash):
            run(Harness(ws, fs=CrashingFileSystem(nth, after=True)))
        self.assertTrue(os.path.isdir(os.path.dirname(skill_file(ws))))

        self.assert_recover_settles(ws, previous, new, sentinel_view(ws))

        self.assertEqual(view_of(ws), previous)
        self.assertEqual(os.listdir(ws.skill_dir), [])

    def test_a_rollback_whose_prune_fails_keeps_journal_and_backup_so_recover_can_finish_it(self):
        ws, run, stash, previous, new, _ = self.prepared("rollback")
        probe = Harness(ws)
        run(probe)
        nth = mutation_number(probe, "remove_tree", os.path.join("versions", "0.1.1"))
        stash.restore()
        failing = Harness(ws)
        failing.fs.fail_on_mutation(nth)

        report = run(failing)

        self.assertEqual((report.result, report.exit_code), ("rolled_back", 0))
        self.assertIn("cleanup_incomplete", [w.code for w in report.warnings])
        self.assertTrue(exists(ws, "journal.json"))
        self.assertIn(journal_of(ws).txn, backup_names(ws))
        self.assert_recover_settles(ws, previous, new, sentinel_view(ws))
        self.assertEqual(view_of(ws), new)


if __name__ == "__main__":
    unittest.main()
