import hashlib
import os
import tempfile
import unittest

from support.resolve_citation import EXCERPT_MISMATCH, MISSING_FILE, OK, STALE_HASH, resolve_citation


def result_for(raw, excerpt, line_start, line_end, path="n/a.md"):
    return {
        "source_path": path,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "chunk_id": "c" * 32,
        "excerpt": excerpt,
        "line_start": line_start,
        "line_end": line_end,
        "rank": 1,
        "score": 1.0,
    }


class ResolveCitationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = os.path.join(os.path.realpath(temporary.name), "root")
        os.makedirs(os.path.join(self.root, "n"))

    def write(self, relative, raw):
        path = os.path.join(self.root, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(raw)

    def verdict(self, result):
        return resolve_citation(self.root, result).verdict

    def test_a_matching_file_hash_and_excerpt_is_ok(self):
        raw = "# başlık\n\nİstanbul ışık\nlast\n".encode()
        self.write("n/a.md", raw)

        citation = resolve_citation(self.root, result_for(raw, "# başlık\n\nİstanbul", 1, 3))

        self.assertEqual(citation.verdict, OK)
        self.assertTrue(citation.ok)

    def test_the_excerpt_may_span_the_whole_range_and_end_with_a_newline(self):
        raw = b"one\ntwo\nthree\n"
        self.write("n/a.md", raw)

        self.assertEqual(self.verdict(result_for(raw, "two\nthree\n", 2, 3)), OK)
        self.assertEqual(self.verdict(result_for(raw, "one\ntwo\nthree", 1, 3)), OK)

    def test_crlf_and_cr_files_are_compared_after_line_feed_normalisation_but_hashed_raw(self):
        raw = b"one\r\ntwo\rthree\r\n"
        self.write("n/a.md", raw)

        self.assertEqual(self.verdict(result_for(raw, "one\ntwo\nthree", 1, 3)), OK)

    def test_a_modified_file_is_stale_hash(self):
        raw = b"one\ntwo\n"
        self.write("n/a.md", raw)
        result = result_for(raw, "one", 1, 1)
        self.write("n/a.md", b"one\ntwo\nthree\n")

        self.assertEqual(self.verdict(result), STALE_HASH)

    def test_stale_hash_wins_over_a_mismatching_excerpt(self):
        raw = b"one\n"
        self.write("n/a.md", b"changed\n")

        self.assertEqual(self.verdict(result_for(raw, "one", 1, 1)), STALE_HASH)

    def test_a_missing_file_a_directory_and_an_escaping_path_are_missing_file(self):
        raw = b"one\n"
        self.write("secret.md", raw)
        os.makedirs(os.path.join(self.root, "dir.md"))
        for path in ("n/gone.md", "dir.md", "../root/secret.md", "/etc/passwd", "n/../secret.md", "", "n/\x00.md"):
            with self.subTest(path=path):
                self.assertEqual(self.verdict(result_for(raw, "one", 1, 1, path=path)), MISSING_FILE)

    def test_an_excerpt_that_is_not_in_the_cited_lines_is_excerpt_mismatch(self):
        raw = b"one\ntwo\nthree\n"
        self.write("n/a.md", raw)

        for excerpt, start, end in (("three", 1, 2), ("one two", 1, 2), ("ONE", 1, 1), ("on\n", 1, 1), ("", 1, 1)):
            with self.subTest(excerpt=excerpt, lines=(start, end)):
                self.assertEqual(self.verdict(result_for(raw, excerpt, start, end)), EXCERPT_MISMATCH)

    def test_a_line_range_outside_the_file_is_excerpt_mismatch(self):
        raw = b"one\ntwo\n"
        self.write("n/a.md", raw)

        for start, end in ((0, 1), (2, 1), (1, 3), (3, 3), (-1, 2)):
            with self.subTest(lines=(start, end)):
                self.assertEqual(self.verdict(result_for(raw, "one", start, end)), EXCERPT_MISMATCH)

    def test_a_file_that_is_not_utf8_cannot_confirm_an_excerpt(self):
        raw = b"caf\xe9\n"
        self.write("n/a.md", raw)

        self.assertEqual(self.verdict(result_for(raw, "caf", 1, 1)), EXCERPT_MISMATCH)

    def test_the_verdict_explains_itself(self):
        raw = b"one\n"
        self.write("n/a.md", raw)

        citation = resolve_citation(self.root, result_for(raw, "nope", 1, 1))

        self.assertFalse(citation.ok)
        self.assertIn("n/a.md", citation.detail)


if __name__ == "__main__":
    unittest.main()
