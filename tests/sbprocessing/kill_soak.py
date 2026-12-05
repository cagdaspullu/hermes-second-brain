"""Kill soak of the P3.1 pending state: real SIGKILLs at random moments of `refresh`, for the host. TEST-ONLY, not shipped.

    PYTHONPATH=<repo>/src:<repo>/tests python3 -B -m sbprocessing.kill_soak --iterations N --seed S --out DIR

It builds a synthetic source of 40 notes, a config and a state directory below DIR, then repeats N times: mutate one to
three notes (change / add / delete / rename, all drawn from the seed), start `refresh` in a child process and SIGKILL it
after a seeded delay of 0..150 ms (one iteration in five is not killed), then check the state a reader finds right after
the death (absent only before the first write, otherwise valid; previous generation valid or absent; generation never
going back), run `recover`, check again (no temporary file, lock free, generation monotonic) and finish with an
un-killed `refresh`. Afterwards the same mutations are replayed without any kill on the same paths (the state's root_id
depends on the path) and every iteration's `state.json` and `state.prev.json` must be byte-identical to the soaked ones.

The delay is counted from a common start time that the child waits for (`--start-at`), so it falls inside the command and
not inside the interpreter's start-up. One JSON summary goes to stdout and to DIR/soak.json; exit 0 only if everything held
(1 otherwise, 2 for a usage error). Nothing outside DIR is read or written; no network.

This is PROCESS-DEATH evidence on one platform. Power loss, other platforms and Python versions other than the one that
ran it are NOT RUN by it.
"""

import argparse
import json
import os
import platform
import random
import shutil
import signal
import sys
import time

from sbprocessing import crash_support as support

N_NOTES = 40
MIN_NOTES = 10
KILL_WINDOW_SECONDS = 0.150
NOT_KILLED_ONE_IN = 5
EARLY_BIAS = 3
START_LEAD_SECONDS = 0.6
KINDS = ("change", "add", "delete", "rename")
ACTIONS = ("none", "absent", "restored_from_previous", "rebuilt_empty")
SUMMARY_KEYS = (
    "iterations", "killed", "completed_before_kill", "states_found_valid", "recoveries_by_action", "final_equals_reference",
    "python", "platform", "ok",
)
EXIT_HELD, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


# ---- the synthetic source and its mutations ---------------------------------------------------------------------------

def initial_notes():
    """{relative path: text} of the 40 notes of version 0; the same on every run."""
    return {f"d{index % 4}/n{index:03d}.md": f"# note {index}\n\nversion 0\n" + f"filler line {index}\n" * (1 + index % 5) for index in range(N_NOTES)}


class Mutator:
    """Draws rounds of one to three note mutations from `rng` and applies them to a {path: text} dict (never to a disk)."""

    def __init__(self, rng):
        self._rng = rng
        self._counter = 0

    def next_round(self, files):
        operations = []
        for _ in range(self._rng.randint(1, 3)):
            kind = self._rng.choice(KINDS)
            if kind == "delete" and len(files) <= MIN_NOTES:
                kind = "change"
            self._counter += 1
            operations.append(getattr(self, f"_{kind}")(files))
        return operations

    def _text(self, path):
        return f"# {path}\n\nversion {self._counter}\n"

    def _pick(self, files):
        return self._rng.choice(sorted(files))

    def _change(self, files):
        path = self._pick(files)
        files[path] = self._text(path)
        return ("change", path, files[path])

    def _add(self, files):
        path = f"d{self._counter % 4}/added-{self._counter:04d}.md"
        files[path] = self._text(path)
        return ("add", path, files[path])

    def _delete(self, files):
        path = self._pick(files)
        del files[path]
        return ("delete", path)

    def _rename(self, files):
        path = self._pick(files)
        new = f"d{self._counter % 4}/renamed-{self._counter:04d}.md"
        files[new] = files.pop(path)
        return ("rename", path, new)


def apply_operations(world, operations):
    for kind, path, *rest in operations:
        if kind in ("change", "add"):
            world.write_note(path, rest[0])
        elif kind == "delete":
            os.unlink(world.note_path(path))
        else:
            target = world.note_path(rest[0])
            os.makedirs(os.path.dirname(target), exist_ok=True)
            os.rename(world.note_path(path), target)


# ---- one soak ----------------------------------------------------------------------------------------------------------

def _kill_plan(rng):
    """The delay in seconds, or None for an iteration that is not killed. Both draws are always made, so the plan of one
    iteration never depends on another. The delay is in [0, 150 ms] and biased early (fraction cubed): the command itself
    takes a few tens of milliseconds, so a uniform delay would almost never land inside it."""
    skipped, fraction = rng.randrange(NOT_KILLED_ONE_IN) == 0, rng.random()
    return None if skipped else KILL_WINDOW_SECONDS * fraction ** EARLY_BIAS


def run_killed_refresh(world, delay):
    """Start `refresh`, SIGKILL it `delay` seconds after the common start time (never when delay is None); the RunResult."""
    start_at = time.time() + START_LEAD_SECONDS
    started = time.monotonic()
    child = support.start_runner(world, support.command_arguments(world, "refresh"), start_at=start_at)
    if delay is not None:
        time.sleep(max(0.0, start_at + delay - time.time()))
        if child.poll() is None:
            child.send_signal(signal.SIGKILL)
    return support.finish(child, started)


def found_problems(world, generation_before, label):
    """(files, generation, problems): what a lock-less reader finds now; absent state.json only before the first write,
    otherwise generation_before or generation_before + 1, valid, and a previous generation that is valid or absent."""
    files = support.read_files(world)
    problems = []
    generation = support.generation_of(files.current)
    if files.current is None and generation_before > 0:
        problems.append(f"{label}: state.json is missing although generation {generation_before} existed")
    if files.current is not None and generation is None:
        problems.append(f"{label}: state.json does not decode")
    if generation is not None and not generation_before <= generation <= generation_before + 1:
        problems.append(f"{label}: generation {generation} is not {generation_before} or {generation_before + 1}")
    if files.previous is not None and support.generation_of(files.previous) is None:
        problems.append(f"{label}: state.prev.json does not decode")
    return files, (generation or 0), problems


class Soak:
    def __init__(self, iterations, seed, out):
        self.iterations, self.seed, self.out = iterations, seed, out
        self.world = support.World(os.path.join(out, "world"), notes=initial_notes())
        self.problems = []
        self.killed = self.completed = self.found_valid = 0
        self.actions = {}
        self.log = []

    def _mutation_stream(self):
        return Mutator(random.Random(f"{self.seed}:mutations")), initial_notes()

    def run(self):
        mutator, files = self._mutation_stream()
        kills, generation = random.Random(f"{self.seed}:kills"), 0
        digests = []
        for index in range(self.iterations):
            apply_operations(self.world, mutator.next_round(files))
            generation = self._iterate(index, _kill_plan(kills), generation)
            digests.append(self._digest())
        return digests

    def _iterate(self, index, delay, generation_before):
        label = f"iteration {index}"
        died = run_killed_refresh(self.world, delay)
        if died.returncode == -signal.SIGKILL:
            self.killed += 1
        elif died.returncode == support.EXIT_OK:
            self.completed += 1
        else:
            self.problems.append(f"{label}: refresh ended with {died.returncode}: {died.stdout.strip()} {died.stderr.strip()}")
        _, _, found = found_problems(self.world, generation_before, label)
        self.found_valid += not found
        self.problems += found
        recovered = support.run_runner(self.world, support.command_arguments(self.world, "recover"))
        if recovered.returncode != support.EXIT_OK:
            self.problems.append(f"{label}: recover ended with {recovered.returncode}: {recovered.stdout.strip()}")
            return generation_before
        action = recovered.payload["result"]["action"]
        self.actions[action] = self.actions.get(action, 0) + 1
        files, generation, after = found_problems(self.world, generation_before, f"{label} after recover")
        self.problems += after
        if files.temporaries:
            self.problems.append(f"{label}: temporary files remain after recover")
        if not support.lock_is_free(self.world):
            self.problems.append(f"{label}: the lock is not free")
        final = support.run_runner(self.world, support.command_arguments(self.world, "refresh"))
        if final.returncode != support.EXIT_OK:
            self.problems.append(f"{label}: the final refresh ended with {final.returncode}: {final.stdout.strip()}")
        self.log.append({"iteration": index, "returncode": died.returncode, "delay": delay, "action": action})
        return support.generation_of(support.read_files(self.world).current) or generation

    def _digest(self):
        files = support.read_files(self.world)
        return files.current, files.previous

    def replay_without_kills(self):
        """The same mutations on the same paths, never killed: the states each iteration must end in."""
        shutil.move(self.world.state_root, os.path.join(self.out, "state-after-soak"))
        shutil.rmtree(self.world.source)
        os.makedirs(self.world.source)
        for path, text in initial_notes().items():
            self.world.write_note(path, text)
        mutator, files = self._mutation_stream()
        digests = []
        for _ in range(self.iterations):
            apply_operations(self.world, mutator.next_round(files))
            run = support.run_runner(self.world, support.command_arguments(self.world, "refresh"))
            if run.returncode != support.EXIT_OK:
                self.problems.append(f"reference refresh ended with {run.returncode}: {run.stdout.strip()}")
            digests.append(self._digest())
        return digests


def compare_with_reference(soaked, reference):
    """One bool per iteration: the (state.json, state.prev.json) bytes are the same in the soaked and the un-killed run."""
    if len(soaked) != len(reference):
        return [False] * max(len(soaked), len(reference))
    return [first == second for first, second in zip(soaked, reference)]


def run_soak(iterations, seed, out):
    """Run the soak below `out`; returns (summary, details)."""
    soak = Soak(iterations, seed, out)
    soaked = soak.run()
    reference = soak.replay_without_kills()
    matches = compare_with_reference(soaked, reference)
    soak.problems += [f"iteration {index}: the soaked state differs from the un-killed reference" for index, same in enumerate(matches) if not same]
    summary = {
        "iterations": iterations,
        "killed": soak.killed,
        "completed_before_kill": soak.completed,
        "states_found_valid": soak.found_valid,
        "recoveries_by_action": dict(sorted(soak.actions.items())),
        "final_equals_reference": bool(matches) and matches[-1],
        "python": platform.python_version(),
        "platform": platform.platform(),
        "ok": not soak.problems and all(matches) and soak.found_valid == iterations and soak.killed + soak.completed == iterations,
    }
    return summary, {"seed": seed, "problems": soak.problems, "iterations_equal_reference": sum(matches), "log": soak.log}


# ---- command line ------------------------------------------------------------------------------------------------------

def _positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def parse_arguments(argv):
    parser = argparse.ArgumentParser(prog="kill_soak", allow_abbrev=False, description="Kill soak of the P3.1 pending state (test-only).")
    parser.add_argument("--iterations", type=_positive, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", required=True)
    options = parser.parse_args(argv)
    out = os.path.abspath(options.out)
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        parser.error("--out must not exist or must be an empty directory")
    options.out = out
    return options


def main(argv=None):
    options = parse_arguments(sys.argv[1:] if argv is None else argv)
    os.makedirs(options.out, exist_ok=True)
    summary, details = run_soak(options.iterations, options.seed, options.out)
    with open(os.path.join(options.out, "soak.json"), "w", encoding="utf-8") as handle:
        json.dump({**summary, "details": details}, handle, sort_keys=True, indent=2)
        handle.write("\n")
    sys.stdout.write(json.dumps(summary, sort_keys=True) + "\n")
    sys.stdout.flush()
    return EXIT_HELD if summary["ok"] else EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
