"""Search the index: validate the query, check config and FTS5, open the index read-only, return cited hits."""

from dataclasses import dataclass
from typing import Optional

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.domain.query import BACKEND_NAME, DEFAULT_LIMIT, excerpt_of, parse_query, require_limit, score_of
from hermes_second_brain.usecases.check_config import CheckConfigRequest

FTS5_MISSING_MESSAGE = "the SQLite library of this Python has no FTS5 support; run `second-brain doctor`"
OTHER_ROOT_MESSAGE = "the index was built for a different source root; run `second-brain index`"


@dataclass(frozen=True)
class SearchRequest:
    query: str
    limit: int = DEFAULT_LIMIT
    config_path: Optional[str] = None


@dataclass(frozen=True)
class Hit:
    source_path: str
    source_sha256: str
    chunk_id: str
    excerpt: str
    line_start: int
    line_end: int
    rank: int  # 1-based position in the result list
    score: float  # higher is better


@dataclass(frozen=True)
class SearchResponse:
    query: str
    backend: str
    hits: tuple


def _hit(position, index_hit):
    return Hit(
        source_path=index_hit.path,
        source_sha256=index_hit.source_sha256,
        chunk_id=index_hit.chunk_id,
        excerpt=excerpt_of(index_hit.text),
        line_start=index_hit.line_start,
        line_end=index_hit.line_end,
        rank=position,
        score=score_of(index_hit.rank),
    )


class SearchNotes:
    """The checks run in a fixed order, cheapest and most local first; nothing here writes or reads notes."""

    def __init__(self, check_config, fts5_probe, index_readers):
        self._check_config = check_config
        self._fts5_probe = fts5_probe
        self._index_readers = index_readers

    def execute(self, request):
        limit = require_limit(request.limit)
        query = parse_query(request.query)
        config = self._check_config.require(CheckConfigRequest(request.config_path)).config
        self._require_fts5()
        with self._index_readers.open(config.state_dir) as index:
            if index.read_meta().root_id != make_root_id(config.source_root):
                raise SecondBrainError(ErrorCode.INDEX_CORRUPT, OTHER_ROOT_MESSAGE)
            index_hits = index.search(query.match_expression, limit)
        hits = tuple(_hit(position, index_hit) for position, index_hit in enumerate(index_hits, start=1))
        return SearchResponse(query.text, BACKEND_NAME, hits)

    def _require_fts5(self):
        if not self._fts5_probe.probe().available:
            raise SecondBrainError(ErrorCode.FTS5_UNAVAILABLE, FTS5_MISSING_MESSAGE)
