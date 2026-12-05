"""S5: permissions. Evidence: CPython 3.11.18 sandbox only; real directory modes on a real filesystem.

Permission bits are only meaningful when the process does not bypass them. This sandbox's user holds CAP_DAC_OVERRIDE, so the
permission tests would silently pass or fail for the wrong reason: they SKIP when the process bypasses permission bits, and
`DroppedCapabilitiesRerunTest` re-runs this very module under `setpriv` with every capability dropped, so the checks really run.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from sb_installer.cli import main

from lifecycle.hostile_support import install_versions, manifest_document, read, write
from lifecycle.installer_fakes import Harness, Workspace, composition_for

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def process_bypasses_permissions():
    with tempfile.TemporaryDirectory() as holder:
        locked = os.path.join(holder, "locked")
        os.mkdir(locked, 0o500)
        try:
            with open(os.path.join(locked, "probe"), "wb"):
                return True
        except PermissionError:
            return False
        finally:
            os.chmod(locked, 0o700)


BYPASS = process_bypasses_permissions()
SETPRIV = shutil.which("setpriv")
NEEDS_PERMISSIONS = unittest.skipIf(BYPASS, "this process bypasses permission bits (CAP_DAC_OVERRIDE or root); the same tests run under setpriv in DroppedCapabilitiesRerunTest")


def make_unwritable(testcase, path):
    mode = stat.S_IMODE(os.stat(path).st_mode)
    os.chmod(path, 0o500)
    testcase.addCleanup(os.chmod, path, mode)


class PermissionCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def request(self, version="0.1.0", **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def assert_clean_failure(self, report, previous_ids=()):
        self.assertIn(report.exit_code, (3, 4), (report.result, report.error))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "journal.json")), "no journal left")
        versions = os.path.join(self.ws.root, "versions")
        if os.path.isdir(versions):
            self.assertEqual(sorted(os.listdir(versions)), sorted(previous_ids), "no half-built version dir")
        tmp = os.path.join(self.ws.root, "tmp")
        if os.path.isdir(tmp):
            self.assertEqual(os.listdir(tmp), [], "no staging left")
        backups = os.path.join(self.ws.root, "backups")
        if os.path.isdir(backups) and previous_ids:
            self.assertLessEqual(len(os.listdir(backups)), 1)


@NEEDS_PERMISSIONS
class UnwritableTargetsTest(PermissionCase):
    def test_a_read_only_parent_of_a_new_prefix_fails_the_first_install_cleanly(self):
        make_unwritable(self, os.path.dirname(self.ws.root))

        report = self.harness.install(self.request())

        self.assertIn(report.exit_code, (3, 4), report.error)
        self.assertEqual(os.listdir(os.path.dirname(self.ws.root)), [])

    def test_a_read_only_install_root_fails_an_upgrade_cleanly_and_keeps_the_previous_state(self):
        install_versions(self, self.ws, versions=("0.1.0",))
        previous = manifest_document(self.ws)
        before = read(os.path.join(self.ws.root, "manifest.json"))
        current = os.readlink(os.path.join(self.ws.root, "current"))
        make_unwritable(self, self.ws.root)

        report = self.harness.install(self.request("0.2.0"))

        self.assert_clean_failure(report, previous_ids=(previous["version_id"],))
        self.assertEqual(read(os.path.join(self.ws.root, "manifest.json")), before)
        self.assertEqual(os.readlink(os.path.join(self.ws.root, "current")), current)
        self.assertEqual(self.harness.status().exit_code, 0)

    def test_a_read_only_bin_dir_fails_the_install_cleanly_and_leaves_no_installation(self):
        make_unwritable(self, self.ws.bin_dir)

        report = self.harness.install(self.request())

        self.assert_clean_failure(report)
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "manifest.json")))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "current")))
        self.assertEqual(os.listdir(self.ws.bin_dir), [])

    def test_an_unwritable_skill_dir_fails_the_install_cleanly_before_any_link_or_manifest_exists(self):
        make_unwritable(self, self.ws.skill_dir)

        report = self.harness.install(self.request(skill=True))

        self.assert_clean_failure(report)
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "manifest.json")))
        self.assertEqual(os.listdir(self.ws.bin_dir), [])
        self.assertNotIn("second-brain", os.listdir(self.ws.skill_dir))

    def test_an_unwritable_skill_dir_fails_an_upgrade_cleanly_and_keeps_the_previous_skill_file(self):
        install_versions(self, self.ws, versions=("0.1.0",))
        skill_file = os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")
        previous = read(skill_file)
        newer = b"---\nname: second-brain\n---\nnewer\n"
        write(self.ws.skill_source, newer)
        self.ws.skill_bytes = newer
        subdir = os.path.join(self.ws.skill_dir, "second-brain")
        make_unwritable(self, subdir)
        request = self.request("0.2.0", skill=True)

        report = self.harness.install(request)

        os.chmod(subdir, 0o755)  # the mode the installer recorded; status compares modes
        self.assert_clean_failure(report, previous_ids=(manifest_document(self.ws)["version_id"],))
        self.assertEqual(read(skill_file), previous)
        self.assertEqual(self.harness.status().exit_code, 0)


@NEEDS_PERMISSIONS
class UnreadableInputsTest(PermissionCase):
    def test_an_unreadable_wheel_skill_source_or_checksums_file_is_refused_with_zero_writes(self):
        wheel, sha = self.ws.wheel("0.1.0")
        sums = os.path.join(self.ws.bundle, "SHA256SUMS")
        write(sums, f"{sha}  {os.path.basename(wheel)}\n".encode())
        for label, path in (("wheel", wheel), ("skill source", self.ws.skill_source), ("checksums", sums)):
            with self.subTest(unreadable=label):
                original = stat.S_IMODE(os.stat(path).st_mode)
                os.chmod(path, 0)
                self.addCleanup(os.chmod, path, original)
                before = self.ws.snapshot(self.ws.root) if os.path.exists(self.ws.root) else {}
                request = self.ws.install_request(wheel, sha, skill=True, explicit_sha=label != "checksums", checksums_path=sums if label == "checksums" else None)

                report = self.harness.install(request)

                self.assertEqual((report.result, report.exit_code), ("refused", 3), report.error)
                self.assertFalse(os.path.exists(self.ws.root))
                os.chmod(path, original)

    def test_an_unreadable_manifest_is_refused_by_status_and_uninstall(self):
        install_versions(self, self.ws, versions=("0.1.0",))
        path = os.path.join(self.ws.root, "manifest.json")
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o600)

        for report in (self.harness.status(), self.harness.uninstall(), self.harness.rollback()):
            self.assertEqual((report.exit_code, report.error.code), (3, "manifest_invalid"))


class ModesAreIndependentOfTheCallersUmaskTest(unittest.TestCase):
    def installed_under(self, umask):
        ws = Workspace(self)
        harness = Harness(ws)
        wheel, sha = ws.wheel("0.1.0")
        previous = os.umask(umask)
        try:
            code = main(["install", "--wheel", wheel, "--sha256", sha, "--prefix", ws.root, "--bin-dir", ws.bin_dir, "--skill-source", ws.skill_source,
                         "--skill-dir", ws.skill_dir, "--skill-sha256", __import__("hashlib").sha256(ws.skill_bytes).hexdigest(), "--json"],
                        composition=composition_for(harness), stdout=_Sink(), stderr=_Sink())
        finally:
            os.umask(previous)
        self.assertEqual(code, 0)
        return ws

    def modes(self, ws):
        found = {}
        for base in (ws.root, ws.bin_dir, os.path.join(ws.skill_dir, "second-brain")):
            for dirpath, dirnames, filenames in os.walk(base):
                for name in dirnames + filenames:
                    path = os.path.join(dirpath, name)
                    if not os.path.islink(path):
                        found[path.replace(ws.top, "")] = stat.S_IMODE(os.lstat(path).st_mode)
        return found

    def test_umask_077_and_022_give_identical_modes_and_no_group_or_world_writable_managed_path(self):
        strict, normal = self.installed_under(0o077), self.installed_under(0o022)

        strict_modes, normal_modes = self.modes(strict), self.modes(normal)

        self.assertEqual(strict_modes, normal_modes)
        self.assertEqual(sorted(e["mode"] for e in manifest_document(strict)["entries"] if "mode" in e), sorted(e["mode"] for e in manifest_document(normal)["entries"] if "mode" in e))
        for path, mode in strict_modes.items():
            self.assertEqual(mode & 0o022, 0, f"{path} is group or world writable: {mode:o}")

    def test_the_records_are_private_and_the_skeleton_directories_are_owner_only(self):
        ws = self.installed_under(0o002)
        modes = self.modes(ws)
        root = ws.root.replace(ws.top, "")

        self.assertEqual(modes[root + "/manifest.json"], 0o600)
        self.assertEqual(modes[root + "/lock"], 0o600)
        self.assertEqual(modes[root + "/tmp"], 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(ws.root).st_mode), 0o700)
        for path, mode in modes.items():
            self.assertEqual(mode & 0o022, 0, path)


class _Sink:
    def write(self, text):
        return len(text)


class DroppedCapabilitiesRerunTest(unittest.TestCase):
    @unittest.skipUnless(BYPASS, "this process does not bypass permission bits: the tests above already ran for real")
    @unittest.skipUnless(SETPRIV, "setpriv is not installed: the permission tests cannot be run with capabilities dropped here")
    def test_the_permission_tests_pass_when_this_module_is_run_with_every_capability_dropped(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src", "HOME": tempfile.gettempdir()}
        argv = [SETPRIV, "--inh-caps=-all", "--ambient-caps=-all", sys.executable, "-B", "-W", "error", "-m", "unittest", "discover",
                "-s", "tests/lifecycle", "-t", "tests", "-p", "test_hostile_permissions.py", "-v"]

        result = subprocess.run(argv, cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=300)

        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        lines = [line for line in result.stderr.splitlines() if " ... " in line]
        skipped = [line for line in lines if line.endswith("skipped") or " skipped " in line]
        self.assertEqual(len(skipped), 1, "only this rerun test itself is skipped in the unprivileged run: " + "\n".join(skipped))
        self.assertGreaterEqual(len([line for line in lines if line.endswith(" ... ok")]), 9, result.stderr[-1500:])
        self.assertIn("test_a_read_only_install_root_fails_an_upgrade_cleanly_and_keeps_the_previous_state", result.stderr)


if __name__ == "__main__":
    unittest.main()
