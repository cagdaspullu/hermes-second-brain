"""S1: symlink attacks inside the install root, on its parents and between the preflight and a step.

Evidence: CPython 3.11.18 sandbox only. A pre-existing link at `versions`, `backups`, `tmp`, `lock`, `current`,
`manifest.json` or `journal.json` points at a decoy tree outside the root. Every command either refuses (exit 3 or 5 with an
explicit code and zero writes) or never follows the link; the decoy stays byte, mode, mtime and listing identical.
"""

import os
import shutil
import unittest

from lifecycle.hostile_support import ALL_COMMANDS, Decoy, command_table, install_versions, manifest_document, move_aside, read
from lifecycle.installer_fakes import CrashAt, Harness, RecordingFileSystem, SimulatedCrash, Workspace

DIR_ENTRIES = ("versions", "backups", "tmp")
FILE_ENTRIES = ("lock", "manifest.json", "journal.json")
REFUSAL_CODES = {
    "versions": {"root_invalid"}, "backups": {"root_invalid"}, "tmp": {"root_invalid"}, "lock": {"root_invalid"},
    "manifest.json": {"manifest_invalid"}, "journal.json": {"journal_present", "journal_invalid"},
}


def link_in_place_of(ws, decoy, entry, copy_of_real=False):
    """Replace root/<entry> by a symlink into the decoy (a copy of the real entry when `copy_of_real`)."""
    real = os.path.join(ws.root, entry)
    target = decoy.file if entry in FILE_ENTRIES else os.path.join(decoy.path, "linked-" + entry.replace("/", "_"))
    if copy_of_real and os.path.isdir(real):
        shutil.copytree(real, target, symlinks=True)
    elif entry not in FILE_ENTRIES:
        os.makedirs(target, exist_ok=True)
    move_aside(ws, entry)
    os.symlink(target, real)
    decoy.refresh()


class HostileCase(unittest.TestCase):
    def build(self, installed=True):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)
        if installed:
            install_versions(self, self.ws, harness=self.harness)
        else:
            os.makedirs(self.ws.root)
        self.decoy = Decoy(self.ws)
        return self.ws, self.harness, self.decoy


class SymlinkedRootEntryMatrixTest(HostileCase):
    def run_entry(self, entry, installed, copy_of_real):
        for name in ALL_COMMANDS:
            with self.subTest(entry=entry, installed=installed, command=name):
                ws, harness, decoy = self.build(installed)
                link_in_place_of(ws, decoy, entry, copy_of_real)
                before = ws.snapshot(ws.root)

                report = command_table(ws, harness)[name]()

                self.assertIn(report.exit_code, (3, 5), (report.result, report.error))
                self.assertIn(report.error.code, REFUSAL_CODES[entry] | {"no_rollback_target"} if not installed else REFUSAL_CODES[entry])
                self.assertEqual(ws.snapshot(ws.root), before, "a refusal writes nothing")
                decoy.assert_untouched(self, f"({name})")

    def test_a_symlinked_skeleton_directory_or_lock_is_refused_by_every_command(self):
        for installed in (True, False):
            for entry in DIR_ENTRIES + ("lock",):
                self.run_entry(entry, installed, copy_of_real=True)

    def test_a_symlinked_manifest_or_journal_is_refused_by_every_command(self):
        for installed in (True, False):
            for entry in ("manifest.json", "journal.json"):
                self.run_entry(entry, installed, copy_of_real=False)

    def test_status_does_not_follow_a_symlinked_versions_dir_that_holds_a_perfect_copy(self):
        ws, harness, decoy = self.build()
        link_in_place_of(ws, decoy, "versions", copy_of_real=True)

        report = harness.status()

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "root_invalid"))
        decoy.assert_untouched(self)


class SymlinkedCurrentTest(HostileCase):
    def test_a_current_link_pointing_into_the_decoy_is_drift_and_is_never_followed_or_deleted_through(self):
        for name in ALL_COMMANDS:
            with self.subTest(command=name):
                ws, harness, decoy = self.build()
                move_aside(ws, "current")
                os.symlink(decoy.path, os.path.join(ws.root, "current"))
                before = ws.snapshot(ws.root)

                report = command_table(ws, harness)[name]()

                if name in ("install_same", "install_new", "rollback", "rollback_dry_run"):
                    self.assertEqual((report.exit_code, report.error.code), (3, "drift_present"))
                    self.assertEqual(ws.snapshot(ws.root), before)
                elif name == "status":
                    self.assertEqual((report.result, report.exit_code), ("drift", 6))
                elif name == "uninstall":
                    self.assertEqual(report.result, "uninstalled")
                    self.assertEqual(os.readlink(os.path.join(ws.root, "current")), decoy.path, "a link that does not match the manifest is kept")
                    self.assertIn(os.path.join(ws.root, "current"), [p.path for p in report.preserved])
                decoy.assert_untouched(self, f"({name})")


class SymlinkedVersionDirTest(HostileCase):
    def swap_version(self, which):
        manifest = manifest_document(self.ws)
        version_id = manifest["version_id"] if which == "current" else manifest["previous_id"]
        link_in_place_of(self.ws, self.decoy, f"versions/{version_id}", copy_of_real=True)
        return version_id

    def test_a_retained_version_dir_replaced_by_a_link_to_a_perfect_copy_is_drift_and_never_deleted_through(self):
        for which in ("current", "previous"):
            for name in ALL_COMMANDS:
                with self.subTest(version=which, command=name):
                    self.build()
                    version_id = self.swap_version(which)
                    link = os.path.join(self.ws.root, "versions", version_id)

                    report = command_table(self.ws, self.harness)[name]()

                    if name == "status":
                        self.assertEqual((report.result, report.exit_code), ("drift", 6))
                    elif name in ("install_same", "install_new", "rollback", "rollback_dry_run"):
                        self.assertEqual((report.exit_code, report.error.code), (3, "drift_present"))
                    self.assertTrue(os.path.islink(link), "the link is kept, whatever the command did")
                    self.decoy.assert_untouched(self, f"({name})")


class SwapBetweenPreflightAndStepTest(HostileCase):
    """A link appears after the preflight, in the window before the step that would use the path."""

    def test_a_link_in_the_place_of_the_new_version_dir_makes_the_install_fail_and_leaves_the_decoy_alone(self):
        ws, _, decoy = self.build(installed=False)
        fs = RecordingFileSystem()
        wheel, sha = ws.wheel("0.1.0")
        new_dir = os.path.join(ws.root, "versions", "0.1.0-" + sha[:12])
        real_make_dir = fs._real.make_dir

        def make_dir_after_swap(path, mode):
            if path == new_dir:
                os.symlink(decoy.path, new_dir)
            return real_make_dir(path, mode)

        fs._real.make_dir = make_dir_after_swap
        harness = Harness(ws, fs=fs)

        report = harness.install(ws.install_request(wheel, sha))

        self.assertEqual((report.result, report.exit_code), ("failed", 4), report.error)
        self.assertEqual(os.readlink(new_dir), decoy.path, "the installer never removes a link it did not create")
        self.assertFalse(os.path.lexists(os.path.join(ws.root, "manifest.json")))
        self.assertFalse(os.path.lexists(os.path.join(ws.root, "journal.json")))
        self.assertEqual(os.listdir(os.path.join(ws.root, "tmp")), [], "the staging dir is cleaned up")
        decoy.assert_untouched(self)

    def test_a_current_link_swapped_to_the_decoy_before_the_switch_is_never_replaced_or_followed(self):
        for point in ("after_verify", "after_journal", "after_backup", "after_skill", "after_bin"):
            with self.subTest(point=point):
                ws, _, decoy = self.build()
                wheel, sha = ws.wheel("0.2.0")
                current = os.path.join(ws.root, "current")

                class Swap(CrashAt):
                    def reach(self, reached):
                        if reached == point:
                            os.unlink(current)
                            os.symlink(decoy.path, current)
                            decoy.refresh()
                        super().reach(reached)

                swapper = Swap("never")
                report = Harness(ws, faults=swapper).install(ws.install_request(wheel, sha, skill=True))

                self.assertIn(report.exit_code, (3, 4, 5), (report.result, report.error))
                self.assertEqual(report.error.code, "state_changed")
                self.assertEqual(os.readlink(current), decoy.path, "the swapped link is left as found")
                decoy.assert_untouched(self)

    def test_recover_never_deletes_through_a_version_dir_that_became_a_link_after_the_crash(self):
        ws, _, decoy = self.build(installed=False)
        wheel, sha = ws.wheel("0.1.0")
        new_dir = os.path.join(ws.root, "versions", "0.1.0-" + sha[:12])
        crashed = Harness(ws, faults=CrashAt("after_version_built"))
        with self.assertRaises(SimulatedCrash):
            crashed.install(ws.install_request(wheel, sha))
        shutil.rmtree(new_dir)
        os.symlink(decoy.path, new_dir)
        decoy.refresh()

        report = Harness(ws).recover()

        self.assertEqual(report.exit_code, 0, report.error)
        self.assertEqual(os.readlink(new_dir), decoy.path)
        decoy.assert_untouched(self)

    def test_recover_with_a_journal_never_follows_a_swapped_version_dir_staging_dir_or_backup_dir(self):
        for target in ("version", "staging", "backup"):
            with self.subTest(replaced=target):
                ws, _, decoy = self.build()
                wheel, sha = ws.wheel("0.2.0")
                with self.assertRaises(SimulatedCrash):
                    Harness(ws, faults=CrashAt("after_backup")).install(ws.install_request(wheel, sha, skill=True))
                journal = read(os.path.join(ws.root, "journal.json")).decode()
                txn = journal.split('"txn": "')[1].split('"')[0]
                path = {"version": os.path.join(ws.root, "versions", "0.2.0-" + sha[:12]),
                        "staging": os.path.join(ws.root, "tmp", txn), "backup": os.path.join(ws.root, "backups", txn)}[target]
                shutil.rmtree(path)
                os.symlink(decoy.path, path)
                decoy.refresh()

                report = Harness(ws).recover()

                self.assertEqual(report.exit_code, 0, report.error)
                self.assertEqual(os.readlink(path), decoy.path, "recover leaves a link it did not create")
                decoy.assert_untouched(self)

    def test_recover_refuses_a_current_link_that_was_swapped_to_the_decoy_after_a_crash(self):
        ws, _, decoy = self.build()
        wheel, sha = ws.wheel("0.2.0")
        with self.assertRaises(SimulatedCrash):
            Harness(ws, faults=CrashAt("after_current")).install(ws.install_request(wheel, sha, skill=True))
        current = os.path.join(ws.root, "current")
        os.unlink(current)
        os.symlink(decoy.path, current)
        decoy.refresh()

        report = Harness(ws).recover()

        self.assertEqual((report.exit_code, report.error.code), (5, "inconsistent_state"))
        self.assertEqual(os.readlink(current), decoy.path)
        decoy.assert_untouched(self)


class SymlinkedPrefixParentTest(HostileCase):
    """The prefix is resolved once at install time and recorded; a link in its parents is the operator's choice and is followed."""

    def prepare(self):
        ws = Workspace(self)
        self.ws = ws
        self.real_parent = ws.path("real-parent")
        os.makedirs(self.real_parent)
        self.link_parent = ws.path("link-parent")
        os.symlink(self.real_parent, self.link_parent)
        ws.root = os.path.join(self.link_parent, "second-brain")
        return ws

    def test_an_install_below_a_symlinked_parent_lands_in_the_resolved_dir_and_records_both_paths(self):
        ws = self.prepare()
        harness = Harness(ws)
        install_versions(self, ws, versions=("0.1.0",), harness=harness)

        document = manifest_document(ws)

        self.assertEqual(document["root"], os.path.join(self.link_parent, "second-brain"))
        self.assertEqual(document["root_realpath_at_install"], os.path.join(self.real_parent, "second-brain"))
        self.assertTrue(os.path.isfile(os.path.join(self.real_parent, "second-brain", "manifest.json")))
        self.assertEqual(harness.status().exit_code, 0)
        self.assertEqual(harness.uninstall().result, "uninstalled")
        self.assertTrue(os.path.islink(self.link_parent), "the parent link itself is never removed")

    def test_a_parent_link_retargeted_to_a_directory_of_the_user_is_refused_and_leaves_it_untouched(self):
        ws = self.prepare()
        harness = Harness(ws)
        install_versions(self, ws, versions=("0.1.0",), harness=harness)
        decoy = Decoy(ws)
        os.makedirs(os.path.join(decoy.path, "second-brain", "notes"))
        with open(os.path.join(decoy.path, "second-brain", "notes", "n.md"), "wb") as stream:
            stream.write(b"a user note")
        decoy.refresh()
        os.unlink(self.link_parent)
        os.symlink(decoy.path, self.link_parent)
        wheel, sha = ws.wheel("0.2.0")

        for name, call in (("install", lambda: harness.install(ws.install_request(wheel, sha))), ("uninstall", harness.uninstall),
                           ("rollback", harness.rollback), ("recover", harness.recover)):
            with self.subTest(command=name):
                report = call()
                self.assertIn(report.result, ("refused", "unchanged"), report.error)
                decoy.assert_untouched(self, f"({name})")


if __name__ == "__main__":
    unittest.main()
