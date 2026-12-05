"""Doubles and scenarios for the R-PRELOCK tests (install/upgrade: what is decided before the lock is only advisory).

No thread, no timing: the "winner" of a race acts at defined points. The clock is read between the settle step and the
preflight of every attempt, the fake filesystem sees the root's mkdir, and the lock probe is where the loser learns
whether the winner is still running (a probe answer may also change the tree, as the winner would meanwhile).
"""

import errno
import os
import shutil
from unittest import mock

from sb_installer.domain.layout import Layout
from sb_installer.domain.wheel import make_version_id
from sb_installer.usecases import install as install_module
from sb_installer.usecases.install import InstallUseCase
from sb_installer.usecases.recovery import Recovery

from lifecycle.installer_fakes import FakeClock, FakeHost, FakeLock, FakeRunner, Harness, RecordingFileSystem, RecordingPlan, RELAXED, Workspace

LOCK_BUSY_MESSAGE = "another installer holds the lock; try again when it has finished"


class CountingClock(FakeClock):
    """One utc_stamp call per pre-lock attempt (the transaction id is made after the settle step)."""

    def __init__(self):
        self.attempts = 0
        self.on_attempt = None

    def utc_stamp(self):
        self.attempts += 1
        if self.on_attempt is not None:
            self.on_attempt(self.attempts)
        return super().utc_stamp()


class ScriptedLock(FakeLock):
    """The real flock for acquire; a scripted read-only probe. Answers: (held, effect or None), consumed in order."""

    def __init__(self, answers):
        super().__init__()
        self.answers = list(answers)
        self.probes = []
        self.seen_at_probe = []
        self.observe = lambda: None

    def is_held(self, path):
        self.probes.append(path)
        self.seen_at_probe.append(self.observe())
        held, effect = self.answers.pop(0)  # an unexpected extra probe fails loudly (the use case reports it as io_error)
        if effect is not None:
            effect()
        return held


class MkdirRaceFileSystem(RecordingFileSystem):
    """The mkdir of the install root is lost to a winner on the attempts in `hits`: the winner's directory appears, then EEXIST."""

    def __init__(self, root, clock, hits, strike):
        super().__init__()
        self.root, self.clock, self.hits, self.strike = root, clock, hits, strike

    def make_dir(self, path, mode):
        if path == self.root and self.clock.attempts in self.hits:
            self.strike()
            raise FileExistsError(errno.EEXIST, "File exists", path)
        return RecordingFileSystem.__getattr__(self, "make_dir")(path, mode)


class JournalVanishFileSystem(RecordingFileSystem):
    """Reading journal.json fails once because the winner has just removed it (`vanishes`), or fails every time (it is unreadable)."""

    def __init__(self, journal):
        super().__init__()
        self.journal, self.vanishes, self.reads = journal, True, 0

    def read_limited(self, path, limit, **kwargs):
        if path == self.journal and (self.reads == 0 or not self.vanishes):
            self.reads += 1
            if self.vanishes and os.path.lexists(path):
                os.unlink(path)
            raise FileNotFoundError(errno.ENOENT, "No such file or directory", path)
        return RecordingFileSystem.__getattr__(self, "read_limited")(path, limit, **kwargs)


def lock_path(root):
    return Layout(root).lock


class RaceScenario:
    """What the loser sees in an attempt (`strike`), and the ways the interference ends (`vanish`, `finish`)."""

    code = None  # the error of an attempt that is hit
    exit_code = 3

    def __init__(self, ws, wheel, sha):
        self.ws, self.wheel, self.sha = ws, wheel, sha
        self.root = ws.root
        self.version_id = make_version_id("0.1.0", sha)
        self.clock = CountingClock()
        self.settles = 0  # one settle step per pre-lock attempt of a non-dry run
        self.lock = None
        self.fs = RecordingFileSystem()
        self.runner = FakeRunner()

    def request(self, **kwargs):
        return self.ws.install_request(self.wheel, self.sha, **kwargs)

    def arm(self, hits):
        """Make the winner interfere on the attempts in `hits` (1-based)."""
        self.clock.on_attempt = lambda n: self.strike() if n in hits else None

    def usecase(self, answers, lock=None):
        effects = {"held": (True, None), "free": (False, None), "vanish": (False, self.vanish), "finish": (False, self.finish)}
        self.lock = lock if lock is not None else ScriptedLock([effects[name] for name in answers])
        if hasattr(self.lock, "observe"):
            self.lock.observe = lambda: self.ws.snapshot(self.ws.top)
        scenario = self

        class CountingRecovery(Recovery):
            def settle(self, locations):
                scenario.settles += 1
                return super().settle(locations)

        with mock.patch.object(install_module, "Recovery", CountingRecovery):
            return InstallUseCase(self.fs, self.runner, self.lock, FakeHost(), self.clock, self.ws.random, RecordingPlan(), RELAXED)

    def finish(self):
        """The winner completes its installation (and the interference is gone with it)."""
        self.vanish()
        report = Harness(self.ws).install(self.request())
        assert report.result == "installed", report.error

    def make_root(self):
        os.makedirs(self.root, mode=0o700, exist_ok=True)

    def strike(self):
        raise NotImplementedError

    def vanish(self):
        raise NotImplementedError


class RootMkdirLost(RaceScenario):
    """(A) the winner created the install root between the loser's preflight and its mkdir."""

    code = "state_changed"
    dry_run_outcome = (0, None)  # (exit code, error code) of a dry run in the same situation: unchanged behaviour

    def arm(self, hits):
        self.fs = MkdirRaceFileSystem(self.root, self.clock, hits, self.strike)

    def strike(self):
        self.make_root()

    def vanish(self):
        shutil.rmtree(self.root, ignore_errors=True)


class OrphanVersionDir(RaceScenario):
    """(B) the winner built versions/<id> before it wrote the manifest."""

    code = "orphan_version_dir"
    dry_run_outcome = (3, "orphan_version_dir")  # (exit code, error code) of a dry run in the same situation: unchanged behaviour

    def strike(self):
        self.make_root()
        os.makedirs(os.path.join(Layout(self.root).versions, self.version_id), mode=0o755, exist_ok=True)

    def vanish(self):
        shutil.rmtree(self.root, ignore_errors=True)


class BinTargetForeign(RaceScenario):
    """(C) the winner linked the bin before the loser's preflight looked at it."""

    code = "bin_target_foreign"
    dry_run_outcome = (3, "bin_target_foreign")  # (exit code, error code) of a dry run in the same situation: unchanged behaviour

    def bin_path(self):
        return os.path.join(self.ws.bin_dir, "second-brain")

    def strike(self):
        if not os.path.lexists(self.bin_path()):
            os.symlink(os.path.join(self.ws.top, "nowhere"), self.bin_path())

    def vanish(self):
        if os.path.lexists(self.bin_path()):
            os.unlink(self.bin_path())
        shutil.rmtree(self.root, ignore_errors=True)


class JournalPresent(RaceScenario):
    """(D) the winner's journal.json exists while it works."""

    code = "journal_present"
    dry_run_outcome = (5, "journal_present")  # (exit code, error code) of a dry run in the same situation: unchanged behaviour
    exit_code = 5

    def strike(self):
        self.make_root()
        with open(Layout(self.root).journal, "wb") as stream:
            stream.write(b"{}")

    def vanish(self):
        if os.path.lexists(Layout(self.root).journal):
            os.unlink(Layout(self.root).journal)


class JournalVanishedWhileRead(RaceScenario):
    """(E) the winner removed journal.json after the loser's lstat and before its read: journal_invalid at the settle step."""

    code = "journal_invalid"
    exit_code = 5

    def arm(self, hits):
        self.make_root()
        with open(Layout(self.root).journal, "wb") as stream:
            stream.write(b"{}")
        self.fs = JournalVanishFileSystem(Layout(self.root).journal)


SCENARIOS = (RootMkdirLost, OrphanVersionDir, BinTargetForeign, JournalPresent)


def new_workspace(testcase):
    ws = Workspace(testcase)
    wheel, sha = ws.wheel("0.1.0")
    return ws, wheel, sha
