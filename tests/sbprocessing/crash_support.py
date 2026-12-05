"""Shared support of the P3.1 process-death evidence (TEST-ONLY, not shipped; synthetic temporary directories only).

It owns: the minimal child environment, the way the test-only runner is started and judged, a synthetic `World`
(source, config, state under one base directory), the starting situations of the crash matrix, the stash that puts a
world back byte for byte, and the verifier that applies the contract section 7 post-conditions after a process death.
Standard library only.

No thread ever starts a child while another thread holds a lock: a forked child shares the open file description of the
flock until it execs, which would make the lock look held. Everything here runs in one thread.
"""

import fcntl
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from typing import Optional, Tuple

from sb_processing.adapters.state_store import FileStateStore
from sb_processing.composition import build_processing
from sb_processing.domain.codec import decode_state
from sb_processing.domain.errors import ProcessingError
from security.tree_snapshot import exact_snapshot

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(TESTS_DIR)
SOURCE_DIR = os.path.join(REPO_ROOT, "src")
RUNNER_MODULE = "sbprocessing.state_runner"

CRASH_EXIT_CODE = 77
PAUSE_ENV, READY_ENV = "SB_RUNNER_PAUSE_AT", "SB_RUNNER_READY_FILE"
EXIT_OK, EXIT_USAGE, EXIT_CONFIG, EXIT_PROCESSING, EXIT_INTERNAL, EXIT_PAUSE_TIMEOUT = 0, 2, 3, 20, 70, 99
POINTS = (
    "after_lock",
    "before_prev_replace",
    "after_prev_replace",
    "after_state_temp_written",
    "after_commit_replace",
    "after_commit_dirsync",
)

FIRST_WRITE, WITH_PREVIOUS, WITHOUT_PREVIOUS = "first_write", "with_previous", "without_previous"
SITUATIONS = (FIRST_WRITE, WITH_PREVIOUS, WITHOUT_PREVIOUS)
REFRESH, REBUILD, RECOVER, MARK_DONE = "refresh", "rebuild", "recover", "mark_done"
COMMANDS = (REFRESH, REBUILD, RECOVER, MARK_DONE)
DAMAGED_STATE = b"{this is not a state\n"
TEMP_PREFIX, TEMP_SUFFIX = ".state-", ".tmp"

BASE_NOTES = {
    "a.md": "# alpha\n\nalpha note body\n",
    "sub/b.md": "# beta\n\nbeta note body\n",
    "c.md": "# gamma\n\ngamma note body\n",
}


# ---- child processes ---------------------------------------------------------------------------------------------

def minimal_environment(home, extra=None):
    """HOME, XDG_* and TMPDIR inside `home`; no inherited variable, no secret."""
    environment = {
        "HOME": home,
        "XDG_CONFIG_HOME": os.path.join(home, ".config"),
        "XDG_STATE_HOME": os.path.join(home, ".state"),
        "XDG_CACHE_HOME": os.path.join(home, ".cache"),
        "XDG_DATA_HOME": os.path.join(home, ".local", "share"),
        "TMPDIR": os.path.join(home, "tmp"),
        "PYTHONPATH": os.pathsep.join([SOURCE_DIR, TESTS_DIR]),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
    }
    environment.update(extra or {})
    return environment


def runner_argv(arguments, crash_at=None, exit_code=CRASH_EXIT_CODE, hold_lock_seconds=None, start_at=None):
    argv = [sys.executable, "-B", "-W", "error", "-m", RUNNER_MODULE]
    if crash_at is not None:
        argv += ["--crash-at", crash_at, "--exit-code", str(exit_code)]
    if hold_lock_seconds is not None:
        argv += ["--hold-lock-seconds", str(hold_lock_seconds)]
    if start_at is not None:
        argv += ["--start-at", repr(start_at)]
    return argv + list(arguments)


def command_arguments(world, command, *operands):
    """The runner words for one command of the world (`mark_done` is spelled `mark-done`)."""
    return [command.replace("_", "-"), "--config", world.config, *operands]


@dataclass(frozen=True)
class RunResult:
    returncode: int
    stdout: str
    stderr: str
    seconds: float

    @property
    def payload(self):
        return json.loads(self.stdout) if self.stdout.strip() else None

    @property
    def error_code(self):
        payload = self.payload
        return None if payload is None or payload.get("ok") else payload["error"]["code"]


def run_in_this_process(world, arguments):
    """The runner's own `main` in the calling (test) process, with no crash hook: the same JSON and exit codes without a child.

    The test process is a new process next to the one that died; the real wiring (production composition) does the work."""
    from sbprocessing import state_runner

    out, started = io.StringIO(), time.monotonic()
    code = state_runner.main(list(arguments), environ={}, stdout=out)
    return RunResult(code, out.getvalue(), "", time.monotonic() - started)


def start_runner(world, arguments, extra_env=None, **options):
    """Start the runner without waiting; the caller must `finish` it."""
    return subprocess.Popen(
        runner_argv(arguments, **options),
        env=minimal_environment(world.home, extra_env),
        cwd=world.home,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def finish(child, started, timeout=60):
    try:
        stdout, stderr = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        child.kill()
        child.communicate()
        raise
    return RunResult(child.returncode, stdout, stderr, time.monotonic() - started)


def run_runner(world, arguments, extra_env=None, timeout=60, **options):
    started = time.monotonic()
    return finish(start_runner(world, arguments, extra_env, **options), started, timeout)


# ---- a synthetic world --------------------------------------------------------------------------------------------

def read_optional(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return path


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class World:
    """base/source, base/state/second-brain (state dir), base/config/config.toml, base/home (HOME, XDG, TMPDIR)."""

    def __init__(self, base, notes=None):
        self.base = os.path.realpath(base)
        self.source = os.path.join(self.base, "source")
        self.state_root = os.path.join(self.base, "state")
        self.state = os.path.join(self.state_root, "second-brain")
        self.home = os.path.join(self.base, "home")
        self.config = os.path.join(self.base, "config", "config.toml")
        self.processing_dir = os.path.join(self.state, "processing")
        self.state_path = os.path.join(self.processing_dir, "state.json")
        self.prev_path = os.path.join(self.processing_dir, "state.prev.json")
        self.lock_path = os.path.join(self.processing_dir, "lock")
        self.quarantine_dir = os.path.join(self.processing_dir, "quarantine")
        os.makedirs(self.source)
        os.makedirs(os.path.join(self.home, "tmp"))
        write_text(self.config, f'schema_version = 1\n[source]\nroot = "{self.source}"\n[state]\ndir = "{self.state}"\n')
        for relative, text in (BASE_NOTES if notes is None else notes).items():
            self.write_note(relative, text)

    @property
    def library(self):
        return build_processing({})

    def note_path(self, relative):
        return os.path.join(self.source, *relative.split("/"))

    def write_note(self, relative, text):
        return write_text(self.note_path(relative), text)

    def note_sha256(self, relative):
        return sha256_hex(read_optional(self.note_path(relative)))

    def state_picture(self):
        """Exact picture (types, hashes, modes, mtimes, inodes) of everything below the state root, or None."""
        return exact_snapshot(self.state_root) if os.path.lexists(self.state_root) else None


@dataclass(frozen=True)
class Files:
    """What a lock-less reader finds in the processing directory (bytes, never decoded here)."""

    current: Optional[bytes]
    previous: Optional[bytes]
    temporaries: Tuple[str, ...]
    temporary_contents: Tuple[bytes, ...]
    quarantine: Tuple[bytes, ...]  # contents of the quarantine files, sorted


def _is_temp_name(name):
    return name.startswith(TEMP_PREFIX) and name.endswith(TEMP_SUFFIX)


def read_files(world):
    names = sorted(os.listdir(world.processing_dir)) if os.path.isdir(world.processing_dir) else []
    temporaries = tuple(name for name in names if _is_temp_name(name))
    quarantined = sorted(os.listdir(world.quarantine_dir)) if os.path.isdir(world.quarantine_dir) else []
    return Files(
        read_optional(world.state_path),
        read_optional(world.prev_path),
        temporaries,
        tuple(read_optional(os.path.join(world.processing_dir, name)) for name in temporaries),
        tuple(sorted(read_optional(os.path.join(world.quarantine_dir, name)) for name in quarantined)),
    )


def generation_of(data):
    """The generation of valid state bytes; None for absent or for bytes that do not decode (strict codec)."""
    if data is None:
        return None
    try:
        return decode_state(data).generation
    except ProcessingError:
        return None


def lock_is_free(world):
    """True when a non-blocking exclusive flock on the lock file succeeds right now (a missing lock file is free)."""
    try:
        descriptor = os.open(world.lock_path, os.O_RDWR)
    except FileNotFoundError:
        return True
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    finally:
        os.close(descriptor)
    return True


# ---- starting situations ------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Scenario:
    """One (situation, command): the runner words, the files before, and the files after an uninterrupted run."""

    situation: str
    command: str
    arguments: Tuple[str, ...]
    start: Files
    reference: Files
    reference_exit: int
    reference_error: Optional[str]
    damaged: Optional[bytes]


def prepare_start(world, situation, command):
    """Bring the world to the starting situation of `command`; returns the runner words of the command."""
    if situation != FIRST_WRITE:
        world.library.refresh(world.config)  # generation 1
        world.write_note("a.md", "# alpha changed\n\nalpha note body, second version\n")
        world.write_note("e.md", "# epsilon\n\nepsilon note body\n")
        world.library.refresh(world.config)  # generation 2, previous generation 1
        if situation == WITHOUT_PREVIOUS:
            world.library.rebuild(world.config)  # generation 1 again, no previous generation
    if command == REFRESH:
        world.write_note("sub/b.md", "# beta changed\n\nbeta note body, second version\n")
    if command == RECOVER and situation != FIRST_WRITE:
        with open(world.state_path, "wb") as handle:
            handle.write(DAMAGED_STATE)
    operands = (("a.md", world.note_sha256("a.md")) if command == MARK_DONE else ())
    return tuple(command_arguments(world, command, *operands))


class Stash:
    """A copy of a whole world, kept beside it, that puts it back at the SAME path (root_id depends on the path)."""

    def __init__(self, world_base, stash_base):
        self._world_base, self._stash_base = world_base, stash_base
        shutil.copytree(world_base, stash_base, symlinks=True)

    def restore(self):
        shutil.rmtree(self._world_base)
        shutil.copytree(self._stash_base, self._world_base, symlinks=True)


class Lab:
    """One scenario ready to crash: a world in the starting situation, its stash and the uninterrupted reference."""

    def __init__(self, case, situation, command):
        holder = tempfile.TemporaryDirectory()
        case.addCleanup(holder.cleanup)
        self.holder = os.path.realpath(holder.name)
        self.world = World(os.path.join(self.holder, "world"))
        arguments = prepare_start(self.world, situation, command)
        start = read_files(self.world)
        self._stash = Stash(self.world.base, os.path.join(self.holder, "stash"))
        run = run_runner(self.world, arguments)
        self.scenario = Scenario(
            situation, command, arguments, start, read_files(self.world), run.returncode, run.error_code,
            DAMAGED_STATE if command == RECOVER and situation != FIRST_WRITE else None,
        )
        self.reset()

    def reset(self):
        self._stash.restore()

    def holder_path(self, name):
        return os.path.join(self.holder, name)


# ---- the post-conditions of a process death -----------------------------------------------------------------------

@dataclass(frozen=True)
class Cell:
    """What must be on disk after the command died at one point.

    `current` / `previous`: "S" the bytes from before the command, "R" the bytes after an uninterrupted run,
    "A" absent. `temporaries`: number of orphan `.state-*.tmp` files (each holds the bytes of "R" for the current
    state). `quarantined`: "C" / "P" = the starting current / previous bytes were moved to quarantine.
    A cell with `reachable` False says why the point cannot be reached; the command then completes with `completed_exit`.
    """

    reachable: bool
    current: str = "S"
    previous: str = "S"
    temporaries: int = 0
    quarantined: str = ""
    reason: str = ""
    completed_exit: int = EXIT_OK
    completed_error: Optional[str] = None


def _resolve(token, start, reference):
    return {"S": start, "R": reference, "A": None}[token]


def expected_files(scenario, cell):
    """(current, previous, temporary contents, quarantine contents) the cell demands."""
    start, reference = scenario.start, scenario.reference
    if not cell.reachable:
        return reference.current, reference.previous, (), reference.quarantine
    added = [data for data in ({"C": start.current, "P": start.previous}[letter] for letter in cell.quarantined) if data is not None]
    return (
        _resolve(cell.current, start.current, reference.current),
        _resolve(cell.previous, start.previous, reference.previous),
        (reference.current,) * cell.temporaries,
        tuple(sorted(start.quarantine + tuple(added))),
    )


def expected_show(files):
    """(exit code, error code, summary) `show` must give for lock-less files (contract sections 6 and 8)."""
    if files.current is None:
        if files.previous is None:
            return EXIT_OK, None, {"present": False, "generation": 0}
        return EXIT_PROCESSING, "STATE_CORRUPT", None
    generation = generation_of(files.current)
    if generation is None:
        return EXIT_PROCESSING, "STATE_CORRUPT", None
    return EXIT_OK, None, {"present": True, "generation": generation, "root_matches": True,
                           "previous_present": files.previous is not None}


class Verifier:
    """The contract section 7 post-conditions (D1 a-f), applied with a `unittest.TestCase`'s assertions."""

    def __init__(self, case, lab, in_new_children=False):
        """After the death, `show`, `recover` and the command again run in this (the test) process, a new process next to the
        dead one, unless `in_new_children`: then each one is a child process of its own (about 0.3 s of start-up each)."""
        self.case, self.lab, self.world, self.scenario = case, lab, lab.world, lab.scenario
        self.in_new_children = in_new_children
        self._found_at_death = None

    def _run(self, arguments):
        return (run_runner if self.in_new_children else run_in_this_process)(self.world, arguments)

    def check_death(self, cell, died, label):
        """`died`: the RunResult of the crashed (or completed, for an unreachable cell) command, or None after SIGKILL."""
        case, scenario = self.case, self.scenario
        if cell.reachable:
            if died is not None:
                case.assertEqual((CRASH_EXIT_CODE, ""), (died.returncode, died.stdout), f"{label}: the point must be reached")
        else:
            case.assertEqual(cell.completed_exit, died.returncode, f"{label}: unreachable ({cell.reason}), so the command completes")
            case.assertEqual(cell.completed_error, died.error_code, label)
        files = read_files(self.world)
        current, previous, temporaries, quarantine = expected_files(scenario, cell)
        case.assertEqual(current, files.current, f"{label}: state.json")
        case.assertEqual(previous, files.previous, f"{label}: state.prev.json")
        case.assertEqual(temporaries, files.temporary_contents, f"{label}: orphan temporary files")
        case.assertEqual(quarantine, files.quarantine, f"{label}: quarantine")
        self._check_generations(files, label)
        case.assertTrue(lock_is_free(self.world), f"{label}: the lock must be free")
        self._check_lockless_reads(files, label)
        self._found_at_death = files
        return files

    def _check_generations(self, files, label):
        """(b) and (c): state.json is absent, damaged-as-before, or exactly generation g or g+1; previous valid or absent."""
        case, scenario = self.case, self.scenario
        start, reference = generation_of(scenario.start.current), generation_of(scenario.reference.current)
        if scenario.command in (REFRESH, MARK_DONE) and start is not None:
            case.assertEqual(start + 1, reference, f"{label}: the reference is generation g+1")
        current = generation_of(files.current)
        if files.current is not None and files.current != scenario.damaged:
            case.assertIn(current, {start, reference} - {None}, f"{label}: state.json is generation g or g+1, valid")
        if files.previous is not None:
            case.assertIsNotNone(generation_of(files.previous), f"{label}: state.prev.json is valid")

    def _check_lockless_reads(self, files, label):
        """(a): the in-process lock-less store reads, and `show` in a new process, work and change nothing."""
        case, world = self.case, self.world
        store = FileStateStore(world.state, (world.source,))
        case.assertEqual((files.current, files.previous), (store.read_current(), store.read_previous()), label)
        picture = world.state_picture()
        exit_code, error_code, summary = expected_show(files)
        shown = self._run(command_arguments(world, "show"))
        case.assertEqual((exit_code, error_code), (shown.returncode, shown.error_code), f"{label}: show {shown.stdout}")
        if summary is not None:
            case.assertEqual(summary, {key: shown.payload["result"][key] for key in summary}, label)
        case.assertEqual(picture, world.state_picture(), f"{label}: show creates and changes nothing")

    def check_recovery_and_convergence(self, label):
        """(d), (e), (f): recover leaves no temporary file and a free lock; the command again ends in the reference."""
        case, world, scenario = self.case, self.world, self.scenario
        recovered = self._run(command_arguments(world, "recover"))
        case.assertEqual((EXIT_OK, None), (recovered.returncode, recovered.error_code), f"{label}: recover {recovered.stdout}")
        after = read_files(world)
        case.assertEqual((), after.temporaries, f"{label}: recover removes every temporary file")
        died = self._found_at_death
        if died is not None and generation_of(died.current) is not None:
            case.assertEqual(died.current, after.current, f"{label}: recover never changes a valid state.json (contract section 8)")
        case.assertTrue(lock_is_free(world), label)
        settled = scenario.start.current != scenario.reference.current and after.current == scenario.reference.current
        already_done = scenario.command == MARK_DONE and settled
        again = self._run(scenario.arguments)
        expected_exit, expected_error = (EXIT_PROCESSING, "NOT_PENDING") if already_done else (scenario.reference_exit, scenario.reference_error)
        case.assertEqual((expected_exit, expected_error), (again.returncode, again.error_code), f"{label}: again {again.stdout}")
        final = read_files(world)
        case.assertEqual(scenario.reference.current, final.current, f"{label}: converges to the uninterrupted state.json bytes")
        case.assertEqual(scenario.reference.previous, final.previous, f"{label}: and the same previous generation")
        case.assertEqual((), final.temporaries, label)
        case.assertTrue(lock_is_free(world), label)
        if scenario.damaged is not None:
            case.assertIn(scenario.damaged, final.quarantine, f"{label}: the damaged state.json is quarantined, never deleted")
        return final
