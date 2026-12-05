"""Test doubles and a synthetic workspace for the installer use-case tests. Standard library only.

The filesystem is the real adapter inside a temp tree (wrapped so calls are recorded and failures injected); the
process runner, host, clock, random source and fault plan are fakes.
"""

import hashlib
import os
import stat
import sys
import tempfile
import threading

from sb_installer.adapters.filesystem import RealFileSystem
from sb_installer.adapters.lock import FlockLock
from sb_installer.domain.environment import EnvironmentFacts, EnvironmentPolicy
from sb_installer.domain.locations import Locations
from sb_installer.ports import FaultPlan, ProcessResult
from sb_installer.usecases.install import InstallRequest, InstallUseCase, SkillRequest
from sb_installer.usecases.recovery import Recovery
from sb_installer.usecases.requests import RecoverRequest, RollbackRequest, UninstallRequest
from sb_installer.usecases.rollback import RollbackUseCase
from sb_installer.usecases.status import StatusRequest, StatusUseCase
from sb_installer.usecases.uninstall import UninstallUseCase

MUTATING_CALLS = ("make_dir", "write_new_file", "copy_file", "symlink", "replace", "remove_file", "remove_dir", "remove_tree",
                  "fsync_file", "fsync_dir")
STRICT = EnvironmentPolicy(min_python=(3, 12), require_posix=True)
RELAXED = EnvironmentPolicy(min_python=(3, 11), require_posix=True)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


BOUNDED_CALL_SECONDS = 30


def run_bounded(testcase, call, *args, timeout=BOUNDED_CALL_SECONDS, hung_message="the call did not finish in time", **kwargs):
    """Run `call` in a daemon thread and wait at most `timeout` seconds; fail the test instead of hanging the suite.

    Every test that could wait on a lock goes through here: a regression that blocks (a dropped LOCK_NB) becomes one
    failing test, and the daemon thread cannot keep the test process alive. Returns the result or re-raises the error.
    """
    outcome = {}

    def target():
        try:
            outcome["value"] = call(*args, **kwargs)
        except BaseException as error:  # noqa: BLE001 - handed to the test thread below
            outcome["error"] = error

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        testcase.fail(hung_message)
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


class SimulatedCrash(BaseException):
    """Raised by CrashAt: a BaseException, so no `except Exception` in the installer can swallow it."""


class CrashAt(FaultPlan):
    def __init__(self, point):
        self.point = point
        self.reached = []

    def reach(self, point):
        super().reach(point)
        self.reached.append(point)
        if point == self.point:
            raise SimulatedCrash(point)


class RecordingPlan(FaultPlan):
    def __init__(self):
        self.reached = []

    def reach(self, point):
        super().reach(point)
        self.reached.append(point)


class RecordingFileSystem:
    """Delegates to RealFileSystem, records every call and optionally fails the n-th call of one method."""

    def __init__(self):
        self._real = RealFileSystem()
        self.calls = []
        self.failures = {}
        self._counts = {}
        self._mutation_failure = None
        self._mutation_count = 0

    def fail_on(self, method, nth=1, error=None):
        self.failures[method] = (nth, error or OSError(28, "No space left on device"))

    def fail_on_mutation(self, nth, error=None):
        """Fail the nth mutating call of any kind (counted from now)."""
        self._mutation_failure = (nth, error or OSError(5, "Input/output error"))
        self._mutation_count = 0

    def mutations(self):
        return [call for call in self.calls if call[0] in MUTATING_CALLS]

    def __getattr__(self, name):
        target = getattr(self._real, name)

        def call(*args, **kwargs):
            self.calls.append((name,) + args)
            self._counts[name] = self._counts.get(name, 0) + 1
            if name in MUTATING_CALLS and self._mutation_failure is not None:
                self._mutation_count += 1
                if self._mutation_count == self._mutation_failure[0]:
                    raise self._mutation_failure[1]
            if name in self.failures and self._counts[name] == self.failures[name][0]:
                raise self.failures[name][1]
            return target(*args, **kwargs)
        return call


class FakeLock:
    def __init__(self):
        self.real = FlockLock()
        self.acquired = []
        self.released = 0

    def acquire(self, path, diagnostic):
        handle = self.real.acquire(path, diagnostic)
        self.acquired.append(path)
        return _Counting(handle, self)


class _Counting:
    def __init__(self, handle, owner):
        self._handle = handle
        self._owner = owner

    def release(self):
        self._owner.released += 1
        self._handle.release()


class FakeHost:
    def __init__(self, python_version=(3, 12, 1), os_name="posix", interpreter=None, pip_version="24.0"):
        self._facts = EnvironmentFacts(os_name, python_version, sys.executable if interpreter is None else interpreter, pip_version)

    def facts(self):
        return self._facts

    def identity(self):
        return 4242, "testhost"


class FakeClock:
    def utc_stamp(self):
        return "20261125T120000Z"


class FakeRandom:
    def __init__(self):
        self.count = 0

    def hex(self, nbytes):
        self.count += 1
        return f"{self.count:0{nbytes * 2}x}"


class FakeRunner:
    """Builds a plausible venv tree without starting a process and answers the verify commands."""

    def __init__(self, version_override=None, doctor_rc=0, fail_step=None):
        self.calls = []
        self.version_override = version_override
        self.doctor_rc = doctor_rc
        self.fail_step = fail_step
        self.installed_version = None

    def create_venv(self, venv_dir, child):
        self.calls.append(("create_venv", venv_dir))
        self._maybe_fail("create_venv")
        for sub in ("bin", "lib", "lib/site-packages"):
            os.makedirs(os.path.join(venv_dir, sub), exist_ok=True)
        with open(os.path.join(venv_dir, "pyvenv.cfg"), "w", encoding="utf-8") as stream:
            stream.write("home = fake\n")
        os.symlink(sys.executable, os.path.join(venv_dir, "bin", "python"))

    def install_wheel(self, venv_dir, requirements_path, child):
        self.calls.append(("install_wheel", venv_dir, requirements_path))
        self._maybe_fail("install_wheel")
        with open(requirements_path, encoding="utf-8") as stream:
            requirement = stream.read()
        self.staging_seen = {
            "requirements": (requirement, os.stat(requirements_path).st_mode & 0o777),
            "child": child,
            "child_modes": (os.stat(child.home).st_mode & 0o777, os.stat(child.tmpdir).st_mode & 0o777,
                            os.stat(os.path.dirname(requirements_path)).st_mode & 0o777),
            "wheel_modes": [os.stat(os.path.join(dirpath, name)).st_mode & 0o777
                            for dirpath, _, names in os.walk(os.path.join(os.path.dirname(requirements_path), "wheel")) for name in names],
        }
        self.installed_version = requirement.split("@")[1].split("/")[-1].split("-")[1]
        with open(os.path.join(venv_dir, "lib", "site-packages", "installed.txt"), "w", encoding="utf-8") as stream:
            stream.write(f"installed {self.installed_version}\n")  # no transaction id or path: equal across runs
        script = os.path.join(venv_dir, "bin", "second-brain")
        with open(script, "w", encoding="utf-8") as stream:
            stream.write("#!fake\n")
        os.chmod(script, 0o755)
        os.makedirs(os.path.join(venv_dir, "lib", "site-packages", "__pycache__"), exist_ok=True)
        with open(os.path.join(venv_dir, "lib", "site-packages", "__pycache__", "x.pyc"), "wb") as stream:
            stream.write(b"derived")

    def run_installed(self, venv_dir, args, child):
        self.calls.append(("run_installed", venv_dir, tuple(args)))
        self._maybe_fail("run_installed")
        if list(args) == ["--version"]:
            version = self.version_override or self.installed_version
            return ProcessResult(0, f"second-brain {version}\n")
        return ProcessResult(self.doctor_rc, "{}\n")

    def _maybe_fail(self, step):
        if self.fail_step == step:
            from sb_installer.domain.errors import InstallerError
            raise InstallerError("build_failed", f"fake {step} failure")

    def count(self, name):
        return len([call for call in self.calls if call[0] == name])


class Workspace:
    """A temp tree with HOME, root (prefix), bin dir, config/state sentinels and a skill dir; plus wheel factories."""

    def __init__(self, testcase):
        holder = tempfile.TemporaryDirectory()
        testcase.addCleanup(holder.cleanup)
        self.top = os.path.realpath(holder.name)
        self.home = self.path("home")
        self.root = self.path("prefix", "second-brain")
        self.bin_dir = self.path("bin")
        self.skill_dir = self.path("hermes-lookalike", "skills")
        self.config_dir = self.path("home", ".config", "second-brain")
        self.state_dir = self.path("home", ".local", "state", "second-brain")
        self.bundle = self.path("bundle")
        self.random = FakeRandom()
        for directory in (self.home, self.path("prefix"), self.bin_dir, self.skill_dir, self.config_dir, self.state_dir, self.bundle):
            os.makedirs(directory)
        self.sentinels = {
            os.path.join(self.config_dir, "config.toml"): b"[source]\nroot = 'canary-config'\n",
            os.path.join(self.state_dir, "index.sqlite3"): b"canary-index",
            os.path.join(os.path.dirname(self.skill_dir), "config.yaml"): b"canary: yaml",
            os.path.join(os.path.dirname(self.skill_dir), ".env"): b"SECRET=canary-env",
            os.path.join(os.path.dirname(self.skill_dir), "auth.json"): b'{"token": "canary-auth"}',
        }
        for path, data in self.sentinels.items():
            with open(path, "wb") as stream:
                stream.write(data)
        self.skill_source = self.path("bundle", "SKILL.md")
        self.skill_bytes = b"---\nname: second-brain\n---\nsynthetic skill body\n"
        with open(self.skill_source, "wb") as stream:
            stream.write(self.skill_bytes)

    def path(self, *parts):
        return os.path.join(getattr(self, "top", ""), *parts)

    def wheel(self, version="0.1.0", payload=b""):
        name = f"hermes_second_brain-{version}-py3-none-any.whl"
        path = os.path.join(self.bundle, name)
        data = f"synthetic wheel {version} ".encode() + payload
        with open(path, "wb") as stream:
            stream.write(data)
        return path, sha256_bytes(data)

    def locations(self, bin_dir=None):
        return Locations(root=self.root, bin_dir=self.bin_dir if bin_dir is None else bin_dir,
                         config_dir=self.config_dir, state_dir=self.state_dir)

    def install_request(self, wheel, sha, skill=False, skill_sha=True, bin_link=True, dry_run=False, checksums_path=None,
                        explicit_sha=True, search_path=()):
        skill_request = None
        if skill:
            skill_request = SkillRequest(self.skill_source, self.skill_dir, sha256_bytes(self.skill_bytes) if skill_sha is True else skill_sha)
        return InstallRequest(wheel_path=wheel, sha256=sha if explicit_sha else None, checksums_path=checksums_path,
                              locations=self.locations(), bin_link=bin_link, skill=skill_request, dry_run=dry_run,
                              search_path=tuple(search_path))

    def snapshot(self, base=None):
        """Recursive snapshot: path -> (kind, mode, size, sha256, mtime_ns, inode, link target)."""
        result = {}
        for dirpath, dirnames, filenames in os.walk(base or self.top, followlinks=False):
            for name in sorted(dirnames) + sorted(filenames):
                path = os.path.join(dirpath, name)
                info = os.lstat(path)
                if os.path.islink(path):
                    result[path] = ("symlink", os.readlink(path), info.st_ino)
                elif os.path.isdir(path):
                    result[path] = ("dir", info.st_mode, info.st_mtime_ns, info.st_ino)
                elif not stat.S_ISREG(info.st_mode):
                    result[path] = ("special", info.st_mode, info.st_mtime_ns, info.st_ino)  # a FIFO must never be opened by a snapshot
                else:
                    with open(path, "rb") as stream:
                        digest = hashlib.sha256(stream.read()).hexdigest()
                    result[path] = ("file", info.st_mode, info.st_size, digest, info.st_mtime_ns, info.st_ino)
        return result


class Harness:
    """One installer composition over the fakes, reusable across several runs on the same workspace."""

    def __init__(self, workspace, policy=RELAXED, runner=None, faults=None, host=None, fs=None):
        self.workspace = workspace
        self.fs = fs or RecordingFileSystem()
        self.runner = runner or FakeRunner()
        self.lock = FakeLock()
        self.random = workspace.random  # one counter per workspace: harnesses created one after the other never reuse a transaction id
        self.faults = faults or RecordingPlan()
        self.host = host or FakeHost()
        self.policy = policy
        self.install_case = InstallUseCase(self.fs, self.runner, self.lock, self.host, FakeClock(), self.random, self.faults, policy)
        self.status_case = StatusUseCase(self.fs, policy, self.host)
        clock = self.install_case._clock
        self.rollback_case = RollbackUseCase(self.fs, self.lock, self.host, clock, self.random, self.faults, policy)
        self.uninstall_case = UninstallUseCase(self.fs, self.lock, self.host, clock, self.random, self.faults, policy)
        self.recover_case = Recovery(self.fs, self.lock, self.host, self.faults, policy, clock, self.random)

    def install(self, request):
        return self.install_case.execute(request)

    def status(self):
        return self.status_case.execute(StatusRequest(self.workspace.locations()))

    def rollback(self, dry_run=False):
        return self.rollback_case.execute(RollbackRequest(self.workspace.locations(), dry_run))

    def uninstall(self, dry_run=False):
        return self.uninstall_case.execute(UninstallRequest(self.workspace.locations(), dry_run))

    def recover(self):
        return self.recover_case.execute(RecoverRequest(self.workspace.locations()))


def content_snapshot(base):
    """Kind plus content hash or link target for every path below `base`; no times, no inodes."""
    result = {}
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        for name in dirnames + filenames:
            path = os.path.join(dirpath, name)
            if os.path.islink(path):
                result[path] = ("symlink", os.readlink(path))
            elif os.path.isdir(path):
                result[path] = ("dir",)
            else:
                with open(path, "rb") as stream:
                    # the lock file holds a diagnostic that names the transaction; only its presence and mode count
                    digest = "<lock>" if name == "lock" else hashlib.sha256(stream.read()).hexdigest()
                    result[path] = ("file", digest, os.stat(path).st_mode & 0o777)
    return result


def composition_for(harness, environ=None):
    """A CLI composition over a Harness's fakes; `environ` is what the CLI sees as the process environment."""
    from sb_installer.composition import Composition
    workspace = harness.workspace
    base = {"HOME": workspace.home, "PATH": "/usr/bin:/bin"}
    base.update(environ or {})
    return Composition(fs=harness.fs, runner=harness.runner, lock=harness.lock, host=harness.host, clock=harness.install_case._clock,
                       random=harness.random, faults=harness.faults, policy=harness.policy, environ=base, home=workspace.home)
