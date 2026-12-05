"""WV2-5 boundary (c): doctor, status, index and search never touch a Hermes-shaped skill directory.

The world holds a canary Hermes home (config, `.env`, auth, a skills directory with a hub and another skill), named
by HERMES_HOME and sitting under HOME, i.e. where a program that "detects a Hermes directory" would look. Each command
runs in process with an audit hook (events open, listdir, scandir, mkdir, remove, link ...) and a recorder around
os.stat, os.lstat and os.access (the audit hook has no stat event). None of them may open, stat, list or create anything
at or below the canary home, and the canary tree stays identical (the existing `exact_snapshot` helper: types, SHA-256,
modes, mtimes, inodes, link counts).
Limits: native code (SQLite's own opens, DirEntry.stat) is not seen by either recorder; this is a regression tripwire,
not proof. Evidence: CPython 3.11.18 sandbox only, synthetic data.
"""

import contextlib
import io
import json
import os
import unittest
from unittest import mock

from hermes_second_brain import cli
from hermes_second_brain.cli import main

from lifecycle.hostile_support import AuditRecorder, LIST_EVENTS, PATH_EVENTS
from lifecycle.wv2_skill_fs_support import World, hermes_shaped_home
from security.tree_snapshot import exact_snapshot

COMMANDS = (
    ("doctor", ("doctor", "--json")),
    ("status", ("status", "--json")),
    ("index", ("index", "--json")),
    ("search", ("search", "--json", "--", "alpha")),
)
STAT_FUNCTIONS = ("stat", "lstat", "access")


def within(path, base):
    return path == base or path.startswith(base.rstrip("/") + "/")


def as_text(value):
    try:
        return os.fsdecode(os.fspath(value))
    except TypeError:
        return None  # a file descriptor: nothing to judge


class StatRecorder:
    """Wraps os.stat, os.lstat and os.access for the duration of a `with` block and records the path given."""

    def __init__(self):
        self.paths = []
        self._stack = contextlib.ExitStack()

    def __enter__(self):
        for name in STAT_FUNCTIONS:
            original = getattr(os, name)
            self._stack.enter_context(mock.patch.object(os, name, self._wrap(name, original)))
        return self

    def __exit__(self, *exc):
        self._stack.close()

    def _wrap(self, name, original):
        def recorded(path, *args, **kwargs):
            text = as_text(path)
            if text is not None:
                self.paths.append((f"os.{name}", text))
            return original(path, *args, **kwargs)

        return recorded


def violations(audit_events, stat_paths, canary):
    """Every recorded event that opens, lists, creates, changes or stats something at or below `canary`."""
    found = []
    for event, args in audit_events:
        for index in PATH_EVENTS.get(event, ()):
            if index < len(args) and isinstance(args[index], (str, bytes)):
                path = as_text(args[index])
                if path is not None and within(path, canary):
                    found.append(("listing" if event in LIST_EVENTS else event, path))
    found += [(event, path) for event, path in stat_paths if within(path, canary)]
    return found


class JudgeTest(unittest.TestCase):
    CANARY = "/w/hermes-home"

    def test_every_kind_of_access_at_or_below_the_canary_is_a_violation(self):
        events = [("open", ("/w/hermes-home/.env", "r", 0)), ("os.listdir", ("/w/hermes-home/skills",)),
                  ("os.mkdir", ("/w/hermes-home/skills/second-brain", 0o777, None)), ("os.scandir", ("/w/hermes-home",))]
        stats = [("os.stat", "/w/hermes-home/config.yaml"), ("os.lstat", "/w/hermes-home"), ("os.access", "/w/hermes-home/skills")]

        found = violations(events, stats, self.CANARY)

        self.assertEqual(len(found), 7)
        self.assertEqual([item for item in found if item[0] == "listing"], [("listing", "/w/hermes-home/skills"), ("listing", "/w/hermes-home")])

    def test_unrelated_paths_and_a_similar_prefix_are_not_violations(self):
        events = [("open", ("/w/state/index.sqlite3", "rb", 0)), ("os.listdir", ("/w/hermes-home-other",)), ("os.listdir", ("/w",))]

        self.assertEqual(violations(events, [("os.stat", "/w/source")], self.CANARY), [])

    def test_a_file_descriptor_argument_is_not_judged(self):
        self.assertEqual(violations([("open", (7, None, 0))], [], self.CANARY), [])


class WorldCase(unittest.TestCase):
    def setUp(self):
        self.world = World(self)
        self.base = self.world.root
        self.home, self.canary_files, self.canary_dirs = hermes_shaped_home(self.base)
        self.source = os.path.join(self.base, "notes")
        self.state = os.path.join(self.base, "state", "second-brain")
        os.makedirs(self.source)
        with open(os.path.join(self.source, "a.md"), "w", encoding="utf-8") as handle:
            handle.write("# alpha\n\nalpha note text\n")
        self.config = os.path.join(self.base, "config.toml")
        with open(self.config, "w", encoding="utf-8") as handle:
            handle.write(f'schema_version = 1\n[source]\nroot = "{self.source}"\n[state]\ndir = "{self.state}"\n')
        self.environment = {
            "HOME": self.base, "HERMES_HOME": self.home, "XDG_CONFIG_HOME": os.path.join(self.base, "xdg-config"),
            "XDG_STATE_HOME": os.path.join(self.base, "xdg-state"), "XDG_DATA_HOME": os.path.join(self.base, "xdg-data"),
        }

    def run_recorded(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with AuditRecorder() as audit, StatRecorder() as stats:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = main(self.with_config(argv), environment=self.environment)
        return code, stdout.getvalue(), stderr.getvalue(), audit.events, stats.paths

    def with_config(self, argv):
        return [argv[0], "--config", self.config, *argv[1:]]


class ReadOnlyCommandsDoNotTouchTheCanaryTest(WorldCase):
    def test_no_command_opens_stats_lists_or_creates_anything_inside_the_canary_home(self):
        before = exact_snapshot(self.home)
        for name, argv in COMMANDS:
            with self.subTest(command=name):
                code, stdout, _, events, stat_paths = self.run_recorded(argv)

                self.assertEqual(code, 0, stdout)
                self.assertEqual(violations(events, stat_paths, self.home), [])
        self.assertEqual(exact_snapshot(self.home), before)

    def test_the_commands_really_ran_against_the_world(self):
        results = {name: self.run_recorded(argv) for name, argv in COMMANDS}

        self.assertTrue(json.loads(results["doctor"][1])["ok"])
        self.assertEqual(json.loads(results["status"][1])["config"]["source_root"], self.source)
        self.assertEqual(json.loads(results["index"][1])["notes"], 1)
        self.assertEqual(json.loads(results["search"][1])["results"][0]["source_path"], "a.md")
        self.assertTrue(os.path.isdir(self.state))

    def test_the_text_modes_leave_the_canary_alone_too(self):
        before = exact_snapshot(self.home)
        for name, argv in (("doctor", ("doctor",)), ("status", ("status",)), ("index", ("index",)), ("search", ("search", "--", "alpha"))):
            with self.subTest(command=name):
                code, _, _, events, stat_paths = self.run_recorded(argv)

                self.assertEqual(code, 0)
                self.assertEqual(violations(events, stat_paths, self.home), [])
        self.assertEqual(exact_snapshot(self.home), before)

    def test_install_skill_into_the_canary_skills_dir_is_the_only_command_that_may_enter_it(self):
        """The contrast that makes the test above meaningful: install-skill DOES write one file there when told to."""
        skills = os.path.join(self.home, "skills")
        stdout, stderr = io.StringIO(), io.StringIO()
        with AuditRecorder() as audit, StatRecorder() as stats:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = main(["install-skill", "--skill-dir", skills, "--json"], environment=self.environment)

        self.assertEqual(code, 0, stdout.getvalue())
        found = violations(audit.events, stats.paths, self.home)
        self.assertTrue(found)
        self.assertEqual([item for item in found if item[0] == "listing"], [])
        outside_the_contract = [path for _, path in found if not within(path, os.path.join(skills, "second-brain")) and path != skills
                                and path != self.home]
        self.assertEqual(outside_the_contract, [])


class TripwireIsNotVacuousTest(WorldCase):
    def test_a_listing_of_the_hermes_home_by_a_command_is_reported(self):
        honest = cli.COMMANDS["status"]

        def detecting(args, application, presenter, checks):
            os.listdir(self.environment["HERMES_HOME"])
            return honest(args, application, presenter, checks)

        with mock.patch.dict(cli.COMMANDS, {"status": detecting}):
            code, _, _, events, stat_paths = self.run_recorded(("status", "--json"))

        self.assertEqual(code, 0)
        self.assertIn(("listing", self.home), violations(events, stat_paths, self.home))

    def test_a_stat_of_a_canary_file_is_reported(self):
        honest = cli.COMMANDS["doctor"]

        def probing(args, application, presenter, checks):
            os.path.exists(os.path.join(self.home, "config.yaml"))
            return honest(args, application, presenter, checks)

        with mock.patch.dict(cli.COMMANDS, {"doctor": probing}):
            _, _, _, events, stat_paths = self.run_recorded(("doctor", "--json"))

        self.assertIn(("os.stat", os.path.join(self.home, "config.yaml")), violations(events, stat_paths, self.home))

    def test_an_open_of_a_canary_file_is_reported(self):
        honest = cli.COMMANDS["search"]

        def reading(args, application, presenter, checks):
            with open(os.path.join(self.home, ".env"), "rb") as handle:
                handle.read()
            return honest(args, application, presenter, checks)

        self.run_recorded(("index", "--json"))
        with mock.patch.dict(cli.COMMANDS, {"search": reading}):
            _, _, _, events, stat_paths = self.run_recorded(("search", "--json", "--", "alpha"))

        self.assertIn(("open", os.path.join(self.home, ".env")), violations(events, stat_paths, self.home))

    def test_a_directory_created_inside_the_canary_is_reported(self):
        honest = cli.COMMANDS["index"]

        def creating(args, application, presenter, checks):
            os.mkdir(os.path.join(self.home, "skills", "planted"))
            return honest(args, application, presenter, checks)

        with mock.patch.dict(cli.COMMANDS, {"index": creating}):
            _, _, _, events, stat_paths = self.run_recorded(("index", "--json"))

        self.assertIn(("os.mkdir", os.path.join(self.home, "skills", "planted")), violations(events, stat_paths, self.home))


if __name__ == "__main__":
    unittest.main()
