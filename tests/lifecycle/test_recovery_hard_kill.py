"""B2 and the real-venv halves of B3/B5: a REAL process is killed with os._exit(137) mid-upgrade, then recovered.

CPython 3.11.18 sandbox evidence only (test-only runner, pip --ignore-requires-python). A hard kill of the process is not a power loss.
"""

import json
import os
import unittest

from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import Workspace, sha256_bytes
from lifecycle.installer_integration import build_wheel, run_installed_cli, run_installer
from lifecycle.recovery_support import Stash, manifest_of, read_bytes, sentinel_view, view_of

KILL = 137


class RealCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.v1, self.v2 = build_wheel("0.1.0"), build_wheel("0.1.1")
        self.skill = ["--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir, "--skill-sha256", sha256_bytes(self.ws.skill_bytes)]

    def run_json(self, *argv, leading=()):
        code, out, err = run_installer(self.ws, list(leading) + list(argv))
        self.assertEqual(err, "", err)
        return code, json.loads(out)

    def install_args(self, wheel, *extra):
        return ["install", "--wheel", wheel.path, "--sha256", wheel.sha256, "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json", *extra]

    def root_args(self, command, *extra):
        return [command, "--prefix", self.ws.root, "--json", *extra]

    def status(self):
        return self.run_json("status", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json")

    def installed_version(self):
        script = os.path.join(self.ws.root, "current", "venv", "bin", "second-brain")
        code, out, _ = run_installed_cli(self.ws, script, ["--version"])
        self.assertEqual(code, 0)
        return out.strip()

    def upgraded_state(self):
        self.assertEqual(self.run_json(*self.install_args(self.v1, *self.skill))[1]["result"], "installed")


class HardKillDuringUpgradeTest(RealCase):
    def kill_and_recover(self, point, expected_version, expected_state):
        self.upgraded_state()
        stash = Stash(self, self.ws)
        previous = view_of(self.ws)
        self.assertEqual(self.run_json(*self.install_args(self.v2, *self.skill))[1]["result"], "upgraded")
        new = view_of(self.ws)
        stash.restore()
        sentinels = sentinel_view(self.ws)

        killed = run_installer(self.ws, ["--crash-at", point, "--exit-code", str(KILL)] + self.install_args(self.v2, *self.skill))

        self.assertEqual(killed[0], KILL, killed)
        self.assertEqual(self.status()[0], 5, "I1: an interrupted install is reported with exit 5 until recover")
        code, document = self.run_json(*self.root_args("recover"))
        self.assertEqual((code, document["result"], document["error"]), (0, "recovered", None))
        self.assertEqual(self.status()[0], 0)
        self.assertEqual(self.installed_version(), f"second-brain {expected_version}")
        if expected_state == "previous":
            self.assertEqual(view_of(self.ws), previous, "the whole previous state, byte for byte")
        else:  # pip records the staged wheel path of the run in each venv, so two runs never agree byte for byte
            self.assertEqual({k for k in view_of(self.ws) if "direct_url" not in k and "RECORD" not in k},
                             {k for k in new if "direct_url" not in k and "RECORD" not in k})
            manifest = manifest_of(self.ws)
            self.assertEqual((manifest.version_id, manifest.previous_id),
                             (make_version_id(self.v2.version, self.v2.sha256), make_version_id(self.v1.version, self.v1.sha256)))
        self.assertEqual(sentinel_view(self.ws), sentinels)
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "journal.json")))
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])
        before = self.ws.snapshot()
        again_code, again = self.run_json(*self.root_args("recover"))
        self.assertEqual((again_code, again["result"], again["actions"]), (0, "unchanged", []))
        self.assertEqual(self.ws.snapshot(), before, "a second recover changes nothing")
        return stash

    def test_killed_right_after_the_journal_the_previous_version_is_restored(self):
        self.kill_and_recover("after_journal", "0.1.0", "previous")

    def test_killed_after_the_current_swap_the_previous_version_is_restored(self):
        self.kill_and_recover("after_current", "0.1.0", "previous")

    def test_killed_after_the_manifest_commit_the_new_version_stands_and_the_cleanup_is_finished(self):
        self.kill_and_recover("after_manifest", "0.1.1", "new")

    def test_the_original_command_run_again_after_a_kill_repairs_first_and_succeeds(self):
        self.upgraded_state()

        self.assertEqual(run_installer(self.ws, ["--crash-at", "after_current", "--exit-code", str(KILL)] + self.install_args(self.v2, *self.skill))[0], KILL)
        code, document = self.run_json(*self.install_args(self.v2, *self.skill))

        self.assertEqual((code, document["result"]), (0, "upgraded"))
        self.assertIn("recovered_interrupted_transaction", [w["code"] for w in document["warnings"]])
        self.assertEqual(self.installed_version(), "second-brain 0.1.1")


class RollbackAndUninstallWithARealVenvTest(RealCase):
    def test_rollback_restores_the_old_cli_skill_bin_link_and_manifest(self):
        self.upgraded_state()
        manifest_v1 = read_bytes(os.path.join(self.ws.root, "manifest.json"))
        with open(self.ws.skill_source, "wb") as stream:
            stream.write(b"newer skill\n")
        newer = ["--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir, "--skill-sha256", sha256_bytes(b"newer skill\n")]
        self.assertEqual(self.run_json(*self.install_args(self.v2, *newer))[1]["result"], "upgraded")
        sentinels = sentinel_view(self.ws)
        self.assertEqual(self.installed_version(), "second-brain 0.1.1")

        code, document = self.run_json(*self.root_args("rollback"))

        self.assertEqual((code, document["result"], document["error"]), (0, "rolled_back", None))
        self.assertEqual(self.installed_version(), "second-brain 0.1.0")
        self.assertEqual(read_bytes(os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")), self.ws.skill_bytes)
        self.assertEqual(os.readlink(os.path.join(self.ws.bin_dir, "second-brain")), os.path.join(self.ws.root, "current", "venv", "bin", "second-brain"))
        self.assertEqual(read_bytes(os.path.join(self.ws.root, "manifest.json")), manifest_v1)
        self.assertEqual(sentinel_view(self.ws), sentinels)
        self.assertEqual(self.status()[0], 0)
        second_code, second = self.run_json(*self.root_args("rollback"))
        self.assertEqual((second_code, second["result"], second["error"]["code"]), (3, "refused", "no_rollback_target"))

    def test_uninstall_removes_the_installation_and_leaves_user_data(self):
        self.upgraded_state()
        sentinels = sentinel_view(self.ws)

        planned_code, planned = self.run_json(*self.root_args("uninstall", "--dry-run"))
        code, document = self.run_json(*self.root_args("uninstall"))

        self.assertEqual((planned_code, planned["result"], code, document["result"]), (0, "dry_run", 0, "uninstalled"))
        self.assertEqual([(a["op"]) for a in planned["actions"]], [a["op"] for a in document["actions"]])
        self.assertFalse(os.path.lexists(self.ws.root))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.bin_dir, "second-brain")))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.skill_dir, "second-brain")))
        self.assertEqual(sentinel_view(self.ws), sentinels)
        again_code, again = self.run_json(*self.root_args("uninstall"))
        self.assertEqual((again_code, again["result"]), (0, "unchanged"))


class SpawnedBeforeTheJournalTest(RealCase):
    def test_a_kill_before_the_journal_leaves_debris_that_status_ignores_and_recover_sweeps(self):
        self.upgraded_state()

        self.assertEqual(run_installer(self.ws, ["--crash-at", "after_verify", "--exit-code", str(KILL)] + self.install_args(self.v2, *self.skill))[0], KILL)

        self.assertEqual(self.status()[0], 0)
        code, document = self.run_json(*self.root_args("recover"))
        self.assertEqual((code, document["result"]), (0, "recovered"))
        self.assertEqual(len(os.listdir(os.path.join(self.ws.root, "versions"))), 1)


if __name__ == "__main__":
    unittest.main()
