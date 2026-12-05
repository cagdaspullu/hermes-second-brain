"""The kill soak, small (card P3.1-4a, D5): 15 iterations in the sandbox plus the determinism of its pieces.

Process-death evidence only. Power loss, other platforms and a longer soak on the host are NOT RUN here.
"""

import json
import os
import random
import signal
import subprocess
import sys
import tempfile
import unittest

from sbprocessing import crash_support as support
from sbprocessing.kill_soak import (
    N_NOTES, SUMMARY_KEYS, Mutator, apply_operations, compare_with_reference, found_problems, initial_notes, run_killed_refresh,
)

ITERATIONS = 15
SEED = 20261128


def soak_command(*words):
    return [sys.executable, "-B", "-W", "error", "-m", "sbprocessing.kill_soak", *words]


class SoakProcessTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.holder = os.path.realpath(holder.name)
        self.out = os.path.join(self.holder, "out")

    def run_soak(self, *words):
        return subprocess.run(
            soak_command(*words), env=support.minimal_environment(self.holder), cwd=self.holder, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, check=False, timeout=240,
        )

    def test_fifteen_iterations_hold_and_the_summary_is_one_json_object(self):
        run = self.run_soak("--iterations", str(ITERATIONS), "--seed", str(SEED), "--out", self.out)
        self.assertEqual((0, ""), (run.returncode, run.stderr), run.stdout)
        self.assertEqual(1, len(run.stdout.splitlines()))
        summary = json.loads(run.stdout)
        self.assertEqual(set(SUMMARY_KEYS), set(summary))
        self.assertTrue(summary["ok"], summary)
        self.assertEqual(ITERATIONS, summary["iterations"])
        self.assertEqual(ITERATIONS, summary["killed"] + summary["completed_before_kill"])
        self.assertEqual(ITERATIONS, summary["states_found_valid"])
        self.assertTrue(summary["final_equals_reference"])
        self.assertEqual(sys.version.split()[0], summary["python"])
        self.assertTrue(set(summary["recoveries_by_action"]) <= {"none", "absent", "restored_from_previous", "rebuilt_empty"})
        self.assertEqual(ITERATIONS, sum(summary["recoveries_by_action"].values()))
        with open(os.path.join(self.out, "soak.json"), encoding="utf-8") as handle:
            written = json.load(handle)
        self.assertEqual(summary, {key: written[key] for key in summary})
        print(run.stdout.strip())  # the sandbox summary, for the handoff

    def test_it_writes_only_below_out(self):
        before = sorted(os.listdir(self.holder))
        self.run_soak("--iterations", "2", "--seed", "3", "--out", self.out)
        self.assertEqual(sorted(before + ["out"]), sorted(os.listdir(self.holder)))

    def test_bad_arguments_are_a_usage_error(self):
        for words in (("--iterations", "0", "--seed", "1", "--out", self.out), ("--iterations", "x", "--seed", "1", "--out", self.out),
                      ("--iterations", "2", "--seed", "1"), ()):
            with self.subTest(words=words):
                run = self.run_soak(*words)
                self.assertEqual((2, ""), (run.returncode, run.stdout))
        self.assertFalse(os.path.exists(self.out))


class MutatorTest(unittest.TestCase):
    def plan(self, seed, rounds=12):
        mutator = Mutator(random.Random(seed))
        files = initial_notes()
        history = []
        for _ in range(rounds):
            history.append(mutator.next_round(files))
        return history, files

    def test_the_synthetic_source_has_forty_deterministic_notes(self):
        notes = initial_notes()
        self.assertEqual(N_NOTES, len(notes))
        self.assertEqual(notes, initial_notes())

    def test_the_same_seed_gives_the_same_mutations_and_a_different_seed_another(self):
        self.assertEqual(self.plan(7), self.plan(7))
        self.assertNotEqual(self.plan(7)[0], self.plan(8)[0])

    def test_every_round_changes_one_to_three_notes_and_the_source_never_runs_dry(self):
        history, files = self.plan(11, rounds=60)
        for round_ in history:
            self.assertIn(len(round_), (1, 2, 3))
            for kind, *_ in round_:
                self.assertIn(kind, {"change", "add", "delete", "rename"})
        self.assertGreaterEqual(len(files), 10)
        self.assertEqual({"change", "add", "delete", "rename"}, {kind for round_ in history for kind, *_ in round_})


class WorldCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.world = support.World(os.path.join(os.path.realpath(holder.name), "world"), notes=initial_notes())


class FoundProblemsTest(WorldCase):
    """The validity check of the soak must be able to fail: each invariant is broken on purpose."""

    def two_generations(self):
        self.world.library.refresh(self.world.config)
        self.world.write_note("d0/n000.md", "# changed\n")
        self.world.library.refresh(self.world.config)

    def problems(self, generation_before):
        return found_problems(self.world, generation_before, "x")[2]

    def test_a_state_of_generation_g_or_g_plus_one_is_fine(self):
        self.two_generations()
        self.assertEqual([], self.problems(2))
        self.assertEqual([], self.problems(1))

    def test_no_state_is_fine_only_before_the_first_write(self):
        self.assertEqual([], self.problems(0))
        self.assertEqual(1, len(self.problems(1)))

    def test_a_generation_that_went_back_or_jumped_ahead_is_reported(self):
        self.two_generations()
        self.assertEqual(1, len(self.problems(3)))
        self.assertEqual(1, len(self.problems(0)))

    def test_a_damaged_state_or_previous_generation_is_reported(self):
        self.two_generations()
        with open(self.world.prev_path, "wb") as handle:
            handle.write(support.DAMAGED_STATE)
        self.assertEqual(1, len(self.problems(2)))
        with open(self.world.state_path, "wb") as handle:
            handle.write(support.DAMAGED_STATE)
        self.assertEqual(2, len(self.problems(2)))


class RunKilledRefreshTest(WorldCase):
    def test_a_kill_at_zero_delay_always_kills_the_command_before_it_writes(self):
        died = run_killed_refresh(self.world, 0.0)
        self.assertEqual(-signal.SIGKILL, died.returncode, died.stderr)
        self.assertFalse(os.path.exists(self.world.state_path))

    def test_without_a_delay_the_command_is_not_killed(self):
        died = run_killed_refresh(self.world, None)
        self.assertEqual(0, died.returncode, died.stderr)
        self.assertTrue(os.path.exists(self.world.state_path))


class CompareWithReferenceTest(unittest.TestCase):
    def test_equal_pairs_match_and_a_difference_in_either_file_does_not(self):
        pair = (b"state", b"previous")
        self.assertEqual([True, True], compare_with_reference([pair, pair], [pair, pair]))
        self.assertEqual([True, False], compare_with_reference([pair, pair], [pair, (b"state", None)]))
        self.assertEqual([False, True], compare_with_reference([(b"other", b"previous"), pair], [pair, pair]))

    def test_a_missing_iteration_is_a_mismatch(self):
        self.assertEqual([False, False], compare_with_reference([(b"a", None)], [(b"a", None), (b"b", None)]))


class ApplyOperationsTest(WorldCase):
    def test_every_kind_reaches_the_disk_as_the_mutator_described_it(self):
        mutator, files = Mutator(random.Random(5)), initial_notes()
        for _ in range(30):
            apply_operations(self.world, mutator.next_round(files))
        on_disk = {}
        for directory, _subdirectories, names in os.walk(self.world.source):
            for name in names:
                path = os.path.join(directory, name)
                on_disk[os.path.relpath(path, self.world.source).replace(os.sep, "/")] = support.read_optional(path).decode("utf-8")
        self.assertEqual(files, on_disk)


if __name__ == "__main__":
    unittest.main()
