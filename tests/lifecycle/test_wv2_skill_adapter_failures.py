"""Injected failures at every step and racing writers, with the real adapters on real temp directories (WV2-4)."""

import errno
import os
import unittest
from unittest import mock

from hermes_second_brain.adapters import skill_directory
from hermes_second_brain.adapters.skill_directory import FilesystemSkillDirectory
from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode

from lifecycle.wv2_skill_fakes import GOOD_BYTES
from lifecycle.wv2_skill_fs_support import CANARY_TEXT, FIXED_IDENTITY, OTHER_BYTES, Deadline, World, names, read_file, write_file

EIO = OSError(errno.EIO, "injected input/output error")


def all_temp_files(root):
    found = []
    for directory, _, files in os.walk(root):
        found += [os.path.join(directory, name) for name in files if name.startswith(".SKILL.md.tmp.")]
    return found


class FailureCase(unittest.TestCase):
    def setUp(self):
        self.world = World(self)

    def assert_io_error_without_residue(self, directory, subdir_existed=False):
        """The call fails with IO_ERROR; no temp file exists; a directory this run created is gone."""
        before = names(self.world.dir)
        error = self.world.error_of(self, directory=directory)

        self.assertEqual(error.code, ErrorCode.IO_ERROR)
        self.assertNotIn(self.world.root, error.message)
        self.assertEqual(all_temp_files(self.world.root), [])
        if not subdir_existed:
            self.assertEqual(names(self.world.dir), before, "the directory created by this run was removed")
        return error

    def failing_fsync(self, on_call, failure=EIO):
        counter = {"calls": 0}

        def fsync(fd):
            counter["calls"] += 1
            if counter["calls"] == on_call:
                raise failure
            os.fsync(fd)

        return fsync


class FailureAtEachStepBeforeThePublishTest(FailureCase):
    def test_mkdir_fails_nothing_is_left(self):
        class Broken(FilesystemSkillDirectory):
            def make_dir(self, path):
                raise EIO

        self.assert_io_error_without_residue(Broken())

    def test_a_failing_write_removes_the_temp_file_and_the_directory_created_by_this_run(self):
        with mock.patch.object(skill_directory.os, "write", side_effect=OSError(errno.ENOSPC, "full")):
            self.assert_io_error_without_residue(FilesystemSkillDirectory())

    def test_a_failing_write_keeps_a_directory_that_existed_before(self):
        os.mkdir(self.world.subdir)

        with mock.patch.object(skill_directory.os, "write", side_effect=OSError(errno.ENOSPC, "full")):
            self.assert_io_error_without_residue(FilesystemSkillDirectory(), subdir_existed=True)

        self.assertEqual(names(self.world.subdir), [])

    def test_a_failing_file_flush_removes_the_temp_file_and_the_created_directory(self):
        self.assert_io_error_without_residue(FilesystemSkillDirectory(fsync=self.failing_fsync(1)))

    def test_a_failing_file_flush_keeps_a_directory_that_existed_before(self):
        os.mkdir(self.world.subdir)

        self.assert_io_error_without_residue(FilesystemSkillDirectory(fsync=self.failing_fsync(1)), subdir_existed=True)

        self.assertEqual(names(self.world.subdir), [])

    def test_a_failing_link_removes_the_temp_file_and_the_created_directory(self):
        def link(source, target):
            raise EIO

        self.assert_io_error_without_residue(FilesystemSkillDirectory(link=link))

    def test_a_failing_link_keeps_a_directory_that_existed_before_and_publishes_nothing(self):
        os.mkdir(self.world.subdir)

        def link(source, target):
            raise OSError(errno.EPERM, "links are not allowed here")

        self.assert_io_error_without_residue(FilesystemSkillDirectory(link=link), subdir_existed=True)

        self.assertEqual(names(self.world.subdir), [])

    def test_a_keyboard_interrupt_during_the_flush_cleans_up_and_is_re_raised(self):
        adapter = FilesystemSkillDirectory(fsync=self.failing_fsync(1, KeyboardInterrupt()))

        with self.assertRaises(KeyboardInterrupt):
            self.world.run(adapter)

        self.assertEqual(all_temp_files(self.world.root), [])
        self.assertEqual(names(self.world.dir), [])

    def test_a_temp_name_that_already_exists_is_an_error_and_the_other_file_survives_the_cleanup(self):
        os.mkdir(self.world.subdir)
        pid, token = FIXED_IDENTITY
        existing = write_file(os.path.join(self.world.subdir, rules.temp_file_name(pid, token)), CANARY_TEXT, 0o600)
        adapter = FilesystemSkillDirectory(getpid=lambda: pid, random_bytes=lambda count: bytes.fromhex(token))
        before = os.lstat(existing)

        error = self.world.error_of(self, directory=adapter)

        self.assertEqual(error.code, ErrorCode.IO_ERROR)
        self.assertEqual(read_file(existing), CANARY_TEXT)
        after = os.lstat(existing)
        self.assertEqual((after.st_ino, after.st_mtime_ns, after.st_mode), (before.st_ino, before.st_mtime_ns, before.st_mode))
        self.assertEqual(names(self.world.subdir), [os.path.basename(existing)])

    def test_a_directory_created_by_somebody_else_between_the_check_and_the_mkdir_is_an_error_and_stays(self):
        class Racing(FilesystemSkillDirectory):
            def make_dir(self, path):
                os.mkdir(path)  # the racing writer wins
                write_file(os.path.join(path, "theirs"))
                super().make_dir(path)

        error = self.world.error_of(self, directory=Racing())

        self.assertEqual(error.code, ErrorCode.IO_ERROR)
        self.assertEqual(names(self.world.subdir), ["theirs"])

    def test_after_any_failure_a_retry_installs_cleanly(self):
        with mock.patch.object(skill_directory.os, "write", side_effect=OSError(errno.ENOSPC, "full")):
            self.world.error_of(self, directory=FilesystemSkillDirectory())

        response = self.world.run()

        self.assertEqual((response.action, response.created_dir), (rules.ACTION_INSTALLED, True))
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])


class FailureAfterThePublishTest(FailureCase):
    """The link is done: the file is installed, so only the temp name is cleaned up and the directory stays (it is not empty)."""

    def assert_installed_without_temp(self):
        self.assertEqual(all_temp_files(self.world.root), [])
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])
        self.assertEqual(read_file(self.world.target), GOOD_BYTES)
        self.assertEqual(os.lstat(self.world.target).st_nlink, 1)

    def test_a_failing_unlink_of_the_temp_file_is_retried_by_the_cleanup_and_leaves_no_temp_file(self):
        class FlakyUnlink(FilesystemSkillDirectory):
            failures = 1

            def remove_file(self, path):
                if self.failures:
                    self.failures -= 1
                    raise EIO
                super().remove_file(path)

        self.assert_io_error_without_residue(FlakyUnlink(), subdir_existed=True)

        self.assert_installed_without_temp()
        self.assertEqual(self.world.run().action, rules.ACTION_UNCHANGED, "the next run sees the finished file")

    def test_a_failing_flush_of_the_directory_leaves_the_finished_file_and_no_temp_file(self):
        self.assert_io_error_without_residue(FilesystemSkillDirectory(fsync=self.failing_fsync(2)), subdir_existed=True)

        self.assert_installed_without_temp()
        self.assertEqual(self.world.run().action, rules.ACTION_UNCHANGED)

    def test_a_keyboard_interrupt_during_the_directory_flush_is_re_raised_and_leaves_no_temp_file(self):
        with self.assertRaises(KeyboardInterrupt):
            self.world.run(FilesystemSkillDirectory(fsync=self.failing_fsync(2, KeyboardInterrupt())))

        self.assert_installed_without_temp()


class RacingWriterTest(FailureCase):
    def racing_link(self, create):
        """A link hook: another writer creates the target (by `create`) right before the real, no-clobber link."""

        def link(source, target):
            create(target)
            os.link(source, target)

        return link

    def adapter_with_race(self, create):
        os.mkdir(self.world.subdir)
        return FilesystemSkillDirectory(link=self.racing_link(create))

    def test_a_racing_writer_with_other_bytes_wins_and_is_never_overwritten(self):
        adapter = self.adapter_with_race(lambda target: write_file(target, OTHER_BYTES, 0o600))

        error = self.world.error_of(self, directory=adapter)

        self.assertEqual(error.code, ErrorCode.SKILL_TARGET_FOREIGN)
        self.assertEqual(read_file(self.world.target), OTHER_BYTES)
        self.assertEqual(names(self.world.subdir), ["SKILL.md"], "the temp file is gone")

    def test_a_racing_writer_with_the_same_bytes_gives_unchanged_and_the_file_is_theirs(self):
        adapter = self.adapter_with_race(lambda target: write_file(target, GOOD_BYTES, 0o600))

        response = self.world.run(adapter)

        self.assertEqual(response.action, rules.ACTION_UNCHANGED)
        self.assertEqual(read_file(self.world.target), GOOD_BYTES)
        self.assertEqual(os.lstat(self.world.target).st_mode & 0o777, 0o600, "their file was not replaced")
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])

    def test_a_racing_symlink_or_directory_or_fifo_at_the_target_is_foreign_and_untouched(self):
        victim = write_file(os.path.join(self.world.outside, "victim"))
        creators = {
            "symlink": lambda target: os.symlink(victim, target),
            "dangling": lambda target: os.symlink(os.path.join(self.world.outside, "gone"), target),
            "directory": lambda target: os.mkdir(target),
            "fifo": lambda target: os.mkfifo(target),
        }
        for name, create in creators.items():
            with self.subTest(race=name):
                world = World(self)
                os.mkdir(world.subdir)
                adapter = FilesystemSkillDirectory(link=self.racing_link(create))

                with Deadline():  # a FIFO that is opened for reading without O_NONBLOCK would block here
                    error = world.error_of(self, directory=adapter)

                self.assertEqual(error.code, ErrorCode.SKILL_TARGET_FOREIGN)
                self.assertEqual(names(world.subdir), ["SKILL.md"])
                self.assertEqual(read_file(victim), CANARY_TEXT)
                self.assertEqual(os.listdir(self.world.outside), ["victim"])

    def test_a_target_that_vanishes_again_is_an_io_error_with_fixed_text_and_no_temp_file(self):
        def link(source, target):
            raise FileExistsError(errno.EEXIST, "it was there a moment ago")

        os.mkdir(self.world.subdir)

        error = self.world.error_of(self, directory=FilesystemSkillDirectory(link=link))

        self.assertEqual(error.code, ErrorCode.IO_ERROR)
        self.assertEqual(names(self.world.subdir), [])

    def test_the_racer_wins_even_when_the_second_brain_directory_was_created_by_this_run(self):
        def link_after_race(source, target):
            write_file(target, OTHER_BYTES)
            os.link(source, target)

        error = self.world.error_of(self, directory=FilesystemSkillDirectory(link=link_after_race))

        self.assertEqual(error.code, ErrorCode.SKILL_TARGET_FOREIGN)
        self.assertEqual(read_file(self.world.target), OTHER_BYTES)
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])


if __name__ == "__main__":
    unittest.main()
