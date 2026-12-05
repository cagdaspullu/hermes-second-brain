"""FilesystemSkillDirectory unit behaviour on real temp directories (WV2-4): one port operation per test."""

import contextlib
import errno
import os
import stat
import unittest
from unittest import mock

from hermes_second_brain.adapters import skill_directory
from hermes_second_brain.adapters.skill_directory import FilesystemSkillDirectory
from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.usecases.install_skill import SkillPortError, TargetRead

from lifecycle.wv2_skill_fs_support import CANARY_TEXT, Deadline, World, read_file, write_file

MAX_BYTES = rules.SKILL_MAX_BYTES


class DirectoryCase(unittest.TestCase):
    def setUp(self):
        self.world = World(self)
        self.adapter = FilesystemSkillDirectory()
        self.fifo_path = self.world.path("fifo")

    def file(self, name="f", data=CANARY_TEXT):
        return write_file(self.world.path(name), data)


class LstatKindTest(DirectoryCase):
    def test_each_kind_is_reported_without_following_links(self):
        regular = self.file()
        os.symlink(regular, self.world.path("to-file"))
        os.symlink(self.world.outside, self.world.path("to-dir"))
        os.symlink(self.world.path("missing"), self.world.path("dangling"))
        os.mkfifo(self.fifo_path)
        expected = {
            self.world.outside: rules.KIND_DIR,
            regular: rules.KIND_FILE,
            self.world.path("to-file"): rules.KIND_SYMLINK,
            self.world.path("to-dir"): rules.KIND_SYMLINK,
            self.world.path("dangling"): rules.KIND_SYMLINK,
            self.fifo_path: rules.KIND_OTHER,
            self.world.path("missing"): rules.KIND_ABSENT,
        }

        for path, kind in expected.items():
            with self.subTest(path=os.path.basename(path)):
                self.assertEqual(self.adapter.lstat_kind(path), kind)

    def test_a_missing_parent_or_a_file_in_the_middle_of_the_path_is_absent(self):
        regular = self.file()

        self.assertEqual(self.adapter.lstat_kind(self.world.path("nope", "deeper")), rules.KIND_ABSENT)
        self.assertEqual(self.adapter.lstat_kind(os.path.join(regular, "deeper")), rules.KIND_ABSENT)

    def test_a_symlink_loop_is_a_symlink_and_a_path_through_it_is_an_error_not_absent(self):
        os.symlink(self.world.path("b"), self.world.path("a"))
        os.symlink(self.world.path("a"), self.world.path("b"))

        self.assertEqual(self.adapter.lstat_kind(self.world.path("a")), rules.KIND_SYMLINK)
        with self.assertRaises(OSError) as caught:
            self.adapter.lstat_kind(self.world.path("a", "deeper"))
        self.assertEqual(caught.exception.errno, errno.ELOOP)


class RealpathTest(DirectoryCase):
    def test_links_are_resolved_and_a_missing_tail_is_kept(self):
        os.symlink(self.world.outside, self.world.path("link"))

        self.assertEqual(self.adapter.realpath(self.world.path("link", "second-brain")), os.path.join(self.world.outside, "second-brain"))

    def test_a_symlink_loop_does_not_raise(self):
        os.symlink(self.world.path("b"), self.world.path("a"))
        os.symlink(self.world.path("a"), self.world.path("b"))

        self.assertIsInstance(self.adapter.realpath(self.world.path("a")), str)


class ReadTargetTest(DirectoryCase):
    def test_absent(self):
        self.assertEqual(self.adapter.read_target(self.world.path("missing"), MAX_BYTES), TargetRead(rules.TARGET_ABSENT, None))

    def test_a_regular_file_returns_its_bytes(self):
        path = self.file(data=b"hello")

        self.assertEqual(self.adapter.read_target(path, MAX_BYTES), TargetRead(rules.TARGET_REGULAR, b"hello"))

    def test_an_empty_regular_file_is_regular_with_empty_bytes(self):
        path = self.file(data=b"")

        self.assertEqual(self.adapter.read_target(path, MAX_BYTES), TargetRead(rules.TARGET_REGULAR, b""))

    def test_the_size_bound_is_inclusive_one_byte_more_is_other(self):
        exact = self.file("exact", b"x" * MAX_BYTES)
        over = self.file("over", b"x" * (MAX_BYTES + 1))

        self.assertEqual(self.adapter.read_target(exact, MAX_BYTES).state, rules.TARGET_REGULAR)
        self.assertEqual(len(self.adapter.read_target(exact, MAX_BYTES).data), MAX_BYTES)
        self.assertEqual(self.adapter.read_target(over, MAX_BYTES), TargetRead(rules.TARGET_OTHER, None))

    def test_a_two_mebibyte_file_is_other_and_at_most_one_mebibyte_plus_one_byte_is_read(self):
        big = self.file("big", b"y" * (2 * MAX_BYTES))
        read_total = []
        real_read = os.read

        def counting_read(fd, size):
            data = real_read(fd, size)
            read_total.append(len(data))
            return data

        with mock.patch.object(skill_directory.os, "read", counting_read):
            result = self.adapter.read_target(big, MAX_BYTES)

        self.assertEqual(result, TargetRead(rules.TARGET_OTHER, None))
        self.assertLessEqual(sum(read_total), MAX_BYTES + 1)

    def test_short_reads_are_joined(self):
        path = self.file(data=b"abcdefghij")
        real_read = os.read

        with mock.patch.object(skill_directory.os, "read", lambda fd, size: real_read(fd, min(size, 3))):
            result = self.adapter.read_target(path, MAX_BYTES)

        self.assertEqual(result, TargetRead(rules.TARGET_REGULAR, b"abcdefghij"))

    def test_a_symlink_to_a_file_is_other_and_the_file_is_not_read(self):
        regular = self.file()
        os.symlink(regular, self.world.path("link"))

        self.assertEqual(self.adapter.read_target(self.world.path("link"), MAX_BYTES), TargetRead(rules.TARGET_OTHER, None))

    def test_a_dangling_symlink_and_a_symlink_loop_are_other(self):
        os.symlink(self.world.path("missing"), self.world.path("dangling"))
        os.symlink(self.world.path("loop"), self.world.path("loop"))

        for name in ("dangling", "loop"):
            with self.subTest(name=name):
                self.assertEqual(self.adapter.read_target(self.world.path(name), MAX_BYTES), TargetRead(rules.TARGET_OTHER, None))

    def test_a_directory_is_other(self):
        self.assertEqual(self.adapter.read_target(self.world.outside, MAX_BYTES), TargetRead(rules.TARGET_OTHER, None))

    def test_a_fifo_is_other_and_the_call_returns_instead_of_blocking(self):
        os.mkfifo(self.fifo_path)

        with Deadline():
            result = self.adapter.read_target(self.fifo_path, MAX_BYTES)

        self.assertEqual(result, TargetRead(rules.TARGET_OTHER, None))

    def test_the_file_is_opened_read_only_non_blocking_and_without_following_links(self):
        path = self.file()
        flags = []
        real_open = os.open

        def recording_open(name, flag, *args, **kwargs):
            flags.append(flag)
            return real_open(name, flag, *args, **kwargs)

        with mock.patch.object(skill_directory.os, "open", recording_open):
            self.adapter.read_target(path, MAX_BYTES)

        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0] & os.O_ACCMODE, os.O_RDONLY)
        for flag in (os.O_NONBLOCK, os.O_NOFOLLOW):
            self.assertTrue(flags[0] & flag)
        for flag in (os.O_CREAT, os.O_TRUNC, os.O_WRONLY, os.O_RDWR, os.O_APPEND):
            self.assertFalse(flags[0] & flag)

    def test_a_descriptor_is_never_leaked(self):
        path = self.file()
        os.symlink(path, self.world.path("link"))
        os.mkfifo(self.fifo_path)
        before = len(os.listdir("/proc/self/fd")) if os.path.isdir("/proc/self/fd") else None
        if before is None:
            self.skipTest("no /proc/self/fd on this platform")

        with Deadline():
            for name in (path, self.world.path("link"), self.fifo_path, self.world.outside, self.world.path("missing")):
                self.adapter.read_target(name, MAX_BYTES)

        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_a_path_through_a_file_is_an_error_not_absent(self):
        regular = self.file()

        with self.assertRaises(OSError):
            self.adapter.read_target(os.path.join(regular, "deeper"), MAX_BYTES)


class TempIdentityTest(DirectoryCase):
    def test_the_identity_is_the_pid_and_eight_lowercase_hex_digits(self):
        pid, token = FilesystemSkillDirectory().new_temp_identity()

        self.assertEqual(pid, os.getpid())
        self.assertRegex(token, r"^[0-9a-f]{8}$")
        rules.temp_file_name(pid, token)  # accepted by the domain rule

    def test_the_identity_comes_from_the_injected_sources(self):
        adapter = FilesystemSkillDirectory(getpid=lambda: 77, random_bytes=lambda count: b"\xde\xad\xbe\xef"[:count])

        self.assertEqual(adapter.new_temp_identity(), (77, "deadbeef"))

    def test_two_identities_differ(self):
        self.assertNotEqual(self.adapter.new_temp_identity(), self.adapter.new_temp_identity())


class MakeDirTest(DirectoryCase):
    def test_it_creates_one_directory_with_mode_0755_before_umask(self):
        previous = os.umask(0o022)
        try:
            self.adapter.make_dir(self.world.subdir)
        finally:
            os.umask(previous)

        self.assertEqual(stat.S_IMODE(os.lstat(self.world.subdir).st_mode), 0o755)

    def test_the_umask_applies(self):
        previous = os.umask(0o077)
        try:
            self.adapter.make_dir(self.world.subdir)
        finally:
            os.umask(previous)

        self.assertEqual(stat.S_IMODE(os.lstat(self.world.subdir).st_mode), 0o700)

    def test_an_existing_entry_of_any_kind_is_an_error_and_stays_as_it_was(self):
        os.symlink(self.world.outside, self.world.subdir)

        with self.assertRaises(FileExistsError):
            self.adapter.make_dir(self.world.subdir)
        self.assertTrue(os.path.islink(self.world.subdir))

    def test_a_missing_parent_is_an_error_and_no_parent_is_created(self):
        with self.assertRaises(FileNotFoundError):
            self.adapter.make_dir(self.world.path("a", "b"))
        self.assertFalse(os.path.lexists(self.world.path("a")))


class CreateTempTest(DirectoryCase):
    def setUp(self):
        super().setUp()
        self.temp = self.world.path(".SKILL.md.tmp.4242.0badc0de")

    def test_it_writes_all_bytes_with_mode_0644_before_umask(self):
        previous = os.umask(0o022)
        try:
            self.adapter.create_temp(self.temp, b"payload")
        finally:
            os.umask(previous)

        self.assertEqual(read_file(self.temp), b"payload")
        self.assertEqual(stat.S_IMODE(os.lstat(self.temp).st_mode), 0o644)

    def test_the_umask_applies_to_the_mode(self):
        previous = os.umask(0o077)
        try:
            self.adapter.create_temp(self.temp, b"payload")
        finally:
            os.umask(previous)

        self.assertEqual(stat.S_IMODE(os.lstat(self.temp).st_mode), 0o600)

    def test_it_is_created_exclusively_an_existing_file_is_never_touched(self):
        write_file(self.temp, CANARY_TEXT, 0o600)
        before = os.lstat(self.temp)

        with self.assertRaises(FileExistsError):
            self.adapter.create_temp(self.temp, b"payload")

        self.assertEqual(read_file(self.temp), CANARY_TEXT)
        after = os.lstat(self.temp)
        self.assertEqual((after.st_ino, after.st_mtime_ns, stat.S_IMODE(after.st_mode)), (before.st_ino, before.st_mtime_ns, 0o600))

    def test_a_symlink_at_the_temp_name_is_not_followed(self):
        victim = self.file("victim")
        os.symlink(victim, self.temp)

        with self.assertRaises(FileExistsError):
            self.adapter.create_temp(self.temp, b"payload")

        self.assertEqual(read_file(victim), CANARY_TEXT)

    def test_a_dangling_symlink_at_the_temp_name_is_not_followed_either(self):
        missing = self.world.path("created-through-link")
        os.symlink(missing, self.temp)

        with self.assertRaises(FileExistsError):
            self.adapter.create_temp(self.temp, b"payload")

        self.assertFalse(os.path.lexists(missing))

    def test_the_open_flags_are_exactly_create_exclusive_write_only_no_follow(self):
        flags = []
        real_open = os.open

        def recording_open(name, flag, *args, **kwargs):
            flags.append((flag, args))
            return real_open(name, flag, *args, **kwargs)

        with mock.patch.object(skill_directory.os, "open", recording_open):
            self.adapter.create_temp(self.temp, b"payload")

        (flag, args), = flags
        self.assertEqual(flag & os.O_ACCMODE, os.O_WRONLY)
        for required in (os.O_CREAT, os.O_EXCL, os.O_NOFOLLOW):
            self.assertTrue(flag & required)
        for forbidden in (os.O_TRUNC, os.O_APPEND, os.O_RDWR):
            self.assertFalse(flag & forbidden)
        self.assertEqual(args, (0o644,))

    def test_a_short_write_is_continued_until_every_byte_is_written(self):
        payload = bytes(range(256)) * 40
        real_write = os.write

        with mock.patch.object(skill_directory.os, "write", lambda fd, data: real_write(fd, bytes(data[:100]))):
            self.adapter.create_temp(self.temp, payload)

        self.assertEqual(read_file(self.temp), payload)

    def test_a_write_that_makes_no_progress_is_an_error_not_a_hang(self):
        with Deadline(), mock.patch.object(skill_directory.os, "write", lambda fd, data: 0):
            with self.assertRaises(OSError):
                self.adapter.create_temp(self.temp, b"payload")

    def test_the_file_is_flushed_with_the_injected_fsync_on_its_descriptor_before_it_is_closed(self):
        calls = []

        def fsync(fd):
            calls.append((fd, os.fstat(fd).st_size))

        FilesystemSkillDirectory(fsync=fsync).create_temp(self.temp, b"payload")

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], len(b"payload"), "the data was written before the flush")
        with self.assertRaises(OSError):
            os.fstat(calls[0][0])  # closed afterwards

    def assert_failure_leaves_the_temp_for_the_cleanup_and_leaks_nothing(self, adapter, patcher):
        if not os.path.isdir("/proc/self/fd"):
            self.skipTest("no /proc/self/fd on this platform")
        descriptors = len(os.listdir("/proc/self/fd"))

        with patcher, self.assertRaises(OSError):
            adapter.create_temp(self.temp, b"payload")

        self.assertTrue(os.path.lexists(self.temp))
        self.assertEqual(len(os.listdir("/proc/self/fd")), descriptors)
        adapter.remove_file(self.temp)
        self.assertFalse(os.path.lexists(self.temp))

    def test_a_failing_write_closes_the_descriptor_and_leaves_the_temp_for_the_cleanup(self):
        patcher = mock.patch.object(skill_directory.os, "write", side_effect=OSError(errno.ENOSPC, "full"))

        self.assert_failure_leaves_the_temp_for_the_cleanup_and_leaks_nothing(self.adapter, patcher)

    def test_a_failing_flush_closes_the_descriptor_and_leaves_the_temp_for_the_cleanup(self):
        adapter = FilesystemSkillDirectory(fsync=mock.Mock(side_effect=OSError(errno.EIO, "io")))

        self.assert_failure_leaves_the_temp_for_the_cleanup_and_leaks_nothing(adapter, contextlib.nullcontext())


class LinkTest(DirectoryCase):
    def test_a_free_target_is_linked_to_the_same_file_and_true_is_returned(self):
        source = self.file("source", b"payload")
        target = self.world.path("target")

        self.assertTrue(self.adapter.link_no_clobber(source, target))

        self.assertEqual(os.lstat(source).st_ino, os.lstat(target).st_ino)
        self.assertEqual(read_file(target), b"payload")

    def test_an_existing_target_of_any_kind_is_never_replaced_and_false_is_returned(self):
        source = self.file("source", b"payload")
        os.symlink(self.world.path("nowhere"), self.world.path("dangling"))
        os.mkdir(self.world.path("directory"))
        os.mkfifo(self.fifo_path)
        existing = write_file(self.world.path("existing"), b"mine")
        for name in ("existing", "dangling", "directory", "fifo"):
            with self.subTest(name=name):
                before = os.lstat(self.world.path(name))

                self.assertFalse(self.adapter.link_no_clobber(source, self.world.path(name)))

                after = os.lstat(self.world.path(name))
                self.assertEqual((after.st_ino, after.st_mode, after.st_mtime_ns), (before.st_ino, before.st_mode, before.st_mtime_ns))
        self.assertEqual(read_file(existing), b"mine")
        self.assertFalse(os.path.lexists(self.world.path("nowhere")))

    def test_every_other_error_is_raised(self):
        source = self.file("source")

        with self.assertRaises(FileNotFoundError):
            self.adapter.link_no_clobber(source, self.world.path("missing-dir", "target"))
        with self.assertRaises(FileNotFoundError):
            self.adapter.link_no_clobber(self.world.path("missing-source"), self.world.path("target"))

    def test_the_injected_link_function_is_used_with_source_and_target(self):
        calls = []

        def link(source, target):
            calls.append((source, target))
            os.link(source, target)

        source = self.file("source")

        FilesystemSkillDirectory(link=link).link_no_clobber(source, self.world.path("target"))

        self.assertEqual(calls, [(source, self.world.path("target"))])

    def test_an_injected_link_that_reports_exists_gives_false_and_other_errors_propagate(self):
        source = self.file("source")

        def exists(source, target):
            raise FileExistsError(errno.EEXIST, "exists")

        def broken(source, target):
            raise OSError(errno.EIO, "io")

        self.assertFalse(FilesystemSkillDirectory(link=exists).link_no_clobber(source, self.world.path("t")))
        with self.assertRaises(OSError):
            FilesystemSkillDirectory(link=broken).link_no_clobber(source, self.world.path("t"))


class RemoveTest(DirectoryCase):
    def test_a_temp_file_this_adapter_created_is_removed_and_a_second_removal_is_not_an_error(self):
        temp = self.world.path(".SKILL.md.tmp.1.00000001")
        self.adapter.create_temp(temp, b"payload")

        self.adapter.remove_file(temp)
        self.assertFalse(os.path.lexists(temp))
        self.adapter.remove_file(temp)  # an absent file is not an error

    def test_a_file_it_did_not_create_is_refused_and_stays(self):
        mine = self.file("not-created-here")

        with self.assertRaises(SkillPortError):
            self.adapter.remove_file(mine)

        self.assertEqual(read_file(mine), CANARY_TEXT)

    def test_a_file_that_already_existed_at_the_temp_name_is_never_removed_by_the_cleanup(self):
        temp = self.world.path(".SKILL.md.tmp.1.00000002")
        write_file(temp)
        with self.assertRaises(FileExistsError):
            self.adapter.create_temp(temp, b"payload")

        with self.assertRaises(SkillPortError):
            self.adapter.remove_file(temp)

        self.assertEqual(read_file(temp), CANARY_TEXT)

    def test_a_failed_removal_keeps_the_path_so_the_cleanup_can_retry(self):
        temp = self.world.path(".SKILL.md.tmp.1.00000003")
        self.adapter.create_temp(temp, b"payload")
        real_unlink = os.unlink
        attempts = []

        def flaky(path, *args, **kwargs):
            attempts.append(path)
            if len(attempts) == 1:
                raise OSError(errno.EIO, "io")
            return real_unlink(path, *args, **kwargs)

        with mock.patch.object(skill_directory.os, "unlink", flaky):
            with self.assertRaises(OSError):
                self.adapter.remove_file(temp)
            self.adapter.remove_file(temp)

        self.assertFalse(os.path.lexists(temp))

    def test_remove_empty_dir_removes_only_an_empty_directory(self):
        os.mkdir(self.world.subdir)
        write_file(self.world.target)

        with self.assertRaises(OSError):
            self.adapter.remove_empty_dir(self.world.subdir)
        self.assertEqual(read_file(self.world.target), CANARY_TEXT)
        os.unlink(self.world.target)
        self.adapter.remove_empty_dir(self.world.subdir)
        self.assertFalse(os.path.lexists(self.world.subdir))

    def test_remove_empty_dir_never_removes_a_link_or_a_file(self):
        os.symlink(self.world.outside, self.world.subdir)

        with self.assertRaises(OSError):
            self.adapter.remove_empty_dir(self.world.subdir)
        self.assertTrue(os.path.islink(self.world.subdir))
        self.assertTrue(os.path.isdir(self.world.outside))


class FsyncDirTest(DirectoryCase):
    def test_the_directory_is_opened_without_following_links_and_flushed_with_the_injected_function(self):
        os.mkdir(self.world.subdir)
        calls = []

        FilesystemSkillDirectory(fsync=lambda fd: calls.append(stat.S_ISDIR(os.fstat(fd).st_mode))).fsync_dir(self.world.subdir)

        self.assertEqual(calls, [True])

    def test_a_symlink_instead_of_the_directory_is_refused(self):
        os.symlink(self.world.outside, self.world.subdir)

        with self.assertRaises(OSError):
            self.adapter.fsync_dir(self.world.subdir)

    def test_an_unsupported_flush_is_tolerated_and_any_other_error_is_raised(self):
        os.mkdir(self.world.subdir)

        def unsupported(fd):
            raise OSError(errno.EINVAL, "not supported on this filesystem")

        def broken(fd):
            raise OSError(errno.EIO, "io")

        FilesystemSkillDirectory(fsync=unsupported).fsync_dir(self.world.subdir)
        with self.assertRaises(OSError):
            FilesystemSkillDirectory(fsync=broken).fsync_dir(self.world.subdir)

    def test_the_real_fsync_works_on_a_directory_and_a_missing_one_is_an_error(self):
        os.mkdir(self.world.subdir)

        self.adapter.fsync_dir(self.world.subdir)
        with self.assertRaises(FileNotFoundError):
            self.adapter.fsync_dir(self.world.path("missing"))

    def test_the_descriptor_is_closed_also_when_the_flush_fails(self):
        os.mkdir(self.world.subdir)
        seen = []

        def broken(fd):
            seen.append(fd)
            raise OSError(errno.EIO, "io")

        with self.assertRaises(OSError):
            FilesystemSkillDirectory(fsync=broken).fsync_dir(self.world.subdir)

        with self.assertRaises(OSError):
            os.fstat(seen[0])


if __name__ == "__main__":
    unittest.main()
