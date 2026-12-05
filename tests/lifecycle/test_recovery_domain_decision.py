"""B7: the recovery decision is a pure function; every row of the INSTALLER_CONTRACT recovery table is tested here."""

import unittest

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.journal import new_journal
from sb_installer.domain.recovery import (RECOVERY_TABLE, ROLL_BACK, ROLL_FORWARD, UNINSTALL_ROLL_BACK, UNINSTALL_ROLL_FORWARD,
                                          decide_recovery)

ROOT = "/data/second-brain"
TXN = "20261125T120000Z-00000001"
V1 = "0.1.0-" + "a" * 12
V2 = "0.1.1-" + "b" * 12
V3 = "0.1.2-" + "c" * 12


def journal(operation, from_id, to_id, deleting=False):
    base = new_journal(ROOT, TXN, operation, from_id, to_id, None, None, None, False, False, ())
    return base.with_deleting() if deleting else base


class DecisionRowsTest(unittest.TestCase):
    def test_row_1_a_first_install_that_did_not_commit_is_rolled_back(self):
        self.assertEqual(decide_recovery(journal("install", None, V1), None).action, ROLL_BACK)

    def test_row_2_a_first_install_that_committed_is_rolled_forward(self):
        self.assertEqual(decide_recovery(journal("install", None, V1), V1).action, ROLL_FORWARD)

    def test_row_3_an_upgrade_that_did_not_commit_is_rolled_back(self):
        self.assertEqual(decide_recovery(journal("upgrade", V1, V2), V1).action, ROLL_BACK)

    def test_row_4_an_upgrade_that_committed_is_rolled_forward(self):
        self.assertEqual(decide_recovery(journal("upgrade", V1, V2), V2).action, ROLL_FORWARD)

    def test_row_5_a_rollback_that_did_not_commit_is_rolled_back(self):
        self.assertEqual(decide_recovery(journal("rollback", V2, V1), V2).action, ROLL_BACK)

    def test_row_6_a_rollback_that_committed_is_rolled_forward(self):
        self.assertEqual(decide_recovery(journal("rollback", V2, V1), V1).action, ROLL_FORWARD)

    def test_row_7_an_uninstall_that_has_not_started_deleting_is_rolled_back(self):
        self.assertEqual(decide_recovery(journal("uninstall", V2, None), V2).action, UNINSTALL_ROLL_BACK)

    def test_row_8_an_uninstall_that_is_deleting_is_always_rolled_forward(self):
        for manifest_id in (V2, None):
            with self.subTest(manifest_id=manifest_id):
                self.assertEqual(decide_recovery(journal("uninstall", V2, None, deleting=True), manifest_id).action, UNINSTALL_ROLL_FORWARD)

    def test_row_9_a_manifest_that_belongs_to_neither_side_is_an_invalid_journal(self):
        for operation, from_id, to_id in (("upgrade", V1, V2), ("rollback", V2, V1), ("install", None, V1)):
            with self.subTest(operation=operation):
                with self.assertRaises(InstallerError) as caught:
                    decide_recovery(journal(operation, from_id, to_id), V3)
                self.assertEqual((caught.exception.code, caught.exception.exit_code), ("journal_invalid", 5))

    def test_row_10_an_uninstall_whose_manifest_is_unrelated_and_not_deleting_is_invalid(self):
        with self.assertRaises(InstallerError):
            decide_recovery(journal("uninstall", V2, None), V3)

    def test_row_11_a_first_install_with_a_manifest_that_is_not_its_target_is_invalid(self):
        with self.assertRaises(InstallerError):
            decide_recovery(journal("install", None, V1), V2)

    def test_every_decision_carries_a_reason_for_the_report(self):
        self.assertTrue(decide_recovery(journal("upgrade", V1, V2), V1).reason)


class TableTest(unittest.TestCase):
    def test_the_documented_table_has_one_row_per_distinct_outcome(self):
        outcomes = {row.action for row in RECOVERY_TABLE}

        self.assertEqual(outcomes, {ROLL_BACK, ROLL_FORWARD, UNINSTALL_ROLL_BACK, UNINSTALL_ROLL_FORWARD, "journal_invalid"})
        self.assertEqual([row.number for row in RECOVERY_TABLE], list(range(1, len(RECOVERY_TABLE) + 1)))


if __name__ == "__main__":
    unittest.main()
