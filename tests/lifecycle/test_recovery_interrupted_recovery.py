"""Recovery is re-runnable: whatever single write of a recovery fails, a second recover finishes and the result is the whole
previous or the whole new state. Every mutating call of the recovery is failed once, one after the other."""

import unittest

from lifecycle.crash_matrix import prepare
from lifecycle.installer_fakes import CrashAt, SimulatedCrash, Workspace
from lifecycle.recovery_support import Harness, Stash, sentinel_view, view_of

CASES = (("upgrade", "after_current"), ("upgrade", "after_manifest"), ("first_install", "after_current"), ("rollback", "after_current"),
         ("rollback", "after_manifest"), ("uninstall", "after_manifest"), ("upgrade", "after_verify"))


class InterruptedRecoveryTest(unittest.TestCase):
    def prepared(self, operation, point):
        ws = Workspace(self)
        run = prepare(operation, ws, Harness(ws))
        stash = Stash(self, ws)
        previous = view_of(ws)
        run(Harness(ws))
        new = view_of(ws)
        stash.restore()
        with self.assertRaises(SimulatedCrash):
            run(Harness(ws, faults=CrashAt(point)))
        return ws, Stash(self, ws), previous, new

    def test_a_recovery_that_fails_at_any_single_write_is_finished_by_the_next_recover(self):
        for operation, point in CASES:
            ws, crashed, previous, new = self.prepared(operation, point)
            counting = Harness(ws)
            self.assertEqual(counting.recover().exit_code, 0)
            writes = len(counting.fs.mutations())
            self.assertGreater(writes, 0)
            for nth in range(1, writes + 1):
                with self.subTest(operation=operation, point=point, failing_write=nth):
                    crashed.restore()
                    sentinels = sentinel_view(ws)
                    failing = Harness(ws)
                    failing.fs.fail_on_mutation(nth)

                    first = failing.recover()

                    self.assertIn(first.exit_code, (0, 5), first.error)
                    second = Harness(ws).recover()
                    self.assertEqual((second.exit_code, second.error), (0, None), second)
                    self.assertIn(view_of(ws), (previous, new))
                    self.assertEqual(sentinel_view(ws), sentinels)
                    self.assertEqual(Harness(ws).recover().result, "unchanged")
                    self.assertEqual(Harness(ws).status().exit_code, 0)


if __name__ == "__main__":
    unittest.main()
