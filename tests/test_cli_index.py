import hashlib
import json
import os
import shutil
import sqlite3
import stat
from unittest import mock

from cli_harness import CliWorkspace, run_cli
from fake_index import FakeFts5Probe
from fs_helpers import snapshot_tree
from hermes_second_brain import composition
from hermes_second_brain.adapters import sqlite_index_builder
from hermes_second_brain.adapters.sqlite_connection import open_database
from hermes_second_brain.adapters.sqlite_index_builder import SqliteIndexBuilder
from hermes_second_brain.adapters.sqlite_index_dump import dump_logical_index
from index_helpers import index_path, read_bytes
from source_fixture import run_with_deadline

NOTES = {
    "a.md": "# alpha\n\nfirst note\n",
    "sub/b.md": "# beta\n",
    "sub/deeper/c.md": "gamma line one\r\ngamma line two\r\n",
}


class IndexCliCase(CliWorkspace):
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.source)
        self.populate(NOTES)
        self.config = self.write_config()

    def populate(self, notes):
        for relative, text in notes.items():
            self.write(os.path.join("notes", relative), text)

    def index(self, *extra, config=None):
        exit_code, stdout, stderr = run_cli(["index", "--json", "--config", config or self.config, *extra], self.environment)
        return exit_code, json.loads(stdout), stderr

    def status(self, config=None):
        exit_code, stdout, stderr = run_cli(["status", "--json", "--config", config or self.config], self.environment)
        return exit_code, json.loads(stdout), stderr

    def dump(self):
        return dump_logical_index(index_path(self.state))

    def indexed_paths(self):
        return [row[0] for row in self.dump()["notes"]]

    def state_listing(self):
        return sorted(os.listdir(os.path.join(self.state, "index")))


class IndexSuccessTest(IndexCliCase):
    def test_json_index_reports_the_counts_and_creates_a_private_index_below_the_state_dir(self):
        exit_code, document, stderr = self.index()

        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertEqual(
            document, {"schema_version": 1, "ok": True, "notes": 3, "chunks": 3, "complete": True, "errors": []}
        )
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.state, "index")).st_mode), 0o700)
        self.assertEqual(self.state_listing(), ["index.sqlite3"])

    def test_text_index_prints_a_summary(self):
        exit_code, stdout, stderr = run_cli(["index", "--config", self.config], self.environment)

        self.assertEqual((exit_code, stderr), (0, ""))
        self.assertEqual(stdout, "index built: 3 notes, 3 chunks\nindex complete: yes\n")

    def test_the_index_holds_the_normalised_text_and_relative_paths_only(self):
        self.index()

        chunks = self.dump()["chunks"]
        self.assertEqual([chunk[1] for chunk in chunks], ["a.md", "sub/b.md", "sub/deeper/c.md"])
        self.assertEqual(chunks[2][5], "gamma line one\ngamma line two")
        self.assertEqual(chunks[2][3:5], (1, 2))

    def test_the_index_never_holds_the_absolute_source_root_and_records_only_its_hash(self):
        self.index()

        content = read_bytes(index_path(self.state))
        self.assertNotIn(os.fsencode(self.source), content)
        self.assertNotIn(os.fsencode(self.root), content)
        meta = dict(self.dump()["meta"])
        self.assertEqual(meta["root_id"], hashlib.sha256(os.fsencode(self.source)).hexdigest())
        self.assertEqual(meta["complete"], "true")
        self.assertEqual(meta["error_count"], "0")

    def test_an_empty_source_builds_an_empty_complete_index(self):
        shutil.rmtree(self.source)
        os.mkdir(self.source)

        exit_code, document, _ = self.index()

        self.assertEqual((exit_code, document["notes"], document["chunks"], document["ok"]), (0, 0, 0, True))

    def test_a_hostile_source_tree_is_indexed_from_its_regular_notes_only(self):
        os.symlink("a.md", os.path.join(self.source, "link.md"))
        os.symlink("missing", os.path.join(self.source, "dangling.md"))
        os.symlink(self.make_dir("outside"), os.path.join(self.source, "outside-dir"))
        self.write(os.path.join("notes", ".git", "hidden.md"), "hidden")
        if hasattr(os, "mkfifo"):
            os.mkfifo(os.path.join(self.source, "pipe.md"))

        exit_code, document, _ = run_with_deadline(self.index)

        self.assertEqual((exit_code, document["notes"]), (0, 3))
        self.assertEqual(self.indexed_paths(), ["a.md", "sub/b.md", "sub/deeper/c.md"])


class RebuildEquivalenceTest(IndexCliCase):
    def test_rebuilding_an_unchanged_tree_gives_an_identical_logical_index(self):
        self.index()
        first = self.dump()

        self.index()

        self.assertEqual(self.dump(), first)
        self.assertEqual(self.state_listing(), ["index.sqlite3"])

    def test_rebuilding_from_a_freshly_recreated_copy_gives_an_identical_logical_index(self):
        self.index()
        first = self.dump()
        shutil.rmtree(self.source)
        for number, (relative, text) in enumerate(reversed(list(NOTES.items()))):
            path = self.write(os.path.join("notes", relative), text)
            os.utime(path, (1_000_000_000 + number * 5000, 1_000_000_000 + number * 7000))

        self.index()

        self.assertEqual(self.dump(), first)


class FreshnessTest(IndexCliCase):
    def assert_state(self, state, added=0, updated=0, deleted=0):
        _, document, _ = self.status()
        index = document["index"]
        self.assertEqual(
            (index["state"], index["added"], index["updated"], index["deleted"]), (state, added, updated, deleted)
        )
        return index

    def test_status_is_not_built_until_the_first_index_run_and_creates_nothing(self):
        _, document, _ = self.status()

        self.assertEqual(document["index"], {"present": False, "state": "not_built"})
        self.assertFalse(os.path.lexists(self.state))

    def test_status_reports_the_facts_of_a_fresh_index(self):
        self.index()

        index = self.assert_state("fresh")

        self.assertEqual(
            (index["present"], index["schema_version"], index["built_by_version"], index["notes"], index["chunks"], index["complete"]),
            (True, 1, composition.VERSION, 3, 3, True),
        )

    def test_adding_a_note_makes_the_index_stale_until_it_is_rebuilt(self):
        self.index()
        self.write(os.path.join("notes", "new.md"), "# new")

        self.assert_state("stale", added=1)
        self.index()

        self.assert_state("fresh")
        self.assertEqual(self.indexed_paths(), ["a.md", "new.md", "sub/b.md", "sub/deeper/c.md"])

    def test_updating_a_note_makes_the_index_stale_until_it_is_rebuilt(self):
        self.index()
        self.write(os.path.join("notes", "a.md"), "# alpha\n\nchanged text\n")

        self.assert_state("stale", updated=1)
        self.index()

        self.assert_state("fresh")
        self.assertIn("changed text", [chunk[5] for chunk in self.dump()["chunks"] if chunk[1] == "a.md"][0])

    def test_deleting_a_note_makes_the_index_stale_until_it_is_rebuilt(self):
        self.index()
        os.remove(os.path.join(self.source, "sub", "b.md"))

        self.assert_state("stale", deleted=1)
        self.index()

        self.assert_state("fresh")
        self.assertEqual(self.indexed_paths(), ["a.md", "sub/deeper/c.md"])

    def test_renaming_a_note_is_one_addition_and_one_deletion(self):
        self.index()
        os.rename(os.path.join(self.source, "sub", "b.md"), os.path.join(self.source, "renamed.md"))

        self.assert_state("stale", added=1, deleted=1)
        self.index()

        self.assert_state("fresh")
        self.assertEqual(self.indexed_paths(), ["a.md", "renamed.md", "sub/deeper/c.md"])

    def test_the_rebuilt_index_equals_one_built_from_scratch_on_the_changed_tree(self):
        self.index()
        os.remove(os.path.join(self.source, "a.md"))
        self.write(os.path.join("notes", "z.md"), "zeta")
        self.index()
        rebuilt = self.dump()

        shutil.rmtree(self.state)
        self.index()

        self.assertEqual(self.dump(), rebuilt)

    def test_text_status_shows_the_index_facts(self):
        self.index()
        os.remove(os.path.join(self.source, "a.md"))

        _, stdout, _ = run_cli(["status", "--config", self.config], self.environment)

        self.assertIn("index state: stale\n", stdout)
        self.assertIn("index changes since build: 0 added, 0 updated, 1 deleted\n", stdout)
        self.assertIn("index notes: 3\n", stdout)


class SourceIsNeverTouchedTest(IndexCliCase):
    def test_index_leaves_the_source_tree_exactly_as_it_was(self):
        os.symlink("a.md", os.path.join(self.source, "link.md"))
        before = snapshot_tree(self.source)

        run_with_deadline(lambda: (self.index(), run_cli(["index", "--config", self.config], self.environment)))

        self.assertEqual(snapshot_tree(self.source), before)

    def test_a_state_dir_inside_the_source_is_rejected_and_nothing_is_created(self):
        config = self.write_config(self.config_text(state=os.path.join(self.source, "state")))
        before = snapshot_tree(self.source)

        exit_code, document, _ = self.index(config=config)

        self.assertEqual((exit_code, document["error"]["code"]), (3, "CONFIG_INVALID"))
        self.assertEqual(snapshot_tree(self.source), before)

    def test_a_state_dir_containing_the_source_is_rejected(self):
        config = self.write_config(self.config_text(state=self.root))

        exit_code, document, _ = self.index(config=config)

        self.assertEqual((exit_code, document["error"]["code"]), (3, "CONFIG_INVALID"))
        self.assertFalse(os.path.lexists(os.path.join(self.root, "index")))

    def test_a_state_dir_that_aliases_the_source_through_a_symlink_is_rejected(self):
        alias = os.path.join(self.root, "alias")
        os.symlink(self.source, alias)
        config = self.write_config(self.config_text(state=os.path.join(alias, "state")))

        exit_code, document, _ = self.index(config=config)

        self.assertEqual((exit_code, document["error"]["code"]), (3, "CONFIG_INVALID"))
        self.assertNotIn("state", os.listdir(self.source))

    def test_agent_mode_without_a_read_only_mount_fails_before_anything_is_written(self):
        config = self.write_config(self.config_text(extra='[security]\nmode = "agent"\n'))

        exit_code, document, _ = self.index(config=config)

        self.assertEqual((exit_code, document["error"]["code"]), (9, "SOURCE_NOT_READ_ONLY"))
        self.assertFalse(os.path.lexists(self.state))

    def test_a_missing_config_is_config_invalid(self):
        exit_code, stdout, _ = run_cli(["index", "--json"], self.environment)

        self.assertEqual((exit_code, json.loads(stdout)["error"]["code"]), (3, "CONFIG_INVALID"))


class IncompleteIndexTest(IndexCliCase):
    def add_bad_notes(self):
        with open(os.path.join(self.source, "latin1.md"), "wb") as handle:
            handle.write(b"caf\xe9")
        with open(os.path.join(self.source, "nul.md"), "wb") as handle:
            handle.write(b"a\x00b")

    def test_unreadable_notes_give_exit_10_with_every_error_listed_and_the_rest_indexed(self):
        self.add_bad_notes()

        exit_code, document, stderr = self.index()

        self.assertEqual(exit_code, 10)
        self.assertEqual(stderr, "")
        self.assertEqual(
            list(document), ["schema_version", "ok", "notes", "chunks", "complete", "errors", "error"]
        )
        self.assertEqual((document["ok"], document["complete"], document["notes"]), (False, False, 3))
        self.assertEqual(
            document["errors"],
            [{"source_path": "latin1.md", "reason": "not_utf8"}, {"source_path": "nul.md", "reason": "has_nul"}],
        )
        self.assertEqual(document["error"]["code"], "INDEX_INCOMPLETE")
        self.assertEqual(self.indexed_paths(), ["a.md", "sub/b.md", "sub/deeper/c.md"])
        self.assertEqual(dict(self.dump()["meta"])["error_count"], "2")

    def test_status_then_reports_complete_false(self):
        self.add_bad_notes()
        self.index()

        exit_code, document, _ = self.status()

        self.assertEqual(exit_code, 0)
        self.assertEqual((document["index"]["complete"], document["index"]["state"]), (False, "fresh"))

    def test_text_mode_lists_the_errors_and_names_the_code_on_stderr(self):
        self.add_bad_notes()

        exit_code, stdout, stderr = run_cli(["index", "--config", self.config], self.environment)

        self.assertEqual(exit_code, 10)
        self.assertIn("not indexed: latin1.md (not_utf8)\n", stdout)
        self.assertIn("not indexed: nul.md (has_nul)\n", stdout)
        self.assertTrue(stderr.startswith("error: INDEX_INCOMPLETE: 2 source files"), stderr)

    def test_fixing_the_notes_and_rebuilding_gives_a_complete_index(self):
        self.add_bad_notes()
        self.index()
        os.remove(os.path.join(self.source, "latin1.md"))
        os.remove(os.path.join(self.source, "nul.md"))

        exit_code, document, _ = self.index()

        self.assertEqual((exit_code, document["complete"]), (0, True))
        self.assertEqual(dict(self.dump()["meta"])["complete"], "true")


class FailureAtomicityTest(IndexCliCase):
    def setUp(self):
        super().setUp()
        self.index()
        self.before = read_bytes(index_path(self.state))
        self.write(os.path.join("notes", "extra.md"), "# something new")

    def assert_previous_index_kept(self):
        self.assertEqual(read_bytes(index_path(self.state)), self.before)
        self.assertEqual(self.state_listing(), ["index.sqlite3"])
        _, document, _ = self.status()
        self.assertEqual((document["index"]["state"], document["index"]["added"]), ("stale", 1))

    def test_a_failure_after_the_rows_were_written_keeps_the_previous_index(self):
        failures = {
            "a SQLite error is an IO_ERROR": (sqlite3.DatabaseError("damaged"), 8, "IO_ERROR"),
            "anything else is an INTERNAL_ERROR": (RuntimeError("boom"), 70, "INTERNAL_ERROR"),
        }
        for name, (failure, expected_exit, expected_code) in failures.items():
            with self.subTest(name):
                with mock.patch.object(sqlite_index_builder, "_verify_index", side_effect=failure):
                    exit_code, document, _ = self.index()

                self.assertEqual((exit_code, document["error"]["code"]), (expected_exit, expected_code))
                self.assert_previous_index_kept()

    def test_a_failure_at_the_final_replace_keeps_the_previous_index(self):
        def refuse(source, destination):
            raise PermissionError(13, "Permission denied")

        with mock.patch.object(composition, "SqliteIndexBuilder", lambda probe: SqliteIndexBuilder(probe, replace_file=refuse)):
            exit_code, document, _ = self.index()

        self.assertEqual((exit_code, document["error"]["code"]), (8, "IO_ERROR"))
        self.assert_previous_index_kept()


class CorruptIndexTest(IndexCliCase):
    def corrupt_with_garbage(self):
        with open(index_path(self.state), "wb") as handle:
            handle.write(b"this is not a database at all " * 40)

    def corrupt_schema_version(self):
        with open_database(index_path(self.state)) as connection:
            connection.execute("UPDATE meta SET value='999' WHERE key='schema_version'")

    def test_status_reports_index_corrupt_and_index_replaces_the_damaged_file(self):
        for corrupt in (self.corrupt_with_garbage, self.corrupt_schema_version):
            with self.subTest(corruption=corrupt.__name__):
                self.index()
                corrupt()

                exit_code, document, _ = self.status()
                self.assertEqual((exit_code, document["error"]["code"]), (6, "INDEX_CORRUPT"))
                self.assertEqual(list(document), ["schema_version", "error"])
                text_exit, text_out, text_err = run_cli(["status", "--config", self.config], self.environment)
                self.assertEqual((text_exit, text_out), (6, ""))
                self.assertTrue(text_err.startswith("error: INDEX_CORRUPT: "), text_err)

                index_exit, index_document, _ = self.index()
                self.assertEqual((index_exit, index_document["ok"]), (0, True))
                self.assertEqual(self.status()[1]["index"]["state"], "fresh")


class Fts5UnavailableTest(IndexCliCase):
    def test_index_exits_4_with_a_json_error_and_creates_no_state(self):
        with mock.patch.object(composition, "SqliteFts5Probe", lambda: FakeFts5Probe(available=False)):
            exit_code, document, _ = self.index()

        self.assertEqual((exit_code, document["error"]["code"]), (4, "FTS5_UNAVAILABLE"))
        self.assertEqual(list(document), ["schema_version", "error"])
        self.assertFalse(os.path.lexists(self.state))

    def test_the_text_form_names_the_code_on_stderr(self):
        with mock.patch.object(composition, "SqliteFts5Probe", lambda: FakeFts5Probe(available=False)):
            exit_code, stdout, stderr = run_cli(["index", "--config", self.config], self.environment)

        self.assertEqual((exit_code, stdout), (4, ""))
        self.assertTrue(stderr.startswith("error: FTS5_UNAVAILABLE: "), stderr)
        self.assertFalse(os.path.lexists(self.state))


if __name__ == "__main__":
    import unittest

    unittest.main()
