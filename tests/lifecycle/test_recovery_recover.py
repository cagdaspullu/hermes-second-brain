"""The recover command and the automatic settle step: journal repair, debris sweep, refusals and zero-write guarantees."""

import fcntl
import json
import os
import unittest

from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import CrashAt, SimulatedCrash, Workspace, content_snapshot, run_bounded
from lifecycle.recovery_support import (Harness, backup_names, bin_link, crash_run, exists, manifest_of, read_bytes, skill_file)
from lifecycle.test_installer_integration import AuditRecorder, write_or_process_events

TXN = "20261125T130000Z-0000abcd"


class Case(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def request(self, version, **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def install(self, version="0.1.0", **kwargs):
        report = self.harness.install(self.request(version, **kwargs))
        self.assertIn(report.result, ("installed", "upgraded"), report.error)

    def version_id(self, version):
        return make_version_id(version, self.ws.wheel(version)[1])

    def crashed_upgrade(self, point="after_current"):
        self.install("0.1.0", skill=True)
        crash_run(self.ws, point, self.request("0.1.1", skill=True))

    def stable(self):
        return {k: v for k, v in content_snapshot(self.ws.top).items() if not k.endswith("/lock")}


class NothingToRepairWritesNothingTest(Case):
    def test_recover_on_a_clean_install_is_unchanged_and_writes_nothing_not_even_the_lock(self):
        self.install("0.1.0", skill=True)
        before = self.ws.snapshot()
        mutations, locks = len(self.harness.fs.mutations()), len(self.harness.lock.acquired)

        report = self.harness.recover()

        self.assertEqual((report.result, report.exit_code, report.actions, report.preserved), ("unchanged", 0, (), ()))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual((len(self.harness.fs.mutations()), len(self.harness.lock.acquired)), (mutations, locks))

    def test_recover_without_any_installation_is_unchanged(self):
        before = self.ws.snapshot()

        report = self.harness.recover()

        self.assertEqual((report.result, report.exit_code), ("unchanged", 0))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertFalse(os.path.lexists(self.ws.root))

    def test_a_held_lock_does_not_matter_when_there_is_nothing_to_repair(self):
        self.install("0.1.0")
        held = os.open(os.path.join(self.ws.root, "lock"), os.O_RDWR)
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(os.close, held)

        self.assertEqual(run_bounded(self, self.harness.recover).result, "unchanged")


class RepairTest(Case):
    def test_an_upgrade_that_crashed_before_the_commit_is_rolled_back_exactly(self):
        self.install("0.1.0", skill=True)
        manifest_before, skill_before = read_bytes(os.path.join(self.ws.root, "manifest.json")), read_bytes(skill_file(self.ws))
        with open(self.ws.skill_source, "wb") as stream:
            stream.write(b"second skill\n")
        self.ws.skill_bytes = b"second skill\n"
        crash_run(self.ws, "after_current", self.request("0.1.1", skill=True))

        report = self.harness.recover()

        self.assertEqual((report.result, report.exit_code), ("recovered", 0))
        self.assertEqual(read_bytes(os.path.join(self.ws.root, "manifest.json")), manifest_before)
        self.assertEqual(read_bytes(skill_file(self.ws)), skill_before)
        self.assertEqual(os.readlink(os.path.join(self.ws.root, "current")), "versions/" + self.version_id("0.1.0"))
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "versions")), [self.version_id("0.1.0")])
        self.assertFalse(exists(self.ws, "journal.json"))
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])
        self.assertEqual(backup_names(self.ws), [])

    def test_a_first_install_that_crashed_is_rolled_back_to_nothing_installed(self):
        crash_run(self.ws, "after_current", self.request("0.1.0", skill=True))
        self.assertTrue(os.path.lexists(bin_link(self.ws)))

        report = self.harness.recover()

        self.assertEqual(report.result, "recovered")
        for path in (os.path.join(self.ws.root, "current"), os.path.join(self.ws.root, "manifest.json"), bin_link(self.ws), skill_file(self.ws),
                     os.path.dirname(skill_file(self.ws))):
            self.assertFalse(os.path.lexists(path), path)
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "versions")), [])
        self.assertEqual(self.harness.status().exit_code, 0)

    def test_an_upgrade_that_crashed_after_the_commit_is_rolled_forward_and_keeps_one_backup(self):
        self.install("0.1.0")
        self.install("0.1.1")
        crash_run(self.ws, "after_manifest", self.request("0.1.2"))

        report = self.harness.recover()

        self.assertEqual((report.result, report.exit_code), ("recovered", 0))
        self.assertEqual(manifest_of(self.ws).version_id, self.version_id("0.1.2"))
        self.assertEqual(sorted(os.listdir(os.path.join(self.ws.root, "versions"))), sorted([self.version_id("0.1.1"), self.version_id("0.1.2")]))
        self.assertEqual(len(backup_names(self.ws)), 1)
        self.assertIn("prune_version", [a.op for a in report.actions])

    def test_roll_forward_keeps_a_modified_old_version_and_reports_it(self):
        self.install("0.1.0")
        self.install("0.1.1")
        crash_run(self.ws, "after_manifest", self.request("0.1.2"))
        oldest = os.path.join(self.ws.root, "versions", self.version_id("0.1.0"))
        with open(os.path.join(oldest, "venv", "bin", "second-brain"), "wb") as stream:
            stream.write(b"edited\n")

        report = self.harness.recover()

        self.assertEqual([p.path for p in report.preserved], [oldest])
        self.assertTrue(os.path.isdir(oldest))
        self.assertFalse(exists(self.ws, "journal.json"))

    def test_a_journal_left_behind_after_the_commit_is_finished_by_the_next_command(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("remove_file", nth=1, error=OSError(28, "No space left on device"))
        self.assertEqual(harness.install(self.request("0.1.0")).result, "installed")
        self.assertTrue(exists(self.ws, "journal.json"))
        self.assertEqual(Harness(self.ws).status().exit_code, 5)

        report = Harness(self.ws).install(self.request("0.1.0"))

        self.assertEqual(report.result, "unchanged")
        self.assertIn("recovered_interrupted_transaction", [w.code for w in report.warnings])
        self.assertFalse(exists(self.ws, "journal.json"))

    def test_a_crash_inside_recover_after_the_lock_leaves_everything_for_the_next_recover(self):
        self.crashed_upgrade()
        before = self.stable()
        crashing = Harness(self.ws, faults=CrashAt("after_lock"))

        with self.assertRaises(SimulatedCrash):
            crashing.recover()

        self.assertEqual(self.stable(), before)
        again = self.harness.recover()
        self.assertEqual((again.result, again.exit_code), ("recovered", 0))
        self.assertEqual(self.harness.recover().result, "unchanged")

    def test_recover_releases_the_lock(self):
        self.crashed_upgrade()

        run_bounded(self, self.harness.recover)

        self.assertEqual(self.harness.lock.released, len(self.harness.lock.acquired))


class DebrisTest(Case):
    def test_the_leftovers_of_a_crash_before_the_journal_are_swept(self):
        self.install("0.1.0")
        crash_run(self.ws, "after_verify", self.request("0.1.1"))
        self.assertFalse(exists(self.ws, "journal.json"))
        self.assertEqual(self.harness.status().exit_code, 0, "status stays clean with debris and no journal")

        report = self.harness.recover()

        self.assertEqual(report.result, "recovered")
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "versions")), [self.version_id("0.1.0")])
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])

    def test_root_level_temp_names_are_swept_but_look_alikes_are_not(self):
        self.install("0.1.0")
        real = os.path.join(self.ws.root, f".current.tmp.{TXN}")
        os.symlink("versions/x", real)
        lookalike = os.path.join(self.ws.root, ".current.tmp.mine")
        with open(lookalike, "wb") as stream:
            stream.write(b"mine")

        report = self.harness.recover()

        self.assertEqual(report.result, "recovered")
        self.assertFalse(os.path.lexists(real))
        self.assertEqual(read_bytes(lookalike), b"mine")

    def test_a_version_dir_no_interrupted_transaction_names_is_reported_never_deleted(self):
        self.install("0.1.0")
        stray = os.path.join(self.ws.root, "versions", make_version_id("9.9.9", "f" * 64))
        os.makedirs(stray)
        with open(os.path.join(stray, "mine.txt"), "wb") as stream:
            stream.write(b"mine")

        report = self.harness.recover()

        self.assertEqual((report.result, [p.path for p in report.preserved]), ("unchanged", [stray]))
        self.assertEqual(read_bytes(os.path.join(stray, "mine.txt")), b"mine")

    def test_a_backup_dir_that_rollback_would_not_use_is_removed(self):
        self.install("0.1.0")
        self.install("0.1.1")
        (kept,) = backup_names(self.ws)
        extra = os.path.join(self.ws.root, "backups", "20261125T110000Z-0000dead")
        os.makedirs(extra)

        report = self.harness.recover()

        self.assertEqual(report.result, "recovered")
        self.assertEqual(backup_names(self.ws), [kept])

    def test_names_that_are_not_installer_made_are_never_touched(self):
        self.install("0.1.0")
        mine = {os.path.join(self.ws.root, "tmp", "mine"): b"1", os.path.join(self.ws.root, "backups", "notes.txt"): b"2",
                os.path.join(self.ws.root, "idea.md"): b"3"}
        for path, data in mine.items():
            with open(path, "wb") as stream:
                stream.write(data)
        before = self.ws.snapshot()

        report = self.harness.recover()

        self.assertEqual(report.result, "unchanged")
        self.assertEqual(self.ws.snapshot(), before)


class InvalidJournalTest(Case):
    def journal_path(self):
        return os.path.join(self.ws.root, "journal.json")

    def assert_refused_untouched(self, code="journal_invalid"):
        before = self.ws.snapshot()
        mutations = len(self.harness.fs.mutations())

        report = run_bounded(self, self.harness.recover)

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 5, code))
        self.assertEqual(self.ws.snapshot(), before, "nothing was deleted, nothing was written, not even the lock")
        self.assertEqual(len(self.harness.fs.mutations()), mutations)
        return report

    def test_garbage_is_reported_and_nothing_is_deleted(self):
        self.install("0.1.0")
        with open(self.journal_path(), "wb") as stream:
            stream.write(b"{not json")

        self.assert_refused_untouched()

    def test_a_temp_path_outside_the_installer_names_is_refused(self):
        self.crashed_upgrade()
        document = json.loads(read_bytes(self.journal_path()))
        victim = os.path.join(self.ws.top, "precious.txt")
        with open(victim, "wb") as stream:
            stream.write(b"precious")
        document["temp_paths"].append(victim)
        with open(self.journal_path(), "wb") as stream:
            stream.write(json.dumps(document).encode())

        self.assert_refused_untouched()
        self.assertEqual(read_bytes(victim), b"precious")

    def test_a_manifest_that_belongs_to_neither_side_of_the_journal_is_refused(self):
        self.crashed_upgrade()
        document = json.loads(read_bytes(self.journal_path()))
        document["from_id"], document["to_id"] = "0.9.0-" + "1" * 12, "0.9.1-" + "2" * 12
        with open(self.journal_path(), "wb") as stream:
            stream.write(json.dumps(document).encode())

        self.assert_refused_untouched()

    def test_a_skill_dir_in_the_journal_that_is_user_data_is_refused_and_nothing_is_written_there(self):
        self.crashed_upgrade()
        document = json.loads(read_bytes(self.journal_path()))
        document["skill_dir"] = self.ws.config_dir
        document["temp_paths"] = [p for p in document["temp_paths"] if "SKILL" not in p] + [self.ws.config_dir + f"/second-brain/.SKILL.md.tmp.{document['txn']}"]
        with open(self.journal_path(), "wb") as stream:
            stream.write(json.dumps(document).encode())
        sentinels = dict((p, read_bytes(p)) for p in self.ws.sentinels)

        self.assert_refused_untouched()

        self.assertEqual(sentinels, dict((p, read_bytes(p)) for p in self.ws.sentinels))
        self.assertEqual(os.listdir(self.ws.config_dir), ["config.toml"])

    def test_a_journal_larger_than_a_mebibyte_is_refused_unread(self):
        self.install("0.1.0")
        with open(self.journal_path(), "wb") as stream:
            stream.write(b" " * (1024 * 1024 + 1))

        self.assert_refused_untouched()

    def test_a_current_link_that_is_now_a_directory_is_reported_as_inconsistent_and_the_journal_stays(self):
        self.crashed_upgrade()
        os.unlink(os.path.join(self.ws.root, "current"))
        os.mkdir(os.path.join(self.ws.root, "current"))

        report = self.harness.recover()

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 5, "inconsistent_state"))
        self.assertTrue(exists(self.ws, "journal.json"))

    def test_an_install_refuses_with_the_same_exit_code_when_it_cannot_repair(self):
        self.install("0.1.0")
        with open(self.journal_path(), "wb") as stream:
            stream.write(b"junk")

        report = self.harness.install(self.request("0.1.1"))

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 5, "journal_invalid"))


class StatusAndDryRunNeverRepairTest(Case):
    def test_status_reports_exit_5_and_changes_nothing_while_a_journal_exists(self):
        self.crashed_upgrade()
        before = self.ws.snapshot()
        recorder = AuditRecorder.get()

        with recorder.recording():
            report = self.harness.status()

        self.assertEqual((report.exit_code, report.error.code), (5, "journal_present"))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual(write_or_process_events(recorder.events), [])

    def test_a_dry_run_of_any_command_reports_the_journal_and_changes_nothing(self):
        self.crashed_upgrade()
        request = self.request("0.1.1", skill=True, dry_run=True)
        before = self.ws.snapshot()
        locks = len(self.harness.lock.acquired)

        reports = (self.harness.install(request), self.harness.rollback(dry_run=True), self.harness.uninstall(dry_run=True))

        for report in reports:
            self.assertEqual((report.exit_code, report.error.code), (5, "journal_present"))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual(len(self.harness.lock.acquired), locks)

    def test_every_mutating_command_repairs_first_and_then_runs(self):
        for command in ("install", "rollback", "uninstall"):
            with self.subTest(command=command):
                self.ws = Workspace(self)
                self.harness = Harness(self.ws)
                self.install("0.1.0")
                self.install("0.1.1")
                crash_run(self.ws, "after_current", self.request("0.1.2"))
                report = {"install": lambda: self.harness.install(self.request("0.1.2")), "rollback": self.harness.rollback,
                          "uninstall": self.harness.uninstall}[command]()
                self.assertEqual(report.exit_code, 0, report.error)
                self.assertIn("recovered_interrupted_transaction", [w.code for w in report.warnings])
                self.assertFalse(exists(self.ws, "journal.json"))


class LockAndGuardTest(Case):
    def test_recover_with_work_to_do_refuses_when_another_process_holds_the_lock(self):
        self.crashed_upgrade()
        before = self.ws.snapshot()
        held = os.open(os.path.join(self.ws.root, "lock"), os.O_RDWR)
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(os.close, held)
        before = self.ws.snapshot()

        report = run_bounded(self, self.harness.recover, hung_message="recover waited for the lock instead of refusing")

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "lock_busy"))
        self.assertEqual(self.ws.snapshot(), before)

    def test_a_backups_entry_that_is_a_link_is_refused_and_never_followed(self):
        self.install("0.1.0")
        elsewhere = self.ws.path("elsewhere")
        os.makedirs(os.path.join(elsewhere, "20261125T110000Z-0000dead"))
        os.rmdir(os.path.join(self.ws.root, "backups")) if os.path.isdir(os.path.join(self.ws.root, "backups")) else None
        os.symlink(elsewhere, os.path.join(self.ws.root, "backups"))

        for call in (self.harness.recover, self.harness.rollback, self.harness.uninstall):
            report = call()
            self.assertEqual((report.error.code, report.exit_code), ("root_invalid", 3))
        self.assertTrue(os.path.isdir(os.path.join(elsewhere, "20261125T110000Z-0000dead")))

    def test_recover_refuses_a_root_that_overlaps_the_config_dir(self):
        os.makedirs(self.ws.config_dir, exist_ok=True)
        from sb_installer.domain.locations import Locations
        from sb_installer.usecases.requests import RecoverRequest
        locations = Locations(root=self.ws.config_dir, bin_dir=self.ws.bin_dir, config_dir=self.ws.config_dir, state_dir=self.ws.state_dir)

        report = self.harness.recover_case.execute(RecoverRequest(locations))

        self.assertEqual((report.error.code, report.exit_code), ("root_overlaps_user_data", 3))


if __name__ == "__main__":
    unittest.main()
