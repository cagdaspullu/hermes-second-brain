"""P1 quality-gate evidence harness (stdlib only; an outer-layer tool, not part of the wheel).

It gathers machine-readable evidence for every element of the P1 quality gate on whichever interpreter runs it and
writes quality_gate_report.json and quality_gate_report.md to --out only. It never fabricates a pass.

PASS needs every required check to pass, none skipped, and CPython >= 3.12 with FTS5 (environment_ok). Any
failing check is FAIL. Everything else (a skipped or not-run check, an environment that is not evidence) is
INCOMPLETE and the report lists each unsatisfied item.

The harness drives the product black-box through its module entry point (and, for the clean install, the venv's
own interpreter and script). It imports only dump_logical_index and the test helper resolve_citation.
Exit status: 0 PASS, 1 FAIL, 3 INCOMPLETE, 2 refused (bad arguments, unsafe paths, recursion).
"""

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

REPORT_SCHEMA_VERSION = 1
MINIMUM_PYTHON = (3, 12)
NOT_EVIDENCE_REASON = "not CPython >=3.12 evidence"
FTS5_MISSING_REASON = "FTS5 not available"

PASS, FAIL, SKIP = "pass", "fail", "skip"
STATUSES = (PASS, FAIL, SKIP)
VERDICT_PASS, VERDICT_FAIL, VERDICT_INCOMPLETE = "PASS", "FAIL", "INCOMPLETE"

CHECK_ENV = "QG-ENV"
CHECK_INSTALL = "QG-INSTALL"
CHECK_REBUILD = "QG-REBUILD"
CHECK_MUTATE = "QG-MUTATE"
CHECK_CITATIONS = "QG-CITATIONS"
CHECK_IMMUTABLE = "QG-IMMUTABLE"
CHECK_SECURITY = "QG-SECURITY"
CHECK_UNIT = "QG-UNIT"
CHECK_ADAPTER = "QG-ADAPTER"
CHECK_IDS = (
    CHECK_ENV, CHECK_INSTALL, CHECK_REBUILD, CHECK_MUTATE, CHECK_CITATIONS,
    CHECK_IMMUTABLE, CHECK_SECURITY, CHECK_UNIT, CHECK_ADAPTER,
)


@dataclass(frozen=True)
class CheckResult:
    """One check's evidence: status, why, the exact command(s), a JSON-able detail and the duration."""

    id: str
    status: str
    reason: str
    command: str = ""
    detail: dict = field(default_factory=dict)
    duration_seconds: float = 0.0


@dataclass(frozen=True)
class Verdict:
    verdict: str
    reasons: tuple


# --- environment -------------------------------------------------------------------------------------------


def _environment_problem(version, implementation, fts5_available):
    """Why this interpreter is not evidence for the gate, or an empty string when it is."""
    if implementation != "CPython" or tuple(version[:2]) < MINIMUM_PYTHON:
        return NOT_EVIDENCE_REASON
    if fts5_available is not True:
        return FTS5_MISSING_REASON
    return ""


def describe_environment(version, implementation, sqlite_version, platform_text, fts5_available):
    problem = _environment_problem(version, implementation, fts5_available)
    return {
        "python_version": ".".join(str(part) for part in version[:3]),
        "python_implementation": implementation,
        "sqlite_version": sqlite_version,
        "platform": platform_text,
        "fts5_available": fts5_available,
        "environment_ok": problem == "",
        "environment_reason": problem,
    }


def _recorded_version(environment):
    try:
        return tuple(int(part) for part in environment["python_version"].split("."))
    except (KeyError, AttributeError, ValueError):
        return (0,)


def _environment_reasons(environment):
    """Reasons the environment cannot back a PASS, derived from the recorded facts and not only the ok flag."""
    problem = _environment_problem(
        _recorded_version(environment), environment.get("python_implementation"), environment.get("fts5_available")
    )
    if problem == "" and environment.get("environment_ok") is not True:
        problem = environment.get("environment_reason") or "environment not confirmed"
    return (f"environment: {problem}",) if problem else ()


# --- verdict -----------------------------------------------------------------------------------------------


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
    return ""


def compute_verdict(check_results, environment):
    """PASS only when every required check passed and the environment is evidence; FAIL beats INCOMPLETE."""
    by_id = _index_by_id(check_results)
    failures = tuple(f"{c.id}: failed - {c.reason}" for c in by_id.values() if c.status == FAIL)
    if failures:
        return Verdict(VERDICT_FAIL, failures)
    unsatisfied = tuple(
        reason for check_id in CHECK_IDS if (reason := _unsatisfied_reason(check_id, by_id.get(check_id)))
    )
    reasons = unsatisfied + _environment_reasons(environment)
    return Verdict(VERDICT_INCOMPLETE if reasons else VERDICT_PASS, reasons)


# --- running commands --------------------------------------------------------------------------------------

ACTIVE_VARIABLE = "SECOND_BRAIN_QG_ACTIVE"
RO_SOURCE_VARIABLE = "SECOND_BRAIN_TEST_RO_SOURCE"
SUBSET_TIMEOUT_SECONDS = 1800
CLI_TIMEOUT_SECONDS = 300
OUTPUT_TAIL_CHARS = 3000


@dataclass(frozen=True)
class CommandResult:
    argv: list
    returncode: object
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False

    @property
    def text(self):
        return self.stdout + "\n" + self.stderr


def _as_text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def subprocess_runner(argv, *, cwd, env, timeout):
    """The real command runner: no shell, no stdin, bounded time, output captured as text."""
    started = time.monotonic()
    try:
        completed = subprocess.run(
            argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as expired:
        elapsed = time.monotonic() - started
        return CommandResult(list(argv), None, _as_text(expired.stdout), _as_text(expired.stderr), elapsed, True)
    elapsed = time.monotonic() - started
    return CommandResult(list(argv), completed.returncode, _as_text(completed.stdout), _as_text(completed.stderr), elapsed)


@dataclass
class GateContext:
    """Everything a check needs: where things are, how to run commands and which interpreter is running them."""

    repo: Path
    fixture: Path
    work_dir: Path
    run: object = subprocess_runner
    python: str = sys.executable
    python_version: tuple = tuple(sys.version_info[:3])
    wheel: object = None
    base_environment: object = None
    environment: dict = field(default_factory=dict)
    fixture_snapshot_before: object = None
    cache: dict = field(default_factory=dict)

    def child_environment(self, **extra):
        base = os.environ if self.base_environment is None else self.base_environment
        return child_environment(self.repo, base, **extra)

    def mutation_trace(self):
        """The add/update/delete/rename scenario, run once and shared by the checks that judge different parts of it."""
        if "mutation_trace" not in self.cache:
            try:
                self.cache["mutation_trace"] = build_mutation_trace(self)
            except ScenarioError as error:
                self.cache["mutation_trace"] = error
        trace = self.cache["mutation_trace"]
        if isinstance(trace, ScenarioError):
            raise trace
        return trace


def child_environment(repo, base_environment, **extra):
    """The environment of every child run: product source on PYTHONPATH, no bytecode, recursion guard on."""
    env = {key: value for key, value in base_environment.items() if key not in ("PYTHONPATH", "PYTHONHOME", "SECOND_BRAIN_CONFIG")}
    env.update({"PYTHONPATH": str(Path(repo) / "src"), "PYTHONDONTWRITEBYTECODE": "1", ACTIVE_VARIABLE: "1"})
    env.update(extra)
    return env


def _command_text(argv, *prefix):
    return " ".join([*prefix, shlex.join(argv)])


# --- reading unittest output -------------------------------------------------------------------------------


class TestOutcome(NamedTuple):
    test_id: str
    status: str
    reason: str = ""

    __test__ = False  # not a test case, whatever the name suggests


@dataclass(frozen=True)
class UnittestSummary:
    tests_run: object
    result: str
    outcomes: tuple

    @property
    def skips(self):
        return tuple(outcome for outcome in self.outcomes if outcome.status == "skipped")


_ID_ONLY = re.compile(r"^\S+ \((?P<id>[\w.]+)\)$")
_ID_AND_REST = re.compile(r"^\S+ \((?P<id>[\w.]+)\) \.\.\. (?P<rest>.*)$")
_DOC_AND_REST = re.compile(r"^.* \.\.\. (?P<rest>.*)$")
_SKIPPED = re.compile(r"^skipped '(?P<reason>.*)'$")
_PLAIN_STATUSES = ("ok", "FAIL", "ERROR", "expected failure", "unexpected success")
_RAN = re.compile(r"^Ran (?P<count>\d+) tests? in ")
_OK_LINE = re.compile(r"^OK(?: \(.*\))?$")
_FAILED_LINE = re.compile(r"^FAILED \(.*\)$")


def _status_of(rest):
    if rest in _PLAIN_STATUSES:
        return rest, ""
    skipped = _SKIPPED.match(rest)
    return ("skipped", skipped.group("reason")) if skipped else None


def _outcomes(lines):
    found, pending = [], None
    for line in lines:
        headed = _ID_AND_REST.match(line)
        documented = _DOC_AND_REST.match(line) if pending else None
        status = _status_of(headed.group("rest")) if headed else _status_of(documented.group("rest")) if documented else None
        if status:
            found.append(TestOutcome(headed.group("id") if headed else pending, *status))
        pending = _ID_ONLY.match(line).group("id") if _ID_ONLY.match(line) else None
    return tuple(found)


def parse_unittest_output(text):
    lines = text.splitlines()
    ran = [match for line in lines if (match := _RAN.match(line))]
    tests_run = int(ran[-1].group("count")) if ran else None
    return UnittestSummary(tests_run, _result_of(lines, tests_run), _outcomes(lines))


def _result_of(lines, tests_run):
    if tests_run is None:
        return "unknown"
    if any(_FAILED_LINE.match(line) for line in lines):
        return "failed"
    return "ok" if any(_OK_LINE.match(line) or line == "NO TESTS RAN" for line in lines) else "unknown"


# --- the three unittest subsets ----------------------------------------------------------------------------

INFORMATIONAL_SKIP_MARKERS = ("process bypasses file permission bits", "euid is 0")
OS_DENIAL_TESTS = "test_os_read_only_boundary.HostReadOnlyMountTest."
OS_DENIAL_SKIP_REASON = "needs real read-only mount"
TOKENIZER_MODULE = "test_sqlite_tokenizer_equivalence"
ADAPTER_SCOPE_NOTE = "pass here means in-repo conformance only (no Hermes host was involved)"


def _tail(text):
    return text[-OUTPUT_TAIL_CHARS:]


def _skip_listing(summary):
    return [
        {"test": s.test_id, "reason": s.reason, "informational": any(m in s.reason for m in INFORMATIONAL_SKIP_MARKERS)}
        for s in summary.skips
    ]


def _basic_problem(result, summary):
    """Why the run itself is not a pass (no judgement about individual required tests), or ''."""
    if result.timed_out:
        return "timed out"
    if result.returncode != 0:
        return f"exit status {result.returncode}"
    if summary.result != "ok":
        return f"unittest result was {summary.result}"
    if not summary.tests_run:
        return "discovered 0 tests"
    return ""


def _run_subset(context, check_id, directory, judge=None):
    argv = [context.python, "-B", "-W", "error", "-m", "unittest", "discover", "-s", directory, "-t", "tests", "-v"]
    env = context.child_environment()
    result = context.run(argv, cwd=context.repo, env=env, timeout=SUBSET_TIMEOUT_SECONDS)
    summary = parse_unittest_output(result.text)
    detail = {
        "exit_code": result.returncode, "tests_run": summary.tests_run, "unittest_result": summary.result,
        "skipped": _skip_listing(summary), "cwd": str(context.repo),
    }
    command = _command_text(argv, "PYTHONPATH=<repo>/src", "PYTHONDONTWRITEBYTECODE=1", f"{ACTIVE_VARIABLE}=1")
    problem = _basic_problem(result, summary)
    status, reason = (FAIL, problem) if problem else (PASS, f"{summary.tests_run} tests ran, no failures or errors")
    if problem:
        detail["output_tail"] = _tail(result.text)
    elif judge:
        status, reason, extra = judge(summary)
        detail.update(extra)
    return CheckResult(check_id, status, reason, command, detail, result.duration_seconds)


def _judge_unit(summary):
    tokenizer = [o for o in summary.outcomes if TOKENIZER_MODULE in o.test_id]
    passed = sum(1 for o in tokenizer if o.status == "ok")
    state = "not_run" if not tokenizer else "pass" if passed == len(tokenizer) else "fail"
    detail = {"tokenizer_fixture_test": {"found": len(tokenizer), "passed": passed, "status": state}}
    if state == "pass":
        return PASS, f"{summary.tests_run} tests ran, no failures or errors", detail
    return FAIL, f"tokenizer fixture test: {state} ({len(tokenizer)} found, {passed} passed)", detail


def _judge_security(summary):
    denial = [o for o in summary.outcomes if OS_DENIAL_TESTS in o.test_id]
    if not denial:
        return FAIL, "required OS-denial tests (HostReadOnlyMountTest) were not found in the run", {"os_denial": "missing"}
    if any(o.status == "skipped" for o in denial):
        return SKIP, OS_DENIAL_SKIP_REASON, {"os_denial": "skipped"}
    return PASS, f"{summary.tests_run} tests ran, OS-level denial module ran and passed", {"os_denial": "ran"}


def check_unit(context):
    return _run_subset(context, CHECK_UNIT, "tests", _judge_unit)


def check_security(context):
    return _run_subset(context, CHECK_SECURITY, "tests/security", _judge_security)


def check_adapter(context):
    def judge(summary):
        return PASS, f"{summary.tests_run} tests ran, no failures or errors", {"scope_note": ADAPTER_SCOPE_NOTE}

    return _run_subset(context, CHECK_ADAPTER, "tests/adapters", judge)


# --- environment check -------------------------------------------------------------------------------------


def _fts5_works():
    import sqlite3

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


def collect_environment():
    import platform
    import sqlite3

    return describe_environment(
        tuple(sys.version_info[:3]), platform.python_implementation(), sqlite3.sqlite_version,
        platform.platform(), _fts5_works(),
    )


def check_env(context):
    environment = context.environment
    facts = (
        f"{environment['python_implementation']} {environment['python_version']}, "
        f"SQLite {environment['sqlite_version']}, FTS5 {'available' if environment['fts5_available'] else 'NOT available'}"
    )
    if not environment["fts5_available"]:
        return CheckResult(CHECK_ENV, FAIL, f"{facts}; {FTS5_MISSING_REASON}", "", {"environment": environment})
    verdict_note = "environment_ok=true" if environment["environment_ok"] else f"environment_ok=false ({environment['environment_reason']})"
    return CheckResult(CHECK_ENV, PASS, f"{facts}; {verdict_note}", "", {"environment": environment})


# --- report ------------------------------------------------------------------------------------------------

CHECK_TITLES = {
    CHECK_ENV: "Environment (interpreter, SQLite, platform, FTS5)",
    CHECK_INSTALL: "Clean install from a wheel into a fresh venv",
    CHECK_REBUILD: "Deterministic rebuild",
    CHECK_MUTATE: "Add, update, delete, rename and duplicate content",
    CHECK_CITATIONS: "Citations resolve to the source",
    CHECK_IMMUTABLE: "Source bytes unchanged",
    CHECK_SECURITY: "Security tests (tests/security)",
    CHECK_UNIT: "Full unittest suite",
    CHECK_ADAPTER: "Adapter conformance (tests/adapters)",
}
NOT_CHECKED_BY_HARNESS = (
    "platform support (macOS arm64 and any other platform): this harness does not certify platform support; it records environment.platform as observed; no support claim",
    "independent review of the adapter diff: done by a reviewer card, not machine-checkable here",
    "Hermes host handshake (installed / loaded / called): needs host receipt B",
    "git diff --check and worktree status: host only (git is absent in the sandbox)",
)
NOT_RUN = "not_run"
REPORT_JSON_NAME = "quality_gate_report.json"
REPORT_MARKDOWN_NAME = "quality_gate_report.md"


class Refusal(Exception):
    """The harness refuses to start (unsafe paths, recursion); the message says why."""


def _check_entry(check_id, check):
    if check is None:
        return {
            "id": check_id, "title": CHECK_TITLES[check_id], "status": NOT_RUN, "reason": "not run",
            "command": "", "detail": {}, "duration_seconds": 0.0,
        }
    return {
        "id": check_id, "title": CHECK_TITLES.get(check_id, check_id), "status": check.status, "reason": check.reason,
        "command": check.command, "detail": check.detail, "duration_seconds": round(check.duration_seconds, 3),
    }


def build_report(environment, check_results, verdict, generated_utc):
    by_id = {check.id: check for check in check_results}
    extra_ids = [check.id for check in check_results if check.id not in CHECK_IDS]
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "verdict": verdict.verdict,
        "verdict_reasons": list(verdict.reasons),
        "generated_utc": generated_utc,
        "environment": environment,
        "checks": [_check_entry(check_id, by_id.get(check_id)) for check_id in (*CHECK_IDS, *extra_ids)],
        "not_checked_by_harness": list(NOT_CHECKED_BY_HARNESS),
    }


def _markdown_check(check):
    lines = [f"### {check['id']} - {check['status']}", "", f"- {check['title']}", f"- reason: {check['reason']}"]
    if check["command"]:
        lines.append(f"- command: `{check['command']}`")
    lines.append(f"- duration: {check['duration_seconds']} s")
    for skipped in check["detail"].get("skipped", []):
        kind = "informational" if skipped["informational"] else "skipped"
        lines.append(f"- {kind}: {skipped['test']}: {skipped['reason']}")
    tail = check["detail"].get("output_tail")
    if tail:
        lines += ["", "```", tail.rstrip(), "```"]
    return lines + [""]


def render_markdown(report):
    environment = report["environment"]
    lines = [
        "# P1 quality-gate report", "", f"Verdict: {report['verdict']}", "",
        f"Generated (UTC): {report['generated_utc']}", "",
    ]
    if report["verdict_reasons"]:
        lines += ["Why it is not PASS:", ""] + [f"- {reason}" for reason in report["verdict_reasons"]] + [""]
    lines += ["## Environment", ""] + [f"- {key}: {value}" for key, value in environment.items()] + ["", "## Checks", ""]
    lines += ["| check | status | reason |", "| --- | --- | --- |"]
    lines += [f"| {c['id']} | {c['status']} | {c['reason']} |" for c in report["checks"]] + [""]
    for check in report["checks"]:
        lines += _markdown_check(check)
    lines += ["## Not checked by this harness", ""] + [f"- {item}" for item in report["not_checked_by_harness"]] + [""]
    return "\n".join(lines)


def write_reports(out_dir, report):
    out_dir = Path(out_dir)
    (out_dir / REPORT_JSON_NAME).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / REPORT_MARKDOWN_NAME).write_text(render_markdown(report), encoding="utf-8")


# --- refusing unsafe arguments -----------------------------------------------------------------------------

MARKER_NAME = "SYNTHETIC_FIXTURE"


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


# --- driving the product through its module entry point -------------------------------------------------------

PRODUCT_MODULE = "hermes_second_brain"
PRODUCT_COMMAND_TEXT = "PYTHONPATH=<repo>/src {python} -B -W error -m " + PRODUCT_MODULE + " <command> --json --config <config>"
SEARCH_LIMIT = "50"


class ScenarioError(Exception):
    """A product command failed in a way the scenario cannot continue from (exit status, not JSON, timeout)."""


def _import_dump_function():
    src = str(Path(__file__).resolve().parent.parent / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from hermes_second_brain.adapters.sqlite_index_dump import dump_logical_index

    return dump_logical_index


def _import_resolve_citation(repo):
    tests = str(Path(repo) / "tests")
    if tests not in sys.path:
        sys.path.insert(0, tests)
    from support.resolve_citation import resolve_citation

    return resolve_citation


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _file_hashes(root):
    """{POSIX relative path: SHA-256} for every regular file below root."""
    hashes = {}
    for directory, _, names in os.walk(root):
        for name in names:
            path = Path(directory, name)
            hashes[path.relative_to(root).as_posix()] = _sha256(path.read_bytes())
    return hashes


def load_golden_queries(fixture):
    return json.loads((Path(fixture) / "golden_queries.json").read_text(encoding="utf-8"))["queries"]


class ProductSession:
    """A private copy of the fixture notes with its own config and state, driven only through the CLI."""

    def __init__(self, context, name):
        self.context = context
        self.base = context.work_dir / name
        self.notes = self.base / "notes"
        self.config = self.base / "config.toml"
        self.index_file = self.base / "state" / "index" / "index.sqlite3"

    def reset(self):
        """Start again from a fresh copy of the pristine notes and an empty state directory."""
        shutil.rmtree(self.base, ignore_errors=True)
        self.base.mkdir(parents=True)
        shutil.copytree(self.context.fixture / "notes", self.notes)
        source, state = json.dumps(str(self.notes)), json.dumps(str(self.base / "state"))
        self.config.write_text(f"schema_version = 1\n[source]\nroot = {source}\n[state]\ndir = {state}\n", encoding="utf-8")

    def _json_command(self, command, *args):
        env = self.context.child_environment(
            HOME=str(self.base), XDG_CONFIG_HOME=str(self.base / "xdg-config"), XDG_STATE_HOME=str(self.base / "xdg-state")
        )
        argv = [self.context.python, "-B", "-W", "error", "-m", PRODUCT_MODULE, command, "--json", "--config", str(self.config), *args]
        result = self.context.run(argv, cwd=self.base, env=env, timeout=CLI_TIMEOUT_SECONDS)
        if result.timed_out:
            raise ScenarioError(f"{command}: timed out")
        if result.returncode != 0:
            raise ScenarioError(f"{command}: exit {result.returncode}: {result.text.strip()[:200]}")
        try:
            return json.loads(result.stdout), result.stdout
        except ValueError:
            raise ScenarioError(f"{command}: stdout is not a JSON document") from None

    def index(self):
        return self._json_command("index")[0]

    def status_index(self):
        return self._json_command("status")[0]["index"]

    def search(self, words):
        return self._json_command("search", "--limit", SEARCH_LIMIT, "--", *words)


def _resolve_verdict(resolve_citation, notes, hit):
    try:
        return resolve_citation(str(notes), hit).verdict
    except (KeyError, TypeError, ValueError, OSError):
        return "malformed_result"


# --- QG-REBUILD --------------------------------------------------------------------------------------------


def _build_state(session, queries, dump_logical_index):
    """The logical dump of the index and the exact bytes every golden query answers with."""
    dump = dump_logical_index(str(session.index_file))
    answers = {case["id"]: session.search(case["query"])[1] for case in queries}
    return dump, answers


def _difference(label, earlier, later):
    dump_a, answers_a = earlier
    dump_b, answers_b = later
    for section in dump_a:
        if dump_a[section] != dump_b[section]:
            return f"logical dump section {section!r} differs ({label})"
    for query_id in answers_a:
        if answers_a[query_id] != answers_b[query_id]:
            return f"golden query {query_id!r} is not byte-equal ({label})"
    return ""


def _count_hits(answers):
    return sum(len(json.loads(text)["results"]) for text in answers.values())


def _rebuild_states(context, queries):
    dump_logical_index = _import_dump_function()
    session = ProductSession(context, "rebuild")
    session.reset()
    session.index()
    first = _build_state(session, queries, dump_logical_index)
    session.index()
    second = _build_state(session, queries, dump_logical_index)
    session.reset()  # a re-created copy at the same path: the index records a hash of the root path
    session.index()
    third = _build_state(session, queries, dump_logical_index)
    return first, second, third


def check_rebuild(context):
    started = time.monotonic()
    command = PRODUCT_COMMAND_TEXT.format(python=context.python)
    queries = load_golden_queries(context.fixture)
    try:
        first, second, third = _rebuild_states(context, queries)
    except ScenarioError as error:
        return CheckResult(CHECK_REBUILD, FAIL, str(error), command, {}, time.monotonic() - started)
    problem = _difference("second build of an unchanged tree", first, second) or _difference("re-created copy", first, third)
    hits = _count_hits(first[1])
    if not problem and hits == 0:
        problem = "golden queries returned no hits, so equality proves nothing"
    digest = _sha256(b"\0".join(f"{key}\0{text}".encode("utf-8") for key, text in first[1].items()))
    detail = {
        "golden_queries": len(queries), "hits": hits, "golden_output_sha256": digest,
        "notes": len(first[0]["notes"]), "chunks": len(first[0]["chunks"]), "builds_compared": 3,
    }
    status, reason = (FAIL, problem) if problem else (PASS, "logical dumps equal and golden answers byte-equal across 3 builds")
    return CheckResult(CHECK_REBUILD, status, reason, command, detail, time.monotonic() - started)


# --- the mutation scenario (QG-MUTATE, QG-CITATIONS, QG-IMMUTABLE) ----------------------------------------------

ADDED_NOTE = "qg/added-note.md"
RENAMED_FROM, RENAMED_TO = "english/gardening.md", "english/gardening-renamed.md"
DUPLICATE_OF, DUPLICATE_AT = "english/astronomy.md", "english/astronomy-copy.md"
ADD_TOKEN, UPDATE_TOKEN = "qgaddmarkeralpha", "qgupdmarkerbeta"
ZERO_CHANGES = {"added": 0, "updated": 0, "deleted": 0}


def _note_text(token):
    return f"# Quality gate note\n\nThe {token} token appears only in this note.\n"


def _write_note(notes, relative, text, ledger):
    path = notes / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    path.write_bytes(data)
    ledger[relative] = _sha256(data)


def _add(notes, ledger):
    _write_note(notes, ADDED_NOTE, _note_text(ADD_TOKEN), ledger)


def _update(notes, ledger):
    _write_note(notes, ADDED_NOTE, _note_text(UPDATE_TOKEN), ledger)


def _delete(notes, ledger):
    (notes / ADDED_NOTE).unlink()
    del ledger[ADDED_NOTE]


def _rename(notes, ledger):
    os.rename(notes / RENAMED_FROM, notes / RENAMED_TO)
    ledger[RENAMED_TO] = ledger.pop(RENAMED_FROM)


def _duplicate(notes, ledger):
    shutil.copyfile(notes / DUPLICATE_OF, notes / DUPLICATE_AT)
    ledger[DUPLICATE_AT] = ledger[DUPLICATE_OF]


# name, change, changes status must report, change in note count, searches before index, searches after index
MUTATION_STEPS = (
    ("add", _add, {"added": 1, "updated": 0, "deleted": 0}, 1,
     [([ADD_TOKEN], [])],
     [([ADD_TOKEN], [ADDED_NOTE])]),
    ("update", _update, {"added": 0, "updated": 1, "deleted": 0}, 0,
     [([UPDATE_TOKEN], [])],
     [([ADD_TOKEN], []), ([UPDATE_TOKEN], [ADDED_NOTE])]),
    ("delete", _delete, {"added": 0, "updated": 0, "deleted": 1}, -1,
     [],
     [([UPDATE_TOKEN], [])]),
    ("rename", _rename, {"added": 1, "updated": 0, "deleted": 1}, 0,
     [],
     [(["persimmon"], [RENAMED_TO])]),
    ("duplicate", _duplicate, {"added": 1, "updated": 0, "deleted": 0}, 1,
     [],
     [(["heliopause"], [DUPLICATE_AT, DUPLICATE_OF])]),
)


@dataclass
class MutationTrace:
    """What the scenario observed; each check judges its own part."""

    steps: list
    searches: list
    problems: list
    expected_tree: dict
    actual_tree: dict


class _MutationRun:
    def __init__(self, session, resolve_citation, pristine_tree):
        self.session = session
        self.resolve_citation = resolve_citation
        self.ledger = dict(pristine_tree)
        self.steps, self.searches, self.problems = [], [], []

    def search(self, step, words, expected):
        document, _ = self.session.search(words)
        found = [hit["source_path"] for hit in document["results"]]
        verdicts = [_resolve_verdict(self.resolve_citation, self.session.notes, hit) for hit in document["results"]]
        self.searches.append({"step": step, "words": words, "expected": expected, "found": found, "verdicts": verdicts})
        if sorted(found) != sorted(expected):
            self.problems.append(f"{step}: search {' '.join(words)!r} found {found}, expected {sorted(expected)}")

    def expect_index(self, step, state, changes, notes):
        index = self.session.status_index()
        actual = {key: index.get(key) for key in ZERO_CHANGES}
        if index.get("state") != state or actual != changes or (notes is not None and index.get("notes") != notes):
            self.problems.append(f"{step}: status was {index.get('state')} {actual} notes={index.get('notes')}, expected {state} {changes}")
        return index

    def run_step(self, name, change, changes, notes_delta, before, after, notes_before):
        change(self.session.notes, self.ledger)
        stale = self.expect_index(f"{name} (before index)", "stale", changes, None)
        for words, expected in before:
            self.search(name, words, expected)
        self.session.index()
        fresh = self.expect_index(f"{name} (after index)", "fresh", ZERO_CHANGES, notes_before + notes_delta)
        for words, expected in after:
            self.search(name, words, expected)
        return {
            "name": name, "state_after_change": stale.get("state"), "changes_after_change": {k: stale.get(k) for k in ZERO_CHANGES},
            "state_after_index": fresh.get("state"), "notes_after_index": fresh.get("notes"),
        }


def build_mutation_trace(context):
    session = ProductSession(context, "mutation")
    session.reset()
    run = _MutationRun(session, _import_resolve_citation(context.repo), _file_hashes(context.fixture / "notes"))
    baseline = session.index()["notes"]
    initial = run.expect_index("initial", "fresh", ZERO_CHANGES, baseline)
    run.search("initial", ["persimmon"], ["english/gardening.md"])
    run.search("initial", [ADD_TOKEN], [])
    run.steps.append({"name": "initial", "state_after_index": initial.get("state"), "notes_after_index": baseline})
    notes_before = baseline
    for name, change, changes, delta, before, after in MUTATION_STEPS:
        run.steps.append(run.run_step(name, change, changes, delta, before, after, notes_before))
        notes_before += delta
    return MutationTrace(run.steps, run.searches, run.problems, run.ledger, _file_hashes(session.notes))


def check_mutate(context):
    started = time.monotonic()
    command = PRODUCT_COMMAND_TEXT.format(python=context.python)
    try:
        trace = context.mutation_trace()
    except ScenarioError as error:
        return CheckResult(CHECK_MUTATE, FAIL, str(error), command, {}, time.monotonic() - started)
    detail = {"steps": trace.steps, "searches": len(trace.searches), "problems": trace.problems}
    if trace.problems:
        reason = f"{len(trace.problems)} unexpected observation(s): {'; '.join(trace.problems[:3])}"
        return CheckResult(CHECK_MUTATE, FAIL, reason, command, detail, time.monotonic() - started)
    reason = "add, update, delete, rename and a duplicate were each reflected after index; status went stale then fresh"
    return CheckResult(CHECK_MUTATE, PASS, reason, command, detail, time.monotonic() - started)


# --- QG-CITATIONS ------------------------------------------------------------------------------------------

TAMPER_SUFFIX = "\nA line appended by the quality gate to prove that tampering is noticed.\n"


def _golden_citation_evidence(context):
    """Index the golden notes, resolve every hit of every golden query, then tamper with a cited note."""
    resolve_citation = _import_resolve_citation(context.repo)
    session = ProductSession(context, "citations")
    session.reset()
    session.index()
    verdicts, problems, first_hit = [], [], None
    for case in load_golden_queries(context.fixture):
        document, _ = session.search(case["query"])
        found = [hit["source_path"] for hit in document["results"]]
        if found != case["expected_paths"]:
            problems.append(f"golden query {case['id']!r} found {found}, expected {case['expected_paths']}")
        for hit in document["results"]:
            verdict = _resolve_verdict(resolve_citation, session.notes, hit)
            verdicts.append(verdict)
            if verdict != "ok":
                problems.append(f"golden query {case['id']!r}: {verdict} for {hit['source_path']}:{hit['line_start']}-{hit['line_end']}")
            first_hit = first_hit or hit
    tamper_verdict = "no_hit_to_tamper_with"
    if first_hit is not None:
        note = session.notes / first_hit["source_path"]
        note.write_bytes(note.read_bytes() + TAMPER_SUFFIX.encode("utf-8"))
        tamper_verdict = _resolve_verdict(resolve_citation, session.notes, first_hit)
    return verdicts, problems, tamper_verdict


def _verdict_counts(verdicts):
    counts = {}
    for verdict in verdicts:
        counts[verdict] = counts.get(verdict, 0) + 1
    return counts


def check_citations(context):
    started = time.monotonic()
    command = PRODUCT_COMMAND_TEXT.format(python=context.python)
    try:
        golden, problems, tamper_verdict = _golden_citation_evidence(context)
        trace = context.mutation_trace()
    except ScenarioError as error:
        return CheckResult(CHECK_CITATIONS, FAIL, str(error), command, {}, time.monotonic() - started)
    mutation = [verdict for search in trace.searches for verdict in search["verdicts"]]
    for search in trace.searches:
        problems += [f"{search['step']}: search {' '.join(search['words'])!r}: {v}" for v in search["verdicts"] if v != "ok"]
    if tamper_verdict != "stale_hash":
        problems.append(f"tampering with a cited note gave {tamper_verdict!r}, expected 'stale_hash'")
    if not golden or not mutation:
        problems.append("no hits to resolve (golden or mutation), so the citation check proved nothing")
    detail = {
        "golden_hits": len(golden), "mutation_hits": len(mutation), "verdicts": _verdict_counts(golden + mutation),
        "tamper_verdict": tamper_verdict, "problems": problems,
    }
    if problems:
        reason = f"{len(problems)} citation problem(s): {'; '.join(problems[:3])}"
        return CheckResult(CHECK_CITATIONS, FAIL, reason, command, detail, time.monotonic() - started)
    reason = f"{len(golden) + len(mutation)} hits all resolve to the source (ok); a tampered note gives stale_hash"
    return CheckResult(CHECK_CITATIONS, PASS, reason, command, detail, time.monotonic() - started)


# --- QG-IMMUTABLE ------------------------------------------------------------------------------------------


def _snapshot_row(path, relative):
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        kind, content = "symlink", os.readlink(path)
    elif stat.S_ISDIR(info.st_mode):
        kind, content = "dir", None
    elif stat.S_ISREG(info.st_mode):
        kind, content = "file", _sha256(Path(path).read_bytes())
    else:
        kind, content = "special", None
    return (relative, kind, content, stat.S_IMODE(info.st_mode), info.st_mtime_ns, info.st_size)


def snapshot_tree(root):
    """Sorted rows (path, kind, SHA-256 or link target, mode, mtime_ns, size) for everything below root."""
    rows, pending = [], [""]
    while pending:
        relative_directory = pending.pop()
        with os.scandir(os.path.join(root, relative_directory)) as scanner:
            for entry in scanner:
                relative = f"{relative_directory}/{entry.name}" if relative_directory else entry.name
                rows.append(_snapshot_row(entry.path, relative))
                if entry.is_dir(follow_symlinks=False):
                    pending.append(relative)
    return sorted(rows)


def _snapshot_differences(before, after):
    old, new = {row[0]: row for row in before}, {row[0]: row for row in after}
    changes = [f"removed {path}" for path in sorted(old.keys() - new.keys())]
    changes += [f"added {path}" for path in sorted(new.keys() - old.keys())]
    changes += [f"changed {path}" for path in sorted(old.keys() & new.keys()) if old[path] != new[path]]
    return changes


def _tree_differences(expected, actual):
    changes = [f"missing {path}" for path in sorted(expected.keys() - actual.keys())]
    changes += [f"unexpected {path}" for path in sorted(actual.keys() - expected.keys())]
    changes += [f"content differs {path}" for path in sorted(expected.keys() & actual.keys()) if expected[path] != actual[path]]
    return changes


def check_immutable(context):
    started = time.monotonic()
    before = context.fixture_snapshot_before
    if before is None:
        return CheckResult(CHECK_IMMUTABLE, FAIL, "no snapshot of the pristine fixture was taken before the run", "", {}, 0.0)
    fixture_changes = _snapshot_differences(before, snapshot_tree(context.fixture))
    detail = {"fixture_entries": len(before), "fixture_changes": fixture_changes}
    problems = []
    if fixture_changes:
        problems.append(f"fixture changed during the run: {'; '.join(fixture_changes[:5])}")
    try:
        trace = context.mutation_trace()
    except ScenarioError as error:
        problems.append(f"working copy not checked because the mutation scenario failed: {error}")
    else:
        copy_changes = _tree_differences(trace.expected_tree, trace.actual_tree)
        detail["working_copy_changes"] = copy_changes
        if copy_changes:
            problems.append(f"working copy differs from the harness's own mutations: {'; '.join(copy_changes[:5])}")
    if problems:
        return CheckResult(CHECK_IMMUTABLE, FAIL, " | ".join(problems), "", detail, time.monotonic() - started)
    reason = (
        f"{len(before)} fixture entries unchanged (listing, SHA-256, mtime, mode); "
        "working copy differs only by the harness's own mutations"
    )
    return CheckResult(CHECK_IMMUTABLE, PASS, reason, "", detail, time.monotonic() - started)


# --- QG-INSTALL --------------------------------------------------------------------------------------------

MINIMUM_PIP = (22, 3)
IGNORE_REQUIRES_PYTHON = "--ignore-requires-python"
INLINE_CODE_FLAG = "-" + "c"
BACKEND_MISSING_MARKERS = (
    "No module named 'setuptools'", "Cannot import 'setuptools.build_meta'", "BackendUnavailable",
    "Could not find a version that satisfies the requirement setuptools", "No matching distribution found for setuptools",
)
_PIP_VERSION = re.compile(r"^pip (\d+)\.(\d+)(?:\.(\d+))?")
_VERSION_LINE = re.compile(r"^second-brain (\S+)$")
_IMPORT_LOCATION_CODE = "import os, hermes_second_brain; print(os.path.realpath(hermes_second_brain.__file__))"


class _Stop(Exception):
    """An install stage ended the check early with this status and reason."""

    def __init__(self, status, reason):
        super().__init__(reason)
        self.status, self.reason = status, reason


def _last_line(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "(no output)"


class _CleanInstall:
    def __init__(self, context):
        self.context = context
        self.steps = []
        self.ignore_requires_python = tuple(context.python_version[:2]) < MINIMUM_PYTHON
        self.outside = context.work_dir / "install-outside-cwd"
        self.outside.mkdir(parents=True, exist_ok=True)
        self.venv = context.work_dir / "install-venv"

    def environment(self):
        env = self.context.child_environment(
            HOME=str(self.outside), XDG_CONFIG_HOME=str(self.outside / "config"), XDG_STATE_HOME=str(self.outside / "state"),
            PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INPUT="1",
        )
        del env["PYTHONPATH"]
        return env

    def run(self, name, argv):
        result = self.context.run(argv, cwd=self.outside, env=self.environment(), timeout=SUBSET_TIMEOUT_SECONDS)
        self.steps.append({"step": name, "command": shlex.join(argv), "exit_code": result.returncode, "last_line": _last_line(result.text)})
        return result

    def ignore_flag(self):
        """--ignore-requires-python, only on an interpreter older than the wheel's Requires-Python."""
        return [IGNORE_REQUIRES_PYTHON] if self.ignore_requires_python else []

    def venv_bin(self, name):
        windows = os.name == "nt"
        return self.venv / ("Scripts" if windows else "bin") / (name + (".exe" if windows else ""))

    def require_pip(self):
        result = self.run("pip version", [self.context.python, "-m", "pip", "--version"])
        match = _PIP_VERSION.match(result.stdout.strip())
        if result.returncode != 0 or not match:
            raise _Stop(SKIP, f"pip is not available for {self.context.python}: {_last_line(result.text)}")
        if tuple(int(part) for part in match.groups()[:2]) < MINIMUM_PIP:
            raise _Stop(SKIP, f"{match.group(0)} is older than 22.3 (pip --python is needed for the venv install)")
        return match.group(0)[len("pip "):]

    def obtain_wheel(self):
        if self.context.wheel is None:
            return self.build_wheel(), "built offline from a copy of the repository"
        wheel = Path(self.context.wheel)
        if not wheel.is_file():
            raise _Stop(FAIL, f"--wheel {wheel} is not a file")
        return wheel, "given with --wheel"

    def build_wheel(self):
        source, wheelhouse = self.context.work_dir / "install-build-src", self.context.work_dir / "install-wheelhouse"
        shutil.copytree(self.context.repo / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
        for name in ("pyproject.toml", "README.md"):
            if (self.context.repo / name).is_file():
                shutil.copyfile(self.context.repo / name, source / name)
        argv = [
            self.context.python, "-m", "pip", "wheel", *self.ignore_flag(), "--no-deps", "--no-build-isolation", "--no-index",
            "-w", str(wheelhouse), str(source),
        ]
        result = self.run("wheel build", argv)
        if result.returncode != 0:
            backend_missing = any(marker in result.text for marker in BACKEND_MISSING_MARKERS)
            label = "build backend unavailable" if backend_missing else "wheel build failed"
            raise _Stop(SKIP if backend_missing else FAIL, f"{label}: {_last_line(result.text)}")
        wheels = sorted(wheelhouse.glob("*.whl")) if wheelhouse.is_dir() else []
        if len(wheels) != 1:
            raise _Stop(FAIL, f"wheel build produced {len(wheels)} wheels, expected 1")
        return wheels[0]

    def create_venv(self):
        result = self.run("venv", [self.context.python, "-m", "venv", "--without-pip", str(self.venv)])
        if result.returncode != 0:
            raise _Stop(FAIL, f"venv creation failed: {_last_line(result.text)}")

    def install(self, wheel):
        argv = [
            self.context.python, "-m", "pip", "--python", str(self.venv_bin("python")), "install", *self.ignore_flag(),
            "--no-index", "--no-deps", str(wheel),
        ]
        result = self.run("install", argv)
        if result.returncode != 0:
            raise _Stop(FAIL, f"install into the venv failed: {_last_line(result.text)}")

    def installed_version(self):
        result = self.run("second-brain --version", [str(self.venv_bin("second-brain")), "--version"])
        match = _VERSION_LINE.match(result.stdout.strip())
        if result.returncode != 0 or not match:
            raise _Stop(FAIL, f"second-brain --version failed: {_last_line(result.text)}")
        return match.group(1)

    def doctor(self):
        result = self.run("second-brain doctor --json", [str(self.venv_bin("second-brain")), "doctor", "--json"])
        try:
            document = json.loads(result.stdout)
            fts5_ok = any(check.get("name") == "fts5" and check.get("ok") is True for check in document["checks"])
        except (ValueError, KeyError, TypeError, AttributeError):
            raise _Stop(FAIL, f"doctor --json did not print a doctor document: {_last_line(result.text)}") from None
        if result.returncode != 0 or document.get("ok") is not True or not fts5_ok:
            raise _Stop(FAIL, f"doctor --json reported a problem (exit {result.returncode}, ok={document.get('ok')})")

    def package_location(self):
        result = self.run("imported package path", [str(self.venv_bin("python")), INLINE_CODE_FLAG, _IMPORT_LOCATION_CODE])
        location = Path(result.stdout.strip())
        inside_venv = Path(os.path.realpath(self.venv)) in (location, *location.parents)
        in_source_tree = _is_inside(location, Path(os.path.realpath(self.context.repo)) / "src")
        if result.returncode != 0 or not inside_venv or in_source_tree:
            raise _Stop(FAIL, f"the imported package {location} is not inside the venv {self.venv}")
        return str(location)


def _wheel_facts(wheel, source):
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        metadata_name = next((name for name in names if name.endswith(".dist-info/METADATA")), None)
        lines = archive.read(metadata_name).decode("utf-8").splitlines() if metadata_name else []

    def values(key):
        return [line.split(": ", 1)[1] for line in lines if line.startswith(key + ": ")]

    requires_python = values("Requires-Python")
    return {
        "name": wheel.name, "sha256": _sha256(wheel.read_bytes()), "size": wheel.stat().st_size, "source": source,
        "entries": len(names), "requires_python": requires_python[0] if requires_python else None,
        "requires_dist": values("Requires-Dist"),
    }


def _run_install_stages(install):
    pip_version = install.require_pip()
    wheel, source = install.obtain_wheel()
    facts = _wheel_facts(wheel, source)
    install.create_venv()
    install.install(wheel)
    version = install.installed_version()
    wheel_version = wheel.name.split("-")[1] if wheel.name.count("-") >= 2 else None
    if wheel_version and version != wheel_version:
        raise _Stop(FAIL, f"installed version {version} does not match the wheel version {wheel_version}")
    install.doctor()
    return pip_version, facts, version, install.package_location()


def check_install(context):
    started = time.monotonic()
    install = _CleanInstall(context)
    detail = {"ignore_requires_python": install.ignore_requires_python, "steps": install.steps}
    try:
        pip_version, facts, version, location = _run_install_stages(install)
    except _Stop as stop:
        return CheckResult(CHECK_INSTALL, stop.status, stop.reason, "", detail, time.monotonic() - started)
    detail.update({"pip_version": pip_version, "wheel": facts, "installed_version": version, "package_location": location})
    python = ".".join(str(part) for part in context.python_version)
    note = ""
    if install.ignore_requires_python:
        note = f"; {IGNORE_REQUIRES_PYTHON} used for the build and the install (Python {python} < 3.12)"
    reason = f"clean install ok: {facts['name']} into a fresh venv; second-brain {version}; doctor ok; package imported from the venv{note}"
    command = " && ".join(step["command"] for step in install.steps)
    return CheckResult(CHECK_INSTALL, PASS, reason, command, detail, time.monotonic() - started)


# --- running the gate --------------------------------------------------------------------------------------

CHECKS = (
    (CHECK_ENV, check_env),
    (CHECK_INSTALL, check_install),
    (CHECK_REBUILD, check_rebuild),
    (CHECK_MUTATE, check_mutate),
    (CHECK_CITATIONS, check_citations),
    (CHECK_SECURITY, check_security),
    (CHECK_UNIT, check_unit),
    (CHECK_ADAPTER, check_adapter),
    (CHECK_IMMUTABLE, check_immutable),  # last: it compares the fixture before and after everything above
)
CHECKS_IN_ORDER_IDS = tuple(check_id for check_id, _ in CHECKS)
EXIT_REFUSED = 2
EXIT_CODES = {VERDICT_PASS: 0, VERDICT_FAIL: 1, VERDICT_INCOMPLETE: 3}


def run_checks(context, checks):
    """Run every check; one that raises is a failure with the error named, never a silent skip or pass."""
    results = []
    for check_id, check in checks:
        try:
            results.append(check(context))
        except Exception as error:  # a crashing check must surface as a failure of that check
            results.append(CheckResult(check_id, FAIL, f"harness error: {type(error).__name__}: {error}"))
    return results


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal(message)


def _parse_arguments(argv, default_fixture):
    parser = _ArgumentParser(prog="quality_gate.py", description="P1 quality-gate evidence harness")
    parser.add_argument("--out", required=True, help="directory that receives quality_gate_report.json and .md")
    parser.add_argument("--wheel", help="install this wheel instead of building one")
    parser.add_argument("--source-fixture", default=str(default_fixture), help="synthetic fixture directory (needs SYNTHETIC_FIXTURE)")
    return parser.parse_args(argv)


def _refuse_if_recursive(environ):
    if ACTIVE_VARIABLE in environ:
        raise Refusal(f"{ACTIVE_VARIABLE} is set: the harness is already running (it must not run itself recursively)")


def _temporary_base(repo, environ):
    base = Path(os.path.realpath(environ.get("TMPDIR") or tempfile.gettempdir()))
    if _is_inside(base, Path(os.path.realpath(repo))):
        raise Refusal(f"the temporary directory {base} is inside the repository; set TMPDIR elsewhere")
    return base


def _summary_lines(report, out):
    lines = [f"quality gate verdict: {report['verdict']}"]
    lines += [f"  - {reason}" for reason in report["verdict_reasons"]]
    lines += [f"report: {out / REPORT_JSON_NAME}", f"report: {out / REPORT_MARKDOWN_NAME}"]
    return lines


def _gate(arguments, repo, environ, run, checks, environment):
    out, fixture = validate_paths(repo, Path(arguments.out), Path(arguments.source_fixture))
    wheel = Path(arguments.wheel).resolve() if arguments.wheel else None
    if wheel is not None and not wheel.is_file():
        raise Refusal(f"--wheel {wheel} is not a file")
    temporary_base = _temporary_base(repo, environ)
    out.mkdir(parents=True, exist_ok=True)
    work_dir = Path(os.path.realpath(tempfile.mkdtemp(prefix="qg-", dir=temporary_base)))
    try:
        context = GateContext(
            repo=repo, fixture=fixture, work_dir=work_dir, run=run, wheel=wheel, base_environment=dict(environ),
            environment=environment or collect_environment(), fixture_snapshot_before=snapshot_tree(fixture),
        )
        results = run_checks(context, checks)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    verdict = compute_verdict(results, context.environment)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = build_report(context.environment, results, verdict, generated)
    write_reports(out, report)
    return report, out


def main(argv=None, *, environ=None, run=subprocess_runner, checks=CHECKS, environment=None, stdout=None, stderr=None):
    argv = sys.argv[1:] if argv is None else argv
    environ = os.environ if environ is None else environ
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    repo = Path(__file__).resolve().parent.parent
    try:
        _refuse_if_recursive(environ)
        arguments = _parse_arguments(argv, repo / "tests" / "fixtures" / "golden")
        report, out = _gate(arguments, repo, environ, run, checks, environment)
    except Refusal as refusal:
        print(f"quality_gate: refused: {refusal}", file=stderr)
        return EXIT_REFUSED
    print("\n".join(_summary_lines(report, out)), file=stdout)
    return EXIT_CODES[report["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
