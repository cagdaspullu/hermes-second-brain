"""Real-SQLite check of the decided tokenizer plus fold_text (AD-6): one fresh connection per case."""

import unittest

from hermes_second_brain.adapters.sqlite_connection import open_database
from hermes_second_brain.adapters.sqlite_index_schema import SCHEMA_STATEMENTS
from hermes_second_brain.domain.text_fold import fold_text

FTS_STATEMENT = SCHEMA_STATEMENTS[-1]

ROWS = {
    1: "istanbul",
    2: "İstanbul",
    3: "I\u0307stanbul",
    4: "ISPARTA",
    5: "ısparta",
    6: "ışık",
    7: "isik",
    8: "ISIK",
    9: "çay",
    10: "CAY",
    11: "c\u0327ay",
}

CLASSES = {
    "istanbul": {1, 2, 3},
    "İstanbul": {1, 2, 3},
    "I\u0307stanbul": {1, 2, 3},
    "ISPARTA": {4, 5},
    "ısparta": {4, 5},
    "ışık": {6, 7, 8},
    "isik": {6, 7, 8},
    "ISIK": {6, 7, 8},
    "çay": {9, 10, 11},
    "CAY": {9, 10, 11},
    "c\u0327ay": {9, 10, 11},
}


def hits(term):
    with open_database(":memory:") as connection:
        connection.execute(FTS_STATEMENT)
        connection.executemany(
            "INSERT INTO chunk_fts(rowid, folded_text) VALUES (?, ?)", [(i, fold_text(t)) for i, t in ROWS.items()]
        )
        quoted = '"' + fold_text(term).replace('"', '""') + '"'
        rows = connection.execute("SELECT rowid FROM chunk_fts WHERE chunk_fts MATCH ?", (quoted,)).fetchall()
    return {rowid for (rowid,) in rows}


class TokenizerEquivalenceTest(unittest.TestCase):
    def test_every_query_hits_exactly_its_equivalence_class(self):
        for term, expected in CLASSES.items():
            with self.subTest(term=term.encode("unicode_escape").decode()):
                self.assertEqual(hits(term), expected)

    def test_the_decided_tokenizer_is_the_one_in_the_schema(self):
        self.assertIn("tokenize = 'unicode61 remove_diacritics 2'", FTS_STATEMENT)

    def test_the_classes_stay_apart(self):
        self.assertTrue(hits("istanbul").isdisjoint(hits("isparta")))
        self.assertTrue(hits("isik").isdisjoint(hits("cay")))


if __name__ == "__main__":
    unittest.main()
