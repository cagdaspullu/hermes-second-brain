import hashlib
import unittest

from fake_index import FakeFts5Probe, FakeIndexBuilder
from fake_source_tree import FakeSourceTree, FakeTreeOpener, UnreadableFile
from fakes import FakeConfigSource, FakeInspector, readable_source, valid_raw_config
from hermes_second_brain.domain.chunking import chunk_note
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.domain.scan import ScanError, ScanErrorReason
from hermes_second_brain.usecases.build_index import BuildIndex, BuildIndexRequest
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.scan_source import ScanSource

STATE = "/state/default"


class Harness:
    def __init__(self, nodes, raw=None, inspector=None, probe=None, builder=None, listing_order=None):
        self.opener = FakeTreeOpener(FakeSourceTree(nodes, listing_order))
        self.builder = builder or FakeIndexBuilder()
        self.probe = probe or FakeFts5Probe()
        check_config = CheckConfig(FakeConfigSource(raw), inspector or FakeInspector())
        self.use_case = BuildIndex(check_config, ScanSource(self.opener), self.builder, self.probe, "9.9.9")

    def run(self):
        return self.use_case.execute(BuildIndexRequest("/given.toml"))

    @property
    def snapshot(self):
        (_, snapshot), = self.builder.calls
        return snapshot


class BuildIndexSnapshotTest(unittest.TestCase):
    NODES = {"b.md": "# beta\n\nsecond".encode(), "a.md": "İstanbul".encode(), "sub": {"c.md": b"gamma\n"}}

    def test_hands_the_builder_every_note_in_path_order_with_its_chunks(self):
        harness = Harness(self.NODES)

        harness.run()

        snapshot = harness.snapshot
        self.assertEqual([note.source_path for note in snapshot.notes], ["a.md", "b.md", "sub/c.md"])
        beta = snapshot.notes[1]
        self.assertEqual(beta.sha256, hashlib.sha256(self.NODES["b.md"]).hexdigest())
        self.assertEqual(beta.size_bytes, len(self.NODES["b.md"]))
        self.assertEqual([chunk.text for chunk in beta.chunks], [chunk.text for chunk in chunk_note("# beta\n\nsecond")])
        self.assertEqual(snapshot.notes[0].chunks[0].folded_text, "istanbul")

    def test_writes_to_the_canonical_state_dir(self):
        inspector = FakeInspector(canonical_paths={"/state/default": "/canonical/state"})
        harness = Harness(self.NODES, inspector=inspector)

        harness.run()

        self.assertEqual(harness.builder.calls[0][0], "/canonical/state")

    def test_records_the_meta_facts_without_any_path(self):
        inspector = FakeInspector(readable_source(canonical_root="/canonical/notes"))
        harness = Harness(self.NODES, inspector=inspector)

        harness.run()

        meta = harness.snapshot.meta
        self.assertEqual(meta.built_by_version, "9.9.9")
        self.assertEqual(meta.root_id, make_root_id("/canonical/notes"))
        self.assertEqual((meta.complete, meta.error_count), (True, 0))

    def test_the_snapshot_does_not_depend_on_the_listing_order(self):
        forward = Harness(self.NODES)
        backward = Harness(self.NODES, listing_order=lambda names: list(reversed(names)))

        forward.run()
        backward.run()

        self.assertEqual(forward.snapshot, backward.snapshot)

    def test_a_note_without_content_is_indexed_with_no_chunks(self):
        harness = Harness({"empty.md": b"\n\n"})

        report = harness.run()

        self.assertEqual(harness.snapshot.notes[0].chunks, ())
        self.assertEqual((report.notes, report.chunks), (1, 0))

    def test_an_empty_source_builds_an_empty_complete_index(self):
        harness = Harness({})

        report = harness.run()

        self.assertEqual(harness.snapshot.notes, ())
        self.assertEqual((report.notes, report.chunks, report.complete, report.errors), (0, 0, True, ()))

    def test_scans_the_canonical_root_with_the_configured_excludes(self):
        raw = valid_raw_config(scan={"exclude": ["sub"], "use_default_excludes": True})
        inspector = FakeInspector(readable_source(canonical_root="/canonical/notes"))
        harness = Harness(self.NODES, raw=raw, inspector=inspector)

        harness.run()

        self.assertEqual(harness.opener.roots, ["/canonical/notes"])
        self.assertEqual([note.source_path for note in harness.snapshot.notes], ["a.md", "b.md"])


class BuildReportTest(unittest.TestCase):
    def test_counts_notes_and_chunks(self):
        long_paragraph = ("word " * 400).strip()
        harness = Harness({"a.md": long_paragraph.encode(), "b.md": b"short"})

        report = harness.run()

        expected_chunks = len(chunk_note(long_paragraph)) + 1
        self.assertGreater(expected_chunks, 2)
        self.assertEqual((report.notes, report.chunks, report.complete), (2, expected_chunks, True))

    def test_scan_errors_make_the_index_incomplete_but_readable_notes_are_still_indexed(self):
        nodes = {"ok.md": b"fine", "bad.md": b"\xff", "locked.md": UnreadableFile(), "nul.md": b"a\x00b"}
        harness = Harness(nodes)

        report = harness.run()

        self.assertEqual([note.source_path for note in harness.snapshot.notes], ["ok.md"])
        self.assertFalse(report.complete)
        self.assertEqual(
            report.errors,
            (
                ScanError("bad.md", ScanErrorReason.NOT_UTF8),
                ScanError("locked.md", ScanErrorReason.UNREADABLE),
                ScanError("nul.md", ScanErrorReason.HAS_NUL),
            ),
        )
        self.assertEqual((harness.snapshot.meta.complete, harness.snapshot.meta.error_count), (False, 3))


class BuildIndexFailClosedTest(unittest.TestCase):
    def assert_no_work_done(self, harness):
        self.assertEqual(harness.builder.calls, [])
        self.assertEqual(harness.opener.roots, [])

    def test_an_invalid_config_stops_before_scanning_or_writing(self):
        harness = Harness({"a.md": b"x"}, raw=valid_raw_config(bogus=1))

        with self.assertRaises(SecondBrainError) as caught:
            harness.run()

        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)
        self.assert_no_work_done(harness)

    def test_agent_mode_without_a_read_only_mount_stops_before_scanning_or_writing(self):
        raw = valid_raw_config(security={"mode": "agent"})
        harness = Harness({"a.md": b"x"}, raw=raw, inspector=FakeInspector(readable_source(mount_read_only=False)))

        with self.assertRaises(SecondBrainError) as caught:
            harness.run()

        self.assertIs(caught.exception.code, ErrorCode.SOURCE_NOT_READ_ONLY)
        self.assert_no_work_done(harness)
        self.assertEqual(harness.probe.probes, 0)

    def test_missing_fts5_stops_before_scanning_or_writing_and_never_falls_back(self):
        harness = Harness({"a.md": b"x"}, probe=FakeFts5Probe(available=False))

        with self.assertRaises(SecondBrainError) as caught:
            harness.run()

        self.assertIs(caught.exception.code, ErrorCode.FTS5_UNAVAILABLE)
        self.assert_no_work_done(harness)

    def test_a_builder_failure_propagates(self):
        failure = SecondBrainError(ErrorCode.IO_ERROR, "disk full")
        harness = Harness({"a.md": b"x"}, builder=FakeIndexBuilder(error=failure))

        with self.assertRaises(SecondBrainError) as caught:
            harness.run()

        self.assertIs(caught.exception, failure)


if __name__ == "__main__":
    unittest.main()
