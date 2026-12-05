"""One decision for every test that needs real pip or an offline wheel build: skip it when the interpreter lacks the toolchain.

The decision is taken from installed versions only (importlib.metadata), with the same rule as the lifecycle gate's
environment check (`build_toolchain_problems`). It never starts a build and never reads a build's failure: with a complete
toolchain a failing build is a failing test, never a skip.
"""

import unittest
from importlib import metadata

from lifecycle.lifecycle_gate_support import lg

DISTRIBUTIONS = ("pip", "setuptools", "wheel")


def installed_versions(version_of=metadata.version):
    """The installed version of pip, setuptools and wheel for this interpreter; None for a distribution that is absent."""
    versions = {}
    for name in DISTRIBUTIONS:
        try:
            versions[name] = version_of(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def toolchain_gaps(pip=True, setuptools=True, versions=None):
    """What is missing, as the gate words it, for the components a test needs (`setuptools` includes wheel where it is required)."""
    found = installed_versions() if versions is None else versions
    environment = {"pip_version": found["pip"], "setuptools_version": found["setuptools"], "wheel_version": found["wheel"]}
    gaps = lg.pip_problems(environment) if pip else []
    return gaps + (lg.setuptools_problems(environment) if setuptools else [])


def require_toolchain(pip=True, setuptools=True, versions=None):
    """Skip the calling test (or class, from setUpClass) when a component it needs is missing for this interpreter."""
    gaps = toolchain_gaps(pip, setuptools, versions)
    if gaps:
        raise unittest.SkipTest("; ".join(gaps) + " (the offline wheel build and the real installer need it)")
