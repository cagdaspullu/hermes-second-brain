# Development

Everything here is stdlib-only: no runtime dependencies, no network access needed.
Commands below were run in the project sandbox (CPython 3.11.18, SQLite 3.46.1, no network, no git).
Results from that sandbox are listed in [Evidence levels](#evidence-levels); do not read them as
evidence for any other interpreter or platform.

## Synthetic data only

Use only synthetic fixtures created by the tests or by you for the purpose. Never point tools at real
notes, secrets or production data, and never run them against a production state directory.

## 1. Run the tests

From the repository root:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B -W error -m unittest discover -s tests -v
```

`-W error` turns every warning into a failure. `PYTHONDONTWRITEBYTECODE=1` and `-B` keep `__pycache__`
out of the working tree. The suite uses only `unittest`.

## 2. Build the wheel offline

The package is a pure-Python wheel (`py3-none-any`, `Requires-Python >=3.12`, no `Requires-Dist`).
Build it from a copy that excludes bytecode, so the working tree stays clean (`<WHEEL_DIR>` is any
empty output directory you choose):

```
BUILD_COPY=$(mktemp -d)
tar --exclude=__pycache__ --exclude=.git --exclude=build --exclude=dist --exclude='*.egg-info' --exclude=.venv -cf - . | tar -xf - -C "$BUILD_COPY"
pip wheel --no-deps --no-build-isolation --no-index -w <WHEEL_DIR> "$BUILD_COPY"
```

This needs `setuptools>=61` already installed in the interpreter, because `--no-build-isolation` and
`--no-index` forbid fetching it.

On the sandbox (CPython 3.11) add `--ignore-requires-python` to the `pip wheel` command. It is needed only
because the sandbox interpreter is older than the package's `>=3.12`; do not use it on a >=3.12 host.

Check the result: the wheel should list `hermes_second_brain/{domain,usecases,adapters}/` (with their modules) next to
the existing modules, `Requires-Python: >=3.12`, and no `Requires-Dist` line in `*.dist-info/METADATA`.

## 3. Optional alternative: `uv` or `python -m build` (NOT tested here)

These need network access or build tooling that the sandbox does not have, so they were not run.

```
uv build --wheel          # or
python -m build --wheel
```

Treat any result from them as unverified until someone runs them on a host.

## 4. Install the wheel into a fresh virtual environment

```
python -m venv .venv
.venv/bin/pip install --no-index --no-deps <WHEEL_DIR>/hermes_second_brain-0.1.0-py3-none-any.whl
.venv/bin/second-brain --version
.venv/bin/second-brain doctor
```

On the sandbox (CPython 3.11) the `pip install` line needs `--ignore-requires-python` as well, for the same
reason as the build; without it pip stops with
`ERROR: Package 'hermes-second-brain' requires a different Python: 3.11.18 not in '>=3.12'`.
Installing with `pip --python <venv python> ...` into a `--without-pip` venv needs pip >=22.3 on the host.
`.venv/` is git-ignored.

## 5. Dual-Python rule (AD-2)

Code and tests must run unchanged on two interpreters: the sandbox (CPython 3.11) and the target
(CPython >=3.12; host 3.14 / SQLite 3.53 per the architecture record). Never claim >=3.12 evidence from the
sandbox. CPython 3.15 is not claimed or tested; the subset below avoids the 3.15 changes found in research.

Allowed subset:

- `sqlite3.connect(database, *, isolation_level=None, uri=...)` with keyword arguments only; explicit
  `BEGIN`/`COMMIT`/`ROLLBACK` via SQL; qmark `?` parameters only.
- No `detect_types`, no default adapters/converters (store ISO strings or integers).
- `sqlite3.sqlite_version_info`; `tomllib.load` on a binary file; `os.scandir`/`os.open`/`os.fstat`/`os.lstat`.
- `datetime.now(timezone.utc)` if a clock is ever needed.

Forbidden:

- PEP 695 syntax, `itertools.batched`, `Path.walk`.
- pathlib `glob`/`rglob` (symlink behaviour changed in 3.13) and `Path.is_dir(follow_symlinks=)` (3.13+).
- The `sqlite3` `autocommit` attribute or argument (3.12+); `sqlite3.version`/`version_info` (removed in 3.14).
- `datetime.utcnow()`, `enable_load_extension`.
- `with conn:` as if it closed the connection (it only commits or rolls back); positional `connect()`
  arguments after `database`; named placeholders given a sequence.
- Asserting `unicodedata.unidata_version`.
- Asserting FTS5/`OperationalError` message text (it changes between SQLite versions); classify by exception
  class, `getattr(exc, "sqlite_errorcode", None)`, or our own probes.

Connections are closed with `contextlib.closing` inside the single adapter connection helper; the
architecture test enforces that `sqlite3.connect` is called only there (and in the legacy
`sqlite_fts5.py` in-memory probe).

The full decision record is [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md).

## 6. Layer boundaries

`tests/test_architecture_boundaries.py` (scanner in `tests/architecture_scan.py`) parses the source with `ast`
and fails when `domain/`, `usecases/`, `adapters/` or `cli.py` import something their layer rule forbids, when
a root module other than `composition.py` (for example `doctor.py`, `sqlite_fts5.py`) imports `adapters`, or
when `sqlite3.connect` is called outside the allowed modules. `cli.py` reaches the adapters only through
`composition.py`, which is the single module that imports concrete adapters, so the import rule now applies
to `cli.py` in the tree scan too.

Test helpers that are not tests live next to them: `tests/fakes.py` (in-memory fakes for the use-case ports),
`tests/fake_source_tree.py` (in-memory `SourceTree`), `tests/source_fixture.py` (real temp source trees with a
canary directory outside the root, an audit-hook `open` recorder, a deadline runner that fails instead of hanging on
a FIFO), `tests/fs_helpers.py` (tree snapshots, permission probes), `tests/cli_harness.py` (drives the real CLI in-process
against synthetic temp trees). Tests that need permission bits to be enforced skip with the reason
`process bypasses file permission bits (root or CAP_DAC_OVERRIDE)` when the process is root-like.

Search tests: `tests/search_harness.py` (a `CliWorkspace` that indexes a note tree and runs `search` through the real
CLI), `tests/support/` (reusable, stdlib-only: `resolve_citation` verifies a result against the cited file, `result_shape`
validates the `search --json` documents strictly) and the golden corpus `tests/fixtures/golden/` (synthetic notes plus
`golden_queries.json`; the tests copy the notes into a temp source root and never write to the fixture). `tests/support/`
is a package (`__init__.py`) and `tests/fixtures/` is data only. `unittest discover -s tests` finds a test module only
in `tests/` itself or in a sub-package that has an `__init__.py`; a subdirectory without one silently contributes no
tests, so compare the total test count before and after adding test files.

The older doctor tests are hermetic: `test_cli_doctor` passes an empty `environment` and an empty `HOME`,
and `test_module_entry_point` drops `SECOND_BRAIN_CONFIG`, `XDG_CONFIG_HOME` and `XDG_STATE_HOME` and points
`HOME` at an empty temp directory, so a real `~/.config/second-brain/config.toml` never changes their result.

## Evidence levels

| Level | Status | What it covers |
| --- | --- | --- |
| Sandbox, CPython 3.11.18 / SQLite 3.46.1 | RUN (see the card log for the exact output) | Unit tests, offline wheel build and install with `--ignore-requires-python`, `second-brain --version` and `doctor` from the installed wheel. |
| Host, CPython >=3.12 | NOT RUN from the sandbox; host evidence is owner-supplied (see the macOS row and the recorded host results) | Suite under `-W error`; wheel install without `--ignore-requires-python`; behaviour on newer SQLite. |
| macOS arm64 | Owner-supplied results only, not agent-reproduced; no support claim | FTS5 availability of the installed Python, APFS file-name behaviour, anything platform-specific. A historical pre-remediation FAIL and later post-remediation quality-gate runs on CPython 3.13.5 and 3.12.16 are recorded in [Recorded host results](HOST_EVIDENCE_RUNBOOK.md#recorded-host-results). |

A result only counts for the row where it was produced.

## 7. Security tests (P1.6)

The read-only boundary tests live in the sub-package tests/security and are described, with what they do
and do not prove, in [SECURITY_TESTING.md](SECURITY_TESTING.md). Run them from the repository root with the
top-level directory flag (without it discovery silently finds nothing):

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B -W error -m unittest discover -s tests/security -t tests -v
```

The mount-level module (test_os_read_only_boundary.py) skips in the sandbox; its host-operator runbook is in
SECURITY_TESTING.md. Helper modules of that package (world, cli_process, tree_snapshot, hostile_tree,
audit_policy, audit_tripwire, tripwire_runner, capability_scan, os_denial_probe) are not tests.
