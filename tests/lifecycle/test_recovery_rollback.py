"""B3: rollback restores the previous version exactly; refuses without a target, on tampering; dry run writes nothing."""

import os
import unittest

from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import Workspace, content_snapshot, run_bounded
from lifecycle.recovery_support import (Harness, backup_names, bin_link, exists, manifest_of, read_bytes, sentinel_view, skill_file)
from lifecycle.test_installer_integration import AuditRecorder, write_or_process_events


class Case(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def request(self, version, **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def install(self, version, **kwargs):
        report = self.harness.install(self.request(version, **kwargs))
        self.assertIn(report.result, ("installed", "upgraded"), report.error)
        return report

    def version_id(self, version):
        return make_version_id(version, self.ws.wheel(version)[1])

    def set_skill(self, data):
        with open(self.ws.skill_source, "wb") as stream:
            stream.write(data)
        self.ws.skill_bytes = data

    def stable(self, snapshot):
        return {k: v for k, v in snapshot.items() if not k.endswith("/lock")}


class RollbackRestoresTheOldVersionTest(Case):
    def upgraded(self, skill=True):
        self.install("0.1.0", skill=skill)
        self.first_manifest = read_bytes(os.path.join(self.ws.root, "manifest.json"))
        self.first_skill = self.ws.skill_bytes
        self.set_skill(b"newer skill\n")
        self.install("0.1.1", skill=skill)

    def test_the_old_version_is_current_again_with_exactly_its_old_manifest(self):
        self.upgraded()
        sentinels = sentinel_view(self.ws)

        report = self.harness.rollback()

        self.assertEqual((report.result, report.exit_code, report.dry_run), ("rolled_back", 0, False))
        self.assertEqual(read_bytes(os.path.join(self.ws.root, "manifest.json")), self.first_manifest)
        self.assertEqual(os.readlink(os.path.join(self.ws.root, "current")), "versions/" + self.version_id("0.1.0"))
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "versions")), [self.version_id("0.1.0")])
        self.assertEqual(sentinel_view(self.ws), sentinels)

    def test_the_skill_file_has_its_previous_bytes_and_the_bin_link_still_points_at_the_entry_script(self):
        self.upgraded()

        self.harness.rollback()

        self.assertEqual(read_bytes(skill_file(self.ws)), self.first_skill)
        self.assertEqual(os.readlink(bin_link(self.ws)), os.path.join(self.ws.root, "current", "venv", "bin", "second-brain"))
        self.assertEqual(self.harness.status().result, "unchanged")

    def test_the_rollback_record_is_the_result_the_actions_and_the_manifest_ids(self):
        self.upgraded()

        report = self.harness.rollback()

        self.assertEqual([a.op for a in report.actions], ["acquire_lock", "restore_skill", "swap_current", "write_manifest", "prune_version"])
        self.assertEqual((manifest_of(self.ws).version_id, manifest_of(self.ws).previous_id), (self.version_id("0.1.0"), None))

    def test_journal_backups_and_staging_are_gone_afterwards(self):
        self.upgraded()

        self.harness.rollback()

        self.assertFalse(exists(self.ws, "journal.json"))
        self.assertEqual(backup_names(self.ws), [])
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])
        self.assertEqual((self.harness.lock.released, len(self.harness.lock.acquired)), (len(self.harness.lock.acquired),) * 2)

    def test_what_the_upgrade_created_is_removed_again(self):
        self.install("0.1.0", bin_link=False)
        self.install("0.1.1", skill=True)
        self.assertTrue(os.path.lexists(skill_file(self.ws)))

        self.harness.rollback()

        self.assertFalse(os.path.lexists(skill_file(self.ws)))
        self.assertFalse(os.path.lexists(os.path.dirname(skill_file(self.ws))))
        self.assertEqual(os.listdir(self.ws.skill_dir), [])
        self.assertIsNone(manifest_of(self.ws).skill)

    def test_a_bin_link_the_upgrade_created_is_removed_again(self):
        self.install("0.1.0", bin_link=False)
        self.install("0.1.1")
        self.assertTrue(os.path.islink(bin_link(self.ws)))

        report = self.harness.rollback()

        self.assertFalse(os.path.lexists(bin_link(self.ws)))
        self.assertIn("remove_bin", [a.op for a in report.actions])
        self.assertIsNone(manifest_of(self.ws).bin_link)

    def test_after_a_rollback_the_same_upgrade_can_be_done_again(self):
        self.upgraded()
        self.harness.rollback()

        report = self.harness.install(self.request("0.1.1", skill=True))

        self.assertEqual(report.result, "upgraded")


class RollbackRefusalsTest(Case):
    def assert_refused(self, code, harness_call=None):
        before = self.stable(content_snapshot(self.ws.top))
        calls = len(self.harness.runner.calls)
        mutations = len(self.harness.fs.mutations())

        report = run_bounded(self, harness_call or self.harness.rollback)

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, code))
        self.assertEqual(self.stable(content_snapshot(self.ws.top)), before)
        self.assertEqual(len(self.harness.fs.mutations()), mutations)
        self.assertEqual(len(self.harness.runner.calls), calls)
        return report

    def test_a_second_rollback_has_no_target(self):
        self.install("0.1.0")
        self.install("0.1.1")
        self.assertEqual(self.harness.rollback().result, "rolled_back")

        self.assert_refused("no_rollback_target")

    def test_a_single_install_has_no_target(self):
        self.install("0.1.0")

        self.assert_refused("no_rollback_target")

    def test_nothing_installed_has_no_target(self):
        self.assert_refused("no_rollback_target")

    def test_a_retained_version_whose_files_were_tampered_with_is_refused(self):
        self.install("0.1.0")
        self.install("0.1.1")
        script = os.path.join(self.ws.root, "versions", self.version_id("0.1.0"), "venv", "bin", "second-brain")
        with open(script, "ab") as stream:
            stream.write(b"tamper")

        self.assert_refused("drift_present")

    def test_a_backup_that_disagrees_with_the_retained_version_is_refused(self):
        self.install("0.1.0")
        self.install("0.1.1")
        (txn,) = backup_names(self.ws)
        path = os.path.join(self.ws.root, "backups", txn, "manifest.json")
        with open(path, "ab") as stream:
            stream.write(b" ")

        self.assert_refused("backup_invalid")

    def test_two_backups_that_both_qualify_are_refused_as_invalid(self):
        self.install("0.1.0")
        self.install("0.1.1")
        (txn,) = backup_names(self.ws)
        import shutil
        shutil.copytree(os.path.join(self.ws.root, "backups", txn), os.path.join(self.ws.root, "backups", "20261125T120001Z-0000ffff"))
        record = os.path.join(self.ws.root, "backups", "20261125T120001Z-0000ffff", "backup.json")
        with open(record, "rb") as stream:
            data = stream.read().replace(txn.encode(), b"20261125T120001Z-0000ffff")
        with open(record, "wb") as stream:
            stream.write(data)

        self.assert_refused("backup_invalid")

    def test_a_held_lock_is_refused_and_nothing_changes(self):
        import fcntl
        self.install("0.1.0")
        self.install("0.1.1")
        held = os.open(os.path.join(self.ws.root, "lock"), os.O_RDWR)
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(os.close, held)

        self.assert_refused("lock_busy")


class RollbackDryRunTest(Case):
    def test_a_dry_run_prints_the_plan_of_the_real_run_and_writes_nothing(self):
        self.install("0.1.0", skill=True)
        self.set_skill(b"newer skill\n")
        self.install("0.1.1", skill=True)
        before = self.ws.snapshot()
        mutations = len(self.harness.fs.mutations())
        locks = len(self.harness.lock.acquired)
        recorder = AuditRecorder.get()

        with recorder.recording():
            planned = self.harness.rollback(dry_run=True)

        self.assertEqual((planned.result, planned.dry_run, planned.exit_code), ("dry_run", True, 0))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual(len(self.harness.fs.mutations()), mutations)
        self.assertEqual(len(self.harness.lock.acquired), locks, "a dry run takes no lock")
        self.assertEqual(write_or_process_events(recorder.events), [])
        real = self.harness.rollback()
        self.assertEqual([(a.op, a.path) for a in planned.actions], [(a.op, a.path) for a in real.actions])

    def test_a_dry_run_without_a_target_is_refused_like_the_real_run(self):
        self.install("0.1.0")

        report = self.harness.rollback(dry_run=True)

        self.assertEqual((report.result, report.error.code), ("refused", "no_rollback_target"))


if __name__ == "__main__":
    unittest.main()
