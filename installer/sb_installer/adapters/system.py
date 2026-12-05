"""Host facts, clock and randomness."""

import importlib.metadata
import os
import sys
import time

from sb_installer.domain.environment import EnvironmentFacts


class SystemHost:
    def facts(self):
        return EnvironmentFacts(os_name=os.name, python_version=tuple(sys.version_info[:3]),
                                interpreter=sys.executable, pip_version=_pip_version())

    def identity(self):
        return os.getpid(), os.uname().nodename


class SystemClock:
    def utc_stamp(self):
        return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


class SystemRandom:
    def hex(self, nbytes):
        return os.urandom(nbytes).hex()


def _pip_version():
    try:
        return importlib.metadata.version("pip")
    except importlib.metadata.PackageNotFoundError:
        return None
