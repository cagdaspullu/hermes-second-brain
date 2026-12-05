import hashlib
import json
import unittest

from fake_index import FakeIndexReaders
from fake_source_tree import FakeSourceTree, FakeTreeOpener
from fakes import (
    FakeConfigSource,
    FakeInspector,
    UnconfiguredSource,
    config_invalid,
    readable_source,
    valid_raw_config,
)
from hermes_second_brain.adapters.json_presenter import JsonPresenter
from hermes_second_brain.adapters.text_presenter import TextPresenter
from hermes_second_brain.doctor import CheckResult, run_doctor_with_config
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import IndexedNote, IndexMeta
from hermes_second_brain.domain.scan import ScanError, ScanErrorReason
from hermes_second_brain.usecases.build_index import BuildReport
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.report_status import ReportStatus, StatusRequest
from hermes_second_brain.usecases.scan_source import ScanSource

PASSING = (lambda: CheckResult("fts5", True, "SQLite 9.9; Python 3.x"),)
FAILING = (lambda: CheckResult("fts5", False, "no such module: fts5"),)


def doctor_outcome(source, inspector=None, checks=PASSING):
    return run_doctor_with_config(checks, CheckConfig(source, inspector or FakeInspector()), None)


def status_response(source=None, inspector=None, tree=None, readers=None):
    check_config = CheckConfig(source or FakeConfigSource(), inspector or FakeInspector())
    scan_source = ScanSource(FakeTreeOpener(tree or FakeSourceTree({})))
    return ReportStatus(check_config, scan_source, readers or FakeIndexReaders()).execute(StatusRequest(None))


def stale_index_readers(complete=True):
    notes = [IndexedNote("a.md", hashlib.sha256(b"old").hexdigest(), 3, 2), IndexedNote("gone.md", "f" * 64, 1, 1)]
    return FakeIndexReaders(IndexMeta("0.1.0", "r" * 64, complete, 0 if complete else 2), notes)


def build_report(**changes):
    values = dict(notes=2, chunks=5, complete=True, errors=())
    values.update(changes)
    return BuildReport(**values)


def full_source(**changes):
    raw = valid_raw_config(
        state={"dir": "/state/sb"},
        scan={"exclude": ["drafts"], "use_default_excludes": False},
        security={"mode": "standalone"},
    )
    raw.update(changes)
    return FakeConfigSource(raw, environment_consulted=True)


class JsonDoctorTest(unittest.TestCase):
    def render(self, outcome):
        presentation = JsonPresenter().doctor(outcome)
        self.assertEqual(presentation.stderr, "")
        self.assertTrue(presentation.stdout.endswith("\n"))
        return json.loads(presentation.stdout)

    def test_not_configured_lists_only_the_given_checks_and_nulls_the_effective_config(self):
        document = self.render(doctor_outcome(UnconfiguredSource()))

        self.assertEqual(list(document), ["schema_version", "ok", "checks", "config"])
        self.assertEqual(document["schema_version"], 1)
        self.assertTrue(document["ok"])
        self.assertEqual(document["checks"], [{"name": "fts5", "ok": True, "detail": "SQLite 9.9; Python 3.x"}])
        self.assertEqual(
            document["config"],
            {
                "configured": False,
                "file": None,
                "config_env_var_consulted": True,
                "source_root": None,
                "state_dir": None,
                "scan": None,
                "mode": None,
                "provenance": None,
                "source": None,
            },
        )

    def test_configured_reports_the_effective_config_provenance_and_source_facts(self):
        facts = readable_source(canonical_root="/real/notes", writable_by_process=True, mount_read_only=None)

        document = self.render(doctor_outcome(full_source(), FakeInspector(facts)))

        config = document["config"]
        self.assertEqual(list(config), [
            "configured", "file", "config_env_var_consulted", "source_root", "state_dir",
            "scan", "mode", "provenance", "source",
        ])
        self.assertTrue(config["configured"])
        self.assertEqual(config["file"], "/etc/sb/config.toml")
        self.assertTrue(config["config_env_var_consulted"])
        self.assertEqual(config["source_root"], "/real/notes")
        self.assertEqual(config["state_dir"], "/state/sb")
        self.assertEqual(config["scan"], {"exclude": ["drafts"], "use_default_excludes": False})
        self.assertEqual(config["mode"], "standalone")
        self.assertEqual(config["provenance"]["source.root"], "file")
        self.assertEqual(config["provenance"]["state.dir"], "file")
        self.assertEqual(
            config["source"],
            {
                "exists": True,
                "is_directory": True,
                "readable": True,
                "source_writable_by_process": True,
                "source_mount_read_only": None,
            },
        )
        self.assertEqual([c["name"] for c in document["checks"]], ["fts5", "config", "source_root"])

    def test_defaults_are_marked_in_the_provenance(self):
        document = self.render(doctor_outcome(FakeConfigSource()))

        self.assertEqual(
            document["config"]["provenance"],
            {
                "source.root": "file",
                "state.dir": "default",
                "scan.exclude": "default",
                "scan.use_default_excludes": "default",
                "security.mode": "default",
            },
        )

    def test_a_failing_check_makes_the_document_not_ok_and_is_listed(self):
        document = self.render(doctor_outcome(UnconfiguredSource(), checks=FAILING))

        self.assertFalse(document["ok"])
        self.assertEqual(document["checks"][0]["ok"], False)

    def test_a_broken_config_shows_the_file_but_no_effective_values(self):
        outcome = doctor_outcome(FakeConfigSource(read_error=config_invalid("config file not found")))

        config = self.render(outcome)["config"]

        self.assertTrue(config["configured"])
        self.assertEqual(config["file"], "/etc/sb/config.toml")
        self.assertIsNone(config["source_root"])
        self.assertIsNone(config["source"])

    def test_a_bad_source_root_still_shows_effective_config_and_the_facts(self):
        facts = readable_source(canonical_root=None, exists=False, is_directory=False, readable=False, mount_read_only=None)

        document = self.render(doctor_outcome(FakeConfigSource(), FakeInspector(facts)))

        self.assertEqual(document["config"]["source_root"], "/notes")
        self.assertFalse(document["config"]["source"]["exists"])
        self.assertFalse(document["ok"])


class JsonStatusAndErrorTest(unittest.TestCase):
    def test_status_document_has_stable_keys_and_the_index_placeholder(self):
        presentation = JsonPresenter().status(status_response(full_source()))

        document = json.loads(presentation.stdout)
        self.assertEqual(list(document), ["schema_version", "ok", "config", "index"])
        self.assertEqual(document["schema_version"], 1)
        self.assertTrue(document["ok"])
        self.assertEqual(document["index"], {"present": False, "state": "not_built"})
        self.assertEqual(document["config"]["state_dir"], "/state/sb")
        self.assertEqual(presentation.stderr, "")

    def test_status_index_section_of_a_built_index_lists_the_documented_keys_in_order(self):
        tree = FakeSourceTree({"a.md": b"new", "b.md": b"added"})

        document = json.loads(JsonPresenter().status(status_response(tree=tree, readers=stale_index_readers())).stdout)

        self.assertEqual(
            document["index"],
            {
                "present": True,
                "state": "stale",
                "schema_version": 1,
                "built_by_version": "0.1.0",
                "notes": 2,
                "chunks": 3,
                "complete": True,
                "added": 1,
                "updated": 1,
                "deleted": 1,
            },
        )
        self.assertEqual(
            list(document["index"]),
            ["present", "state", "schema_version", "built_by_version", "notes", "chunks", "complete", "added", "updated", "deleted"],
        )

    def test_status_source_section_ends_with_the_scan_counts(self):
        tree = FakeSourceTree({"a.md": b"x", "b.md": b"y", "bad.md": b"\xff"})

        document = json.loads(JsonPresenter().status(status_response(full_source(), tree=tree)).stdout)

        source = document["config"]["source"]
        self.assertEqual(list(source)[-1], "scan")
        self.assertEqual(source["scan"], {"notes": 2, "errors": 1})
        self.assertEqual(list(source["scan"]), ["notes", "errors"])
        self.assertIs(source["exists"], True)

    def test_index_document_of_a_complete_build(self):
        presentation = JsonPresenter().index(build_report())

        document = json.loads(presentation.stdout)
        self.assertEqual(list(document), ["schema_version", "ok", "notes", "chunks", "complete", "errors"])
        self.assertEqual(document, {"schema_version": 1, "ok": True, "notes": 2, "chunks": 5, "complete": True, "errors": []})
        self.assertEqual(presentation.stderr, "")

    def test_index_document_of_an_incomplete_build_lists_every_error_and_carries_the_error_object(self):
        errors = (ScanError("bad.md", ScanErrorReason.NOT_UTF8), ScanError("nul.md", ScanErrorReason.HAS_NUL))

        document = json.loads(JsonPresenter().index(build_report(complete=False, errors=errors)).stdout)

        self.assertEqual(
            list(document), ["schema_version", "ok", "notes", "chunks", "complete", "errors", "error"]
        )
        self.assertFalse(document["ok"])
        self.assertFalse(document["complete"])
        self.assertEqual(
            document["errors"],
            [{"source_path": "bad.md", "reason": "not_utf8"}, {"source_path": "nul.md", "reason": "has_nul"}],
        )
        self.assertEqual(document["error"]["code"], "INDEX_INCOMPLETE")
        self.assertIn("2", document["error"]["message"])

    def test_error_document_carries_code_and_message_on_stdout(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "source.root is required")

        presentation = JsonPresenter().error(error)

        self.assertEqual(
            json.loads(presentation.stdout),
            {"schema_version": 1, "error": {"code": "CONFIG_INVALID", "message": "source.root is required"}},
        )
        self.assertEqual(list(json.loads(presentation.stdout)), ["schema_version", "error"])
        self.assertEqual(presentation.stderr, "")


class TextDoctorTest(unittest.TestCase):
    def test_config_free_run_keeps_the_legacy_stdout_and_notes_the_missing_config_on_stderr(self):
        presentation = TextPresenter().doctor(doctor_outcome(UnconfiguredSource()))

        self.assertEqual(presentation.stdout, "ok    fts5: SQLite 9.9; Python 3.x\n")
        self.assertEqual(presentation.stderr, "config: not configured (optional for doctor)\n")

    def test_config_free_failure_keeps_the_legacy_line(self):
        presentation = TextPresenter().doctor(doctor_outcome(UnconfiguredSource(), checks=FAILING))

        self.assertEqual(presentation.stdout, "FAIL  fts5: no such module: fts5\n")

    def test_configured_run_prints_checks_then_the_effective_config_with_provenance(self):
        presentation = TextPresenter().doctor(doctor_outcome(full_source(), FakeInspector(readable_source(canonical_root="/real/notes"))))

        lines = presentation.stdout.splitlines()
        self.assertEqual(lines[0], "ok    fts5: SQLite 9.9; Python 3.x")
        self.assertEqual(lines[1], "ok    config: loaded /etc/sb/config.toml")
        self.assertTrue(lines[2].startswith("ok    source_root: /real/notes"))
        for expected in (
            "config file: /etc/sb/config.toml",
            "SECOND_BRAIN_CONFIG consulted: yes",
            "source root: /real/notes (file)",
            "state dir: /state/sb (file)",
            'scan.exclude: ["drafts"] (file)',
            "scan.use_default_excludes: no (file)",
            "security.mode: standalone (file)",
            "source exists: yes",
            "source is a directory: yes",
            "source readable: yes",
            "source writable by this process: no",
            "source on read-only mount: yes",
        ):
            self.assertIn(expected, lines)
        self.assertEqual(presentation.stderr, "")

    def test_defaults_are_marked_and_unknown_mount_state_is_spelled_out(self):
        facts = readable_source(mount_read_only=None)

        lines = TextPresenter().doctor(doctor_outcome(FakeConfigSource(), FakeInspector(facts))).stdout.splitlines()

        self.assertIn("state dir: /state/default (default)", lines)
        self.assertIn("scan.exclude: [] (default)", lines)
        self.assertIn("SECOND_BRAIN_CONFIG consulted: no", lines)
        self.assertIn("source on read-only mount: unknown", lines)

    def test_a_broken_config_prints_the_failing_check_and_the_file_only(self):
        outcome = doctor_outcome(FakeConfigSource(read_error=config_invalid("config file not found")))

        stdout = TextPresenter().doctor(outcome).stdout

        self.assertIn("FAIL  config: config file not found", stdout)
        self.assertIn("config file: /etc/sb/config.toml", stdout)
        self.assertNotIn("source root:", stdout)


class TextStatusAndErrorTest(unittest.TestCase):
    def test_status_prints_the_effective_config_and_the_index_placeholder(self):
        presentation = TextPresenter().status(status_response(full_source()))

        lines = presentation.stdout.splitlines()
        self.assertIn("config file: /etc/sb/config.toml", lines)
        self.assertIn("source root: /notes (file)", lines)
        self.assertEqual(lines[-2:], ["index present: no", "index state: not_built"])
        self.assertEqual(presentation.stderr, "")

    def test_status_prints_the_scan_counts_between_the_source_facts_and_the_index(self):
        tree = FakeSourceTree({"a.md": b"x", "b.md": b"y", "bad.md": b"\xff"})

        lines = TextPresenter().status(status_response(full_source(), tree=tree)).stdout.splitlines()

        self.assertEqual(
            lines[-4:], ["source notes: 2", "source scan errors: 1", "index present: no", "index state: not_built"]
        )

    def test_status_of_a_built_index_adds_its_facts_after_the_two_placeholder_lines(self):
        tree = FakeSourceTree({"a.md": b"new", "b.md": b"added"})

        lines = TextPresenter().status(status_response(tree=tree, readers=stale_index_readers(complete=False))).stdout.splitlines()

        self.assertEqual(
            lines[-8:],
            [
                "index present: yes",
                "index state: stale",
                "index schema version: 1",
                "index built by: 0.1.0",
                "index notes: 2",
                "index chunks: 3",
                "index complete: no",
                "index changes since build: 1 added, 1 updated, 1 deleted",
            ],
        )

    def test_index_prints_the_counts(self):
        presentation = TextPresenter().index(build_report())

        self.assertEqual(presentation.stdout, "index built: 2 notes, 5 chunks\nindex complete: yes\n")
        self.assertEqual(presentation.stderr, "")

    def test_an_incomplete_index_lists_the_errors_on_stdout_and_the_code_on_stderr(self):
        errors = (ScanError("bad\x1b.md", ScanErrorReason.NOT_UTF8),)

        presentation = TextPresenter().index(build_report(complete=False, errors=errors))

        self.assertEqual(
            presentation.stdout.splitlines(),
            ["index built: 2 notes, 5 chunks", "index complete: no", "not indexed: bad\\x1b.md (not_utf8)"],
        )
        self.assertTrue(presentation.stderr.startswith("error: INDEX_INCOMPLETE: "), presentation.stderr)

    def test_error_goes_to_stderr_with_code_and_message(self):
        error = SecondBrainError(ErrorCode.SOURCE_NOT_READ_ONLY, "needs a read-only mount")

        presentation = TextPresenter().error(error)

        self.assertEqual(presentation.stdout, "")
        self.assertEqual(presentation.stderr, "error: SOURCE_NOT_READ_ONLY: needs a read-only mount\n")

    def test_control_characters_are_made_visible_in_every_text_output(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "bad \x1b[31m\u202e\x85 key\ttab")

        stderr = TextPresenter().error(error).stderr

        self.assertEqual(stderr, "error: CONFIG_INVALID: bad \\x1b[31m\\u202e\\x85 key\ttab\n")

    def test_paths_with_control_characters_are_escaped_in_the_config_listing(self):
        source = FakeConfigSource(valid_raw_config(source={"root": "/no\x1btes"}))
        inspector = FakeInspector(readable_source(canonical_root="/no\x1btes"))

        stdout = TextPresenter().status(status_response(source, inspector)).stdout

        self.assertNotIn("\x1b", stdout)
        self.assertIn("/no\\x1btes", stdout)


if __name__ == "__main__":
    unittest.main()
