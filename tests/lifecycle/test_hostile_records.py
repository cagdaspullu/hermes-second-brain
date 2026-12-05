"""S2 (journal and backup part): a tampered journal.json or backup.json is refused; nothing is deleted or written.

Evidence: CPython 3.11.18 sandbox only. The state under attack is a real upgrade killed mid-way, so journal.json, backups/<txn>,
the new version dir and the staging dir all exist when the records are tampered with.
"""

import json
import os
import unittest

from lifecycle.hostile_support import crashed_upgrade, hashlib_sha256, journal_mutations, plant_victims, read, record_mutations, snapshot_without_lock, write
from lifecycle.installer_fakes import Harness


class RecordCase(unittest.TestCase):
    def crash(self, point="after_backup", new_skill=True):
        self.ws, self.txn, self.wheel, self.sha = crashed_upgrade(self, point, new_skill)
        self.journal_path = os.path.join(self.ws.root, "journal.json")
        self.record_path = os.path.join(self.ws.root, "backups", self.txn, "backup.json")
        self.victim_link, self.config_skill = plant_victims(self.ws)
        return self.ws


class TamperedJournalTest(RecordCase):
    def test_every_tampered_journal_makes_recover_and_every_other_command_stop_with_exit_5_and_change_nothing(self):
        self.crash()
        names = [name for name, _ in journal_mutations(self.ws, json.loads(read(self.journal_path)))]
        self.assertGreaterEqual(len(names), 30)
        for index, name in enumerate(names):
            with self.subTest(journal=name):
                self.crash()
                _, data = journal_mutations(self.ws, json.loads(read(self.journal_path)))[index]
                write(self.journal_path, data)
                before = self.ws.snapshot(self.ws.top)
                harness = Harness(self.ws)

                for label, call in (("recover", harness.recover), ("uninstall", harness.uninstall), ("rollback", harness.rollback),
                                    ("install", lambda: harness.install(self.ws.install_request(self.wheel, self.sha, skill=True))),
                                    ("status", harness.status)):
                    report = call()
                    self.assertEqual((report.exit_code, report.error.code in ("journal_invalid", "journal_present")), (5, True), (label, report.error))

                self.assertEqual(self.ws.snapshot(self.ws.top), before, "nothing is deleted, written or even locked")
                self.assertTrue(os.path.islink(self.victim_link))


class TamperedBackupRecordTest(RecordCase):
    def test_rollback_refuses_every_tampered_backup_json_with_backup_invalid_and_changes_nothing(self):
        for index in range(19):
            with self.subTest(index=index):
                ws = self.crash_then_settle()
                path = os.path.join(ws.root, "backups")
                txn = os.listdir(path)[0]
                record_path = os.path.join(path, txn, "backup.json")
                name, data = record_mutations(json.loads(read(record_path)))[index]
                write(record_path, data)
                before = ws.snapshot(ws.top)

                report = Harness(ws).rollback()

                self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "backup_invalid"), name)
                self.assertEqual(ws.snapshot(ws.top), before, name)

    def crash_then_settle(self):
        """An upgrade that completed: backups/<txn> is the rollback target."""
        from lifecycle.hostile_support import install_versions
        from lifecycle.installer_fakes import Workspace

        ws = Workspace(self)
        install_versions(self, ws)
        return ws


class RecoverNeedsABackupOnlyWhenItRestoresSomethingTest(RecordCase):
    def test_a_tampered_skill_backup_is_never_written_back_and_recover_stops_before_it_changes_anything(self):
        self.crash("after_skill")
        item = os.path.join(self.ws.root, "backups", self.txn, "SKILL.md")
        write(item, b"attacker controlled skill text\n")
        before = snapshot_without_lock(self.ws)

        report = Harness(self.ws).recover()

        self.assertEqual((report.exit_code, report.error.code), (3, "backup_invalid"), report.error)
        self.assertEqual(snapshot_without_lock(self.ws), before, "nothing was repaired, nothing was deleted: the journal and backup stay for a decision")
        self.assertNotIn(b"attacker controlled", read(os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")))

    def test_a_tampered_backup_json_cannot_make_recover_write_anything_the_committed_manifest_does_not_list(self):
        self.crash("after_skill")
        committed = json.loads(read(os.path.join(self.ws.root, "manifest.json")))
        expected = next(e["sha256"] for e in committed["entries"] if e["path"].endswith("second-brain/SKILL.md"))
        write(self.record_path, b"{\"schema_version\": 2}")

        report = Harness(self.ws).recover()

        self.assertEqual((report.exit_code, report.error), (0, None))
        self.assertEqual(hashlib_sha256(read(os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md"))), expected,
                         "the bytes come from the backup item but are checked against the committed manifest, not against backup.json")
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "backups")), [])

    def test_a_tampered_backup_that_the_repair_does_not_need_is_discarded_with_its_transaction_and_the_previous_state_is_restored(self):
        self.crash("after_journal")
        os.makedirs(os.path.join(self.ws.root, "backups", self.txn), exist_ok=True)
        write(os.path.join(self.ws.root, "backups", self.txn, "backup.json"), b"{not json")

        report = Harness(self.ws).recover()

        self.assertEqual((report.exit_code, report.error), (0, None))
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "backups")), [])
        self.assertTrue(os.path.islink(self.victim_link))
        self.assertEqual(read(self.config_skill), b"a user file that happens to be named SKILL.md")


if __name__ == "__main__":
    unittest.main()
