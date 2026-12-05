"""The exclusive lock: flock(LOCK_EX|LOCK_NB) on processing/lock, no waiting, released on every exit and on process death."""

import os
import time
import unittest

from sbprocessing.store_support import (
    GEN1,
    GEN2,
    PROBE_DIED,
    PROBE_LOCKED,
    StoreCase,
    read_file,
    run_probe,
    snapshot,
    start_holder,
    stop_holder,
)

PROMPT_SECONDS = 2.0


class SameProcessLockTest(StoreCase):
    def test_a_second_exclusive_while_the_first_is_held_is_state_locked_at_once(self):
        with self.store().exclusive():
            started = time.monotonic()
            error = self.assertCode("STATE_LOCKED", self.second_enter)
            elapsed = time.monotonic() - started

        self.assertLess(elapsed, PROMPT_SECONDS)
        self.assertNotIn(self.root, error.message)

    def second_enter(self):
        with self.store().exclusive():
            self.fail("the second session must not start")

    def test_the_same_store_object_is_refused_too(self):
        store = self.store()
        with store.exclusive():
            with self.assertRaises(Exception) as caught:
                with store.exclusive():
                    self.fail("the second session must not start")

        self.assertEqual("STATE_LOCKED", caught.exception.code.value)

    def test_the_lock_is_free_again_after_a_normal_exit(self):
        with self.store().exclusive():
            pass

        with self.store().exclusive():
            pass

    def test_the_lock_is_free_again_after_an_exception_in_the_body(self):
        with self.assertRaises(RuntimeError):
            with self.store().exclusive():
                raise RuntimeError("boom")

        self.assertFalse(self.lock_is_taken())

    def test_the_lock_is_free_again_after_a_base_exception_in_the_body(self):
        with self.assertRaises(KeyboardInterrupt):
            with self.store().exclusive():
                raise KeyboardInterrupt()

        self.assertFalse(self.lock_is_taken())

    def test_a_refused_second_session_changes_nothing_and_does_not_release_the_first(self):
        with self.store().exclusive() as session:
            session.commit(GEN1, None)
            before = snapshot(self.root)

            self.assertTrue(self.lock_is_taken())

            self.assertEqual(before, snapshot(self.root))
            self.assertTrue(self.lock_is_taken())

    def test_the_lock_file_content_is_never_written(self):
        with self.store().exclusive() as session:
            session.commit(GEN1, None)

        self.assertEqual(b"", read_file(self.lock_path))

    def test_lock_less_reads_and_listing_work_while_locked(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)
        with self.store().exclusive():
            self.assertEqual(GEN2, self.store().read_current())
            self.assertEqual(GEN1, self.store().read_previous())
            self.store().list_names()


class OtherProcessLockTest(StoreCase):
    def setUp(self):
        super().setUp()
        self.commit(GEN1)

    def test_a_probe_acquires_when_nobody_holds_the_lock(self):
        result = run_probe("try", self.state_dir)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(b"acquired", result.stdout.strip())

    def test_a_probe_is_refused_at_once_while_this_process_holds_the_lock(self):
        with self.store().exclusive():
            started = time.monotonic()
            result = run_probe("try", self.state_dir)
            elapsed = time.monotonic() - started

        self.assertEqual(PROBE_LOCKED, result.returncode, result.stderr)
        self.assertEqual(b"STATE_LOCKED", result.stdout.strip())
        self.assertLess(elapsed, 20)

    def test_this_process_is_refused_while_a_child_holds_the_lock_and_gets_it_after_a_clean_exit(self):
        holder = start_holder(self.state_dir)
        try:
            started = time.monotonic()
            self.assertCode("STATE_LOCKED", self.enter_and_fail)
            self.assertLess(time.monotonic() - started, PROMPT_SECONDS)
        finally:
            self.assertEqual(0, stop_holder(holder, b"release"))

        self.assertFalse(self.lock_is_taken())

    def enter_and_fail(self):
        with self.store().exclusive():
            self.fail("must not start while the child holds the lock")

    def test_the_lock_is_free_after_the_holder_process_dies_without_cleanup(self):
        holder = start_holder(self.state_dir)
        try:
            self.assertTrue(self.lock_is_taken())
        finally:
            code = stop_holder(holder, b"die")

        self.assertEqual(PROBE_DIED, code)
        self.assertFalse(self.lock_is_taken())
        self.commit(GEN2, GEN1)
        self.assertEqual(GEN2, read_file(self.state_path))

    def test_lock_less_reads_work_while_another_process_holds_the_lock(self):
        holder = start_holder(self.state_dir)
        try:
            before = snapshot(self.root)

            self.assertEqual(GEN1, self.store().read_current())
            self.assertIsNone(self.store().read_previous())
            self.assertEqual((), self.store().list_names().temporaries)

            self.assertEqual(before, snapshot(self.root))
        finally:
            stop_holder(holder, b"release")

    def test_a_holder_does_not_write_the_state_files_by_merely_holding_the_lock(self):
        holder = start_holder(self.state_dir)
        try:
            self.assertEqual(["lock", "state.json"], self.current_files())
        finally:
            stop_holder(holder, b"release")


if __name__ == "__main__":
    unittest.main()
