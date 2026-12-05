import hashlib
import os
import unittest

from hermes_second_brain.domain.index_snapshot import (
    FOLD_VERSION,
    INDEX_SCHEMA_VERSION,
    INDEX_TOKENIZER,
    IndexMeta,
    SnapshotChunk,
    SnapshotNote,
    make_root_id,
    snapshot_note,
)


class MakeRootIdTest(unittest.TestCase):
    def test_is_the_sha256_of_the_canonical_root_path_bytes(self):
        root = "/notes/İstanbul"

        self.assertEqual(make_root_id(root), hashlib.sha256(os.fsencode(root)).hexdigest())

    def test_differs_for_different_roots(self):
        self.assertNotEqual(make_root_id("/notes"), make_root_id("/notes2"))

    def test_hashes_undecodable_path_bytes_instead_of_failing(self):
        root = os.fsdecode(b"/notes/\xff")

        self.assertEqual(make_root_id(root), hashlib.sha256(b"/notes/\xff").hexdigest())


class IndexFormatConstantsTest(unittest.TestCase):
    def test_pins_the_format_version_tokenizer_and_fold_version(self):
        self.assertEqual(INDEX_SCHEMA_VERSION, 1)
        self.assertEqual(INDEX_TOKENIZER, "unicode61 remove_diacritics 2")
        self.assertEqual(FOLD_VERSION, 1)


class SnapshotNoteTest(unittest.TestCase):
    def test_chunks_the_text_and_stores_the_folded_text_beside_the_original(self):
        note = snapshot_note("İstanbul.md", "a" * 64, 11, "İstanbul\n\nsecond")

        self.assertIsInstance(note, SnapshotNote)
        self.assertEqual((note.source_path, note.sha256, note.size_bytes), ("İstanbul.md", "a" * 64, 11))
        self.assertEqual([chunk.ordinal for chunk in note.chunks], [0])
        chunk = note.chunks[0]
        self.assertIsInstance(chunk, SnapshotChunk)
        self.assertEqual(chunk.text, "İstanbul\n\nsecond")
        self.assertEqual(chunk.folded_text, "istanbul\n\nsecond")
        self.assertEqual((chunk.line_start, chunk.line_end), (1, 3))

    def test_chunk_ids_follow_the_documented_identity(self):
        note = snapshot_note("n.md", "b" * 64, 1, "hello")

        expected = hashlib.sha256("n.md\x000\x00hello".encode("utf-8")).hexdigest()[:32]
        self.assertEqual(note.chunks[0].chunk_id, expected)

    def test_a_note_without_content_has_no_chunks(self):
        self.assertEqual(snapshot_note("e.md", "c" * 64, 0, "").chunks, ())


class IndexMetaTest(unittest.TestCase):
    def test_is_immutable(self):
        meta = IndexMeta("0.1.0", "r" * 64, True, 0)

        with self.assertRaises(Exception):
            meta.complete = False

    def test_carries_the_fixed_format_fields_by_default(self):
        meta = IndexMeta("0.1.0", "r" * 64, False, 3)

        self.assertEqual(
            (meta.schema_version, meta.tokenizer, meta.fold_version),
            (INDEX_SCHEMA_VERSION, INDEX_TOKENIZER, FOLD_VERSION),
        )


if __name__ == "__main__":
    unittest.main()
