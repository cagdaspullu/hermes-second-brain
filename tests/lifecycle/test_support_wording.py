"""Wording guard for the documents P2.4c wrote or edited.

The words "supported", "production-ready" and "released" may appear only inside a sentence that negates them (a non-claim
or a statement of what is missing). Everything else would read as a support or release claim. Standard library only.
"""

import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
GUARDED = ("INSTALL.md", "SUPPORT_MATRIX.md", "RECORDED_HOST_RESULTS.md", "README.md", "RELEASE_BLOCKERS.md")
WORDS = re.compile(r"\b(supported|production-ready|released)\b", re.IGNORECASE)
NEGATION = re.compile(r"\b(no|not|never|nor|without|none|nothing|cannot|neither)\b", re.IGNORECASE)
CLAIMS = re.compile(r"\b(is|are|was|were|now|fully|officially)\s+(supported|production-ready|released)\b", re.IGNORECASE)
ALLOWLIST = ()


def read(name):
    with open(os.path.join(DOCS, name), encoding="utf-8") as stream:
        return stream.read()


def sentences(text):
    for block in re.split(r"\n\s*\n", text):
        units = [cell for line in block.splitlines() for cell in line.split("|")] if block.lstrip().startswith("|") else [" ".join(block.split())]
        for unit in units:
            for sentence in re.split(r"(?<=[.!?])\s+", unit):
                yield sentence


def violations(text):
    found = []
    for sentence in sentences(text):
        if WORDS.search(sentence) and not NEGATION.search(sentence) and sentence not in ALLOWLIST:
            found.append(sentence.strip()[:160])
    return found


class WordingTest(unittest.TestCase):
    def test_the_guarded_words_appear_only_in_negated_sentences(self):
        for name in GUARDED:
            with self.subTest(document=name):
                self.assertEqual(violations(read(name)), [])

    def test_no_document_says_something_is_supported_or_released(self):
        for name in GUARDED:
            with self.subTest(document=name):
                self.assertIsNone(CLAIMS.search(read(name)))

    def test_the_guard_notices_an_unqualified_claim(self):
        self.assertTrue(violations("Linux is supported."))
        self.assertTrue(violations("This package is production-ready."))
        self.assertTrue(violations("The bundle was released in 2026."))
        self.assertEqual(violations("This is not a public release. Nothing here is released."), [])

    def test_the_guard_reads_table_rows_one_by_one(self):
        table = "| a | b |\n| --- | --- |\n| Supported-OS matrix | NOT RUN |\n| x | not supported |"

        self.assertEqual(len(violations(table)), 1)


if __name__ == "__main__":
    unittest.main()
