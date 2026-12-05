"""Review hardening: prune keeps what changed, skill writes stay in <DIR>/second-brain/, `current` is replaced only if
it still reads as the manifest says, and a fault after the commit never undoes the commit."""

import os
import re
import unittest

from sb_installer.domain.wheel import make_version_id
from sb_installer.ports import FaultPlan

from lifecycle.installer_fakes import FakeRunner, Harness, MUTATING_CALLS, RecordingFileSystem, Workspace, content_snapshot

FOREIGN_TARGET = "versions/somebody-elses-version"


class HookedRunner(FakeRunner):
    """A FakeRunner that lets a test change the world while the new version is being built or verified."""

    def __init__(self, on_create_venv=None, on_run_installed=None):
        super().__init__()
        self.on_create_venv = on_create_venv
        self.on_run_installed = on_run_installed

    def create_venv(self, venv_dir, child):
        if self.on_create_venv:
            self.on_create_venv()
        super().create_venv(venv_dir, child)

    def run_installed(self, venv_dir, args, child):
        if self.on_run_installed:
            self.on_run_installed()
        return super().run_installed(venv_dir, args, child)


class RaisingAt(FaultPlan):
    """An Exception-based fault (not a crash): the installer's own failure handling sees it."""

    def __init__(self, point):
        self.point = point

    def reach(self, point):
        super().reach(point)
        if point == self.point:
            raise RuntimeError(f"fault at {point}")


class HardeningCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)

    def request(self, version, **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def version_dir(self, version):
        return os.path.join(self.ws.root, "versions", make_version_id(version, self.ws.wheel(version)[1]))

    def root_path(self, *parts):
        return os.path.join(self.ws.root, *parts)

    def read(self, path):
        with open(path, "rb") as stream:
            return stream.read()


class PruneKeepsWhatNoLongerMatchesTest(HardeningCase):
    def third_install_with(self, change_oldest_version):
        Harness(self.ws).install(self.request("0.1.0"))
        Harness(self.ws).install(self.request("0.1.1"))
        oldest = self.version_dir("0.1.0")
        harness = Harness(self.ws, runner=HookedRunner(on_create_venv=lambda: change_oldest_version(oldest)))
        return oldest, harness.install(self.request("0.1.2"))

    def assert_kept_and_reported(self, oldest, report):
        self.assertEqual((report.result, report.exit_code), ("upgraded", 0))
        self.assertTrue(os.path.isdir(oldest))
        self.assertEqual([p.path for p in report.preserved], [oldest])
        self.assertNotIn("prune_version", [a.op for a in report.actions])
        self.assertTrue(os.path.isdir(self.version_dir("0.1.1")))
        self.assertTrue(os.path.isdir(self.version_dir("0.1.2")))

    def test_a_managed_file_changed_after_the_preflight_keeps_the_old_version_and_reports_it(self):
        def modify(oldest):
            with open(os.path.join(oldest, "venv", "bin", "second-brain"), "wb") as stream:
                stream.write(b"edited by the user\n")

        oldest, report = self.third_install_with(modify)

        self.assert_kept_and_reported(oldest, report)
        self.assertEqual(self.read(os.path.join(oldest, "venv", "bin", "second-brain")), b"edited by the user\n")

    def test_an_unlisted_file_added_after_the_preflight_keeps_the_old_version_and_reports_it(self):
        def add(oldest):
            with open(os.path.join(oldest, "venv", "notes.txt"), "wb") as stream:
                stream.write(b"mine\n")

        oldest, report = self.third_install_with(add)

        self.assert_kept_and_reported(oldest, report)
        self.assertEqual(self.read(os.path.join(oldest, "venv", "notes.txt")), b"mine\n")

    def test_an_unmodified_old_version_is_still_removed(self):
        oldest, report = self.third_install_with(lambda _oldest: None)

        self.assertEqual((report.result, report.preserved), ("upgraded", ()))
        self.assertFalse(os.path.lexists(oldest))


class SkillWritesStayInsideTheSkillSubdirectoryTest(HardeningCase):
    def skill_calls(self, harness):
        subdir = os.path.join(self.ws.skill_dir, "second-brain")
        return subdir, [call for call in harness.fs.calls
                        if any(isinstance(arg, str) and (arg == self.ws.skill_dir or arg.startswith(self.ws.skill_dir + os.sep))
                               for arg in call[1:])]

    def assert_only_the_subdirectory_is_written(self, harness):
        subdir, calls = self.skill_calls(harness)
        self.assertTrue(calls)
        for call in calls:
            with self.subTest(call=call):
                if call[0] == "list_names":
                    self.assertEqual(call[1], subdir, "the installer never lists the skill dir itself")
                if call[0] in MUTATING_CALLS:
                    for path in (arg for arg in call[1:] if isinstance(arg, str) and arg.startswith(self.ws.skill_dir)):
                        self.assertTrue(path == subdir or path.startswith(subdir + os.sep), path)

    def test_a_fresh_skill_install_writes_creates_and_replaces_only_inside_the_subdirectory(self):
        harness = Harness(self.ws)

        report = harness.install(self.request("0.1.0", skill=True))

        self.assertEqual(report.result, "installed")
        self.assert_only_the_subdirectory_is_written(harness)

    def test_the_temp_file_is_the_documented_name_next_to_the_installed_skill(self):
        harness = Harness(self.ws)
        harness.install(self.request("0.1.0", skill=True))
        subdir = os.path.join(self.ws.skill_dir, "second-brain")

        sources = [call[1] for call in harness.fs.calls if call[0] == "replace" and call[2] == os.path.join(subdir, "SKILL.md")]

        self.assertEqual(len(sources), 1)
        self.assertEqual(os.path.dirname(sources[0]), subdir)
        txn = re.fullmatch(r"\.SKILL\.md\.tmp\.(.+)", os.path.basename(sources[0])).group(1)
        staging_root = os.path.join(self.ws.root, "tmp") + os.sep
        staging_dirs = {call[1][len(staging_root):].split(os.sep)[0]
                        for call in harness.fs.calls if call[0] == "make_dir" and call[1].startswith(staging_root)}
        self.assertEqual(staging_dirs, {txn})
        self.assertEqual(sorted(os.listdir(subdir)), ["SKILL.md"])

    def test_an_upgrade_and_a_failed_upgrade_also_stay_inside_the_subdirectory(self):
        Harness(self.ws).install(self.request("0.1.0", skill=True))
        newer = b"a newer skill body\n"
        with open(self.ws.skill_source, "wb") as stream:
            stream.write(newer)
        self.ws.skill_bytes = newer
        upgrade = Harness(self.ws)
        self.assertEqual(upgrade.install(self.request("0.1.1", skill=True)).result, "upgraded")
        self.assert_only_the_subdirectory_is_written(upgrade)

        newest = b"the newest skill body\n"
        with open(self.ws.skill_source, "wb") as stream:
            stream.write(newest)
        self.ws.skill_bytes = newest
        failing = Harness(self.ws)
        failing.fs.fail_on("replace", nth=3)
        self.assertEqual(failing.install(self.request("0.1.2", skill=True)).result, "failed")
        self.assert_only_the_subdirectory_is_written(failing)
        self.assertEqual(self.read(os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")), newer)
        self.assertEqual(os.listdir(self.ws.skill_dir), ["second-brain"])


class CurrentIsReplacedOnlyWhenItStillReadsAsTheManifestSaysTest(HardeningCase):
    def retarget_current(self):
        current = self.root_path("current")
        os.remove(current)
        os.symlink(FOREIGN_TARGET, current)

    def assert_refused_without_touching_anything(self, hook_name):
        Harness(self.ws).install(self.request("0.1.0"))
        manifest_before = self.read(self.root_path("manifest.json"))
        runner = HookedRunner(**{hook_name: self.retarget_current})
        harness = Harness(self.ws, runner=runner)

        report = harness.install(self.request("0.1.1"))

        self.assertEqual((report.result, report.error.code), (report.result, "state_changed"))
        self.assertIn(report.result, ("refused", "failed"))
        self.assertEqual(os.readlink(self.root_path("current")), FOREIGN_TARGET)
        self.assertEqual(self.read(self.root_path("manifest.json")), manifest_before)
        self.assertFalse(os.path.lexists(self.version_dir("0.1.1")))
        self.assertTrue(os.path.isdir(self.version_dir("0.1.0")))
        self.assertEqual(os.listdir(self.root_path("tmp")), [])
        self.assertEqual([name for name in os.listdir(self.ws.root) if name.startswith(".")], [])

    def test_a_current_link_retargeted_while_the_new_version_is_built_is_never_replaced(self):
        self.assert_refused_without_touching_anything("on_create_venv")

    def test_a_current_link_retargeted_while_the_new_version_is_verified_is_never_replaced(self):
        self.assert_refused_without_touching_anything("on_run_installed")


class AFaultAfterTheCommitNeverUndoesTheCommitTest(HardeningCase):
    def install_with_fault(self, point):
        harness = Harness(self.ws, faults=RaisingAt(point))
        return harness.install(self.request("0.1.0"))

    def assert_committed_state_intact(self, report):
        self.assertEqual((report.result, report.exit_code), ("installed", 0))
        self.assertTrue(os.path.isdir(self.version_dir("0.1.0")))
        self.assertEqual(os.readlink(self.root_path("current")), os.path.join("versions", os.path.basename(self.version_dir("0.1.0"))))
        self.assertTrue(os.path.isfile(self.root_path("manifest.json")))
        self.assertEqual(Harness(self.ws).install(self.request("0.1.0")).result, "unchanged")

    def test_a_failing_after_manifest_hook_keeps_the_committed_version_and_warns(self):
        report = self.install_with_fault("after_manifest")

        self.assert_committed_state_intact(report)
        self.assertIn("cleanup_incomplete", [w.code for w in report.warnings])
        self.assertEqual(os.listdir(self.root_path("tmp")), [])

    def test_a_failing_after_cleanup_hook_keeps_the_committed_version_and_warns(self):
        report = self.install_with_fault("after_cleanup")

        self.assert_committed_state_intact(report)
        self.assertIn("cleanup_incomplete", [w.code for w in report.warnings])


if __name__ == "__main__":
    unittest.main()
