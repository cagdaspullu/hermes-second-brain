"""The crash matrix (B1): one cell = one operation crashed at one named point, then recovered. Standard library only.

Each cell is run from the same stashed workspace: an uninterrupted reference run gives the "new" state, the state before the
operation is the "previous" one; after the crash `recover` must end in exactly one of the two (I1) and leave no debris (I3).
"""

import fcntl
import os
from dataclasses import dataclass

from sb_installer.domain.crash_points import CRASH_POINTS

from lifecycle.installer_fakes import CrashAt, RecordingPlan, SimulatedCrash, Workspace
from lifecycle.recovery_support import Harness, Stash, sentinel_view, view_of

TEMP_MARKERS = (".tmp.", ".journal.json.tmp", ".backup.json.tmp")

# R9: the crash points each operation passes through
POINTS = {
    "first_install": CRASH_POINTS,
    "upgrade": CRASH_POINTS,
    "rollback": ("after_lock", "after_journal", "after_backup", "after_skill", "after_bin", "after_current", "after_manifest", "after_cleanup"),
    "uninstall": ("after_lock", "after_journal", "after_backup", "after_manifest", "after_cleanup"),
}
SUCCESS = {"first_install": "installed", "upgrade": "upgraded", "rollback": "rolled_back", "uninstall": "uninstalled"}
ALREADY_DONE = {"first_install": ("unchanged", 0), "upgrade": ("unchanged", 0), "rollback": ("refused", 3), "uninstall": ("unchanged", 0)}


@dataclass(frozen=True)
class Cell:
    operation: str
    point: str
    state: str            # "previous" or "new": what recover left
    crash_status: int     # exit code of `status` between the crash and recover
    recover_result: str
    recover_exit: int
    rerun_result: str     # result of the plain re-run of the original command from the crashed state (auto-recover)
    rerun_exit: int


def prepare(operation, ws, harness):
    """Bring the workspace to the state before the operation; returns the callable that runs it."""
    def request(version, skill=True):
        wheel, sha = ws.wheel(version)
        return ws.install_request(wheel, sha, skill=skill)

    def second_skill():
        data = b"second skill body\n"
        with open(ws.skill_source, "wb") as stream:
            stream.write(data)
        ws.skill_bytes = data

    if operation == "first_install":
        first = request("0.1.0")
        return lambda h: h.install(first)
    harness.install(request("0.1.0"))
    if operation == "upgrade":
        second_skill()
        second = request("0.1.1")
        return lambda h: h.install(second)
    second_skill()
    harness.install(request("0.1.1"))
    return (lambda h: h.rollback()) if operation == "rollback" else (lambda h: h.uninstall())


def run_cell(testcase, operation, point):
    ws = Workspace(testcase)
    run = prepare(operation, ws, Harness(ws))
    stash = Stash(testcase, ws)
    previous = view_of(ws)
    reference = RecordingPlan()
    outcome = run(Harness(ws, faults=reference))
    testcase.assertEqual(outcome.result, SUCCESS[operation], outcome.error)
    new = view_of(ws)
    testcase.assertEqual(tuple(p for p in reference.reached), tuple(POINTS[operation]), "the points the operation passes through (R9)")
    testcase.assertNotEqual(previous, new)

    stash.restore()
    sentinels = sentinel_view(ws)
    with testcase.assertRaises(SimulatedCrash):
        run(Harness(ws, faults=CrashAt(point)))
    crash_status = Harness(ws).status().exit_code
    recovered = Harness(ws).recover()
    testcase.assertEqual((recovered.exit_code, recovered.error), (0, None), recovered)
    state = _state(testcase, view_of(ws), previous, new, operation, point)
    _assert_clean_after_recover(testcase, ws, sentinels)

    stash.restore()
    with testcase.assertRaises(SimulatedCrash):
        run(Harness(ws, faults=CrashAt(point)))
    rerun = run(Harness(ws))
    return Cell(operation, point, state, crash_status, recovered.result, recovered.exit_code, rerun.result, rerun.exit_code), (previous, new, ws, rerun, stash)


def _state(testcase, view, previous, new, operation, point):
    if view == previous:
        return "previous"
    if view == new:
        return "new"
    testcase.fail(f"{operation} crashed at {point}: after recover the tree is neither the whole previous nor the whole new state\n"
                  f"only in result: {sorted(set(view) - set(previous) - set(new))}\nmissing: {sorted((set(previous) | set(new)) - set(view))}")


def _assert_clean_after_recover(testcase, ws, sentinels):
    harness = Harness(ws)
    testcase.assertIn(harness.status().exit_code, (0,), "I1: status is clean")
    testcase.assertEqual(sentinel_view(ws), sentinels, "I2: user data untouched (bytes, mode, mtime)")
    testcase.assertFalse(os.path.lexists(os.path.join(ws.root, "journal.json")), "I3: no journal")
    for dirpath, dirnames, filenames in os.walk(ws.top):
        for name in dirnames + filenames:
            testcase.assertFalse(any(marker in name for marker in TEMP_MARKERS), f"I3: temp file left: {os.path.join(dirpath, name)}")
    _assert_lock_is_free(testcase, ws)
    before = ws.snapshot()
    again = harness.recover()
    testcase.assertEqual((again.result, again.exit_code, again.actions), ("unchanged", 0, ()), "I4: a second recover is a no-op")
    testcase.assertEqual(ws.snapshot(), before, "I4: and changes nothing, not even a time")
    testcase.assertEqual(harness.fs.mutations(), [])


def _assert_lock_is_free(testcase, ws):
    path = os.path.join(ws.root, "lock")
    if not os.path.exists(path):
        return
    fd = os.open(path, os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        testcase.fail("I3: the lock is still held")
    finally:
        os.close(fd)
