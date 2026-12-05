"""The hard-kill crash matrix (card P3.1-4a, D1): six crash points x three starting situations x four mutating commands.

Each cell runs the command in a real child process that calls `os._exit(77)` at the named point (no `finally`, no
cleanup, no flush), then checks the contract section 7 post-conditions in new processes. The expected outcome of every
cell is the table below; a point a command cannot reach is in the table with its reason and is asserted unreachable
(the command completes instead), never skipped. Power loss is NOT RUN: this is process-death evidence only.

Tokens: S = the bytes from before the command, R = the bytes after an uninterrupted run, A = absent.
"""

import unittest

from sbprocessing.crash_support import (
    COMMANDS, CRASH_EXIT_CODE, EXIT_PROCESSING, FIRST_WRITE, MARK_DONE, POINTS, REBUILD, RECOVER, REFRESH, SITUATIONS, WITH_PREVIOUS,
    WITHOUT_PREVIOUS, Cell, Lab, Verifier, run_runner,
)

# ---- the expected-outcome table ----------------------------------------------------------------------------------
# refresh and mark_done commit generation g+1: previous <- current bytes, then THE COMMIT POINT is the replace of state.json.
COMMIT = {
    "after_lock": Cell(True, "S", "S", 0),
    "before_prev_replace": Cell(True, "S", "S", 0),
    "after_prev_replace": Cell(True, "S", "R", 0),  # previous generation replaced; nothing committed yet
    "after_state_temp_written": Cell(True, "S", "R", 1),  # the new bytes sit in a temporary file
    "after_commit_replace": Cell(True, "R", "R", 0),  # committed: exactly generation g+1
    "after_commit_dirsync": Cell(True, "R", "R", 0),
}
# rebuild moves previous first, then current, to quarantine (no crash point in between), then commits generation 1.
REBUILD_CELLS = {
    "after_lock": Cell(True, "S", "S", 0),
    "before_prev_replace": Cell(True, "A", "A", 0, "PC"),
    "after_prev_replace": Cell(True, "A", "A", 0, "PC"),
    "after_state_temp_written": Cell(True, "A", "A", 1, "PC"),
    "after_commit_replace": Cell(True, "R", "R", 0, "PC"),
    "after_commit_dirsync": Cell(True, "R", "R", 0, "PC"),
}
# recover with a damaged state.json and a valid previous generation: quarantine the damaged file, then restore.
RESTORE_BYPASSES_PREVIOUS = "recover restores through restore_previous, which writes only state.json: the previous-generation points are not on its path"
RECOVER_RESTORE = {
    "after_lock": Cell(True, "S", "S", 0),
    "before_prev_replace": Cell(False, reason=RESTORE_BYPASSES_PREVIOUS),
    "after_prev_replace": Cell(False, reason=RESTORE_BYPASSES_PREVIOUS),
    "after_state_temp_written": Cell(True, "A", "S", 1, "C"),  # damaged file quarantined, restore not yet committed
    "after_commit_replace": Cell(True, "R", "S", 0, "C"),
    "after_commit_dirsync": Cell(True, "R", "S", 0, "C"),
}
NOTHING_TO_RESTORE = "damaged state.json and no previous generation: recover quarantines and writes nothing, so no write point is on its path"
RECOVER_NOTHING_TO_RESTORE = {
    "after_lock": Cell(True, "S", "S", 0),
    **{point: Cell(False, reason=NOTHING_TO_RESTORE) for point in POINTS[1:]},
}
NOTHING_STORED = "no state, no previous, no temporary file: recover returns at once (action absent) without taking the lock"
RECOVER_NOTHING_STORED = {point: Cell(False, reason=NOTHING_STORED) for point in POINTS}
UNKNOWN_NOTE = "mark_done without a state fails with UNKNOWN_NOTE before the lock is taken"
MARK_DONE_NO_STATE = {point: Cell(False, reason=UNKNOWN_NOTE, completed_exit=EXIT_PROCESSING, completed_error="UNKNOWN_NOTE") for point in POINTS}

TABLE = {
    **{(command, situation): COMMIT for command in (REFRESH, MARK_DONE) for situation in SITUATIONS},
    **{(REBUILD, situation): REBUILD_CELLS for situation in SITUATIONS},
    (RECOVER, FIRST_WRITE): RECOVER_NOTHING_STORED,
    (RECOVER, WITH_PREVIOUS): RECOVER_RESTORE,
    (RECOVER, WITHOUT_PREVIOUS): RECOVER_NOTHING_TO_RESTORE,
}
TABLE[(MARK_DONE, FIRST_WRITE)] = MARK_DONE_NO_STATE


def expected_cell(command, situation, point):
    return TABLE[(command, situation)][point]


def render_table():
    """The table as text rows: command, situation, point, current, previous, temporaries, quarantined / reason."""
    rows = []
    for command in COMMANDS:
        for situation in SITUATIONS:
            for point in POINTS:
                cell = expected_cell(command, situation, point)
                detail = (f"state.json={cell.current} prev={cell.previous} temps={cell.temporaries} quarantined={cell.quarantined or '-'}"
                          if cell.reachable else f"UNREACHABLE exit {cell.completed_exit}: {cell.reason}")
                rows.append(f"{command:9} {situation:16} {point:25} {detail}")
    return "\n".join(rows)


class TableTest(unittest.TestCase):
    def test_every_command_situation_and_point_has_a_cell(self):
        for command in COMMANDS:
            for situation in SITUATIONS:
                self.assertEqual(set(POINTS), set(TABLE[(command, situation)]), (command, situation))

    def test_an_unreachable_point_names_its_reason(self):
        for key, cells in TABLE.items():
            for point, cell in cells.items():
                if not cell.reachable:
                    with self.subTest(key=key, point=point):
                        self.assertGreater(len(cell.reason), 20)

    def test_a_commit_makes_the_new_generation_current_exactly_at_the_replace(self):
        """Contract section 7: the replace of state.json is THE COMMIT POINT."""
        for point, cell in COMMIT.items():
            with self.subTest(point=point):
                self.assertEqual("R" if point in ("after_commit_replace", "after_commit_dirsync") else "S", cell.current)

    def test_the_previous_generation_changes_only_after_its_replace_and_before_the_commit(self):
        for point, cell in COMMIT.items():
            with self.subTest(point=point):
                after_prev = POINTS.index(point) >= POINTS.index("after_prev_replace")
                self.assertEqual("R" if after_prev else "S", cell.previous)

    def test_only_the_window_between_the_temporary_write_and_the_replace_leaves_a_temporary_file(self):
        for cells in TABLE.values():
            for point, cell in cells.items():
                if cell.reachable:
                    self.assertEqual(1 if point == "after_state_temp_written" else 0, cell.temporaries, point)


class CrashMatrixTest(unittest.TestCase):
    def run_situation(self, command, situation, in_new_children=False):
        """All six points of one (command, situation) in its own world."""
        lab = Lab(self, situation, command)
        verifier = Verifier(self, lab, in_new_children)
        for point in POINTS:
            label = f"{command}/{situation}/{point}"
            with self.subTest(cell=label):
                lab.reset()
                died = run_runner(lab.world, lab.scenario.arguments, crash_at=point)
                verifier.check_death(expected_cell(command, situation, point), died, label)
                verifier.check_recovery_and_convergence(label)

    def run_matrix(self, command):
        for situation in SITUATIONS:
            self.run_situation(command, situation)

    def test_refresh_after_a_source_change(self):
        self.run_matrix(REFRESH)

    def test_rebuild(self):
        self.run_matrix(REBUILD)

    def test_recover_restoring_from_the_previous_generation(self):
        self.run_matrix(RECOVER)

    def test_mark_done(self):
        self.run_matrix(MARK_DONE)

    def test_every_step_after_the_crash_also_in_a_child_process_of_its_own(self):
        """Same cells as `test_refresh_after_a_source_change`, but `show`, `recover` and the second `refresh` are new processes too."""
        self.run_situation(REFRESH, WITH_PREVIOUS, in_new_children=True)

    def test_the_exit_code_proves_the_point_was_reached(self):
        lab = Lab(self, WITH_PREVIOUS, REFRESH)
        died = run_runner(lab.world, lab.scenario.arguments, crash_at="after_commit_replace")
        self.assertEqual(CRASH_EXIT_CODE, died.returncode)


if __name__ == "__main__":
    unittest.main()
