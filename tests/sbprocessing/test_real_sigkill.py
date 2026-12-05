"""A real SIGKILL (card P3.1-4a, D2): not `os._exit`, the kernel ends the process while it waits inside the commit.

The runner is started with an environment variable that makes it PAUSE at a named crash point: it creates the ready
marker, then sleeps (at most 30 s, then it ends itself with status 99). The test waits for the marker, sends SIGKILL,
asserts death by signal and applies the same post-conditions as the hard-kill matrix. Process death only: power loss
is NOT RUN.
"""

import os
import signal
import time
import unittest

from sbprocessing.crash_support import (
    COMMANDS, FIRST_WRITE, MARK_DONE, PAUSE_ENV, READY_ENV, REBUILD, RECOVER, REFRESH, SITUATIONS, WITH_PREVIOUS, Lab, Verifier, finish,
    start_runner,
)
from sbprocessing.test_crash_matrix import expected_cell

KILL_POINTS = ("after_state_temp_written", "after_commit_replace")
READY_TIMEOUT_SECONDS = 30.0
CASES = (
    *((REFRESH, situation) for situation in SITUATIONS),
    (REBUILD, WITH_PREVIOUS),
    (RECOVER, WITH_PREVIOUS),
    (MARK_DONE, WITH_PREVIOUS),
)


def wait_until_paused(child, ready_path):
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while not os.path.exists(ready_path):
        if child.poll() is not None or time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


class RealSigkillTest(unittest.TestCase):
    def kill_at(self, lab, point, label):
        ready = lab.holder_path(f"ready-{point}")
        started = time.monotonic()
        child = start_runner(lab.world, lab.scenario.arguments, extra_env={PAUSE_ENV: point, READY_ENV: ready})
        try:
            paused = wait_until_paused(child, ready)
            if paused:
                child.send_signal(signal.SIGKILL)
        finally:
            if child.poll() is None:
                child.kill()
            result = finish(child, started)
        self.assertTrue(paused, f"{label}: the runner never reached the pause point: {result.stderr}")
        self.assertEqual(-signal.SIGKILL, result.returncode, f"{label}: death by signal")
        self.assertEqual("", result.stdout, label)
        return result

    def test_a_real_sigkill_leaves_the_state_the_contract_promises(self):
        for command, situation in CASES:
            lab = Lab(self, situation, command)
            verifier = Verifier(self, lab, in_new_children=True)
            for point in KILL_POINTS:
                label = f"sigkill/{command}/{situation}/{point}"
                with self.subTest(command=command, situation=situation, point=point):
                    lab.reset()
                    self.kill_at(lab, point, label)
                    verifier.check_death(expected_cell(command, situation, point), None, label)
                    verifier.check_recovery_and_convergence(label)

    def test_the_pause_hook_does_not_fire_at_a_point_other_than_the_named_one(self):
        lab = Lab(self, WITH_PREVIOUS, REFRESH)
        lab.reset()
        ready = lab.holder_path("never-ready")
        child = start_runner(lab.world, ["show", "--config", lab.world.config], extra_env={PAUSE_ENV: "after_lock", READY_ENV: ready})
        result = finish(child, time.monotonic())
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(os.path.exists(ready))

    def test_the_cases_cover_all_four_mutating_commands(self):
        self.assertEqual(set(COMMANDS), {command for command, _ in CASES})
        self.assertIn(FIRST_WRITE, {situation for _, situation in CASES})


if __name__ == "__main__":
    unittest.main()
