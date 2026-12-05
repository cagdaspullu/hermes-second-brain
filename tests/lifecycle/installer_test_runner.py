"""TEST-ONLY entry point: the installer CLI with the relaxed environment policy of the 3.11 sandbox.

Usage (tests only): PYTHONPATH=<repo>/tests python3 -m lifecycle.installer_test_runner [--crash-at POINT --exit-code N] <installer argv>

It builds a composition with min Python 3.11 and the pip adapter's test-only ignore_requires_python=True, then calls
the shipped `sb_installer.cli.main`. The optional LEADING arguments `--crash-at POINT --exit-code N` are consumed here, never by
the installer: they install a FaultPlan that calls `os._exit(N)` when the named crash point is reached (a hard kill: no
`finally`, no cleanup, no flush). It is not part of the installer (installer/ never imports it) and not shipped.
"""

import dataclasses
import os
import sys

from sb_installer.adapters.process import VenvPipRunner
from sb_installer.cli import main
from sb_installer.composition import production_composition
from sb_installer.domain.environment import EnvironmentPolicy
from sb_installer.ports import FaultPlan


class ExitAt(FaultPlan):
    """Ends the process at once, with `code`, when `point` is reached."""

    def __init__(self, point, code):
        self._point = point
        self._code = code

    def reach(self, point):
        super().reach(point)
        if point == self._point:
            os._exit(self._code)


def relaxed_composition(environ=None, faults=None):
    base = production_composition(environ)
    runner = VenvPipRunner(sys.executable, base.environ, ignore_requires_python=True)
    return dataclasses.replace(base, policy=EnvironmentPolicy(min_python=(3, 11), require_posix=True), runner=runner,
                               faults=base.faults if faults is None else faults)


def split_crash_arguments(argv):
    """(point, code, rest) when argv starts with `--crash-at POINT --exit-code N`, else (None, None, argv)."""
    if len(argv) >= 4 and argv[0] == "--crash-at" and argv[2] == "--exit-code":
        return argv[1], int(argv[3]), argv[4:]
    return None, None, argv


if __name__ == "__main__":
    point, code, rest = split_crash_arguments(sys.argv[1:])
    faults = None if point is None else ExitAt(point, code)
    sys.exit(main(rest, composition=relaxed_composition(dict(os.environ), faults)))
