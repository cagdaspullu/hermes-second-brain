"""P2.3 additions to the pure naming rules and the error table."""

import unittest

from sb_installer.domain.errors import ERROR_EXIT_CODES, InstallerError
from sb_installer.domain.layout import Layout, is_root_temp_name, txn_temp_paths

TXN = "20261125T120000Z-00000001"
ROOT = "/data/second-brain"


class ErrorCodesTest(unittest.TestCase):
    def test_the_p23_codes_map_to_the_documented_exits(self):
        self.assertEqual(ERROR_EXIT_CODES["no_rollback_target"], 3)
        self.assertEqual(ERROR_EXIT_CODES["backup_invalid"], 3)
        self.assertEqual(ERROR_EXIT_CODES["journal_invalid"], 5)

    def test_journal_invalid_is_an_inconsistent_state_not_a_refusal(self):
        self.assertEqual(InstallerError("journal_invalid", "x").exit_code, 5)


class BackupLayoutTest(unittest.TestCase):
    def test_paths_of_the_backup_store_and_the_journal_temp_file(self):
        layout = Layout(ROOT)

        self.assertEqual(layout.backups, ROOT + "/backups")
        self.assertEqual(layout.backup_dir(TXN), f"{ROOT}/backups/{TXN}")
        self.assertEqual(layout.backup_record(TXN), f"{ROOT}/backups/{TXN}/backup.json")
        self.assertEqual(layout.backup_file(TXN, "manifest.json"), f"{ROOT}/backups/{TXN}/manifest.json")
        self.assertEqual(layout.temp_journal(TXN), f"{ROOT}/.journal.json.tmp.{TXN}")


class RootTempNameTest(unittest.TestCase):
    def test_accepts_exactly_the_temp_names_the_installer_derives_from_a_txn_id(self):
        layout = Layout(ROOT)
        derived = (layout.temp_current(TXN), layout.temp_manifest(TXN), layout.temp_journal(TXN), layout.temp_current(TXN + ".undo"))
        for path in derived:
            with self.subTest(path=path):
                self.assertTrue(is_root_temp_name(path.rsplit("/", 1)[1]))

    def test_rejects_everything_else(self):
        for name in ("", "current", ".current.tmp", ".current.tmp.x", f".current.tmp.{TXN}.keep", f".other.tmp.{TXN}", f"x.current.tmp.{TXN}",
                     f".current.tmp.{TXN}\n", f".manifest.json.tmp.{TXN}.undo.undo", "journal.json"):
            with self.subTest(name=name):
                self.assertFalse(is_root_temp_name(name))


class TxnTempPathsTest(unittest.TestCase):
    def test_lists_the_root_level_names_and_the_skill_temp_names(self):
        paths = txn_temp_paths(ROOT, TXN, "/skills")

        self.assertIn(f"{ROOT}/.current.tmp.{TXN}", paths)
        self.assertIn(f"{ROOT}/.manifest.json.tmp.{TXN}", paths)
        self.assertIn(f"{ROOT}/.journal.json.tmp.{TXN}", paths)
        self.assertIn(f"/skills/second-brain/.SKILL.md.tmp.{TXN}", paths)
        self.assertEqual(len(paths), len(set(paths)))

    def test_without_a_skill_dir_there_are_no_skill_names(self):
        self.assertFalse([p for p in txn_temp_paths(ROOT, TXN, None) if "SKILL" in p])


if __name__ == "__main__":
    unittest.main()
