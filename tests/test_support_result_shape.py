import copy
import unittest

from support.result_shape import document_problems, error_document_problems, result_problems

GOOD_RESULT = {
    "source_path": "notes/a.md",
    "source_sha256": "ab" * 32,
    "chunk_id": "cd" * 16,
    "excerpt": "alpha",
    "line_start": 1,
    "line_end": 2,
    "rank": 1,
    "score": 1.5,
}
GOOD_DOCUMENT = {"schema_version": 1, "query": "alpha", "backend": "sqlite-fts5", "results": [GOOD_RESULT]}
GOOD_ERROR = {"schema_version": 1, "error": {"code": "INDEX_MISSING", "message": "no index"}}


def changed(base, **changes):
    value = copy.deepcopy(base)
    value.update(changes)
    return value


def without(base, key):
    value = copy.deepcopy(base)
    del value[key]
    return value


class ResultShapeTest(unittest.TestCase):
    def test_a_well_formed_result_has_no_problems(self):
        self.assertEqual(result_problems(GOOD_RESULT), [])

    def test_a_missing_key_is_reported(self):
        for key in GOOD_RESULT:
            with self.subTest(key=key):
                self.assertTrue(result_problems(without(GOOD_RESULT, key)))

    def test_an_extra_key_is_reported(self):
        problems = result_problems(changed(GOOD_RESULT, absolute_path="/x"))

        self.assertTrue(any("absolute_path" in problem for problem in problems), problems)

    def test_wrong_types_are_reported(self):
        wrong = {
            "source_path": 3,
            "source_sha256": "AB" * 32,
            "chunk_id": "cd" * 15,
            "excerpt": None,
            "line_start": "1",
            "line_end": True,
            "rank": 1.0,
            "score": "1.5",
        }
        for key, value in wrong.items():
            with self.subTest(key=key):
                self.assertTrue(result_problems(changed(GOOD_RESULT, **{key: value})))

    def test_booleans_are_not_integers_and_integers_are_not_scores(self):
        self.assertTrue(result_problems(changed(GOOD_RESULT, rank=True)))
        self.assertTrue(result_problems(changed(GOOD_RESULT, score=2)))
        self.assertTrue(result_problems(changed(GOOD_RESULT, score=True)))

    def test_value_rules_are_checked(self):
        bad = [
            {"source_path": "/abs/a.md"},
            {"source_path": "../a.md"},
            {"source_path": ""},
            {"line_start": 0},
            {"line_start": 5, "line_end": 4},
            {"rank": 0},
            {"excerpt": "x" * 601},
            {"excerpt": ""},
        ]
        for changes in bad:
            with self.subTest(changes=changes):
                self.assertTrue(result_problems(changed(GOOD_RESULT, **changes)))

    def test_something_that_is_not_an_object_is_reported(self):
        self.assertTrue(result_problems([]))
        self.assertTrue(result_problems(None))


class DocumentShapeTest(unittest.TestCase):
    def test_a_well_formed_document_has_no_problems_and_so_has_an_empty_one(self):
        self.assertEqual(document_problems(GOOD_DOCUMENT), [])
        self.assertEqual(document_problems(changed(GOOD_DOCUMENT, results=[])), [])

    def test_key_order_is_checked(self):
        reordered = dict(reversed(list(GOOD_DOCUMENT.items())))

        self.assertTrue(document_problems(reordered))
        reordered_result = changed(GOOD_DOCUMENT, results=[dict(reversed(list(GOOD_RESULT.items())))])
        self.assertTrue(document_problems(reordered_result))

    def test_wrong_header_values_extra_keys_and_bad_results_are_reported(self):
        for document in (
            changed(GOOD_DOCUMENT, schema_version=2),
            changed(GOOD_DOCUMENT, backend="fallback"),
            changed(GOOD_DOCUMENT, query=1),
            changed(GOOD_DOCUMENT, results={}),
            changed(GOOD_DOCUMENT, index_complete=True),
            without(GOOD_DOCUMENT, "results"),
            changed(GOOD_DOCUMENT, results=[GOOD_RESULT, {"x": 1}]),
        ):
            with self.subTest(document=list(document)):
                self.assertTrue(document_problems(document))

    def test_ranks_must_be_consecutive_from_one(self):
        second = changed(GOOD_RESULT, rank=3)

        self.assertTrue(document_problems(changed(GOOD_DOCUMENT, results=[GOOD_RESULT, second])))
        self.assertEqual(document_problems(changed(GOOD_DOCUMENT, results=[GOOD_RESULT, changed(GOOD_RESULT, rank=2)])), [])


class ErrorDocumentShapeTest(unittest.TestCase):
    def test_a_well_formed_error_document_has_no_problems(self):
        self.assertEqual(error_document_problems(GOOD_ERROR), [])

    def test_extra_keys_unknown_codes_and_wrong_types_are_reported(self):
        for document in (
            changed(GOOD_ERROR, results=[]),
            {"schema_version": 1, "error": {"code": "NOPE", "message": "x"}},
            {"schema_version": 1, "error": {"code": "INDEX_MISSING"}},
            {"schema_version": 1, "error": {"code": "INDEX_MISSING", "message": 3}},
            {"schema_version": 1, "error": {"code": "INDEX_MISSING", "message": "x", "path": "/a"}},
            {"schema_version": 1, "error": "x"},
            {"error": GOOD_ERROR["error"], "schema_version": 1},
        ):
            with self.subTest(document=document):
                self.assertTrue(error_document_problems(document))


if __name__ == "__main__":
    unittest.main()
