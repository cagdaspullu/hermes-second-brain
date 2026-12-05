"""The two name predicates that decide what counts as installer-made debris (C1-5). Pure unit tests."""

import os
import unittest

from sb_installer.adapters.system import SystemClock, SystemRandom
from sb_installer.domain.layout import SKELETON_NAMES, is_txn_dir_name, is_version_dir_name
from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import Harness, Workspace

SHA = "0123456789abcdef" * 4


class SkeletonNamesTest(unittest.TestCase):
    def test_the_skeleton_is_lock_tmp_versions_and_backups(self):
        self.assertEqual(SKELETON_NAMES, ("lock", "tmp", "versions", "backups"))


class TxnDirNameTest(unittest.TestCase):
    def test_accepts_the_txn_id_the_install_use_case_builds_with_the_fakes(self):
        ws = Workspace(self)
        harness = Harness(ws)
        wheel, sha = ws.wheel()

        report = harness.install(ws.install_request(wheel, sha, dry_run=True))

        staging = [os.path.basename(a.path) for a in report.actions if a.op == "cleanup_staging"]
        self.assertEqual(len(staging), 1)
        self.assertTrue(is_txn_dir_name(staging[0]), staging[0])

    def test_accepts_the_shape_of_the_txn_id_built_from_the_system_clock_and_random(self):
        txn_id = f"{SystemClock().utc_stamp()}-{SystemRandom().hex(4)}"

        self.assertTrue(is_txn_dir_name(txn_id), txn_id)

    def test_rejects_everything_that_is_not_exactly_a_txn_id(self):
        bad = ("", "..", ".", "a/b", "20261125T120000Z-0000000", "20261125T120000Z-000000001", "20261125T120000Z-0000000A",
               "20261125T120000Z-00000001\n", "20261125T120000Z-00000001\x00", "20261125T120000-00000001", "x20261125T120000Z-00000001",
               "20261125t120000z-00000001", "20261125T120000Z-0000000g", " 20261125T120000Z-00000001", "20261125T120000Z_00000001")
        for name in bad:
            with self.subTest(name=name):
                self.assertFalse(is_txn_dir_name(name))


class VersionDirNameTest(unittest.TestCase):
    def test_accepts_every_id_make_version_id_returns(self):
        for version in ("0.1.0", "1.0rc1", "1.0.post1", "1.0+local.1", "2.0.dev3"):
            with self.subTest(version=version):
                self.assertTrue(is_version_dir_name(make_version_id(version, SHA)))

    def test_accepts_the_id_the_install_use_case_plans(self):
        ws = Workspace(self)
        harness = Harness(ws)
        wheel, sha = ws.wheel("1.0+local.1")

        report = harness.install(ws.install_request(wheel, sha, dry_run=True))

        ids = {os.path.basename(os.path.dirname(a.path)) for a in report.actions if a.op == "build_venv"}
        self.assertEqual(ids, {make_version_id("1.0+local.1", sha)})
        self.assertTrue(is_version_dir_name(ids.pop()))

    def test_rejects_everything_that_is_not_exactly_a_version_id(self):
        good = make_version_id("0.1.0", SHA)
        bad = ("", "..", ".", "a/b", "0.1.0-" + SHA[:11], "0.1.0-" + SHA[:13], "0.1.0-" + SHA[:11] + "A", good + "\n", good + "\x00",
               good.upper(), "0.1.0", "-" + SHA[:12], "notes", "0.1.0-" + SHA[:11] + "g", "0.1.0 -" + SHA[:12], "0/1-" + SHA[:12])
        for name in bad:
            with self.subTest(name=name):
                self.assertFalse(is_version_dir_name(name))


if __name__ == "__main__":
    unittest.main()
