"""Crash points, injected faults and the durable-write order of the file state store."""

import errno
import os
import re
import stat
import unittest
from unittest import mock

from sb_processing.usecases.ports import CommitResult
from sbprocessing.store_support import GEN1, GEN2, POINTS, HardCrash, StoreCase, crash_at, read_file, snapshot, write_file

# After the failing/crashing point of a commit of GEN2 over GEN1 (previous generation passed as GEN1):
# point -> (state.json, state.prev.json, temp file holds GEN2)
OUTCOME_ORDINARY = {
    "after_lock": (GEN1, None, False),
    "before_prev_replace": (GEN1, None, False),
    "after_prev_replace": (GEN1, GEN1, False),
    "after_state_temp_written": (GEN1, GEN1, False),
    "after_commit_replace": (GEN2, GEN1, False),
    "after_commit_dirsync": (GEN2, GEN1, False),
}
OUTCOME_HARD_CRASH = dict(OUTCOME_ORDINARY, after_state_temp_written=(GEN1, GEN1, True))


class FsyncSpy:
    """A replacement for the file/directory sync routine: counts calls per kind and fails chosen ones."""

    def __init__(self, fail_directory_call=None, fail_file_call=None, error=errno.EIO, exception=None):
        self.fail_directory_call = fail_directory_call
        self.fail_file_call = fail_file_call
        self.error = error
        self.exception = exception
        self.reset()

    def reset(self):
        self.directory_calls = 0
        self.file_calls = 0

    def __call__(self, descriptor):
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            self.directory_calls += 1
            failing = self.directory_calls == self.fail_directory_call
        else:
            self.file_calls += 1
            failing = self.file_calls == self.fail_file_call
        if failing:
            raise self.exception or OSError(self.error, "injected sync failure")
        os.fsync(descriptor)


class PointOrderTest(StoreCase):
    def test_the_six_points_fire_once_each_in_order_on_a_first_and_on_a_later_commit(self):
        for previous, new in ((None, GEN1), (GEN1, GEN2)):
            points = []
            if previous is not None:
                self.commit(previous)

            self.commit(new, previous, crash_point=points.append)

            self.assertEqual(list(POINTS), points)

    def test_after_lock_fires_when_the_lock_is_held_and_the_directory_is_prepared(self):
        seen = {}

        def hook(name):
            if name == "after_lock":
                seen["lock"] = os.path.isfile(self.lock_path)
                seen["processing"] = os.path.isdir(self.processing)
                seen["state"] = os.path.lexists(self.state_path)
                seen["locked"] = self.lock_is_taken()

        self.commit(GEN1, crash_point=hook)

        self.assertEqual({"lock": True, "processing": True, "state": False, "locked": True}, seen)

    def test_the_points_fire_in_their_documented_places(self):
        observed = {}

        def hook(name):
            observed[name] = (
                read_file(self.state_path) if os.path.lexists(self.state_path) else None,
                read_file(self.prev_path) if os.path.lexists(self.prev_path) else None,
                len(self.temp_names()),
            )

        self.commit(GEN1)
        self.commit(GEN2, GEN1, crash_point=hook)

        self.assertEqual((GEN1, None, 0), observed["after_lock"])
        self.assertEqual((GEN1, None, 0), observed["before_prev_replace"])
        self.assertEqual((GEN1, GEN1, 0), observed["after_prev_replace"])
        self.assertEqual((GEN1, GEN1, 1), observed["after_state_temp_written"])
        self.assertEqual((GEN2, GEN1, 0), observed["after_commit_replace"])
        self.assertEqual((GEN2, GEN1, 0), observed["after_commit_dirsync"])

    def test_the_temporary_file_is_complete_and_private_when_the_temp_point_fires(self):
        seen = []

        def hook(name):
            if name == "after_state_temp_written":
                (temp,) = self.temp_names()
                path = os.path.join(self.processing, temp)
                seen.append((read_file(path), stat.S_IMODE(os.lstat(path).st_mode), re.fullmatch(r"\.state-[0-9a-f]+\.tmp", temp) is not None))

        self.commit(GEN1)
        self.commit(GEN2, GEN1, crash_point=hook)

        self.assertEqual([(GEN2, 0o600, True)], seen)

    def test_the_commit_point_is_the_state_replace_and_the_directory_is_synced_after_it(self):
        events = []
        real_replace = os.replace

        def spying_replace(source, destination):
            events.append(("replace", os.path.basename(destination)))
            real_replace(source, destination)

        def spying_fsync(descriptor):
            events.append(("dir" if stat.S_ISDIR(os.fstat(descriptor).st_mode) else "file",))
            os.fsync(descriptor)

        self.commit(GEN1)
        with mock.patch.object(os, "replace", spying_replace):
            with self.store(fsync=spying_fsync, crash_point=lambda name: events.append(("point", name))).exclusive() as session:
                del events[:]
                session.commit(GEN2, GEN1)

        self.assertEqual(
            [
                ("point", "before_prev_replace"),
                ("file",),
                ("replace", "state.prev.json"),
                ("point", "after_prev_replace"),
                ("dir",),
                ("file",),
                ("point", "after_state_temp_written"),
                ("replace", "state.json"),
                ("point", "after_commit_replace"),
                ("dir",),
                ("point", "after_commit_dirsync"),
            ],
            events,
        )


class OrdinaryExceptionTest(StoreCase):
    def test_a_raising_hook_at_every_point_leaves_the_files_the_point_implies_and_no_temporary(self):
        for point in POINTS:
            with self.subTest(point=point):
                self.setUp()
                self.commit(GEN1)
                expected_state, expected_prev, _ = OUTCOME_ORDINARY[point]

                with self.assertRaises(RuntimeError):
                    self.commit(GEN2, GEN1, crash_point=crash_at(point, RuntimeError("injected")))

                self.assertEqual(expected_state, read_file(self.state_path))
                self.assertEqual(expected_prev, read_file(self.prev_path) if os.path.lexists(self.prev_path) else None)
                self.assertEqual([], self.temp_names())
                self.assertFalse(self.lock_is_taken())

    def test_a_raising_hook_on_a_first_commit_leaves_nothing_but_the_lock_before_the_commit_point(self):
        for point in POINTS[:4]:
            with self.subTest(point=point):
                self.setUp()
                with self.assertRaises(RuntimeError):
                    self.commit(GEN1, crash_point=crash_at(point, RuntimeError("injected")))

                self.assertFalse(os.path.lexists(self.state_path))
                self.assertFalse(os.path.lexists(self.prev_path))
                self.assertEqual([], self.temp_names())

    def test_the_exception_is_the_one_raised_not_a_wrapper(self):
        marker = RuntimeError("marker")

        with self.assertRaises(RuntimeError) as caught:
            self.commit(GEN1, crash_point=crash_at("after_state_temp_written", marker))

        self.assertIs(marker, caught.exception)


class HardCrashTest(StoreCase):
    def test_a_hard_crash_at_every_point_leaves_the_files_exactly_as_the_point_implies(self):
        for point in POINTS:
            with self.subTest(point=point):
                self.setUp()
                self.commit(GEN1)
                expected_state, expected_prev, temp_left = OUTCOME_HARD_CRASH[point]

                with self.assertRaises(HardCrash):
                    self.commit(GEN2, GEN1, crash_point=crash_at(point, HardCrash()))

                self.assertEqual(expected_state, read_file(self.state_path))
                self.assertEqual(expected_prev, read_file(self.prev_path) if os.path.lexists(self.prev_path) else None)
                temps = self.temp_names()
                self.assertEqual(1 if temp_left else 0, len(temps))
                if temp_left:
                    self.assertEqual(GEN2, read_file(os.path.join(self.processing, temps[0])))
                self.assertFalse(self.lock_is_taken(), "the lock must be gone with the dead process")

    def test_after_a_hard_crash_the_store_recovers_by_removing_temporaries_and_committing_again(self):
        for point in POINTS:
            with self.subTest(point=point):
                self.setUp()
                self.commit(GEN1)
                with self.assertRaises(HardCrash):
                    self.commit(GEN2, GEN1, crash_point=crash_at(point, HardCrash()))

                with self.store().exclusive() as session:
                    session.remove_temporaries()
                    current = session.read_current()
                    session.commit(GEN2, current)

                self.assertEqual(GEN2, read_file(self.state_path))
                self.assertEqual([], self.temp_names())

    def test_a_hard_crash_while_the_temp_is_synced_leaves_the_temp_and_changes_nothing_else(self):
        self.commit(GEN1)
        before = snapshot(self.processing)

        with self.assertRaises(HardCrash):
            self.commit(GEN2, GEN1, fsync=FsyncSpy(fail_file_call=2, exception=HardCrash()))

        after = snapshot(self.processing)
        added = set(after) - set(before)
        self.assertEqual(2, len(added))
        self.assertIn("state.prev.json", added)
        self.assertEqual(1, len(self.temp_names()))
        self.assertEqual(GEN1, read_file(self.state_path))


class InjectedFaultTest(StoreCase):
    def setUp(self):
        super().setUp()
        self.commit(GEN1)

    def assertUntouched(self, state=GEN1, prev=None):
        self.assertEqual(state, read_file(self.state_path))
        self.assertEqual(prev, read_file(self.prev_path) if os.path.lexists(self.prev_path) else None)
        self.assertEqual([], self.temp_names())

    def test_a_failing_file_sync_of_the_state_temp_is_state_io_and_the_temp_is_removed(self):
        spy = FsyncSpy(fail_file_call=2)

        with self.assertRaises(Exception) as caught:
            self.commit(GEN2, GEN1, fsync=spy)

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertIn("EIO", caught.exception.message)
        self.assertUntouched(GEN1, GEN1)

    def test_a_failing_file_sync_of_the_previous_temp_is_state_io_and_nothing_changes(self):
        with self.assertRaises(Exception) as caught:
            self.commit(GEN2, GEN1, fsync=FsyncSpy(fail_file_call=1))

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertUntouched(GEN1, None)

    def test_an_unsupported_errno_is_not_tolerated_for_a_file_sync(self):
        with self.assertRaises(Exception) as caught:
            self.commit(GEN2, GEN1, fsync=FsyncSpy(fail_file_call=2, error=errno.EINVAL))

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertUntouched(GEN1, GEN1)

    def test_a_failing_replace_of_the_previous_generation_is_state_io_and_cleans_up(self):
        with mock.patch.object(os, "replace", side_effect=OSError(errno.EIO, "boom")):
            with self.assertRaises(Exception) as caught:
                self.commit(GEN2, GEN1)

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertUntouched(GEN1, None)

    def test_a_failing_commit_replace_is_state_io_keeps_the_old_state_and_cleans_up(self):
        real_replace = os.replace

        def failing_second(source, destination):
            if os.path.basename(destination) == "state.json":
                raise OSError(errno.EXDEV, "boom")
            real_replace(source, destination)

        with mock.patch.object(os, "replace", failing_second):
            with self.assertRaises(Exception) as caught:
                self.commit(GEN2, GEN1)

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertIn("EXDEV", caught.exception.message)
        self.assertUntouched(GEN1, GEN1)

    def test_a_failing_write_is_state_io_and_the_partial_temp_is_removed(self):
        with mock.patch.object(os, "write", side_effect=OSError(errno.ENOSPC, "full")):
            with self.assertRaises(Exception) as caught:
                self.commit(GEN2, GEN1)

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertIn("ENOSPC", caught.exception.message)
        self.assertUntouched(GEN1, None)

    def test_short_writes_are_completed(self):
        real_write = os.write

        def one_byte_at_a_time(descriptor, data):
            return real_write(descriptor, bytes(data[:1]))

        with mock.patch.object(os, "write", one_byte_at_a_time):
            self.commit(GEN2, GEN1)

        self.assertEqual(GEN2, read_file(self.state_path))
        self.assertEqual(GEN1, read_file(self.prev_path))

    def test_a_failed_cleanup_does_not_hide_the_original_error(self):
        with mock.patch.object(os, "write", side_effect=OSError(errno.ENOSPC, "full")):
            with mock.patch.object(os, "unlink", side_effect=OSError(errno.EPERM, "no")):
                with self.assertRaises(Exception) as caught:
                    self.commit(GEN2, GEN1)

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertIn("ENOSPC", caught.exception.message)


class TempFileSafetyTest(StoreCase):
    def setUp(self):
        super().setUp()
        self.commit(GEN1)

    def test_a_planted_symlink_at_the_temp_name_is_not_followed(self):
        victim = os.path.join(self.root, "victim")
        write_file(victim, b"victim-content")
        names = iter((bytes.fromhex("aa" * 8), bytes.fromhex("bb" * 8), bytes.fromhex("bb" * 8)))
        os.symlink(victim, os.path.join(self.processing, "." + "state-" + "aa" * 8 + ".tmp"))

        with mock.patch.object(os, "urandom", lambda count: next(names)):
            self.commit(GEN2, None)

        self.assertEqual(b"victim-content", read_file(victim))
        self.assertEqual(GEN2, read_file(self.state_path))
        self.assertTrue(os.path.islink(os.path.join(self.processing, ".state-" + "aa" * 8 + ".tmp")))

    def test_an_exhausted_name_space_is_state_io_and_overwrites_nothing(self):
        planted = os.path.join(self.processing, ".state-" + "cc" * 8 + ".tmp")
        write_file(planted, b"foreign")

        with mock.patch.object(os, "urandom", lambda count: bytes.fromhex("cc" * 8)):
            with self.assertRaises(Exception) as caught:
                self.commit(GEN2, None)

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertIn("EEXIST", caught.exception.message)
        self.assertEqual(b"foreign", read_file(planted))
        self.assertEqual(GEN1, read_file(self.state_path))


class DirectorySyncTest(StoreCase):
    def setUp(self):
        super().setUp()
        self.commit(GEN1)

    def commit_with(self, spy):
        with self.store(fsync=spy).exclusive() as session:
            spy.reset()
            return session.commit(GEN2, GEN1)

    def test_a_failing_directory_sync_after_the_previous_replace_is_state_io_and_nothing_is_committed(self):
        spy = FsyncSpy(fail_directory_call=1)

        with self.assertRaises(Exception) as caught:
            self.commit_with(spy)

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertEqual(GEN1, read_file(self.state_path))
        self.assertEqual(GEN1, read_file(self.prev_path))
        self.assertEqual([], self.temp_names())
        self.assertEqual(1, spy.directory_calls)

    def test_a_failing_directory_sync_after_the_commit_replace_is_reported_not_raised(self):
        result = self.commit_with(FsyncSpy(fail_directory_call=2))

        self.assertEqual(CommitResult(directory_synced=False), result)
        self.assertEqual(GEN2, read_file(self.state_path))
        self.assertEqual(GEN1, read_file(self.prev_path))
        self.assertEqual([], self.temp_names())

    def test_the_after_commit_point_still_fires_when_the_directory_sync_failed(self):
        points = []

        spy = FsyncSpy(fail_directory_call=2)
        with self.store(fsync=spy, crash_point=points.append).exclusive() as session:
            spy.reset()
            result = session.commit(GEN2, GEN1)

        self.assertFalse(result.directory_synced)
        self.assertEqual("after_commit_dirsync", points[-1])

    def test_a_failing_directory_sync_of_a_restore_is_reported_the_same_way(self):
        with self.store(fsync=FsyncSpy(fail_directory_call=1)).exclusive() as session:
            result = session.restore_previous(GEN1)

        self.assertEqual(CommitResult(False), result)
        self.assertEqual(GEN1, read_file(self.state_path))

    def test_the_tolerated_errnos_are_not_failures_in_either_place(self):
        for number in (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP):
            for call in (1, 2):
                with self.subTest(errno=errno.errorcode[number], call=call):
                    self.setUp()
                    result = self.commit_with(FsyncSpy(fail_directory_call=call, error=number))

                    # Same rule as the installer's fsync_dir: an unsupported directory sync is swallowed and counts as done.
                    self.assertEqual(CommitResult(True), result)
                    self.assertEqual(GEN2, read_file(self.state_path))

    def test_other_errnos_still_fail_the_previous_generation_sync_and_report_after_the_commit(self):
        for number in (errno.EPERM, errno.EACCES, errno.ENOSPC):
            with self.subTest(errno=errno.errorcode[number]):
                self.setUp()
                with self.assertRaises(Exception) as caught:
                    self.commit_with(FsyncSpy(fail_directory_call=1, error=number))
                self.assertEqual("STATE_IO", caught.exception.code.value)
                self.assertIn(errno.errorcode[number], caught.exception.message)

                self.setUp()
                self.assertEqual(CommitResult(False), self.commit_with(FsyncSpy(fail_directory_call=2, error=number)))

    def test_a_failing_directory_sync_while_the_directories_are_created_is_state_io(self):
        StoreCase.setUp(self)

        with self.assertRaises(Exception) as caught:
            with self.store(fsync=FsyncSpy(fail_directory_call=1)).exclusive():
                self.fail("the session must not start")

        self.assertEqual("STATE_IO", caught.exception.code.value)
        self.assertFalse(self.lock_is_taken())


if __name__ == "__main__":
    unittest.main()
