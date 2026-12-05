"""In-memory fakes for the index ports (no sqlite, no filesystem)."""

from contextlib import contextmanager

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.usecases.ports import Fts5Availability


class FakeIndexBuilder:
    def __init__(self, error=None):
        self.error = error
        self.calls = []  # (state_dir, snapshot)

    def replace_index(self, state_dir, snapshot):
        self.calls.append((state_dir, snapshot))
        if self.error:
            raise self.error


class FakeFts5Probe:
    def __init__(self, available=True):
        self.available = available
        self.probes = 0

    def probe(self):
        self.probes += 1
        return Fts5Availability(self.available, "fake")


class FakeIndexReader:
    def __init__(self, meta, notes, hits=(), searches=None):
        self._meta = meta
        self._notes = notes
        self._hits = tuple(hits)
        self._searches = [] if searches is None else searches

    def read_meta(self):
        return self._meta

    def list_notes(self):
        return self._notes

    def search(self, match_expression, limit):
        self._searches.append((match_expression, limit))
        return self._hits[:limit]


class FakeIndexReaders:
    """Hands out one reader; `meta=None` means no index exists (INDEX_MISSING)."""

    def __init__(self, meta=None, notes=(), open_error=None, hits=()):
        self.meta = meta
        self.notes = tuple(notes)
        self.hits = tuple(hits)
        self.open_error = open_error
        self.opened = []
        self.closed = 0
        self.searches = []  # (match_expression, limit) per search call

    @contextmanager
    def open(self, state_dir):
        self.opened.append(state_dir)
        if self.open_error:
            raise self.open_error
        if self.meta is None:
            raise SecondBrainError(ErrorCode.INDEX_MISSING, "no index has been built yet")
        try:
            yield FakeIndexReader(self.meta, self.notes, self.hits, self.searches)
        finally:
            self.closed += 1
