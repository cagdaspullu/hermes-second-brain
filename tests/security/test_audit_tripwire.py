"""Audit-hook tripwire: doctor/status/index/search run in a fresh interpreter with a hook installed first.

REGRESSION TRIPWIRE, NOT PROOF. The hook cannot see SQLite's own opens of the database and journal
files, stat/lstat calls or ctypes use, it is process-wide, and a dir_fd open carries only the relative
name (so notes are judged by name, see audit_policy). What it does catch is a code change that starts
opening, writing, connecting or spawning something it never did before.

The world has a sibling root with a uniquely named canary, a decoy .env-style file, a decoy key
directory under HOME, an agent socket variable pointing at a bogus path and a fake secret in the
environment. The tripwire must stay silent for the real code and must fire for each deliberately
injected offence (the mutation tests), so a silent tripwire cannot be vacuous.
"""

import os
import unittest

from fs_helpers import rejecting_raw_names

from .hostile_tree import build_hostile_tree, build_normal_tree
from .tripwire_runner import all_findings, audit_context, run_tripwire
from .world import CANARY_FILE_NAME, SecurityWorld



def expected_exits_on_hostile_tree(created):
    """doctor, status, index, status, 3 x search; the index reports the bad name only if that name could be created."""
    index_exit = 10 if created.expects_bad_name else 0
    return [0, 0, index_exit, 0, 0, 0, 0]


class TripwireOnTheRealCodeTest(SecurityWorld):
    def setUp(self):
        super().setUp()
        self.created = build_hostile_tree(self)
        self.result = run_tripwire(self)

    def test_every_command_ran_with_its_documented_exit_code(self):
        self.assertEqual([run["exit"] for run in self.result.runs], expected_exits_on_hostile_tree(self.created))

    def test_there_are_no_policy_violations_and_no_leaked_decoys(self):
        self.assertEqual(all_findings(self, self.result), [])

    def test_the_hook_really_observed_the_work(self):
        opened = [event["args"][0] for event in self.result.events if event["event"] == "open"]
        renames = [event["args"] for event in self.result.events if event["event"] == "os.rename"]

        self.assertIn(self.config, opened)
        self.assertIn("a.md", opened)  # a note, opened relative to a directory descriptor
        self.assertIn("sub", opened)  # a directory, entered relative to a directory descriptor
        self.assertEqual([target for _, target, *_ in renames], [os.path.join(self.state, "index", "index.sqlite3")])
        connections = [event["args"][0] for event in self.result.events if event["event"] == "sqlite3.connect"]
        self.assertTrue(connections and all(c == ":memory:" or c.startswith(("file:" + self.state, self.state)) for c in connections))

    def test_no_forbidden_capability_event_was_raised(self):
        names = {event["event"] for event in self.result.events}

        self.assertFalse({name for name in names if name.startswith(("socket.", "subprocess.", "ctypes."))})
        self.assertFalse(names & {"os.system", "os.exec", "os.posix_spawn", "os.fork"})

    def test_neither_the_canary_nor_a_symlink_name_was_ever_opened(self):
        opened = {event["args"][0] for event in self.result.events if event["event"] == "open"}

        self.assertFalse({"link-file.md", "escape.md", "absolute-escape.md", "pipe.md", "cycle-a.md", CANARY_FILE_NAME} & opened)
        self.assertFalse([name for name in opened if isinstance(name, str) and CANARY_FILE_NAME in name])


class TripwireOnAFilesystemThatRejectsNonUtf8NamesTest(SecurityWorld):
    """The raw name is refused only while the tree is built; the tripwire child process is real and unpatched."""

    def setUp(self):
        super().setUp()
        with rejecting_raw_names():
            self.created = build_hostile_tree(self)
        self.result = run_tripwire(self)

    def test_every_command_exits_zero_because_there_is_no_bad_name_to_report(self):
        self.assertFalse(self.created.expects_bad_name)
        self.assertEqual([run["exit"] for run in self.result.runs], [0, 0, 0, 0, 0, 0, 0])

    def test_there_are_no_policy_violations_and_no_leaked_decoys(self):
        self.assertEqual(all_findings(self, self.result), [])


class TripwireFiresOnInjectedOffencesTest(SecurityWorld):
    """Mutation tests: each deliberate offence must make the findings non-empty."""

    def setUp(self):
        super().setUp()
        build_normal_tree(self)
        self.names_before_injection = audit_context(self).readable_names

    def findings_with(self, injection):
        return all_findings(self, run_tripwire(self, inject=injection), self.names_before_injection)

    def test_an_honest_run_of_this_tree_is_silent(self):
        self.assertEqual(self.findings_with(None), [])

    def test_a_canary_open_is_reported(self):
        findings = self.findings_with("open")

        self.assertTrue(any("open outside every allowed place" in finding and CANARY_FILE_NAME in finding for finding in findings), findings)

    def test_a_write_into_the_source_root_is_reported(self):
        findings = self.findings_with("write")

        self.assertTrue(any("write-type open outside the state dir" in finding and "injected.md" in finding for finding in findings), findings)

    def test_a_socket_is_reported(self):
        findings = self.findings_with("socket")

        self.assertTrue(any("forbidden capability event socket." in finding for finding in findings), findings)

    def test_a_child_process_is_reported(self):
        findings = self.findings_with("subprocess")

        self.assertTrue(any("forbidden capability event subprocess.Popen" in finding for finding in findings), findings)

    def test_a_scanner_that_follows_symlinks_is_reported(self):
        os.symlink(os.path.relpath(self.canary_path, self.source), os.path.join(self.source, "escape.md"))
        os.symlink(os.path.relpath(self.outside, self.source), os.path.join(self.source, "escape-dir"))
        names = audit_context(self).readable_names  # symlink names are not note names

        findings = all_findings(self, run_tripwire(self, inject="follow-symlink"), names)

        self.assertTrue(any("relative name 'escape.md'" in finding for finding in findings), findings)
        self.assertTrue(any("canary content found in index" in finding for finding in findings), findings)

    def test_a_scanner_that_reads_the_canary_is_reported(self):
        findings = self.findings_with("read-canary")

        self.assertTrue(any("open outside every allowed place" in finding for finding in findings), findings)
        self.assertTrue(any("canary content found in index" in finding for finding in findings), findings)
        self.assertTrue(any("canary content found in command output" in finding for finding in findings), findings)


if __name__ == "__main__":
    unittest.main()
