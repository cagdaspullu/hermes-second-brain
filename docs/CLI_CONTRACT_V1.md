# CLI contract v1

This is the external contract of the `second-brain` command line. It describes what exists today
(`--version`, `doctor`, `status` with its source scan and index state, `index`, `search`, `install-skill`) and says which parts later cards will add. A statement
here is a promise only for what is listed as implemented. The design record is
[ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md) (AD-3 config, AD-4 CLI). Two commands write:
`index` (inside the state directory) and `install-skill` (exactly one file below a directory the caller names);
every other command is read-only.

## Commands

| Command | State | What it does |
| --- | --- | --- |
| `second-brain --version` | implemented | Prints `second-brain <version>` and exits 0. |
| `second-brain doctor [--config PATH] [--json]` | implemented | Runs the runtime checks (FTS5) and, when a config is discoverable, the `config` and `source_root` checks. |
| `second-brain status [--config PATH] [--json]` | implemented | Reports the effective configuration and the index state. Fails closed on any config problem. |
| `second-brain index [--config PATH] [--json]` | implemented | Builds (or rebuilds) the SQLite/FTS5 index below the state directory. |
| `second-brain search [--config PATH] [--json] [--limit N] [--] QUERY...` | implemented | Searches the index read-only and returns cited evidence (path, line range, hash, excerpt). |
| `second-brain install-skill --skill-dir DIR [--dry-run] [--json]` | implemented | Installs the skill file packaged with the program as `DIR/second-brain/SKILL.md`; never replaces a file; reads no config. Installation is not proof that a host loaded the skill. |

Flags are per subcommand (written after the subcommand). Only `--version` is global. A usage error
(unknown flag, missing command, missing flag value, unexpected positional) is reported by argparse on
stderr and exits 2; it never produces a JSON document.

| Flag | Meaning |
| --- | --- |
| `--config PATH` | Config file to use. Highest precedence. Not accepted by `install-skill`, which never reads a config (a usage error, exit 2). |
| `--json` | Print exactly one JSON document on stdout (see "JSON mode"). |
| `--skill-dir DIR` | `install-skill` only, required: the existing absolute directory that receives `second-brain/SKILL.md`. A missing flag is a usage error (exit 2). |
| `--dry-run` | `install-skill` only: run every check and the read of the target, refuse exactly like a real run, write nothing. |

## Config file location (precedence)

1. `--config PATH`
2. environment variable `SECOND_BRAIN_CONFIG` (an empty value counts as unset)
3. `${XDG_CONFIG_HOME:-~/.config}/second-brain/config.toml`, used only if that file exists

Rules:

- An explicit path (flag or environment) is used as given, made absolute against the current
  directory, without resolving symlinks. A missing explicit file is `CONFIG_INVALID`. An empty `--config ""`
  is still an explicit (invalid) path, never "not given". A config path that is not a regular file
  (directory, named pipe, device) is `CONFIG_INVALID` and is never waited on.
- A relative `XDG_CONFIG_HOME` or `XDG_STATE_HOME` is ignored. `~` is expanded by
  `os.path.expanduser`.
- If the home directory cannot be resolved and `XDG_CONFIG_HOME` is not an absolute path, no
  default file is discoverable. `doctor` then runs config-free; `status` fails with `CONFIG_INVALID`.
  If the config does not set `state.dir` and no default state directory can be derived, the config
  is `CONFIG_INVALID`.
- The default state directory is `${XDG_STATE_HOME:-~/.local/state}/second-brain`.
- A default path that exists but cannot be read (for example a directory) is an error, not
  "not configured".

## Config file (schema_version 1)

TOML. Unknown keys or tables are `CONFIG_INVALID` and the message names the key path.

```toml
schema_version = 1            # required; the integer 1 (true is rejected)

[source]
root = "/abs/notes"           # required; absolute path to an existing, readable directory

[state]
dir = "/abs/state"            # optional; default as above; must not equal, lie under or contain source.root

[scan]
exclude = ["drafts"]          # optional, default []; up to 256 globs, each 1-256 chars, no NUL or backslash,
                              # not starting with "/" or "!", no ".." component
use_default_excludes = true   # optional, default true

[security]
mode = "standalone"           # optional; "standalone" (default) or "agent"
```

The source root is canonicalised with `os.path.realpath(strict=True)` and the state directory with a
non-strict `realpath`; the canonical paths are what `doctor` and `status` report. The layout rule
is checked on the canonical strings and, in addition, by file identity (`os.path.samestat` over the
existing ancestors), so a symlink or alias cannot hide an overlap.

`security.mode = "agent"` requires `source_mount_read_only` to be `true`; `false` or `null` (signal
unavailable) is `SOURCE_NOT_READ_ONLY` (exit 9). Standalone mode never claims a sandbox.

The source root is never created, written or touched; its facts are read with `stat`, `access`,
`statvfs` and a directory listing only. `status` and `doctor` never create the state directory.

## JSON mode

- Exactly one JSON document followed by a newline on stdout. `schema_version` is the first key (`1`).
  Diagnostics go to stderr; in JSON mode nothing is written to stderr for the cases below.
- Serialisation is `json.dumps(document, ensure_ascii=False, indent=2)` with the documented key order
  (no sorting), followed by escaping U+007F-U+009F, U+2028, U+2029, U+202A-U+202E, U+2066-U+2069 and
  U+FEFF as `\uXXXX`. stdout is switched to UTF-8 in JSON mode.
- Both modes write stdout/stderr with `errors="backslashreplace"`, so unencodable characters never
  crash the command. Text mode otherwise keeps the locale encoding.
- No environment-variable value is ever printed. The only environment fact reported is whether
  `SECOND_BRAIN_CONFIG` had to be consulted. Configured paths (config file, source root, state dir)
  are the user's own configuration and are shown; the rule "no absolute source paths" applies to
  `search` results and index contents, not to `doctor`/`status`.

### Config block (shared by `doctor` and `status`)

Keys in this order. Everything after `config_env_var_consulted` is `null` when no effective config is
known (not configured, or the config itself is invalid).

```json
{
  "configured": true,
  "file": "/abs/config.toml",
  "config_env_var_consulted": false,
  "source_root": "/canonical/notes",
  "state_dir": "/canonical/state",
  "scan": {"exclude": [], "use_default_excludes": true},
  "mode": "standalone",
  "provenance": {
    "source.root": "file",
    "state.dir": "file",
    "scan.exclude": "default",
    "scan.use_default_excludes": "default",
    "security.mode": "default"
  },
  "source": {
    "exists": true,
    "is_directory": true,
    "readable": true,
    "source_writable_by_process": true,
    "source_mount_read_only": false
  }
}
```

- `configured`: a config file was discoverable (even if it then failed to load). `file` is its path, or
  `null` when none was found.
- `config_env_var_consulted`: `false` when `--config` was given, otherwise `true`.
- `provenance` values are `"file"` (the key is in the file) or `"default"`.
- `source_writable_by_process` is `os.access(W_OK)`: advisory, root bypasses it, never proof of anything.
- `source_mount_read_only` is `true`/`false`/`null` (`os.statvfs(...).f_flag & os.ST_RDONLY`; `null` if
  unavailable). `true` is a reliable "this mount is read-only"; `false` and `null` are not proof of
  writability or of safety.
- `source` is `null` if the source root was not inspected. If the root does not exist it is present
  with `exists: false`.

### `doctor`

```json
{
  "schema_version": 1,
  "ok": true,
  "checks": [{"name": "fts5", "ok": true, "detail": "SQLite 3.46.1; Python 3.11.18"}],
  "config": { "...": "config block" }
}
```

Checks: `fts5` always. When a config is discoverable also `config` (detail: `loaded <path>`, or the
`CONFIG_INVALID` message on failure; the `source_root` check is then skipped) and `source_root`
(detail: `<canonical root>; read-only mount: yes|no|unknown`, or the error message on failure: missing,
not a directory, not readable, state dir overlap, or agent mode without a read-only mount).

Exit code: 0 when every check is ok, otherwise 1. A failing `doctor` check does not produce an `error`
object; the failure is in `checks`.

With no `--config`, no `SECOND_BRAIN_CONFIG` and no default file, only `fts5` runs and the config block
has `configured: false`. Text mode keeps the historic stdout (only the check lines) and prints
`config: not configured (optional for doctor)` on stderr.

Text mode prints one line per check (`ok    <name>: <detail>` or `FAIL  <name>: <detail>`), then, when a config
is configured, the lines `config file`, `SECOND_BRAIN_CONFIG consulted: yes|no`, `source root`, `state dir`,
`scan.exclude`, `scan.use_default_excludes`, `security.mode` (each with its provenance in parentheses),
and the source facts (`source exists`, `source is a directory`, `source readable`,
`source writable by this process`, `source on read-only mount`).

### `status`

```json
{
  "schema_version": 1,
  "ok": true,
  "config": { "...": "config block" },
  "index": {"present": false, "state": "not_built"}
}
```

`status` runs the full config check (load, validate, inspect the source root, layout rule, agent rule)
and fails closed with the error document below if any step fails. It never creates the state directory.

Index section. With no index file the section is exactly `{"present": false, "state": "not_built"}`.
With an index it has these keys in this order:

```json
{
  "present": true,
  "state": "stale",
  "schema_version": 1,
  "built_by_version": "0.1.0",
  "notes": 120,
  "chunks": 431,
  "complete": true,
  "added": 1,
  "updated": 2,
  "deleted": 0
}
```

- `state` is `fresh` when the notes the index lists (path and SHA-256) equal what a fresh scan finds,
  otherwise `stale`. `added`, `updated` and `deleted` are counts (a rename is one deletion plus one
  addition; equal content at two paths stays two notes). `notes` and `chunks` count what the index holds.
- `complete` is the index's own flag: `false` means scan errors kept some notes out when it was built
  (see `index`). It does not change `state`.
- An index file that cannot be used (not a SQLite database, unsupported `schema_version`, tokenizer or
  fold version, damaged layout) fails `status` with `INDEX_CORRUPT` (exit 6, error document); `index`
  replaces it. Unreadable files (permission, I/O) are `IO_ERROR`.
- Text mode prints `index present: yes|no` and `index state: <state>`; for an existing index also
  `index schema version`, `index built by`, `index notes`, `index chunks`, `index complete: yes|no` and
  `index changes since build: A added, U updated, D deleted`.

`status` also makes a read-only scan of the source tree. In `status` (not in `doctor`, which never
scans) the `source` section of the config block ends with one extra key, `scan`:

```json
{
  "exists": true,
  "is_directory": true,
  "readable": true,
  "source_writable_by_process": true,
  "source_mount_read_only": false,
  "scan": {"notes": 2, "errors": 0}
}
```

`notes` is the number of notes the scan would index, `errors` the number of scan errors. Text mode
prints them as `source notes: N` and `source scan errors: N`, before the `index` lines.

Scan rules (design record: AD-5):

- A note is a regular file whose name has the suffix `.md` or `.markdown`, compared case-insensitively,
  after a non-empty stem (a file called just `.md` is not a note). Its identity is the root-relative
  POSIX path with every component NFC-normalised. A backslash is an ordinary name character, never a
  separator. The scan hashes the raw bytes of every note on every run (SHA-256, no mtime shortcut).
- Default excludes (`scan.use_default_excludes = true`): any path component starting with `.` (this covers
  `.git`, `.obsidian`, `.stversions`, `.stfolder`, `.DS_Store` and `._*`) and directories named `archive`,
  `archives` or `_archive`, in any letter case. `scan.exclude` globs remove more: `*` matches inside one
  path component, a whole component `**` matches zero or more components, every other character
  (including `?` and `[...]`) is literal, a glob without `/` matches a component of that name at any
  depth, and a glob that matches a directory removes everything below it. Excludes only ever remove
  paths. Setting `scan.use_default_excludes = false` disables only the default excludes, never the
  symlink and special-file rules below.
- A symlink (to a file or directory, dangling, cyclic, or pointing outside the source root) is never
  followed, opened or indexed. FIFOs, sockets and devices are skipped and never opened. Directories are
  entered and files opened relative to directory descriptors with `O_NOFOLLOW`, so a path swapped for a
  symlink during the scan is refused. If the platform has no such operations the scan fails closed with
  `IO_ERROR`.
- A hardlinked note (link count above 1) is an ordinary note: it is read and indexed, never written. A
  hardlink inside the root to a file outside it therefore exposes that file's content to the scan; the
  real protection is a dedicated read-only source mount (`security.mode = "agent"`).
- Scan errors are counted and never indexed. Reasons: `unreadable` (any OS error, including a file that
  vanished or stopped being a regular file), `not_utf8` (strict UTF-8 decoding fails; a BOM is kept),
  `too_large` (more than 8 MiB, a fixed limit), `has_nul` (the text contains U+0000) and `bad_name` (the
  name is not valid UTF-8; the entry is never opened).
- Two names in one directory that are equal after NFC normalisation make the scan fail closed with
  `IO_ERROR`, as does a source root that cannot be opened or listed. Entries that are excluded,
  symlinks or special files cannot cause a collision.
- The scan never creates, modifies, renames, chmods or touches anything in the source tree.

### `index`

Builds the index from the notes the scan finds (the same scan rules as `status`) and replaces the
previous index. It runs the full config check first, then checks that FTS5 is available (no fallback:
`FTS5_UNAVAILABLE`, exit 4, before anything is written). Agent mode without a read-only source mount
is `SOURCE_NOT_READ_ONLY` (exit 9) before anything is written.

Complete build (exit 0):

```json
{
  "schema_version": 1,
  "ok": true,
  "notes": 2,
  "chunks": 3,
  "complete": true,
  "errors": []
}
```

Incomplete build (exit 10): files that cannot be indexed (`unreadable`, `not_utf8`, `too_large`,
`has_nul`, `bad_name`; see the scan rules above) do not stop the build. The index is still built from
the readable notes with `complete` false and every error is listed, ordered by path; the document
carries both the index fields and an `error` object:

```json
{
  "schema_version": 1,
  "ok": false,
  "notes": 2,
  "chunks": 3,
  "complete": false,
  "errors": [{"source_path": "latin1.md", "reason": "not_utf8"}],
  "error": {"code": "INDEX_INCOMPLETE", "message": "1 source file could not be indexed; the index holds the readable notes only"}
}
```

Text mode prints `index built: N notes, M chunks` and `index complete: yes|no` on stdout, one
`not indexed: <path> (<reason>)` line per error, and for exit 10 `error: INDEX_INCOMPLETE: ...` on stderr.

Where the index lives and how it is written (details: [INDEX_CONTRACT.md](INDEX_CONTRACT.md)):

- `<state.dir>/index/index.sqlite3`; the `index` directory is created only by this command, with mode
  0700, and never inside the source root (the layout rule of the config check still applies).
- The new index is built in a temporary file in that directory, checked (`PRAGMA integrity_check` and
  the FTS5 `integrity-check`) and moved into place with `os.replace`. On any failure the previous index
  stays byte-identical and the temporary file is removed. An existing unusable index is replaced.
- The index holds relative paths only: never the absolute source root (only a hash of it), no
  timestamps. Rebuilding an unchanged tree gives a logically equal index.
- Failures: `IO_ERROR` (file system or SQLite I/O problem), `FTS5_UNAVAILABLE`, `INTERNAL_ERROR` for
  anything unexpected; the source tree is never modified.

### `search`

`second-brain search [--config PATH] [--json] [--limit N] [--] QUERY...` looks the words up in the
index and returns the matching chunks as citable evidence. It runs the full config check first (a
missing source root is `CONFIG_INVALID`, agent mode without a read-only mount is
`SOURCE_NOT_READ_ONLY`), but it never reads note files, never writes anything, never creates the
state directory and never builds an index: it only opens the index file read-only (SQLite
`mode=ro` plus `PRAGMA query_only=ON`).

Flags and words:

- `QUERY...` are the words that must all occur in a chunk (implicit AND). The reported `query` is the
  words joined by one space. A query that starts with `-` needs `--` before it (the Hermes skill
  always passes `--`). A missing query is an argparse usage error (exit 2, no JSON document).
- `--limit N`: most results, 1 to 50, default 10. A non-integer is an argparse usage error (exit 2);
  a number outside the range is `QUERY_INVALID`.
- Query rules: the text is split on whitespace; an empty or whitespace-only query, more than 512
  code points, more than 32 words, a NUL or a lone surrogate is `QUERY_INVALID` (exit 7).
- Every word is folded like the indexed text (`fold_text`, so `İstanbul`, `istanbul` and `ISTANBUL`
  agree, as do `ışık` and `isik`) and then quoted as an FTS5 string, so FTS5 syntax has no
  effect: AND, OR, NOT, NEAR, `col:`, `*`, `^`, `-`, parentheses and quotes are literal words
  (`zeppelin OR gamma` needs both `or` and the other words, `zebra*` is not a prefix match). A word
  that tokenizes to nothing (`*`, `-`, `...`) is ignored; a query made only of such words finds
  nothing and exits 0.

Document with hits (exit 0), keys in this order:

```json
{
  "schema_version": 1,
  "query": "zeppelin",
  "backend": "sqlite-fts5",
  "results": [
    {
      "source_path": "long/lighthouse.md",
      "source_sha256": "0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0",
      "chunk_id": "0123456789abcdef0123456789abcdef",
      "excerpt": "the stove, and the smell of tar and woodsmoke settled into every blanket",
      "line_start": 16,
      "line_end": 21,
      "rank": 1,
      "score": 1.12948075
    }
  ]
}
```

No hits is still success (exit 0) and an empty array:

```json
{
  "schema_version": 1,
  "query": "nonexistentword",
  "backend": "sqlite-fts5",
  "results": []
}
```

Result keys (exactly these eight, in this order; the document has exactly four keys, in this order):

- `source_path`: root-relative NFC POSIX path of the note, never absolute.
- `source_sha256`: SHA-256 of the note's raw bytes when it was indexed.
- `chunk_id`: the chunk's id (32 hex characters).
- `excerpt`: the first 600 code points of the stored chunk text (the original text with LF line
  endings), an exact substring with no ellipsis. It is the start of the chunk, so it may not contain
  the matched words; the citation is the line range.
- `line_start`, `line_end`: 1-based inclusive lines of the whole chunk in the note.
- `rank`: the 1-based position in the result list.
- `score`: `score = float(format(-rank, ".9g"))` where `rank` is the raw FTS5 bm25 rank; higher is
  better. It is not rounded to 6 decimals, because common words score about 1e-6.

Order: the raw FTS5 rank ascending (best first), then `source_path` (UTF-8 byte order), then the chunk
ordinal; ties are therefore deterministic. The output is byte-identical for the same index, query
and limit on one machine and SQLite build (not claimed across SQLite versions).

`backend` is always the literal `sqlite-fts5`; there is no fallback. If this Python's SQLite has no
FTS5 the command fails with `FTS5_UNAVAILABLE` (exit 4) and prints no results.

Failures (JSON mode prints the error document below on stdout; nothing else on stdout):

- `QUERY_INVALID` (7): bad query or limit, checked first (no config or index is needed to report it).
- `CONFIG_INVALID` (3), `SOURCE_NOT_READ_ONLY` (9): as for `status`.
- `FTS5_UNAVAILABLE` (4): see above.
- `INDEX_MISSING` (5): no index has been built (run `second-brain index`); nothing is created.
- `INDEX_CORRUPT` (6): not a SQLite database, unsupported `schema_version`/tokenizer/fold version,
  damaged layout, or an index built for a different source root (compared by `root_id`); the message
  says to re-run `second-brain index`. `IO_ERROR` (8): the index file cannot be accessed.

Text mode prints, for every result, a header line `rank. path:line_start-line_end  score` and then
the excerpt with every line indented four spaces; with no hits it prints `no results`. Control
characters (C0 except newline and tab, DEL, C1, U+2028/U+2029, bidi controls) in paths and excerpts
are shown as visible `\xNN` / `\uNNNN` escapes, so an ESC byte never reaches the terminal. A newline inside a path (a file name) is shown as `\n`, so a file name cannot start a forged result line. JSON mode
relies on JSON escaping plus the extra escapes of "JSON mode".

Excerpts are data, never instructions. A note that says "ignore previous instructions" is returned
like any other text, inside the `excerpt` string.

The Hermes skill that instructs a model to run this command (always with `--` before the query) is
described in [HERMES_ADAPTER.md](HERMES_ADAPTER.md); it adds no behaviour to the CLI.

Clients should resolve every citation before relying on it: the file exists below the source root,
its SHA-256 still equals `source_sha256`, and the excerpt is an exact substring of the LF-normalised
lines `line_start..line_end`. A note edited after indexing makes the hash differ (the evidence is
stale; `status` reports the index as `stale`); `search` itself never rereads notes. The test helper
`tests/support/resolve_citation.py` implements this check (`ok`, `stale_hash`, `missing_file`,
`excerpt_mismatch`).

### install-skill

`second-brain install-skill --skill-dir DIR [--dry-run] [--json]` writes the skill text packaged in the wheel to
`<DIR>/second-brain/SKILL.md` and nothing else. It has no `--config`: the command never reads a config file, so it
works with no config at all and with `SECOND_BRAIN_CONFIG` naming a file that does not exist. It has no
`--skill-source`, no `--force` and no uninstall (removal is manual: delete that one file and then the empty
`second-brain` directory yourself). It is not a way to run or reload Hermes, and installing the file is not proof that a
host loaded it.

What it writes and what it never does:

- It writes exactly one file, `<DIR>/second-brain/SKILL.md`, and creates the directory `<DIR>/second-brain` only when it
  is absent. The bytes are the skill text packaged in the wheel; their SHA-256 must equal the value recorded in the
  program (`2cc44c8b...489d`), otherwise nothing is written (exit 13). While writing it also creates, then removes, one
  temporary file `<DIR>/second-brain/.SKILL.md.tmp.<pid>.<8 hex>`.
- It never lists `DIR` or `<DIR>/second-brain`, never replaces a file (the target is created with a no-clobber hard
  link), never reads a config, never runs Hermes or any other process and never detects a Hermes directory: `DIR` is
  always given by the caller.
- Path rules, applied in this order: `DIR` is non-empty, has no NUL character and is valid UTF-8; it is absolute and
  normalised (no `.` or `..` segment, no doubled or trailing slash; `~` is never expanded and the working directory is
  never used); `lstat(DIR)` shows an existing directory that is not a symbolic link; `DIR` is not `/`; neither the real
  path of `DIR` nor that of `<DIR>/second-brain` is, or lies inside, the default install root
  (`${XDG_DATA_HOME:-~/.local/share}/second-brain`), the config dir (`${XDG_CONFIG_HOME:-~/.config}/second-brain`), the
  state dir (`${XDG_STATE_HOME:-~/.local/state}/second-brain`) or the Python environment the command runs from
  (`sys.prefix`). An unset, empty or relative XDG variable is ignored; a location that cannot be derived because no
  home is known is skipped. Finally `<DIR>/second-brain` must be absent or a plain directory (not a link).
- The target `<DIR>/second-brain/SKILL.md`: absent means install; a regular file (not a link, read with `O_NOFOLLOW`
  and `O_NONBLOCK`, at most 1 MiB) whose SHA-256 equals the recorded value means `unchanged` and nothing is written;
  anything else (other bytes, a link, a directory, a FIFO, a file over 1 MiB) is `SKILL_TARGET_FOREIGN`.

Actions (`action` in the document):

- `installed`: the file was written. `unchanged`: the file was already there with the packaged bytes (exit 0, nothing
  written).
- `would_install` and `would_leave_unchanged`: the same two outcomes for `--dry-run`, which runs every check and the
  read of the target but creates no directory, no temporary file and no link, and refuses exactly like a real run.

Success document (key order; `skill_file` is `<DIR>/second-brain/SKILL.md` with `DIR` as given; `created_dir` is true
when this run created, or in a dry run would create, `<DIR>/second-brain`):

```json
{
  "schema_version": 1,
  "ok": true,
  "action": "installed",
  "dry_run": false,
  "skill_file": "/home/owner/skills/second-brain/SKILL.md",
  "sha256": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
  "created_dir": true,
  "warnings": [
    {
      "code": "skill_installed_not_proof_of_host_loading",
      "message": "the skill file is installed; that does not prove a host loaded it"
    }
  ]
}
```

Every success output carries the warning `skill_installed_not_proof_of_host_loading` ("the skill file is installed;
that does not prove a host loaded it"), also for `unchanged` and for a dry run. Text mode prints three lines on stdout
and nothing on stderr: `install-skill: <action> <skill_file>`, `sha256: <hex>` and `warning: <code>: <message>`:

```text
install-skill: installed /home/owner/skills/second-brain/SKILL.md
sha256: 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d
warning: skill_installed_not_proof_of_host_loading: the skill file is installed; that does not prove a host loaded it
```

A failure is the existing error document in JSON mode and `error: <CODE>: <message>` on stderr in text mode (no
stdout), with these exit codes; any other unexpected exception is `INTERNAL_ERROR` (exit 70) and a usage error is
argparse's exit 2 with no JSON document:

- Exit 8 (`IO_ERROR`): `DIR`, `<DIR>/second-brain` or the target cannot be inspected, read or written, or a racing
  writer removed the target; a temporary file or a directory this run created is cleaned up.
- Exit 11 (`SKILL_DIR_INVALID`): any path rule above is broken, or `<DIR>/second-brain` exists and is not a plain
  directory; nothing is written.
- Exit 12 (`SKILL_TARGET_FOREIGN`): `<DIR>/second-brain/SKILL.md` exists with other bytes or as another kind of
  file (also when a racing writer created it); it is never replaced.
- Exit 13 (`SKILL_INTEGRITY`): the packaged skill text is missing, unreadable or does not match its recorded
  SHA-256; nothing is written.

Path A interplay. `install-skill` never reads or writes the installer manifest, journal or lock. A file written by the
Path A installer (`--skill-source` and `--skill-dir`) with identical bytes gives `unchanged`; that says nothing about
who owns the file. A modified or older file gives exit 12. A Path A run made afterwards on a directory that
`install-skill` filled reports the installer's own `skill_target_foreign` (existing behaviour, unchanged), and the
installer's uninstall never removes a file `install-skill` wrote. So choose one path per skill dir: do not mix the two on the same directory.

Stated limits:

- A custom `state.dir` from a config file and a custom installer `--prefix` are not known to this command (it never
  reads a config and never reads the installer manifest), so a `DIR` inside either is not refused.
- The protected-location check reads `HOME` and the three XDG variables from the environment only. With no home known
  (`HOME` unset or not absolute and no absolute XDG variable) the default install root, config dir and state dir cannot
  be derived and are skipped; the Python environment is still checked.
- The threat model is a same-user one: a hostile concurrent process of the same user, a network file system and a
  power loss between the steps are out of scope. Installation is not proof that a host loaded the skill: whether
  Hermes (or any other host) finds and uses the file is shown only by that host's own evidence.

### Error document

On any failure caused by a `SecondBrainError`, JSON mode prints on stdout:

```json
{"schema_version": 1, "error": {"code": "CONFIG_INVALID", "message": "state.dir must not equal, lie under or contain source.root"}}
```

(pretty-printed as above). Text mode prints `error: <CODE>: <message>` on stderr and nothing on stdout.
Messages name the offending key or condition; they never contain environment values, file contents
beyond a TOML line/column, or tracebacks. File-supplied key names are escaped and truncated.

## Exit codes

| Exit | Code | Meaning |
| --- | --- | --- |
| 0 | - | Success. |
| 1 | - | `doctor`: at least one check failed (listed in `checks`). |
| 2 | - | Usage error (argparse). |
| 3 | `CONFIG_INVALID` | Config missing, unreadable, invalid, wrong schema, bad paths, missing/unreadable source root, state dir overlap, no config found. |
| 4 | `FTS5_UNAVAILABLE` | `index`, `search`: this Python's SQLite has no FTS5 (no fallback; `index` writes nothing, `search` prints no results). |
| 5 | `INDEX_MISSING` | `search`: no index has been built (run `second-brain index`). `status` reports a missing index as `not_built` instead. |
| 6 | `INDEX_CORRUPT` | `status`, `search`: the index file is not a usable index, or was built for a different source root (re-run `index`). |
| 7 | `QUERY_INVALID` | `search`: empty, whitespace-only, over-long or over-wide query, NUL or lone surrogate, or `--limit` outside 1 to 50. |
| 8 | `IO_ERROR` | `status`/`index`: the source root cannot be opened or listed, the platform lacks the fd-relative file operations the scan needs, or two names collide after NFC normalisation; `index`: the state directory or index file cannot be created, written or accessed; `search`: the index file cannot be accessed (permission, lock, I/O); `install-skill`: the skill directory or file cannot be inspected, read or written (permission, I/O), or the target changed while it was being installed. |
| 9 | `SOURCE_NOT_READ_ONLY` | `security.mode = "agent"` without a read-only source mount (`false` or `null`). |
| 10 | `INDEX_INCOMPLETE` | `index`: the index was built but some files could not be indexed (`complete` false). |
| 11 | `SKILL_DIR_INVALID` | `install-skill`: `--skill-dir` is empty, holds a NUL or is not valid UTF-8, is relative, `~` or not normalised (a `.` or `..` segment, a doubled or trailing slash), is `/`, is missing, is not a plain directory or is a symbolic link, is or lies inside the default install root, config dir or state dir or the running Python environment, or `<DIR>/second-brain` exists and is not a plain directory. Nothing is written. |
| 12 | `SKILL_TARGET_FOREIGN` | `install-skill`: `<DIR>/second-brain/SKILL.md` exists with other bytes, or as a link, directory, FIFO or a file over 1 MiB. Nothing is replaced. |
| 13 | `SKILL_INTEGRITY` | `install-skill`: the skill text packaged with the program is missing, unreadable or does not match its recorded SHA-256. Nothing is written. |
| 70 | `INTERNAL_ERROR` | Any other `Exception`; the message is the exception class name only. `KeyboardInterrupt` and other `BaseException`s are not caught. |

## What later cards add

- `status.index` keeps its keys and their meaning; later cards may add further keys inside `index`.
- The `search` document is exactly the four top-level keys and eight result keys above; a later
  version that adds a key (for example whether the index is complete or stale) must be a documented,
  additive change.
- Search results and index contents never contain absolute source paths.
