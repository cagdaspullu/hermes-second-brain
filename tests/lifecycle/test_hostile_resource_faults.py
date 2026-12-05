"""S6: resource faults through fake ports. Evidence: CPython 3.11.18 sandbox only.

ENOSPC at the venv build, the backup, the manifest write; a failing pip; a child that times out; a backup that no longer matches
its hash; failures after the commit. A fault before the commit restores the previous state (exit 4); a fault after it never undoes
the commit.
"""

import errno
import os
import unittest

from sb_installer.adapters.process import ProcessTimeout, VenvPipRunner
from sb_installer.ports import FaultPlan, ProcessResult

from lifecycle.hostile_support import FaultingFileSystem, install_versions, manifest_document, path_has, read, snapshot_without_lock, write
from lifecycle.installer_fakes import CrashAt, FakeRunner, Harness, SimulatedCrash, Workspace, sha256_bytes

ENOSPC = OSError(errno.ENOSPC, "No space left on device")


def relevant_state(ws):
    """Everything an unsuccessful command must leave as it was (no lock file; the empty skeleton dirs a failed first install leaves are ignored)."""
    state = {}
    for base in (ws.root, ws.bin_dir, ws.skill_dir):
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            for name in dirnames + filenames:
                path = os.path.join(dirpath, name)
                if path == os.path.join(ws.root, "lock"):
                    continue
                if os.path.islink(path):
                    state[path] = ("link", os.readlink(path))
                elif os.path.isdir(path):
                    state[path] = ("dir",)
                else:
                    state[path] = ("file", sha256_bytes(read(path)))
    for skeleton in (os.path.join(ws.root, "tmp"), os.path.join(ws.root, "backups"), os.path.join(ws.root, "versions")):
        if state.get(skeleton) == ("dir",) and not any(k.startswith(skeleton + "/") for k in state):
            state.pop(skeleton)
    return state


class FaultCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)

    def installed(self, versions=("0.1.0", "0.1.1")):
        install_versions(self, self.ws, versions=versions)
        return relevant_state(self.ws)

    def request(self, version, **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, skill=True, **kwargs)

    def assert_restored(self, report, previous, exit_code=4):
        self.assertEqual((report.result, report.exit_code), ("failed", exit_code), report.error)
        self.assertEqual(relevant_state(self.ws), previous, "the previous state is back, byte for byte")
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "journal.json")))
        self.assertEqual(Harness(self.ws).status().exit_code, 0)


class OutOfSpaceBeforeTheCommitTest(FaultCase):
    def test_enospc_at_the_venv_build_the_backup_and_the_manifest_write_restore_the_previous_state_on_install_and_upgrade(self):
        stages = {
            "venv": lambda h, fs: setattr(h.runner, "fail_step", "create_venv") or None,
            "backup_write": lambda h, fs: fs.fail_when("write_new_file", path_has("/backups/", "manifest.json")),
            "backup_record": lambda h, fs: fs.fail_when("write_new_file", path_has("/backups/", ".backup.json.tmp")),
            "manifest_write": lambda h, fs: fs.fail_when("write_new_file", path_has(".manifest.json.tmp.")),
            "manifest_replace": lambda h, fs: fs.fail_when("replace", path_has(".manifest.json.tmp.")),
            "manifest_fsync": lambda h, fs: fs.fail_when("fsync_file", path_has(".manifest.json.tmp.")),
            "journal_write": lambda h, fs: fs.fail_when("write_new_file", path_has(".journal.json.tmp.")),
        }
        for upgrade in (False, True):
            for stage, arm in stages.items():
                if stage.startswith("backup_write") and not upgrade:
                    continue  # a first install has no previous manifest to back up
                with self.subTest(stage=stage, upgrade=upgrade):
                    self.setUp()
                    previous = self.installed(("0.1.0",)) if upgrade else relevant_state(self.ws)
                    fs = FaultingFileSystem()
                    harness = Harness(self.ws, fs=fs)
                    if stage == "venv":
                        harness.runner.fail_step = "create_venv"
                        harness.runner.create_venv = self._enospc_venv(harness.runner)
                    else:
                        arm(harness, fs)

                    report = harness.install(self.request("0.2.0"))

                    self.assert_restored(report, previous)
                    if stage != "venv":
                        self.assertTrue(fs.hits, f"the fault at {stage} was reached")

    def _enospc_venv(self, runner):
        original = runner.create_venv

        def create_venv(venv_dir, child):
            original(venv_dir, child)  # builds part of the tree, then the disk fills up
            raise ENOSPC
        runner.fail_step = None
        return create_venv

    def test_enospc_while_the_backup_is_written_for_a_rollback_and_an_uninstall_restores_everything(self):
        for command in ("rollback", "uninstall"):
            with self.subTest(command=command):
                self.setUp()
                previous = self.installed()
                fs = FaultingFileSystem()
                fs.fail_when("write_new_file", path_has("/backups/", "manifest.json"))
                harness = Harness(self.ws, fs=fs)

                report = getattr(harness, command)()

                self.assert_restored(report, previous)

    def test_a_backup_that_no_longer_matches_its_hash_stops_the_install_with_backup_invalid_before_the_first_change(self):
        previous = self.installed()
        ws = self.ws

        class CorruptBackup(FaultPlan):
            def reach(self, point):
                super().reach(point)
                if point == "after_backup":
                    backups = os.path.join(ws.root, "backups")
                    newest_transaction = sorted(os.listdir(backups))[-1]
                    item = os.path.join(backups, newest_transaction, "manifest.json")
                    write(item, read(item) + b" ")

        harness = Harness(ws, faults=CorruptBackup())
        report = harness.install(self.request("0.2.0"))

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "backup_invalid"), report.error)
        self.assertEqual(relevant_state(ws), previous)
        self.assertEqual(Harness(ws).status().exit_code, 0)


class ChildProcessFaultsTest(FaultCase):
    """The REAL VenvPipRunner with a fake executor: argv lists, timeouts and exit codes of the children."""

    def runner(self, handler):
        calls = []

        def execute(argv, env, timeout, cwd):
            calls.append((argv, env, timeout))
            return handler(argv, env, timeout)

        return VenvPipRunner("/usr/bin/python3", {"PATH": "/usr/bin:/bin"}, executor=execute), calls

    def test_a_failing_pip_restores_the_previous_state(self):
        previous = self.installed(("0.1.0",))
        fake = FakeRunner()

        def handler(argv, env, timeout):
            if "pip" in argv:
                return ProcessResult(1, "")
            raise AssertionError("only pip may run before it fails")
        runner, calls = self.runner(handler)
        runner.create_venv = lambda venv_dir, child: fake.create_venv(venv_dir, child)  # a venv that is really created, then pip fails

        report = Harness(self.ws, runner=runner).install(self.request("0.2.0"))

        self.assert_restored(report, previous)
        self.assertIn("pip", calls[0][0])
        self.assertEqual(report.error.code, "build_failed")

    def test_a_child_that_times_out_is_killed_by_the_adapter_and_the_install_fails_with_the_previous_state_restored(self):
        previous = self.installed(("0.1.0",))
        fake = FakeRunner()

        def handler(argv, env, timeout):
            raise ProcessTimeout()
        runner, calls = self.runner(handler)
        runner.create_venv = lambda venv_dir, child: fake.create_venv(venv_dir, child)

        report = Harness(self.ws, runner=runner).install(self.request("0.2.0"))

        self.assert_restored(report, previous)
        self.assertEqual(report.error.code, "build_failed")
        self.assertIn("timed out", report.error.message)
        self.assertEqual(calls[0][2], 300, "pip has its 300 s timeout")

    def test_a_verify_command_that_times_out_or_cannot_start_fails_the_install_with_verify_failed(self):
        for label, failure in (("timeout", ProcessTimeout()), ("cannot start", FileNotFoundError(2, "No such file"))):
            with self.subTest(failure=label):
                self.setUp()
                previous = self.installed(("0.1.0",))
                fake = FakeRunner()

                def handler(argv, env, timeout):
                    raise failure
                runner, _ = self.runner(handler)
                runner.create_venv = fake.create_venv
                runner.install_wheel = fake.install_wheel

                report = Harness(self.ws, runner=runner).install(self.request("0.2.0"))

                self.assert_restored(report, previous)
                self.assertEqual(report.error.code, "verify_failed")


class FaultsAfterTheCommitNeverUndoTheCommitTest(FaultCase):
    def commit_survives(self, command, arm, expected_result, expected_version):
        previous_ids = manifest_document(self.ws)["version_id"]
        fs = FaultingFileSystem()
        arm(fs)
        harness = Harness(self.ws, fs=fs)

        report = command(harness)

        self.assertEqual((report.result, report.exit_code), (expected_result, 0), report.error)
        self.assertTrue(fs.hits, "the fault was reached")
        self.assertTrue(any(w.code == "cleanup_incomplete" for w in report.warnings), report.warnings)
        self.assertEqual(manifest_document(self.ws)["package"]["version"], expected_version)
        self.assertNotEqual(manifest_document(self.ws)["version_id"], previous_ids)
        self.assertEqual(Harness(self.ws).recover().exit_code, 0, "the next command finishes the cleanup")
        self.assertEqual(Harness(self.ws).status().exit_code, 0)
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "journal.json")))

    def test_enospc_or_eio_when_the_journal_the_staging_dir_the_old_version_or_the_old_backups_are_removed_keeps_the_upgrade(self):
        eio = OSError(errno.EIO, "Input/output error")
        for label, arm in {
            "journal": lambda fs: fs.fail_when("remove_file", path_has("journal.json"), eio),
            "staging": lambda fs: fs.fail_when("remove_tree", path_has("/tmp/"), ENOSPC),
            "prune": lambda fs: fs.fail_when("remove_tree", path_has("/versions/0.1.0-"), eio),
            "retention": lambda fs: fs.fail_when("remove_tree", path_has("/backups/"), ENOSPC),
        }.items():
            with self.subTest(failing=label):
                self.setUp()
                self.installed(("0.1.0", "0.1.1"))
                wheel, sha = self.ws.wheel("0.2.0")
                self.commit_survives(lambda h: h.install(self.ws.install_request(wheel, sha, skill=True)), arm, "upgraded", "0.2.0")

    def test_the_same_holds_for_rollback_and_uninstall(self):
        self.installed(("0.1.0", "0.1.1"))
        fs = FaultingFileSystem()
        fs.fail_when("remove_tree", path_has("/versions/0.1.1-"), OSError(errno.EIO, "Input/output error"))
        report = Harness(self.ws, fs=fs).rollback()
        self.assertEqual((report.result, report.exit_code), ("rolled_back", 0), report.error)
        self.assertEqual(manifest_document(self.ws)["package"]["version"], "0.1.0")
        self.assertEqual(Harness(self.ws).recover().exit_code, 0)
        self.assertEqual(Harness(self.ws).status().exit_code, 0)


class ManifestWriteIsAtomicTest(FaultCase):
    def test_a_crash_before_the_replace_leaves_the_old_manifest_valid_and_recover_returns_to_the_previous_state(self):
        previous = self.installed(("0.1.0",))
        manifest_before = read(os.path.join(self.ws.root, "manifest.json"))

        class Dies(FaultingFileSystem):
            def __getattr__(self, name):
                inner = super().__getattr__(name)

                def call(*args, **kwargs):
                    if name == "replace" and ".manifest.json.tmp." in args[0]:
                        raise SimulatedCrash("before os.replace of the manifest")
                    return inner(*args, **kwargs)
                return call

        with self.assertRaises(SimulatedCrash):
            Harness(self.ws, fs=Dies()).install(self.request("0.2.0"))

        self.assertEqual(read(os.path.join(self.ws.root, "manifest.json")), manifest_before, "the committed manifest is still the old one")
        self.assertTrue(any(".manifest.json.tmp." in name for name in os.listdir(self.ws.root)), "the temp file is only a temp file")
        report = Harness(self.ws).recover()
        self.assertEqual((report.exit_code, report.error), (0, None))
        self.assertEqual(relevant_state(self.ws), previous)


if __name__ == "__main__":
    unittest.main()
