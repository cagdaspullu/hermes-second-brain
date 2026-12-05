import unittest

import hashlib

from fake_index import FakeIndexReaders
from fake_source_tree import FakeSourceTree, FakeTreeOpener, UnreadableFile
from fakes import FakeConfigSource, FakeInspector, UnconfiguredSource, readable_source, valid_raw_config
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import IndexedNote, IndexMeta
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.report_status import ReportStatus, ScanSummary, StatusRequest
from hermes_second_brain.usecases.scan_source import ScanSource


def report_status(source, inspector=None, config_path=None, tree=None, opener=None, readers=None):
    check_config = CheckConfig(source, inspector or FakeInspector())
    opener = opener or FakeTreeOpener(tree or FakeSourceTree({}))
    readers = readers or FakeIndexReaders()
    return ReportStatus(check_config, ScanSource(opener), readers).execute(StatusRequest(config_path))


class ReportStatusTest(unittest.TestCase):
    def test_reports_the_effective_config_and_an_index_that_is_not_built_yet(self):
        response = report_status(FakeConfigSource(), config_path="/given.toml")

        self.assertEqual(response.config.config.source_root, "/notes")
        self.assertTrue(response.config.ok)
        self.assertFalse(response.index.present)
        self.assertEqual(response.index.state, "not_built")

    def test_forwards_the_explicit_config_path(self):
        source = FakeConfigSource()

        report_status(source, config_path="/given.toml")

        self.assertEqual(source.located_with, ["/given.toml"])

    def test_fails_closed_on_an_invalid_config(self):
        with self.assertRaises(SecondBrainError) as caught:
            report_status(FakeConfigSource(valid_raw_config(bogus=1)))

        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)

    def test_fails_closed_when_the_source_root_is_missing(self):
        facts = readable_source(canonical_root=None, exists=False, is_directory=False, readable=False)

        with self.assertRaises(SecondBrainError) as caught:
            report_status(FakeConfigSource(), FakeInspector(facts))

        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)

    def test_fails_closed_in_agent_mode_without_a_read_only_mount(self):
        raw = valid_raw_config(security={"mode": "agent"})

        with self.assertRaises(SecondBrainError) as caught:
            report_status(FakeConfigSource(raw), FakeInspector(readable_source(mount_read_only=None)))

        self.assertIs(caught.exception.code, ErrorCode.SOURCE_NOT_READ_ONLY)

    def test_fails_closed_when_no_config_is_discoverable(self):
        with self.assertRaises(SecondBrainError) as caught:
            report_status(UnconfiguredSource())

        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)



class ReportStatusScanTest(unittest.TestCase):
    TREE = {"a.md": b"alpha", "d": {"b.md": b"beta", "bad.md": b"\xff", "locked.md": UnreadableFile()}, "skip.txt": b"x"}

    def test_reports_how_many_notes_and_scan_errors_the_source_holds(self):
        response = report_status(FakeConfigSource(), tree=FakeSourceTree(self.TREE))

        self.assertEqual(response.scan, ScanSummary(notes=2, errors=2))

    def test_scans_the_canonical_source_root_with_the_configured_excludes(self):
        raw = valid_raw_config(scan={"exclude": ["d"], "use_default_excludes": True})
        opener = FakeTreeOpener(FakeSourceTree(self.TREE))
        inspector = FakeInspector(readable_source(canonical_root="/canonical/notes"))

        response = report_status(FakeConfigSource(raw), inspector, opener=opener)

        self.assertEqual(opener.roots, ["/canonical/notes"])
        self.assertEqual(response.scan, ScanSummary(notes=1, errors=0))
        self.assertEqual(opener.closed, 1)

    def test_an_empty_source_has_no_notes_and_no_errors(self):
        self.assertEqual(report_status(FakeConfigSource()).scan, ScanSummary(notes=0, errors=0))

    def test_does_not_scan_when_the_config_is_invalid(self):
        opener = FakeTreeOpener(FakeSourceTree(self.TREE))

        with self.assertRaises(SecondBrainError):
            report_status(FakeConfigSource(valid_raw_config(bogus=1)), opener=opener)

        self.assertEqual(opener.roots, [])

    def test_a_scan_failure_fails_the_status_closed(self):
        failure = SecondBrainError(ErrorCode.IO_ERROR, "the source root could not be opened: Permission denied")
        opener = FakeTreeOpener(FakeSourceTree({}), open_error=failure)

        with self.assertRaises(SecondBrainError) as caught:
            report_status(FakeConfigSource(), opener=opener)

        self.assertIs(caught.exception, failure)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def indexed(path, content, chunk_count=1):
    return IndexedNote(path, digest(content), len(content), chunk_count)


META = IndexMeta("0.1.0", "r" * 64, True, 0)


class ReportStatusIndexTest(unittest.TestCase):
    TREE = {"a.md": b"alpha", "b.md": b"beta"}

    def status(self, notes, meta=META, tree=None, readers=None, **kwargs):
        readers = readers or FakeIndexReaders(meta, notes)
        return report_status(FakeConfigSource(), tree=FakeSourceTree(tree or self.TREE), readers=readers, **kwargs)

    def test_a_missing_index_is_not_built_and_carries_no_other_facts(self):
        response = self.status([], meta=None)

        self.assertEqual(response.index.state, "not_built")
        self.assertFalse(response.index.present)
        self.assertIsNone(response.index.notes)
        self.assertIsNone(response.index.added)

    def test_an_index_matching_the_source_is_fresh(self):
        response = self.status([indexed("a.md", b"alpha", 2), indexed("b.md", b"beta", 3)])

        index = response.index
        self.assertEqual((index.present, index.state), (True, "fresh"))
        self.assertEqual((index.schema_version, index.built_by_version), (1, "0.1.0"))
        self.assertEqual((index.notes, index.chunks, index.complete), (2, 5, True))
        self.assertEqual((index.added, index.updated, index.deleted), (0, 0, 0))

    def test_added_updated_and_deleted_notes_make_it_stale(self):
        response = self.status([indexed("a.md", b"old alpha"), indexed("gone.md", b"gone"), indexed("b.md", b"beta")])

        index = response.index
        self.assertEqual((index.present, index.state), (True, "stale"))
        self.assertEqual((index.added, index.updated, index.deleted), (0, 1, 1))
        self.assertEqual(index.notes, 3)

    def test_a_note_missing_from_the_index_counts_as_added(self):
        response = self.status([indexed("a.md", b"alpha")])

        self.assertEqual((response.index.state, response.index.added), ("stale", 1))

    def test_a_rename_is_one_deletion_and_one_addition(self):
        response = self.status([indexed("a.md", b"alpha"), indexed("old-name.md", b"beta")])

        self.assertEqual((response.index.added, response.index.updated, response.index.deleted), (1, 0, 1))

    def test_an_incomplete_index_is_reported_as_such_even_when_fresh(self):
        meta = IndexMeta("0.1.0", "r" * 64, False, 2)

        response = self.status([indexed("a.md", b"alpha"), indexed("b.md", b"beta")], meta=meta)

        self.assertEqual((response.index.state, response.index.complete), ("fresh", False))

    def test_opens_the_index_below_the_canonical_state_dir_and_closes_it(self):
        readers = FakeIndexReaders(META, [])
        inspector = FakeInspector(canonical_paths={"/state/default": "/canonical/state"})

        self.status([], readers=readers, inspector=inspector)

        self.assertEqual(readers.opened, ["/canonical/state"])
        self.assertEqual(readers.closed, 1)

    def test_a_corrupt_index_fails_the_status_closed(self):
        corrupt = SecondBrainError(ErrorCode.INDEX_CORRUPT, "index is not a database")
        readers = FakeIndexReaders(open_error=corrupt)

        with self.assertRaises(SecondBrainError) as caught:
            self.status([], readers=readers)

        self.assertIs(caught.exception, corrupt)

    def test_the_index_is_not_opened_when_the_config_is_invalid(self):
        readers = FakeIndexReaders(META, [])

        with self.assertRaises(SecondBrainError):
            report_status(FakeConfigSource(valid_raw_config(bogus=1)), readers=readers)

        self.assertEqual(readers.opened, [])


if __name__ == "__main__":
    unittest.main()
