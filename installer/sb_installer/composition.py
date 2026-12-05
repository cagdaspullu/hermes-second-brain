"""Composition root: the only module that wires concrete adapters to the use cases."""

import os
import sys
from dataclasses import dataclass

from sb_installer.adapters.filesystem import RealFileSystem
from sb_installer.adapters.lock import FlockLock
from sb_installer.adapters.process import VenvPipRunner
from sb_installer.adapters.system import SystemClock, SystemHost, SystemRandom
from sb_installer.domain.environment import EnvironmentPolicy
from sb_installer.ports import FaultPlan
from sb_installer.usecases.install import InstallUseCase
from sb_installer.usecases.recovery import Recovery
from sb_installer.usecases.rollback import RollbackUseCase
from sb_installer.usecases.status import StatusUseCase
from sb_installer.usecases.uninstall import UninstallUseCase


@dataclass(frozen=True)
class Composition:
    """Everything the CLI needs: the ports, the environment policy and the process environment it was started in."""

    fs: object
    runner: object
    lock: object
    host: object
    clock: object
    random: object
    faults: object
    policy: object
    environ: dict
    home: str

    def install_use_case(self):
        return InstallUseCase(self.fs, self.runner, self.lock, self.host, self.clock, self.random, self.faults, self.policy)

    def status_use_case(self):
        return StatusUseCase(self.fs, self.policy, self.host, self.lock)

    def rollback_use_case(self):
        return RollbackUseCase(self.fs, self.lock, self.host, self.clock, self.random, self.faults, self.policy)

    def uninstall_use_case(self):
        return UninstallUseCase(self.fs, self.lock, self.host, self.clock, self.random, self.faults, self.policy)

    def recover_use_case(self):
        return Recovery(self.fs, self.lock, self.host, self.faults, self.policy, self.clock, self.random)


def production_composition(environ=None):
    """The strict composition: CPython >= 3.12 on POSIX. There is deliberately no way to relax it from the command line."""
    environ = dict(os.environ if environ is None else environ)
    return Composition(fs=RealFileSystem(), runner=VenvPipRunner(sys.executable, environ), lock=FlockLock(), host=SystemHost(),
                       clock=SystemClock(), random=SystemRandom(), faults=FaultPlan(), policy=EnvironmentPolicy(),
                       environ=environ, home=os.path.expanduser("~"))
