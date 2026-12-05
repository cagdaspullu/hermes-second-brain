# Index contract (P1)

Authoritative design: [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md) (AD-1, AD-2, AD-6).
This file documents the pure text policies the index is built from (chunking, text folding), the
on-disk schema of the SQLite/FTS5 index, how it is built and replaced, and how two indexes are
compared.

## Chunking

Code: `hermes_second_brain.domain.chunking` (`Chunk`, `chunk_note`, `make_chunk_id`). Pure functions
on strings: no I/O.

`chunk_note(text)` takes the note text (already strictly UTF-8 decoded) and returns a tuple of
`Chunk(ordinal, text, line_start, line_end)` in note order.

1. **Line endings.** `\r\n` and then lone `\r` become `\n`. Nothing else is changed or stripped:
   front matter, headings, code fences and whitespace are ordinary text. Lines are split on `\n`
   only (never on `\x0b`, `\x0c`, `\x85`, U+2028 …) and numbered from 1. A trailing newline does
   not create an extra line or chunk. A CRLF, CR or LF note yields identical chunks.
2. **Paragraphs.** A line is blank iff `line.strip() == ""` (Unicode whitespace counts). A
   paragraph is a maximal run of consecutive non-blank lines. Blank lines separate paragraphs and
   are never paragraphs.
3. **Packing.** Paragraphs are walked in order and packed into a chunk while the chunk text stays
   at most **1,100 Unicode code points** (not bytes, not graphemes). A chunk's text is the
   normalised source from the first line of its first paragraph through the last line of its last
   paragraph, so blank lines between packed paragraphs are kept. If the next paragraph would push
   the text over 1,100 code points, the chunk is closed and a new one starts with that paragraph.
4. **Windows.** A paragraph longer than 1,100 code points is never packed with neighbours: the
   pending chunk is closed first, then the paragraph (length `L`) is cut into windows:
   `start = 0`; `end = min(start + 1100, L)`; if `end < L`, `end` moves back to the largest `e` in
   `(start + 800, start + 1100]` for which `paragraph[e - 1]` is whitespace (`str.isspace`), so
   the window ends just after that whitespace character; with no such `e` the cut stays hard at
   `start + 1100`. Window `[start, end)` is emitted; if `end == L` stop, else
   `start = end - 140` (an exact 140-code-point overlap). A window is never stripped, so it may
   begin or end with whitespace, including a newline. The paragraph after a windowed one starts a
   new chunk.
   *Edge case:* whitespace at paragraph offset `start + 800` gives `e = start + 801` and is used;
   whitespace at offset `start + 799` gives `e = start + 800` and is not.
5. **Line ranges.** `line_start` and `line_end` are 1-based and inclusive, relative to the whole
   note. A window's range comes from its character offsets inside the paragraph: `line_start` is
   the line holding the first code point and `line_end` the line holding the last. A window that
   ends right after a `\n` ends on the line that newline terminates. Every chunk text is an exact
   substring of the normalised lines `line_start..line_end` when each of those lines is followed by
   its `\n`.
6. **Empty input.** An empty note or one with only blank lines gives zero chunks. Ordinals are
   0-based and contiguous per note.
7. **Coverage.** Every non-whitespace code point of the note is inside at least one chunk. Chunks
   of one paragraph's windows overlap; chunks of different paragraphs never do.

Chunk text is the original line-ending-normalised text; it is never folded (see below).

### Chunk id

`make_chunk_id(source_path, ordinal, text)` is the first 32 hex characters of
`sha256(f"{source_path}\0{ordinal}\0{text}".encode("utf-8"))`. It is stable, and changes when the
path, the ordinal or the text changes.

## Text folding

Code: `hermes_second_brain.domain.text_fold.fold_text`.

`fold_text(s)` = NFC normalisation, then `ı` (U+0131) and `İ` (U+0130) become ASCII `i`.

- Folding is applied only when text is indexed and when query terms are built (P1.4b, P1.5). It is
  never applied to chunk text or chunk ids.
- Case folding and removal of the other diacritics (`ç ğ ö ş ü`) are left to the SQLite `unicode61`
  tokenizer. `fold_text` does not change case (`ISPARTA` stays `ISPARTA`) and keeps `ç`
  (`c` + U+0327 becomes `ç`, not `c`).
- After NFC the fold is length-preserving. `I` + U+0307 composes to `İ` first, so it folds to `i`.
- **Lossy by design:** `kız` and `kiz` fold to the same text (so do `TITLE` and `tıtle` once the
  tokenizer lowercases them).
- The German `ß` is **not** folded to `ss`; no non-Turkish folding is claimed.

| input | `fold_text` |
| --- | --- |
| `İstanbul` | `istanbul` |
| `ısparta` | `isparta` |
| `ışık` | `işik` |
| `kız` | `kiz` |
| `I\u0307stanbul` | `istanbul` |
| `c\u0327ay` | `çay` |
| `ISPARTA`, `I`, `ß` | unchanged |

## Schema

Code: `hermes_second_brain.adapters.sqlite_index_schema` (DDL, meta rows) and
`hermes_second_brain.domain.index_snapshot` (what an index holds). Location:
`<state.dir>/index/index.sqlite3`. SQLite via the stdlib `sqlite3`; FTS5 is required (there is no
fallback). `schema_version` is 1.

```sql
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID
CREATE TABLE notes(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, chunk_count INTEGER NOT NULL) WITHOUT ROWID
CREATE TABLE chunks(seq INTEGER PRIMARY KEY, chunk_id TEXT NOT NULL UNIQUE, path TEXT NOT NULL, ordinal INTEGER NOT NULL, line_start INTEGER NOT NULL, line_end INTEGER NOT NULL, text TEXT NOT NULL, UNIQUE(path, ordinal))
CREATE VIRTUAL TABLE chunk_fts USING fts5(folded_text, tokenize = 'unicode61 remove_diacritics 2')
```

- `notes` has one row per indexed note (a note without chunks still has a row, `chunk_count` 0);
  `path` is the root-relative NFC POSIX source path, `sha256` the hash of the note's raw bytes.
- `chunks.text` is the original line-ending-normalised chunk text (excerpts come from it);
  `chunk_fts.folded_text` is `fold_text(text)` and the only text the full-text index sees. The
  tokenizer is exactly `unicode61 remove_diacritics 2`: it lowercases and removes the diacritics of
  `ç ğ ö ş ü`, while `fold_text` maps the Turkish `ı`/`İ` to `i` first.
- `chunks.seq` is numbered 1..N in the order notes are listed (UTF-8 bytes of the path, which is
  SQLite's BINARY order) and then by ordinal; the `chunk_fts` rowid equals `seq`.
- `meta` holds exactly these keys, all as text:

| key | value |
| --- | --- |
| `schema_version` | `1` |
| `built_by_version` | version of the program that built the index |
| `root_id` | sha256 (hex) of the canonical source root path, UTF-8 with `surrogateescape` (identical to `os.fsencode` on Linux/macOS) |
| `complete` | `true`, or `false` when scan errors kept notes out of the index |
| `error_count` | number of scan errors (all five reasons: `unreadable`, `not_utf8`, `too_large`, `has_nul`, `bad_name`) |
| `tokenizer` | `unicode61 remove_diacritics 2` |
| `fold_version` | `1` |

The index never stores the absolute source root (only `root_id`), no timestamps and no other
non-deterministic value; every path in it is relative. A reader that finds a different
`schema_version`, `tokenizer` or `fold_version`, a missing/extra/malformed meta key, a missing
table, or a file that is not a SQLite database reports `INDEX_CORRUPT` ("run `second-brain index`");
a missing file is `INDEX_MISSING`, decided with `lstat` before any database is opened. SQLite errors
are classified by exception class and `sqlite_errorcode`, never by message text: lock, permission,
read-only, disk-full, I/O and cannot-open errors are `IO_ERROR`, a missing FTS5 module is
`FTS5_UNAVAILABLE`, anything else is `INDEX_CORRUPT`.

## Build and replace

Code: `usecases.build_index.BuildIndex` (policy) and `adapters.sqlite_index_builder` (storage).

1. `check_config` runs first (agent mode without a read-only mount stops here with
   `SOURCE_NOT_READ_ONLY`); then the FTS5 probe: a missing FTS5 is `FTS5_UNAVAILABLE` before anything
   is scanned or written.
2. The source is scanned read-only; every readable note is chunked; the result is one immutable
   snapshot of meta, notes and chunks. Scan errors do not stop the build: the readable notes are
   indexed, `complete` is `false` and `error_count` counts the errors. `root_id` (a hash of the
   canonical source root) goes into the meta rows; the path itself does not.
3. The adapter creates `<state.dir>/index/` with mode 0700 (only now, never in the source root; an
   existing directory is left as it is) and a uniquely named temporary database in that directory.
4. It connects through the single connection helper (`isolation_level=None`, closed afterwards),
   sets `PRAGMA journal_mode=DELETE` (never WAL: a WAL index would leave `-wal`/`-shm` files and break
   read-only opening), writes everything inside one explicit transaction and commits.
5. It runs `PRAGMA integrity_check` (must return `ok`) and the FTS5 command
   `INSERT INTO chunk_fts(chunk_fts) VALUES('integrity-check')` on the temporary database only (the
   FTS5 command is a write).
6. It closes the connection and moves the temporary file onto `index.sqlite3` with `os.replace`.
7. On any failure the temporary database and its `-journal` are deleted and the previous index stays
   byte-identical (an unreadable or old-schema index is also simply replaced by the next successful
   run). Failures are `IO_ERROR` (file system, SQLite I/O), `FTS5_UNAVAILABLE`, or `INTERNAL_ERROR`
   for anything unexpected. The `index` command exits `INDEX_INCOMPLETE` (10) after a successful
   build with `complete = false`.

Not guaranteed: durability across a power loss (no directory `fsync`), exclusion of two concurrent
`index` runs (each uses its own temporary file; the last `os.replace` wins), or removal of a
temporary file left behind by a killed process.

## Search

Code: `hermes_second_brain.domain.query` (query policy), `usecases.search_notes.SearchNotes` (flow) and
`adapters.sqlite_index_reader` (the query). The user-facing contract is in
[CLI_CONTRACT_V1.md](CLI_CONTRACT_V1.md) (`search`).

**Opening.** The index is opened read-only: URI `file:<escaped path>?mode=ro` with `uri=True`, then
`PRAGMA query_only=ON`. The path is escaped by a small helper (`%` to `%25`, `?` to `%3f`, `#` to
`%23`), not by `urllib`. Search never writes, never creates the state directory, never builds an
index and never reads note files. Order of checks (each failure stops the command): query and limit
(`QUERY_INVALID`), the full config check, the FTS5 probe (`FTS5_UNAVAILABLE`), opening the index
(`INDEX_MISSING`, `INDEX_CORRUPT`, `IO_ERROR`), the meta check and `root_id`: the stored `root_id`
must equal `make_root_id` of the configured canonical source root, otherwise `INDEX_CORRUPT` ("built
for a different source root; run `second-brain index`"), and only then the query runs.

**Query construction.** `parse_query` rejects text longer than 512 code points
(`MAX_QUERY_CODE_POINTS`), an empty or whitespace-only query, more than 32 words, NUL and lone
surrogates (`QUERY_INVALID`). The text is split with `str.split()`; every word goes through
`fold_text` (the same fold as the indexed text) and is then quoted as an FTS5 string by doubling every `"`
and wrapping the word in `"`. The quoted words are joined by single spaces, which FTS5 reads as an
implicit AND. The expression is bound as a SQL parameter, never interpolated. AND, OR, NOT, NEAR,
`col:`, `*`, `^`, `-`, parentheses and quotes are therefore literal words. A word that tokenizes to nothing (`*`, `-`, `...`)
is ignored inside the chain; a query made only of such words matches no row and is not an error.

**The query.** `limit` is 1 to 50 (default 10) and also a bound parameter:

```sql
SELECT c.path, c.chunk_id, c.ordinal, c.line_start, c.line_end, c.text, n.sha256, f.rank FROM chunk_fts f JOIN chunks c ON c.seq = f.rowid JOIN notes n ON n.path = c.path WHERE chunk_fts MATCH ? ORDER BY f.rank, c.path, c.ordinal LIMIT ?
```

Any `sqlite3.Error` while running the query or fetching rows is classified by exception class and
`sqlite_errorcode` only (see Schema): I/O class errors are `IO_ERROR`, a missing FTS5 module is
`FTS5_UNAVAILABLE`, everything else `INDEX_CORRUPT`.

**Ranking.** FTS5 `rank` is the bm25 value (negative; smaller is better). Order is the raw `rank`
ascending, then `path` in SQLite BINARY order (UTF-8 bytes), then the chunk ordinal, so ties are
deterministic. The adapter returns the full chunk text; the use case builds the result: the excerpt
is the first 600 code points of that text (`EXCERPT_CODE_POINTS`), `score` is
`float(format(-rank, ".9g")) + 0.0` (higher is better, never `-0.0`, never rounded to 6 decimals because
common words score about 1e-6), and the result `rank` is the 1-based position. Output is
byte-identical for one index, query and limit on one machine and SQLite build; it is not claimed
across SQLite versions. The only backend is `sqlite-fts5` (`BACKEND_NAME`); there is no fallback.

**Discriminative terms.** BM25 scores a word that occurs in about half of all chunks near zero, so the
order of such a query is not meaningful; the golden queries use words that occur in one note.

## Logical equivalence

Two indexes are logically equivalent when `dump_logical_index` gives equal results for them.
`hermes_second_brain.adapters.sqlite_index_dump.dump_logical_index(db_path)` opens the database
read-only and returns a dict of lists, independent of the bytes of the file:

- `meta`: all `(key, value)` rows sorted by key (there are no timestamps to leave out);
- `notes`: `(path, sha256, size_bytes, chunk_count)` sorted by path;
- `chunks`: `(chunk_id, path, ordinal, line_start, line_end, text)` sorted by path bytes, then
  ordinal (the internal `seq` is not included);
- `search_rows`: `SELECT rowid, folded_text FROM chunk_fts ORDER BY rowid`, the rows the full-text
  index can see.

Rebuilding an unchanged source tree must give an equal dump, also when the tree was re-created
(new files with other mtimes, created in another order) at the same root path. The dump includes
`root_id`, so a copy of the tree at a different path is a different index by design. The
tests that prove this are in `tests/test_cli_index.py` (`RebuildEquivalenceTest`).
