"""Install use case over fakes: dry-run, fresh install, idempotence and upgrade (A2, A3, A5 in unit form)."""

import os
import re
import unittest

from sb_installer.domain.manifest import manifest_from_bytes
from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import Harness, Workspace


def normalised(actions):
    """op + path sequence with the run-unique transaction id replaced."""
    return [(a.op, re.sub(r"/tmp/[^/]+", "/tmp/<txn>", a.path)) for a in actions]


class InstallCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def request(self, version="0.1.0", **kwargs):
        wheel, sha = self.ws.wheel(version)
        self.last_sha = sha
        return self.ws.install_request(wheel, sha, **kwargs)

    def version_id(self, version="0.1.0"):
        _, sha = self.ws.wheel(version)
        return make_version_id(version, sha)

    def manifest(self):
        with open(os.path.join(self.ws.root, "manifest.json"), "rb") as stream:
            return manifest_from_bytes(stream.read())


class DryRunTest(InstallCase):
    def test_dry_run_reports_the_plan_and_changes_nothing(self):
        request = self.request(dry_run=True)
        before = self.ws.snapshot()

        report = self.harness.install(request)

        self.assertEqual((report.result, report.dry_run, report.exit_code), ("dry_run", True, 0))
        self.assertEqual([a.op for a in report.actions][:3], ["create_dir", "acquire_lock", "create_dir"])
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual(self.harness.fs.mutations(), [])
        self.assertEqual((self.harness.runner.calls, self.harness.lock.acquired), ([], []))

    def test_dry_run_plan_equals_the_action_list_of_the_following_real_run(self):
        dry = self.harness.install(self.request(dry_run=True, skill=True))

        real = self.harness.install(self.request(skill=True))

        self.assertEqual(real.result, "installed")
        self.assertEqual(normalised(dry.actions), normalised(real.actions))


class FreshInstallTest(InstallCase):
    def test_fresh_install_builds_verifies_switches_and_commits(self):
        request = self.request()

        report = self.harness.install(request)

        self.assertEqual((report.result, report.exit_code, report.error), ("installed", 0, None))
        version_id = self.version_id()
        self.assertEqual(os.readlink(os.path.join(self.ws.root, "current")), f"versions/{version_id}")
        self.assertEqual(os.readlink(os.path.join(self.ws.bin_dir, "second-brain")),
                         os.path.join(self.ws.root, "current", "venv", "bin", "second-brain"))
        manifest = self.manifest()
        self.assertEqual((manifest.version_id, manifest.previous_id, manifest.wheel_sha256), (version_id, None, self.last_sha))
        self.assertEqual(report.entry_path, os.path.join(self.ws.bin_dir, "second-brain"))

    def test_the_steps_run_in_protocol_order_and_every_crash_point_is_reached_in_order(self):
        self.harness.install(self.request())

        self.assertEqual([call[0] for call in self.harness.runner.calls],
                         ["create_venv", "install_wheel", "run_installed", "run_installed"])
        self.assertEqual(self.harness.runner.calls[2][2], ("--version",))
        self.assertEqual(self.harness.runner.calls[3][2], ("doctor", "--json"))
        self.assertEqual(self.harness.faults.reached, ["after_lock", "after_version_built", "after_verify", "after_journal",
                                                       "after_backup", "after_skill", "after_bin", "after_current",
                                                       "after_manifest", "after_cleanup"])

    def test_manifest_lists_every_file_below_the_version_dir_except_pycache_with_correct_hashes(self):
        self.harness.install(self.request())
        manifest = self.manifest()
        version_dir = os.path.join(self.ws.root, "versions", manifest.version_id)

        listed = {e.path for e in manifest.entries if e.path.startswith("versions/")}
        on_disk = set()
        for dirpath, dirnames, filenames in os.walk(version_dir):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in dirnames + filenames:
                on_disk.add(os.path.relpath(os.path.join(dirpath, name), self.ws.root))
        self.assertEqual(listed, on_disk | {f"versions/{manifest.version_id}"})
        by_path = {e.path: e for e in manifest.entries}
        entry = by_path[f"versions/{manifest.version_id}/venv/bin/second-brain"]
        self.assertEqual((entry.kind, entry.mode), ("file", "0755"))
        self.assertIn("current", by_path)
        self.assertIn(os.path.join(self.ws.bin_dir, "second-brain"), by_path)

    def test_staging_is_removed_and_private_dirs_are_0700(self):
        self.harness.install(self.request())

        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])
        for name in ("", "tmp"):
            self.assertEqual(os.stat(os.path.join(self.ws.root, name)).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(self.ws.root, "manifest.json")).st_mode & 0o777, 0o600)

    def test_manifest_write_orders_fsync_file_then_replace_then_fsync_dir(self):
        self.harness.install(self.request())

        names = [call[0] for call in self.harness.fs.calls]
        replace_index = max(i for i, call in enumerate(self.harness.fs.calls)
                            if call[0] == "replace" and call[2].endswith("manifest.json"))
        self.assertEqual(names[replace_index - 1], "fsync_file")
        self.assertEqual(names[replace_index + 1], "fsync_dir")

    def test_pip_gets_a_private_staged_copy_and_a_hash_pinned_requirement_with_private_child_dirs(self):
        request = self.request()

        self.harness.install(request)

        seen = self.harness.runner.staging_seen
        requirement, mode = seen["requirements"]
        wheel_name = os.path.basename(request.wheel_path)
        self.assertRegex(requirement, r"^hermes-second-brain @ file://%s/tmp/[^/]+/wheel/%s --hash=sha256:%s\n$" % (
            re.escape(self.ws.root), re.escape(wheel_name), self.last_sha))
        self.assertEqual((mode, seen["wheel_modes"], seen["child_modes"]), (0o600, [0o600], (0o700, 0o700, 0o700)))
        staged = requirement.split("file://")[1].split(" ")[0]
        staging = os.path.dirname(os.path.dirname(staged))
        self.assertEqual((seen["child"].home, seen["child"].tmpdir), (staging + "/home", staging + "/tmp"))

    def test_lock_is_acquired_once_and_released(self):
        self.harness.install(self.request())

        self.assertEqual((len(self.harness.lock.acquired), self.harness.lock.released), (1, 1))

    def test_user_owned_sentinels_are_untouched(self):
        before = {path: os.lstat(path).st_mtime_ns for path in self.ws.sentinels}

        self.harness.install(self.request())

        for path, data in self.ws.sentinels.items():
            with open(path, "rb") as stream:
                self.assertEqual(stream.read(), data)
            self.assertEqual(os.lstat(path).st_mtime_ns, before[path])


class IdempotenceTest(InstallCase):
    def test_second_identical_install_is_unchanged_with_zero_writes_and_no_subprocess(self):
        request = self.request()
        self.harness.install(request)
        before = self.ws.snapshot()
        calls_before = len(self.harness.runner.calls)
        mutations_before = len(self.harness.fs.mutations())
        acquired_before = len(self.harness.lock.acquired)

        report = self.harness.install(request)

        self.assertEqual((report.result, report.exit_code, report.actions), ("unchanged", 0, ()))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual(len(self.harness.runner.calls), calls_before)
        self.assertEqual(len(self.harness.fs.mutations()), mutations_before)
        self.assertEqual(len(self.harness.lock.acquired), acquired_before)

    def test_dry_run_of_an_installed_same_wheel_reports_unchanged(self):
        self.harness.install(self.request())

        report = self.harness.install(self.request(dry_run=True))

        self.assertEqual((report.result, report.dry_run, report.actions), ("unchanged", True, ()))


class UpgradeTest(InstallCase):
    def test_a_different_wheel_is_an_upgrade_that_keeps_the_previous_version(self):
        self.harness.install(self.request("0.1.0"))
        old_id = self.version_id("0.1.0")

        report = self.harness.install(self.request("0.1.1"))

        new_id = self.version_id("0.1.1")
        self.assertEqual((report.result, report.exit_code), ("upgraded", 0))
        self.assertEqual(sorted(os.listdir(os.path.join(self.ws.root, "versions"))), sorted([old_id, new_id]))
        self.assertEqual(os.readlink(os.path.join(self.ws.root, "current")), f"versions/{new_id}")
        manifest = self.manifest()
        self.assertEqual((manifest.version_id, manifest.previous_id, manifest.package_version), (new_id, old_id, "0.1.1"))
        self.assertTrue(any(e.path.startswith(f"versions/{old_id}/") for e in manifest.entries))

    def test_a_third_version_prunes_the_oldest_and_keeps_exactly_two(self):
        for version in ("0.1.0", "0.1.1"):
            self.harness.install(self.request(version))

        report = self.harness.install(self.request("0.1.2"))

        self.assertEqual(report.result, "upgraded")
        self.assertEqual(sorted(os.listdir(os.path.join(self.ws.root, "versions"))),
                         sorted([self.version_id("0.1.1"), self.version_id("0.1.2")]))
        self.assertEqual([a.op for a in report.actions].count("prune_version"), 1)
        manifest = self.manifest()
        self.assertFalse(any(e.path.startswith(f"versions/{self.version_id('0.1.0')}") for e in manifest.entries))

    def test_upgrade_leaves_the_bin_link_in_place_and_does_not_replace_it(self):
        self.harness.install(self.request("0.1.0"))
        link = os.path.join(self.ws.bin_dir, "second-brain")
        inode = os.lstat(link).st_ino

        report = self.harness.install(self.request("0.1.1"))

        self.assertEqual(os.lstat(link).st_ino, inode)
        self.assertNotIn("link_bin", [a.op for a in report.actions])


if __name__ == "__main__":
    unittest.main()
