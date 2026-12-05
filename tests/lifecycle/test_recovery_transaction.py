"""Journal and backup inside the install/upgrade transaction: written before the first mutation, verified, cleaned up."""

import hashlib
import os
import unittest

from sb_installer.domain.crash_points import AFTER_BACKUP, AFTER_JOURNAL
from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import CrashAt, Workspace, content_snapshot, run_bounded
from lifecycle.recovery_support import (Harness, backup_names, backup_record_of, bin_link, crash_run, exists, journal_of, manifest_of,
                                        read_bytes, skill_file)


class Case(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)

    def request(self, version="0.1.0", **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def version_id(self, version):
        return make_version_id(version, self.ws.wheel(version)[1])

    def install(self, version="0.1.0", harness=None, **kwargs):
        report = (harness or Harness(self.ws)).install(self.request(version, **kwargs))
        self.assertIn(report.result, ("installed", "upgraded"), report.error)
        return report


class JournalWrittenBeforeTheFirstMutationTest(Case):
    def test_a_crash_right_after_the_journal_leaves_a_valid_journal_and_nothing_switched(self):
        crash_run(self.ws, AFTER_JOURNAL, self.request(skill=True))

        journal = journal_of(self.ws)
        self.assertEqual((journal.operation, journal.from_id, journal.to_id), ("install", None, self.version_id("0.1.0")))
        self.assertFalse(any(step.done for step in journal.steps))
        self.assertEqual((journal.bin_link, journal.skill_dir), (bin_link(self.ws), self.ws.skill_dir))
        self.assertTrue(journal.bin_link_created and journal.skill_dir_created)
        self.assertFalse(exists(self.ws, "current") or exists(self.ws, "manifest.json") or os.path.lexists(bin_link(self.ws)))
        self.assertFalse(os.path.lexists(skill_file(self.ws)))

    def test_the_journal_is_written_atomically_with_mode_0600(self):
        crash_run(self.ws, AFTER_JOURNAL, self.request())

        self.assertEqual(os.stat(os.path.join(self.ws.root, "journal.json")).st_mode & 0o777, 0o600)
        self.assertEqual([n for n in os.listdir(self.ws.root) if n.startswith(".journal")], [])

    def test_the_journal_names_the_temp_files_of_the_switch_steps(self):
        crash_run(self.ws, AFTER_JOURNAL, self.request(skill=True))

        journal = journal_of(self.ws)
        self.assertTrue(any(p.endswith("/.SKILL.md.tmp." + journal.txn) for p in journal.temp_paths))
        self.assertTrue(any(p.endswith("/.current.tmp." + journal.txn) for p in journal.temp_paths))

    def test_the_journal_exists_before_the_skill_bin_and_current_steps_touch_anything(self):
        harness = Harness(self.ws)
        self.install(harness=harness, skill=True)

        calls = [c for c in harness.fs.calls if c[0] in ("write_new_file", "symlink", "replace")]
        journal_first = next(i for i, c in enumerate(calls) if c[0] == "write_new_file" and ".journal.json.tmp." in c[1])
        skill_first = next(i for i, c in enumerate(calls) if c[0] == "write_new_file" and ".SKILL.md.tmp." in c[1])
        link_first = next(i for i, c in enumerate(calls) if c[0] == "symlink" and c[2].endswith("/second-brain") and c[2].startswith(self.ws.bin_dir))
        self.assertLess(journal_first, skill_first)
        self.assertLess(journal_first, link_first)

    def test_a_journal_that_cannot_be_written_refuses_before_any_switch_step(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("fsync_file", nth=1)

        report = harness.install(self.request(skill=True))

        self.assertEqual((report.result, report.exit_code), ("failed", 4))
        self.assertFalse(exists(self.ws, "journal.json") or exists(self.ws, "current") or os.path.lexists(bin_link(self.ws)))

    def test_each_step_is_marked_done_in_the_journal_when_it_completes(self):
        seen = []

        class Watching(CrashAt):
            def reach(inner, point):
                if os.path.exists(os.path.join(self.ws.root, "journal.json")):
                    seen.append((point, [s.name for s in journal_of(self.ws).steps if s.done]))
                super().reach(point)

        harness = Harness(self.ws, faults=Watching("none"))
        harness.faults.point = None
        self.install(harness=harness, skill=True)

        marks = dict(seen)
        self.assertEqual(marks["after_journal"], [])
        self.assertEqual(marks["after_skill"], ["write_skill"])
        self.assertEqual(marks["after_bin"], ["write_skill", "link_bin"])
        self.assertEqual(marks["after_current"], ["write_skill", "link_bin", "swap_current"])
        self.assertEqual(marks["after_manifest"], ["write_skill", "link_bin", "swap_current", "write_manifest"])


class DurableWriterOrderTest(Case):
    def test_manifest_journal_and_backup_are_written_with_fsync_file_then_replace_then_fsync_dir(self):
        harness = Harness(self.ws)
        self.install(harness=harness)
        self.install("0.1.1", harness=harness)

        for target in ("manifest.json", "journal.json", "backup.json"):
            with self.subTest(target=target):
                calls = harness.fs.calls
                replaces = [i for i, c in enumerate(calls) if c[0] == "replace" and c[2].endswith("/" + target)]
                self.assertTrue(replaces, target)
                for index in replaces:
                    temp = calls[index][1]
                    parent = os.path.dirname(calls[index][2])
                    self.assertIn(("fsync_file", temp), calls[:index])
                    self.assertIn(("fsync_dir", parent), calls[index + 1:])
                    self.assertGreater(index, max(i for i, c in enumerate(calls[:index]) if c == ("fsync_file", temp)))


class BackupStoreTest(Case):
    def test_a_first_install_takes_a_backup_with_no_items_and_removes_it_after_the_commit(self):
        crash_run(self.ws, AFTER_BACKUP, self.request())

        (txn,) = backup_names(self.ws)
        record = backup_record_of(self.ws, txn)
        self.assertEqual((record.operation, record.from_id, record.items), ("install", None, ()))
        self.install()
        self.assertEqual(backup_names(self.ws), [])
        self.assertTrue(os.path.isdir(os.path.join(self.ws.root, "backups")))

    def test_an_upgrade_backs_up_the_manifest_the_current_link_and_the_owned_skill_file(self):
        self.install(skill=True)
        old_manifest = read_bytes(os.path.join(self.ws.root, "manifest.json"))
        old_skill = read_bytes(skill_file(self.ws))
        crash_run(self.ws, AFTER_BACKUP, self.request("0.1.1", skill=True))

        txn = journal_of(self.ws).txn
        record = backup_record_of(self.ws, txn)
        self.assertEqual((record.operation, record.from_id, record.to_id), ("upgrade", self.version_id("0.1.0"), self.version_id("0.1.1")))
        self.assertTrue(record.skill_owned_before)
        self.assertEqual({i.name for i in record.items}, {"manifest.json", "current", "SKILL.md"})
        self.assertEqual(record.item("current").target, "versions/" + self.version_id("0.1.0"))
        self.assertEqual(read_bytes(os.path.join(self.ws.root, "backups", txn, "manifest.json")), old_manifest)
        self.assertEqual(read_bytes(os.path.join(self.ws.root, "backups", txn, "SKILL.md")), old_skill)
        self.assertEqual(record.item("manifest.json").sha256, hashlib.sha256(old_manifest).hexdigest())
        self.assertEqual(os.stat(os.path.join(self.ws.root, "backups", txn)).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(self.ws.root, "backups", txn, "manifest.json")).st_mode & 0o777, 0o600)

    def test_a_skill_file_the_installation_does_not_own_is_never_backed_up(self):
        self.install()
        crash_run(self.ws, AFTER_BACKUP, self.request("0.1.1", skill=True))

        record = backup_record_of(self.ws, journal_of(self.ws).txn)
        self.assertFalse(record.skill_owned_before)
        self.assertIsNone(record.item("SKILL.md"))

    def test_a_foreign_skill_file_is_refused_before_any_journal_or_backup_exists(self):
        os.makedirs(os.path.join(self.ws.skill_dir, "second-brain"))
        with open(skill_file(self.ws), "wb") as stream:
            stream.write(b"not ours")
        harness = Harness(self.ws)

        report = harness.install(self.request(skill=True))

        self.assertEqual((report.result, report.error.code), ("refused", "skill_target_foreign"))
        self.assertFalse(exists(self.ws, "journal.json") or exists(self.ws, "backups"))

    def test_after_an_upgrade_exactly_one_backup_is_kept_and_it_is_the_one_just_committed(self):
        self.install("0.1.0")
        self.install("0.1.1")
        first = backup_names(self.ws)
        self.install("0.1.2")
        second = backup_names(self.ws)

        self.assertEqual((len(first), len(second)), (1, 1))
        self.assertNotEqual(first, second)
        record = backup_record_of(self.ws, second[0])
        self.assertEqual((record.from_id, record.to_id), (self.version_id("0.1.1"), self.version_id("0.1.2")))
        self.assertEqual((manifest_of(self.ws).version_id, manifest_of(self.ws).previous_id), (record.to_id, record.from_id))


class VerifyBackupTest(Case):
    def corrupting(self, name):
        ws = self.ws

        class Corrupt(CrashAt):
            def reach(self_inner, point):
                super().reach(point)
                if point == AFTER_BACKUP:
                    directory = os.path.join(ws.root, "backups", journal_of(ws).txn)
                    with open(os.path.join(directory, name), "ab") as stream:
                        stream.write(b"tamper")
        faults = Corrupt("never")
        return faults

    def test_a_corrupted_manifest_copy_refuses_with_exit_3_and_changes_nothing(self):
        self.install(skill=True)
        request = self.request("0.1.1", skill=True)
        before = content_snapshot(self.ws.top)
        harness = Harness(self.ws, faults=self.corrupting("manifest.json"))

        report = run_bounded(self, harness.install, request)

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "backup_invalid"))
        self.assertEqual(self.without_lock(content_snapshot(self.ws.top)), self.without_lock(before))
        self.assertFalse(exists(self.ws, "journal.json"))
        self.assertEqual(backup_names(self.ws), [])
        self.assertEqual(sorted(os.listdir(os.path.join(self.ws.root, "versions"))), [self.version_id("0.1.0")])

    def test_a_corrupted_skill_copy_is_detected_too(self):
        self.install(skill=True)
        harness = Harness(self.ws, faults=self.corrupting("SKILL.md"))

        report = harness.install(self.request("0.1.1", skill=True))

        self.assertEqual((report.exit_code, report.error.code), (3, "backup_invalid"))

    def test_a_missing_backup_file_is_detected(self):
        self.install()
        ws = self.ws

        class Delete(CrashAt):
            def reach(self_inner, point):
                if point == AFTER_BACKUP:
                    os.unlink(os.path.join(ws.root, "backups", journal_of(ws).txn, "manifest.json"))
        report = Harness(self.ws, faults=Delete("never")).install(self.request("0.1.1"))

        self.assertEqual(report.error.code, "backup_invalid")

    @staticmethod
    def without_lock(snapshot):
        return {k: v for k, v in snapshot.items() if not k.endswith("/lock")}


class PostCommitStepsNeverFailTheCommandTest(Case):
    def test_a_journal_that_cannot_be_removed_after_the_commit_is_a_warning_not_a_failure(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("remove_file", nth=1, error=OSError(28, "No space left on device"))

        report = harness.install(self.request())

        self.assertEqual((report.result, report.exit_code), ("installed", 0))
        self.assertIn("cleanup_incomplete", [w.code for w in report.warnings])
        self.assertTrue(exists(self.ws, "journal.json"))
        self.assertEqual(manifest_of(self.ws).version_id, self.version_id("0.1.0"))

    def test_a_backup_retention_failure_after_the_commit_is_a_warning_too(self):
        self.install()
        self.install("0.1.1")
        harness = Harness(self.ws)
        harness.fs.fail_on("remove_tree", nth=3, error=OSError(5, "io error"))  # 1: staging, 2: prune of the oldest, 3: older backup

        report = harness.install(self.request("0.1.2"))

        self.assertEqual((report.result, report.exit_code), ("upgraded", 0))
        self.assertTrue(any(w.code == "cleanup_incomplete" for w in report.warnings))


class AbortCleansUpTest(Case):
    def test_a_failure_after_the_journal_undoes_everything_including_journal_and_backup(self):
        self.install()
        request = self.request("0.1.1")
        before = content_snapshot(self.ws.top)
        harness = Harness(self.ws)
        harness.fs.fail_on("replace", nth=5, error=OSError(5, "io error"))  # journal, 3 journal marks and backup.json come first

        report = harness.install(request)

        self.assertEqual((report.result, report.exit_code), ("failed", 4))
        self.assertFalse(exists(self.ws, "journal.json"))
        self.assertEqual(backup_names(self.ws), [])
        after = content_snapshot(self.ws.top)
        self.assertEqual({k: v for k, v in after.items() if not k.endswith("/lock")}, {k: v for k, v in before.items() if not k.endswith("/lock")})

    def test_a_failing_undo_keeps_journal_and_backup_and_reports_exit_5(self):
        self.install()
        request = self.request("0.1.1")
        harness = Harness(self.ws)
        harness.fs.fail_on("replace", nth=5, error=OSError(5, "io error"))
        harness.fs.fail_on("remove_file", nth=1, error=OSError(5, "io error"))

        report = harness.install(request)

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 5, "inconsistent_state"))
        self.assertIn("recover", report.error.message)
        self.assertTrue(exists(self.ws, "journal.json"))
        self.assertEqual(len(backup_names(self.ws)), 1)


if __name__ == "__main__":
    unittest.main()
