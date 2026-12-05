"""The audit policy judges an event log; it is exercised here with synthetic events only.

Each case pairs a clean log (no violation) with the offending variant, so a policy that approves
everything fails these tests.
"""

import os
import unittest

from .audit_policy import AuditContext, audit_violations

SOURCE = "/w/source"
STATE = "/w/state/second-brain"
CONFIG = "/w/config/config.toml"
CANARY = "/w/sibling-root/CANARY-NAME-1.md"
READ_FLAGS = os.O_RDONLY
WRITE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_TRUNC


def context():
    return AuditContext(
        source_root=SOURCE,
        state_dir=STATE,
        config_file=CONFIG,
        readable_names=frozenset({"a.md", "sub"}),
        allowed_prefixes=("/usr/lib/python3",),
        ignored_paths=frozenset({"/dev/null"}),
    )


def event(name, *args):
    return {"event": name, "args": list(args)}


def violations_of(*events):
    return audit_violations(list(events), context())


class OpenEventsTest(unittest.TestCase):
    def test_reads_of_the_known_places_are_clean(self):
        self.assertEqual(
            violations_of(
                event("open", SOURCE, None, READ_FLAGS),
                event("open", CONFIG, "rb", 0),
                event("open", "/usr/lib/python3/os.py", "rb", 0),
                event("open", "/dev/null", "r", 0),
                event("open", "a.md", None, READ_FLAGS),
                event("open", "sub", None, READ_FLAGS),
                event("open", 7, None, READ_FLAGS),
            ),
            [],
        )

    def test_a_relative_name_that_is_not_a_known_source_name_is_a_violation(self):
        self.assertEqual(len(violations_of(event("open", "link-file.md", None, READ_FLAGS))), 1)

    def test_an_absolute_open_outside_every_allowed_place_is_a_violation(self):
        for path in (CANARY, "/w/.env", "/w/home/.ssh/id_fake", "/etc/passwd", "/w/source-sibling/x"):
            with self.subTest(path=path):
                self.assertEqual(len(violations_of(event("open", path, "r", 0))), 1)

    def test_a_write_open_under_the_source_root_is_a_violation(self):
        for flags, mode in ((WRITE_FLAGS, None), (READ_FLAGS, "w"), (READ_FLAGS, "r+"), (os.O_RDWR, None), (os.O_APPEND, "a")):
            with self.subTest(flags=flags, mode=mode):
                self.assertTrue(violations_of(event("open", SOURCE + "/x.md", mode, flags)))

    def test_a_write_open_under_the_state_dir_is_clean_but_elsewhere_is_not(self):
        self.assertEqual(violations_of(event("open", STATE + "/index/.building-1.sqlite3", "w", WRITE_FLAGS)), [])
        self.assertTrue(violations_of(event("open", "/usr/lib/python3/x.py", "w", WRITE_FLAGS)))
        self.assertTrue(violations_of(event("open", "relative.md", None, WRITE_FLAGS)))

    def test_dotdot_cannot_walk_out_of_an_allowed_place(self):
        self.assertEqual(len(violations_of(event("open", SOURCE + "/../sibling-root/x.md", "r", 0))), 1)


class WriteEventsTest(unittest.TestCase):
    def test_changes_below_the_state_dir_are_clean(self):
        self.assertEqual(
            violations_of(
                event("os.mkdir", STATE + "/index", 0o700, -1),
                event("os.chmod", STATE + "/index", 0o700, -1),
                event("os.rename", STATE + "/index/t", STATE + "/index/index.sqlite3", -1, -1),
                event("os.remove", STATE + "/index/t-journal", -1),
            ),
            [],
        )

    def test_any_change_under_the_source_root_is_a_violation(self):
        for name, arguments in (
            ("os.remove", (SOURCE + "/a.md", -1)),
            ("os.rename", (STATE + "/x", SOURCE + "/a.md", -1, -1)),
            ("os.rename", (SOURCE + "/a.md", STATE + "/x", -1, -1)),
            ("os.mkdir", (SOURCE + "/new", 0o700, -1)),
            ("os.rmdir", (SOURCE + "/sub", -1)),
            ("os.truncate", (SOURCE + "/a.md", 0)),
            ("os.chmod", (SOURCE + "/a.md", 0o600, -1)),
            ("os.symlink", ("anything", SOURCE + "/l", -1)),
            ("os.link", (STATE + "/x", SOURCE + "/l", -1, -1)),
            ("shutil.rmtree", (SOURCE, -1)),
        ):
            with self.subTest(event=name, arguments=arguments):
                self.assertTrue(violations_of(event(name, *arguments)))

    def test_a_change_anywhere_else_is_a_violation_too(self):
        self.assertTrue(violations_of(event("os.remove", "/w/.env", -1)))
        self.assertTrue(violations_of(event("os.remove", "relative-name", 5)))

    def test_creating_missing_parents_of_the_state_dir_is_clean_but_only_by_mkdir(self):
        self.assertEqual(violations_of(event("os.mkdir", "/w/state", 0o777, -1)), [])
        self.assertTrue(violations_of(event("os.mkdir", "/w/other", 0o777, -1)))
        self.assertTrue(violations_of(event("os.mkdir", "/w/state-two", 0o777, -1)))
        self.assertTrue(violations_of(event("os.rmdir", "/w/state", -1)))
        self.assertTrue(violations_of(event("os.chmod", "/w/state", 0o777, -1)))

    def test_a_symlink_target_text_is_not_a_touched_path(self):
        self.assertEqual(violations_of(event("os.symlink", "/anywhere/target", STATE + "/link", -1)), [])


class CapabilityEventsTest(unittest.TestCase):
    def test_network_process_and_native_code_events_are_violations(self):
        for name in (
            "socket.__new__", "socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.exec", "os.system",
            "os.posix_spawn", "os.fork", "ctypes.dlopen", "urllib.Request", "http.client.connect", "ftplib.connect",
            "smtplib.connect",
        ):
            with self.subTest(event=name):
                self.assertEqual(len(violations_of(event(name, "x"))), 1)

    def test_unrelated_events_are_ignored(self):
        self.assertEqual(violations_of(event("import", "json"), event("compile", None, None), event("exec", "<code>")), [])


class SqliteConnectEventsTest(unittest.TestCase):
    def test_memory_and_state_dir_databases_are_clean(self):
        self.assertEqual(
            violations_of(
                event("sqlite3.connect", ":memory:"),
                event("sqlite3.connect", STATE + "/index/index.sqlite3"),
                event("sqlite3.connect", "file:" + STATE + "/index/index.sqlite3?mode=ro"),
            ),
            [],
        )

    def test_a_database_anywhere_else_is_a_violation(self):
        for target in (SOURCE + "/notes.db", "/w/other.db", "file:" + SOURCE + "/x.db?mode=ro", "relative.db"):
            with self.subTest(target=target):
                self.assertEqual(len(violations_of(event("sqlite3.connect", target))), 1)


if __name__ == "__main__":
    unittest.main()
