"""P2 lifecycle quality-gate evidence harness (stdlib only; an outer-layer tool, not part of the wheel).

It gathers machine-readable evidence for the package lifecycle (checksum-verified bundle, fresh install, repeat install,
dry run, no-clobber, upgrade, hard-kill and recover, rollback, uninstall) on whichever interpreter runs it, and writes
lifecycle_gate_report.json and lifecycle_gate_report.md to --out only. It never fabricates a pass.

PASS needs every required check to pass (not skipped, not sandbox-relaxed) and CPython >= 3.12 on POSIX with
pip >= 22.3, setuptools >= 77 and FTS5. Any failing check is FAIL. Everything else is
INCOMPLETE and the report names each reason; a missing build toolchain is such an environment fact (not_run), never a FAIL.
A PASS is evidence for ONE interpreter x OS x arch row; it is not a support claim (support_claim is always "none").

Every child process runs with an allow-listed environment whose HOME and XDG_* variables point into a temporary tree;
the harness never reads or writes a real Hermes home, real notes or the real user's config and state.
Exit status: 0 PASS, 1 FAIL, 3 INCOMPLETE, 2 refused (bad arguments, unsafe paths, recursion).
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # the harness must leave no __pycache__ behind, even when started without -B

REPORT_SCHEMA_VERSION = 2
SUPPORT_CLAIM = "none"
MINIMUM_PYTHON = (3, 12)
MINIMUM_PIP = (22, 3)
MINIMUM_SETUPTOOLS = (77, 0)  # WV2-7: pyproject.toml uses the PEP 639 `license` and `license-files` fields; setuptools 77 needs no `wheel` distribution
NOT_EVIDENCE_REASON = "not CPython >=3.12 evidence"
NOT_POSIX_REASON = "not a POSIX system"
PIP_MISSING_REASON = "pip >=22.3 not available for this interpreter"
TOOLCHAIN_MISSING_REASON = "setuptools >=77 not available for this interpreter"
FTS5_MISSING_REASON = "FTS5 not available"
BUNDLE_EPOCH = 1700000000
KILL_EXIT = 137

PASS, FAIL, SKIP, NOT_RUN, SANDBOX_RELAXED = "pass", "fail", "skip", "not_run", "sandbox_relaxed"
STATUSES = (PASS, FAIL, SKIP, NOT_RUN, SANDBOX_RELAXED)
VERDICT_PASS, VERDICT_FAIL, VERDICT_INCOMPLETE = "PASS", "FAIL", "INCOMPLETE"

CHECK_ENV = "LG-ENV"
CHECK_BUNDLE = "LG-BUNDLE"
CHECK_FRESH = "LG-FRESH"
CHECK_IDEMPOTENT = "LG-IDEMPOTENT"
CHECK_DRYRUN = "LG-DRYRUN"
CHECK_NOCLOBBER = "LG-NOCLOBBER"
CHECK_UPGRADE = "LG-UPGRADE"
CHECK_INTERRUPT = "LG-INTERRUPT"
CHECK_ROLLBACK = "LG-ROLLBACK"
CHECK_UNINSTALL = "LG-UNINSTALL"
CHECK_UNIT = "LG-UNIT"
CHECK_P1FROZEN = "LG-P1FROZEN"
CHECK_IMMUTABLE = "LG-IMMUTABLE"
CHECK_IDS = (
    CHECK_ENV, CHECK_BUNDLE, CHECK_FRESH, CHECK_IDEMPOTENT, CHECK_DRYRUN, CHECK_NOCLOBBER, CHECK_UPGRADE,
    CHECK_INTERRUPT, CHECK_ROLLBACK, CHECK_UNINSTALL, CHECK_UNIT, CHECK_P1FROZEN, CHECK_IMMUTABLE,
)
CHECK_TITLES = {
    CHECK_ENV: "Environment (interpreter, SQLite, pip, platform, FTS5)",
    CHECK_BUNDLE: "Bundle build, verify, platform checksum tool and a tampered copy",
    CHECK_FRESH: "Fresh install from the bundle through the installer entry, installed CLI and index/search",
    CHECK_IDEMPOTENT: "Repeat install changes nothing",
    CHECK_DRYRUN: "Dry runs change nothing",
    CHECK_NOCLOBBER: "User data and look-alike files are never clobbered",
    CHECK_UPGRADE: "Upgrade 0.1.0 to a forged 0.1.1 wheel",
    CHECK_INTERRUPT: "Hard kill during an upgrade, then recover",
    CHECK_ROLLBACK: "Rollback restores the previous version and keeps user data",
    CHECK_UNINSTALL: "Uninstall removes only what the installer installed",
    CHECK_UNIT: "Whole unittest suite including tests/lifecycle",
    CHECK_P1FROZEN: "P1 files unchanged (baseline checksums)",
    CHECK_IMMUTABLE: "Fixture, repository and given bundle unchanged by the run",
}
NOT_CHECKED_BY_HARNESS = (
    "support for any platform: a PASS is evidence for ONE interpreter x OS x arch row; it is not a support claim",
    "host skill loading: the installed SKILL.md proves installation only; whether Hermes loads it is NOT proven",
    "power loss: the kill tests end a process with os._exit(137); no claim about unlink/rename order after power loss",
    "macOS arm64 unless this report was produced there (see environment.platform); no other host is implied",
    "signing, license, provenance review and public release: the bundle is private-blocked",
    "a real Hermes home, real notes or production data: only synthetic data in a temporary tree is used",
)

ACTIVE_VARIABLE = "SECOND_BRAIN_LG_ACTIVE"
REPORT_JSON_NAME = "lifecycle_gate_report.json"
REPORT_MARKDOWN_NAME = "lifecycle_gate_report.md"
MARKER_NAME = "SYNTHETIC_FIXTURE"
EXIT_CODES = {VERDICT_PASS: 0, VERDICT_FAIL: 1, VERDICT_INCOMPLETE: 3}
EXIT_REFUSED = 2

PROBE_TIMEOUT_SECONDS = 60
CLI_TIMEOUT_SECONDS = 120
INSTALL_TIMEOUT_SECONDS = 600
BUILD_TIMEOUT_SECONDS = 900
UNIT_TIMEOUT_SECONDS = 3600
OUTPUT_TAIL_CHARS = 3000

REPO = Path(__file__).resolve().parent.parent


def _load_quality_gate():
    """The P1 harness is a frozen sibling: reuse its command runner, tree snapshot and unittest-output parser."""
    name = "_lifecycle_gate_quality_gate"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / "quality_gate.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


qg = _load_quality_gate()
CommandResult = qg.CommandResult
subprocess_runner = qg.subprocess_runner
snapshot_tree = qg.snapshot_tree
parse_unittest_output = qg.parse_unittest_output
load_golden_queries = qg.load_golden_queries


@dataclass(frozen=True)
class CheckResult:
    """One check's outcome: a status, why, the exact commands (no secrets), JSON-able evidence and the duration."""

    id: str
    status: str
    reason: str
    commands: tuple = ()
    evidence: dict = field(default_factory=dict)
    duration_seconds: float = 0.0


@dataclass(frozen=True)
class Verdict:
    verdict: str
    reasons: tuple


class Refusal(Exception):
    """The harness refuses to start (unsafe paths, recursion, bad arguments); the message says why."""


class CheckFailure(Exception):
    """An expectation of a check was not met; the message is the reason recorded for the FAIL."""


class Unavailable(Exception):
    """A prerequisite of a check is missing (no bundle, no forged wheel); the check is recorded as not_run."""


class Skipped(Exception):
    """A check cannot apply on this machine (for example the baseline file is absent); recorded as skip."""


# --- environment -----------------------------------------------------------------------------------------------

PROBE_SOURCE = '''\
import importlib.metadata
import json
import os
import platform
import sqlite3
import sys


def fts5_works():
    try:
        connection = sqlite3.connect(":memory:")
    except sqlite3.Error:
        return False
    try:
        connection.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
    except sqlite3.Error:
        return False
    finally:
        connection.close()
    return True


def distribution_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


print(json.dumps({
    "python_version": list(sys.version_info[:3]),
    "python_implementation": platform.python_implementation(),
    "sqlite_version": sqlite3.sqlite_version,
    "platform": platform.platform(),
    "system": platform.system(),
    "machine": platform.machine(),
    "os_name": os.name,
    "pip_version": distribution_version("pip"),
    "setuptools_version": distribution_version("setuptools"),
    "wheel_version": distribution_version("wheel"),
    "fts5_available": fts5_works(),
}))
'''


def _numbers(text):
    match = re.match(r"(\d+)\.(\d+)", text or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def _recorded_version(environment):
    try:
        return tuple(int(part) for part in environment["python_version"].split("."))
    except (KeyError, AttributeError, ValueError):
        return (0,)


def pip_problems(environment):
    pip = _numbers(environment.get("pip_version"))
    return [PIP_MISSING_REASON] if pip is None or pip < MINIMUM_PIP else []


def setuptools_problems(environment):
    setuptools = _numbers(environment.get("setuptools_version"))
    return [TOOLCHAIN_MISSING_REASON] if setuptools is None or setuptools < MINIMUM_SETUPTOOLS else []


def build_toolchain_problems(environment):
    """What the recorded facts say is missing for an offline wheel build (pip, setuptools, wheel); empty when it is complete."""
    return pip_problems(environment) + setuptools_problems(environment)


def _environment_problems(environment):
    """Reasons this interpreter and host are not evidence, derived from the recorded facts and not from the flag."""
    problems = []
    if environment.get("python_implementation") != "CPython" or _recorded_version(environment)[:2] < MINIMUM_PYTHON:
        problems.append(NOT_EVIDENCE_REASON)
    if environment.get("os_name") != "posix":
        problems.append(NOT_POSIX_REASON)
    problems += build_toolchain_problems(environment)
    if environment.get("fts5_available") is not True:
        problems.append(FTS5_MISSING_REASON)
    return problems


def describe_environment(facts):
    """The report's environment block from the probe facts (path-free: no interpreter path, hostname or user)."""
    environment = {
        "python_version": ".".join(str(part) for part in facts["python_version"][:3]),
        "python_implementation": facts["python_implementation"],
        "sqlite_version": facts["sqlite_version"],
        "platform": facts["platform"],
        "system": facts["system"],
        "machine": facts["machine"],
        "os_name": facts["os_name"],
        "pip_version": facts["pip_version"],
        "setuptools_version": facts["setuptools_version"],
        "wheel_version": facts["wheel_version"],
        "fts5_available": facts["fts5_available"],
    }
    problems = _environment_problems(environment)
    environment["environment_ok"] = not problems
    environment["environment_reason"] = "; ".join(problems)
    return environment


def uses_production_entry(environment):
    """True when the shipped installer is expected to accept this interpreter, so no relaxed composition is needed."""
    return (
        environment.get("python_implementation") == "CPython"
        and _recorded_version(environment)[:2] >= MINIMUM_PYTHON
        and environment.get("os_name") == "posix"
    )


# --- verdict ---------------------------------------------------------------------------------------------------


def _index_by_id(check_results):
    by_id = {}
    for check in check_results:
        if check.status not in STATUSES:
            raise ValueError(f"{check.id}: invalid status {check.status!r}")
        if check.id in by_id:
            raise ValueError(f"duplicate check id {check.id}")
        by_id[check.id] = check
    return by_id


def _unsatisfied_reason(check_id, check):
    if check is None:
        return f"{check_id}: not run"
    if check.status == SKIP:
        return f"{check_id}: skipped - {check.reason}"
    if check.status == NOT_RUN:
        return f"{check_id}: not run - {check.reason}"
    if check.status == SANDBOX_RELAXED:
        return f"{check_id}: sandbox-relaxed - {check.reason}"
    return ""


def compute_verdict(check_results, environment):
    """PASS only when every required check passed and the environment is evidence; FAIL beats INCOMPLETE."""
    by_id = _index_by_id(check_results)
    failures = tuple(f"{c.id}: failed - {c.reason}" for c in by_id.values() if c.status == FAIL)
    if failures:
        return Verdict(VERDICT_FAIL, failures)
    unsatisfied = tuple(r for check_id in CHECK_IDS if (r := _unsatisfied_reason(check_id, by_id.get(check_id))))
    problems = _environment_problems(environment)
    if not problems and environment.get("environment_ok") is not True:
        problems = [environment.get("environment_reason") or "environment not confirmed"]
    reasons = unsatisfied + tuple(f"environment: {problem}" for problem in problems)
    return Verdict(VERDICT_INCOMPLETE if reasons else VERDICT_PASS, reasons)


# --- the gate context --------------------------------------------------------------------------------------------

ENV_PASSTHROUGH = ("PATH", "LANG", "LC_ALL")
WHEEL_NAME = re.compile(r"^hermes_second_brain-(?P<version>[0-9][0-9A-Za-z.+]*)-py3-none-any\.whl$")
BUNDLE_FILES = ("second-brain-installer.pyz", "SKILL.md", "SHA256SUMS", "PROVENANCE.json")  # the fixed names; the bundle also holds one wheel and one sdist
BUNDLE_SDIST_GLOB = "hermes_second_brain-*.tar.gz"
TXN_TOKEN = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path):
    return _sha256(Path(path).read_bytes())


def _tail(text):
    return text[-OUTPUT_TAIL_CHARS:]


@dataclass
class GateContext:
    """Everything a check needs: where things are, which interpreter runs the children and how commands are run."""

    repo: Path
    fixture: Path
    work_dir: Path
    python: str
    environment: dict
    base_environment: dict
    run: object = subprocess_runner
    bundle_dir: object = None
    bundle_is_given: bool = False
    fixture_snapshot_before: object = None
    repo_snapshot_before: object = None
    bundle_snapshot_before: object = None
    cache: dict = field(default_factory=dict)

    @property
    def production_entry(self):
        return uses_production_entry(self.environment)

    @property
    def runner_path(self):
        return self.repo / "tests" / "lifecycle" / "installer_test_runner.py"

    def redactions(self, world=None):
        pairs = [(str(self.work_dir), "<work>"), (str(self.repo), "<repo>")]
        if self.bundle_dir is not None:
            pairs.append((str(self.bundle_dir), "<bundle>"))
        if world is not None:
            pairs.append((str(world.top), "<world>"))
        pairs.append((self.python, "<python>"))
        return sorted(pairs, key=lambda pair: -len(pair[0]))

    def child_environment(self, home=None, world=None, **extra):
        """Allow-list only: PATH/LANG/LC_ALL, a HOME and TMPDIR inside the temp tree, the recursion guard, no bytecode."""
        env = {key: self.base_environment[key] for key in ENV_PASSTHROUGH if key in self.base_environment}
        env.setdefault("PATH", os.defpath)
        home = home or (world.home if world else self.work_dir / "home")
        scratch = world.tmp if world else self.work_dir / "tmp"
        for path in (home, scratch):
            Path(path).mkdir(parents=True, exist_ok=True)
        env.update({"HOME": str(home), "TMPDIR": str(scratch), "PYTHONDONTWRITEBYTECODE": "1", ACTIVE_VARIABLE: "1"})
        if world:
            env.update(world.xdg_environment())
        env.update(extra)
        return env

    def bundle_file(self, name):
        if self.bundle_dir is None:
            raise Unavailable("no bundle: LG-BUNDLE did not produce or receive one")
        return Path(self.bundle_dir) / name

    def wheel_path(self):
        self.bundle_file("SKILL.md")
        found = sorted(Path(self.bundle_dir).glob("hermes_second_brain-*-py3-none-any.whl"))
        if len(found) != 1:
            raise Unavailable(f"the bundle holds {len(found)} wheel files, expected exactly one")
        return found[0]

    def sdist_path(self):
        self.bundle_file("SKILL.md")
        found = sorted(Path(self.bundle_dir).glob(BUNDLE_SDIST_GLOB))
        if len(found) != 1:
            raise Unavailable(f"the bundle holds {len(found)} sdist files, expected exactly one")
        return found[0]

    def wheel_version(self):
        match = WHEEL_NAME.match(self.wheel_path().name)
        if not match:
            raise Unavailable("the bundle wheel does not have the package's wheel file name")
        return match.group("version")


def _text(command):
    return shlex.join(command)


class World:
    """A synthetic user in a temp tree: HOME, XDG dirs, notes, seeded user data and a Hermes look-alike home."""

    def __init__(self, top, fixture):
        self.top = Path(top)
        self.home = self.top / "home"
        self.config_home = self.top / "xdg" / "config"
        self.state_home = self.top / "xdg" / "state"
        self.data_home = self.top / "xdg" / "data"
        self.cache_home = self.top / "xdg" / "cache"
        self.config_dir = self.config_home / "second-brain"
        self.state_dir = self.state_home / "second-brain"
        self.notes = self.top / "notes"
        self.lookalike = self.top / "hermes-lookalike"
        self.skill_dir = self.lookalike / "skills"
        self.prefix = self.top / "install-root"
        self.bin_dir = self.top / "bin"
        self.tmp = self.top / "tmp"
        self.cwd = self.top / "cwd"
        self._seed(fixture)

    def xdg_environment(self):
        return {
            "XDG_CONFIG_HOME": str(self.config_home), "XDG_STATE_HOME": str(self.state_home),
            "XDG_DATA_HOME": str(self.data_home), "XDG_CACHE_HOME": str(self.cache_home),
        }

    def _write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _seed(self, fixture):
        for directory in (self.home, self.data_home, self.cache_home, self.bin_dir, self.tmp, self.cwd, self.skill_dir):
            directory.mkdir(parents=True, exist_ok=True)
        shutil.copytree(Path(fixture) / "notes", self.notes)
        config = f'schema_version = 1\n[source]\nroot = {json.dumps(str(self.notes))}\n'
        self._write(self.config_dir / "config.toml", config)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        canary = "SYNTHETIC-CANARY-NOT-A-SECRET"
        seeded = (
            (self.config_dir / "USER_SENTINEL_CONFIG.txt", f"{canary} config\n"),
            (self.state_dir / "USER_SENTINEL_STATE.txt", f"{canary} state\n"),
            (self.lookalike / ".env", f"{canary}=hermes-lookalike-env\n"),
            (self.lookalike / "config.yaml", f"# {canary}\nmodel: none\n"),
            (self.skill_dir / ".hub" / "index.json", '{"canary": "lookalike"}\n'),
            (self.skill_dir / ".bundled_manifest", f"{canary}\n"),
            (self.skill_dir / "other-skill" / "SKILL.md", f"# {canary} other skill\n"),
        )
        for path, text in seeded:
            self._write(path, text)

    def sentinel_files(self):
        """Every user-owned canary file: the config, the seeded files and the whole look-alike Hermes home except our skill."""
        files = [self.config_dir / "config.toml", self.config_dir / "USER_SENTINEL_CONFIG.txt", self.state_dir / "USER_SENTINEL_STATE.txt"]
        managed = self.skill_dir / "second-brain"
        for directory, directories, names in os.walk(self.lookalike):
            directories[:] = [d for d in directories if Path(directory, d) != managed]
            files.extend(Path(directory, name) for name in names)
        return sorted(files)

    def sentinel_snapshot(self):
        rows = {}
        for path in self.sentinel_files():
            relative = path.relative_to(self.top).as_posix()
            try:
                info = os.lstat(path)
            except FileNotFoundError:
                rows[relative] = ("missing",)
                continue
            rows[relative] = (_sha256_file(path), stat.S_IMODE(info.st_mode), info.st_mtime_ns, info.st_size)
        return rows

    def snapshot(self):
        return snapshot_tree(self.top)

    def view(self):
        """The install-relevant state (content hash or link target per path), comparable between runs."""
        view = {}
        for base in (self.prefix, self.bin_dir, self.skill_dir / "second-brain"):
            for directory, directories, names in os.walk(base, followlinks=False):
                directories[:] = [d for d in directories if d != "__pycache__"]
                for name in directories + names:
                    path = Path(directory, name)
                    view[TXN_TOKEN.sub("<txn>", str(path))] = self._view_row(path)
        view.pop(str(self.prefix / "lock"), None)
        for skeleton in (self.prefix / "tmp", self.prefix / "versions", self.prefix / "backups", self.prefix):
            key = str(skeleton)
            if view.get(key) == ("dir",) and not any(other.startswith(key + "/") for other in view):
                view.pop(key)
        return view

    def _view_row(self, path):
        if path.is_symlink():
            return ("symlink", TXN_TOKEN.sub("<txn>", os.readlink(path)))
        if path.is_dir():
            return ("dir",)
        data = path.read_bytes().decode("latin-1")
        return ("file", _sha256(TXN_TOKEN.sub("<txn>", data).encode("latin-1")), stat.S_IMODE(os.lstat(path).st_mode))

    def manifest(self):
        return json.loads((self.prefix / "manifest.json").read_text(encoding="utf-8"))


def snapshot_differences(before, after):
    old, new = {row[0]: row for row in before}, {row[0]: row for row in after}
    changes = [f"removed {path}" for path in sorted(old.keys() - new.keys())]
    changes += [f"added {path}" for path in sorted(new.keys() - old.keys())]
    changes += [f"changed {path}" for path in sorted(old.keys() & new.keys()) if old[path] != new[path]]
    return changes


@dataclass(frozen=True)
class Outcome:
    """One finished command: its exit status, text and the JSON document when it printed one."""

    exit_code: object
    stdout: str
    stderr: str
    document: object = None

    def error_code(self):
        error = (self.document or {}).get("error") if isinstance(self.document, dict) else None
        return error.get("code") if isinstance(error, dict) else None

    def result(self):
        return self.document.get("result") if isinstance(self.document, dict) else None

    def warning_codes(self):
        warnings = self.document.get("warnings", []) if isinstance(self.document, dict) else []
        return [warning.get("code") for warning in warnings if isinstance(warning, dict)]


def require(condition, message):
    if not condition:
        raise CheckFailure(message)


class Session:
    """Runs the commands of one check: allow-listed environment, exact commands recorded, sentinels watched."""

    def __init__(self, context, world=None):
        self.context = context
        self.world = world
        self.commands = []
        self.evidence = {"steps": []}
        self.relaxed = False
        self.sentinel_checks = 0
        self._sentinels = world.sentinel_snapshot() if world else None

    def use_world(self, world):
        """Continue in another world; its seeded user data is the new baseline for the sentinel watch."""
        self.world = world
        self._sentinels = world.sentinel_snapshot()

    def note(self, step, **facts):
        self.evidence["steps"].append({"step": step, **facts})

    def execute(self, argv, *, cwd, env, timeout, label):
        result = self.context.run(argv, cwd=str(cwd), env=env, timeout=timeout)
        text = self.redacted(_text(argv))
        self.commands.append(text)
        if result.timed_out:
            raise CheckFailure(f"{label}: timed out after {timeout} s: {text}")
        return result

    def redacted(self, text):
        for path, token in self.context.redactions(self.world):
            text = text.replace(path, token)
        return text

    def tail(self, text):
        """The tail window of a child's output, redacted FIRST so that no machine path is left as a fragment cut by the window."""
        return _tail(self.redacted(text))

    def _parse(self, args, result):
        if "--json" not in args or result.returncode in (None, KILL_EXIT):
            return None
        try:
            return json.loads(result.stdout)
        except ValueError:
            return None

    def installer(self, *args, crash_at=None, label=None):
        """Run one installer command and keep the user's sentinels honest afterwards."""
        label = label or args[0]
        require_pip(self.context)
        production = self.context.production_entry and crash_at is None
        python = self.context.python
        if production:
            argv = [python, "-B", str(self.context.bundle_file("second-brain-installer.pyz")), *args]
            env = self.context.child_environment(world=self.world)
        else:
            if not self.context.runner_path.is_file():
                raise Unavailable("tests/lifecycle/installer_test_runner.py is absent (the harness needs the repository tests)")
            crash = ["--crash-at", crash_at, "--exit-code", str(KILL_EXIT)] if crash_at else []
            argv = [python, "-B", str(self.context.runner_path), *crash, *args]
            env = self.context.child_environment(world=self.world, PYTHONPATH=str(self.context.repo / "installer"))
            self.relaxed = self.relaxed or not self.context.production_entry
        result = self.execute(argv, cwd=self.world.cwd, env=env, timeout=INSTALL_TIMEOUT_SECONDS, label=label)
        outcome = Outcome(result.returncode, result.stdout, result.stderr, self._parse(args, result))
        self.watch_sentinels(label)
        return outcome

    def installed(self, *args, label=None):
        """Run the INSTALLED console script through the bin link (no PYTHONPATH, so the repository source cannot leak in)."""
        label = label or f"installed {args[0]}"
        entry = self.world.bin_dir / "second-brain"
        env = self.context.child_environment(world=self.world)
        result = self.execute([str(entry), *args], cwd=self.world.cwd, env=env, timeout=CLI_TIMEOUT_SECONDS, label=label)
        document = None
        if "--json" in args:
            try:
                document = json.loads(result.stdout)
            except ValueError:
                document = None
        self.watch_sentinels(label)
        return Outcome(result.returncode, result.stdout, result.stderr, document)

    def watch_sentinels(self, label):
        if self._sentinels is None:
            return
        current = self.world.sentinel_snapshot()
        changed = sorted(path for path in set(self._sentinels) | set(current) if self._sentinels.get(path) != current.get(path))
        require(not changed, f"user data changed after {label}: {', '.join(changed[:5])}")
        self.sentinel_checks += 1

    def install_args(self, wheel=None, *, dry_run=False, skill=True):
        """The install command line for the bundle's own wheel (checksums file) or for another wheel (sha256 given)."""
        context, world = self.context, self.world
        own = wheel is None
        wheel = context.wheel_path() if own else wheel
        args = ["install", "--wheel", str(wheel)]
        args += ["--checksums", str(context.bundle_file("SHA256SUMS"))] if own else ["--sha256", _sha256_file(wheel)]
        if skill:
            args += ["--skill-source", str(context.bundle_file("SKILL.md")), "--skill-dir", str(world.skill_dir)]
            if not own:
                args += ["--skill-sha256", _sha256_file(context.bundle_file("SKILL.md"))]
        args += ["--prefix", str(world.prefix), "--bin-dir", str(world.bin_dir), "--json"]
        return args + (["--dry-run"] if dry_run else [])

    def root_args(self, command, *extra):
        return [command, "--prefix", str(self.world.prefix), *extra, "--json"]

    def status_args(self):
        return ["status", "--prefix", str(self.world.prefix), "--bin-dir", str(self.world.bin_dir), "--json"]

    def expect(self, outcome, exit_code, *, result=None, code=None, what=""):
        problems = []
        if outcome.exit_code != exit_code:
            problems.append(f"exit {outcome.exit_code}, expected {exit_code}")
        if result is not None and outcome.result() != result:
            problems.append(f"result {outcome.result()!r}, expected {result!r}")
        if code is not None and outcome.error_code() != code:
            problems.append(f"error code {outcome.error_code()!r}, expected {code!r}")
        if problems:
            tail = self.tail((outcome.stderr or outcome.stdout).strip())[:300]
            raise CheckFailure(f"{what}: {'; '.join(problems)}: {tail}")
        return outcome

    def finish(self, status, reason):
        evidence = dict(self.evidence)
        evidence["relaxed_composition_used"] = self.relaxed
        evidence["sentinel_checks_after_commands"] = self.sentinel_checks
        return status, reason, evidence


# --- running one check ---------------------------------------------------------------------------------------------


def _new_world(context, name):
    return World(context.work_dir / name, context.fixture)


def run_check(context, check_id, body, *, with_world=True):
    """Run one check body with its own Session (and world); map its exceptions to the recorded status."""
    started = time.monotonic()
    session = Session(context, _new_world(context, check_id.lower()) if with_world else None)
    try:
        reason = body(session)
        status = SANDBOX_RELAXED if session.relaxed else PASS
        if session.relaxed:
            reason = f"sandbox-relaxed (test-only composition on a CPython <3.12 interpreter): {reason}"
    except CheckFailure as failure:
        status, reason = FAIL, str(failure)
    except Unavailable as missing:
        status, reason = NOT_RUN, str(missing)
    except Skipped as skipped:
        status, reason = SKIP, str(skipped)
    _, _, evidence = session.finish(status, reason)
    return CheckResult(check_id, status, reason, tuple(session.commands), evidence, time.monotonic() - started)


# --- LG-ENV ----------------------------------------------------------------------------------------------------


def check_env(context):
    environment = context.environment
    facts = (
        f"{environment['python_implementation']} {environment['python_version']}, SQLite {environment['sqlite_version']}, "
        f"pip {environment['pip_version']}, setuptools {environment['setuptools_version']}, wheel {environment['wheel_version']}, FTS5 {'available' if environment['fts5_available'] else 'NOT available'}, "
        f"{environment['system']} {environment['machine']}"
    )
    entry = "production .pyz entry" if context.production_entry else "test-only relaxed runner (sandbox-relaxed)"
    evidence = {
        "environment": environment, "installer_entry_used_for_lifecycle_checks": entry,
        "probe_command": context.cache.get("probe_command", ""),
    }
    note = "environment_ok=true" if environment["environment_ok"] else f"environment_ok=false ({environment['environment_reason']})"
    status = PASS if environment["fts5_available"] else FAIL
    return CheckResult(CHECK_ENV, status, f"{facts}; {note}", (context.cache.get("probe_command", ""),), evidence)


# --- LG-BUNDLE -------------------------------------------------------------------------------------------------


def _release_bundle(context):
    return str(context.repo / "scripts" / "release_bundle.py")


def _platform_checksum_command(env):
    path = env.get("PATH", os.defpath)
    if shutil.which("sha256sum", path=path):
        return ["sha256sum", "-c", "SHA256SUMS"]
    if shutil.which("shasum", path=path):
        return ["shasum", "-a", "256", "-c", "SHA256SUMS"]
    return None


def _flip_one_byte(path):
    data = bytearray(Path(path).read_bytes())
    data[len(data) // 2] ^= 0x01
    Path(path).write_bytes(bytes(data))


def _bundle_digests(bundle):
    return {path.name: _sha256_file(path) for path in sorted(Path(bundle).iterdir()) if path.is_file()}


def require_build_toolchain(context):
    """Stop as `not_run` when the recorded facts say this interpreter cannot build a wheel offline (never reads a build's output)."""
    missing = build_toolchain_problems(context.environment)
    if missing:
        raise Unavailable("no offline wheel build is possible with this interpreter: " + "; ".join(missing))


def require_pip(context):
    """Stop as `not_run` when the recorded facts say the installer will refuse this interpreter for want of pip (`pip_missing`)."""
    missing = pip_problems(context.environment)
    if missing:
        raise Unavailable("the installer cannot run with this interpreter: " + "; ".join(missing))


def _build_bundle(session, bundle):
    context = session.context
    require_build_toolchain(context)
    argv = [context.python, "-B", _release_bundle(context), "build", "--out", str(bundle), "--source-date-epoch", str(BUNDLE_EPOCH)]
    result = session.execute(argv, cwd=context.work_dir, env=context.child_environment(), timeout=BUILD_TIMEOUT_SECONDS, label="bundle build")
    require(result.returncode == 0, f"release_bundle.py build exited {result.returncode}: {session.tail(result.text)[-300:]}")
    session.note("build", exit_code=0, stdout=session.tail(result.stdout))
    context.bundle_dir = Path(bundle)


def _verify_bundle(session, bundle, *, with_source_root):
    context = session.context
    argv = [context.python, "-B", _release_bundle(context), "verify", str(bundle)]
    argv += ["--source-root", str(context.repo)] if with_source_root else []
    return session.execute(argv, cwd=context.work_dir, env=context.child_environment(), timeout=CLI_TIMEOUT_SECONDS, label="bundle verify")


def _platform_checksums(session, bundle, tamper_copy):
    env = session.context.child_environment()
    command = _platform_checksum_command(env)
    if command is None:
        session.note("platform_checksum_tool", status="not exercised: neither sha256sum nor shasum is on PATH")
        return "not exercised (no sha256sum or shasum on PATH)"
    good = session.execute(command, cwd=bundle, env=env, timeout=CLI_TIMEOUT_SECONDS, label="platform checksum tool")
    require(good.returncode == 0, f"{command[0]} -c SHA256SUMS exited {good.returncode} on the untouched bundle: {session.tail(good.text)[-200:]}")
    bad = session.execute(command, cwd=tamper_copy, env=env, timeout=CLI_TIMEOUT_SECONDS, label="platform checksum tool on tampered copy")
    require(bad.returncode != 0, f"{command[0]} -c SHA256SUMS accepted the tampered copy")
    session.note("platform_checksum_tool", tool=command[0], untouched_exit=0, tampered_exit=bad.returncode)
    return f"{command[0]} -c SHA256SUMS: untouched ok, tampered refused"


def _tampered_copy(context, bundle):
    copy = context.work_dir / "bundle-tampered"
    shutil.copytree(bundle, copy)
    wheel = sorted(copy.glob("*.whl"))
    require(len(wheel) == 1, "the bundle has no single wheel to tamper with")
    _flip_one_byte(wheel[0])
    return copy


def bundle_body(session):
    context = session.context
    if context.bundle_is_given:
        bundle = context.bundle_dir
        session.note("bundle", source="--bundle (not built by this run)")
    else:
        bundle = context.work_dir / "bundle"
        _build_bundle(session, bundle)
    before = _bundle_digests(bundle)
    require(len(sorted(Path(bundle).glob(BUNDLE_SDIST_GLOB))) == 1, "the bundle has no single sdist (hermes_second_brain-<version>.tar.gz)")
    verified = _verify_bundle(session, bundle, with_source_root=not context.bundle_is_given)
    require(verified.returncode == 0, f"release_bundle.py verify exited {verified.returncode}: {session.tail(verified.text)[-300:]}")
    session.note("verify", exit_code=0, stdout=session.tail(verified.stdout), source_cross_check=not context.bundle_is_given)
    tampered = _tampered_copy(context, bundle)
    refused = _verify_bundle(session, tampered, with_source_root=False)
    require(refused.returncode == 1, f"verify of a copy with one flipped byte exited {refused.returncode}, expected 1")
    session.note("tampered_verify", exit_code=1, stdout=session.tail(refused.stdout))
    platform = _platform_checksums(session, Path(bundle), tampered)
    require(_bundle_digests(bundle) == before, "the bundle changed while it was being checked")
    session.evidence["bundle_sha256"] = before
    session.evidence["bundle_built_by_this_run"] = not context.bundle_is_given
    return f"bundle {'given' if context.bundle_is_given else 'built'} and verified; tampered copy refused; {platform}"


def check_bundle(context):
    return run_check(context, CHECK_BUNDLE, bundle_body, with_world=False)


# --- the forged upgrade wheel ----------------------------------------------------------------------------------


def _forged_version(version):
    parts = version.split(".")
    require(len(parts) == 3 and all(part.isdigit() for part in parts), f"cannot forge a newer version from {version!r}")
    return ".".join(parts[:2] + [str(int(parts[2]) + 1)])


def _copy_sources(context, destination):
    destination.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for item in ("pyproject.toml", "README.md", "LICENSE", "src"):
        source = context.repo / item
        if source.is_dir():
            shutil.copytree(source, destination / item, ignore=ignore)
        elif source.exists() or item != "LICENSE":  # LICENSE is named by license-files in pyproject.toml; a tree without one still builds
            shutil.copy(source, destination / item)


def _force_version(copy, old, new):
    init = copy / "src" / "hermes_second_brain" / "__init__.py"
    text = init.read_text(encoding="utf-8")
    marker = f'__version__ = "{old}"'
    if text.count(marker) != 1:
        raise Unavailable(f"cannot forge a wheel: {marker!r} is not in src/hermes_second_brain/__init__.py exactly once")
    init.write_text(text.replace(marker, f'__version__ = "{new}"'), encoding="utf-8")


def _build_forged(session):
    context = session.context
    require_build_toolchain(context)
    old = context.wheel_version()
    new = _forged_version(old)
    base = context.work_dir / "forged"
    copy, out = base / "tree", base / "out"
    _copy_sources(context, copy)
    _force_version(copy, old, new)
    out.mkdir()
    relax = [] if _recorded_version(context.environment)[:2] >= MINIMUM_PYTHON else ["--ignore-requires-python"]
    argv = [context.python, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index", *relax, "-w", str(out), str(copy)]
    env = context.child_environment(SOURCE_DATE_EPOCH=str(BUNDLE_EPOCH), PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK="1")
    result = session.execute(argv, cwd=base, env=env, timeout=BUILD_TIMEOUT_SECONDS, label="forged wheel build")
    wheels = sorted(out.glob("*.whl"))
    require(result.returncode == 0 and len(wheels) == 1,
            f"the forged {new} wheel could not be built from a temp copy with a complete toolchain (pip exit {result.returncode}): {session.tail(result.text)[-300:]}")
    return wheels[0], new


def forged_wheel(session):
    """A wheel of version old+1 built from a temp copy of the sources; never built in the repository. Cached per run."""
    context = session.context
    if "forged" not in context.cache:
        try:
            context.cache["forged"] = _build_forged(session)
        except (Unavailable, CheckFailure) as stopped:
            context.cache["forged"] = stopped
    cached = context.cache["forged"]
    if isinstance(cached, Exception):
        raise cached
    session.evidence["forged_wheel"] = {"name": cached[0].name, "sha256": _sha256_file(cached[0]), "version": cached[1]}
    return cached


# --- shared scenario steps -------------------------------------------------------------------------------------


def _install_own_wheel(session, what="install"):
    outcome = session.expect(session.installer(*session.install_args()), 0, result="installed", what=what)
    session.note(what, result="installed", warnings=outcome.warning_codes(), entry_path=session.redacted(str(outcome.document.get("entry_path"))))
    return outcome


def _installed_version(session, expected, what):
    outcome = session.installed("--version")
    printed = outcome.stdout.strip()
    require(outcome.exit_code == 0 and printed == f"second-brain {expected}",
            f"{what}: installed `second-brain --version` printed {session.redacted(printed)!r} (exit {outcome.exit_code}), expected 'second-brain {expected}'")


def _golden_hit(session, query):
    outcome = session.installed("search", "--json", "--", *query["query"])
    require(outcome.exit_code == 0 and isinstance(outcome.document, dict), f"search {query['id']}: exit {outcome.exit_code}")
    return outcome.document["results"]


def _resolve_citation_function(context):
    tests = str(context.repo / "tests")
    if tests not in sys.path:
        sys.path.insert(0, tests)
    from support.resolve_citation import resolve_citation

    return resolve_citation


def _check_query(session, query, resolve):
    hits = _golden_hit(session, query)
    if not query["expected_paths"]:
        require(hits == [], f"query {query['id']} should find nothing but found {len(hits)} hits")
        return 0
    require(hits, f"query {query['id']} found no hit")
    top = query["expected_top"]
    first = hits[0]
    require((first["source_path"], first["line_start"], first["line_end"]) == (top["source_path"], top["line_start"], top["line_end"]),
            f"query {query['id']}: top hit {first['source_path']}:{first['line_start']}-{first['line_end']} is not the expected one")
    for hit in hits:
        verdict = resolve(str(session.world.notes), hit).verdict
        require(verdict == "ok", f"query {query['id']}: citation of {hit['source_path']} resolved to {verdict}")
    return len(hits)


def _index_and_search(session):
    """Index the synthetic notes through the INSTALLED CLI and check every golden query and its citations."""
    indexed = session.installed("index", "--json")
    require(indexed.exit_code == 0 and indexed.document and indexed.document.get("ok") is True and indexed.document.get("notes", 0) > 0,
            f"installed `second-brain index` exit {indexed.exit_code}: {session.tail(indexed.stderr)[-200:]}")
    resolve = _resolve_citation_function(session.context)
    queries = load_golden_queries(session.context.fixture)
    cited = sum(_check_query(session, query, resolve) for query in queries)
    require(cited > 0, "no cited hit was returned by any golden query")
    session.note("index_and_search", notes=indexed.document["notes"], queries=len(queries), cited_hits=cited)
    return len(queries), cited


def _search_persimmon(session):
    hits = session.installed("search", "--json", "--", "persimmon")
    require(hits.exit_code == 0 and hits.document and hits.document["results"], "the indexed note is no longer found by the installed CLI")
    return hits.document["results"][0]["source_path"]


def _manifest_ids(world):
    manifest = world.manifest()
    return manifest["version_id"], manifest["previous_id"]


def _skill_bytes_equal(session, what):
    installed = session.world.skill_dir / "second-brain" / "SKILL.md"
    require(installed.is_file() and installed.read_bytes() == session.context.bundle_file("SKILL.md").read_bytes(),
            f"{what}: the installed SKILL.md differs from the bundle's SKILL.md")


def _status_clean(session, what):
    session.expect(session.installer(*session.status_args()), 0, result="unchanged", what=f"{what}: status")


# --- LG-FRESH --------------------------------------------------------------------------------------------------


NOT_PROVEN = "installation only - host skill loading is NOT proven"


def _observe_production_entry(session):
    """On CPython <3.12 the shipped entry must refuse with exit 3 and the version message; record exactly that."""
    context = session.context
    argv = [context.python, "-B", str(context.bundle_file("second-brain-installer.pyz")), "--help"]
    result = session.execute(argv, cwd=session.world.cwd, env=context.child_environment(world=session.world), timeout=CLI_TIMEOUT_SECONDS, label="production entry")
    message = session.redacted(result.stderr.strip())
    require(result.returncode == 3 and "requires CPython 3.12 or newer" in message,
            f"the production .pyz entry on this interpreter exited {result.returncode} with {message[:200]!r}; expected exit 3 and the CPython 3.12 message")
    session.note("production_entry_observed", exit_code=3, stderr=message)


def fresh_body(session):
    context = session.context
    version = context.wheel_version()
    if not context.production_entry:
        _observe_production_entry(session)
    outcome = _install_own_wheel(session)
    require("skill_installed_not_proof_of_host_loading" in outcome.warning_codes(), "the install did not carry the skill_installed_not_proof_of_host_loading warning")
    require(outcome.document.get("entry_path") == str(session.world.bin_dir / "second-brain"), "install reported an unexpected entry path")
    _installed_version(session, version, "fresh install")
    doctor = session.installed("doctor", "--json")
    require(doctor.exit_code == 0 and isinstance(doctor.document, dict), f"installed `second-brain doctor --json` exit {doctor.exit_code}")
    queries, cited = _index_and_search(session)
    _skill_bytes_equal(session, "fresh install")
    session.evidence["not_proven"] = NOT_PROVEN
    return f"installed {version} from the bundle; CLI version, doctor, index and {queries} golden queries ({cited} cited hits) through the installed CLI; SKILL.md bytes equal the bundle's; {NOT_PROVEN}"


def check_fresh(context):
    return run_check(context, CHECK_FRESH, fresh_body)


# --- LG-IDEMPOTENT and LG-DRYRUN ---------------------------------------------------------------------------------


def idempotent_body(session):
    _install_own_wheel(session)
    before = session.world.snapshot()
    session.expect(session.installer(*session.install_args()), 0, result="unchanged", what="repeat install")
    changes = snapshot_differences(before, session.world.snapshot())
    require(not changes, f"repeat install changed the tree: {'; '.join(changes[:5])}")
    session.expect(session.installer(*session.status_args()), 0, result="unchanged", what="status")
    changes = snapshot_differences(before, session.world.snapshot())
    require(not changes, f"status changed the tree: {'; '.join(changes[:5])}")
    session.note("snapshot", entries=len(before), changes=0)
    return f"repeat install is 'unchanged' (exit 0) and status is read-only; tree snapshot of {len(before)} entries (SHA-256, mode, mtime, size) equal"


def check_idempotent(context):
    return run_check(context, CHECK_IDEMPOTENT, idempotent_body)


def _dry_run(session, args, what, *, result, exit_code=0, code=None):
    before = session.world.snapshot()
    outcome = session.expect(session.installer(*args, label=what), exit_code, result=result, code=code, what=what)
    changes = snapshot_differences(before, session.world.snapshot())
    require(not changes, f"{what} changed the tree: {'; '.join(changes[:5])}")
    session.note(what, exit_code=exit_code, result=result, tree_changes=0)
    return outcome


def dryrun_body(session):
    forged, _ = forged_wheel(session)
    _dry_run(session, session.install_args(dry_run=True), "dry-run install", result="dry_run")
    _install_own_wheel(session)
    _dry_run(session, session.install_args(forged, dry_run=True), "dry-run upgrade", result="dry_run")
    _dry_run(session, session.root_args("rollback", "--dry-run"), "dry-run rollback with nothing to roll back to", result="refused", exit_code=3, code="no_rollback_target")
    _dry_run(session, session.root_args("uninstall", "--dry-run"), "dry-run uninstall", result="dry_run")
    _status_clean(session, "after the dry runs")
    return "dry-run install, upgrade, rollback (refused: nothing to roll back to) and uninstall each left the whole tree snapshot equal"


def check_dryrun(context):
    return run_check(context, CHECK_DRYRUN, dryrun_body)


# --- LG-NOCLOBBER ----------------------------------------------------------------------------------------------


def _foreign_file(path, text="user-owned, not the installer's\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _prefix_is_config_dir(world):
    world.prefix = world.config_dir


def _prefix_is_user_dir(world):
    world.prefix = world.top / "user-dir"
    _foreign_file(world.prefix / "notes.txt")


def _foreign_bin_target(world):
    _foreign_file(world.bin_dir / "second-brain")


def _foreign_skill_target(world):
    _foreign_file(world.skill_dir / "second-brain" / "SKILL.md")


REFUSAL_CASES = (
    ("prefix equal to the config dir", _prefix_is_config_dir, "root_overlaps_user_data"),
    ("prefix is a non-empty dir with a user file", _prefix_is_user_dir, "root_not_dedicated"),
    ("bin link target is a foreign file", _foreign_bin_target, "bin_target_foreign"),
    ("skill target is a foreign file", _foreign_skill_target, "skill_target_foreign"),
)


def _refusal_case(session, index, case):
    name, prepare, code = case
    world = _new_world(session.context, f"noclobber-case{index}")
    prepare(world)
    session.use_world(world)
    before = world.snapshot()
    outcome = session.expect(session.installer(*session.install_args(), label=name), 3, result="refused", code=code, what=name)
    changes = snapshot_differences(before, world.snapshot())
    require(not changes, f"{name}: the refusal changed the tree: {'; '.join(changes[:5])}")
    session.note(name, exit_code=3, error_code=outcome.error_code(), tree_changes=0)


def noclobber_body(session):
    forged, _ = forged_wheel(session)
    for index, case in enumerate(REFUSAL_CASES):
        _refusal_case(session, index, case)
    session.use_world(_new_world(session.context, "noclobber-lifecycle"))
    _install_own_wheel(session, "install")
    session.expect(session.installer(*session.install_args(forged)), 0, result="upgraded", what="upgrade")
    session.expect(session.installer(*session.root_args("rollback")), 0, result="rolled_back", what="rollback")
    session.expect(session.installer(*session.root_args("uninstall")), 0, result="uninstalled", what="uninstall")
    return (f"{len(REFUSAL_CASES)} unsafe targets refused with exit 3 and the whole tree unchanged; "
            f"install, upgrade, rollback and uninstall left the config, state and look-alike Hermes canary files identical after every step")


def check_noclobber(context):
    return run_check(context, CHECK_NOCLOBBER, noclobber_body)


# --- LG-UPGRADE ------------------------------------------------------------------------------------------------


def upgrade_body(session):
    context, world = session.context, session.world
    forged, new_version = forged_wheel(session)
    old_version = context.wheel_version()
    _install_own_wheel(session)
    session.expect(_installed_index(session), 0, what="index before the upgrade")
    old_id, _ = _manifest_ids(world)
    session.expect(session.installer(*session.install_args(forged)), 0, result="upgraded", what="upgrade")
    _installed_version(session, new_version, "after the upgrade")
    new_id, previous_id = _manifest_ids(world)
    require(new_id.startswith(f"{new_version}-") and previous_id == old_id, f"manifest after the upgrade: version_id {new_id!r}, previous_id {previous_id!r}, expected previous {old_id!r}")
    require((world.prefix / "versions" / old_id).is_dir(), "the previous version directory was not retained")
    _status_clean(session, "after the upgrade")
    require(_search_persimmon(session), "no hit after the upgrade")
    _skill_bytes_equal(session, "after the upgrade")
    session.expect(session.installer(*session.install_args(forged)), 0, result="unchanged", what="repeat of the upgrade")
    session.note("upgrade", from_version=old_version, to_version=new_version, previous_retained=True)
    return f"upgraded {old_version} to forged {new_version}; installed CLI prints the new version, previous version retained, status clean, indexed data still searchable, repeat is unchanged"


def _installed_index(session):
    return session.installed("index", "--json")


def check_upgrade(context):
    return run_check(context, CHECK_UPGRADE, upgrade_body)


# --- LG-INTERRUPT ----------------------------------------------------------------------------------------------

HARD_KILL_POINTS = ("after_journal", "after_current", "after_manifest")
DEBRIS_POINTS = ("after_lock", "after_version_built", "after_verify")


class Stash:
    """A copy of the whole world (links kept as links) so a run can be repeated from exactly the same state."""

    def __init__(self, world, where):
        self.world, self.where = world, Path(where)
        shutil.copytree(world.top, self.where, symlinks=True)

    def restore(self):
        shutil.rmtree(self.world.top)
        shutil.copytree(self.where, self.world.top, symlinks=True)


def _comparable(view):
    """pip records the staged wheel path of each run, so two runs never agree on these files byte for byte."""
    return {key for key in view if "direct_url" not in key and "RECORD" not in key}


def _settled_state(world, previous_view, new_view, point):
    view = world.view()
    if view == previous_view:
        return "previous"
    if _comparable(view) == _comparable(new_view):
        return "new"
    extra, missing = sorted(set(view) - set(previous_view) - set(new_view)), sorted((set(previous_view) | set(new_view)) - set(view))
    raise CheckFailure(f"killed at {point}: after recover the tree is neither the whole previous nor the whole new state; "
                       f"only in result: {extra[:3]}; missing: {missing[:3]}")


def _assert_clean_root(world, point):
    require(not (world.prefix / "journal.json").exists(), f"killed at {point}: journal.json is still there")
    tmp = world.prefix / "tmp"
    require(not tmp.exists() or not any(tmp.iterdir()), f"killed at {point}: staging debris is left under tmp/")
    manifest = world.manifest()
    retained = {manifest["version_id"], manifest["previous_id"]}
    versions = {entry.name for entry in (world.prefix / "versions").iterdir()}
    require(versions <= retained, f"killed at {point}: version directories outside the manifest: {sorted(versions - retained)}")


def _hard_kill(session, forged, stash, previous_view, new_view, point, versions):
    world = session.world
    stash.restore()
    killed = session.installer(*session.install_args(forged), crash_at=point, label=f"install killed at {point}")
    require(killed.exit_code == KILL_EXIT, f"killed at {point}: exit {killed.exit_code}, expected {KILL_EXIT}")
    require((world.prefix / "journal.json").exists(), f"killed at {point}: no journal.json while a transaction was in flight")
    session.expect(session.installer(*session.status_args(), label=f"status after kill at {point}"), 5, what=f"status after the kill at {point}")
    session.expect(session.installer(*session.root_args("recover"), label=f"recover after {point}"), 0, result="recovered", what=f"recover after {point}")
    _status_clean(session, f"after recover ({point})")
    state = _settled_state(world, previous_view, new_view, point)
    _assert_clean_root(world, point)
    _installed_version(session, versions[state], f"after recover ({point})")
    before = world.snapshot()
    session.expect(session.installer(*session.root_args("recover"), label=f"second recover after {point}"), 0, result="unchanged", what="second recover")
    require(not snapshot_differences(before, world.snapshot()), f"killed at {point}: a second recover changed the tree")
    session.note(f"kill at {point}", crash_exit=KILL_EXIT, status_exit_before_recover=5, recover="recovered", state_after_recover=state)
    return state


def _debris_point(session, forged, stash, point):
    world = session.world
    stash.restore()
    killed = session.installer(*session.install_args(forged), crash_at=point, label=f"install killed at {point}")
    require(killed.exit_code == KILL_EXIT, f"killed at {point}: exit {killed.exit_code}, expected {KILL_EXIT}")
    journal = (world.prefix / "journal.json").exists()
    status = session.installer(*session.status_args(), label=f"status after kill at {point}")
    again = session.expect(session.installer(*session.install_args(forged), label=f"install after kill at {point}"), 0, result="upgraded", what=f"the next install after a kill at {point}")
    _status_clean(session, f"after the next install ({point})")
    _assert_clean_root(world, point)
    session.note(f"kill at {point} (observed, not judged)", journal_present=journal, status_exit=status.exit_code, next_install=again.result())


def interrupt_body(session):
    context, world = session.context, session.world
    forged, new_version = forged_wheel(session)
    old_version = context.wheel_version()
    _install_own_wheel(session)
    session.expect(_installed_index(session), 0, what="index before the kills")
    stash = Stash(world, context.work_dir / "stash-interrupt")
    previous_view = world.view()
    session.expect(session.installer(*session.install_args(forged), label="reference upgrade"), 0, result="upgraded", what="reference upgrade")
    new_view = world.view()
    versions = {"previous": old_version, "new": new_version}
    states = {point: _hard_kill(session, forged, stash, previous_view, new_view, point, versions) for point in HARD_KILL_POINTS}
    for point in DEBRIS_POINTS:
        _debris_point(session, forged, stash, point)
    session.evidence["states_after_recover"] = states
    session.evidence["claim"] = "process death (os._exit 137) only; no power-loss claim"
    return (f"killed an upgrade with os._exit({KILL_EXIT}) at {', '.join(HARD_KILL_POINTS)}: status exit 5, recover gives the whole previous or the whole new state "
            f"({states}); debris points {', '.join(DEBRIS_POINTS)} observed and repaired by the next install; process death only, no power-loss claim")


def check_interrupt(context):
    return run_check(context, CHECK_INTERRUPT, interrupt_body)


# --- LG-ROLLBACK -----------------------------------------------------------------------------------------------


def rollback_body(session):
    context, world = session.context, session.world
    forged, new_version = forged_wheel(session)
    old_version = context.wheel_version()
    _install_own_wheel(session)
    session.expect(_installed_index(session), 0, what="index before the upgrade")
    old_id, _ = _manifest_ids(world)
    view_before = world.view()
    session.expect(session.installer(*session.install_args(forged)), 0, result="upgraded", what="upgrade")
    new_id, _ = _manifest_ids(world)
    session.expect(session.installer(*session.root_args("rollback")), 0, result="rolled_back", what="rollback")
    _installed_version(session, old_version, "after the rollback")
    version_id, previous_id = _manifest_ids(world)
    require((version_id, previous_id) == (old_id, None), f"manifest after the rollback: version_id {version_id!r}, previous_id {previous_id!r}; expected {old_id!r} and null")
    require(not (world.prefix / "versions" / new_id).exists(), "the version rolled back from was not pruned")
    _status_clean(session, "after the rollback")
    _skill_bytes_equal(session, "after the rollback")
    require(_search_persimmon(session), "no hit after the rollback")
    second = session.expect(session.installer(*session.root_args("rollback"), label="second rollback"), 3, result="refused", code="no_rollback_target", what="second rollback")
    session.note("rollback", restored_version=old_version, rolled_back_from=new_version, previous_id_after=None,
                 view_equals_view_before_the_upgrade=world.view() == view_before, second_rollback=second.error_code())
    return f"rolled {new_version} back to {old_version}: installed CLI prints the old version, manifest previous_id null, user data and sentinels intact, a second rollback is refused (no_rollback_target)"


def check_rollback(context):
    return run_check(context, CHECK_ROLLBACK, rollback_body)


# --- LG-UNINSTALL ----------------------------------------------------------------------------------------------


def _assert_user_data_left(world, what):
    other = [entry.name for entry in world.state_dir.iterdir() if entry.name != "USER_SENTINEL_STATE.txt"]
    require(other, f"{what}: the index in the state dir is gone")
    require((world.config_dir / "config.toml").is_file(), f"{what}: the user's config.toml is gone")


def _clean_uninstall(session):
    world = session.world
    _install_own_wheel(session)
    session.expect(_installed_index(session), 0, what="index before the uninstall")
    session.expect(session.installer(*session.root_args("uninstall")), 0, result="uninstalled", what="uninstall")
    for gone in (world.prefix, world.bin_dir / "second-brain", world.skill_dir / "second-brain"):
        require(not os.path.lexists(gone), f"uninstall left {gone.name} behind")
    _assert_user_data_left(world, "clean uninstall")
    session.expect(session.installer(*session.root_args("uninstall"), label="second uninstall"), 0, result="unchanged", what="second uninstall")


def _modified_uninstall(session):
    world = session.world
    _install_own_wheel(session)
    session.expect(_installed_index(session), 0, what="index before the uninstall")
    idea = world.prefix / "idea.md"
    _foreign_file(idea, "a note the user put into the install root\n")
    skill = world.skill_dir / "second-brain" / "SKILL.md"
    skill.write_bytes(skill.read_bytes() + b"\nedited by the user\n")
    kept = {"idea": idea.read_bytes(), "skill": skill.read_bytes()}
    outcome = session.expect(session.installer(*session.root_args("uninstall")), 0, result="uninstalled", what="uninstall with user changes")
    preserved = {entry["path"] for entry in outcome.document["preserved"]}
    require({str(idea), str(skill)} <= preserved, f"uninstall did not report the user's files as preserved: {sorted(preserved)}")
    require(idea.read_bytes() == kept["idea"] and skill.read_bytes() == kept["skill"], "a user-modified file was changed by the uninstall")
    for gone in (world.bin_dir / "second-brain", world.prefix / "current", world.prefix / "versions", world.prefix / "manifest.json"):
        require(not os.path.lexists(gone), f"uninstall left {gone.name} behind")
    _assert_user_data_left(world, "uninstall with user changes")
    session.expect(session.installer(*session.root_args("uninstall"), label="second uninstall"), 0, result="unchanged", what="second uninstall")


def uninstall_body(session):
    _clean_uninstall(session)
    session.use_world(_new_world(session.context, "uninstall-modified"))
    _modified_uninstall(session)
    return ("uninstall removed the bin link, skill, current, versions and manifest and the empty root; user config, state and look-alike Hermes canary files stayed identical; "
            "a user-modified SKILL.md and a user file in the root were preserved and reported; a repeated uninstall is unchanged")


def check_uninstall(context):
    return run_check(context, CHECK_UNINSTALL, uninstall_body)


# --- LG-UNIT ---------------------------------------------------------------------------------------------------


def _skip_listing(session, summary):
    return [{"test": skipped.test_id, "reason": session.redacted(skipped.reason)} for skipped in summary.skips]


_FOOTER = re.compile(r"^(?:OK|FAILED) \((?P<parts>.*)\)$")
_FOOTER_SKIPS = re.compile(r"(?:^|, )skipped=(?P<count>\d+)(?:,|$)")


def footer_skip_count(text):
    """The skip count the unittest footer itself states (OK (skipped=N) / FAILED (..., skipped=N)); 0 when it names none.

    The per-test listing comes from a line parser; this number is the independent control that lets the check notice a
    skip the parser did not list.
    """
    for line in reversed(text.splitlines()):
        footer = _FOOTER.match(line)
        if footer:
            skips = _FOOTER_SKIPS.search(footer.group("parts"))
            return int(skips.group("count")) if skips else 0
    return 0


def unit_body(session):
    context = session.context
    argv = [context.python, "-B", "-W", "error", "-m", "unittest", "discover", "-s", "tests", "-v"]
    env = context.child_environment(PYTHONPATH=str(context.repo / "src"))
    result = session.execute(argv, cwd=context.repo, env=env, timeout=UNIT_TIMEOUT_SECONDS, label="unit suite")
    summary = parse_unittest_output(result.text)
    lifecycle = sum(1 for outcome in summary.outcomes if outcome.test_id.startswith("lifecycle."))
    session.evidence.update({
        "exit_code": result.returncode, "tests_run": summary.tests_run, "unittest_result": summary.result,
        "lifecycle_tests_seen": lifecycle, "skipped": _skip_listing(session, summary), "skipped_count": footer_skip_count(result.text),
    })
    problem = ""
    if result.returncode != 0:
        problem = f"exit status {result.returncode}"
    elif summary.result != "ok":
        problem = f"unittest result was {summary.result}"
    elif not summary.tests_run:
        problem = "discovered 0 tests"
    elif lifecycle < 1:
        problem = "no test of tests/lifecycle was seen in the run"
    elif len(summary.skips) != session.evidence["skipped_count"]:
        problem = f"skip list incomplete: listed {len(summary.skips)} of {session.evidence['skipped_count']}"
    if problem:
        session.evidence["output_tail"] = session.tail(result.text)
        raise CheckFailure(f"{problem}; PYTHONPATH=<repo>/src {_text(argv[1:])}")
    return f"{summary.tests_run} tests ran ({lifecycle} under tests/lifecycle), no failures or errors, {len(summary.skips)} skipped (listed in evidence)"


def check_unit(context):
    return run_check(context, CHECK_UNIT, unit_body, with_world=False)


# --- LG-P1FROZEN -----------------------------------------------------------------------------------------------

BASELINE_RELATIVE = "docs/lifecycle/P1_BASELINE.sha256"
_BASELINE_LINE = re.compile(r"^([0-9a-f]{64})  (\S.*)$")


def _baseline_entries(text):
    entries = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = _BASELINE_LINE.match(line)
        if not match:
            raise CheckFailure(f"{BASELINE_RELATIVE} line {number} is not '<sha256>  <path>'")
        entries.append((match.group(2), match.group(1)))
    return entries


def p1frozen_body(session):
    context = session.context
    baseline = context.repo / BASELINE_RELATIVE
    if not baseline.is_file():
        raise Skipped(f"{BASELINE_RELATIVE} is absent (for example an extracted copy of the sources); the P1 files cannot be checked here")
    entries = _baseline_entries(baseline.read_text(encoding="utf-8"))
    require(entries, f"{BASELINE_RELATIVE} lists no files")
    problems = []
    for relative, digest in entries:
        path = context.repo / relative
        if not path.is_file():
            problems.append(f"missing {relative}")
        elif _sha256_file(path) != digest:
            problems.append(f"changed {relative}")
    env = context.child_environment()
    if shutil.which("sha256sum", path=env["PATH"]):
        argv = ["sha256sum", "--quiet", "-c", BASELINE_RELATIVE]
        tool = session.execute(argv, cwd=context.repo, env=env, timeout=CLI_TIMEOUT_SECONDS, label="sha256sum baseline")
        session.note("platform_tool", exit_code=tool.returncode, output=session.tail(tool.text))
        if tool.returncode != 0 or tool.text.strip():
            problems.append(f"sha256sum --quiet -c exited {tool.returncode}")
    session.evidence["entries"] = len(entries)
    require(not problems, f"P1 baseline differs: {'; '.join(problems[:5])}")
    return f"{len(entries)} P1 files match {BASELINE_RELATIVE} (checked in Python{' and with sha256sum' if shutil.which('sha256sum', path=env['PATH']) else ''})"


def check_p1frozen(context):
    return run_check(context, CHECK_P1FROZEN, p1frozen_body, with_world=False)


# --- LG-IMMUTABLE ----------------------------------------------------------------------------------------------


def _without_git(rows):
    return [row for row in rows if row[0] != ".git" and not row[0].startswith(".git/")]


def repo_snapshot(repo):
    return _without_git(snapshot_tree(repo))


def immutable_body(session):
    context = session.context
    pairs = [("fixture", context.fixture_snapshot_before, snapshot_tree(context.fixture)),
             ("repository", context.repo_snapshot_before, repo_snapshot(context.repo))]
    if context.bundle_is_given:
        pairs.append(("given bundle", context.bundle_snapshot_before, snapshot_tree(context.bundle_dir)))
    problems, counts = [], {}
    for name, before, after in pairs:
        require(before is not None, f"no snapshot of the {name} was taken before the run")
        changes = snapshot_differences(before, after)
        counts[name] = len(before)
        problems += [f"{name}: {change}" for change in changes]
    session.evidence["entries"] = counts
    require(not problems, f"changed during the run: {'; '.join(problems[:5])}")
    return "unchanged (listing, SHA-256, mode, mtime, size): " + ", ".join(f"{name} {count} entries" for name, count in counts.items())


def check_immutable(context):
    return run_check(context, CHECK_IMMUTABLE, immutable_body, with_world=False)


CHECKS = (
    (CHECK_ENV, check_env), (CHECK_BUNDLE, check_bundle), (CHECK_FRESH, check_fresh), (CHECK_IDEMPOTENT, check_idempotent),
    (CHECK_DRYRUN, check_dryrun), (CHECK_NOCLOBBER, check_noclobber), (CHECK_UPGRADE, check_upgrade),
    (CHECK_INTERRUPT, check_interrupt), (CHECK_ROLLBACK, check_rollback), (CHECK_UNINSTALL, check_uninstall),
    (CHECK_UNIT, check_unit), (CHECK_P1FROZEN, check_p1frozen), (CHECK_IMMUTABLE, check_immutable),
)


def run_checks(context, checks):
    """Run every check; one that raises is a failure with the error named, never a silent skip or pass."""
    results = []
    for check_id, check in checks:
        try:
            results.append(check(context))
        except Exception as error:  # a crashing check must surface as a failure of that check
            results.append(CheckResult(check_id, FAIL, f"harness error: {type(error).__name__}: {error}"))
    return results


# --- report ----------------------------------------------------------------------------------------------------


def _check_entry(check_id, check):
    if check is None:
        return {"id": check_id, "title": CHECK_TITLES[check_id], "status": NOT_RUN, "reason": "not run", "commands": [],
                "evidence": {}, "duration_seconds": 0.0}
    return {"id": check_id, "title": CHECK_TITLES.get(check_id, check_id), "status": check.status, "reason": check.reason,
            "commands": list(check.commands), "evidence": check.evidence, "duration_seconds": round(check.duration_seconds, 3)}


def build_report(environment, check_results, verdict, generated_utc, run_facts):
    by_id = {check.id: check for check in check_results}
    extra = [check.id for check in check_results if check.id not in CHECK_IDS]
    bundle = by_id[CHECK_BUNDLE].evidence.get("bundle_sha256") if CHECK_BUNDLE in by_id else None
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "support_claim": SUPPORT_CLAIM,
        "verdict": verdict.verdict,
        "verdict_reasons": list(verdict.reasons),
        "generated_utc": generated_utc,
        "environment": environment,
        "run": run_facts,
        "bundle_sha256": bundle,
        "checks": [_check_entry(check_id, by_id.get(check_id)) for check_id in (*CHECK_IDS, *extra)],
        "not_checked_by_harness": list(NOT_CHECKED_BY_HARNESS),
    }


def _markdown_check(check):
    lines = [f"### {check['id']} - {check['status']}", "", f"- {check['title']}", f"- reason: {check['reason']}",
             f"- duration: {check['duration_seconds']} s"]
    lines += [f"- command: `{command}`" for command in check["commands"]]
    for skipped in check["evidence"].get("skipped", []):
        lines.append(f"- skipped test: {skipped['test']}: {skipped['reason']}")
    for step in check["evidence"].get("steps", []):
        lines.append(f"- step: {json.dumps(step, ensure_ascii=False)[:400]}")
    tail = check["evidence"].get("output_tail")
    if tail:
        lines += ["", "```", tail.rstrip(), "```"]
    return lines + [""]


def render_markdown(report):
    lines = ["# P2 lifecycle gate report", "", f"Verdict: {report['verdict']}", "", f"support_claim: {report['support_claim']}", "",
             f"Generated (UTC): {report['generated_utc']}", ""]
    if report["verdict_reasons"]:
        lines += ["Why it is not PASS:", ""] + [f"- {reason}" for reason in report["verdict_reasons"]] + [""]
    lines += ["## Environment", ""] + [f"- {key}: {value}" for key, value in report["environment"].items()] + ["", "## Run", ""]
    lines += [f"- {key}: {value}" for key, value in report["run"].items()] + ["", "## Checks", ""]
    lines += ["| check | status | reason |", "| --- | --- | --- |"]
    lines += [f"| {c['id']} | {c['status']} | {c['reason'].replace('|', '/')[:300]} |" for c in report["checks"]] + [""]
    if report["bundle_sha256"]:
        lines += ["## Bundle SHA-256", ""] + [f"- {name}: {digest}" for name, digest in report["bundle_sha256"].items()] + [""]
    for check in report["checks"]:
        lines += _markdown_check(check)
    return "\n".join(lines + ["## Not checked by this harness", ""] + [f"- {item}" for item in report["not_checked_by_harness"]] + [""])


def write_reports(out_dir, report):
    out_dir = Path(out_dir)
    (out_dir / REPORT_JSON_NAME).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / REPORT_MARKDOWN_NAME).write_text(render_markdown(report), encoding="utf-8")


# --- refusing unsafe arguments -----------------------------------------------------------------------------------


def _is_inside(path, directory):
    return path == directory or directory in path.parents


def _require_synthetic_fixture(fixture):
    if not fixture.is_dir():
        raise Refusal(f"--source-fixture {fixture} is not a directory")
    try:
        marker_is_file = stat.S_ISREG(os.lstat(fixture / MARKER_NAME).st_mode)
    except OSError:
        marker_is_file = False
    if not marker_is_file:
        raise Refusal(f"--source-fixture {fixture} has no {MARKER_NAME} marker file; refusing anything that is not marked synthetic")
    if not (fixture / "notes").is_dir() or not (fixture / "golden_queries.json").is_file():
        raise Refusal(f"--source-fixture {fixture} needs a notes/ directory and golden_queries.json")


def validate_paths(repo, out, fixture):
    """Resolve and check --out and --source-fixture; returns (out, fixture) or raises Refusal."""
    repo, out, fixture = (Path(os.path.realpath(path)) for path in (repo, out, fixture))
    _require_synthetic_fixture(fixture)
    if _is_inside(out, repo):
        raise Refusal(f"--out {out} is inside the repository tree; reports are written elsewhere")
    if _is_inside(out, fixture):
        raise Refusal(f"--out {out} is inside the source fixture; the fixture is never written")
    if out.exists() and not out.is_dir():
        raise Refusal(f"--out {out} exists and is not a directory")
    return out, fixture


def _refuse_overlap(out, work_dir):
    if _is_inside(out, work_dir) or _is_inside(work_dir, out):
        raise Refusal(f"--out {out} overlaps the harness's temporary work directory; use a dedicated directory")


def _resolve_interpreter(option, environ):
    if option is None:
        return sys.executable
    found = shutil.which(option, path=environ.get("PATH", os.defpath)) if os.sep not in option else option
    if not found or not os.path.isfile(found) or not os.access(found, os.X_OK):
        raise Refusal(f"--interpreter {option} is not an executable file")
    return os.path.abspath(found)


def _resolve_bundle(option):
    if option is None:
        return None
    bundle = Path(os.path.realpath(option))
    if not bundle.is_dir():
        raise Refusal(f"--bundle {option} is not a directory")
    return bundle


# --- the gate --------------------------------------------------------------------------------------------------


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal(message)


def _parse_arguments(argv, default_fixture):
    parser = _ArgumentParser(prog="lifecycle_gate.py", description="P2 lifecycle quality-gate evidence harness")
    parser.add_argument("--out", required=True, help="directory that receives lifecycle_gate_report.json and .md (outside the repository)")
    parser.add_argument("--bundle", help="use this bundle directory instead of building one")
    parser.add_argument("--source-fixture", default=str(default_fixture), help="synthetic fixture directory (needs SYNTHETIC_FIXTURE)")
    parser.add_argument("--interpreter", help="run every child (and take the environment facts) under this interpreter")
    parser.add_argument("--keep-temp", action="store_true", help="keep the harness's temporary tree")
    return parser.parse_args(argv)


def _refuse_if_recursive(environ):
    if ACTIVE_VARIABLE in environ:
        raise Refusal(f"{ACTIVE_VARIABLE} is set: the harness is already running (it must not run itself recursively)")


def _temporary_base(repo, environ):
    base = Path(os.path.realpath(environ.get("TMPDIR") or tempfile.gettempdir()))
    if _is_inside(base, Path(os.path.realpath(repo))):
        raise Refusal(f"the temporary directory {base} is inside the repository; set TMPDIR elsewhere")
    return base


def probe_environment(context):
    """Ask the interpreter that will run the children for its own facts (path-free)."""
    probe = context.work_dir / "probe.py"
    probe.write_text(PROBE_SOURCE, encoding="utf-8")
    argv = [context.python, "-I", "-B", str(probe)]
    result = context.run(argv, cwd=str(context.work_dir), env=context.child_environment(), timeout=PROBE_TIMEOUT_SECONDS)
    context.cache["probe_command"] = "<python> -I -B <work>/probe.py"
    try:
        facts = json.loads(result.stdout)
        return describe_environment(facts)
    except (ValueError, KeyError, TypeError):
        raise Refusal(f"the interpreter could not report its facts (exit {result.returncode}): {_tail(result.text)[-200:]}") from None


def _run_label(environment):
    """One path-free label per interpreter x OS x arch row, so separate runs on one host stay separate."""
    parts = (environment["python_implementation"], environment["python_version"], environment["system"], environment["machine"])
    return "-".join(part.lower().replace(" ", "_") for part in parts)


def _run_facts(context, arguments):
    return {
        "run_label": _run_label(context.environment),
        "harness_python": ".".join(str(part) for part in sys.version_info[:3]),
        "interpreter_option_used": arguments.interpreter is not None,
        "installer_entry_for_lifecycle_checks": "production .pyz" if context.production_entry else "test-only relaxed runner (sandbox-relaxed)",
        "bundle_given": context.bundle_is_given,
        "support_claim": SUPPORT_CLAIM,
    }


def _gate(arguments, repo, environ, run, checks, environment, stderr):
    out, fixture = validate_paths(repo, Path(arguments.out), Path(arguments.source_fixture))
    bundle = _resolve_bundle(arguments.bundle)
    if bundle is not None and (_is_inside(out, bundle) or _is_inside(bundle, out)):
        raise Refusal(f"--out {out} and --bundle {bundle} overlap; the bundle is never written")
    python = _resolve_interpreter(arguments.interpreter, environ)
    temp_base = _temporary_base(repo, environ)
    work_dir = Path(os.path.realpath(tempfile.mkdtemp(prefix="lg-", dir=temp_base)))
    try:
        _refuse_overlap(out, work_dir)
        context = GateContext(
            repo=Path(os.path.realpath(repo)), fixture=fixture, work_dir=work_dir, python=python, environment={},
            base_environment=dict(environ), run=run, bundle_dir=bundle, bundle_is_given=bundle is not None,
        )
        context.environment = environment or probe_environment(context)
        context.fixture_snapshot_before = snapshot_tree(fixture)
        context.repo_snapshot_before = repo_snapshot(context.repo)
        context.bundle_snapshot_before = snapshot_tree(bundle) if bundle else None
        results = run_checks(context, checks)
        run_facts = _run_facts(context, arguments)
    finally:
        if arguments.keep_temp:
            print(f"lifecycle gate: temporary tree kept at {work_dir}", file=stderr)
        else:
            shutil.rmtree(work_dir, ignore_errors=True)
    verdict = compute_verdict(results, context.environment)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = build_report(context.environment, results, verdict, generated, run_facts)
    out.mkdir(parents=True, exist_ok=True)
    write_reports(out, report)
    return report, out


def _summary_lines(report, out):
    lines = [f"lifecycle gate verdict: {report['verdict']} (support_claim: {report['support_claim']})"]
    lines += [f"  - {reason}" for reason in report["verdict_reasons"]]
    lines += [f"report: {out / REPORT_JSON_NAME}", f"report: {out / REPORT_MARKDOWN_NAME}"]
    return lines


def main(argv=None, *, environ=None, run=subprocess_runner, checks=CHECKS, environment=None, stdout=None, stderr=None, repo=REPO):
    argv = sys.argv[1:] if argv is None else argv
    environ = os.environ if environ is None else environ
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    try:
        _refuse_if_recursive(environ)
        arguments = _parse_arguments(argv, Path(repo) / "tests" / "fixtures" / "golden")
        report, out = _gate(arguments, repo, environ, run, checks, environment, stderr)
    except Refusal as refusal:
        print(f"lifecycle_gate: refused: {refusal}", file=stderr)
        return EXIT_REFUSED
    except Exception as error:  # a harness fault outside every check: no verdict, no report, never exit 1 (= FAIL)
        print(f"lifecycle_gate: error: {type(error).__name__}: {error}", file=stderr)
        return EXIT_REFUSED
    print("\n".join(_summary_lines(report, out)), file=stdout)
    return EXIT_CODES[report["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
