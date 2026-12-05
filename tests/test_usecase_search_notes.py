import unittest

from fake_index import FakeFts5Probe, FakeIndexReaders
from fakes import FakeConfigSource, FakeInspector, UnconfiguredSource, readable_source, valid_raw_config
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import IndexMeta, make_root_id
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.ports import IndexHit
from hermes_second_brain.usecases.search_notes import Hit, SearchNotes, SearchRequest, SearchResponse

STATE = "/state/default"
META = IndexMeta("0.1.0", make_root_id("/notes"), True, 0)
SHA = "a" * 64


def index_hit(path="a.md", ordinal=0, text="alpha text", rank=-1.5, chunk_id="c" * 32, line_start=3, line_end=4):
    return IndexHit(path, chunk_id, ordinal, line_start, line_end, text, SHA, rank)


class Harness:
    def __init__(self, hits=(), meta=META, config_source=None, inspector=None, probe=None, readers=None):
        self.config_source = config_source or FakeConfigSource()
        self.probe = probe or FakeFts5Probe()
        self.readers = readers or FakeIndexReaders(meta, hits=hits)
        check_config = CheckConfig(self.config_source, inspector or FakeInspector())
        self.use_case = SearchNotes(check_config, self.probe, self.readers)

    def run(self, query="alpha", limit=10, config_path="/given.toml"):
        return self.use_case.execute(SearchRequest(query, limit, config_path))

    def fails_with(self, test, code, **request):
        with test.assertRaises(SecondBrainError) as caught:
            self.run(**request)
        test.assertIs(caught.exception.code, code)
        return caught.exception


class SearchResultTest(unittest.TestCase):
    def test_returns_the_normalised_query_the_literal_backend_and_one_hit_per_index_hit(self):
        harness = Harness([index_hit()])

        response = harness.run("  alpha   beta ")

        self.assertEqual(
            response,
            SearchResponse("alpha beta", "sqlite-fts5", (Hit("a.md", SHA, "c" * 32, "alpha text", 3, 4, 1, 1.5),)),
        )

    def test_ranks_are_one_based_positions_and_scores_are_the_negated_index_rank_in_index_order(self):
        hits = [index_hit("b.md", rank=-3.0), index_hit("a.md", rank=-3.0), index_hit("c.md", rank=-0.25)]

        response = Harness(hits).run()

        self.assertEqual(
            [(h.rank, h.source_path, h.score) for h in response.hits],
            [(1, "b.md", 3.0), (2, "a.md", 3.0), (3, "c.md", 0.25)],
        )

    def test_the_excerpt_is_the_first_600_code_points_of_the_chunk_text(self):
        text = "ş" * 700

        response = Harness([index_hit(text=text)]).run()

        self.assertEqual(response.hits[0].excerpt, text[:600])

    def test_no_match_is_an_empty_hit_tuple(self):
        self.assertEqual(Harness().run().hits, ())

    def test_asks_the_index_for_the_quoted_folded_expression_and_the_limit_in_the_configured_state_dir(self):
        harness = Harness()

        harness.run("İstanbul AND", limit=7)

        self.assertEqual(harness.readers.opened, [STATE])
        self.assertEqual(harness.readers.searches, [('"istanbul" "AND"', 7)])
        self.assertEqual(harness.readers.closed, 1)

    def test_forwards_the_explicit_config_path(self):
        harness = Harness()

        harness.run(config_path="/given.toml")

        self.assertEqual(harness.config_source.located_with, ["/given.toml"])


class CheckOrderTest(unittest.TestCase):
    def assert_touched(self, harness, *, config=False, probe=False, opened=False):
        self.assertEqual(bool(harness.config_source.located_with), config)
        self.assertEqual(bool(harness.probe.probes), probe)
        self.assertEqual(bool(harness.readers.opened), opened)

    def test_an_invalid_query_fails_before_any_config_probe_or_index_access(self):
        for query in ("", "   ", "a" * 513):
            with self.subTest(query=query[:5]):
                harness = Harness()

                harness.fails_with(self, ErrorCode.QUERY_INVALID, query=query)

                self.assert_touched(harness)

    def test_an_invalid_limit_fails_before_any_config_probe_or_index_access(self):
        for limit in (0, 51):
            with self.subTest(limit=limit):
                harness = Harness()

                harness.fails_with(self, ErrorCode.QUERY_INVALID, limit=limit)

                self.assert_touched(harness)

    def test_a_config_problem_fails_before_the_fts5_probe_and_the_index(self):
        harness = Harness(config_source=UnconfiguredSource())

        harness.fails_with(self, ErrorCode.CONFIG_INVALID)

        self.assert_touched(harness, config=True)

    def test_a_missing_source_root_is_config_invalid(self):
        facts = readable_source(canonical_root=None, exists=False, is_directory=False, readable=False)

        Harness(inspector=FakeInspector(facts)).fails_with(self, ErrorCode.CONFIG_INVALID)

    def test_agent_mode_without_a_read_only_mount_is_source_not_read_only(self):
        harness = Harness(
            config_source=FakeConfigSource(valid_raw_config(security={"mode": "agent"})),
            inspector=FakeInspector(readable_source(mount_read_only=None)),
        )

        harness.fails_with(self, ErrorCode.SOURCE_NOT_READ_ONLY)

        self.assert_touched(harness, config=True)

    def test_unavailable_fts5_is_reported_before_the_index_is_opened(self):
        harness = Harness(probe=FakeFts5Probe(available=False))

        error = harness.fails_with(self, ErrorCode.FTS5_UNAVAILABLE)

        self.assertIn("FTS5", error.message)
        self.assert_touched(harness, config=True, probe=True)


class IndexProblemTest(unittest.TestCase):
    def test_a_missing_index_is_reported_as_such(self):
        harness = Harness(meta=None)

        harness.fails_with(self, ErrorCode.INDEX_MISSING)

    def test_an_index_of_another_source_root_is_corrupt_and_is_never_searched(self):
        harness = Harness(meta=IndexMeta("0.1.0", make_root_id("/elsewhere"), True, 0), hits=[index_hit()])

        error = harness.fails_with(self, ErrorCode.INDEX_CORRUPT)

        self.assertIn("different source root", error.message)
        self.assertIn("second-brain index", error.message)
        self.assertNotIn("/notes", error.message)
        self.assertEqual(harness.readers.searches, [])
        self.assertEqual(harness.readers.closed, 1)

    def test_the_root_id_is_compared_with_the_canonical_source_root(self):
        facts = readable_source(canonical_root="/canonical/notes")
        meta = IndexMeta("0.1.0", make_root_id("/canonical/notes"), True, 0)

        response = Harness([index_hit()], meta=meta, inspector=FakeInspector(facts)).run()

        self.assertEqual(len(response.hits), 1)

    def test_errors_of_the_index_adapter_propagate_unchanged(self):
        error = SecondBrainError(ErrorCode.INDEX_CORRUPT, "damaged")
        harness = Harness(readers=FakeIndexReaders(META, open_error=error))

        self.assertIs(harness.fails_with(self, ErrorCode.INDEX_CORRUPT), error)


if __name__ == "__main__":
    unittest.main()
