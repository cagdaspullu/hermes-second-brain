"""B5: uninstall removes exactly the manifest-listed items that still match and preserves and reports everything else."""

import os
import unittest

from lifecycle.installer_fakes import Workspace, content_snapshot
from lifecycle.recovery_support import Harness, TXN_TOKEN, bin_link, manifest_of, sentinel_view, skill_file
from lifecycle.test_installer_integration import AuditRecorder, write_or_process_events


class Case(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def request(self, version, **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def install(self, version="0.1.0", **kwargs):
        report = self.harness.install(self.request(version, **kwargs))
        self.assertIn(report.result, ("installed", "upgraded"), report.error)

    def installed_twice(self):
        self.install("0.1.0", skill=True)
        self.install("0.1.1", skill=True)

    def paths(self):
        return set(content_snapshot(self.ws.top))

    def normalised(self, actions):
        return [(a.op, TXN_TOKEN.sub("<txn>", a.path)) for a in actions]


class UninstallRemovesOnlyManagedItemsTest(Case):
    def test_everything_the_installer_created_is_gone_and_nothing_else(self):
        self.installed_twice()
        before = self.paths()
        sentinels = sentinel_view(self.ws)
        managed = {p for p in before if p == self.ws.root or p.startswith(self.ws.root + os.sep)}
        managed |= {bin_link(self.ws), os.path.dirname(skill_file(self.ws)), skill_file(self.ws)}

        report = self.harness.uninstall()

        self.assertEqual((report.result, report.exit_code, report.preserved), ("uninstalled", 0, ()))
        self.assertEqual(before - self.paths(), managed)
        self.assertEqual(self.paths() - before, set())
        self.assertEqual(sentinel_view(self.ws), sentinels)
        self.assertEqual(os.listdir(self.ws.skill_dir), [])

    def test_the_actions_follow_the_documented_order_and_the_lock_is_released(self):
        self.installed_twice()

        report = self.harness.uninstall()

        ops = [a.op for a in report.actions]
        self.assertEqual(ops, ["acquire_lock", "remove_bin", "remove_skill", "remove_dir", "remove_current", "remove_version", "remove_version",
                               "remove_dir", "remove_manifest", "remove_backups", "remove_tmp", "remove_lock", "remove_root"])
        self.assertEqual(self.harness.lock.released, len(self.harness.lock.acquired))

    def test_a_second_uninstall_has_nothing_to_do_and_writes_nothing(self):
        self.installed_twice()
        self.harness.uninstall()
        before = self.ws.snapshot()
        mutations = len(self.harness.fs.mutations())

        report = self.harness.uninstall()

        self.assertEqual((report.result, report.exit_code, report.actions), ("unchanged", 0, ()))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual(len(self.harness.fs.mutations()), mutations)

    def test_a_root_that_was_never_ours_is_left_alone(self):
        os.makedirs(self.ws.root)
        with open(os.path.join(self.ws.root, "idea.md"), "wb") as stream:
            stream.write(b"my idea\n")
        before = self.ws.snapshot()

        report = self.harness.uninstall()

        self.assertEqual((report.result, report.exit_code), ("unchanged", 0))
        self.assertEqual(self.ws.snapshot(), before)

    def test_a_first_install_alone_is_uninstalled_too(self):
        self.install("0.1.0", bin_link=False)

        report = self.harness.uninstall()

        self.assertEqual((report.result, report.exit_code), ("uninstalled", 0))
        self.assertFalse(os.path.lexists(self.ws.root))

    def test_no_user_owned_path_is_ever_opened_listed_or_written(self):
        self.installed_twice()
        user_dirs = (self.ws.config_dir, self.ws.state_dir, os.path.dirname(self.ws.skill_dir))
        touched = []
        recorder = AuditRecorder.get()

        with recorder.recording():
            self.harness.uninstall()

        for event, args in recorder.events:
            if event in ("open", "os.listdir", "os.scandir", "os.mkdir", "os.rmdir", "os.remove", "os.rename", "os.chmod") and isinstance(args[0], str):
                if any(args[0] == d or args[0].startswith(d + os.sep) for d in user_dirs) and not args[0].startswith(self.ws.skill_dir):
                    touched.append((event, args[0]))
            if event in ("os.listdir", "os.scandir") and args[0] == self.ws.skill_dir:
                touched.append((event, args[0]))
        self.assertEqual(touched, [])


class UninstallPreservesWhatIsNotTheInstallersTest(Case):
    def test_a_modified_skill_file_and_a_user_file_in_the_root_are_preserved_and_reported(self):
        self.installed_twice()
        with open(skill_file(self.ws), "ab") as stream:
            stream.write(b"my own edit\n")
        idea = os.path.join(self.ws.root, "idea.md")
        with open(idea, "wb") as stream:
            stream.write(b"keep me\n")

        report = self.harness.uninstall()

        self.assertEqual((report.result, report.exit_code), ("uninstalled", 0))
        self.assertEqual({p.path for p in report.preserved}, {skill_file(self.ws), idea})
        self.assertTrue(os.path.isfile(idea) and os.path.isfile(skill_file(self.ws)))
        self.assertEqual(os.listdir(self.ws.root), ["idea.md"])
        self.assertFalse(os.path.lexists(bin_link(self.ws)))
        self.assertNotIn("remove_root", [a.op for a in report.actions])

    def test_a_file_the_user_added_inside_a_version_keeps_its_ancestors_and_everything_else_goes(self):
        self.install("0.1.0")
        version = os.path.join(self.ws.root, "versions", os.listdir(os.path.join(self.ws.root, "versions"))[0])
        keep = os.path.join(version, "venv", "notes.txt")
        with open(keep, "wb") as stream:
            stream.write(b"mine\n")

        report = self.harness.uninstall()

        self.assertEqual((report.result, [p.path for p in report.preserved]), ("uninstalled", [keep]))
        self.assertEqual(sorted(os.listdir(os.path.join(version, "venv"))), ["notes.txt"])
        self.assertEqual(os.listdir(version), ["venv"])
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "current")))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "manifest.json")))

    def test_a_retargeted_bin_link_is_not_removed(self):
        self.install("0.1.0")
        os.unlink(bin_link(self.ws))
        os.symlink("/usr/bin/true", bin_link(self.ws))

        report = self.harness.uninstall()

        self.assertEqual(os.readlink(bin_link(self.ws)), "/usr/bin/true")
        self.assertIn(bin_link(self.ws), [p.path for p in report.preserved])

    def test_a_file_the_user_put_next_to_the_installed_skill_keeps_the_skill_directory(self):
        self.install("0.1.0", skill=True)
        other = os.path.join(os.path.dirname(skill_file(self.ws)), "extra.md")
        with open(other, "wb") as stream:
            stream.write(b"x")

        report = self.harness.uninstall()

        self.assertTrue(os.path.isfile(other))
        self.assertFalse(os.path.lexists(skill_file(self.ws)))
        self.assertEqual(report.exit_code, 0)
        self.assertIn(os.path.dirname(skill_file(self.ws)), [p.path for p in report.preserved])


class RemovalChecksAgainAtDeletionTimeTest(Case):
    """The plan is computed before the deletions; each deletion checks the path once more (a path changed in between is kept)."""

    def removal_and_plan(self):
        from sb_installer.domain.layout import Layout
        from sb_installer.usecases.outcome import Outcome
        from sb_installer.usecases.removal import Removal
        manifest = manifest_of(self.ws)
        out = Outcome()
        removal = Removal(self.harness.fs, Layout(self.ws.root), manifest, out)
        return removal, removal.inspect().plan, out

    def test_a_skill_file_edited_after_the_inspection_is_kept(self):
        self.install("0.1.0", skill=True)
        removal, plan, out = self.removal_and_plan()
        with open(skill_file(self.ws), "ab") as stream:
            stream.write(b"edited meanwhile")

        removal.execute(plan)

        self.assertTrue(os.path.isfile(skill_file(self.ws)))
        self.assertIn(skill_file(self.ws), [p.path for p in out.preserved])

    def test_a_bin_link_retargeted_after_the_inspection_is_kept(self):
        self.install("0.1.0")
        removal, plan, out = self.removal_and_plan()
        os.unlink(bin_link(self.ws))
        os.symlink("/usr/bin/true", bin_link(self.ws))

        removal.execute(plan)

        self.assertEqual(os.readlink(bin_link(self.ws)), "/usr/bin/true")
        self.assertIn(bin_link(self.ws), [p.path for p in out.preserved])

    def test_a_current_link_retargeted_after_the_inspection_is_kept(self):
        self.install("0.1.0")
        removal, plan, out = self.removal_and_plan()
        os.unlink(os.path.join(self.ws.root, "current"))
        os.symlink("elsewhere", os.path.join(self.ws.root, "current"))

        removal.execute(plan)

        self.assertEqual(os.readlink(os.path.join(self.ws.root, "current")), "elsewhere")

    def test_a_file_added_to_a_version_after_the_inspection_keeps_that_file_and_its_ancestors(self):
        self.install("0.1.0")
        removal, plan, out = self.removal_and_plan()
        version = os.path.join(self.ws.root, "versions", os.listdir(os.path.join(self.ws.root, "versions"))[0])
        with open(os.path.join(version, "venv", "late.txt"), "wb") as stream:
            stream.write(b"late")

        removal.execute(plan)

        self.assertTrue(os.path.isfile(os.path.join(version, "venv", "late.txt")))
        self.assertIn(os.path.join(version, "venv", "late.txt"), [p.path for p in out.preserved])


class UninstallDryRunTest(Case):
    def test_a_dry_run_writes_nothing_and_its_action_list_equals_the_real_runs(self):
        self.installed_twice()
        before = self.ws.snapshot()
        mutations = len(self.harness.fs.mutations())
        locks = len(self.harness.lock.acquired)
        recorder = AuditRecorder.get()

        with recorder.recording():
            planned = self.harness.uninstall(dry_run=True)

        self.assertEqual((planned.result, planned.dry_run, planned.exit_code), ("dry_run", True, 0))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual((len(self.harness.fs.mutations()), len(self.harness.lock.acquired)), (mutations, locks))
        self.assertEqual(write_or_process_events(recorder.events), [])
        real = self.harness.uninstall()
        self.assertEqual(self.normalised(planned.actions), self.normalised(real.actions))

    def test_a_dry_run_with_preserved_items_lists_them_and_the_real_run_preserves_the_same(self):
        self.installed_twice()
        with open(skill_file(self.ws), "ab") as stream:
            stream.write(b"edit")
        planned = self.harness.uninstall(dry_run=True)

        real = self.harness.uninstall()

        self.assertEqual({p.path for p in planned.preserved}, {p.path for p in real.preserved})
        self.assertEqual(self.normalised(planned.actions), self.normalised(real.actions))

    def test_a_dry_run_of_nothing_is_unchanged(self):
        report = self.harness.uninstall(dry_run=True)

        self.assertEqual((report.result, report.exit_code), ("unchanged", 0))


if __name__ == "__main__":
    unittest.main()
