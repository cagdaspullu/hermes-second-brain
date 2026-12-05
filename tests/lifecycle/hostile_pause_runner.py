"""TEST-ONLY child for the concurrency tests: the installer CLI over the real filesystem and the real flock, a fake venv builder.

Usage: PYTHONPATH=<repo>/tests python3 -m lifecycle.hostile_pause_runner [--pause-at POINT --ready FILE --release FILE --wait SECONDS] <installer argv>

At the named crash point the process writes FILE (ready), then waits for the release file for at most --wait seconds (default 30);
past that it ends itself with status 99, so no test can leave a stuck child behind. It holds the installer lock the whole time,
because the point is reached inside the locked transaction. Not part of the installer; not shipped.
"""

import os
import sys
import time

from lifecycle.installer_fakes import FakeRunner, RELAXED
from sb_installer.adapters.filesystem import RealFileSystem
from sb_installer.adapters.lock import FlockLock
from sb_installer.adapters.system import SystemClock, SystemHost, SystemRandom
from sb_installer.cli import main
from sb_installer.composition import Composition
from sb_installer.ports import FaultPlan

TIMED_OUT = 99


class PauseAt(FaultPlan):
    def __init__(self, point, ready, release, wait):
        self._point, self._ready, self._release, self._wait = point, ready, release, wait

    def reach(self, point):
        super().reach(point)
        if point != self._point:
            return
        with open(self._ready, "w", encoding="utf-8") as stream:
            stream.write(point)
        deadline = time.monotonic() + self._wait
        while not os.path.exists(self._release):
            if time.monotonic() > deadline:
                os._exit(TIMED_OUT)
            time.sleep(0.02)


def split(argv):
    """(pause options dict, installer argv)."""
    options = {"point": None, "ready": None, "release": None, "wait": 30.0}
    names = {"--pause-at": "point", "--ready": "ready", "--release": "release", "--wait": "wait"}
    index = 0
    while index + 1 < len(argv) and argv[index] in names:
        key = names[argv[index]]
        options[key] = float(argv[index + 1]) if key == "wait" else argv[index + 1]
        index += 2
    return options, argv[index:]


def composition(options):
    faults = FaultPlan() if options["point"] is None else PauseAt(options["point"], options["ready"], options["release"], options["wait"])
    environ = dict(os.environ)
    return Composition(fs=RealFileSystem(), runner=FakeRunner(), lock=FlockLock(), host=SystemHost(), clock=SystemClock(), random=SystemRandom(),
                       faults=faults, policy=RELAXED, environ=environ, home=environ["HOME"])


if __name__ == "__main__":
    pause, rest = split(sys.argv[1:])
    sys.exit(main(rest, composition=composition(pause)))
