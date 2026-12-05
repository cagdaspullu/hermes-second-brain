"""The lock between real processes (card P3.1-4a, D3): flock contention, release by death, lock-less show, racing refreshes.

Process A holds the lock inside the runner (`--hold-lock-seconds`, ready marker through the environment); everything
else is a second or third real process. Synthetic data only; process-level evidence on this platform only.
"""

import os
import signal
import time
import unittest

from sbprocessing.crash_support import (
    EXIT_OK, EXIT_PROCESSING, READY_ENV, REFRESH, WITH_PREVIOUS, FIRST_WRITE, Lab, command_arguments, finish, lock_is_free, read_files,
    run_runner, start_runner,
)

HOLD_SECONDS = 25
LOCKED_WITHIN_SECONDS = 2.0
RACE_REPEATS = 5
START_DELAY_SECONDS = 0.6


class HeldLock(unittest.TestCase):
    """A real child holds the lock of a world in the situation "state at generation g with a previous generation"."""

    def setUp(self):
        self.lab = Lab(self, WITH_PREVIOUS, REFRESH)
        self.lab.reset()
        self.world = self.lab.world
        self.started = time.monotonic()
        self.ready = self.lab.holder_path("holder-ready")
        self.holder = start_runner(self.world, self.lab.scenario.arguments, extra_env={READY_ENV: self.ready}, hold_lock_seconds=HOLD_SECONDS)
        self.addCleanup(self.reap_holder)
        deadline = time.monotonic() + 30
        while not os.path.exists(self.ready):
            self.assertIsNone(self.holder.poll(), "the holder died before it held the lock")
            self.assertLess(time.monotonic(), deadline, "the holder never reported the lock")
            time.sleep(0.01)

    def reap_holder(self):
        if self.holder.returncode is None:
            self.holder.kill()
            finish(self.holder, self.started)

    def kill_holder(self):
        self.holder.send_signal(signal.SIGKILL)
        result = finish(self.holder, self.started)
        self.assertEqual(-signal.SIGKILL, result.returncode)
        return result


class LockContentionTest(HeldLock):
    def test_a_second_refresh_is_refused_at_once_and_changes_nothing(self):
        picture = self.world.state_picture()
        files = read_files(self.world)
        refused = run_runner(self.world, self.lab.scenario.arguments)
        self.assertEqual((EXIT_PROCESSING, "STATE_LOCKED"), (refused.returncode, refused.error_code), refused.stdout)
        self.assertLess(refused.seconds, LOCKED_WITHIN_SECONDS, "no waiting, no retry")
        self.assertEqual(picture, self.world.state_picture(), "the refused refresh changed nothing")
        self.assertEqual(files, read_files(self.world))
        self.assertFalse(lock_is_free(self.world), "the holder still holds it")

    def test_every_mutating_command_is_refused_while_the_lock_is_held(self):
        for command in ("rebuild", "recover", "mark-done"):
            operands = ("a.md", self.world.note_sha256("a.md")) if command == "mark-done" else ()
            with self.subTest(command=command):
                refused = run_runner(self.world, command_arguments(self.world, command, *operands))
                self.assertEqual((EXIT_PROCESSING, "STATE_LOCKED"), (refused.returncode, refused.error_code), refused.stdout)
                self.assertLess(refused.seconds, LOCKED_WITHIN_SECONDS)

    def test_show_works_while_the_lock_is_held(self):
        shown = run_runner(self.world, command_arguments(self.world, "show"))
        self.assertEqual(EXIT_OK, shown.returncode, shown.stdout)
        self.assertEqual((True, 2), (shown.payload["result"]["present"], shown.payload["result"]["generation"]))

    def test_the_lock_is_free_the_moment_the_holder_is_killed(self):
        self.assertFalse(lock_is_free(self.world))
        self.kill_holder()
        self.assertTrue(lock_is_free(self.world), "the kernel released the flock with the dead process")
        ran = run_runner(self.world, self.lab.scenario.arguments)
        self.assertEqual((EXIT_OK, None), (ran.returncode, ran.error_code), ran.stdout)
        self.assertEqual(self.lab.scenario.reference.current, read_files(self.world).current)


class RacingRefreshTest(unittest.TestCase):
    def test_two_refreshes_started_together_end_in_success_or_locked_and_one_valid_state(self):
        for situation in (FIRST_WRITE, WITH_PREVIOUS):
            lab = Lab(self, situation, REFRESH)
            for attempt in range(RACE_REPEATS):
                with self.subTest(situation=situation, attempt=attempt):
                    lab.reset()
                    start_at = time.time() + START_DELAY_SECONDS
                    started = time.monotonic()
                    children = [start_runner(lab.world, lab.scenario.arguments, start_at=start_at) for _ in range(2)]
                    results = [finish(child, started) for child in children]
                    for result in results:
                        self.assertIn((result.returncode, result.error_code), ((EXIT_OK, None), (EXIT_PROCESSING, "STATE_LOCKED")), result.stdout + result.stderr)
                    self.assertIn(EXIT_OK, [result.returncode for result in results], "somebody wins")
                    files = read_files(lab.world)
                    self.assertEqual(lab.scenario.reference.current, files.current, "the final state.json is the uninterrupted one")
                    self.assertEqual(lab.scenario.reference.previous, files.previous)
                    self.assertEqual((), files.temporaries)
                    self.assertTrue(lock_is_free(lab.world))


if __name__ == "__main__":
    unittest.main()
