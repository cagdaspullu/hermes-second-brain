"""run_bounded: a call that may block (a lock regression) must fail the test instead of hanging the suite (N5)."""

import threading
import time
import unittest

from lifecycle.installer_fakes import run_bounded


class RunBoundedTest(unittest.TestCase):
    def test_returns_the_value_of_a_call_that_finishes_in_time(self):
        self.assertEqual(run_bounded(self, lambda a, b: a + b, 2, 3, timeout=5, hung_message="hung"), 5)

    def test_raises_what_the_call_raised(self):
        def fail():
            raise ValueError("boom")

        with self.assertRaises(ValueError):
            run_bounded(self, fail, timeout=5, hung_message="hung")

    def test_fails_with_the_given_message_when_the_call_does_not_finish_in_time(self):
        release = threading.Event()
        self.addCleanup(release.set)
        started = time.monotonic()

        with self.assertRaises(self.failureException) as context:
            run_bounded(self, lambda: release.wait(60), timeout=0.2, hung_message="a held lock must be refused, not waited for")

        self.assertIn("a held lock must be refused, not waited for", str(context.exception))
        self.assertLess(time.monotonic() - started, 5)

    def test_the_call_runs_in_a_daemon_thread_so_a_hung_call_cannot_keep_the_process_alive(self):
        release = threading.Event()
        self.addCleanup(release.set)
        seen = []

        def record():
            seen.append(threading.current_thread())

        run_bounded(self, record, timeout=5, hung_message="hung")

        self.assertTrue(seen[0].daemon)
        self.assertIsNot(seen[0], threading.current_thread())


if __name__ == "__main__":
    unittest.main()
