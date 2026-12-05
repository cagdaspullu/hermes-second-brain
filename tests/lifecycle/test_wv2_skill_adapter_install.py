"""The real adapters behind the use case on real temp directories (WV2-4): success, refusals, hostile and boundary states."""

import os
import stat
import unittest

from hermes_second_brain.adapters.skill_directory import FilesystemSkillDirectory, XdgProtectedLocations
from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode

from lifecycle.wv2_skill_fakes import GOOD_BYTES
from lifecycle.wv2_skill_fs_support import (
    CANARY_TEXT,
    OTHER_BYTES,
    Deadline,
    World,
    names,
    read_file,
    sha256_bytes,
    snapshot,
    temp_names,
    write_file,
)


class InstallCase(unittest.TestCase):
    def setUp(self):
        self.world = World(self)

    def assert_refused(self, code, error, *snapshots):
        self.assertEqual(error.code, code)
        self.assertNotIn(self.world.root, error.message, "a message never carries the given path")
        for path, before in snapshots:
            self.assertEqual(snapshot(path), before, f"{path} changed")


class SuccessTest(InstallCase):
    def test_a_fresh_install_creates_exactly_the_directory_and_the_file(self):
        response = self.world.run()

        self.assertEqual((response.action, response.dry_run, response.created_dir), (rules.ACTION_INSTALLED, False, True))
        self.assertEqual((response.skill_file, response.sha256), (self.world.target, rules.SKILL_SHA256))
        self.assertEqual(names(self.world.dir), ["second-brain"])
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])
        self.assertEqual(read_file(self.world.target), GOOD_BYTES)

    def test_the_file_has_the_packaged_bytes_and_the_modes_follow_the_umask(self):
        for umask in (0o022, 0o077, 0o002):
            with self.subTest(umask=oct(umask)):
                world = World(self)
                previous = os.umask(umask)
                try:
                    world.run()
                finally:
                    os.umask(previous)

                self.assertEqual(sha256_bytes(read_file(world.target)), rules.SKILL_SHA256)
                self.assertEqual(stat.S_IMODE(os.lstat(world.target).st_mode), 0o644 & ~umask)
                self.assertEqual(stat.S_IMODE(os.lstat(world.subdir).st_mode), 0o755 & ~umask)
                self.assertEqual(os.lstat(world.target).st_nlink, 1)

    def test_two_consecutive_installs_give_installed_then_unchanged_and_the_second_writes_nothing(self):
        first = self.world.run()
        after_first = snapshot(self.world.dir)

        second = self.world.run()

        self.assertEqual((first.action, first.created_dir), (rules.ACTION_INSTALLED, True))
        self.assertEqual((second.action, second.created_dir), (rules.ACTION_UNCHANGED, False))
        self.assertEqual(snapshot(self.world.dir), after_first)

    def test_an_existing_empty_second_brain_directory_is_used_and_its_mode_is_kept(self):
        os.mkdir(self.world.subdir, 0o700)
        os.chmod(self.world.subdir, 0o700)

        response = self.world.run()

        self.assertEqual((response.action, response.created_dir), (rules.ACTION_INSTALLED, False))
        self.assertEqual(stat.S_IMODE(os.lstat(self.world.subdir).st_mode), 0o700)
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])

    def test_other_entries_of_the_skill_directory_are_left_alone(self):
        other = os.path.join(self.world.dir, "other-skill")
        os.mkdir(other)
        write_file(os.path.join(other, "SKILL.md"))
        before = snapshot(other)

        self.world.run()

        self.assertEqual(names(self.world.dir), ["other-skill", "second-brain"])
        self.assertEqual(snapshot(other), before)

    def test_a_correct_file_with_another_mode_is_unchanged_and_its_mode_is_not_touched(self):
        os.mkdir(self.world.subdir)
        write_file(self.world.target, GOOD_BYTES, 0o600)
        before = snapshot(self.world.dir)

        response = self.world.run()

        self.assertEqual(response.action, rules.ACTION_UNCHANGED)
        self.assertEqual(snapshot(self.world.dir), before)

    def test_a_hard_link_to_a_file_with_the_packaged_bytes_is_unchanged_and_stays_linked(self):
        os.mkdir(self.world.subdir)
        elsewhere = write_file(os.path.join(self.world.outside, "same-bytes"), GOOD_BYTES)
        os.link(elsewhere, self.world.target)
        before = snapshot(self.world.root)

        response = self.world.run()

        self.assertEqual(response.action, rules.ACTION_UNCHANGED)
        self.assertEqual(os.lstat(self.world.target).st_nlink, 2)
        self.assertEqual(snapshot(self.world.root), before)

    def test_a_dir_reached_through_a_symlinked_parent_is_accepted_and_the_file_lands_in_the_real_directory(self):
        link = self.world.path("link-to-root")
        os.symlink(self.world.root, link)

        response = self.world.run(skill_dir=os.path.join(link, "skills"))

        self.assertEqual(response.action, rules.ACTION_INSTALLED)
        self.assertEqual(read_file(self.world.target), GOOD_BYTES)


class DryRunTest(InstallCase):
    def test_a_dry_run_on_a_fresh_directory_changes_nothing_and_says_it_would_create_the_directory(self):
        before = snapshot(self.world.root)

        response = self.world.run(dry_run=True)

        self.assertEqual((response.action, response.dry_run, response.created_dir), (rules.ACTION_WOULD_INSTALL, True, True))
        self.assertEqual(snapshot(self.world.root), before)

    def test_a_dry_run_on_an_installed_file_would_leave_it_unchanged(self):
        self.world.run()
        before = snapshot(self.world.root)

        response = self.world.run(dry_run=True)

        self.assertEqual((response.action, response.created_dir), (rules.ACTION_WOULD_LEAVE_UNCHANGED, False))
        self.assertEqual(snapshot(self.world.root), before)

    def test_a_dry_run_refuses_exactly_like_a_real_run(self):
        os.mkdir(self.world.subdir)
        write_file(self.world.target, OTHER_BYTES)
        before = snapshot(self.world.root)

        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run):
                error = self.world.error_of(self, dry_run=dry_run)

                self.assert_refused(ErrorCode.SKILL_TARGET_FOREIGN, error, (self.world.root, before))


class DirRefusalTest(InstallCase):
    def test_a_symlink_to_a_directory_is_refused_and_the_linked_directory_gets_nothing(self):
        link = self.world.path("link")
        os.symlink(self.world.outside, link)
        before = snapshot(self.world.root)

        error = self.world.error_of(self, skill_dir=link)

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.root, before))
        self.assertIn("symbolic link", error.message)
        self.assertEqual(os.listdir(self.world.outside), [])

    def test_a_symlink_loop_is_refused_as_a_link(self):
        os.symlink(self.world.path("b"), self.world.path("a"))
        os.symlink(self.world.path("a"), self.world.path("b"))
        before = snapshot(self.world.root)

        error = self.world.error_of(self, skill_dir=self.world.path("a"))

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.root, before))
        self.assertIn("symbolic link", error.message)

    def test_a_dir_below_a_symlink_loop_is_an_io_error_and_nothing_is_created(self):
        os.symlink(self.world.path("loop"), self.world.path("loop"))
        before = snapshot(self.world.root)

        error = self.world.error_of(self, skill_dir=self.world.path("loop", "skills"))

        self.assert_refused(ErrorCode.IO_ERROR, error, (self.world.root, before))

    def test_a_file_is_refused(self):
        regular = write_file(self.world.path("regular"))
        before = snapshot(self.world.root)

        error = self.world.error_of(self, skill_dir=regular)

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.root, before))
        self.assertIn("not a directory", error.message)

    def test_a_missing_directory_is_refused_and_not_created(self):
        before = snapshot(self.world.root)

        error = self.world.error_of(self, skill_dir=self.world.path("missing"))

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.root, before))
        self.assertIn("does not exist", error.message)

    def test_a_path_through_a_file_is_refused_as_missing(self):
        regular = write_file(self.world.path("regular"))

        error = self.world.error_of(self, skill_dir=os.path.join(regular, "skills"))

        self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)

    def test_relative_empty_and_dotted_texts_are_refused_before_the_filesystem_is_asked(self):
        class Forbidden(FilesystemSkillDirectory):
            def lstat_kind(self, path):
                raise AssertionError("the filesystem must not be asked")

        for text in ("", "skills", "./skills", "~/skills", self.world.dir + "/", self.world.dir + "//x", self.world.dir + "/../skills", "bad\x00"):
            with self.subTest(text=text):
                error = self.world.error_of(self, directory=Forbidden(), skill_dir=text)

                self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)

    def test_the_filesystem_root_is_refused_and_no_write_is_attempted(self):
        class NoWrites(FilesystemSkillDirectory):
            def make_dir(self, path):
                raise AssertionError("write attempted")

            def create_temp(self, path, data):
                raise AssertionError("write attempted")

            def link_no_clobber(self, temp_path, target_path):
                raise AssertionError("write attempted")

        error = self.world.error_of(self, directory=NoWrites(), skill_dir="/")

        self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)


class SubdirRefusalTest(InstallCase):
    def test_second_brain_as_a_symlink_to_a_directory_is_refused_and_the_linked_directory_is_untouched(self):
        write_file(os.path.join(self.world.outside, "canary"))
        os.symlink(self.world.outside, self.world.subdir)
        before = snapshot(self.world.root)

        error = self.world.error_of(self, directory=None)

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.root, before))
        self.assertEqual(os.listdir(self.world.outside), ["canary"])

    def test_second_brain_as_a_dangling_symlink_is_refused_and_not_created_through(self):
        missing = self.world.path("created-through-link")
        os.symlink(missing, self.world.subdir)

        error = self.world.error_of(self)

        self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)
        self.assertFalse(os.path.lexists(missing))

    def test_second_brain_as_a_file_is_refused_and_kept(self):
        write_file(self.world.subdir)
        before = snapshot(self.world.root)

        error = self.world.error_of(self)

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.root, before))

    def test_a_real_second_brain_directory_whose_name_is_a_link_to_the_install_root_is_refused_as_protected_or_as_a_link(self):
        root = os.path.join(self.world.home, ".local", "share", "second-brain")
        os.makedirs(root)
        os.symlink(root, self.world.subdir)

        error = self.world.error_of(self)

        self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)
        self.assertEqual(os.listdir(root), [])


class ProtectedLocationTest(InstallCase):
    def test_the_default_install_root_the_config_dir_and_the_state_dir_are_refused_and_not_written(self):
        for relative in (".local/share/second-brain", ".config/second-brain", ".local/state/second-brain"):
            with self.subTest(location=relative):
                world = World(self)
                protected = os.path.join(world.home, relative)
                os.makedirs(protected)
                before = snapshot(world.home)

                error = world.error_of(self, skill_dir=protected)

                self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (world.home, before))

    def test_a_directory_inside_a_protected_location_is_refused(self):
        inside = os.path.join(self.world.home, ".local", "share", "second-brain", "versions")
        os.makedirs(inside)
        before = snapshot(self.world.home)

        error = self.world.error_of(self, skill_dir=inside)

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.home, before))

    def test_a_dir_whose_second_brain_subdirectory_would_be_a_protected_location_is_refused_even_when_absent(self):
        self.world.environment["XDG_STATE_HOME"] = self.world.dir
        before = snapshot(self.world.root)

        error = self.world.error_of(self)

        self.assert_refused(ErrorCode.SKILL_DIR_INVALID, error, (self.world.root, before))
        self.assertFalse(os.path.lexists(self.world.subdir))

    def test_xdg_variables_move_the_protected_locations(self):
        moved = self.world.path("xdg-config", "second-brain")
        os.makedirs(moved)
        self.world.environment["XDG_CONFIG_HOME"] = self.world.path("xdg-config")

        error = self.world.error_of(self, skill_dir=moved)

        self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)

    def test_the_python_environment_and_everything_inside_it_is_refused(self):
        environment_dir = self.world.path("venv")
        inside = os.path.join(environment_dir, "lib")
        os.makedirs(inside)
        locations = XdgProtectedLocations(self.world.environment, python_prefix=environment_dir)

        for skill_dir in (environment_dir, inside):
            with self.subTest(skill_dir=os.path.basename(skill_dir)):
                error = self.world.error_of(self, skill_dir=skill_dir, locations=locations)

                self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)
        self.assertEqual(os.listdir(inside), [])

    def test_a_path_that_reaches_a_protected_location_through_a_symlinked_parent_is_refused(self):
        protected = os.path.join(self.world.home, ".config", "second-brain")
        os.makedirs(protected)
        os.symlink(os.path.join(self.world.home, ".config"), self.world.path("alias"))

        error = self.world.error_of(self, skill_dir=self.world.path("alias", "second-brain"))

        self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)
        self.assertEqual(os.listdir(protected), [])

    def test_a_neighbour_with_a_similar_name_is_not_protected(self):
        neighbour = os.path.join(self.world.home, ".config", "second-brain-notes")
        os.makedirs(neighbour)

        response = self.world.run(skill_dir=neighbour)

        self.assertEqual(response.action, rules.ACTION_INSTALLED)


class TargetRefusalTest(InstallCase):
    def setUp(self):
        super().setUp()
        os.mkdir(self.world.subdir)
        self.victim = write_file(os.path.join(self.world.outside, "victim"), CANARY_TEXT, 0o600)

    def assert_foreign_and_nothing_changed(self):
        before = snapshot(self.world.root)

        error = self.world.error_of(self)

        self.assert_refused(ErrorCode.SKILL_TARGET_FOREIGN, error, (self.world.root, before))
        self.assertEqual(temp_names(self.world.subdir), [])

    def test_different_bytes_are_never_replaced(self):
        write_file(self.world.target, OTHER_BYTES)

        self.assert_foreign_and_nothing_changed()

    def test_the_packaged_bytes_plus_one_byte_are_foreign(self):
        write_file(self.world.target, GOOD_BYTES + b"\n")

        self.assert_foreign_and_nothing_changed()

    def test_an_empty_file_is_foreign(self):
        write_file(self.world.target, b"")

        self.assert_foreign_and_nothing_changed()

    def test_a_symlink_to_a_file_is_foreign_and_the_file_is_not_read_or_written(self):
        os.symlink(self.victim, self.world.target)

        self.assert_foreign_and_nothing_changed()
        self.assertEqual(read_file(self.victim), CANARY_TEXT)

    def test_a_symlink_to_a_file_with_the_packaged_bytes_is_still_foreign(self):
        write_file(self.victim, GOOD_BYTES)
        os.symlink(self.victim, self.world.target)

        self.assert_foreign_and_nothing_changed()

    def test_a_dangling_symlink_is_foreign_and_the_link_target_is_not_created(self):
        missing = os.path.join(self.world.outside, "created-through-link")
        os.symlink(missing, self.world.target)

        self.assert_foreign_and_nothing_changed()
        self.assertFalse(os.path.lexists(missing))

    def test_a_directory_is_foreign(self):
        os.mkdir(self.world.target)

        self.assert_foreign_and_nothing_changed()

    def test_a_fifo_is_foreign_and_the_call_returns_instead_of_blocking(self):
        os.mkfifo(self.world.target)

        with Deadline():
            self.assert_foreign_and_nothing_changed()

    def test_a_fifo_is_also_refused_by_a_dry_run_without_blocking(self):
        os.mkfifo(self.world.target)

        with Deadline():
            error = self.world.error_of(self, dry_run=True)

        self.assertEqual(error.code, ErrorCode.SKILL_TARGET_FOREIGN)

    def test_a_two_mebibyte_file_is_foreign_and_kept(self):
        write_file(self.world.target, b"z" * (2 * 1024 * 1024))

        self.assert_foreign_and_nothing_changed()

    def test_a_file_of_exactly_the_bound_with_other_bytes_is_foreign(self):
        write_file(self.world.target, b"z" * rules.SKILL_MAX_BYTES)

        self.assert_foreign_and_nothing_changed()

    def test_a_hard_link_to_a_file_with_other_bytes_is_foreign_and_the_other_name_is_untouched(self):
        os.link(self.victim, self.world.target)

        self.assert_foreign_and_nothing_changed()
        self.assertEqual(read_file(self.victim), CANARY_TEXT)
        self.assertEqual(os.lstat(self.victim).st_nlink, 2)


if __name__ == "__main__":
    unittest.main()
