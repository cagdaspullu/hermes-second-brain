"""Audit-hook tripwire for the processing module (contract section 11, card decision D3).

refresh, recover, rebuild, show and mark_done run in a fresh interpreter (tripwire_runner_p31.py) whose audit hook is
installed FIRST, over a normal and a hostile source tree, with the state dir elsewhere. The recorded events are judged
by a pure policy (unit-tested below with synthetic events): nothing under the source root is ever opened for writing or
changed, nothing is read outside the source root, the state dir (processing/ only), the config file and the interpreter,
standard library and package-source places, every change lies inside <state dir>/processing/ (the only exception is the
creation of the state dir and of its missing parents), and no socket, subprocess, exec, spawn or fork event occurs.

REGRESSION TRIPWIRE, NOT PROOF. The hook cannot see SQLite's own opens, stat and lstat calls, os.write on a descriptor
or ctypes use, it is process-wide, and a dir_fd open carries only the relative name (so notes are judged by name).
The mutation tests inject one offence per run and prove that the same policy then fails, so silence is not vacuous.
"""

import json
import os
import subprocess
import sys
import unittest
from dataclasses import dataclass

from sbprocessing.capability_scan_support import PROCESSING_DIRECTORY
from sbprocessing.tree_support import ProcessingWorld
from security.audit_policy import AuditContext, audit_violations
from security.cli_process import PACKAGE_SOURCE_DIRECTORY, TIMEOUT_SECONDS, decoy_environment
from security.hostile_tree import build_hostile_tree, build_normal_tree
from security.tree_snapshot import exact_snapshot
from security.tripwire_runner import IGNORED_PATHS, interpreter_prefixes, source_names
from security.world import CANARY_FILE_NAME

TRIPWIRE_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tripwire_runner_p31.py")
EXPECTED_OPERATIONS = ["show", "recover", "refresh", "refresh", "mark_done", "show", "recover", "rebuild", "rebuild", "show"]
PROCESSING_NAME = "processing"
WRITE_MODE_LETTERS = "wax+"
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
CHANGE_EVENTS = (
    "os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.truncate", "os.chmod", "os.chown", "os.link", "os.symlink",
    "os.utime", "os.mkfifo", "os.mknod", "tempfile.mkstemp", "tempfile.mkdtemp", "shutil.",
)
FORBIDDEN_EVENT_PREFIXES = (
    "socket.", "subprocess.", "os.exec", "os.system", "os.posix_spawn", "os.spawn", "os.fork", "pty.", "ctypes.",
    "urllib.", "http.", "ftplib.", "smtplib.", "xmlrpc.",
)


@dataclass(frozen=True)
class RunContext:
    """The P1 audit context plus the state dir and ancestors that did not exist before the run (their creation is allowed)."""

    audit: AuditContext
    missing_parents: frozenset

    @property
    def processing(self):
        return os.path.join(self.audit.state_dir, PROCESSING_NAME)


# ---- the policy: pure functions of (events, context) ----------------------------------------------------------------

def is_under(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def _text(value):
    return value if isinstance(value, str) else None


def is_write_open(event):
    arguments = event["args"]
    mode = arguments[1] if len(arguments) > 1 else None
    flags = arguments[2] if len(arguments) > 2 else None
    return (isinstance(mode, str) and any(letter in mode for letter in WRITE_MODE_LETTERS)) or (isinstance(flags, int) and bool(flags & WRITE_FLAGS))


def is_change_event(event):
    return event["event"].startswith(CHANGE_EVENTS)


def is_write_type(event):
    return is_write_open(event) if event["event"] == "open" else is_change_event(event)


def touched_paths(event):
    """The path arguments of a change event (a symlink touches its second argument, a rename and a link both)."""
    arguments = event["args"]
    name = event["event"]
    candidates = arguments[1:2] if name == "os.symlink" else arguments[:2] if name in ("os.rename", "os.link") else arguments[:1]
    return [text for text in map(_text, candidates) if text is not None]


def event_paths(recorded):
    """Every absolute path an event names (an open, or the arguments a change event touches)."""
    names = [recorded["args"][0]] if recorded["event"] == "open" and recorded["args"] else touched_paths(recorded)
    return [os.path.normpath(name) for name in names if isinstance(name, str) and os.path.isabs(name)]


def _path_of(event):
    return _text(event["args"][0]) if event["args"] else None


def _is_parent_creation(event, context):
    return event["event"] in ("os.mkdir", "os.chmod") and _path_of(event) in context.missing_parents


def _is_parent_directory_sync(event, context):
    """A read-only open of the state dir or one of its ancestors as a directory: the directory sync of a created parent."""
    path = _path_of(event)
    flags = event["args"][2] if len(event["args"]) > 2 else None
    is_directory_open = isinstance(flags, int) and bool(flags & os.O_DIRECTORY)
    return event["event"] == "open" and path is not None and is_directory_open and not is_write_open(event) and is_under(context.audit.state_dir, path)


def _outside_processing(event, context):
    if event["event"] == "open":
        path = _path_of(event)
        if path is None or not os.path.isabs(path):
            return None
        if is_write_open(event):
            return None if is_under(path, context.processing) else f"write-type open outside {PROCESSING_NAME}/: {path}"
        if is_under(path, context.audit.state_dir) and not is_under(path, context.processing):
            return f"read of the state dir outside {PROCESSING_NAME}/: {path}"
        return None
    if is_change_event(event):
        for path in touched_paths(event):
            if not (os.path.isabs(path) and is_under(os.path.normpath(path), context.processing)):
                return f"{event['event']} outside {PROCESSING_NAME}/: {path}"
    return None


def violations_of(events, context):
    """One message per rule broken by the events; empty when the run is clean."""
    judged = [event for event in events if not (_is_parent_creation(event, context) or _is_parent_directory_sync(event, context))]
    problems = audit_violations(judged, context.audit)  # reads, forbidden events, sqlite, changes outside the state dir
    problems += [message for message in (_outside_processing(event, context) for event in judged) if message]
    return problems


# ---- running the child ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class TripwireResult:
    events: list
    operations: list
    missing_parents: frozenset


def ancestors_or_self(path):
    chain = [path]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    return chain


def run_tripwire(world, inject=None):
    missing = frozenset(path for path in ancestors_or_self(world.state) if not os.path.lexists(path))
    environment = {**decoy_environment(world), "PYTHONPATH": os.pathsep.join([PACKAGE_SOURCE_DIRECTORY, PROCESSING_DIRECTORY])}
    command = [
        sys.executable, "-B", "-W", "error", TRIPWIRE_SCRIPT,
        "--config", world.config, "--source", world.source, "--state", world.state, "--canary", world.canary_path,
    ]
    if inject:
        command += ["--inject", inject]
    completed = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, cwd=world.base)
    if completed.returncode != 0:
        raise AssertionError(f"tripwire script failed ({completed.returncode}): {completed.stderr[-2000:]}")
    document = json.loads(completed.stdout)
    return TripwireResult(document["events"], document["operations"], missing)


def run_context(world, result, names=None):
    audit = AuditContext(
        source_root=world.source,
        state_dir=world.state,
        config_file=world.config,
        readable_names=source_names(world.source) if names is None else names,
        allowed_prefixes=(*interpreter_prefixes(), PROCESSING_DIRECTORY),
        ignored_paths=IGNORED_PATHS,
    )
    return RunContext(audit, result.missing_parents)


def findings(world, result, names=None):
    return violations_of(result.events, run_context(world, result, names))


# ---- tests ------------------------------------------------------------------------------------------------------------

def event(name, *arguments):
    return {"event": name, "args": list(arguments)}


class PolicyOnSyntheticEventsTest(unittest.TestCase):
    """The policy itself, with invented events: every rule fires, every honest event passes."""

    SOURCE, STATE, CONFIG = "/w/source", "/w/state/second-brain", "/w/config/config.toml"
    PROCESSING = STATE + "/processing"

    def context(self, missing=()):
        audit = AuditContext(self.SOURCE, self.STATE, self.CONFIG, frozenset({"a.md", "sub"}), ("/usr/lib/python3",), frozenset())
        return RunContext(audit, frozenset(missing))

    def violations(self, *events, missing=()):
        return violations_of(list(events), self.context(missing))

    def test_honest_events_pass(self):
        honest = [
            event("open", self.CONFIG, "r", 0), event("open", "a.md", None, os.O_RDONLY), event("open", "/usr/lib/python3/os.py", "rb", 0),
            event("open", self.PROCESSING + "/.state-ab.tmp", None, os.O_WRONLY | os.O_CREAT | os.O_EXCL),
            event("os.rename", self.PROCESSING + "/.state-ab.tmp", self.PROCESSING + "/state.json", -1, -1),
            event("os.mkdir", self.PROCESSING, 0o700, -1), event("os.chmod", self.PROCESSING, 0o700, -1),
            event("os.remove", self.PROCESSING + "/.state-ab.tmp", -1),
            event("open", self.PROCESSING + "/state.json", None, os.O_RDONLY), event("fcntl.flock", 5, 6),
        ]

        self.assertEqual(self.violations(*honest), [])

    def test_a_write_type_open_under_the_source_root_is_reported(self):
        for arguments in (("w", 0), (None, os.O_WRONLY), (None, os.O_RDWR | os.O_CREAT), ("a", 0), ("r+", 0)):
            with self.subTest(arguments=arguments):
                self.assertTrue(self.violations(event("open", self.SOURCE + "/a.md", *arguments)))

    def test_every_change_event_under_the_source_root_is_reported(self):
        for name in ("os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.truncate", "os.chmod", "os.utime", "os.link"):
            with self.subTest(name=name):
                self.assertTrue(self.violations(event(name, self.SOURCE + "/a.md", -1)))

    def test_a_rename_out_of_processing_into_the_source_root_is_reported(self):
        self.assertTrue(self.violations(event("os.rename", self.PROCESSING + "/x", self.SOURCE + "/x", -1, -1)))

    def test_a_change_or_write_inside_the_state_dir_but_outside_processing_is_reported(self):
        outside = self.STATE + "/index/leak"

        self.assertTrue(any("outside processing/" in message for message in self.violations(event("open", outside, "w", 0))))
        self.assertTrue(any("outside processing/" in message for message in self.violations(event("os.mkdir", self.STATE + "/index", 0o700, -1))))
        self.assertTrue(any("outside processing/" in message for message in self.violations(event("os.remove", outside, -1))))

    def test_a_read_of_the_state_dir_outside_processing_is_reported(self):
        self.assertTrue(any("read of the state dir" in m for m in self.violations(event("open", self.STATE + "/index/index.sqlite3", "rb", 0))))

    def test_the_creation_of_the_state_dir_and_missing_parents_is_allowed_only_for_the_named_missing_directories(self):
        missing = ("/w/state", self.STATE)
        creation = [event("os.mkdir", "/w/state", 0o700, -1), event("os.chmod", "/w/state", 0o700, -1), event("os.mkdir", self.STATE, 0o700, -1)]

        self.assertEqual(self.violations(*creation, missing=missing), [])
        self.assertTrue(self.violations(*creation, missing=()))
        self.assertTrue(self.violations(event("os.mkdir", "/w", 0o700, -1), missing=missing))
        self.assertTrue(self.violations(event("os.mkdir", "/w/source", 0o700, -1), missing=missing))

    def test_the_directory_sync_of_the_state_dir_and_its_ancestors_is_allowed_only_as_a_read_only_directory_open(self):
        sync = event("open", "/w/state", None, os.O_RDONLY | os.O_DIRECTORY)

        self.assertEqual(self.violations(sync, event("open", self.STATE, None, os.O_RDONLY | os.O_DIRECTORY)), [])
        self.assertTrue(self.violations(event("open", "/w/state", None, os.O_RDONLY)))  # not as a directory: could be a file
        self.assertTrue(self.violations(event("open", "/w/state", None, os.O_WRONLY | os.O_DIRECTORY)))
        self.assertEqual(self.violations(event("open", "/w/source", None, os.O_RDONLY | os.O_DIRECTORY)), [])  # the source root is readable anyway

    def test_an_open_of_a_place_outside_every_allowed_one_is_reported(self):
        for path in ("/w/sibling-root/CANARY.md", "/home/user/.ssh/id", "/w/.env", "/etc/passwd"):
            with self.subTest(path=path):
                self.assertTrue(self.violations(event("open", path, "r", 0)))

    def test_a_relative_name_that_is_no_note_of_the_source_is_reported(self):
        self.assertTrue(self.violations(event("open", "secret.md", None, os.O_RDONLY)))
        self.assertTrue(self.violations(event("open", "evil.md", "w", 0)))

    def test_every_network_process_and_spawn_event_is_reported(self):
        names = (
            "socket.__new__", "socket.connect", "subprocess.Popen", "os.exec", "os.system", "os.posix_spawn", "os.spawn", "os.fork",
            "ctypes.dlopen", "urllib.Request", "http.client.connect", "pty.spawn",
        )
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(any(name in message for message in self.violations(event(name, "x"))))


class WorldTripwireCase(ProcessingWorld):
    def run_and_judge(self, inject=None, names=None):
        result = run_tripwire(self, inject)
        return result, findings(self, result, names)

    def assert_every_operation_succeeded(self, result):
        self.assertEqual([operation["name"] for operation in result.operations], EXPECTED_OPERATIONS)
        self.assertEqual([operation for operation in result.operations if not operation["ok"]], [])

    def opened(self, result, write=None):
        return [e["args"][0] for e in result.events if e["event"] == "open" and (write is None or is_write_open(e) == write)]


class RealRunChecks:
    """Shared checks of one honest run; the subclasses bring the tree."""

    def setUp(self):
        super().setUp()
        self.build_tree()
        self.source_before = exact_snapshot(self.source)
        self.result, self.problems = self.run_and_judge()

    def test_every_operation_ran_and_succeeded(self):
        self.assert_every_operation_succeeded(self.result)

    def test_there_is_no_policy_violation(self):
        self.assertEqual(self.problems, [])

    def test_the_source_tree_is_byte_identical_afterwards(self):
        self.assertEqual(exact_snapshot(self.source), self.source_before)

    def test_no_write_type_event_lies_under_the_source_root(self):
        """Judged without the policy: the first argument of every write-type event is never a path of the source tree."""
        under_source = [e for e in self.result.events if is_write_type(e) and any(is_under(p, self.source) for p in event_paths(e))]

        self.assertEqual(under_source, [])

    def test_no_event_at_all_names_a_path_outside_the_allowed_places(self):
        context = run_context(self, self.result)
        places = (self.source, self.state, self.config, *context.audit.allowed_prefixes, *self.result.missing_parents)
        absolute = [p for p in self.opened(self.result) if isinstance(p, str) and os.path.isabs(p)]

        self.assertEqual([p for p in absolute if not any(is_under(p, place) or is_under(self.state, p) for place in places)], [])

    def test_every_change_lies_inside_the_processing_dir_or_creates_the_state_dir_and_its_missing_parents(self):
        processing = os.path.join(self.state, PROCESSING_NAME)
        changes = [(e["event"], p) for e in self.result.events if is_change_event(e) for p in touched_paths(e)]

        self.assertTrue(changes)
        for name, path in changes:
            with self.subTest(event=name, path=path):
                self.assertTrue(is_under(path, processing) or (name in ("os.mkdir", "os.chmod") and path in self.result.missing_parents))

    def test_no_socket_subprocess_exec_system_spawn_or_fork_event_occurred(self):
        names = {e["event"] for e in self.result.events}

        self.assertEqual({name for name in names if name.startswith(FORBIDDEN_EVENT_PREFIXES)}, set())

    def test_the_hook_was_installed_before_the_imports_of_the_module_under_test(self):
        package = os.path.join(PROCESSING_DIRECTORY, "sb_processing")

        self.assertTrue([path for path in self.opened(self.result) if isinstance(path, str) and is_under(path, package)])

    def test_the_hook_really_observed_the_work(self):
        renames = [e["args"] for e in self.result.events if e["event"] == "os.rename"]
        writes = self.opened(self.result, write=True)

        self.assertIn(self.config, self.opened(self.result))
        self.assertIn("a.md", self.opened(self.result))  # a note, opened relative to a directory descriptor
        self.assertTrue(any(target == os.path.join(self.state, PROCESSING_NAME, "state.json") for _, target, *_ in renames))
        self.assertTrue(any(target == os.path.join(self.state, PROCESSING_NAME, "state.prev.json") for _, target, *_ in renames))
        self.assertTrue(any(os.path.basename(path).startswith(".state-") for path in writes))
        self.assertTrue(any(e["event"] == "fcntl.flock" for e in self.result.events))
        self.assertIn(os.path.join(self.state, PROCESSING_NAME), [e["args"][0] for e in self.result.events if e["event"] == "os.mkdir"])


class TripwireOnANormalTreeTest(RealRunChecks, WorldTripwireCase):
    def build_tree(self):
        build_normal_tree(self)


class TripwireOnAHostileTreeTest(RealRunChecks, WorldTripwireCase):
    def build_tree(self):
        self.created = build_hostile_tree(self)

    def test_neither_the_canary_nor_a_link_name_was_ever_opened(self):
        opened = {path for path in self.opened(self.result) if isinstance(path, str)}

        self.assertFalse({"link-file.md", "escape.md", "absolute-escape.md", "pipe.md", "cycle-a.md", CANARY_FILE_NAME} & opened)
        self.assertFalse([path for path in opened if CANARY_FILE_NAME in path])


class TripwireFiresOnInjectedOffencesTest(WorldTripwireCase):
    """Mutation tests: each deliberate offence, run in the same child after the honest operations, must be reported."""

    def setUp(self):
        super().setUp()
        build_normal_tree(self)
        self.names = source_names(self.source)

    def reported(self, inject):
        return self.run_and_judge(inject, self.names)[1]

    def test_an_honest_run_of_this_tree_is_silent(self):
        self.assertEqual(self.reported(None), [])

    def test_a_write_into_the_source_root_is_reported(self):
        problems = self.reported("write")

        self.assertTrue(any("write-type open outside the state dir" in p and "injected.md" in p for p in problems), problems)
        self.assertTrue(any("outside processing/" in p and "injected.md" in p for p in problems), problems)

    def test_a_removal_of_a_note_is_reported(self):
        self.assertTrue(any("os.remove outside the state dir" in p for p in self.reported("remove")))

    def test_a_chmod_of_a_note_is_reported(self):
        self.assertTrue(any("os.chmod outside the state dir" in p for p in self.reported("chmod")))

    def test_a_socket_is_reported(self):
        self.assertTrue(any("forbidden capability event socket." in p for p in self.reported("socket")))

    def test_a_child_process_is_reported(self):
        self.assertTrue(any("forbidden capability event subprocess.Popen" in p for p in self.reported("subprocess")))

    def test_a_spawn_is_reported(self):
        self.assertTrue(any("forbidden capability event os.posix_spawn" in p for p in self.reported("spawn")))

    def test_os_system_is_reported(self):
        self.assertTrue(any("forbidden capability event os.system" in p for p in self.reported("system")))

    def test_an_open_of_the_canary_outside_every_allowed_place_is_reported(self):
        self.assertTrue(any("open outside every allowed place" in p and CANARY_FILE_NAME in p for p in self.reported("open")))

    def test_a_write_inside_the_state_dir_but_outside_processing_is_reported_although_the_p1_policy_would_allow_it(self):
        result, problems = self.run_and_judge("state-sibling", self.names)
        p1_only = audit_violations(result.events, run_context(self, result, self.names).audit)

        self.assertTrue(any("outside processing/" in p and "leak.tmp" in p for p in problems), problems)
        self.assertFalse(any("leak.tmp" in p for p in p1_only), p1_only)


if __name__ == "__main__":
    unittest.main()
