"""B1: for each operation and each crash point it passes through: crash, recover, and the result is the whole previous or the whole new state."""

import unittest

from lifecycle.crash_matrix import ALREADY_DONE, POINTS, SUCCESS, run_cell


class CrashMatrixTest(unittest.TestCase):
    def test_every_cell_ends_in_the_whole_previous_or_the_whole_new_state(self):
        for operation, points in POINTS.items():
            for point in points:
                with self.subTest(operation=operation, point=point):
                    cell, (previous, new, ws, rerun, _stash) = run_cell(self, operation, point)

                    self.assertIn(cell.state, ("previous", "new"))
                    self.assertEqual(cell.recover_exit, 0)
                    self._assert_rerun(cell, new)

    def _assert_rerun(self, cell, new):
        """I5: the original command, run again from the crashed state without a manual recover, succeeds and ends in the new state."""
        if cell.state == "previous":
            self.assertEqual((cell.rerun_result, cell.rerun_exit), (SUCCESS[cell.operation], 0))
        else:
            self.assertEqual((cell.rerun_result, cell.rerun_exit), ALREADY_DONE[cell.operation])

    def test_the_commit_point_separates_previous_from_new(self):
        expected_new_from = {"first_install": "after_manifest", "upgrade": "after_manifest", "rollback": "after_manifest", "uninstall": "after_manifest"}
        for operation, points in POINTS.items():
            states = {}
            for point in points:
                with self.subTest(operation=operation, point=point):
                    cell, _ = run_cell(self, operation, point)
                    states[point] = cell.state
            commit = points.index(expected_new_from[operation])
            self.assertEqual([states[p] for p in points[:commit]], ["previous"] * commit, operation)
            self.assertEqual([states[p] for p in points[commit:]], ["new"] * (len(points) - commit), operation)


if __name__ == "__main__":
    unittest.main()
