"""The install root must be a dedicated directory (D4, C1-1..C1-4): never user data, never a directory of unknown files."""

import io
import json
import os
import unittest

from sb_installer.cli import main
from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import Harness, Workspace, composition_for

TXN_LIKE = "20261125T110000Z-deadbeef"
VERSION_LIKE = "9.9.9-0123456789ab"


def write(path, data=b"user data\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as stream:
        stream.write(data)


class RootGuardCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)
        self.wheel, self.sha = self.ws.wheel()

    def run_install(self, prefix, dry_run=False, harness=None, wheel=None, sha=None):
        argv = ["install", "--wheel", wheel or self.wheel, "--sha256", sha or self.sha, "--bin-dir", self.ws.bin_dir, "--prefix", prefix, "--json"]
        if dry_run:
            argv.append("--dry-run")
        out, err = io.StringIO(), io.StringIO()
        code = main(argv, composition=composition_for(harness or self.harness), stdout=out, stderr=err)
        return code, json.loads(out.getvalue())

    def assert_refused(self, prefix, error_code, dry_run):
        before = self.ws.snapshot()
        mutations = len(self.harness.fs.mutations())

        code, document = self.run_install(prefix, dry_run)

        self.assertEqual((code, document["result"], (document["error"] or {}).get("code")), (3, "refused", error_code), document["error"])
        self.assertEqual(self.ws.snapshot(), before, "a refusal must not change anything")
        self.assertEqual(len(self.harness.fs.mutations()), mutations)
        self.assertEqual(self.harness.runner.calls, [])
        for path, data in self.ws.sentinels.items():
            with open(path, "rb") as stream:
                self.assertEqual(stream.read(), data)
        return document["error"]["message"]

    def assert_refused_both_ways(self, prefix, error_code):
        return [self.assert_refused(prefix, error_code, dry_run) for dry_run in (False, True)]


class RootOverlapsUserDataTest(RootGuardCase):
    def test_a_root_equal_to_the_config_dir_is_refused_with_the_label_and_the_root_path(self):
        for message in self.assert_refused_both_ways(self.ws.config_dir, "root_overlaps_user_data"):
            self.assertIn("config dir", message)
            self.assertIn(self.ws.config_dir, message)

    def test_a_root_equal_to_the_state_dir_is_refused(self):
        for message in self.assert_refused_both_ways(self.ws.state_dir, "root_overlaps_user_data"):
            self.assertIn("state dir", message)

    def test_a_root_inside_the_state_dir_or_the_config_dir_is_refused_even_when_it_does_not_exist_yet(self):
        for base in (self.ws.state_dir, self.ws.config_dir):
            with self.subTest(base=base):
                self.assert_refused_both_ways(os.path.join(base, "inner"), "root_overlaps_user_data")

    def test_a_root_that_contains_the_config_dir_or_the_state_dir_is_refused(self):
        for container in (os.path.dirname(self.ws.config_dir), self.ws.home):
            with self.subTest(container=container):
                self.assert_refused_both_ways(container, "root_overlaps_user_data")

    def test_a_root_that_reaches_the_config_dir_through_a_symlinked_parent_is_refused(self):
        alias = self.ws.path("alias")
        os.symlink(os.path.dirname(self.ws.config_dir), alias)

        self.assert_refused_both_ways(os.path.join(alias, "second-brain"), "root_overlaps_user_data")

    def test_the_config_and_state_dirs_are_never_listed_while_refusing(self):
        self.assert_refused(self.ws.home, "root_overlaps_user_data", dry_run=False)

        listed = [call[1] for call in self.harness.fs.calls if call[0] == "list_names"]
        self.assertEqual(listed, [])

    def test_a_sibling_whose_name_merely_starts_like_the_config_dir_is_not_an_overlap(self):
        sibling = self.ws.config_dir + "-other"

        code, document = self.run_install(sibling)

        self.assertEqual((code, document["result"]), (0, "installed"))


class RootNotDedicatedTest(RootGuardCase):
    def prefix_with(self, *files):
        for relative in files:
            write(os.path.join(self.ws.root, relative))
        return self.ws.root

    def assert_names_only(self, message, offending, *others):
        self.assertIn(offending, message)
        self.assertNotIn(self.ws.root, message)
        for other in others:
            self.assertNotIn(other, message)

    def test_a_directory_holding_user_files_in_the_root_tmp_and_versions_is_refused_naming_the_first_path_only(self):
        prefix = self.prefix_with("idea.md", "tmp/keep.txt", "versions/readme.txt")

        for message in self.assert_refused_both_ways(prefix, "root_not_dedicated"):
            self.assert_names_only(message, "idea.md", "keep.txt", "readme.txt")

    def test_a_user_file_inside_tmp_is_refused(self):
        prefix = self.prefix_with("tmp/keep.txt", "versions/readme.txt")

        for message in self.assert_refused_both_ways(prefix, "root_not_dedicated"):
            self.assert_names_only(message, "tmp/keep.txt", "readme.txt")

    def test_a_user_file_inside_versions_or_backups_is_refused(self):
        for relative in ("versions/readme.txt", "backups/keep.txt"):
            with self.subTest(relative=relative):
                self.setUp()
                self.prefix_with(relative)
                for message in self.assert_refused_both_ways(self.ws.root, "root_not_dedicated"):
                    self.assert_names_only(message, relative)

    def test_the_first_offending_path_follows_the_sorted_listing(self):
        prefix = self.prefix_with("versions/z.txt", "tmp/b.txt", "tmp/a.txt")

        for message in self.assert_refused_both_ways(prefix, "root_not_dedicated"):
            self.assert_names_only(message, "tmp/a.txt", "b.txt", "z.txt")

    def test_a_file_named_like_a_txn_dir_is_refused(self):
        prefix = self.prefix_with(f"tmp/{TXN_LIKE}")

        for message in self.assert_refused_both_ways(prefix, "root_not_dedicated"):
            self.assert_names_only(message, f"tmp/{TXN_LIKE}")

    def test_a_directory_named_like_neither_a_txn_nor_a_version_is_refused(self):
        for relative in ("versions/notes", "tmp/notes", "backups/notes"):
            with self.subTest(relative=relative):
                self.setUp()
                os.makedirs(os.path.join(self.ws.root, relative))
                for message in self.assert_refused_both_ways(self.ws.root, "root_not_dedicated"):
                    self.assert_names_only(message, relative)

    def test_a_symlink_named_like_a_txn_or_version_dir_is_refused_without_following_it(self):
        elsewhere = self.ws.path("elsewhere")
        os.mkdir(elsewhere)
        for relative in (f"tmp/{TXN_LIKE}", f"versions/{VERSION_LIKE}", f"backups/{TXN_LIKE}"):
            with self.subTest(relative=relative):
                self.setUp()
                elsewhere = self.ws.path("elsewhere")
                os.mkdir(elsewhere)
                os.makedirs(os.path.dirname(os.path.join(self.ws.root, relative)))
                os.symlink(elsewhere, os.path.join(self.ws.root, relative))
                for message in self.assert_refused_both_ways(self.ws.root, "root_not_dedicated"):
                    self.assert_names_only(message, relative)

    def test_a_dangling_symlink_in_tmp_is_refused(self):
        os.makedirs(os.path.join(self.ws.root, "tmp"))
        os.symlink("nowhere", os.path.join(self.ws.root, "tmp", "x"))

        self.assert_refused_both_ways(self.ws.root, "root_not_dedicated")

    def test_an_unowned_current_link_keeps_its_root_invalid_refusal_ahead_of_the_new_one(self):
        self.prefix_with("idea.md")
        os.symlink("versions/x", os.path.join(self.ws.root, "current"))

        self.assert_refused_both_ways(self.ws.root, "root_invalid")


class DedicatedRootsAreAcceptedTest(RootGuardCase):
    def assert_installs(self, harness=None):
        code, document = self.run_install(self.ws.root, harness=harness)
        self.assertEqual((code, document["result"]), (0, "installed"), document["error"])
        self.assertTrue(os.path.isfile(os.path.join(self.ws.root, "manifest.json")))

    def test_an_absent_root_installs(self):
        self.assert_installs()

    def test_an_empty_existing_root_installs(self):
        os.makedirs(self.ws.root)

        self.assert_installs()

    def test_the_skeleton_left_by_a_failed_first_install_installs(self):
        os.makedirs(os.path.join(self.ws.root, "tmp"))
        os.makedirs(os.path.join(self.ws.root, "versions"))
        write(os.path.join(self.ws.root, "lock"), b"{}")

        self.assert_installs()

    def test_crash_debris_with_installer_names_is_swept_by_the_automatic_recovery_except_an_unlinked_version_dir(self):
        debris = [f"tmp/{TXN_LIKE}/x", f"versions/{VERSION_LIKE}/x", f"backups/{TXN_LIKE}/x"]
        for relative in debris:
            write(os.path.join(self.ws.root, relative))
        kept = os.path.join(self.ws.root, f"versions/{VERSION_LIKE}/x")
        before = self.ws.snapshot(os.path.dirname(kept))[kept]

        self.assert_installs()

        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "tmp", TXN_LIKE)))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "backups", TXN_LIKE)))
        self.assertEqual(self.ws.snapshot(os.path.dirname(kept))[kept], before, "a version dir no staging dir names is never removed")

    def test_the_orphan_rule_still_refuses_debris_that_has_the_requested_id(self):
        write(os.path.join(self.ws.root, "versions", make_version_id("0.1.0", self.sha), "x"))

        self.assert_refused(self.ws.root, "orphan_version_dir", dry_run=False)


class ManifestOwnedRootKeepsUnknownFilesTest(RootGuardCase):
    def test_an_unknown_file_in_a_manifest_owned_root_does_not_block_an_upgrade_and_stays_untouched(self):
        code, document = self.run_install(self.ws.root)
        self.assertEqual((code, document["result"]), (0, "installed"), document["error"])
        idea = os.path.join(self.ws.root, "idea.md")
        write(idea, b"my idea\n")
        before = os.stat(idea)
        newer, newer_sha = self.ws.wheel("0.2.0")

        code, document = self.run_install(self.ws.root, wheel=newer, sha=newer_sha)

        self.assertEqual((code, document["result"]), (0, "upgraded"), document["error"])
        after = os.stat(idea)
        with open(idea, "rb") as stream:
            self.assertEqual(stream.read(), b"my idea\n")
        self.assertEqual((after.st_mtime_ns, after.st_ino, after.st_size), (before.st_mtime_ns, before.st_ino, before.st_size))

    def test_a_manifest_owned_root_is_not_subject_to_the_overlap_listing_rules_of_a_new_root(self):
        code, _ = self.run_install(self.ws.root)
        self.assertEqual(code, 0)
        write(os.path.join(self.ws.root, "tmp", "keep.txt"))

        code, document = self.run_install(self.ws.root)

        self.assertEqual((code, document["result"]), (0, "unchanged"), document["error"])


if __name__ == "__main__":
    unittest.main()
