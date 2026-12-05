# P1 quality gate

The P1 quality gate is: clean install, deterministic rebuild, add/update/delete behaviour, actual citations
that resolve to the source, source bytes unchanged, security tests passing, and an independent review of the
adapter diff. Unit tests alone do not satisfy the gate. `scripts/quality_gate.py` gathers machine-readable
evidence for every element that a script can check, on whichever interpreter runs it, and says plainly what it
cannot check. It never fabricates a pass.

The harness is an outer-layer tool: standard library only, not part of the wheel. It drives the product through
its module entry point (and the installed script for the clean install) and imports only `dump_logical_index`
and the test helper `resolve_citation`.

## Running it

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B scripts/quality_gate.py --out <dir> [--wheel PATH] [--source-fixture DIR]
```

- `--out` is required. The harness writes `quality_gate_report.json` (`schema_version` 1) and
  `quality_gate_report.md` there and nowhere else. It refuses an `--out` inside the repository or inside the
  fixture, and a path that is a file.
- `--source-fixture` defaults to `tests/fixtures/golden`. Any fixture, the default included, must contain a
  regular file named `SYNTHETIC_FIXTURE` next to a `notes/` directory and `golden_queries.json`; otherwise the
  harness refuses to start. It never touches real notes.
- `--wheel` installs that wheel instead of building one.
- Every child process runs with `PYTHONPATH=<repo>/src`, `-B`, `-W error` and `PYTHONDONTWRITEBYTECODE=1`.
  The harness sets `SECOND_BRAIN_QG_ACTIVE=1` in every child environment and refuses to start (exit 2) when it
  is already set: the full unit suite contains the harness's own tests, so this stops it from running itself.
- Exit status: 0 PASS, 1 FAIL, 3 INCOMPLETE, 2 refused (bad arguments, unsafe paths, recursion).

## Verdict

`compute_verdict(check_results, environment)` is pure and unit-tested.

| Verdict | When |
| --- | --- |
| FAIL | any check failed (also a check that crashed, or produced a status other than pass, fail or skip: that is refused as an error) |
| INCOMPLETE | no failure, but a required check was skipped or not run, or `environment_ok` is false |
| PASS | every required check passed, none skipped, and `environment_ok` is true |

`environment_ok` is true only for CPython 3.12 or later with FTS5. The harness derives it from the recorded
facts as well as from the flag, so a report that claims it for Python 3.11 still cannot be PASS. The reason
recorded is `not CPython >=3.12 evidence`. A run in the 3.11 sandbox is therefore INCOMPLETE by construction,
and the report says why. No Python 3.15 support is claimed: only what actually ran is reported.

## The checks

| Check | What it proves | Evidence the check records |
| --- | --- | --- |
| QG-ENV | which interpreter, SQLite and platform produced the evidence, and whether FTS5 works | Python version and implementation, `sqlite_version`, platform, `fts5_available`, `environment_ok`, reason |
| QG-INSTALL | a clean install works: a wheel (built offline from a copy, or `--wheel`) installed into a fresh `--without-pip` venv with `pip --python`; the installed `second-brain --version` and `doctor --json` run from a directory outside the repository with `PYTHONPATH` unset; the imported package is inside the venv, not `src/` | pip version, wheel name, sha256, `Requires-Python`, `Requires-Dist`, every command with its exit status. On Python before 3.12 both pip commands add `--ignore-requires-python` and the check says so; on 3.12 or later neither does. pip older than 22.3, or an unavailable build backend, is a skip with the exact reason |
| QG-REBUILD | indexing is deterministic: two builds of an unchanged tree and a build from a re-created copy give equal logical dumps (`dump_logical_index`) and byte-equal answers to every golden query | counts, SHA-256 of the golden answers; a run with no hits cannot pass |
| QG-MUTATE | on a working copy: add, update, delete, rename and the same content at two paths, with `index` after each step; unique marker tokens are (not) found by `search` as expected; `status` goes stale after each change and fresh after `index`, with the documented added, updated and deleted counts | per-step states and counts, every search with its expected and found paths |
| QG-CITATIONS | every hit of every golden and mutation query passes `resolve_citation` (`ok`); after tampering with a cited note the verdict is `stale_hash` | hit counts, verdict counts, the tamper verdict |
| QG-IMMUTABLE | the fixture tree (listing, SHA-256, mtime, mode, including `SYNTHETIC_FIXTURE`) is identical before and after the whole run; the working copy differs from the fixture only by the harness's own mutations. It runs last | entry count, any difference |
| QG-SECURITY | `tests/security` ran with 0 failures and at least one test. The OS-level denial tests (`HostReadOnlyMountTest`) are a required item: if they skipped, the check is `skip` with `needs real read-only mount`, never `pass` | counts, the exact skip list, `os_denial` ran, skipped or missing |
| QG-UNIT | the whole suite ran with 0 failures and at least one test | counts, the skip list, and whether the tokenizer fixture test passed (`tokenizer_fixture_test`) |
| QG-ADAPTER | `tests/adapters` ran with 0 failures and at least one test. `pass` means in-repo conformance only | counts, the skip list |

Skip semantics (decided): a unittest subset is `pass` when it ran with no failures or errors even if some tests
skipped; every skipped test and its exact reason is listed in the check detail and in the markdown report. The
only skip that changes a verdict is the named required one (the OS-level denial tests). Skips caused by running
as root or with `CAP_DAC_OVERRIDE` are listed as informational.

## What the harness does not check

- Platform support: this harness does not certify platform support. It records the observed platform in
  `environment.platform` and checks only what the other checks name. No support is claimed for macOS arm64 or
  any other platform. Owner-supplied macOS arm64 results (a historical pre-remediation FAIL, then
  post-remediation runs on CPython 3.13.5 and 3.12.16) are recorded as received, not agent-reproduced, in
  [HOST_EVIDENCE_RUNBOOK.md](HOST_EVIDENCE_RUNBOOK.md#recorded-host-results). A report generated on a Mac states
  the Mac in `environment.platform`; its not-checked list never says that host was not run.
- The independent review of the adapter diff is done by a reviewer card, not by this script.
- The Hermes host handshake (installed, loaded, called) needs a host operator: receipt B in
  [HOST_EVIDENCE_RUNBOOK.md](HOST_EVIDENCE_RUNBOOK.md).
- `git diff --check` and worktree status: git is absent in the sandbox, so these are host steps. The host
  whitespace command is `git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check .`
  (Step i of [HOST_EVIDENCE_RUNBOOK.md](HOST_EVIDENCE_RUNBOOK.md)). `cr-at-eol` makes a CR at the end of a
  line count as part of the line ending, so the intentional CRLF fixture
  `tests/fixtures/golden/notes/windows/crlf.md` is not reported; trailing spaces/tabs, blank lines at end of
  file and a space before a tab are still errors because `blank-at-eol`, `blank-at-eof` and `space-before-tab`
  stay in the list. The fixture is not changed.
- A real read-only mount: only where `SECOND_BRAIN_TEST_RO_SOURCE` points at one (see
  [SECURITY_TESTING.md](SECURITY_TESTING.md)).

## Mapping: backlog areas and gate elements

The original backlog text is not part of the repository. The rows below are derived from the architecture
record ([ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md)) and the tests that shipped with each card; a
reviewer should reconcile them against the backlog bullets. "Sandbox" is the CPython 3.11.18 / SQLite 3.46.1
code sandbox. "Host-only" is evidence nobody can produce there.

| Area | Test files | Harness check | Sandbox | Host-only |
| --- | --- | --- | --- | --- |
| P1.1 package scaffold, CLI version, FTS5 doctor | `tests/test_cli_version.py`, `tests/test_doctor.py`, `tests/test_cli_doctor.py`, `tests/test_module_entry_point.py`, `tests/test_sqlite_fts5_check.py`, `tests/test_sqlite_fts5_probe.py` | QG-INSTALL, QG-ENV | runs, with `--ignore-requires-python` because the wheel needs 3.12 | install without that flag on CPython 3.12 or later (receipt A) |
| P1.1b dual-Python hygiene, warnings as errors | `tests/test_architecture_boundaries.py`, `tests/test_sqlite_tokenizer_equivalence.py` | QG-UNIT | runs on 3.11 | the same suite on CPython 3.12 or later, newer SQLite and FTS5 message drift (receipt A) |
| P1.2 config and CLI contract | `tests/test_domain_config.py`, `tests/test_adapter_toml_config_source.py`, `tests/test_usecase_check_config.py`, `tests/test_cli_config_commands.py`, `tests/test_domain_layout.py`, `tests/test_cli_contract_doc.py` | QG-UNIT | runs | case-alias state-directory check on macOS: owner-supplied runs only, not agent-reproduced |
| P1.3 scanner and source identity | `tests/test_domain_scan.py`, `tests/test_domain_source_path.py`, `tests/test_domain_exclusion.py`, `tests/test_adapter_filesystem_source_tree.py`, `tests/test_scan_source_filesystem.py`, `tests/test_usecase_scan_source.py`, `tests/test_cli_status_scan.py` | QG-UNIT, QG-MUTATE (freshness, rename, duplicates) | runs | APFS name normalisation and the `O_NOFOLLOW` errno on macOS: owner-supplied runs only, not agent-reproduced |
| P1.4a chunking and text folding | `tests/test_domain_chunking.py`, `tests/test_domain_text_fold.py` | QG-UNIT | runs | rerun on CPython 3.12 or later (receipt A) |
| P1.4b SQLite/FTS5 index and rebuilds | `tests/test_adapter_sqlite_index_builder.py`, `tests/test_adapter_sqlite_index_dump.py`, `tests/test_adapter_sqlite_index_reader.py`, `tests/test_adapter_sqlite_errors.py`, `tests/test_adapter_sqlite_connection.py`, `tests/test_usecase_build_index.py`, `tests/test_cli_index.py`, `tests/test_index_contract_doc.py` | QG-REBUILD, QG-MUTATE | runs | rebuild equality on the host's SQLite build; a fail-closed demonstration (receipt A step ii) |
| P1.5 search with cited evidence | `tests/test_domain_query.py`, `tests/test_usecase_search_notes.py`, `tests/test_cli_search.py`, `tests/test_golden_queries.py`, `tests/test_support_resolve_citation.py`, `tests/test_support_result_shape.py`, `tests/test_adapter_search_presenters.py` | QG-CITATIONS, QG-REBUILD (golden answers byte-equal) | runs | byte-equality is claimed per machine and SQLite build, so rerun on the host |
| P1.6 security tests | `tests/security/test_source_immutability.py`, `tests/security/test_path_confinement.py`, `tests/security/test_hardlink_behavior.py`, `tests/security/test_audit_tripwire.py`, `tests/security/test_prompt_injection.py`, `tests/security/test_static_capability_scan.py`, `tests/security/test_os_read_only_boundary.py` | QG-SECURITY, QG-IMMUTABLE | runs, except the OS-level denial tests (skipped without a real read-only mount) and permission-bit tests as root | the podman `:ro` run (receipt A step v) |
| P1.7 Hermes adapter | `tests/adapters/test_skill_conformance.py`, `tests/adapters/test_skill_format.py`, `tests/adapters/test_adapter_files.py`, `tests/adapters/test_adapter_doc.py` | QG-ADAPTER (in-repo conformance only) | runs; the independent review of the adapter diff was a reviewer card | Hermes host handshake, levels 1 to 3 (receipt B) |

| Gate element | Harness check | Sandbox | Host-only |
| --- | --- | --- | --- |
| clean install | QG-INSTALL | runs on 3.11 with `--ignore-requires-python` | CPython 3.12 or later without it |
| deterministic rebuild | QG-REBUILD | runs | host SQLite build |
| add/update/delete behaviour | QG-MUTATE | runs | rerun on the host |
| citations resolve to the source | QG-CITATIONS | runs | rerun on the host |
| source bytes unchanged | QG-IMMUTABLE and `tests/security/test_source_immutability.py` | runs | read-only mount (receipt A step v) |
| security tests pass | QG-SECURITY | runs, required item skipped | real read-only mount |
| independent review of the adapter diff | not machine-checked | a reviewer card | none |
| unit tests (never enough alone) | QG-UNIT, QG-ADAPTER | runs | CPython 3.12 or later |

The harness's own tests are in `tests/test_quality_gate.py`. They use injected runners and fake pip and venv
behaviour, run the checks through an in-process CLI on a copy of the golden fixture, and never run the harness
or `unittest discover` on the real tests directory. The real harness is run by hand (see the card that built it).

This document and the harness make no support claim for any platform, macOS arm64 included.
