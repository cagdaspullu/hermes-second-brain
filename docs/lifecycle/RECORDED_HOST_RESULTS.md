# Recorded host results (P2.4c)

## 1. Status, scope and non-claims

Status: this document records the P2 host receipts as received on the board, plus the one P1 receipt that is the only
host-skill-loading evidence, plus clearly labelled sandbox evidence. It is a record, not a verdict: nothing in it is improved,
rounded up or carried from one interpreter, toolchain or platform to another. The matrix in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md)
is checked against the receipt block of section 3 by `tests/lifecycle/test_support_matrix.py`.

Non-claims:

- This document makes no platform support claim.
- This is not a public release.
- This is not a claim of P1 human acceptance.
- The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.

The pip, pipx and uv install paths (Path B) have their own receipts in section 9. The Linux receipts of the wheel v3 / README bundle (REL-4: gate run 6, Path B run 4, install-skill harness; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the current wheel) are in sections 3, 4, 9 and 10 and are summarised in section 11; the wheel v2 (old wheel (97b29bff6eb2..., bundle of 2026-11-29)) and the oldest wheel are history. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit).

## 2. How to read this document

**As received.** Every number, verdict and per-check status below was copied from a receipt comment on its card and is attributed to that
card and comment. Quotation marks mark wording copied verbatim. Absolute scratch paths of the host are left out. The operator of the L receipts and of the
receipt `P2-M-NOTRUN` is the trusted orchestrator profile `default`; the operator of the receipt `P2-M-v1-cp3.13.5-conda-plain` is the owner
(an owner-supplied run, recorded in section 5), and so is the operator of the later receipt `P2-M-v2-cp3.13.5-conda-plain` (a second owner-supplied run). Nothing here was observed by this card, and nothing was observed by any agent on macOS. The raw gate
reports (JSON and Markdown) of the L receipts were not attached to the cards by the operator (see the deviations of each run), so no value was
checked against them.

**Receipt ids.** Ids are stable and are what the matrix cites.

| Id pattern | Kind | Meaning |
| --- | --- | --- |
| `P2-L-v<N>-cp<version>-<toolchain>` | `lifecycle-gate` | one row of one run of the lifecycle gate (`plain` or `overlay`) on the Linux host; N = 1 is RECEIPT L (comment 503), 2 is v2 (514), 3 is v3 (518, corrected by 519), 4 is v4 (521) |
| `P2-L-v6-cp<version>-<toolchain>` | `lifecycle-gate` | one row of the v6 run of the lifecycle gate on the wheel v3 / README bundle (wheel hash 0bc29dcb...d896, the current wheel); 4 rows (`plain` and `overlay` on CPython 3.12.3 and 3.14.9); posted by REL-4 on card t_77166802 as the series in comments 668-678 (section 11) |
| `P2-L-v5-cp<version>-<toolchain>` | `lifecycle-gate` | history: one row of the v5 run of the lifecycle gate on the wheel v2 bundle (wheel hash 97b29bff...908d, old wheel (97b29bff6eb2..., bundle of 2026-11-29)); 4 rows (`plain` and `overlay` on CPython 3.12.3 and 3.14.9); the receipt text is that of the re-run (comment 602, with correction 603), the first run and its failures are kept in the notes of the receipts |
| `PB-L-v3-cp<version>-<tool>` | `path-b-run` | Path B (pip, uv, pipx) on the wheel v3 / README bundle, host-side run 4 (REL-4, card t_77166802, comments 668-678); six receipts, section 9.10 |
| `PB-L-v2-<tool>-cp<version>` and `PB-L-v2-pipx-notrun` | `path-b-run` and `path-b-not-run` | history: Path B (pip, uv; pipx not run) on the wheel v2 bundle, host-side run 2 (comment 604 on card t_ade3d1c2); the PB-L-v1-* ids are the old wheel run 1 |
| `PB-M-v2-pip-cp3.13.5`, `PB-M-v2-uv-notrun` and `PB-M-v2-pipx-notrun` | `path-b-run` and `path-b-not-run`, with `origin` `owner-supplied` | Path B (pip; uv and pipx not run) on the wheel v2 bundle on macOS arm64: the OWNER-SUPPLIED run 3 (2026-12-05), not reproduced by any agent; source card t_aecb1b3e; section 9.8 |
| `H-v3-cp3.12.3`, `H-v3-cp3.14.9` | `install-skill-run` | the REL-4 install-skill harness reports of the Path A installer on the wheel v3 / README bundle (section 10; comments 668-678 on card t_77166802); installation only, host skill loading stays NOT RUN |
| `H-cp3.12.3`, `H-cp3.14.9` | `install-skill` | history: the HOST-A install-skill harness reports of the Path A installer on the wheel v2 bundle (section 10; comment 600 on card t_81731bd7); installation only, host skill loading stays NOT RUN |
| `P2-L-v<N>-prod-entry-cp3.14.9-overlay` | `production-entry` | the operator's own run of the production installer entry on the bundle of that run |
| `P2-L-v4-absent-cp<minor>` | `not-run` | an interpreter that does not exist on the host |
| `P2-M-NOTRUN` | `not-run` | RECEIPT M: no macOS arm64 runner (an earlier, different fact than the next row) |
| `P2-M-v<N>-cp<version>-<interpreter>-<toolchain>` | `lifecycle-gate` | one OWNER-SUPPLIED run of the lifecycle gate on macOS arm64; not reproduced by any agent; N = 1 is the owner-supplied macOS arm64 run 1 (verdict FAIL), N = 2 is the later run 2 (verdict PASS) |
| `P1-B-...` | `host-handshake` | the P1 host handshake, receipt B (P1 evidence, not rerun) |
| `P2-SBX-...` | `sandbox` | sandbox evidence (CPython 3.11.18), never a matrix row |

**Comment numbers.** The REL-4 receipts (`P2-L-v6-*`, `PB-L-v3-*`, `H-v3-*`) were posted by the operator `default` on card t_77166802 as the series `REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)`, comments 668-678 (11 parts), with the closing note in comment 679; their `source.comment` is null as posted (section 11.1). The L receipts were posted as comments 503, 514, 518 (with correction 519) and 521 on card t_2fd1e956. The v5 receipts (`P2-L-v5-*`) and the install-skill reports (`H-*`) were posted by the HOST-A operator on card t_81731bd7 as comments 600 (first run and harness reports), 602 (re-run receipts) and 603 (correction); the `PB-L-v2-*` receipts were posted by the HOST-B operator on card t_ade3d1c2 as comment 604. The reports of the v5 runs are kept in the operator's folder and were not readable by the recording card, so no value was checked against them; the receipts are recorded as the comments state them. The board view used for this
record does not show the comment number of the RECEIPT M comment on card t_aece4ee0; it is identified by card and time (2026-11-26 10:22 UTC). The owner-supplied macOS runs have no comment number of their own: the source of run 1 is the card body of t_9a4d728b, and
its file facts come from comment 529 of card t_fa590164; the source of run 2 is the orchestration card t_2fc9111a, and its file facts come from comment 532 of card t_3e40ad12. The owner-supplied Path B macOS run 3 (`PB-M-v2-*`) has no comment number either: its source is card t_aecb1b3e, whose comment `MACOS PATH B RESULT (owner-supplied, verbatim)` was posted by `default`, and the result file is identified by its sha256 (section 9.8).

**Counts.** A failure or error count of 0 in a `Facts:` line is derived from the status `pass` or from "no failure" in the receipt; the receipts state a number only where something failed.

**Statuses.** Check statuses are the gate's own words: `pass`, `fail`, `not_run`, `skip`, `sandbox_relaxed`. Verdicts are PASS, FAIL and INCOMPLETE.
A PASS is evidence for one interpreter x OS x arch row plus the named toolchain, not a support claim.

## 3. Machine-readable receipts

```json
{
  "schema_version": 1,
  "receipts": [
    {
      "id": "P2-L-v1-cp3.14.9-plain",
      "kind": "lifecycle-gate",
      "run": 1,
      "source": {
        "card": "t_2fd1e956",
        "comment": 503,
        "label": "RECEIPT L (run 1)"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "plain",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "FAIL",
      "exit_code": 1,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "fail",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "fail",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-BUNDLE": "BackendUnavailable Cannot import 'setuptools.build_meta'"
      },
      "unit": {
        "tests": 2151,
        "skips": 46,
        "failures": 461,
        "errors": 127
      },
      "bundle": null,
      "notes": [
        "setuptools and wheel not installed; no bundle was built, so no bundle hash exists",
        "step 4, whole suite standalone under -W error: Ran 2151, FAILED (failures=474, errors=129, skipped=30); 292 failures were the install stopped: DeprecationWarning (product defect, recovery t_447242e3 finding 1), 113 were build failures for missing setuptools (host)"
      ]
    },
    {
      "id": "P2-L-v1-cp3.12.3-plain",
      "kind": "lifecycle-gate",
      "run": 1,
      "source": {
        "card": "t_2fd1e956",
        "comment": 503,
        "label": "RECEIPT L (run 1)"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "plain",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "FAIL",
      "exit_code": 1,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "fail",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "fail",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false (pip missing)",
        "LG-BUNDLE": "pip wheel failed, No module named pip"
      },
      "unit": {
        "tests": 2151,
        "skips": 28,
        "failures": 28,
        "errors": 114
      },
      "bundle": null,
      "notes": [
        "no pip (\"No module named pip\"); no bundle was built, so no bundle hash exists"
      ]
    },
    {
      "id": "P2-L-v2-cp3.14.9-plain",
      "kind": "lifecycle-gate",
      "run": 2,
      "source": {
        "card": "t_2fd1e956",
        "comment": 514,
        "label": "RECEIPT L v2"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "plain",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false"
      },
      "unit": {
        "tests": 2293,
        "skips": 131,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "environmental: setuptools >=61 not available"
      ]
    },
    {
      "id": "P2-L-v2-cp3.14.9-overlay",
      "kind": "lifecycle-gate",
      "run": 2,
      "source": {
        "card": "t_2fd1e956",
        "comment": 514,
        "label": "RECEIPT L v2"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-P1FROZEN": "163 files",
        "LG-IMMUTABLE": "repo 337 entries, fixture 21"
      },
      "unit": {
        "tests": 2293,
        "skips": 32,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570",
        "provenance": "40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb"
      },
      "notes": [
        "overlay: venv --system-site-packages + setuptools 79.0.1 (RECORD sha256 1502c7cf2990...; files copied 393; test files absent from the source 123; problems 0); pip 26.2.2 native",
        "overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only",
        "13/13 checks pass"
      ]
    },
    {
      "id": "P2-L-v2-cp3.12.3-plain",
      "kind": "lifecycle-gate",
      "run": 2,
      "source": {
        "card": "t_2fd1e956",
        "comment": 514,
        "label": "RECEIPT L v2"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "plain",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "FAIL",
      "exit_code": 1,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "fail",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false"
      },
      "unit": {
        "tests": 2293,
        "skips": 135,
        "failures": 1,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "LG-UNIT only failed; pip, setuptools and wheel missing (LG-BUNDLE not_run)",
        "failing test: lifecycle.test_hostile_no_network.NoNetworkTest.test_positive_control_the_hook_in_a_new_venv_sees_a_real_socket; cause verified by hand: the distro sitecustomize.py shadows the venv's, so the socket hook never loads (recovery t_8ae3d053)"
      ]
    },
    {
      "id": "P2-L-v2-cp3.12.3-overlay",
      "kind": "lifecycle-gate",
      "run": 2,
      "source": {
        "card": "t_2fd1e956",
        "comment": 514,
        "label": "RECEIPT L v2"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "overlay",
      "pip": "24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "FAIL",
      "exit_code": 1,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "fail",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 2293,
        "skips": 30,
        "failures": 1,
        "errors": 0
      },
      "bundle": {
        "wheel": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "071f670b8dc8028e318994ef4b59572eb353a5ff26cb844bad14bcb79ec9db07",
        "provenance": "37ccde23a7ac54526a6963e6b3eaec53b325c96efe88c7f305cfda3f47eb1875"
      },
      "notes": [
        "overlay: venv --without-pip + pip 24.0 (RECORD sha256 678901740b48...) + setuptools 79.0.1 (files copied 912; test files absent 130; problems 0); pip 24.0 runs",
        "overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only",
        "LG-UNIT only failed (same test as the plain row); every other check passed"
      ]
    },
    {
      "id": "P2-L-v3-cp3.14.9-plain",
      "kind": "lifecycle-gate",
      "run": 3,
      "source": {
        "card": "t_2fd1e956",
        "comment": 518,
        "label": "RECEIPT L v3"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "plain",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false"
      },
      "unit": {
        "tests": 2314,
        "skips": 133,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "environmental: setuptools missing"
      ]
    },
    {
      "id": "P2-L-v3-cp3.14.9-overlay",
      "kind": "lifecycle-gate",
      "run": 3,
      "source": {
        "card": "t_2fd1e956",
        "comment": 518,
        "label": "RECEIPT L v3"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "FAIL",
      "exit_code": 1,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "fail",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-IMMUTABLE": "repo 338 entries, fixture 21"
      },
      "unit": {
        "tests": 2314,
        "skips": 32,
        "failures": 1,
        "errors": 0
      },
      "bundle": {
        "wheel": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570",
        "provenance": "40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb"
      },
      "notes": [
        "overlay: venv --system-site-packages + setuptools 79.0.1 (RECORD sha256 1502c7cf2990...; files copied 393; test files absent from the source 123; problems 0); pip 26.2.2 native",
        "overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only",
        "LG-UNIT only failed: lifecycle.test_hostile_no_network.NoNetworkTest.test_the_full_cycle_fails_when_the_hook_never_loads_in_a_new_venv; reproduced standalone 2 of 2; a test defect (negative control assumed pip logs a loopback probe), recovery t_d3236b92"
      ]
    },
    {
      "id": "P2-L-v3-cp3.12.3-plain",
      "kind": "lifecycle-gate",
      "run": 3,
      "source": {
        "card": "t_2fd1e956",
        "comment": 518,
        "label": "RECEIPT L v3"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "plain",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false"
      },
      "unit": {
        "tests": 2314,
        "skips": 137,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "environmental: pip, setuptools>=61 and wheel missing; distro setuptools 68.1.2 present, no wheel"
      ]
    },
    {
      "id": "P2-L-v3-cp3.12.3-overlay",
      "kind": "lifecycle-gate",
      "run": 3,
      "source": {
        "card": "t_2fd1e956",
        "comment": 518,
        "label": "RECEIPT L v3"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "overlay",
      "pip": "24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 2314,
        "skips": 30,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": null,
        "provenance": null
      },
      "notes": [
        "overlay: venv --without-pip + pip 24.0 (RECORD sha256 678901740b48...) + setuptools 79.0.1 (files copied 912; test files absent 130; problems 0); pip 24.0 runs",
        "overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only",
        "13/13 checks pass",
        "bundle: wheel, pyz and SKILL.md hashes as listed for both overlay rows; the receipt lists ONE SHA256SUMS and ONE PROVENANCE.json hash for both overlay rows, run 2 listed different values for CPython 3.12.3; the receipts do not reconcile this, so no SHA256SUMS or PROVENANCE.json hash is assigned to this row"
      ]
    },
    {
      "id": "P2-L-v4-cp3.14.9-plain",
      "kind": "lifecycle-gate",
      "run": 4,
      "source": {
        "card": "t_2fd1e956",
        "comment": 521,
        "label": "RECEIPT L v4"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "plain",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false"
      },
      "unit": {
        "tests": 2319,
        "skips": 136,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "environmental: setuptools missing"
      ]
    },
    {
      "id": "P2-L-v4-cp3.14.9-overlay",
      "kind": "lifecycle-gate",
      "run": 4,
      "source": {
        "card": "t_2fd1e956",
        "comment": 521,
        "label": "RECEIPT L v4"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 2319,
        "skips": 32,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570",
        "provenance": "40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb"
      },
      "notes": [
        "overlay: venv --system-site-packages + setuptools 79.0.1 (RECORD sha256 1502c7cf2990...; files copied 393; test files absent from the source 123; problems 0); pip 26.2.2 native",
        "overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only",
        "13/13 checks pass"
      ]
    },
    {
      "id": "P2-L-v4-cp3.12.3-plain",
      "kind": "lifecycle-gate",
      "run": 4,
      "source": {
        "card": "t_2fd1e956",
        "comment": 521,
        "label": "RECEIPT L v4"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "plain",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false"
      },
      "unit": {
        "tests": 2319,
        "skips": 140,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "environmental: pip and setuptools/wheel missing"
      ]
    },
    {
      "id": "P2-L-v4-cp3.12.3-overlay",
      "kind": "lifecycle-gate",
      "run": 4,
      "source": {
        "card": "t_2fd1e956",
        "comment": 521,
        "label": "RECEIPT L v4"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "overlay",
      "pip": "24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 2319,
        "skips": 30,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": null,
        "provenance": null
      },
      "notes": [
        "overlay: venv --without-pip + pip 24.0 (RECORD sha256 678901740b48...) + setuptools 79.0.1 (files copied 912; test files absent 130; problems 0); pip 24.0 runs",
        "overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only",
        "13/13 checks pass",
        "bundle: wheel, pyz and SKILL.md hashes as listed for both overlay rows; the receipt lists ONE SHA256SUMS and ONE PROVENANCE.json hash for both overlay rows, run 2 listed different values for CPython 3.12.3; the receipts do not reconcile this, so no SHA256SUMS or PROVENANCE.json hash is assigned to this row"
      ]
    },
    {
      "id": "P2-L-v5-cp3.14.9-plain",
      "kind": "lifecycle-gate",
      "run": 5,
      "source": {
        "card": "t_81731bd7",
        "comment": 602,
        "label": "WV2 HOST-A RECEIPTS v2 FULL TEXT (rerun after t_e256fd6f; supersedes comment 600 for the four gate rows; correction comment 603 gives the pip RECORD sha256)"
      },
      "date_utc": "2026-11-29",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "plain",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false (setuptools >=77 not available; setuptools absent: `Package(s) not found: setuptools`, gate setuptools_version None; pip 26.2.2 native)"
      },
      "unit": {
        "tests": 5204,
        "skips": 217,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below",
        "cd $REPO && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <PY> -B scripts/lifecycle_gate.py --out <out>   (<PY> = /usr/bin/python3.12 or the Hermes tools CPython 3.14.9; repo copy $REPO = fresh tar --exclude=.git --exclude=__pycache__ copy of the tree after t_e256fd6f)",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)",
        "environmental: setuptools is absent on the plain CPython 3.14.9; INCOMPLETE is an environment fact; LG-UNIT no longer fails; no bundle was built, so there are no gate-built bundle hashes",
        "rerun report json sha256 7644c8f79015cca843a95018147ed17d5bbb74e2592e71d621cdfcf3a27c8719; md 48b2cc961d05255fdac27c820ce9c6171e11b13b4f457975d24c7e7248eebd5f",
        "first run (comment 600, before t_e256fd6f): verdict FAIL, exit 1 (environment_ok false: setuptools>=77 not available), LG-ENV pass; LG-BUNDLE..LG-UNINSTALL not_run; LG-UNIT FAIL; LG-P1FROZEN pass; LG-IMMUTABLE pass; tests 5203, skips 217, failures 1, errors 0 (gate tail `FAILED (failures=1, skipped=217)`); the failing item was GzipContainerTest.test_the_bytes_do_not_depend_on_how_zlib_splits_stored_blocks (tests/lifecycle/test_wv2_sdist_writer.py line 154, assertNotEqual(library(len(raw)), library(1000)): both GzipFile(compresslevel=0) outputs identical on zlib 1.3.2 of CPython 3.14.9; found by one diagnostic run `Ran 5191, FAILED (failures=2, skipped=198)`, the second failure (ToolchainLessSkipListTest) being an inferred consequence); report json sha256 fd4c5ed101a33d8d35dcb563cd3c19703d62cbf26a5a577ec7327c58dc18fee5; md 708ae777a2e97919bd2234e0fddf9b308a8fc8e9a7ff6104862c8dea0bc197a4; recovery card t_ef02c6c2 and fix card t_e256fd6f; no product code was edited and the bundle hashes were equal, so the failing item was a test premise"
      ]
    },
    {
      "id": "P2-L-v5-cp3.14.9-overlay",
      "kind": "lifecycle-gate",
      "run": 5,
      "source": {
        "card": "t_81731bd7",
        "comment": 602,
        "label": "WV2 HOST-A RECEIPTS v2 FULL TEXT (rerun after t_e256fd6f; supersedes comment 600 for the four gate rows; correction comment 603 gives the pip RECORD sha256)"
      },
      "date_utc": "2026-11-29",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 5204,
        "skips": 37,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d",
        "sdist": "0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "9ad15d31ee8fbb692e6c69fa509e3a16216027c5da5b4c4e8dcf473fb1ee18ed",
        "provenance": "d356eada7a8c4205a7b233451b6b5ee5dd5615726cbe13074c42431ac1ea412b"
      },
      "notes": [
        "rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below",
        "python3 -B scripts/lifecycle_gate.py --interpreter <overlay>/bin/python --out <out>   (python3 = the Hermes venv CPython 3.14.9 as harness python; overlay-312 = venv --without-pip + pip 24.0 + setuptools 79.0.1; overlay-314 = venv --system-site-packages + setuptools 79.0.1 with the native pip 26.2.2)",
        "overlay source S1: setuptools 79.0.1 and pip 24.0 files copied from the local podman image docker.io/library/python:3.11-slim (id 896edfbcbf0c) with --network none, no registry, no network; RECORD sha256 setuptools 1502c7cf29900fe22505e616345266a0deb0330ad03b9bb8b4d07a82fdb997dc, pip 24.0 678901740b487273359daf46ee2393e744a9e1f68a6fc8846c18cebf3e01cf8a (as corrected in comment 603); overlay rows are evidence for that interpreter and that overlay only; 3.14.9 overlay: `venv --system-site-packages` + setuptools 79.0.1 only, files copied 393, absent 123, problems 0 (from comment 600); pip is the native 26.2.2",
        "13/13 checks pass (overlay: setuptools 79.0.1, native pip 26.2.2)",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)",
        "bundle hashes the gate built itself, compared with the BUILD bundle (card t_601ab6e8): wheel, sdist, pyz and SKILL.md EQUAL; SHA256SUMS and PROVENANCE.json DIFFERENT (values in the bundle block); the contents of PROVENANCE.json were not diffed by the host operator; SHA256SUMS and PROVENANCE.json also differ from the values of the 3.12.3 overlay run",
        "skip reasons as for the 3.12.3 overlay plus 2 \"PurePath.as_uri is deprecated from CPython 3.14\" (from comment 600, first run)",
        "rerun report json sha256 7c7746bd923af2be50b8b2352a4eaedebb7831d28415c6c801b5ecd0fe410b2d; md 610ddba92d107f07b3fa0e50e02a2d11dba8fe87045ea687d9aeea15bc5709c4",
        "first run (comment 600, before t_e256fd6f): verdict FAIL, exit 1; LG-ENV, LG-BUNDLE..LG-UNINSTALL, LG-P1FROZEN, LG-IMMUTABLE pass (12 of 13), LG-UNIT FAIL; tests 5203, skips 37, failures 1 (per gate tail), errors 0; the same GzipContainerTest premise failure as the plain 3.14.9 first run; gate-built wheel, sdist, pyz, SKILL.md equal to BUILD, SHA256SUMS 9ad15d31ee8fbb692e6c69fa509e3a16216027c5da5b4c4e8dcf473fb1ee18ed, PROVENANCE.json d356eada7a8c4205a7b233451b6b5ee5dd5615726cbe13074c42431ac1ea412b (equal to the rerun values); report json sha256 63c1719e2e072f92b0eae73d4bcf8a2a9574d1cb59b8aedfa6d5413f7cb19852; md 178948dd77e1dc9a7b412e74c6c3bb03e919c38ee90bae1ddc18c86bc93ae171"
      ]
    },
    {
      "id": "P2-L-v5-cp3.12.3-plain",
      "kind": "lifecycle-gate",
      "run": 5,
      "source": {
        "card": "t_81731bd7",
        "comment": 602,
        "label": "WV2 HOST-A RECEIPTS v2 FULL TEXT (rerun after t_e256fd6f; supersedes comment 600 for the four gate rows; correction comment 603 gives the pip RECORD sha256)"
      },
      "date_utc": "2026-11-29",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "plain",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false (pip missing: `No module named pip`; setuptools 68.1.2 (gate-reported, system); the gate says pip >=22.3 and setuptools >=77 are not available)"
      },
      "unit": {
        "tests": 5204,
        "skips": 221,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below",
        "cd $REPO && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <PY> -B scripts/lifecycle_gate.py --out <out>   (<PY> = /usr/bin/python3.12 or the Hermes tools CPython 3.14.9; repo copy $REPO = fresh tar --exclude=.git --exclude=__pycache__ copy of the tree after t_e256fd6f)",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)",
        "environmental: pip missing and setuptools 68.1.2 is older than 77; INCOMPLETE is an environment fact (no recovery card for it); no bundle was built, so there are no gate-built bundle hashes",
        "rerun report json sha256 77e1cde1286bcb3f30971ad5aecdb015b6e8b80f93ae7b996666c714491f520a; md 31bd5df3592e08b55dab5c2c180a051bd835f8686218421854d1bc9ec7c33810",
        "first run (comment 600, before t_e256fd6f, tree with the old test): verdict INCOMPLETE, exit 3, tests 5203, skips 221, failures 0, errors 0; LG-ENV pass; LG-BUNDLE..LG-UNINSTALL not_run; LG-UNIT pass; LG-P1FROZEN pass; LG-IMMUTABLE pass; report json sha256 2970023af7bf5e23819c5be22d27c0d92e3a94bc9942c4d1b56bfdc54f908471; md c89191c21bb15d47a5d64412036f87bfff03a63fce51a4c732c874b8db21b589"
      ]
    },
    {
      "id": "P2-L-v5-cp3.12.3-overlay",
      "kind": "lifecycle-gate",
      "run": 5,
      "source": {
        "card": "t_81731bd7",
        "comment": 602,
        "label": "WV2 HOST-A RECEIPTS v2 FULL TEXT (rerun after t_e256fd6f; supersedes comment 600 for the four gate rows; correction comment 603 gives the pip RECORD sha256)"
      },
      "date_utc": "2026-11-29",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "overlay",
      "pip": "24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 5204,
        "skips": 35,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d",
        "sdist": "0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "34d61481e975911bf877d4cc6190a2a46c7e3cf60e2c11e218cfaba8184f370b",
        "provenance": "3fe3a018452dafdbba38e99eb71c7ce99e51c3d670d60653bb1ee2b4a804fab8"
      },
      "notes": [
        "rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below",
        "python3 -B scripts/lifecycle_gate.py --interpreter <overlay>/bin/python --out <out>   (python3 = the Hermes venv CPython 3.14.9 as harness python; overlay-312 = venv --without-pip + pip 24.0 + setuptools 79.0.1; overlay-314 = venv --system-site-packages + setuptools 79.0.1 with the native pip 26.2.2)",
        "overlay source S1: setuptools 79.0.1 and pip 24.0 files copied from the local podman image docker.io/library/python:3.11-slim (id 896edfbcbf0c) with --network none, no registry, no network; RECORD sha256 setuptools 1502c7cf29900fe22505e616345266a0deb0330ad03b9bb8b4d07a82fdb997dc, pip 24.0 678901740b487273359daf46ee2393e744a9e1f68a6fc8846c18cebf3e01cf8a (as corrected in comment 603); overlay rows are evidence for that interpreter and that overlay only; 3.12.3 overlay: `venv --without-pip` + pip 24.0 + setuptools 79.0.1, files copied 912, test files absent 130, problems 0 (from comment 600)",
        "13/13 checks pass (overlay: pip 24.0, setuptools 79.0.1)",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)",
        "bundle hashes the gate built itself, compared with the BUILD bundle (card t_601ab6e8): wheel, sdist, pyz and SKILL.md EQUAL; SHA256SUMS and PROVENANCE.json DIFFERENT (values in the bundle block); the contents of PROVENANCE.json were not diffed by the host operator",
        "skip reasons as stated for the first run in comment 600 (same total of 35 in the rerun): 21 nested in the LG-UNIT run; 8 real read-only mount not provided; 2 permission-bit rerun (\"tests above already ran for real\"); 2 strict production entry only refuses <3.12; 1 old-interpreter message only below 3.12; 1 owner change not possible (patched euid test)",
        "rerun report json sha256 3adf4e2494ccd7afe0c193ad20a733b50dfeed957e0fab35b99dc7a77a3b22e5; md 9e60410190772db4b3f30a48f2b86f3c7a804371c45fe35a26b3e67d967a3ce0",
        "first run (comment 600, before t_e256fd6f): verdict PASS, exit 0, 13/13 pass, tests 5203, skips 35, failures 0, errors 0; same gate-built hashes; report json sha256 5bd1184e019ad38b9af43308efe0be5849066778d4cb317301501f823250b861; md 3ea3c28c741c1eb5ddc16c07177296de904136427624bdc905d3c9a4b422e318"
      ]
    },
    {
      "id": "P2-L-v6-cp3.14.9-plain",
      "kind": "lifecycle-gate",
      "run": 6,
      "source": {
        "card": "t_77166802",
        "comment": null,
        "label": "REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)"
      },
      "date_utc": "2026-12-05",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "plain",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false (setuptools >=77 not available for this interpreter; gate pip_version 26.2.2, setuptools_version None)"
      },
      "unit": {
        "tests": 5495,
        "skips": 217,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "wheel v3 / README bundle (REL-3; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, not the wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d); the six REL-3 hashes are in Section B",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 532 entries",
        "report json sha256 71d9cba2e668514abe4d1a92036ea87da30616bb40517569e351961cf60284ea; md a45332a0b04e4d29e7d0ac08bc4d60c10217af670631351c2fb61ff2ea49548a; host Linux 6.8.0-147-generic x86_64 (Ubuntu 24.04.2 LTS); run 2026-12-05 12:56Z-13:26Z",
        "plain row: `cd <repo copy> && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <PY> -B scripts/lifecycle_gate.py --out <out>`; INCOMPLETE is an environment fact, no bundle was built, so there are no gate-built bundle hashes; LG-UNIT pass with 5495 tests, 217 skipped (the toolchain-less skip list), failures 0, errors 0",
        "environmental: setuptools >=77 not available for this interpreter"
      ]
    },
    {
      "id": "P2-L-v6-cp3.14.9-overlay",
      "kind": "lifecycle-gate",
      "run": 6,
      "source": {
        "card": "t_77166802",
        "comment": null,
        "label": "REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)"
      },
      "date_utc": "2026-12-05",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "pip": "26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 5495,
        "skips": 37,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896",
        "sdist": "b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "75fe33f914ae144a841a8bb17eb99a759f9417561395bfe32ac45e988e7e2228",
        "provenance": "8abe51b074a1e16a950d264ce0a431317bc9f78292321e7d96805dd7e48716b8"
      },
      "notes": [
        "wheel v3 / README bundle (REL-3; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, not the wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d); the six REL-3 hashes are in Section B",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 532 entries",
        "report json sha256 387abc98115d44dafc11dd71244db0c323d841e99806ea3b00a861de54cecae3; md c12d74aac436180519fa11aa1f27d9a374af349655e66f49e47031c7ecba4067; host Linux 6.8.0-147-generic x86_64 (Ubuntu 24.04.2 LTS); run 2026-12-05 12:56Z-13:26Z",
        "13/13 checks pass; LG-UNIT 5495 tests, 37 skipped, failures 0, errors 0",
        "overlay source S1 (local podman image python:3.11-slim 896edfbcbf0c, --network none; setuptools 79.0.1 RECORD 1502c7cf..., pip 24.0 RECORD 67890174...; problems 0): Section C",
        "overlay = Hermes tools CPython 3.14.9 `venv --system-site-packages` + setuptools 79.0.1 with the native pip 26.2.2 (files copied 393, test files absent 123, problems 0); gate: python3 -B scripts/lifecycle_gate.py --out <out> --interpreter <overlay>/bin/python",
        "gate-built vs REL-3 bundle: wheel, sdist, pyz, SKILL.md EQUAL; SHA256SUMS and PROVENANCE.json DIFFERENT (Section D)",
        "skip reasons (37): 21 nested in the LG-UNIT run; 8 real read-only mount not provided; 2 permission bits not bypassed; 2 PurePath.as_uri is deprecated from CPython 3.14 (test_installer_fileuri, tests that exist for older interpreters); 2 strict production entry only refuses below 3.12; 1 old-interpreter message only below 3.12; 1 owner change not possible (patched euid test)"
      ]
    },
    {
      "id": "P2-L-v6-cp3.12.3-plain",
      "kind": "lifecycle-gate",
      "run": 6,
      "source": {
        "card": "t_77166802",
        "comment": null,
        "label": "REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)"
      },
      "date_utc": "2026-12-05",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "plain",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "not_run",
        "LG-FRESH": "not_run",
        "LG-IDEMPOTENT": "not_run",
        "LG-DRYRUN": "not_run",
        "LG-NOCLOBBER": "not_run",
        "LG-UPGRADE": "not_run",
        "LG-INTERRUPT": "not_run",
        "LG-ROLLBACK": "not_run",
        "LG-UNINSTALL": "not_run",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=false (pip >=22.3 not available for this interpreter; setuptools >=77 not available for this interpreter; gate pip_version None, setuptools_version 68.1.2)"
      },
      "unit": {
        "tests": 5495,
        "skips": 221,
        "failures": 0,
        "errors": 0
      },
      "bundle": null,
      "notes": [
        "wheel v3 / README bundle (REL-3; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, not the wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d); the six REL-3 hashes are in Section B",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 532 entries",
        "report json sha256 bc32f3f15d9a628063b82505d4fa0126c8960924c687c97eaa5ac468181de6e7; md 0a2e628413651a61a46cf688802f1c313a41dea892a535729fb3906e021907f9; host Linux 6.8.0-147-generic x86_64 (Ubuntu 24.04.2 LTS); run 2026-12-05 12:56Z-13:26Z",
        "plain row: `cd <repo copy> && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <PY> -B scripts/lifecycle_gate.py --out <out>`; INCOMPLETE is an environment fact, no bundle was built, so there are no gate-built bundle hashes; LG-UNIT pass with 5495 tests, 221 skipped (the toolchain-less skip list), failures 0, errors 0",
        "environmental: pip >=22.3 not available for this interpreter; setuptools >=77 not available for this interpreter"
      ]
    },
    {
      "id": "P2-L-v6-cp3.12.3-overlay",
      "kind": "lifecycle-gate",
      "run": 6,
      "source": {
        "card": "t_77166802",
        "comment": null,
        "label": "REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)"
      },
      "date_utc": "2026-12-05",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.12.3",
      "toolchain": "overlay",
      "pip": "24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {},
      "unit": {
        "tests": 5495,
        "skips": 35,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896",
        "sdist": "b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "c55c9621fd6e6213f0395fd6b9af7023e6eb476ef87fc30917a4d057934f1530",
        "provenance": "8daec53f016b27e2677785d0f872e11d5b38f4a9d76259b30870753c542940cb"
      },
      "notes": [
        "wheel v3 / README bundle (REL-3; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, not the wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d); the six REL-3 hashes are in Section B",
        "LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum)",
        "LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 532 entries",
        "report json sha256 f0af183d40ee5747dbf8d95f305e5c05730d34f37c545c003c3954cc8a5574e0; md 72d80b33e1bcf4877dbdc0bab2781ba3841508190521091697c7d2e771b8688f; host Linux 6.8.0-147-generic x86_64 (Ubuntu 24.04.2 LTS); run 2026-12-05 12:56Z-13:26Z",
        "13/13 checks pass; LG-UNIT 5495 tests, 35 skipped, failures 0, errors 0",
        "overlay source S1 (local podman image python:3.11-slim 896edfbcbf0c, --network none; setuptools 79.0.1 RECORD 1502c7cf..., pip 24.0 RECORD 67890174...; problems 0): Section C",
        "overlay = `/usr/bin/python3.12 -m venv --without-pip` + pip 24.0 + setuptools 79.0.1 (files copied 912, test files absent from the source 130, problems 0); gate: python3 -B scripts/lifecycle_gate.py --out <out> --interpreter <overlay>/bin/python (python3 = Hermes venv CPython 3.14.9 as harness python)",
        "gate-built vs REL-3 bundle: wheel, sdist, pyz, SKILL.md EQUAL; SHA256SUMS and PROVENANCE.json DIFFERENT (Section D)",
        "skip reasons (35): 21 nested in the LG-UNIT run; 8 real read-only mount not provided; 2 permission bits not bypassed (tests above ran for real); 2 strict production entry only refuses below 3.12; 1 old-interpreter message only below 3.12; 1 owner change not possible (patched euid test)"
      ]
    },
    {
      "id": "P2-L-v2-prod-entry-cp3.14.9-overlay",
      "kind": "production-entry",
      "run": 2,
      "source": {
        "card": "t_2fd1e956",
        "comment": 514,
        "label": "RECEIPT L v2 (production installer entry)"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "checks": {
        "host-facts": "recorded",
        "sha256sum-c-SHA256SUMS": "pass",
        "install-dry-run": "pass",
        "install": "pass",
        "status": "pass",
        "repeat-install": "pass",
        "second-brain-version": "pass"
      },
      "check_notes": {
        "sha256sum-c-SHA256SUMS": "sha256sum -c SHA256SUMS OK for all 4 files",
        "install-dry-run": "second-brain-installer.pyz install --wheel --checksums --dry-run --json: rc 0, result dry_run, 10 actions, nothing written",
        "install": "real install into a temporary prefix: rc 0, result installed",
        "status": "status: rc 0, result unchanged",
        "repeat-install": "repeat install: rc 0, result unchanged, actions []",
        "second-brain-version": "second-brain --version printed 0.1.0"
      },
      "notes": [
        "bundle built by the operator with release_bundle.py build under the 3.14.9 overlay interpreter, run with env -i and a temporary HOME, XDG, prefix and bin dir",
        "not repeated on CPython 3.12.3 (NOT RUN outside the gate)"
      ]
    },
    {
      "id": "P2-L-v3-prod-entry-cp3.14.9-overlay",
      "kind": "production-entry",
      "run": 3,
      "source": {
        "card": "t_2fd1e956",
        "comment": 518,
        "label": "RECEIPT L v3 (production installer entry)"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "checks": {
        "host-facts": "recorded",
        "sha256sum-c-SHA256SUMS": "pass",
        "install-dry-run": "pass",
        "install": "pass",
        "status": "pass",
        "repeat-install": "pass",
        "second-brain-version": "pass"
      },
      "check_notes": {
        "sha256sum-c-SHA256SUMS": "sha256sum -c SHA256SUMS OK x4",
        "install-dry-run": "second-brain-installer.pyz install --wheel --checksums --dry-run --json: rc 0, result dry_run, 12 actions",
        "install": "real install into a temporary prefix: rc 0, result installed",
        "status": "status: rc 0, result unchanged",
        "repeat-install": "repeat install: rc 0, result unchanged, actions []",
        "second-brain-version": "second-brain --version printed 0.1.0"
      },
      "notes": [
        "bundle built by the operator with release_bundle.py build under the 3.14.9 overlay interpreter, run with env -i and a temporary HOME, XDG, prefix and bin dir",
        "not repeated on CPython 3.12.3 (NOT RUN outside the gate)"
      ]
    },
    {
      "id": "P2-L-v4-prod-entry-cp3.14.9-overlay",
      "kind": "production-entry",
      "run": 4,
      "source": {
        "card": "t_2fd1e956",
        "comment": 521,
        "label": "RECEIPT L v4 (production installer entry)"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "implementation": "CPython",
      "cpython": "3.14.9",
      "toolchain": "overlay",
      "checks": {
        "host-facts": "recorded",
        "sha256sum-c-SHA256SUMS": "pass",
        "install-dry-run": "pass",
        "install": "pass",
        "status": "pass",
        "repeat-install": "pass",
        "second-brain-version": "pass"
      },
      "check_notes": {
        "sha256sum-c-SHA256SUMS": "sha256sum -c SHA256SUMS OK x4",
        "install-dry-run": "second-brain-installer.pyz install --wheel --checksums --dry-run --json: rc 0, result dry_run, 12 actions",
        "install": "real install into a temporary prefix: rc 0, result installed",
        "status": "status: rc 0, result unchanged",
        "repeat-install": "repeat install: rc 0, result unchanged, actions []",
        "second-brain-version": "second-brain --version printed 0.1.0"
      },
      "notes": [
        "bundle built by the operator with release_bundle.py build under the 3.14.9 overlay interpreter, run with env -i and a temporary HOME, XDG, prefix and bin dir",
        "not repeated on CPython 3.12.3 (NOT RUN outside the gate)"
      ]
    },
    {
      "id": "P2-L-v4-absent-cp3.13",
      "kind": "not-run",
      "run": 4,
      "source": {
        "card": "t_2fd1e956",
        "comment": 521,
        "label": "RECEIPT L v4"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "arch": "x86_64",
      "cpython": "3.13",
      "reason": "python3.13 does not exist on the host (RECEIPT L v4: \"python3.13/3.15 absent\"); no interpreter was installed"
    },
    {
      "id": "P2-L-v4-absent-cp3.15",
      "kind": "not-run",
      "run": 4,
      "source": {
        "card": "t_2fd1e956",
        "comment": 521,
        "label": "RECEIPT L v4"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "Linux",
      "arch": "x86_64",
      "cpython": "3.15",
      "reason": "python3.15 does not exist on the host (RECEIPT L v4: \"python3.13/3.15 absent\"); no interpreter was installed"
    },
    {
      "id": "P2-M-NOTRUN",
      "kind": "not-run",
      "run": 1,
      "source": {
        "card": "t_aece4ee0",
        "comment": null,
        "label": "RECEIPT M: NOT RUN"
      },
      "date_utc": "2026-11-26",
      "operator": "default",
      "os": "macOS",
      "arch": "arm64",
      "cpython": null,
      "reason": "no macOS arm64 execution target is configured for the trusted orchestrator; the terminal backend is local Linux x86_64; no emulation, no P1 macOS result reused, no Linux result used as macOS evidence"
    },
    {
      "id": "P2-M-v1-cp3.13.5-conda-plain",
      "kind": "lifecycle-gate",
      "run": 1,
      "source": {
        "card": "t_9a4d728b",
        "comment": null,
        "label": "owner-supplied macOS arm64 run 1 (card body of t_9a4d728b; file facts from comment 529 of t_fa590164)"
      },
      "date_utc": "2026-11-26",
      "operator": "owner (owner-supplied)",
      "os": "macOS",
      "os_version": "Darwin 25.5.0 (macOS 26.5)",
      "arch": "arm64",
      "implementation": "CPython",
      "cpython": "3.13.5",
      "toolchain": "plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1",
      "pip": "25.1",
      "sqlite": "3.50.2",
      "fts5": true,
      "verdict": "FAIL",
      "exit_code": 1,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "fail",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=true; CPython 3.13.5 conda build, pip 25.1, setuptools 78.1.1, wheel 0.45.1, SQLite 3.50.2 with FTS5",
        "LG-FRESH": "18 golden queries, 16 cited hits",
        "LG-IDEMPOTENT": "122 entries, 0 changes",
        "LG-INTERRUPT": "kills at after_journal, after_current, after_manifest gave previous, previous, new",
        "LG-UNIT": "fail: exit status 1; 2392 tests, 4 failures, 0 errors, 35 skips; 229.66 s",
        "LG-P1FROZEN": "163 files",
        "LG-IMMUTABLE": "repo 347 entries, fixture 21"
      },
      "unit": {
        "tests": 2392,
        "skips": 35,
        "failures": 4,
        "errors": 0
      },
      "bundle": {
        "wheel": "aad660ef15c64f7d2d7e907bd4e71280dbb8b77e32114ee2f6a3b72b29a0c246",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "7f03cc3d0697ab47b4f004b22c234ed2c1e2bcecf134cf36cb08fec223fdc067",
        "provenance": "45c7f9edef49d7500e64f5bb07976c6b94684c532eb146361f7f5bc64560c8af"
      },
      "notes": [
        "OWNER-SUPPLIED run, not reproduced and not observed by any agent; the facts are those of the card body of t_9a4d728b and of comment 529 of t_fa590164, which read the six received files on the host (all six matched SHA256SUMS.received); where that comment is more exact it is used",
        "gate report generated 2026-11-26T20:22:08Z; macOS-26.5-arm64-arm-64bit-Mach-O (Darwin 25.5.0), machine arm64; plain run, no overlay; the interpreter is a conda build of CPython 3.13.5 (not python.org, not Homebrew); wheel 0.45.1; interpreter_option_used false; installer entry production .pyz; support_claim none; gate exit 1; verdict reason: LG-UNIT only",
        "the built wheel is 46019 B (sha256 aad660ef...c246), the Linux builds are 46020 B (e8c35b17...6623); the toolchain differs (setuptools 78.1.1) and a differing wheel hash across toolchains is expected (RELEASE_BLOCKERS.md B9)",
        "LG-UNIT failures 4: the gate report keeps only the last 3000 characters of the unittest output, so only two failing test ids are complete in the files: lifecycle.test_hostile_no_network.NoNetworkTest.test_the_full_cycle_fails_when_the_executor_recorded_no_new_venv and lifecycle.test_hostile_no_network.NoNetworkTest.test_the_full_cycle_passes_when_pip_logs_nothing_in_stage_one_and_the_venv_hooks_are_alive; the header of failure 1 is cut (id UNKNOWN from the files) and failure 4 is not in the files; no failure outside test_hostile_no_network.py is shown",
        "the visible failure message lists two events, venv socket.__new__ (30, 1, 0) twice, where an empty list was expected",
        "diagnosis by sbarchitect from code and a sandbox reproduction; not observed on macOS: a test defect, a Linux AF_INET6 literal (10) in the no-network allow-list while the Darwin value is 30; fixed in the sandbox by t_c9df38cc; the fix is NOT verified on macOS",
        "NOT RUN on that Mac: CPython 3.12 and 3.14 (no other interpreter was found); the received files show no run of shasum -a 256 -c SHA256SUMS"
      ]
    },
    {
      "id": "P2-M-v2-cp3.13.5-conda-plain",
      "kind": "lifecycle-gate",
      "run": 2,
      "source": {
        "card": "t_2fc9111a",
        "comment": null,
        "label": "owner-supplied macOS arm64 run 2 (orchestration card t_2fc9111a; file facts from comment 532 of t_3e40ad12, read by the trusted orchestrator default)"
      },
      "date_utc": "2026-11-28",
      "operator": "owner (owner-supplied)",
      "os": "macOS",
      "os_version": "Darwin 25.5.0 (macOS 26.5)",
      "arch": "arm64",
      "implementation": "CPython",
      "cpython": "3.13.5",
      "toolchain": "plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1",
      "pip": "25.1",
      "sqlite": "3.50.2",
      "fts5": true,
      "verdict": "PASS",
      "exit_code": 0,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "pass",
        "LG-IDEMPOTENT": "pass",
        "LG-DRYRUN": "pass",
        "LG-NOCLOBBER": "pass",
        "LG-UPGRADE": "pass",
        "LG-INTERRUPT": "pass",
        "LG-ROLLBACK": "pass",
        "LG-UNINSTALL": "pass",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "check_notes": {
        "LG-ENV": "pass, environment_ok=true; CPython 3.13.5 conda build, pip 25.1, setuptools 78.1.1, wheel 0.45.1, SQLite 3.50.2 with FTS5",
        "LG-BUNDLE": "bundle built and verified; tampered copy refused; sha256sum -c SHA256SUMS: untouched ok, tampered refused (untouched_exit 0, tampered_exit 1; reproducible_build_checked=true; tampered verify gave 4 findings)",
        "LG-FRESH": "18 golden queries, 16 cited hits; installed 0.1.0 from the bundle; SKILL.md bytes equal the bundle's; installation only - host skill loading is NOT proven",
        "LG-IDEMPOTENT": "repeat install unchanged (exit 0); tree snapshot of 122 entries, 0 changes",
        "LG-DRYRUN": "dry-run install, upgrade, rollback (refused: nothing to roll back to, exit 3) and uninstall each left the tree snapshot equal",
        "LG-NOCLOBBER": "4 unsafe targets refused with exit 3 and the tree unchanged (root_overlaps_user_data, root_not_dedicated, bin_target_foreign, skill_target_foreign)",
        "LG-UPGRADE": "0.1.0 to forged 0.1.1; previous retained, status clean, data searchable, repeat unchanged",
        "LG-INTERRUPT": "kills at after_journal, after_current, after_manifest gave previous, previous, new; claim: process death only, no power-loss claim",
        "LG-ROLLBACK": "0.1.1 back to 0.1.0; user data and sentinels intact; second rollback refused (no_rollback_target)",
        "LG-UNINSTALL": "removed bin link, skill, current, versions, manifest and empty root; user config, state and canary identical; user-modified SKILL.md and a user file preserved and reported",
        "LG-UNIT": "pass: 2429 tests ran (1281 under tests/lifecycle), no failures or errors, 35 skipped (listed in evidence); 223.512 s",
        "LG-P1FROZEN": "163 files",
        "LG-IMMUTABLE": "repo 347 entries, fixture 21"
      },
      "unit": {
        "tests": 2429,
        "skips": 35,
        "failures": 0,
        "errors": 0
      },
      "bundle": {
        "wheel": "aad660ef15c64f7d2d7e907bd4e71280dbb8b77e32114ee2f6a3b72b29a0c246",
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
        "sums": "7f03cc3d0697ab47b4f004b22c234ed2c1e2bcecf134cf36cb08fec223fdc067",
        "provenance": "45c7f9edef49d7500e64f5bb07976c6b94684c532eb146361f7f5bc64560c8af"
      },
      "notes": [
        "OWNER-SUPPLIED run, not reproduced and not observed by any agent; the facts are those of comment 532 of t_3e40ad12, in which the trusted orchestrator default read the owner's received files on the host (read only, no re-run); where that comment is more exact than the card body of t_14ca00e3 it is used, and on a conflict it wins",
        "file check: the owner's SHA256SUMS lists 9 files besides itself and all 9 lines matched (sha256sum -c on the host); the received folder held every file twice under a -2/-3 name, the copies being byte-identical; the card body speaks of 10 of 10 files, the comment of 9 listed lines plus the sums file itself",
        "gate report generated 2026-11-28T08:23:08Z; schema_version 2; macOS-26.5-arm64-arm-64bit-Mach-O (Darwin 25.5.0, macOS build 25F71), machine arm64; plain run, no overlay, no network step; the interpreter is a conda build of CPython 3.13.5 (packaged by Anaconda, Inc.), not python.org and not Homebrew; wheel 0.45.1; run_label cpython-3.13.5-darwin-arm64; interpreter_option_used false; installer entry production .pyz; bundle_given false (the gate built the bundle on that Mac); support_claim none; gate exit 0; verdict_reasons empty",
        "hostile module before the gate: lifecycle.test_hostile_no_network ran 32 tests in 11.964s, OK, exit 0 (the exact command line is not stored; the module name is read from the 32 stored test ids); the three start hashes and the tgz hash equal the expected ones: test_hostile_no_network.py 396c11a1e0d519c52481dbb44d647897bfc0fd1253ff752d597e2b3e0007b777, scripts/lifecycle_gate.py 0881d7f6944225f0aa093b2cb1c2b262ff43551eef6d199b7c9e0e8206eba216, source tree marker efc53c005b9e7ec4320bdea4c4324e7d776a3c2be26b4d4a6affbf7685ac5303, tgz 38e19e75db8640ef32d52b7c9a96b848b03259229eed1a63b7a4707da8cde67d",
        "the bundle hashes equal run 1 in all five full 64-hex strings; they are the hashes of the bundle the gate itself built on that Mac (wheel 46019 B, pyz 229800 B, SKILL.md 5224 B; the sizes of SHA256SUMS and PROVENANCE.json are UNKNOWN), not hashes of a bundle that was supplied",
        "LG-UNIT: 2429 tests ran, 1281 of them under tests/lifecycle, 0 failures, 0 errors, 35 skipped; the skip list equals run 1 id for id and reason for reason (none added, none removed): 1 dropped-capabilities rerun, 2 old-python entry tests, 21 nested in the gate run, 1 old-interpreter message test, 5 real read-only-mount tests (a host operator must provide a mount), and 5 platform-conditional ones (no /proc/self/fd; non-UTF-8 file names rejected by the filesystem x2; names normalised by the filesystem x2); the per-test pass list is not stored; why the Mac ran 2429 tests (run 1: 2392; Linux 3.14.9 overlay run 4: 2319) is UNKNOWN",
        "the four run 1 failures were a test defect (a Linux AF_INET6 literal in the no-network allow-list; diagnosis by sbarchitect from code and a sandbox reproduction); the allow-list was fixed in the sandbox by t_c9df38cc; this run observed LG-UNIT with 0 failures and the hostile module OK on the Mac, but the per-test list is not stored",
        "stderr is empty and both exit files read exit=0; the only warnings in the report are the installer's expected bin_dir_not_on_path and skill_installed_not_proof_of_host_loading",
        "shasum -a 256 -c SHA256SUMS on the Mac: NOT SHOWN in any file (host-facts lists /usr/bin/shasum as the shasum path only); the gate's LG-BUNDLE used sha256sum -c on the bundle it built, and which tool the name sha256sum resolved to on macOS is UNKNOWN",
        "NOT RUN or UNKNOWN in the files: CPython 3.12 and 3.14 (the only interpreter listed is the conda 3.13.5; no python.org or Homebrew interpreter appears in any file; whether the script searched for them is UNKNOWN), the 5 real read-only-mount tests, power loss (process death only), host skill loading, and any support, release or acceptance review"
      ]
    },
    {
      "id": "P1-B-linux-x86_64-cp3.14.9-20261124",
      "kind": "host-handshake",
      "run": 1,
      "source": {
        "card": "t_0ac40bd5",
        "comment": 429,
        "label": "P1 HOST-B v3 receipt B"
      },
      "validated_in": [
        {
          "card": "t_aa5df243",
          "comment": 430
        },
        {
          "card": "t_e2be2fb9",
          "comment": 431
        }
      ],
      "recorded_in": [
        {
          "card": "t_b81caf48",
          "comment": 437
        },
        {
          "card": "t_b81caf48",
          "comment": 458
        }
      ],
      "date_utc": "2026-11-24",
      "operator": "default",
      "os": "Linux",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "sqlite": "3.53.1",
      "hermes_version": "v0.22.5+2.g5c58c55.dirty (2026.9.24)",
      "covers": [
        {
          "os": "Linux",
          "arch": "x86_64",
          "cpython": "3.14.9"
        }
      ],
      "criteria": {
        "B1": "PASS",
        "B2": "PASS",
        "B3": "PASS",
        "B4": "PASS",
        "B5": "PASS",
        "B6": "PASS",
        "B7": "PASS",
        "B8": "PASS",
        "B9": "PASS",
        "B10": "PASS",
        "B11": "PASS",
        "B12": "NOT RUN"
      },
      "skill_sha256": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
      "p1_wheel_sha256": "3d5b472a1a223bb940fbaa35e2a716fc7f73c3f7a4ac1c9a92919f11003dc359",
      "notes": [
        "P1 evidence, not rerun in P2; operator-attested and validated by the same operator (sbarchitect recomputed only the SKILL.md hash)",
        "the CLI used by the handshake was the P1 wheel (sha256 3d5b472a...dc359) installed by pip into a venv on the Hermes-bundled CPython 3.14.9, called by absolute path; it was not installed by the P2 installer and is not the P2 bundle wheel",
        "the SKILL.md sha256 of the handshake equals the SKILL.md sha256 of every P2 bundle recorded in the L receipts",
        "B4 passed with a caveat: the quote equals the excerpt after removing only the 2-space code-block indent of the answer",
        "B12 (error JSON case) NOT RUN: the run returned no error document",
        "the Hermes-bundled CPython 3.14.9 of the handshake is not shown to be the same build as the uv-managed 3.14.9 of the L receipts"
      ]
    },
    {
      "id": "P2-SBX-cp3.11.18-p24b-review",
      "kind": "sandbox",
      "run": 1,
      "source": {
        "card": "t_7f0627dc",
        "comment": null,
        "label": "P2.4b review round 2 (reviewer metadata)"
      },
      "date_utc": "2026-11-26",
      "operator": "sbreviewer",
      "os": "Linux (sandbox container)",
      "arch": null,
      "cpython": "3.11.18",
      "label": "SANDBOX ONLY: CPython 3.11.18, installer checks through the test-only relaxed composition; never a matrix row",
      "verdict": "INCOMPLETE",
      "exit_code": 3,
      "checks": {
        "LG-ENV": "pass",
        "LG-BUNDLE": "pass",
        "LG-FRESH": "sandbox_relaxed",
        "LG-IDEMPOTENT": "sandbox_relaxed",
        "LG-DRYRUN": "sandbox_relaxed",
        "LG-NOCLOBBER": "sandbox_relaxed",
        "LG-UPGRADE": "sandbox_relaxed",
        "LG-INTERRUPT": "sandbox_relaxed",
        "LG-ROLLBACK": "sandbox_relaxed",
        "LG-UNINSTALL": "sandbox_relaxed",
        "LG-UNIT": "pass",
        "LG-P1FROZEN": "pass",
        "LG-IMMUTABLE": "pass"
      },
      "notes": [
        "harness: INCOMPLETE exit 3; LG-UNIT skipped_count 40 with 40 listed; support_claim none",
        "whole suite in a scratch copy under -W error: Ran 2151 OK (skipped=21)"
      ]
    }
  ]
}
```

## 4. Linux x86_64: lifecycle gate receipts (HOST-L)

Card t_2fd1e956, operator `default`, Linux 6.8.0-147-generic x86_64. Four runs of the gate were recorded on the old wheel; each run has up to four rows (two interpreters,
each with the plain host toolchain and with a temporary overlay). Run 6 (card t_77166802, below) is the gate run of the wheel v3 / README bundle and is the latest: it is the one the matrix cites. Run 5 (card t_81731bd7) is the gate run of the wheel v2 bundle and is history, as are runs 1 to 4, labelled `old wheel`
(wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623): they are kept word for word because a later PASS does not erase an earlier FAIL, and the old wheel is never described as the current one. The tree changed between runs (fixes for the findings named below), so verdicts of different runs are not comparable
with each other.

### Run 6: RECEIPT L v6 (wheel v3 / README bundle; comments 668-678 on t_77166802, the latest run)

Card t_77166802 (REL-4 HOST-LINUX), operator `default`, Linux 6.8.0-147-generic x86_64 (Ubuntu 24.04.2 LTS), 2026-12-05 12:56Z-13:26Z. Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. The wheel under test is the wheel v3 / README bundle of the REL-3 card t_21e9bc7e (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896); section 11 has the six hashes, the key-by-key diff and the NOT RUN list. Run 6 is the latest run and is the one the matrix cites; run 5 (below) is the latest run of the wheel v2 and is history, like runs 1 to 4.

- two overlay rows PASS 13/13, two plain rows INCOMPLETE for an environment reason (exit 3), not a FAIL; LG-UNIT 5495 tests, failures 0, errors 0 in all four rows.
- gate-built bundles of the two overlay rows against the REL-3 bundle: wheel, sdist, pyz and SKILL.md EQUAL; `SHA256SUMS` and `PROVENANCE.json` DIFFERENT, and the difference is explained key by key in section 11.4 (only the `build` object).
- not run in this card: macOS for the new wheel (the owner's Mac run comes after the commit, from the owner kit); the gate with `--bundle`; the production-entry row; host skill loading; any support claim.
- statement: `support_claim` none; not published, not signed, not a release.

### P2-L-v6-cp3.14.9-plain

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 6, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.14.9; toolchain plain; pip 26.2.2; sqlite 3.53.1; LG-UNIT 5495 tests, 0 failures, 0 errors, 217 skips; source t_77166802 comment n/a

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 3 (receipt `P2-L-v6-cp3.14.9-plain`).

Row verdict: INCOMPLETE (exit 3); LG-BUNDLE and the eight installer checks are not_run for an environmental reason (see `check_notes`); no bundle was built, so there are no gate-built bundle hashes.

### P2-L-v6-cp3.14.9-overlay

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 6, verdict PASS (exit 0); Linux x86_64; CPython 3.14.9; toolchain overlay; pip 26.2.2; sqlite 3.53.1; LG-UNIT 5495 tests, 0 failures, 0 errors, 37 skips; source t_77166802 comment n/a

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 3 (receipt `P2-L-v6-cp3.14.9-overlay`).

Row verdict: PASS (exit 0); 13/13 checks pass. Gate-built bundle hashes: wheel, sdist, pyz and SKILL.md EQUAL to the REL-3 bundle; `SHA256SUMS` 75fe33f914ae144a841a8bb17eb99a759f9417561395bfe32ac45e988e7e2228 and `PROVENANCE.json` 8abe51b074a1e16a950d264ce0a431317bc9f78292321e7d96805dd7e48716b8 DIFFERENT (section 11.4).

### P2-L-v6-cp3.12.3-plain

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 6, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.12.3; toolchain plain; pip -; sqlite 3.45.1; LG-UNIT 5495 tests, 0 failures, 0 errors, 221 skips; source t_77166802 comment n/a

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 3 (receipt `P2-L-v6-cp3.12.3-plain`).

Row verdict: INCOMPLETE (exit 3); LG-BUNDLE and the eight installer checks are not_run for an environmental reason (see `check_notes`); no bundle was built, so there are no gate-built bundle hashes.

### P2-L-v6-cp3.12.3-overlay

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 6, verdict PASS (exit 0); Linux x86_64; CPython 3.12.3; toolchain overlay; pip 24.0; sqlite 3.45.1; LG-UNIT 5495 tests, 0 failures, 0 errors, 35 skips; source t_77166802 comment n/a

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 3 (receipt `P2-L-v6-cp3.12.3-overlay`).

Row verdict: PASS (exit 0); 13/13 checks pass. Gate-built bundle hashes: wheel, sdist, pyz and SKILL.md EQUAL to the REL-3 bundle; `SHA256SUMS` c55c9621fd6e6213f0395fd6b9af7023e6eb476ef87fc30917a4d057934f1530 and `PROVENANCE.json` 8daec53f016b27e2677785d0f872e11d5b38f4a9d76259b30870753c542940cb DIFFERENT (section 11.4).

### Run 5: RECEIPT L v5 (wheel v2; comments 600 and 602 on t_81731bd7, the latest run of the wheel v2: history)

Card t_81731bd7 (WV2-10 HOST-A), operator `default`, Linux 6.8.0-147-generic x86_64. Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. The wheel under test is the wheel v2 of the bundle built by the BUILD card t_601ab6e8.

Where the wheel came from. The wheel and the sdist of the bundle were built by the sandbox CPython 3.11.18 toolchain (pip 24.0, setuptools 79.0.1, wheel 0.46.3) from a frozen manifest, with `--source-date-epoch 1700000000`; the bundle is private-blocked, not signed and not published. Bundle sha256 as seen on the host (all six equal the BUILD card values): wheel 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d (60329 B), sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 (184353 B), pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b (229800 B), SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (5224 B), SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf (458 B), PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb (2713 B).

As received (comment 600 is the first run; comment 602 is the rerun after the test-only fix t_e256fd6f and supersedes comment 600 for the four gate rows only; comment 603 corrects the pip RECORD sha256 of comment 602):

- date (UTC) 2026-11-29 20:20-20:56Z (rerun; first run 19:03-19:45Z); Linux 6.8.0-147-generic x86_64; all runs from copies under the operator's scratch directory; reports kept in the operator's evidence folders (`evidence/` first run, `evidence-v2/` rerun), which this card cannot read.
- bundle check: `sha256sum -c SHA256SUMS` rc 0 (5 OK); `release_bundle.py verify <bundle> --source-root <repo>` rc 0 on CPython 3.12.3 (`/usr/bin/python3.12`) and on the Hermes tools CPython 3.14.9: "verify: PASS (self-consistency of the six bundle files only; not signed ...; private, not a release)"; `sha256sum --quiet -c docs/lifecycle/P1_BASELINE.sha256` rc 0 on the repo copy; frozen manifest `e5c5577c0ec3c102f29b6472384e0746455609a17e7a7430e1b1185f762974e0` (105 lines, 11394 bytes) `sha256sum -c` rc 0 on the repo copy of the rerun.
- the tree moved between the two runs: exactly three files differ (`docs/lifecycle/RELEASE_ARTIFACT.md`, `tests/lifecycle/test_release_docs.py`, `tests/lifecycle/test_wv2_sdist_writer.py`); the DOCS BEFORE manifest check failed for exactly one file, `docs/lifecycle/RELEASE_ARTIFACT.md`, as expected.
- first run (comment 600): CPython 3.12.3 overlay PASS, CPython 3.12.3 plain INCOMPLETE, CPython 3.14.9 plain FAIL and CPython 3.14.9 overlay FAIL (LG-UNIT: GzipContainerTest premise, zlib 1.3.2); the failure is recorded in the notes of the two 3.14.9 receipts below, with its recovery card t_ef02c6c2 and the fix card t_e256fd6f. The rerun (comment 602) is the recorded verdict of each row; the first run is kept, not hidden.
- rerun unit result in all four rows: LG-UNIT 5204 tests (2334 under tests/lifecycle), failures 0, errors 0, unittest ok. The nested ToolchainLessSkipListTest test is listed as skipped inside the gate's LG-UNIT run; the standalone diagnostic of the first run was not repeated and no failure appears in any of the four rerun reports. The gate reports keep only a 3000-character unit tail, so the per-test pass of that test is inferred from "unittest ok, failures 0" of the whole run.
- toolchains: plain rows use the host's own toolchain (3.12.3: no pip, setuptools 68.1.2; 3.14.9: pip 26.2.2, no setuptools); overlay rows use the S1 setuptools 79.0.1 files (pip 24.0 on 3.12.3), copied from the local podman image `docker.io/library/python:3.11-slim` (id 896edfbcbf0c) with `--network none`, as for the old wheel runs.
- gate-built bundle hashes of the two overlay rows against the BUILD bundle: wheel, sdist, pyz and SKILL.md EQUAL on both; SHA256SUMS and PROVENANCE.json DIFFERENT (3.12.3 overlay SHA256SUMS 34d61481e975..., PROVENANCE.json 3fe3a018452d...; 3.14.9 overlay SHA256SUMS 9ad15d31ee8f..., PROVENANCE.json d356eada7a8c...); the contents of PROVENANCE.json were not diffed, so no reason is given.
- not observed or not run in this card: macOS (when this card ran, on 2026-11-29, the macOS Path B kit for the wheel v2 was staged only: it was verified on Linux and had not been run; the owner-supplied macOS Path B result of 2026-12-05 is run 3, section 9.8); the production installer entry on the wheel v2 (no `P2-L-v5-prod-entry` receipt exists); host skill loading; power loss; any support claim; the scratch directory of the operator was not deleted (recursive delete blocked in the unattended session; pruned after 24 h).
- the install-skill harness runs (`--pyz`) of the same card are recorded in section 10.
- statement: `support_claim` none; not published, not signed, not a release.

### P2-L-v5-cp3.14.9-plain

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 5, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.14.9; toolchain plain; pip 26.2.2; sqlite 3.53.1; LG-UNIT 5204 tests, 0 failures, 0 errors, 217 skips; source t_81731bd7 comment 602

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Row verdict: INCOMPLETE (exit 3); the first run of comment 600 is in the notes of the receipt JSON.

As received (comment 602):

```text
RECEIPT P2-L-v5-cp3.14.9-plain (rerun after t_e256fd6f; replaces the first run, which was FAIL on LG-UNIT)
interpreter: CPython 3.14.9 (Hermes tools python); pip 26.2.2; setuptools: absent (probe in comment 600: `Package(s) not found: setuptools`; gate: setuptools_version None); sqlite 3.53.1; fts5 true
verdict: INCOMPLETE; exit code: 3 (environment_ok false: setuptools >=77 not available). This is an environment fact; LG-UNIT no longer fails.
LG: ENV pass; BUNDLE...UNINSTALL (9) not_run; UNIT pass; P1FROZEN pass; IMMUTABLE pass
units: tests 5204, skips 217, failures 0, errors 0
gate-built bundle hashes: none
report json sha256 7644c8f79015cca843a95018147ed17d5bbb74e2592e71d621cdfcf3a27c8719; md 48b2cc961d05255fdac27c820ce9c6171e11b13b4f457975d24c7e7248eebd5f
```

Notes (as recorded in the JSON):

- rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below
- cd $REPO && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <PY> -B scripts/lifecycle_gate.py --out <out>   (<PY> = /usr/bin/python3.12 or the Hermes tools CPython 3.14.9; repo copy $REPO = fresh tar --exclude=.git --exclude=__pycache__ copy of the tree after t_e256fd6f)
- LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)
- LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)
- environmental: setuptools is absent on the plain CPython 3.14.9; INCOMPLETE is an environment fact; LG-UNIT no longer fails; no bundle was built, so there are no gate-built bundle hashes
- rerun report json sha256 7644c8f79015cca843a95018147ed17d5bbb74e2592e71d621cdfcf3a27c8719; md 48b2cc961d05255fdac27c820ce9c6171e11b13b4f457975d24c7e7248eebd5f
- first run (comment 600, before t_e256fd6f): verdict FAIL, exit 1 (environment_ok false: setuptools>=77 not available), LG-ENV pass; LG-BUNDLE..LG-UNINSTALL not_run; LG-UNIT FAIL; LG-P1FROZEN pass; LG-IMMUTABLE pass; tests 5203, skips 217, failures 1, errors 0 (gate tail `FAILED (failures=1, skipped=217)`); the failing item was GzipContainerTest.test_the_bytes_do_not_depend_on_how_zlib_splits_stored_blocks (tests/lifecycle/test_wv2_sdist_writer.py line 154, assertNotEqual(library(len(raw)), library(1000)): both GzipFile(compresslevel=0) outputs identical on zlib 1.3.2 of CPython 3.14.9; found by one diagnostic run `Ran 5191, FAILED (failures=2, skipped=198)`, the second failure (ToolchainLessSkipListTest) being an inferred consequence); report json sha256 fd4c5ed101a33d8d35dcb563cd3c19703d62cbf26a5a577ec7327c58dc18fee5; md 708ae777a2e97919bd2234e0fddf9b308a8fc8e9a7ff6104862c8dea0bc197a4; recovery card t_ef02c6c2 and fix card t_e256fd6f; no product code was edited and the bundle hashes were equal, so the failing item was a test premise

### P2-L-v5-cp3.14.9-overlay

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 5, verdict PASS (exit 0); Linux x86_64; CPython 3.14.9; toolchain overlay; pip 26.2.2; sqlite 3.53.1; LG-UNIT 5204 tests, 0 failures, 0 errors, 37 skips; source t_81731bd7 comment 602

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Row verdict: PASS (exit 0); the first run of comment 600 is in the notes of the receipt JSON.

As received (comment 602):

```text
RECEIPT P2-L-v5-cp3.14.9-overlay (rerun after t_e256fd6f; replaces the first run, which was FAIL on LG-UNIT)
interpreter: CPython 3.14.9; pip 26.2.2 (native); setuptools 79.0.1 (overlay); sqlite 3.53.1; fts5 true
verdict: PASS; exit code: 0
LG: all 13 pass (ENV, BUNDLE, FRESH, IDEMPOTENT, DRYRUN, NOCLOBBER, UPGRADE, INTERRUPT, ROLLBACK, UNINSTALL, UNIT, P1FROZEN, IMMUTABLE)
units: tests 5204, skips 37, failures 0, errors 0
gate-built bundle hashes vs BUILD: wheel, sdist, pyz, SKILL.md EQUAL (same four hashes as above); SHA256SUMS DIFFERENT: 9ad15d31ee8fbb692e6c69fa509e3a16216027c5da5b4c4e8dcf473fb1ee18ed; PROVENANCE.json DIFFERENT: d356eada7a8c4205a7b233451b6b5ee5dd5615726cbe13074c42431ac1ea412b (also different from the 3.12.3 overlay values)
report json sha256 7c7746bd923af2be50b8b2352a4eaedebb7831d28415c6c801b5ecd0fe410b2d; md 610ddba92d107f07b3fa0e50e02a2d11dba8fe87045ea687d9aeea15bc5709c4
```

Notes (as recorded in the JSON):

- rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below
- python3 -B scripts/lifecycle_gate.py --interpreter <overlay>/bin/python --out <out>   (python3 = the Hermes venv CPython 3.14.9 as harness python; overlay-312 = venv --without-pip + pip 24.0 + setuptools 79.0.1; overlay-314 = venv --system-site-packages + setuptools 79.0.1 with the native pip 26.2.2)
- overlay source S1: setuptools 79.0.1 and pip 24.0 files copied from the local podman image docker.io/library/python:3.11-slim (id 896edfbcbf0c) with --network none, no registry, no network; RECORD sha256 setuptools 1502c7cf29900fe22505e616345266a0deb0330ad03b9bb8b4d07a82fdb997dc, pip 24.0 678901740b487273359daf46ee2393e744a9e1f68a6fc8846c18cebf3e01cf8a (as corrected in comment 603); overlay rows are evidence for that interpreter and that overlay only; 3.14.9 overlay: `venv --system-site-packages` + setuptools 79.0.1 only, files copied 393, absent 123, problems 0 (from comment 600); pip is the native 26.2.2
- 13/13 checks pass (overlay: setuptools 79.0.1, native pip 26.2.2)
- LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)
- LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)
- bundle hashes the gate built itself, compared with the BUILD bundle (card t_601ab6e8): wheel, sdist, pyz and SKILL.md EQUAL; SHA256SUMS and PROVENANCE.json DIFFERENT (values in the bundle block); the contents of PROVENANCE.json were not diffed by the host operator; SHA256SUMS and PROVENANCE.json also differ from the values of the 3.12.3 overlay run
- skip reasons as for the 3.12.3 overlay plus 2 "PurePath.as_uri is deprecated from CPython 3.14" (from comment 600, first run)
- rerun report json sha256 7c7746bd923af2be50b8b2352a4eaedebb7831d28415c6c801b5ecd0fe410b2d; md 610ddba92d107f07b3fa0e50e02a2d11dba8fe87045ea687d9aeea15bc5709c4
- first run (comment 600, before t_e256fd6f): verdict FAIL, exit 1; LG-ENV, LG-BUNDLE..LG-UNINSTALL, LG-P1FROZEN, LG-IMMUTABLE pass (12 of 13), LG-UNIT FAIL; tests 5203, skips 37, failures 1 (per gate tail), errors 0; the same GzipContainerTest premise failure as the plain 3.14.9 first run; gate-built wheel, sdist, pyz, SKILL.md equal to BUILD, SHA256SUMS 9ad15d31ee8fbb692e6c69fa509e3a16216027c5da5b4c4e8dcf473fb1ee18ed, PROVENANCE.json d356eada7a8c4205a7b233451b6b5ee5dd5615726cbe13074c42431ac1ea412b (equal to the rerun values); report json sha256 63c1719e2e072f92b0eae73d4bcf8a2a9574d1cb59b8aedfa6d5413f7cb19852; md 178948dd77e1dc9a7b412e74c6c3bb03e919c38ee90bae1ddc18c86bc93ae171

### P2-L-v5-cp3.12.3-plain

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 5, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.12.3; toolchain plain; pip -; sqlite 3.45.1; LG-UNIT 5204 tests, 0 failures, 0 errors, 221 skips; source t_81731bd7 comment 602

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Row verdict: INCOMPLETE (exit 3); the first run of comment 600 is in the notes of the receipt JSON.

As received (comment 602):

```text
RECEIPT P2-L-v5-cp3.12.3-plain (rerun after t_e256fd6f; replaces the first run in comment 600 for this row)
interpreter: CPython 3.12.3; pip: none; setuptools: 68.1.2; sqlite 3.45.1; fts5 true
verdict: INCOMPLETE; exit code: 3 (environment_ok false: pip >=22.3 and setuptools >=77 not available)
LG: ENV pass; BUNDLE, FRESH, IDEMPOTENT, DRYRUN, NOCLOBBER, UPGRADE, INTERRUPT, ROLLBACK, UNINSTALL not_run; UNIT pass; P1FROZEN pass; IMMUTABLE pass
units: tests 5204, skips 221, failures 0, errors 0
gate-built bundle hashes: none (no bundle built)
report json sha256 77e1cde1286bcb3f30971ad5aecdb015b6e8b80f93ae7b996666c714491f520a; md 31bd5df3592e08b55dab5c2c180a051bd835f8686218421854d1bc9ec7c33810
```

Notes (as recorded in the JSON):

- rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below
- cd $REPO && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <PY> -B scripts/lifecycle_gate.py --out <out>   (<PY> = /usr/bin/python3.12 or the Hermes tools CPython 3.14.9; repo copy $REPO = fresh tar --exclude=.git --exclude=__pycache__ copy of the tree after t_e256fd6f)
- LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)
- LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)
- environmental: pip missing and setuptools 68.1.2 is older than 77; INCOMPLETE is an environment fact (no recovery card for it); no bundle was built, so there are no gate-built bundle hashes
- rerun report json sha256 77e1cde1286bcb3f30971ad5aecdb015b6e8b80f93ae7b996666c714491f520a; md 31bd5df3592e08b55dab5c2c180a051bd835f8686218421854d1bc9ec7c33810
- first run (comment 600, before t_e256fd6f, tree with the old test): verdict INCOMPLETE, exit 3, tests 5203, skips 221, failures 0, errors 0; LG-ENV pass; LG-BUNDLE..LG-UNINSTALL not_run; LG-UNIT pass; LG-P1FROZEN pass; LG-IMMUTABLE pass; report json sha256 2970023af7bf5e23819c5be22d27c0d92e3a94bc9942c4d1b56bfdc54f908471; md c89191c21bb15d47a5d64412036f87bfff03a63fce51a4c732c874b8db21b589

### P2-L-v5-cp3.12.3-overlay

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 5, verdict PASS (exit 0); Linux x86_64; CPython 3.12.3; toolchain overlay; pip 24.0; sqlite 3.45.1; LG-UNIT 5204 tests, 0 failures, 0 errors, 35 skips; source t_81731bd7 comment 602

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Row verdict: PASS (exit 0); the first run of comment 600 is in the notes of the receipt JSON.

As received (comment 602):

```text
RECEIPT P2-L-v5-cp3.12.3-overlay (rerun after t_e256fd6f; replaces the first run for this row)
interpreter: CPython 3.12.3; pip: 24.0 (overlay); setuptools: 79.0.1 (overlay); sqlite 3.45.1; fts5 true
verdict: PASS; exit code: 0
LG: ENV, BUNDLE, FRESH, IDEMPOTENT, DRYRUN, NOCLOBBER, UPGRADE, INTERRUPT, ROLLBACK, UNINSTALL, UNIT, P1FROZEN, IMMUTABLE = all pass (13/13)
units: tests 5204, skips 35, failures 0, errors 0
gate-built bundle hashes vs BUILD: wheel EQUAL (97b29bff...908d); sdist EQUAL (03691772...6b67); pyz EQUAL (e45041fe...3d2b); SKILL.md EQUAL (2cc44c8b...489d); SHA256SUMS DIFFERENT: gate-built 34d61481e975911bf877d4cc6190a2a46c7e3cf60e2c11e218cfaba8184f370b vs BUILD 0d1dc954...52bf; PROVENANCE.json DIFFERENT: gate-built 3fe3a018452dafdbba38e99eb71c7ce99e51c3d670d60653bb1ee2b4a804fab8 vs BUILD 8de929d2...adb (same two values as in run 1; contents of PROVENANCE.json not diffed by me)
report json sha256 3adf4e2494ccd7afe0c193ad20a733b50dfeed957e0fab35b99dc7a77a3b22e5; md 9e60410190772db4b3f30a48f2b86f3c7a804371c45fe35a26b3e67d967a3ce0
```

Notes (as recorded in the JSON):

- rerun after t_e256fd6f (test-only fix of GzipContainerTest); replaces the first run in comment 600 for this row; the first run is kept below
- python3 -B scripts/lifecycle_gate.py --interpreter <overlay>/bin/python --out <out>   (python3 = the Hermes venv CPython 3.14.9 as harness python; overlay-312 = venv --without-pip + pip 24.0 + setuptools 79.0.1; overlay-314 = venv --system-site-packages + setuptools 79.0.1 with the native pip 26.2.2)
- overlay source S1: setuptools 79.0.1 and pip 24.0 files copied from the local podman image docker.io/library/python:3.11-slim (id 896edfbcbf0c) with --network none, no registry, no network; RECORD sha256 setuptools 1502c7cf29900fe22505e616345266a0deb0330ad03b9bb8b4d07a82fdb997dc, pip 24.0 678901740b487273359daf46ee2393e744a9e1f68a6fc8846c18cebf3e01cf8a (as corrected in comment 603); overlay rows are evidence for that interpreter and that overlay only; 3.12.3 overlay: `venv --without-pip` + pip 24.0 + setuptools 79.0.1, files copied 912, test files absent 130, problems 0 (from comment 600)
- 13/13 checks pass (overlay: pip 24.0, setuptools 79.0.1)
- LG-P1FROZEN: 163 P1 files match docs/lifecycle/P1_BASELINE.sha256 (checked in Python and with sha256sum; all four runs)
- LG-IMMUTABLE: unchanged (listing, SHA-256, mode, mtime, size): fixture 21 entries, repository 525 entries (all four runs)
- bundle hashes the gate built itself, compared with the BUILD bundle (card t_601ab6e8): wheel, sdist, pyz and SKILL.md EQUAL; SHA256SUMS and PROVENANCE.json DIFFERENT (values in the bundle block); the contents of PROVENANCE.json were not diffed by the host operator
- skip reasons as stated for the first run in comment 600 (same total of 35 in the rerun): 21 nested in the LG-UNIT run; 8 real read-only mount not provided; 2 permission-bit rerun ("tests above already ran for real"); 2 strict production entry only refuses <3.12; 1 old-interpreter message only below 3.12; 1 owner change not possible (patched euid test)
- rerun report json sha256 3adf4e2494ccd7afe0c193ad20a733b50dfeed957e0fab35b99dc7a77a3b22e5; md 9e60410190772db4b3f30a48f2b86f3c7a804371c45fe35a26b3e67d967a3ce0
- first run (comment 600, before t_e256fd6f): verdict PASS, exit 0, 13/13 pass, tests 5203, skips 35, failures 0, errors 0; same gate-built hashes; report json sha256 5bd1184e019ad38b9af43308efe0be5849066778d4cb317301501f823250b861; md 3ea3c28c741c1eb5ddc16c07177296de904136427624bdc905d3c9a4b422e318

### Run 4: RECEIPT L v4 (comment 521 on t_2fd1e956, the latest run of the old wheel) (old wheel)

As received (numbers and verdicts copied; the host's absolute scratch paths are left out):

- date (UTC) 2026-11-26T17:30Z to ~18:00Z; operator `default`; Linux 6.8.0-147-generic x86_64 (glibc 2.39); `sha256sum` present.
- repository copy: worktree t_a939ec30 (no .git, no `__pycache__`); `P1_BASELINE.sha256` sha256 63a1de43...febc36 (same as v1-v3); `sha256sum --quiet -c` rc 0, empty output (clean). Runbook sha256 f152b742...d052 (same as v3).
- interpreters: CPython 3.14.9 uv-managed; CPython 3.12.3 (Ubuntu system interpreter). "Hermes venv python3 NOT used; python3.13/3.15 absent."
- pip: 3.14.9 pip 26.2.2 native; 3.12.3 none. sqlite: 3.14.9 -> 3.53.1; 3.12.3 -> 3.45.1.
- toolchain: plain: 3.14.9 pip 26.2.2, no setuptools; 3.12.3 no pip/wheel. Overlay (runbook 4a, source S1 = local podman image python:3.11-slim 896edfbcbf0c, `podman run --network none --read-only --pull=never`, rc 0): 3.14.9 overlay = venv --system-site-packages + setuptools 79.0.1 (RECORD sha256 1502c7cf2990...; copied 393; test files absent 123; problems 0), pip 26.2.2. 3.12.3 overlay = venv --without-pip + pip 24.0 (RECORD 678901740b48...) + setuptools 79.0.1 (copied 912; absent 130; problems 0), pip 24.0 runs. "Overlay rows are evidence for that interpreter + overlay only."
- bundle sha256 (gate-built overlay rows and the operator's own `release_bundle.py build --source-date-epoch 1700000000`; "identical to v2/v3"): wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570, PROVENANCE.json 40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb. "No hash deviation. `sha256sum -c SHA256SUMS` OK x4. Plain rows: no bundle." The receipt lists these one SHA256SUMS and one PROVENANCE.json hash for both overlay rows; run 2 listed different values for CPython 3.12.3 (see the notes of the 3.12.3 overlay rows). This document does not reconcile them.
- harness verdict per row, `support_claim` none in all four: 3.14.9 plain INCOMPLETE (exit 3), environmental (setuptools missing); 3.14.9 + overlay PASS (exit 0) 13/13; 3.12.3 plain INCOMPLETE (exit 3), environmental (pip and setuptools/wheel missing); 3.12.3 + overlay PASS (exit 0) 13/13.
- per-check: LG-ENV pass in all rows (plain: environment_ok=false). LG-BUNDLE and the 8 installer checks (FRESH, IDEMPOTENT, DRYRUN, NOCLOBBER, UPGRADE, INTERRUPT, ROLLBACK, UNINSTALL): pass on both overlay rows, not_run on both plain rows. LG-UNIT pass in all four rows (2319 tests, 1171 under tests/lifecycle, no failure/error; skips: 3.14.9 plain 136, 3.14.9 overlay 32, 3.12.3 plain 140, 3.12.3 overlay 30, each listed with reason in the report). LG-P1FROZEN pass, LG-IMMUTABLE pass in all rows.
- "The v3 finding is closed on the host: test_the_full_cycle_fails_when_the_hook_never_loads_in_a_new_venv now passes on 3.14.9 + pip 26.2.2."
- the hostile module alone (`PYTHONPATH=src:tests <py> -B -W error -m unittest lifecycle.test_hostile_no_network -v`): 3.14.9 overlay Ran 13 OK (0 skips); 3.12.3 overlay Ran 13 OK (0 skips); 3.12.3 plain Ran 13 OK (skipped=6, only the pip/setuptools-dependent full-cycle tests).
- step 4, whole suite on 3.14.9 plain, `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -W error -m unittest discover -s tests`: Ran 2307 tests, OK (skipped=117); no DeprecationWarning.
- production installer entry (bundle from the 3.14.9 overlay; `env -i`, temp HOME/XDG/prefix/bin): see `P2-L-v4-prod-entry-cp3.14.9-overlay` below.
- machine-path check: grep for the mktemp prefix over all 8 report files: 0 hits.
- skip list (overlay rows): 5 HostReadOnlyMountTest (no real read-only mount), 2 StrictProductionEntry (refuses only <3.12), 1 old-interpreter pyz message, 2 PurePath.as_uri pre-3.14 comparisons (3.14 row only), 1 DroppedCapabilities, 21 nested gate tests. Plain rows add listed toolchain skips.
- NOT RUN: macOS arm64 (HOST-M); python3.13/3.15 (absent); Hermes venv python (excluded); real read-only mount (5 tests); production entry repeated on 3.12.3 (the 3.12.3 overlay gate covers installer checks); host skill loading; power loss (os._exit(137) only); any support claim; plain rows' bundle and 8 installer checks (environmental).
- deviations: (a) "raw reports NOT attached with kanban_attach (base64 of 8 files of 38-60 KB not workable)"; they are stored in the operator's own evidence folder on the host (4 report pairs, gate stdout/exit, overlay output, bundle build, production-entry output, suite log, hostile outputs), which P2.4c could not read; (b) harness ran under uv 3.14.9 for the overlay rows and 3.14.9 plain, python3.12 for 3.12.3 plain; (c) "no row was re-run".
- cleanup: NOT done. "The unattended session blocks recursive deletes (rm -rf); I did not work around it." Temp directories of runs 3 and 4 and helper scripts remain in the host's scratch area (pruned after 24h). Worktree, Gateway, podman containers and Hermes home untouched.
- statement: "no support claim. Each PASS is evidence for one interpreter x OS x arch row + the named overlay only."

### P2-L-v4-cp3.14.9-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 4, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.14.9; toolchain plain; pip 26.2.2; sqlite 3.53.1; LG-UNIT 2319 tests, 0 failures, 0 errors, 136 skips; source t_2fd1e956 comment 521

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=false |
| LG-BUNDLE | `not_run` |  |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2319, failures 0, errors 0, skips 136.

Bundle: none was built (no hash exists).

- environmental: setuptools missing

### P2-L-v4-cp3.14.9-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 4, verdict PASS (exit 0); Linux x86_64; CPython 3.14.9; toolchain overlay; pip 26.2.2; sqlite 3.53.1; LG-UNIT 2319 tests, 0 failures, 0 errors, 32 skips; source t_2fd1e956 comment 521

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `pass` |  |
| LG-IDEMPOTENT | `pass` |  |
| LG-DRYRUN | `pass` |  |
| LG-NOCLOBBER | `pass` |  |
| LG-UPGRADE | `pass` |  |
| LG-INTERRUPT | `pass` |  |
| LG-ROLLBACK | `pass` |  |
| LG-UNINSTALL | `pass` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2319, failures 0, errors 0, skips 32.

Bundle sha256: wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570, PROVENANCE.json 40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb.

- overlay: venv --system-site-packages + setuptools 79.0.1 (RECORD sha256 1502c7cf2990...; files copied 393; test files absent from the source 123; problems 0); pip 26.2.2 native
- overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only
- 13/13 checks pass

### P2-L-v4-cp3.12.3-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 4, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.12.3; toolchain plain; pip -; sqlite 3.45.1; LG-UNIT 2319 tests, 0 failures, 0 errors, 140 skips; source t_2fd1e956 comment 521

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=false |
| LG-BUNDLE | `not_run` |  |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2319, failures 0, errors 0, skips 140.

Bundle: none was built (no hash exists).

- environmental: pip and setuptools/wheel missing

### P2-L-v4-cp3.12.3-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 4, verdict PASS (exit 0); Linux x86_64; CPython 3.12.3; toolchain overlay; pip 24.0; sqlite 3.45.1; LG-UNIT 2319 tests, 0 failures, 0 errors, 30 skips; source t_2fd1e956 comment 521

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `pass` |  |
| LG-IDEMPOTENT | `pass` |  |
| LG-DRYRUN | `pass` |  |
| LG-NOCLOBBER | `pass` |  |
| LG-UPGRADE | `pass` |  |
| LG-INTERRUPT | `pass` |  |
| LG-ROLLBACK | `pass` |  |
| LG-UNINSTALL | `pass` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2319, failures 0, errors 0, skips 30.

Bundle sha256: wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS not assigned to this row, PROVENANCE.json not assigned to this row.

- overlay: venv --without-pip + pip 24.0 (RECORD sha256 678901740b48...) + setuptools 79.0.1 (files copied 912; test files absent 130; problems 0); pip 24.0 runs
- overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only
- 13/13 checks pass
- bundle: wheel, pyz and SKILL.md hashes as listed for both overlay rows; the receipt lists ONE SHA256SUMS and ONE PROVENANCE.json hash for both overlay rows, run 2 listed different values for CPython 3.12.3; the receipts do not reconcile this, so no SHA256SUMS or PROVENANCE.json hash is assigned to this row

### P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 4; Linux x86_64; CPython 3.14.9; toolchain overlay; host-facts=recorded, sha256sum-c-SHA256SUMS=pass, install-dry-run=pass, install=pass, status=pass, repeat-install=pass, second-brain-version=pass; source t_2fd1e956 comment 521

| Step | Status | As received |
| --- | --- | --- |
| host-facts | `recorded` | host facts as in the run header |
| sha256sum-c-SHA256SUMS | `pass` | sha256sum -c SHA256SUMS OK x4 |
| install-dry-run | `pass` | second-brain-installer.pyz install --wheel --checksums --dry-run --json: rc 0, result dry_run, 12 actions |
| install | `pass` | real install into a temporary prefix: rc 0, result installed |
| status | `pass` | status: rc 0, result unchanged |
| repeat-install | `pass` | repeat install: rc 0, result unchanged, actions [] |
| second-brain-version | `pass` | second-brain --version printed 0.1.0 |

- bundle built by the operator with release_bundle.py build under the 3.14.9 overlay interpreter, run with env -i and a temporary HOME, XDG, prefix and bin dir
- not repeated on CPython 3.12.3 (NOT RUN outside the gate)



### Run 3: RECEIPT L v3 (comment 518 on t_2fd1e956, with the correction of comment 519) (old wheel)

As received:

- date (UTC) 2026-11-26T16:42Z to ~17:05Z; operator `default`; Linux 6.8.0-147-generic x86_64 (glibc 2.39). `P1_BASELINE.sha256` sha256 63a1de43...febc36, `sha256sum --quiet -c` rc 0 (clean). Runbook sha256 f152b742...d052.
- interpreters CPython 3.14.9 uv-managed and CPython 3.12.3 (Ubuntu). pip: 3.14.9 pip 26.2.2 native; 3.12.3 none. sqlite 3.53.1 and 3.45.1, FTS5 on both.
- toolchain: plain: 3.14.9 pip 26.2.2, no setuptools; 3.12.3 no pip, distro setuptools 68.1.2, no wheel. Overlay as in run 4 (same source S1, same RECORD hashes and counts).
- bundle sha256 (overlay rows, gate-built; "identical in both overlay rows and identical to v2"): wheel e8c35b17...6623, pyz e45041fe...3d2b, SKILL.md 2cc44c8b...9489d, SHA256SUMS d96636ac...f570, PROVENANCE.json 40e3065a...13bb (full values in the receipt rows and in run 4). "Hashes equal to v2: no deviation to report." Run 2 had listed a different SHA256SUMS and PROVENANCE.json for CPython 3.12.3; the receipt does not say which row the single value belongs to.
- harness verdict per row: 3.14.9 plain INCOMPLETE (exit 3); 3.14.9 + overlay **FAIL (exit 1)**, LG-UNIT only, 1 test; 3.12.3 plain INCOMPLETE (exit 3); 3.12.3 + overlay **PASS (exit 0)** 13/13. `support_claim` none in all four reports.
- failure (3.14.9 overlay): lifecycle.test_hostile_no_network.NoNetworkTest.test_the_full_cycle_fails_when_the_hook_never_loads_in_a_new_venv: `AssertionError: 'Debian/Ubuntu' not found in "[] is not true : pip's own loopback probe was seen: the stage-1 wrapper hook is alive (this says nothing about the venv hooks)"`. "Reproduced standalone with the overlay python (2 of 2). Negative-control test that depends on pip's loopback probe being logged in stage 1; pip 26.2.2 (3.14.9) apparently does not, pip 24.0 (3.12.3) does (inference). Product installer checks all pass." Recovery card t_d3236b92.
- the run 2 finding on CPython 3.12.3 (distro sitecustomize shadowing the socket hook): "FIXED on the host"; the hostile module alone with the plain 3.12.3 interpreter: 8 tests OK (skipped=3); with the 3.12.3 overlay python: 8 tests OK; with the 3.14.9 overlay python: 8 tests, 7 ok, 1 FAIL (above).
- step 4, whole suite on 3.14.9 plain under `-W error`: Ran 2302 tests OK (skipped=114); no as_uri DeprecationWarning.
- production installer entry: see `P2-L-v3-prod-entry-cp3.14.9-overlay` below.
- machine-path check: 0 hits over all 8 report files.
- NOT RUN: macOS arm64 (HOST-M); python3.13/3.15 (absent); Hermes venv python (excluded); real read-only mount (5 tests); production entry repeated on 3.12.3; host skill loading; power loss; any support claim; plain rows' bundle and 8 installer checks (environmental).
- deviations: (a) raw reports NOT attached; stored in the operator's evidence folder on the host; (b) harness ran under uv 3.14.9 for the overlay rows and 3.14.9 plain, python3.12 for 3.12.3 plain; (c) the hostile module was also run standalone twice for the 3.14.9 diagnosis (the first attempt used a relative venv path and failed to start; both recorded); (d) no gate row was re-run.
- cleanup: the receipt said "cleanup done: yes". Comment 519 CORRECTS it: "'cleanup done: yes' is wrong. The unattended session blocked my recursive delete ... and I did not work around it." The temp directory of run 3 was still in the host's scratch area (pruned after 24h); the raw evidence was already copied to the operator's evidence folder.
- statement: "no support claim. 3.12.3 + overlay PASS is evidence for that row + overlay only. The Linux row set is NOT green: 3.14.9 + overlay FAIL (test defect)."

### P2-L-v3-cp3.14.9-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 3, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.14.9; toolchain plain; pip 26.2.2; sqlite 3.53.1; LG-UNIT 2314 tests, 0 failures, 0 errors, 133 skips; source t_2fd1e956 comment 518

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=false |
| LG-BUNDLE | `not_run` |  |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2314, failures 0, errors 0, skips 133.

Bundle: none was built (no hash exists).

- environmental: setuptools missing

### P2-L-v3-cp3.14.9-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 3, verdict FAIL (exit 1); Linux x86_64; CPython 3.14.9; toolchain overlay; pip 26.2.2; sqlite 3.53.1; LG-UNIT 2314 tests, 1 failures, 0 errors, 32 skips; source t_2fd1e956 comment 518

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `pass` |  |
| LG-IDEMPOTENT | `pass` |  |
| LG-DRYRUN | `pass` |  |
| LG-NOCLOBBER | `pass` |  |
| LG-UPGRADE | `pass` |  |
| LG-INTERRUPT | `pass` |  |
| LG-ROLLBACK | `pass` |  |
| LG-UNINSTALL | `pass` |  |
| LG-UNIT | `fail` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` | repo 338 entries, fixture 21 |

LG-UNIT counts: Ran 2314, failures 1, errors 0, skips 32.

Bundle sha256: wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570, PROVENANCE.json 40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb.

- overlay: venv --system-site-packages + setuptools 79.0.1 (RECORD sha256 1502c7cf2990...; files copied 393; test files absent from the source 123; problems 0); pip 26.2.2 native
- overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only
- LG-UNIT only failed: lifecycle.test_hostile_no_network.NoNetworkTest.test_the_full_cycle_fails_when_the_hook_never_loads_in_a_new_venv; reproduced standalone 2 of 2; a test defect (negative control assumed pip logs a loopback probe), recovery t_d3236b92

### P2-L-v3-cp3.12.3-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 3, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.12.3; toolchain plain; pip -; sqlite 3.45.1; LG-UNIT 2314 tests, 0 failures, 0 errors, 137 skips; source t_2fd1e956 comment 518

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=false |
| LG-BUNDLE | `not_run` |  |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2314, failures 0, errors 0, skips 137.

Bundle: none was built (no hash exists).

- environmental: pip, setuptools>=61 and wheel missing; distro setuptools 68.1.2 present, no wheel

### P2-L-v3-cp3.12.3-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 3, verdict PASS (exit 0); Linux x86_64; CPython 3.12.3; toolchain overlay; pip 24.0; sqlite 3.45.1; LG-UNIT 2314 tests, 0 failures, 0 errors, 30 skips; source t_2fd1e956 comment 518

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `pass` |  |
| LG-IDEMPOTENT | `pass` |  |
| LG-DRYRUN | `pass` |  |
| LG-NOCLOBBER | `pass` |  |
| LG-UPGRADE | `pass` |  |
| LG-INTERRUPT | `pass` |  |
| LG-ROLLBACK | `pass` |  |
| LG-UNINSTALL | `pass` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2314, failures 0, errors 0, skips 30.

Bundle sha256: wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS not assigned to this row, PROVENANCE.json not assigned to this row.

- overlay: venv --without-pip + pip 24.0 (RECORD sha256 678901740b48...) + setuptools 79.0.1 (files copied 912; test files absent 130; problems 0); pip 24.0 runs
- overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only
- 13/13 checks pass
- bundle: wheel, pyz and SKILL.md hashes as listed for both overlay rows; the receipt lists ONE SHA256SUMS and ONE PROVENANCE.json hash for both overlay rows, run 2 listed different values for CPython 3.12.3; the receipts do not reconcile this, so no SHA256SUMS or PROVENANCE.json hash is assigned to this row

### P2-L-v3-prod-entry-cp3.14.9-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 3; Linux x86_64; CPython 3.14.9; toolchain overlay; host-facts=recorded, sha256sum-c-SHA256SUMS=pass, install-dry-run=pass, install=pass, status=pass, repeat-install=pass, second-brain-version=pass; source t_2fd1e956 comment 518

| Step | Status | As received |
| --- | --- | --- |
| host-facts | `recorded` | host facts as in the run header |
| sha256sum-c-SHA256SUMS | `pass` | sha256sum -c SHA256SUMS OK x4 |
| install-dry-run | `pass` | second-brain-installer.pyz install --wheel --checksums --dry-run --json: rc 0, result dry_run, 12 actions |
| install | `pass` | real install into a temporary prefix: rc 0, result installed |
| status | `pass` | status: rc 0, result unchanged |
| repeat-install | `pass` | repeat install: rc 0, result unchanged, actions [] |
| second-brain-version | `pass` | second-brain --version printed 0.1.0 |

- bundle built by the operator with release_bundle.py build under the 3.14.9 overlay interpreter, run with env -i and a temporary HOME, XDG, prefix and bin dir
- not repeated on CPython 3.12.3 (NOT RUN outside the gate)



### Run 2: RECEIPT L v2 (comment 514 on t_2fd1e956) (old wheel)

As received:

- date (UTC) 2026-11-26T15:41Z to ~16:05Z; operator `default`; Linux 6.8.0-147-generic x86_64 (glibc 2.39). `P1_BASELINE.sha256` sha256 63a1de43...febc36 (same as run 1), `sha256sum --quiet -c` rc 0 (clean).
- interpreters: CPython 3.14.9 uv-managed and CPython 3.12.3 (Ubuntu). "`python3` on this shell's PATH is the Hermes venv 3.14.9 (Hermes home, no pip) and was NOT used; python3.13/python3.15 do not exist."
- toolchain: plain rows: 3.14.9 pip 26.2.2, setuptools/wheel absent; 3.12.3 pip/setuptools/wheel absent. Overlay rows as in run 4 (source S1, copied 393 / 912 files, problems 0).
- bundle sha256 (gate-built): 3.14.9 overlay and 3.12.3 overlay wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d; SHA256SUMS 3.14.9 d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570, 3.12.3 071f670b8dc8028e318994ef4b59572eb353a5ff26cb844bad14bcb79ec9db07; PROVENANCE.json 3.14.9 40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb, 3.12.3 37ccde23a7ac54526a6963e6b3eaec53b325c96efe88c7f305cfda3f47eb1875. The operator's own build gave identical wheel/pyz/SKILL.md/SHA256SUMS/PROVENANCE hashes to the 3.14.9 overlay gate run; `sha256sum -c SHA256SUMS` OK for all 4 files.
- harness verdict per row: 3.14.9 plain INCOMPLETE (exit 3), environmental; 3.14.9 + overlay **PASS (exit 0)**, 13/13; 3.12.3 plain **FAIL (exit 1)**, LG-UNIT only (1 failure) plus pip/setuptools missing (LG-BUNDLE not_run); 3.12.3 + overlay **FAIL (exit 1)**, LG-UNIT only (same 1 failure). `support_claim` none in all four reports.
- failure (both 3.12.3 rows): lifecycle.test_hostile_no_network.NoNetworkTest.test_positive_control_the_hook_in_a_new_venv_sees_a_real_socket, "AssertionError: [] is not true : []" (test_hostile_no_network.py:159). "Cause verified by hand: Ubuntu's distro sitecustomize.py shadows the venv's sitecustomize.py that the test drops, so the socket hook never loads in the new venv. Product installer checks are unaffected." Recovery card t_8ae3d053.
- step 4, whole suite on 3.14.9 plain under `-W error`: Ran 2281 tests, OK (skipped=112); no as_uri DeprecationWarning, no failure (run 1 had 603 non-passing).
- production installer entry: see `P2-L-v2-prod-entry-cp3.14.9-overlay` below.
- NOT RUN: macOS arm64 (HOST-M, no runner); python3.13/python3.15 (not present); Hermes venv python (excluded); real read-only mount (5 tests); installer-entry run on 3.12.3 outside the gate; host skill loading (installation only); power loss (os._exit(137) only); support for any platform; toolchain-less plain rows: bundle and all 8 installer checks not_run (environmental).
- deviations: (a) raw reports NOT attached (base64 of 8 files of 38-60 KB not workable); stored in the operator's evidence folder; (b) the harness ran under the uv 3.14.9 interpreter for all rows; (c) the failing test was run alone twice and a throwaway venv check of sitecustomize shadowing was made as diagnosis (temp dir deleted); (d) "the two 3.12.3 reports contain the scratch path of the repo copy inside the LG-UNIT failure traceback (runbook s5: reports carry no machine paths)"; (e) no run was repeated; every run is recorded.
- cleanup: the receipt said "cleanup done: yes after this receipt". Runs 3 and 4 later reported that recursive deletes are blocked in the unattended session; this document does not know whether run 2's directory was removed.
- statement: "no support claim. A PASS above (3.14.9 + overlay) is evidence for ONE interpreter x OS x arch row + the named overlay only. The Linux row set is NOT green: 3.12.3 FAIL."

### P2-L-v2-cp3.14.9-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 2, verdict INCOMPLETE (exit 3); Linux x86_64; CPython 3.14.9; toolchain plain; pip 26.2.2; sqlite 3.53.1; LG-UNIT 2293 tests, 0 failures, 0 errors, 131 skips; source t_2fd1e956 comment 514

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=false |
| LG-BUNDLE | `not_run` |  |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2293, failures 0, errors 0, skips 131.

Bundle: none was built (no hash exists).

- environmental: setuptools >=61 not available

### P2-L-v2-cp3.14.9-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 2, verdict PASS (exit 0); Linux x86_64; CPython 3.14.9; toolchain overlay; pip 26.2.2; sqlite 3.53.1; LG-UNIT 2293 tests, 0 failures, 0 errors, 32 skips; source t_2fd1e956 comment 514

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `pass` |  |
| LG-IDEMPOTENT | `pass` |  |
| LG-DRYRUN | `pass` |  |
| LG-NOCLOBBER | `pass` |  |
| LG-UPGRADE | `pass` |  |
| LG-INTERRUPT | `pass` |  |
| LG-ROLLBACK | `pass` |  |
| LG-UNINSTALL | `pass` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` | 163 files |
| LG-IMMUTABLE | `pass` | repo 337 entries, fixture 21 |

LG-UNIT counts: Ran 2293, failures 0, errors 0, skips 32.

Bundle sha256: wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS d96636aca45289d16a32f5cff6517d9c05bd4dbb3b9b1e674a6018c41ce6f570, PROVENANCE.json 40e3065aa203e1d55228f15a9a4606683dda992b0f503cd09ce4e7ccd46213bb.

- overlay: venv --system-site-packages + setuptools 79.0.1 (RECORD sha256 1502c7cf2990...; files copied 393; test files absent from the source 123; problems 0); pip 26.2.2 native
- overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only
- 13/13 checks pass

### P2-L-v2-cp3.12.3-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 2, verdict FAIL (exit 1); Linux x86_64; CPython 3.12.3; toolchain plain; pip -; sqlite 3.45.1; LG-UNIT 2293 tests, 1 failures, 0 errors, 135 skips; source t_2fd1e956 comment 514

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=false |
| LG-BUNDLE | `not_run` |  |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `fail` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2293, failures 1, errors 0, skips 135.

Bundle: none was built (no hash exists).

- LG-UNIT only failed; pip, setuptools and wheel missing (LG-BUNDLE not_run)
- failing test: lifecycle.test_hostile_no_network.NoNetworkTest.test_positive_control_the_hook_in_a_new_venv_sees_a_real_socket; cause verified by hand: the distro sitecustomize.py shadows the venv's, so the socket hook never loads (recovery t_8ae3d053)

### P2-L-v2-cp3.12.3-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 2, verdict FAIL (exit 1); Linux x86_64; CPython 3.12.3; toolchain overlay; pip 24.0; sqlite 3.45.1; LG-UNIT 2293 tests, 1 failures, 0 errors, 30 skips; source t_2fd1e956 comment 514

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `pass` |  |
| LG-IDEMPOTENT | `pass` |  |
| LG-DRYRUN | `pass` |  |
| LG-NOCLOBBER | `pass` |  |
| LG-UPGRADE | `pass` |  |
| LG-INTERRUPT | `pass` |  |
| LG-ROLLBACK | `pass` |  |
| LG-UNINSTALL | `pass` |  |
| LG-UNIT | `fail` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2293, failures 1, errors 0, skips 30.

Bundle sha256: wheel e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS 071f670b8dc8028e318994ef4b59572eb353a5ff26cb844bad14bcb79ec9db07, PROVENANCE.json 37ccde23a7ac54526a6963e6b3eaec53b325c96efe88c7f305cfda3f47eb1875.

- overlay: venv --without-pip + pip 24.0 (RECORD sha256 678901740b48...) + setuptools 79.0.1 (files copied 912; test files absent 130; problems 0); pip 24.0 runs
- overlay source S1: local podman image docker.io/library/python:3.11-slim 896edfbcbf0c, copied with podman run --network none --read-only --pull=never; overlay rows are evidence for that interpreter and that overlay only
- LG-UNIT only failed (same test as the plain row); every other check passed

### P2-L-v2-prod-entry-cp3.14.9-overlay (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 2; Linux x86_64; CPython 3.14.9; toolchain overlay; host-facts=recorded, sha256sum-c-SHA256SUMS=pass, install-dry-run=pass, install=pass, status=pass, repeat-install=pass, second-brain-version=pass; source t_2fd1e956 comment 514

| Step | Status | As received |
| --- | --- | --- |
| host-facts | `recorded` | host facts as in the run header |
| sha256sum-c-SHA256SUMS | `pass` | sha256sum -c SHA256SUMS OK for all 4 files |
| install-dry-run | `pass` | second-brain-installer.pyz install --wheel --checksums --dry-run --json: rc 0, result dry_run, 10 actions, nothing written |
| install | `pass` | real install into a temporary prefix: rc 0, result installed |
| status | `pass` | status: rc 0, result unchanged |
| repeat-install | `pass` | repeat install: rc 0, result unchanged, actions [] |
| second-brain-version | `pass` | second-brain --version printed 0.1.0 |

- bundle built by the operator with release_bundle.py build under the 3.14.9 overlay interpreter, run with env -i and a temporary HOME, XDG, prefix and bin dir
- not repeated on CPython 3.12.3 (NOT RUN outside the gate)



### Run 1: RECEIPT L (comment 503 on t_2fd1e956, the first run, kept unchanged) (old wheel)

As received:

- date (UTC) 2026-11-26T10:10:53Z (runs finished ~10:30Z); operator `default`; Linux 6.8.0-147-generic x86_64 (glibc 2.39); `sha256sum` present.
- repository copy: worktree t_a939ec30 (no .git, no `__pycache__`); `P1_BASELINE.sha256` sha256 63a1de438d3a9ba1cde4eef5cdd1967a8d886c219d80c183de95b82deffebc36; `sha256sum --quiet -c` rc 0 (clean).
- interpreters run: CPython 3.14.9 (uv-managed) and CPython 3.12.3 (system interpreter, also `python3`). pip: 3.14.9 pip 26.2.2 (setuptools, wheel NOT installed); 3.12.3 none ("No module named pip"). sqlite: 3.14.9 -> 3.53.1; 3.12.3 -> 3.45.1; FTS5 available on both.
- bundle sha256: "NOT RUN for both (no bundle built, LG-BUNDLE failed), so no wheel/pyz/SKILL.md/SHA256SUMS/PROVENANCE hashes exist".
- harness verdict: cpython-3.14.9 FAIL (exit 1); cpython-3.12.3 FAIL (exit 1); `support_claim` none in both.
- per-check status (identical pattern on both): LG-ENV pass (3.12.3: pass but environment_ok=false, pip missing); LG-BUNDLE FAIL (3.14.9: BackendUnavailable Cannot import 'setuptools.build_meta'; 3.12.3: pip wheel failed, No module named pip); LG-FRESH, LG-IDEMPOTENT, LG-DRYRUN, LG-NOCLOBBER, LG-UPGRADE, LG-INTERRUPT, LG-ROLLBACK, LG-UNINSTALL not_run (no bundle); LG-UNIT FAIL (3.14.9: Ran 2151, failures=461 errors=127 skipped=46 inside the harness; 3.12.3: Ran 2151, failures=28 errors=114 skipped=28); LG-P1FROZEN pass (163 files); LG-IMMUTABLE pass (repo 330 entries, fixture 21).
- step 4, whole suite on 3.14.9 under `-W error`, standalone: Ran 2151, FAILED (failures=474, errors=129, skipped=30). "292 failures = 'the install stopped: DeprecationWarning' (product defect, see recovery); 113 = build fails for missing setuptools (host)."
- recovery t_447242e3 (sbarchitect): finding 1, a product defect in the installer (PurePosixPath.as_uri is deprecated on 3.14, a DeprecationWarning under -W error); finding 2, the host lacks setuptools and pip and the harness classified that as FAIL.
- NOT RUN: the production installer entry (no pyz because no bundle); every installer lifecycle check on both rows; bundle hashes; macOS arm64 (HOST-M); python3.13/3.15 (do not exist); the Hermes venv python (skipped); real read-only mount; host skill loading; power loss; any support claim.
- deviations: (a) raw reports NOT attached with kanban_attach (base64 of 4 files of 15-26 KB was impractical); stored in the operator's evidence folder on the host; (b) the gate was run from the copy with PYTHONPATH=src as in the runbook; (c) "A scratch-free suite run left tmp dirs? not checked beyond my own mktemp dir."
- cleanup: "cleanup done: yes" (the operator's work directory and helper scripts removed).
- statement: "no support claim. A PASS above is evidence for ONE interpreter x OS x arch row only - there is no PASS."

### P2-L-v1-cp3.14.9-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 1, verdict FAIL (exit 1); Linux x86_64; CPython 3.14.9; toolchain plain; pip 26.2.2; sqlite 3.53.1; LG-UNIT 2151 tests, 461 failures, 127 errors, 46 skips; source t_2fd1e956 comment 503

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `fail` | BackendUnavailable Cannot import 'setuptools.build_meta' |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `fail` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2151, failures 461, errors 127, skips 46.

Bundle: none was built (no hash exists).

- setuptools and wheel not installed; no bundle was built, so no bundle hash exists
- step 4, whole suite standalone under -W error: Ran 2151, FAILED (failures=474, errors=129, skipped=30); 292 failures were the install stopped: DeprecationWarning (product defect, recovery t_447242e3 finding 1), 113 were build failures for missing setuptools (host)

### P2-L-v1-cp3.12.3-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 1, verdict FAIL (exit 1); Linux x86_64; CPython 3.12.3; toolchain plain; pip -; sqlite 3.45.1; LG-UNIT 2151 tests, 28 failures, 114 errors, 28 skips; source t_2fd1e956 comment 503

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=false (pip missing) |
| LG-BUNDLE | `fail` | pip wheel failed, No module named pip |
| LG-FRESH | `not_run` |  |
| LG-IDEMPOTENT | `not_run` |  |
| LG-DRYRUN | `not_run` |  |
| LG-NOCLOBBER | `not_run` |  |
| LG-UPGRADE | `not_run` |  |
| LG-INTERRUPT | `not_run` |  |
| LG-ROLLBACK | `not_run` |  |
| LG-UNINSTALL | `not_run` |  |
| LG-UNIT | `fail` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

LG-UNIT counts: Ran 2151, failures 28, errors 114, skips 28.

Bundle: none was built (no hash exists).

- no pip ("No module named pip"); no bundle was built, so no bundle hash exists


### Interpreters absent on the host

RECEIPT L v4 states "python3.13/3.15 absent". No interpreter was installed. The matrix rows for CPython 3.13 and 3.15 on Linux are NOT RUN.

### P2-L-v4-absent-cp3.13

Facts: NOT RUN; Linux x86_64; CPython 3.13; source t_2fd1e956 comment 521

Status: NOT RUN. Reason: python3.13 does not exist on the host (RECEIPT L v4: "python3.13/3.15 absent"); no interpreter was installed.

### P2-L-v4-absent-cp3.15

Facts: NOT RUN; Linux x86_64; CPython 3.15; source t_2fd1e956 comment 521

Status: NOT RUN. Reason: python3.15 does not exist on the host (RECEIPT L v4: "python3.13/3.15 absent"); no interpreter was installed.


## 5. macOS arm64 (HOST-M)

Card t_aece4ee0, operator `default`. The card decided from facts whether a macOS arm64 runner exists. The comment is `RECEIPT M: NOT RUN` and the completion
summary is "macOS arm64 lifecycle evidence: NOT RUN (no runner)", with `macos_arm64`, `cpython_3_12_macos` and `cpython_3_13_macos` all "NOT RUN".
As received: "no macOS arm64 execution target is configured for the trusted orchestrator. The terminal backend is local Linux x86_64 (srv974134, kernel
6.8.0-147). Hermes v0.22.5 has no `node` or remote-runner command. I found no configured macOS node, remote runner or CI target. I did not emulate macOS,
did not reuse P1 owner-supplied macOS receipts, and did not use Linux results as macOS evidence." The card did not read the HOST-L card; its note on CPython 3.12 and
3.13 on Linux is "not read from HOST-L card; see the Linux receipt".

That receipt stays as it is: it records a different, earlier fact (no runner was configured at 2026-11-26 10:22 UTC). Later the owner supplied two runs of the
lifecycle gate on a Mac; they are recorded below as run 1 (verdict FAIL) and, later, run 2 (verdict PASS). Owner-supplied runs of the P1 quality gate on a Mac exist in the P1 exit handoff (card t_b81caf48, for example
comment 458); they concern the P1 test suite, were not reproduced by any agent, are not lifecycle evidence, and no row of the matrix uses them.

### P2-M-NOTRUN

Facts: NOT RUN; macOS arm64; CPython -; source t_aece4ee0 comment n/a

Status: NOT RUN. Reason: no macOS arm64 execution target is configured for the trusted orchestrator; the terminal backend is local Linux x86_64; no emulation, no P1 macOS result reused, no Linux result used as macOS evidence.

This receipt keeps describing CPython 3.12 on macOS arm64, which no run has touched; the matrix row `macos-arm64-cp3.12` still cites it.

### macOS arm64 run 1 (owner-supplied) (old wheel)

Source: card t_9a4d728b (the recovery card; its body carries the owner's facts) and comment 529 of card t_fa590164 (MAC-FIX T), a read-only host triage that read the six
received files and found all six equal to `SHA256SUMS.received`. Where that comment is more exact than the card body (the interpreter build, the test ids and messages) it is used.
**This is an owner-supplied run. It was not reproduced and not observed by any agent; no agent ran anything on macOS, and the raw files could not be read from the sandbox that wrote this
section.** Operator: the owner. Support claim: none.

As received:

- The gate report was generated 2026-11-26T20:22:08Z on Darwin 25.5.0 arm64 (macOS 26.5). A plain run, no overlay. Gate exit 1, verdict FAIL, `support_claim` none; the only verdict reason is LG-UNIT.
- Interpreter: a conda build of CPython 3.13.5 (not python.org, not Homebrew), pip 25.1, setuptools 78.1.1, wheel 0.45.1, SQLite 3.50.2 with FTS5.
- Twelve checks are `pass` in the gate's own words: LG-ENV, LG-BUNDLE, LG-FRESH, LG-IDEMPOTENT, LG-DRYRUN, LG-NOCLOBBER, LG-UPGRADE, LG-INTERRUPT, LG-ROLLBACK, LG-UNINSTALL, LG-P1FROZEN, LG-IMMUTABLE. LG-UNIT is `fail`.
- LG-UNIT: 2392 tests, 4 failures, 0 errors, 35 skips. The report keeps only the last 3000 characters of the unittest output, so only two failing ids are complete in the files (both in `NoNetworkTest`,
  both with the message that two events `venv socket.__new__ (30, 1, 0)` were recorded where an empty list was expected). Failure 1 has its header cut (its id is UNKNOWN from the files; its message is the same pattern) and
  failure 4 is not in the files. No failure outside `test_hostile_no_network.py` is shown, but that is what the files show, not a proof for failures 1 and 4.
- stderr is empty and stdout holds only the verdict lines. The `bin_dir_not_on_path` and `skill_installed_not_proof_of_host_loading` entries of the report are the installer's expected install warnings.
- The wheel built on that Mac is 46019 B with sha256 `aad660ef...c246`; the Linux builds are 46020 B with sha256 `e8c35b17...6623`. The toolchain differs (setuptools 78.1.1), and a different wheel hash from a different toolchain is expected (see B9 in RELEASE_BLOCKERS.md).
- Skips: 35, against 32 on the Linux 3.14.9 overlay row of run 4 (according to MAC-FIX T). Five skips occur on the Mac and not there, and each carries a platform reason (non-UTF-8 file names, NFC name normalisation, no `/proc/self/fd`).
  Behaviour behind those five was therefore not run on macOS: the descriptor-leak count of the filesystem source root, and the non-UTF-8 and NFC-collision name paths of the scanner. Why the Mac ran 73 more tests than the Linux rows is UNKNOWN.
- Not run on that Mac: CPython 3.12 and CPython 3.14 (no other interpreter was found there), and `shasum -a 256 -c SHA256SUMS`, which the received files do not show anyone running.
- UNKNOWN (not in the files): the id of failure 1 and all of failure 4, the raw socket-events log lines, the stack that created the socket, and whether the owner's tree equals the sandbox tree.

Diagnosis, labelled: **diagnosis by sbarchitect from code and a sandbox reproduction; not observed on macOS.** The four failures are a test defect: the no-network test allow-list held the Linux value of `AF_INET6` (10) as a literal,
and the value on Darwin is 30, so pip's IPv6 loopback probe, an `AF_INET6` stream socket (Darwin `socket.__new__ (30, 1, 0)`), was counted as a network event. Nothing was connected, resolved or sent. The allow-list now takes the platform's own
`AF_INET6` and `SOCK_STREAM` (card t_c9df38cc, reviewed and approved in the sandbox on CPython 3.11.18).

Status of the row after run 1: **FAIL and unresolved.** The fix was applied and checked only in the Linux sandbox (CPython 3.11.18); it was NOT re-run on macOS when run 1 was recorded, and the row `macos-arm64-cp3.13` stayed FAIL until a new owner-supplied run
of the gate returned a report with verdict PASS and LG-UNIT without failures; run 2, recorded next, is that later run. Twelve checks recorded `pass` inside a FAIL run do not make a TESTED-PASS cell (the matrix rule of SUPPORT_MATRIX.md section 2), and no support is claimed. Run 1 and its receipt stay recorded as they were received: verdict FAIL, not merged with run 2 and not overwritten.

### P2-M-v1-cp3.13.5-conda-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 1, verdict FAIL (exit 1); macOS arm64; CPython 3.13.5; toolchain plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1; pip 25.1; sqlite 3.50.2; LG-UNIT 2392 tests, 4 failures, 0 errors, 35 skips; source t_9a4d728b comment n/a

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=true; CPython 3.13.5 conda build, pip 25.1, setuptools 78.1.1, wheel 0.45.1, SQLite 3.50.2 with FTS5 |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `pass` | 18 golden queries, 16 cited hits |
| LG-IDEMPOTENT | `pass` | 122 entries, 0 changes |
| LG-DRYRUN | `pass` |  |
| LG-NOCLOBBER | `pass` |  |
| LG-UPGRADE | `pass` |  |
| LG-INTERRUPT | `pass` | kills at after_journal, after_current, after_manifest gave previous, previous, new |
| LG-ROLLBACK | `pass` |  |
| LG-UNINSTALL | `pass` |  |
| LG-UNIT | `fail` | fail: exit status 1; 2392 tests, 4 failures, 0 errors, 35 skips; 229.66 s |
| LG-P1FROZEN | `pass` | 163 files |
| LG-IMMUTABLE | `pass` | repo 347 entries, fixture 21 |

LG-UNIT counts: Ran 2392, failures 4, errors 0, skips 35.

Bundle sha256 (as reported by the owner run): wheel aad660ef15c64f7d2d7e907bd4e71280dbb8b77e32114ee2f6a3b72b29a0c246, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS 7f03cc3d0697ab47b4f004b22c234ed2c1e2bcecf134cf36cb08fec223fdc067, PROVENANCE.json 45c7f9edef49d7500e64f5bb07976c6b94684c532eb146361f7f5bc64560c8af.

- OWNER-SUPPLIED run, not reproduced and not observed by any agent; the facts are those of the card body of t_9a4d728b and of comment 529 of t_fa590164, which read the six received files on the host (all six matched SHA256SUMS.received); where that comment is more exact it is used
- gate report generated 2026-11-26T20:22:08Z; macOS-26.5-arm64-arm-64bit-Mach-O (Darwin 25.5.0), machine arm64; plain run, no overlay; the interpreter is a conda build of CPython 3.13.5 (not python.org, not Homebrew); wheel 0.45.1; interpreter_option_used false; installer entry production .pyz; support_claim none; gate exit 1; verdict reason: LG-UNIT only
- the built wheel is 46019 B (sha256 aad660ef...c246), the Linux builds are 46020 B (e8c35b17...6623); the toolchain differs (setuptools 78.1.1) and a differing wheel hash across toolchains is expected (RELEASE_BLOCKERS.md B9)
- LG-UNIT failures 4: the gate report keeps only the last 3000 characters of the unittest output, so only two failing test ids are complete in the files: lifecycle.test_hostile_no_network.NoNetworkTest.test_the_full_cycle_fails_when_the_executor_recorded_no_new_venv and lifecycle.test_hostile_no_network.NoNetworkTest.test_the_full_cycle_passes_when_pip_logs_nothing_in_stage_one_and_the_venv_hooks_are_alive; the header of failure 1 is cut (id UNKNOWN from the files) and failure 4 is not in the files; no failure outside test_hostile_no_network.py is shown
- the visible failure message lists two events, venv socket.__new__ (30, 1, 0) twice, where an empty list was expected
- diagnosis by sbarchitect from code and a sandbox reproduction; not observed on macOS: a test defect, a Linux AF_INET6 literal (10) in the no-network allow-list while the Darwin value is 30; fixed in the sandbox by t_c9df38cc; the fix is NOT verified on macOS
- NOT RUN on that Mac: CPython 3.12 and 3.14 (no other interpreter was found); the received files show no run of shasum -a 256 -c SHA256SUMS

### macOS arm64 run 2 (owner-supplied) (old wheel)

Source: card t_2fc9111a (the orchestration card of the second owner run) and comment 532 of card t_3e40ad12 (MAC RUN 2 T), a read-only host read in which the trusted orchestrator `default` read the owner's received files and posted the facts as a comment. Where that comment is more exact than the card body of t_14ca00e3 it is used, and on a conflict the comment wins (two small conflicts are listed under "As received").
**This is an owner-supplied run. It was not reproduced and not observed by any agent; no agent ran anything on macOS, and the raw files could not be read from the sandbox that wrote this section.** Operator: the owner. Support claim: none.

Result, stated exactly: **TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none.** The run is the later one of the two owner-supplied macOS runs; run 1 above keeps its verdict FAIL.

As received:

- The gate report was generated 2026-11-28T08:23:08Z on Darwin 25.5.0 arm64 (macOS 26.5, build 25F71). A plain run: no overlay and no network step. Gate exit 0, verdict PASS, `support_claim` none, `verdict_reasons` empty, schema_version 2.
- Interpreter: the one interpreter listed is a conda build of CPython 3.13.5 (packaged by Anaconda, Inc.; not python.org, not Homebrew), pip 25.1, setuptools 78.1.1, wheel 0.45.1, SQLite 3.50.2 with FTS5. It is the same Mac and the same interpreter as run 1, and the strings of the receipt key (OS, architecture, CPython, toolchain) are the same.
- All thirteen checks are `pass` in the gate's own words: LG-ENV, LG-BUNDLE, LG-FRESH, LG-IDEMPOTENT, LG-DRYRUN, LG-NOCLOBBER, LG-UPGRADE, LG-INTERRUPT, LG-ROLLBACK, LG-UNINSTALL, LG-UNIT, LG-P1FROZEN, LG-IMMUTABLE.
- LG-UNIT: 2429 tests (1281 under tests/lifecycle), 0 failures, 0 errors, 35 skips. The skip list equals the run 1 list id for id and reason for reason. Why the Mac ran 2429 tests (run 1: 2392; the Linux 3.14.9 overlay row of run 4: 2319) is UNKNOWN.
- The hostile module `lifecycle.test_hostile_no_network` was run alone before the gate: 32 tests, OK, exit 0, in 11.964s. Its three start hashes and the tgz hash equal the expected ones. The four run 1 failures were a test defect (a Linux `AF_INET6` literal in the no-network allow-list; diagnosis by sbarchitect from code and a sandbox reproduction; not observed on macOS), fixed in the sandbox by card t_c9df38cc; this run shows LG-UNIT with 0 failures and the module OK on the Mac, but the per-test pass list is not stored.
- The wheel built on that Mac is 46019 B with sha256 `aad660ef...c246`; all five bundle hashes equal run 1 in the full 64-hex strings. They are the hashes of the bundle the gate built on that Mac (`bundle_given` false), not of a bundle that was supplied.
- Files: the owner's SHA256SUMS lists 9 files besides itself and all 9 lines matched on the host (the card body speaks of 10 of 10 files; the comment says 9 listed lines plus the sums file itself, and it wins). The received folder held every file twice under a `-2` or `-3` name; the copies are byte-identical. stderr is empty, both exit files read `exit=0`, and the only warnings in the report are the installer's expected `bin_dir_not_on_path` and `skill_installed_not_proof_of_host_loading`.
- Second small conflict: the card body says no python.org or Homebrew 3.12, 3.13 or 3.14 "was found or run"; the comment says none appears in any file and that whether the script searched for them is UNKNOWN. The comment wins.
- `shasum -a 256 -c SHA256SUMS` on the Mac: NOT SHOWN in any file. `/usr/bin/shasum` is named in the host facts as a path only. The gate's LG-BUNDLE used `sha256sum -c` on the bundle it had built, and which tool that name resolved to on macOS is UNKNOWN.
- UNKNOWN (not in the files): the per-test pass list, the exact command line of the hostile-module run, the sizes of SHA256SUMS and PROVENANCE.json, whether the owner's tree equals the host tree beyond the three start hashes, and the cause of the test-count difference.

What this does NOT prove:

1. One conda interpreter on one macOS version: no python.org or Homebrew CPython, no CPython 3.12 or 3.14, and no other macOS release was run.
2. Power loss. The interrupted-upgrade evidence is process death only (`os._exit(137)`); nothing here tests power loss.
3. The 5 real read-only-mount tests were skipped on that Mac (a host operator must provide a real read-only mount). The two other macOS skip groups, no `/proc/self/fd` (the descriptor-leak count) and non-UTF-8 and NFC-colliding file names (two tests each), mean the macOS-filesystem branch of those behaviours is untested.
4. Host skill loading. It stays NOT RUN for macOS: installation and skill loading are separate facts, and an installed `SKILL.md` is not proof that a host loads it.
5. Signing, provenance review, license and public release: still blocked (B1-B14 in RELEASE_BLOCKERS.md). This is not a support claim, and not P1 or P2 acceptance.

Status of the row: `macos-arm64-cp3.13` has run verdict PASS and seven TESTED-PASS lifecycle cells, by the matrix rule of SUPPORT_MATRIX.md section 2 (the receipt of the row's latest run records `pass` and the run verdict is PASS). Run 1 (FAIL) is the row's history. The row `macos-arm64-cp3.12` stays NOT RUN (P2-M-NOTRUN), and `host_skill_loading` stays NOT RUN for both macOS rows.

### P2-M-v2-cp3.13.5-conda-plain (old wheel)

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of the first lifecycle runs is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 2, verdict PASS (exit 0); macOS arm64; CPython 3.13.5; toolchain plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1; pip 25.1; sqlite 3.50.2; LG-UNIT 2429 tests, 0 failures, 0 errors, 35 skips; source t_2fc9111a comment n/a

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` | pass, environment_ok=true; CPython 3.13.5 conda build, pip 25.1, setuptools 78.1.1, wheel 0.45.1, SQLite 3.50.2 with FTS5 |
| LG-BUNDLE | `pass` | bundle built and verified; tampered copy refused; sha256sum -c SHA256SUMS: untouched ok, tampered refused (untouched_exit 0, tampered_exit 1; reproducible_build_checked=true; tampered verify gave 4 findings) |
| LG-FRESH | `pass` | 18 golden queries, 16 cited hits; installed 0.1.0 from the bundle; SKILL.md bytes equal the bundle's; installation only - host skill loading is NOT proven |
| LG-IDEMPOTENT | `pass` | repeat install unchanged (exit 0); tree snapshot of 122 entries, 0 changes |
| LG-DRYRUN | `pass` | dry-run install, upgrade, rollback (refused: nothing to roll back to, exit 3) and uninstall each left the tree snapshot equal |
| LG-NOCLOBBER | `pass` | 4 unsafe targets refused with exit 3 and the tree unchanged (root_overlaps_user_data, root_not_dedicated, bin_target_foreign, skill_target_foreign) |
| LG-UPGRADE | `pass` | 0.1.0 to forged 0.1.1; previous retained, status clean, data searchable, repeat unchanged |
| LG-INTERRUPT | `pass` | kills at after_journal, after_current, after_manifest gave previous, previous, new; claim: process death only, no power-loss claim |
| LG-ROLLBACK | `pass` | 0.1.1 back to 0.1.0; user data and sentinels intact; second rollback refused (no_rollback_target) |
| LG-UNINSTALL | `pass` | removed bin link, skill, current, versions, manifest and empty root; user config, state and canary identical; user-modified SKILL.md and a user file preserved and reported |
| LG-UNIT | `pass` | pass: 2429 tests ran (1281 under tests/lifecycle), no failures or errors, 35 skipped (listed in evidence); 223.512 s |
| LG-P1FROZEN | `pass` | 163 files |
| LG-IMMUTABLE | `pass` | repo 347 entries, fixture 21 |

LG-UNIT counts: Ran 2429, failures 0, errors 0, skips 35.

Bundle sha256 (as recorded in the run 2 gate report; equal to run 1 in all five values): wheel aad660ef15c64f7d2d7e907bd4e71280dbb8b77e32114ee2f6a3b72b29a0c246, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, SHA256SUMS 7f03cc3d0697ab47b4f004b22c234ed2c1e2bcecf134cf36cb08fec223fdc067, PROVENANCE.json 45c7f9edef49d7500e64f5bb07976c6b94684c532eb146361f7f5bc64560c8af.

- OWNER-SUPPLIED run, not reproduced and not observed by any agent; the facts are those of comment 532 of t_3e40ad12, in which the trusted orchestrator default read the owner's received files on the host (read only, no re-run); where that comment is more exact than the card body of t_14ca00e3 it is used, and on a conflict it wins
- file check: the owner's SHA256SUMS lists 9 files besides itself and all 9 lines matched (sha256sum -c on the host); the received folder held every file twice under a -2/-3 name, the copies being byte-identical; the card body speaks of 10 of 10 files, the comment of 9 listed lines plus the sums file itself
- gate report generated 2026-11-28T08:23:08Z; schema_version 2; macOS-26.5-arm64-arm-64bit-Mach-O (Darwin 25.5.0, macOS build 25F71), machine arm64; plain run, no overlay, no network step; the interpreter is a conda build of CPython 3.13.5 (packaged by Anaconda, Inc.), not python.org and not Homebrew; wheel 0.45.1; run_label cpython-3.13.5-darwin-arm64; interpreter_option_used false; installer entry production .pyz; bundle_given false (the gate built the bundle on that Mac); support_claim none; gate exit 0; verdict_reasons empty
- hostile module before the gate: lifecycle.test_hostile_no_network ran 32 tests in 11.964s, OK, exit 0 (the exact command line is not stored; the module name is read from the 32 stored test ids); the three start hashes and the tgz hash equal the expected ones: test_hostile_no_network.py 396c11a1e0d519c52481dbb44d647897bfc0fd1253ff752d597e2b3e0007b777, scripts/lifecycle_gate.py 0881d7f6944225f0aa093b2cb1c2b262ff43551eef6d199b7c9e0e8206eba216, source tree marker efc53c005b9e7ec4320bdea4c4324e7d776a3c2be26b4d4a6affbf7685ac5303, tgz 38e19e75db8640ef32d52b7c9a96b848b03259229eed1a63b7a4707da8cde67d
- the bundle hashes equal run 1 in all five full 64-hex strings; they are the hashes of the bundle the gate itself built on that Mac (wheel 46019 B, pyz 229800 B, SKILL.md 5224 B; the sizes of SHA256SUMS and PROVENANCE.json are UNKNOWN), not hashes of a bundle that was supplied
- LG-UNIT: 2429 tests ran, 1281 of them under tests/lifecycle, 0 failures, 0 errors, 35 skipped; the skip list equals run 1 id for id and reason for reason (none added, none removed): 1 dropped-capabilities rerun, 2 old-python entry tests, 21 nested in the gate run, 1 old-interpreter message test, 5 real read-only-mount tests (a host operator must provide a mount), and 5 platform-conditional ones (no /proc/self/fd; non-UTF-8 file names rejected by the filesystem x2; names normalised by the filesystem x2); the per-test pass list is not stored; why the Mac ran 2429 tests (run 1: 2392; Linux 3.14.9 overlay run 4: 2319) is UNKNOWN
- the four run 1 failures were a test defect (a Linux AF_INET6 literal in the no-network allow-list; diagnosis by sbarchitect from code and a sandbox reproduction); the allow-list was fixed in the sandbox by t_c9df38cc; this run observed LG-UNIT with 0 failures and the hostile module OK on the Mac, but the per-test list is not stored
- stderr is empty and both exit files read exit=0; the only warnings in the report are the installer's expected bin_dir_not_on_path and skill_installed_not_proof_of_host_loading
- shasum -a 256 -c SHA256SUMS on the Mac: NOT SHOWN in any file (host-facts lists /usr/bin/shasum as the shasum path only); the gate's LG-BUNDLE used sha256sum -c on the bundle it built, and which tool the name sha256sum resolved to on macOS is UNKNOWN
- NOT RUN or UNKNOWN in the files: CPython 3.12 and 3.14 (the only interpreter listed is the conda 3.13.5; no python.org or Homebrew interpreter appears in any file; whether the script searched for them is UNKNOWN), the 5 real read-only-mount tests, power loss (process death only), host skill loading, and any support, release or acceptance review


## 6. Host skill loading: P1 receipt B (not rerun in P2)

The only evidence about whether a host loads the skill is the P1 handshake. It is recorded here as a P1 receipt; P2 did not rerun it. Sources: the receipt
is comment 429 on card t_0ac40bd5; it was validated by `default` in comment 430 on card t_aa5df243 (with a pointer comment 431 on card t_e2be2fb9, the retired
HOST-B card); the P1 exit handoff on card t_b81caf48 repeats it (comments 437 and 458). The earlier run 6 of the same card failed B7 and B9 and was superseded.

### P1-B-linux-x86_64-cp3.14.9-20261124

Facts: B1-B11 PASS, B12 NOT RUN; Hermes v0.22.5+2.g5c58c55.dirty (2026.9.24); CPython 3.14.9; SQLite 3.53.1; Linux x86_64; source t_0ac40bd5 comment 429

| Criterion | Status |
| --- | --- |
| B1 | `PASS` |
| B2 | `PASS` |
| B3 | `PASS` |
| B4 | `PASS` |
| B5 | `PASS` |
| B6 | `PASS` |
| B7 | `PASS` |
| B8 | `PASS` |
| B9 | `PASS` |
| B10 | `PASS` |
| B11 | `PASS` |
| B12 | `NOT RUN` |

Date 2026-11-24, operator `default`; SKILL.md sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d; P1 wheel sha256 3d5b472a1a223bb940fbaa35e2a716fc7f73c3f7a4ac1c9a92919f11003dc359. Sources: t_0ac40bd5 comment 429; validated in t_aa5df243 comment 430, t_e2be2fb9 comment 431.

- P1 evidence, not rerun in P2; operator-attested and validated by the same operator (sbarchitect recomputed only the SKILL.md hash)
- the CLI used by the handshake was the P1 wheel (sha256 3d5b472a...dc359) installed by pip into a venv on the Hermes-bundled CPython 3.14.9, called by absolute path; it was not installed by the P2 installer and is not the P2 bundle wheel
- the SKILL.md sha256 of the handshake equals the SKILL.md sha256 of every P2 bundle recorded in the L receipts
- B4 passed with a caveat: the quote equals the excerpt after removing only the 2-space code-block indent of the answer
- B12 (error JSON case) NOT RUN: the run returned no error document
- the Hermes-bundled CPython 3.14.9 of the handshake is not shown to be the same build as the uv-managed 3.14.9 of the L receipts


As received from the validation (comment 430): B1 "only SKILL.md (5224 B), repo==installed sha 2cc44c8b...9489d; `hermes skills list` shows second-brain"; B2 `skill_view`, no -s preload; B3 terminal tool_use, resolve_citation ['ok'],
the note holds the nonce, the answer names sqlite-fts5; B4 "PASS (caveat)": quote equals the excerpt "char for char incl. blank line, after removing only the 2-space code-block indent in the answer"; B7 "sha256 == 3d5b472a...dc359; cmp byte-identical to
receipt A wheel"; B8 "not on PATH; absolute path `<root>/hostbin/second-brain` used"; B9 hand control search identical to the model's tool_result; B10 Gateway before/after identical; B11 root absent; B12 NOT RUN, "no error returned; not claimed as passed".
Disclosed deviations: two earlier failed install attempts discarded; three disposable idle-exit gateways stopped; a credentials file copied into the disposable root and deleted with it.

## 7. Sandbox evidence (CPython 3.11.18 only)

These rows are sandbox only. The sandbox interpreter is older than the package's `Requires-Python >=3.12`; the installer checks ran through a test-only relaxed composition
(`sandbox_relaxed`), which can never make a verdict PASS. A sandbox row is never a matrix row and no matrix row may cite it. Everything here is CPython 3.11.18 sandbox evidence.

### P2-SBX-cp3.11.18-p24b-review

Facts: sandbox only; verdict INCOMPLETE (exit 3); CPython 3.11.18; source t_7f0627dc comment n/a

SANDBOX ONLY: CPython 3.11.18, installer checks through the test-only relaxed composition; never a matrix row

| Check | Status | As received |
| --- | --- | --- |
| LG-ENV | `pass` |  |
| LG-BUNDLE | `pass` |  |
| LG-FRESH | `sandbox_relaxed` |  |
| LG-IDEMPOTENT | `sandbox_relaxed` |  |
| LG-DRYRUN | `sandbox_relaxed` |  |
| LG-NOCLOBBER | `sandbox_relaxed` |  |
| LG-UPGRADE | `sandbox_relaxed` |  |
| LG-INTERRUPT | `sandbox_relaxed` |  |
| LG-ROLLBACK | `sandbox_relaxed` |  |
| LG-UNINSTALL | `sandbox_relaxed` |  |
| LG-UNIT | `pass` |  |
| LG-P1FROZEN | `pass` |  |
| LG-IMMUTABLE | `pass` |  |

- harness: INCOMPLETE exit 3; LG-UNIT skipped_count 40 with 40 listed; support_claim none
- whole suite in a scratch copy under -W error: Ran 2151 OK (skipped=21)


## 8. NOT RUN

Everything below has no receipt that ran it. Sources are the NOT RUN lines of the receipts above.

- **macOS arm64 on CPython 3.12** (P2-M-NOTRUN): no runner was configured and no run touched that interpreter. **CPython 3.14 on macOS arm64**, and any python.org or Homebrew CPython (3.12, 3.13, 3.14), appear in no file the owner supplied: run 1 and run 2 each list the one conda CPython 3.13.5 only, and whether the script searched for the others is UNKNOWN. The two owner-supplied macOS runs are run 1 (P2-M-v1-cp3.13.5-conda-plain, verdict FAIL, kept as history) and the later run 2 (P2-M-v2-cp3.13.5-conda-plain, verdict PASS): TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none (section 5).
- **`shasum -a 256 -c SHA256SUMS` on macOS**: the files received from the owner for the lifecycle-gate runs (run 1 and run 2, the old wheel) show no run of it. It ran once, in the owner-supplied Path B run 3 on the wheel v2 bundle (section 9.8: exit 0, 5 files OK, `/usr/bin/shasum` 6.02, one Mac); on any other macOS host it is not exercised.
- **Path A (the installer) on macOS for the wheel v2**: NOT RUN. The only macOS result for the wheel v2 is the owner-supplied Path B run 3 (section 9.8): pip with the conda build of CPython 3.13.5 on one Mac.
- **The macOS-filesystem branch of three skip groups** (run 1 and run 2 skipped the same 35 tests): no `/proc/self/fd` (the descriptor-leak count of the filesystem source root), file names that are not valid UTF-8, and names that normalise to the same NFC name. The platform reasons are recorded in the skip list; the behaviours were not run on macOS.
- **CPython 3.13 and CPython 3.15 on Linux**: the interpreters do not exist on the host (P2-L-v4-absent-cp3.13, P2-L-v4-absent-cp3.15).
- **The plain rows**: the bundle and the eight installer checks are `not_run` on CPython 3.14.9 plain and CPython 3.12.3 plain (environmental: no build toolchain; no pip on 3.12.3).
- **A real read-only mount**: five `HostReadOnlyMountTest` cases skipped in the listed overlay skips and in both macOS runs.
- **The production installer entry repeated on CPython 3.12.3** outside the gate.
- **Host skill loading** in P2: no run loaded a skill into Hermes; only the P1 receipt exists, for Linux x86_64 and CPython 3.14.9 as recorded. On macOS it stays NOT RUN: the run 2 install check says "installation only - host skill loading is NOT proven".
- **Power loss**: process death only (`os._exit(137)`).
- **NFS locking**, the behaviour of the system-wide pip configuration on a host, and a second real release (the gate upgrades to a forged 0.1.1 wheel; an upgrade with `--checksums` between two real releases was never run).
- **Text-mode installer output on a host**: the host runs used `--json`.
- **The Hermes venv python** of the host (excluded by the operator) and **any support claim**.
- **Signing, provenance review, license choice, dependency review, independent rebuild**: open blockers in RELEASE_BLOCKERS.md.

## 9. Machine-readable Path B receipts

This section records the host receipts of the Path B install runs (pip, pipx and uv): run 1 as received from card t_8d621bdd (comment 551; the old wheel, kept as history) run 2 as received from card t_ade3d1c2 (comment 604; the wheel v2, history) and run 3 as supplied by the owner (the wheel v2 on macOS arm64; owner-supplied, not reproduced by any agent; card t_aecb1b3e; section 9.8), and run 4 as received from card t_77166802 (REL-4, comments 668-678; the wheel v3 / README bundle, the current run; section 9.10), each with its run header. The rows of section 9 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) are checked against the block below by `tests/lifecycle/path_b_check.py`. It is separate from section 3 on purpose: the receipts of section 3 are lifecycle-gate runs with their own schema, and a Path B receipt is not one.

### 9.1 How these receipts were recorded

- Label for every receipt below: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent. Nothing was observed by the recording card or by any agent other than the operator.
- Run 3 (section 9.8) is the one exception to that label: it is OWNER-SUPPLIED, not reproduced by any agent. Its run header and its receipts carry the key `origin` with the value `owner-supplied`, and the checker requires that key for every run on macOS (no agent can run anything on a Mac). The run header also names the result file it was read from (name, size and sha256).
- Facts, verdicts and observed values are copied from the receipt comment `PB RECEIPTS L v1 FULL TEXT` on card t_8d621bdd. Only the shape was converted. Each receipt carries `run`, `os`, `os_version`, `arch` and `wheel` copied from its run header, and the run header adds `operator` and `source`. The shared fields `script` and `network_enforcement_detail` stay in the run header.
- Absolute host paths are replaced by the placeholders `<uv-python-dir>` and `<hermes-tools-dir>`: the first stands for the directory of the uv-managed CPython builds, the second for the Hermes tools directory. As for the other receipts of this document, host paths are not recorded, so `bundle_dir_host` is left out. No other word of a fact was changed.
- Run 1 (old wheel): the wheel was built by the sandbox CPython 3.11.18 toolchain (card t_b7f4d805) and has sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623. The sandbox never installed it and is never a receipt. It is the old wheel: it is history and no longer the current wheel (see 9.5 for the wheel v2, history too, and 9.10 for the current wheel v3).
- Run 4 (wheel v3 / README bundle): transcribed by REL-5 (card t_866dca52) by script from the joined REL-4 text (section 11.1); its header names `phase2.sh` and the network facts. pipx itself was installed from PyPI into a scratch venv for that run (network used, tool provenance NOT reviewed).
- The operator ran everything in one scratch directory; `$S`, `$WHEEL`, `$BUNDLE` and `$SKILL_DIR` in the commands are its placeholders. The receipts were validated by the checker, not by a second run.
- No receipt says anything about host skill loading or about a model following the skill; `skill_manual_copy` is a file copy only.

### 9.2 Run header and receipts (machine-readable)

```json
{
  "schema_version": 1,
  "runs": [
    {
      "run": 1,
      "date_utc": "2026-11-28T20:52:28Z",
      "operator": "default (trusted orchestrator profile); host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
      },
      "script": {
        "name": "pb2_host_l.sh",
        "sha256": "6ff5ed9d030b48258b17823174f03373c680fc7786228bdc3fe4cb7a4deaa444"
      },
      "host": {
        "os": "Linux",
        "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
        "arch": "x86_64"
      },
      "network_enforcement": "not enforced",
      "network_enforcement_detail": "unshare -rn and unshare -n both failed (Operation not permitted); flags --no-index/--offline only",
      "source": {
        "card": "t_8d621bdd",
        "comment": 551
      }
    },
    {
      "run": 2,
      "date_utc": "2026-11-29",
      "operator": "default (trusted orchestrator profile); host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "script": {
        "name": "run.sh",
        "sha256": null
      },
      "host": {
        "os": "Linux",
        "os_version": "6.8.0-147-generic",
        "arch": "x86_64"
      },
      "network_enforcement": "not enforced",
      "network_enforcement_detail": "`unshare -n true` failed with \"unshare: unshare failed: Operation not permitted\" (same as PB-L-v1); only the `--no-index` / `--offline` flags kept the tools local",
      "source": {
        "card": "t_ade3d1c2",
        "comment": 604
      }
    },
    {
      "run": 3,
      "date_utc": "2026-12-05T09:13:17Z",
      "origin": "owner-supplied",
      "operator": "the owner (owner-supplied); not reproduced by any agent; no agent ran anything on macOS. The result file was read on the VPS and posted verbatim by `default` (trusted orchestrator profile) as the card comment `MACOS PATH B RESULT (owner-supplied, verbatim)`",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "script": {
        "name": "run_pathb_macos.sh",
        "sha256": "71cd31a01ad61bb7ad574a891059c631aa89881d8f7d509ef0957a564c26f63f"
      },
      "harness_script": {
        "name": "skill_command_check.py",
        "sha256": "07a4de1213f311a879dc6c9eeeeac2e95fe6465d369a5da256b7cd5954f432dd"
      },
      "result_file": {
        "name": "pathb-result-20261205T091317Z.txt",
        "bytes": 13285,
        "sha256": "832dae030e48568fe0fec7be3a51ad86910f87ea68e92882855a556d3846c718"
      },
      "host": {
        "os": "macOS",
        "os_version": "macOS 26.5 build 25F71 (Darwin 25.5.0)",
        "arch": "arm64"
      },
      "network_enforcement": "not enforced",
      "network_enforcement_detail": "the kit enforces no network isolation and the result file records no network step; only `--no-index` (with `--no-deps`) kept pip local",
      "checked_by_default": "as reported by `default` on the VPS: the script sha256, the harness sha256 and the wheel sha256 equal the staged kit files, KIT_SHA256SUMS verifies on the VPS copy of the kit, and the result file holds 16 `pass` and 2 `not_run` RESULT lines and 0 `fail`; the harness sha256 also equals scripts/skill_command_check.py of this repository",
      "source": {
        "card": "t_aecb1b3e",
        "comment": null
      }
    },
    {
      "run": 4,
      "date_utc": "2026-12-05T13:31:24Z",
      "operator": "default (trusted orchestrator profile); host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "script": {
        "name": "phase2.sh",
        "sha256": "f72651d14e59fb74fcc985f39cfa11146aa7602efb9d9377afe168fc0c14b150"
      },
      "host": {
        "os": "Linux",
        "os_version": "6.8.0-147-generic",
        "arch": "x86_64"
      },
      "network_enforcement": "not enforced",
      "network_enforcement_detail": "no network namespace was used (`unshare -n` fails here with Operation not permitted, as in the earlier runs); pip --no-index, uv --offline and the local wheel path kept the tools local; the ONLY network use was `pip install pipx` into a scratch venv (PyPI) for the pipx rows, and pipx's own shared-library creation",
      "source": {
        "card": "t_77166802",
        "comment": null
      }
    }
  ],
  "receipts": [
    {
      "id": "PB-L-v1-pip-cp3.14.9",
      "kind": "path-b-run",
      "run": 1,
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
      },
      "tool": "pip",
      "tool_version": "pip 26.2.2",
      "tool_location_class": "pip bundled by ensurepip inside scratch venv $S/pip-venv-cp3149",
      "cpython": "3.14.9",
      "interpreter_path": "<uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14",
      "pip": "pip 26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "pass",
        "uninstall": "pass",
        "skill_manual_copy": "pass"
      },
      "commands": [
        "<uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14 -m venv $S/pip-venv-cp3149",
        "$S/pip-venv-cp3149/bin/python -m pip --version",
        "$S/pip-venv-cp3149/bin/python -m pip install --no-index --no-deps \"$WHEEL\"",
        "$S/pip-venv-cp3149/bin/second-brain --version",
        "$S/pip-venv-cp3149/bin/second-brain doctor --json",
        "$S/pip-venv-cp3149/bin/python -m pip uninstall -y hermes-second-brain",
        "echo \"$WHEEL --hash=sha256:<wheel sha256>\" > $S/req-cp3149.txt; <python3.14> -m venv $S/pip-venv-h-cp3149; $S/pip-venv-h-cp3149/bin/python -m pip install --no-index --no-deps --require-hashes -r $S/req-cp3149.txt",
        "negative: same requirements form, last hex digit 3->0, third fresh venv $S/pip-venv-n-cp3149; pip show hermes-second-brain",
        "mkdir $SKILL_DIR/second-brain; cp $BUNDLE/SKILL.md $SKILL_DIR/second-brain/SKILL.md; sha256sum $SKILL_DIR/second-brain/SKILL.md; mkdir $SKILL_DIR/second-brain (2nd, must fail); rm $SKILL_DIR/second-brain/SKILL.md && rmdir $SKILL_DIR/second-brain"
      ],
      "observed": {
        "install": "exit 0, Successfully installed hermes-second-brain-0.1.0",
        "version": "exit 0, 'second-brain 0.1.0'",
        "doctor": "exit 0; ok=true; checks=[fts5 ok=true, 'SQLite 3.53.1; Python 3.14.9']; config.configured=false",
        "uninstall": "exit 0; entry point gone (ls exit 2); no hermes/second-brain entries left in site-packages (grep exit 1)",
        "hash_pinned_install": "form that worked: plain absolute local path + --hash=sha256:<full hex> in a requirements file, pip install --no-index --no-deps --require-hashes -r; exit 0, second-brain --version exit 0, pip show exit 0. Negative (last hash digit changed): exit 1 'THESE PACKAGES DO NOT MATCH THE HASHES', pip show exit 1 'Package(s) not found', no entry point. file:// form not needed, not run.",
        "drift_fact": "observed, not a check: appended one line to installed hermes_second_brain/cli.py (sha256 57ce2dad... -> 63ef634e...); pip check exit 0 'No broken requirements found.'; second pip install exit 0 'already installed with the same version' and left the modified file unchanged. No drift detection.",
        "skill_manual_copy": "pass: first mkdir exit 0; second mkdir exit 1 'File exists'; copy sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d equals SKILL.md line of bundle SHA256SUMS; decoy other-skill/CANARY sha256 3862f5361ca1a8c053364af5b6b2df9b900325487f4f7b3e6cd13d98345848ef and mtime 1767225600 unchanged; after rm+rmdir only other-skill remains. Tool independent; run once, repeated on both pip receipts.",
        "venv_note": "venv exit 0 with bundled ensurepip"
      },
      "not_run_reason": null
    },
    {
      "id": "PB-L-v1-pip-cp3.12.3",
      "kind": "path-b-run",
      "run": 1,
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
      },
      "tool": "pip",
      "tool_version": "pip 24.0",
      "tool_location_class": "pip bundled by ensurepip inside scratch venv $S/pip-venv-cp3123",
      "cpython": "3.12.3",
      "interpreter_path": "/usr/bin/python3.12",
      "pip": "pip 24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "pass",
        "uninstall": "pass",
        "skill_manual_copy": "pass"
      },
      "commands": [
        "/usr/bin/python3.12 -m venv $S/pip-venv-cp3123",
        "$S/pip-venv-cp3123/bin/python -m pip --version",
        "$S/pip-venv-cp3123/bin/python -m pip install --no-index --no-deps \"$WHEEL\"",
        "$S/pip-venv-cp3123/bin/second-brain --version",
        "$S/pip-venv-cp3123/bin/second-brain doctor --json",
        "$S/pip-venv-cp3123/bin/python -m pip uninstall -y hermes-second-brain",
        "echo \"$WHEEL --hash=sha256:<wheel sha256>\" > $S/req-cp3123.txt; /usr/bin/python3.12 -m venv $S/pip-venv-h-cp3123; $S/pip-venv-h-cp3123/bin/python -m pip install --no-index --no-deps --require-hashes -r $S/req-cp3123.txt",
        "negative: same requirements form, last hex digit 3->0, third fresh venv $S/pip-venv-n-cp3123; pip show hermes-second-brain",
        "same skill_manual_copy command sequence as the 3.14.9 receipt (tool independent)"
      ],
      "observed": {
        "install": "exit 0, Successfully installed hermes-second-brain-0.1.0",
        "version": "exit 0, 'second-brain 0.1.0'",
        "doctor": "exit 0; ok=true; checks=[fts5 ok=true, 'SQLite 3.45.1; Python 3.12.3']; config.configured=false",
        "uninstall": "exit 0; entry point gone (ls exit 2); nothing left in site-packages (grep exit 1)",
        "hash_pinned_install": "same form and results as 3.14.9: plain absolute path + --hash in requirements file, exit 0; negative exit 1, pip show exit 1, no entry point",
        "drift_fact": "same as 3.14.9: pip check exit 0, second install exit 0 'already installed with the same version'; modified file unchanged; no drift detection",
        "skill_manual_copy": "pass (same single run; see 3.14.9 receipt)",
        "venv_note": "python3.12 -m venv exit 0 using the distro-bundled ensurepip wheel (pip 24.0); the system python3.12 itself has no pip module. So NOT RUN was not needed."
      },
      "not_run_reason": null
    },
    {
      "id": "PB-L-v1-pipx-notrun",
      "kind": "path-b-not-run",
      "run": 1,
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
      },
      "tool": "pipx",
      "tool_version": null,
      "tool_location_class": "not found",
      "cpython": null,
      "interpreter_path": null,
      "pip": null,
      "sqlite": null,
      "fts5": null,
      "checks": {
        "install": "not_run",
        "version": "not_run",
        "doctor": "not_run",
        "hash_pinned_install": "not_run",
        "uninstall": "not_run",
        "skill_manual_copy": "not_run"
      },
      "commands": [
        "command -v pipx uv",
        "python -m pipx --version (3.14.9 and 3.12.3)",
        "ls ~/.local/bin /usr/local/bin /opt; ls /usr/bin | grep -E '^(uv|uvx|pipx)$'",
        "ls Hermes venv bin | grep -E '^(uv|uvx|pipx)$'",
        "find / -xdev -iname 'pipx*.whl'"
      ],
      "observed": {
        "command_v": "no pipx on PATH (exit 1)",
        "python_m_pipx": "No module named pipx on 3.14.9 and on 3.12.3",
        "dirs": "~/.local/bin: claude hermes hermes-acp hermes-agent; /usr/local/bin: cloudflared; /opt: containerd; /usr/bin: no uv/uvx/pipx; Hermes venv bin: no pipx",
        "wheelhouse": "no pipx wheel found on the host"
      },
      "not_run_reason": "pipx is not obtainable: no executable, no module in either interpreter, no local wheelhouse; no download/apt/brew/sudo allowed. Result not inferred."
    },
    {
      "id": "PB-L-v1-uv-cp3.14.9",
      "kind": "path-b-run",
      "run": 1,
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
      },
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "tool_location_class": "already-present executable in the Hermes tools directory (<hermes-tools-dir>/uv-0.13.5-linux-x64/uv, not on PATH); executed read-only, not copied, not installed; provenance NOT reviewed",
      "cpython": "3.14.9",
      "interpreter_path": "<uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14",
      "pip": null,
      "sqlite": "3.53.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run"
      },
      "commands": [
        "UV_TOOL_DIR=$S/uv-tools-cp3149 UV_TOOL_BIN_DIR=$S/uv-bin-cp3149 UV_CACHE_DIR=$S/uv-cache UV_PYTHON_INSTALL_DIR=$S/uv-py UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1 (HOME/XDG in scratch)",
        "<hermes-tools-dir>/uv-0.13.5-linux-x64/uv tool install --offline --no-config --python <uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14 \"$WHEEL\"",
        "<uv> tool list",
        "$S/uv-bin-cp3149/second-brain --version",
        "$S/uv-bin-cp3149/second-brain doctor --json",
        "<uv> tool uninstall hermes-second-brain",
        "<uv> tool list"
      ],
      "observed": {
        "obtained": "yes: already-present executable, run as-is (not on PATH; not in /usr/bin, /usr/local/bin, ~/.local/bin; found only in the Hermes tools directory, files uv and uvx)",
        "install": "exit 0; 'Installed 1 executable: second-brain'; no interpreter downloaded (UV_PYTHON_DOWNLOADS=never)",
        "version": "exit 0, 'second-brain 0.1.0'",
        "doctor": "exit 0; ok=true; fts5 ok=true 'SQLite 3.53.1; Python 3.14.9'",
        "uninstall": "exit 0 'Uninstalled 1 executable: second-brain'; entry point gone (ls exit 2); uv tool list 'No tools installed'; tool dir keeps only .gitignore and .lock",
        "hash_pinned_install": "not run: no uv hash-pinned local-wheel form was executed",
        "skill_manual_copy": "recorded on the pip receipts (tool independent), not repeated here"
      },
      "not_run_reason": null
    },
    {
      "id": "PB-L-v1-uv-cp3.12.3",
      "kind": "path-b-run",
      "run": 1,
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623"
      },
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "tool_location_class": "already-present executable in the Hermes tools directory (<hermes-tools-dir>/uv-0.13.5-linux-x64/uv, not on PATH); executed read-only, not copied, not installed; provenance NOT reviewed",
      "cpython": "3.12.3",
      "interpreter_path": "/usr/bin/python3.12",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run"
      },
      "commands": [
        "UV_TOOL_DIR=$S/uv-tools-cp3123 UV_TOOL_BIN_DIR=$S/uv-bin-cp3123 (other UV_* as above)",
        "<uv> tool install --offline --no-config --python /usr/bin/python3.12 \"$WHEEL\"",
        "<uv> tool list",
        "$S/uv-bin-cp3123/second-brain --version",
        "$S/uv-bin-cp3123/second-brain doctor --json",
        "<uv> tool uninstall hermes-second-brain",
        "<uv> tool list"
      ],
      "observed": {
        "obtained": "yes: same already-present executable",
        "install": "exit 0; 'Installed 1 executable: second-brain'; no interpreter downloaded",
        "version": "exit 0, 'second-brain 0.1.0'",
        "doctor": "exit 0; ok=true; fts5 ok=true 'SQLite 3.45.1; Python 3.12.3'",
        "uninstall": "exit 0 'Uninstalled 1 executable: second-brain'; entry point gone (ls exit 2); uv tool list 'No tools installed'",
        "hash_pinned_install": "not run",
        "skill_manual_copy": "recorded on the pip receipts"
      },
      "not_run_reason": null
    },
    {
      "id": "PB-L-v2-pip-cp3.14.9",
      "kind": "path-b-run",
      "run": 2,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "pip",
      "tool_version": "pip 26.2.2",
      "tool_location_class": "pip bundled by ensurepip inside a scratch venv (interpreter: Hermes tools CPython 3.14.9)",
      "cpython": "3.14.9",
      "interpreter_path": "Hermes tools CPython 3.14.9 (the python-3.14.9 directory under <hermes-tools-dir>)",
      "pip": "pip 26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "pass",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "<py> -m venv $V; $V/bin/python -m pip --version; $V/bin/python -m pip install --no-index --no-deps $WHEEL",
        "$V/bin/second-brain --version; $V/bin/second-brain doctor --json; $V/bin/python -B md.py (importlib.metadata, read-only)",
        "python3 -B scripts/skill_command_check.py --cli $V/bin/second-brain --bundle $BUNDLE --json-out ... --label <id>",
        "$V/bin/python -m pip uninstall -y hermes-second-brain; pip show hermes-second-brain",
        "echo \"$WHEEL --hash=sha256:<hex>\" > req; <py> -m venv $VH; $VH/bin/python -m pip install --no-index --no-deps --require-hashes -r req",
        "negative: same with the last hex digit changed, third fresh venv"
      ],
      "observed": {
        "install": "pass (rc 0, \"Successfully installed hermes-second-brain-0.1.0\")",
        "version": "pass (rc 0, `second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, config.configured=false)",
        "hash_pinned_install": "pass (rc 0; version rc 0; pip show rc 0)",
        "wrong_hash_refusal": "pass (rc 1, \"ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE.\"; Expected sha256 97b29bff...c589080 / Got 97b29bff...c58908d; last digit d->0; pip show rc 1 \"Package(s) not found\", no entry point)",
        "metadata": "importlib.metadata of the installed dist: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; classifiers_count 5; packaged skill file hermes_second_brain/skill_data/SKILL.md size 5224 sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "uninstall": "pass (rc 0; `pip show` rc 1 \"Package(s) not found\"; bin/second-brain absent)",
        "install_skill": "PASS rc 0; S01-S10 all pass; report sha256 0edc689dcc29aa9cd19c612108004a909ecda951c1e1c7f52ab9f12cb3e4a983",
        "skill_manual_copy": "not run in this run: the HOST-B receipt states no manual skill copy; the install-skill behaviour is covered by the `install_skill` harness check; nothing is carried over from PB-L-v1",
        "bundle": "bundle copy `sha256sum -c SHA256SUMS` rc 0 (5 OK); six hashes all EQUAL to BUILD and HOST-A, re-hashed after all runs: unchanged: whl 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d (60329) | sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 (184353) | pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b (229800) | SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (5224) | SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf (458) | PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb (2713)",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.53.1; Python 3.14.9\"",
        "pip_accepts_2_4": "pip 26.2.2 accepted the 2.4 metadata / license fields without complaint"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "0edc689dcc29aa9cd19c612108004a909ecda951c1e1c7f52ab9f12cb3e4a983",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09 ran, not root); `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v2-pip-cp3.12.3",
      "kind": "path-b-run",
      "run": 2,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "pip",
      "tool_version": "pip 24.0",
      "tool_location_class": "pip bundled by ensurepip inside a scratch venv (interpreter: system CPython 3.12.3)",
      "cpython": "3.12.3",
      "interpreter_path": "system /usr/bin/python3.12",
      "pip": "pip 24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "pass",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "<py> -m venv $V; $V/bin/python -m pip --version; $V/bin/python -m pip install --no-index --no-deps $WHEEL",
        "$V/bin/second-brain --version; $V/bin/second-brain doctor --json; $V/bin/python -B md.py (importlib.metadata, read-only)",
        "python3 -B scripts/skill_command_check.py --cli $V/bin/second-brain --bundle $BUNDLE --json-out ... --label <id>",
        "$V/bin/python -m pip uninstall -y hermes-second-brain; pip show hermes-second-brain",
        "echo \"$WHEEL --hash=sha256:<hex>\" > req; <py> -m venv $VH; $VH/bin/python -m pip install --no-index --no-deps --require-hashes -r req",
        "negative: same with the last hex digit changed, third fresh venv"
      ],
      "observed": {
        "install": "pass (rc 0)",
        "version": "pass (second-brain 0.1.0)",
        "doctor": "pass (rc 0, ok=true, configured=false)",
        "hash_pinned_install": "pass (rc 0, version rc 0)",
        "wrong_hash_refusal": "pass (rc 1, same refusal text, Expected ...589080 / Got ...58908d, pip show rc 1, no entry point)",
        "metadata": "importlib.metadata of the installed dist: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; classifiers_count 5; packaged skill file hermes_second_brain/skill_data/SKILL.md size 5224 sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "uninstall": "pass (rc 0; pip show rc 1; entry point gone)",
        "install_skill": "PASS rc 0; S01-S10 all pass; report sha256 ae03ff20e3ed4dc513ee66ebc2cfaf1961107ce8d7111332d61025f98f71a6b7",
        "skill_manual_copy": "not run in this run: the HOST-B receipt states no manual skill copy; the install-skill behaviour is covered by the `install_skill` harness check; nothing is carried over from PB-L-v1",
        "bundle": "bundle copy `sha256sum -c SHA256SUMS` rc 0 (5 OK); six hashes all EQUAL to BUILD and HOST-A, re-hashed after all runs: unchanged: whl 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d (60329) | sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 (184353) | pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b (229800) | SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (5224) | SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf (458) | PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb (2713)",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.45.1; Python 3.12.3\"",
        "pip_24_note": "observation, not a failure: pip 24.0 `pip show` prints an empty `License:` line for this wheel (it predates License-Expression display); the installed METADATA still reads License-Expression MIT via importlib.metadata",
        "venv_note": "the plain system interpreter has no pip; the venv was made with ensurepip"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "ae03ff20e3ed4dc513ee66ebc2cfaf1961107ce8d7111332d61025f98f71a6b7",
        "cli_version": null,
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass; `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v2-uv-cp3.14.9",
      "kind": "path-b-run",
      "run": 2,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "tool_location_class": "already-present uv-0.13.5-linux-x64/uv in the Hermes tools directory (not on PATH)",
      "cpython": "3.14.9",
      "interpreter_path": "Hermes tools CPython 3.14.9 (the python-3.14.9 directory under <hermes-tools-dir>), passed with --python",
      "pip": null,
      "sqlite": "3.53.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "UV_TOOL_DIR UV_TOOL_BIN_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR in $S, UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1; uv --version",
        "uv tool install --offline --no-config --python <py> $WHEEL; uv tool list",
        "$UV_TOOL_BIN_DIR/second-brain --version; $UV_TOOL_BIN_DIR/second-brain doctor --json",
        "python3 -B scripts/skill_command_check.py --cli $UV_TOOL_BIN_DIR/second-brain --bundle $BUNDLE --json-out ... --label <id>",
        "uv tool uninstall hermes-second-brain; uv tool list"
      ],
      "observed": {
        "install": "pass (rc 0, \"Installed 1 executable: second-brain\", no interpreter downloaded, UV_PYTHON_DOWNLOADS=never)",
        "version": "pass (`second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, configured=false)",
        "hash_pinned_install": "NOT RUN (the runbook gives no verified uv hash-pinned local-wheel form; none was run; pip results are not carried over)",
        "wrong_hash_refusal": "NOT RUN (same reason)",
        "metadata": "importlib.metadata of the installed dist: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; classifiers_count 5; packaged skill file hermes_second_brain/skill_data/SKILL.md size 5224 sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass (read with the uv tool env python)",
        "uninstall": "pass (\"Uninstalled 1 executable: second-brain\"; `uv tool list` \"No tools installed\"; entry point absent)",
        "install_skill": "PASS rc 0; S01-S10 all pass; report sha256 6dacc3821f6784663a0442098378b33c4863e92c17d1103aee6ad3c6f1cc4359",
        "skill_manual_copy": "not run in this run: the HOST-B receipt states no manual skill copy; the install-skill behaviour is covered by the `install_skill` harness check; nothing is carried over from PB-L-v1",
        "uv_note": "uv accepted the Metadata-Version 2.4 wheel with its license fields offline; uv is the already-present uv-0.13.5-linux-x64/uv of the Hermes tools directory, not on PATH, run as-is, not copied or installed; provenance not reviewed",
        "bundle": "bundle copy `sha256sum -c SHA256SUMS` rc 0 (5 OK); six hashes all EQUAL to BUILD and HOST-A, re-hashed after all runs: unchanged: whl 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d (60329) | sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 (184353) | pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b (229800) | SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (5224) | SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf (458) | PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb (2713)"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "6dacc3821f6784663a0442098378b33c4863e92c17d1103aee6ad3c6f1cc4359",
        "cli_version": null,
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass; `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v2-uv-cp3.12.3",
      "kind": "path-b-run",
      "run": 2,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "tool_location_class": "already-present uv-0.13.5-linux-x64/uv in the Hermes tools directory (not on PATH)",
      "cpython": "3.12.3",
      "interpreter_path": "system /usr/bin/python3.12, passed with --python",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "UV_TOOL_DIR UV_TOOL_BIN_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR in $S, UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1; uv --version",
        "uv tool install --offline --no-config --python <py> $WHEEL; uv tool list",
        "$UV_TOOL_BIN_DIR/second-brain --version; $UV_TOOL_BIN_DIR/second-brain doctor --json",
        "python3 -B scripts/skill_command_check.py --cli $UV_TOOL_BIN_DIR/second-brain --bundle $BUNDLE --json-out ... --label <id>",
        "uv tool uninstall hermes-second-brain; uv tool list"
      ],
      "observed": {
        "install": "pass (rc 0, Installed 1 executable)",
        "version": "pass",
        "doctor": "pass (ok=true, configured=false)",
        "hash_pinned_install": "NOT RUN (the runbook gives no verified uv hash-pinned local-wheel form; none was run; pip results are not carried over)",
        "wrong_hash_refusal": "NOT RUN (same reason)",
        "metadata": "importlib.metadata of the installed dist: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; classifiers_count 5; packaged skill file hermes_second_brain/skill_data/SKILL.md size 5224 sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "uninstall": "pass (No tools installed)",
        "install_skill": "PASS rc 0; S01-S10 all pass; report sha256 1ac5d10087c80762612d63dc688d6b23300a0f444ae19aa4fd53e15e18d7c2bf",
        "skill_manual_copy": "not run in this run: the HOST-B receipt states no manual skill copy; the install-skill behaviour is covered by the `install_skill` harness check; nothing is carried over from PB-L-v1",
        "uv_note": "uv is the already-present uv-0.13.5-linux-x64/uv of the Hermes tools directory, not on PATH, run as-is, not copied or installed; provenance not reviewed",
        "bundle": "bundle copy `sha256sum -c SHA256SUMS` rc 0 (5 OK); six hashes all EQUAL to BUILD and HOST-A, re-hashed after all runs: unchanged: whl 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d (60329) | sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 (184353) | pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b (229800) | SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (5224) | SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf (458) | PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb (2713)"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "1ac5d10087c80762612d63dc688d6b23300a0f444ae19aa4fd53e15e18d7c2bf",
        "cli_version": null,
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass; `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v2-pipx-notrun",
      "kind": "path-b-not-run",
      "run": 2,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "pipx",
      "tool_version": null,
      "tool_location_class": "not found",
      "cpython": null,
      "interpreter_path": null,
      "pip": null,
      "sqlite": null,
      "fts5": null,
      "checks": {
        "install": "not_run",
        "version": "not_run",
        "doctor": "not_run",
        "hash_pinned_install": "not_run",
        "uninstall": "not_run",
        "skill_manual_copy": "not_run",
        "install_skill": "not_run"
      },
      "commands": [
        "command -v pipx",
        "/usr/bin/python3.12 -m pipx --version",
        "<tools python3.14> -m pipx --version"
      ],
      "observed": {
        "command_v": "no output, rc 1",
        "python_m_pipx": "\"No module named pipx\" rc 1 on the system CPython 3.12.3 and on the Hermes tools CPython 3.14.9",
        "install": "nothing installed, no network"
      },
      "not_run_reason": "pipx is absent: `command -v pipx` -> no output, rc 1; `/usr/bin/python3.12 -m pipx --version` -> \"No module named pipx\" rc 1; `<tools python3.14> -m pipx --version` -> \"No module named pipx\" rc 1. Nothing installed, no network. PB-L-v2-pipx-cp3.14.9 and PB-L-v2-pipx-cp3.12.3 not created (pipx absent)."
    },
    {
      "id": "PB-L-v3-cp3.14.9-pip",
      "kind": "path-b-run",
      "run": 4,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "tool": "pip",
      "tool_version": "pip 26.2.2",
      "tool_location_class": "pip bundled by ensurepip inside a scratch venv (interpreter: Hermes tools CPython 3.14.9)",
      "cpython": "3.14.9",
      "interpreter_path": "Hermes tools CPython 3.14.9 (the python-3.14.9 directory under <hermes-tools-dir>)",
      "pip": "pip 26.2.2",
      "sqlite": "3.53.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "pass",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "<py> -m venv $V; $V/bin/python -m pip --version; $V/bin/python -m pip install --no-index --no-deps $WHEEL",
        "$V/bin/second-brain --version; doctor --json; md.py (importlib.metadata)",
        "smoke: index --config C; search --config C sqlite keyword; search --json; install-skill --skill-dir <tmp>/skills --dry-run; install-skill; repeat; dry-run again",
        "python3 -B scripts/skill_command_check.py --cli <installed second-brain> --bundle $BUNDLE --json-out ... --label <id>",
        "$V/bin/python -m pip uninstall -y hermes-second-brain; pip show hermes-second-brain",
        "echo \"$WHEEL --hash=sha256:<hex>\" > req; new venv; pip install --no-index --no-deps --require-hashes -r req",
        "negative: same with the last hex digit changed, third fresh venv"
      ],
      "observed": {
        "install": "pass (rc 0, \"Successfully installed hermes-second-brain-0.1.0\")",
        "version": "pass (rc 0, `second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, config.configured=false)",
        "metadata": "importlib.metadata: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; 5 classifiers; Requires-Dist None; skill_data/SKILL.md 5224 B sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "smoke": "pass: 3 synthetic notes + temp config; index rc 0; search rc 0 (2 cited results); search --json rc 0; no-match rc 0; install-skill --dry-run rc 0 (wrote nothing); real install rc 0 (sha256 = bundle SKILL.md); repeat unchanged; dry-run on identical file rc 0 (Section F)",
        "install_skill": "PASS rc 0; S01-S10 all pass (10/10, 0 not_run; S09 ran, not root); report sha256 93694c6c21a4f22990cc6a81d8425a7ef99a5d99eaab011897fcf488e4e36671",
        "skill_manual_copy": "not run: the install-skill behaviour is covered by the `install_skill` harness check and the smoke; nothing is carried over from earlier receipts",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.53.1; Python 3.14.9\"",
        "bundle": "wheel v3 / README bundle (REL-3, host copy; `sha256sum -c SHA256SUMS` rc 0, 5 OK; six hashes equal the REL-3 handoff, Section B; re-hashed after all runs: unchanged); wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 (old wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d is not in the bundle)",
        "hash_pinned_install": "pass (rc 0; version rc 0; pip show rc 0)",
        "wrong_hash_refusal": "pass (rc 1, \"ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE.\"; Expected sha256 0bc29dcb...e2d890 / Got 0bc29dcb...e2d896; last digit 6->0; pip show rc 1 \"Package(s) not found\", no entry point)",
        "uninstall": "pass (rc 0; `pip show` rc 1 \"Package(s) not found\"; bin/second-brain absent)"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "93694c6c21a4f22990cc6a81d8425a7ef99a5d99eaab011897fcf488e4e36671",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09 ran, not root); `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v3-cp3.12.3-pip",
      "kind": "path-b-run",
      "run": 4,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "tool": "pip",
      "tool_version": "pip 24.0",
      "tool_location_class": "pip bundled by ensurepip inside a scratch venv (interpreter: system /usr/bin/python3.12)",
      "cpython": "3.12.3",
      "interpreter_path": "system /usr/bin/python3.12 (venv via ensurepip; the plain interpreter has no pip)",
      "pip": "pip 24.0",
      "sqlite": "3.45.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "pass",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "<py> -m venv $V; $V/bin/python -m pip --version; $V/bin/python -m pip install --no-index --no-deps $WHEEL",
        "$V/bin/second-brain --version; doctor --json; md.py (importlib.metadata)",
        "smoke: index --config C; search --config C sqlite keyword; search --json; install-skill --skill-dir <tmp>/skills --dry-run; install-skill; repeat; dry-run again",
        "python3 -B scripts/skill_command_check.py --cli <installed second-brain> --bundle $BUNDLE --json-out ... --label <id>",
        "$V/bin/python -m pip uninstall -y hermes-second-brain; pip show hermes-second-brain",
        "echo \"$WHEEL --hash=sha256:<hex>\" > req; new venv; pip install --no-index --no-deps --require-hashes -r req",
        "negative: same with the last hex digit changed, third fresh venv"
      ],
      "observed": {
        "install": "pass (rc 0, \"Successfully installed hermes-second-brain-0.1.0\")",
        "version": "pass (rc 0, `second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, config.configured=false)",
        "metadata": "importlib.metadata: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; 5 classifiers; Requires-Dist None; skill_data/SKILL.md 5224 B sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "smoke": "pass: 3 synthetic notes + temp config; index rc 0; search rc 0 (2 cited results); search --json rc 0; no-match rc 0; install-skill --dry-run rc 0 (wrote nothing); real install rc 0 (sha256 = bundle SKILL.md); repeat unchanged; dry-run on identical file rc 0 (Section F)",
        "install_skill": "PASS rc 0; S01-S10 all pass (10/10, 0 not_run; S09 ran, not root); report sha256 92fa3e04dfde51f8e0962e964d4892cb64d97d4b57765fced876e0967e8d022b",
        "skill_manual_copy": "not run: the install-skill behaviour is covered by the `install_skill` harness check and the smoke; nothing is carried over from earlier receipts",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.45.1; Python 3.12.3\"",
        "bundle": "wheel v3 / README bundle (REL-3, host copy; `sha256sum -c SHA256SUMS` rc 0, 5 OK; six hashes equal the REL-3 handoff, Section B; re-hashed after all runs: unchanged); wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 (old wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d is not in the bundle)",
        "hash_pinned_install": "pass (rc 0; version rc 0; pip show rc 0)",
        "wrong_hash_refusal": "pass (rc 1, \"ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE.\"; Expected sha256 0bc29dcb...e2d890 / Got 0bc29dcb...e2d896; last digit 6->0; pip show rc 1 \"Package(s) not found\", no entry point)",
        "uninstall": "pass (rc 0; `pip show` rc 1 \"Package(s) not found\"; bin/second-brain absent)",
        "observation": "pip 24.0 `pip show` prints an empty `License:` line (it predates License-Expression display); the installed METADATA reads License-Expression MIT via importlib.metadata"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "92fa3e04dfde51f8e0962e964d4892cb64d97d4b57765fced876e0967e8d022b",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09 ran, not root); `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v3-cp3.14.9-uv",
      "kind": "path-b-run",
      "run": 4,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "tool_location_class": "already-present uv-0.13.5-linux-x64/uv in the Hermes tools directory (not on PATH, run as-is, not copied or installed; provenance not reviewed)",
      "cpython": "3.14.9",
      "interpreter_path": "Hermes tools CPython 3.14.9 (the python-3.14.9 directory under <hermes-tools-dir>), passed with --python",
      "pip": null,
      "sqlite": "3.53.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "UV_TOOL_DIR UV_TOOL_BIN_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR in $S, UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1; uv --version",
        "uv tool install --offline --no-config --python <py> $WHEEL; uv tool list",
        "$UV_TOOL_BIN_DIR/second-brain --version; $UV_TOOL_BIN_DIR/second-brain doctor --json; <uv tool env python> -B md.py",
        "smoke (as for pip)",
        "python3 -B scripts/skill_command_check.py --cli <installed second-brain> --bundle $BUNDLE --json-out ... --label <id>",
        "uv tool uninstall hermes-second-brain; uv tool list"
      ],
      "observed": {
        "install": "pass (rc 0, Installed 1 executable)",
        "version": "pass (rc 0, `second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, config.configured=false)",
        "metadata": "importlib.metadata: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; 5 classifiers; Requires-Dist None; skill_data/SKILL.md 5224 B sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "smoke": "pass: 3 synthetic notes + temp config; index rc 0; search rc 0 (2 cited results); search --json rc 0; no-match rc 0; install-skill --dry-run rc 0 (wrote nothing); real install rc 0 (sha256 = bundle SKILL.md); repeat unchanged; dry-run on identical file rc 0 (Section F)",
        "install_skill": "PASS rc 0; S01-S10 all pass (10/10, 0 not_run; S09 ran, not root); report sha256 3a373d508c4ae4e47794184451c0c750fdcb8d4a4885c8fdfb834819e77171e3",
        "skill_manual_copy": "not run: the install-skill behaviour is covered by the `install_skill` harness check and the smoke; nothing is carried over from earlier receipts",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.53.1; Python 3.14.9\"",
        "bundle": "wheel v3 / README bundle (REL-3, host copy; `sha256sum -c SHA256SUMS` rc 0, 5 OK; six hashes equal the REL-3 handoff, Section B; re-hashed after all runs: unchanged); wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 (old wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d is not in the bundle)",
        "hash_pinned_install": "NOT RUN (the runbook gives no verified uv hash-pinned local-wheel form; none was run)",
        "wrong_hash_refusal": "NOT RUN (same reason)",
        "uninstall": "pass (\"Uninstalled 1 executable: second-brain\"; `uv tool list` \"No tools installed\"; entry point absent)",
        "uv_note": "uv tool install --offline --no-config --python <py> <wheel> (UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1, UV_* dirs in scratch); no interpreter downloaded; no network used"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "3a373d508c4ae4e47794184451c0c750fdcb8d4a4885c8fdfb834819e77171e3",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09 ran, not root); `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v3-cp3.12.3-uv",
      "kind": "path-b-run",
      "run": 4,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "tool_location_class": "already-present uv-0.13.5-linux-x64/uv in the Hermes tools directory (not on PATH, run as-is, not copied or installed; provenance not reviewed)",
      "cpython": "3.12.3",
      "interpreter_path": "system /usr/bin/python3.12, passed with --python",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "UV_TOOL_DIR UV_TOOL_BIN_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR in $S, UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1; uv --version",
        "uv tool install --offline --no-config --python <py> $WHEEL; uv tool list",
        "$UV_TOOL_BIN_DIR/second-brain --version; $UV_TOOL_BIN_DIR/second-brain doctor --json; <uv tool env python> -B md.py",
        "smoke (as for pip)",
        "python3 -B scripts/skill_command_check.py --cli <installed second-brain> --bundle $BUNDLE --json-out ... --label <id>",
        "uv tool uninstall hermes-second-brain; uv tool list"
      ],
      "observed": {
        "install": "pass (rc 0, Installed 1 executable)",
        "version": "pass (rc 0, `second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, config.configured=false)",
        "metadata": "importlib.metadata: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; 5 classifiers; Requires-Dist None; skill_data/SKILL.md 5224 B sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "smoke": "pass: 3 synthetic notes + temp config; index rc 0; search rc 0 (2 cited results); search --json rc 0; no-match rc 0; install-skill --dry-run rc 0 (wrote nothing); real install rc 0 (sha256 = bundle SKILL.md); repeat unchanged; dry-run on identical file rc 0 (Section F)",
        "install_skill": "PASS rc 0; S01-S10 all pass (10/10, 0 not_run; S09 ran, not root); report sha256 b58db2d75582e97f35729ba280b78dc1f24ab189ef15a040bbccbed3da63b25f",
        "skill_manual_copy": "not run: the install-skill behaviour is covered by the `install_skill` harness check and the smoke; nothing is carried over from earlier receipts",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.45.1; Python 3.12.3\"",
        "bundle": "wheel v3 / README bundle (REL-3, host copy; `sha256sum -c SHA256SUMS` rc 0, 5 OK; six hashes equal the REL-3 handoff, Section B; re-hashed after all runs: unchanged); wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 (old wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d is not in the bundle)",
        "hash_pinned_install": "NOT RUN (the runbook gives no verified uv hash-pinned local-wheel form; none was run)",
        "wrong_hash_refusal": "NOT RUN (same reason)",
        "uninstall": "pass (\"Uninstalled 1 executable: second-brain\"; `uv tool list` \"No tools installed\"; entry point absent)",
        "uv_note": "uv tool install --offline --no-config --python <py> <wheel> (UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1, UV_* dirs in scratch); no interpreter downloaded; no network used"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "b58db2d75582e97f35729ba280b78dc1f24ab189ef15a040bbccbed3da63b25f",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09 ran, not root); `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v3-cp3.14.9-pipx",
      "kind": "path-b-run",
      "run": 4,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "tool": "pipx",
      "tool_version": "pipx 1.19.2",
      "tool_location_class": "pipx 1.19.2 installed from PyPI (NETWORK, `pip install pipx` into a scratch venv of the Hermes tools CPython 3.14.9 with pip 26.2.2) for this card only; not present on the host before (probe: command -v pipx rc 1; `<py> -m pipx` No module named pipx on both interpreters); the scratch venv is under the scratch tree, not a host install",
      "cpython": "3.14.9",
      "interpreter_path": "Hermes tools CPython 3.14.9 (the python-3.14.9 directory under <hermes-tools-dir>), passed with --python",
      "pip": null,
      "sqlite": "3.53.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "<scratch>/pipxvenv/bin/python -m pip install pipx  (NETWORK: PyPI; pipx 1.19.2)",
        "PIPX_HOME=$S/pipx-home PIPX_BIN_DIR=$S/pipx-bin pipx install --python <py> $WHEEL",
        "$PIPX_BIN_DIR/second-brain --version; $PIPX_BIN_DIR/second-brain doctor --json; <pipx venv python> -B md.py",
        "smoke (as for pip)",
        "python3 -B scripts/skill_command_check.py --cli <installed second-brain> --bundle $BUNDLE --json-out ... --label <id>",
        "pipx uninstall hermes-second-brain; ls $PIPX_BIN_DIR/second-brain; pipx list"
      ],
      "observed": {
        "install": "pass (rc 0; `pipx install --python <py> <wheel>`; \"installed package hermes-second-brain 0.1.0, installed using Python 3.14.9\"; app second-brain exposed; NO --pip-args)",
        "version": "pass (rc 0, `second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, config.configured=false)",
        "metadata": "importlib.metadata: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; 5 classifiers; Requires-Dist None; skill_data/SKILL.md 5224 B sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "smoke": "pass: 3 synthetic notes + temp config; index rc 0; search rc 0 (2 cited results); search --json rc 0; no-match rc 0; install-skill --dry-run rc 0 (wrote nothing); real install rc 0 (sha256 = bundle SKILL.md); repeat unchanged; dry-run on identical file rc 0 (Section F)",
        "install_skill": "PASS rc 0; S01-S10 all pass (10/10, 0 not_run; S09 ran, not root); report sha256 a168e433b5c2df03422a3cb46cc277ed3869b09f36f6de5ff0f54d85af8d319a",
        "skill_manual_copy": "not run: the install-skill behaviour is covered by the `install_skill` harness check and the smoke; nothing is carried over from earlier receipts",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.53.1; Python 3.14.9\"",
        "bundle": "wheel v3 / README bundle (REL-3, host copy; `sha256sum -c SHA256SUMS` rc 0, 5 OK; six hashes equal the REL-3 handoff, Section B; re-hashed after all runs: unchanged); wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 (old wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d is not in the bundle)",
        "hash_pinned_install": "NOT RUN (pipx has no hash-pinned local-wheel form in the runbook; none was run)",
        "wrong_hash_refusal": "NOT RUN (same reason)",
        "uninstall": "pass (`pipx uninstall hermes-second-brain` rc 0; entry point absent (ls rc 2); `pipx list` \"nothing has been installed with pipx\")",
        "network": "pipx itself was obtained from PyPI (network, scratch venv) and pipx created its own shared libraries; the bundle wheel was installed from the local file; network not blocked; no --pip-args (with --no-index pipx fails on its shared pip upgrade)",
        "pip_note": "the pip of the pipx-managed venv is pipx's own shared pip; its version was not recorded by this run (pip: null)"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "a168e433b5c2df03422a3cb46cc277ed3869b09f36f6de5ff0f54d85af8d319a",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09 ran, not root); `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-L-v3-cp3.12.3-pipx",
      "kind": "path-b-run",
      "run": 4,
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "tool": "pipx",
      "tool_version": "pipx 1.19.2",
      "tool_location_class": "pipx 1.19.2 installed from PyPI (NETWORK, `pip install pipx` into a scratch venv of the Hermes tools CPython 3.14.9 with pip 26.2.2) for this card only; not present on the host before (probe: command -v pipx rc 1; `<py> -m pipx` No module named pipx on both interpreters); the scratch venv is under the scratch tree, not a host install",
      "cpython": "3.12.3",
      "interpreter_path": "system /usr/bin/python3.12, passed with --python",
      "pip": null,
      "sqlite": "3.45.1",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "not_run",
        "uninstall": "pass",
        "skill_manual_copy": "not_run",
        "install_skill": "pass"
      },
      "commands": [
        "<scratch>/pipxvenv/bin/python -m pip install pipx  (NETWORK: PyPI; pipx 1.19.2)",
        "PIPX_HOME=$S/pipx-home PIPX_BIN_DIR=$S/pipx-bin pipx install --python <py> $WHEEL",
        "$PIPX_BIN_DIR/second-brain --version; $PIPX_BIN_DIR/second-brain doctor --json; <pipx venv python> -B md.py",
        "smoke (as for pip)",
        "python3 -B scripts/skill_command_check.py --cli <installed second-brain> --bundle $BUNDLE --json-out ... --label <id>",
        "pipx uninstall hermes-second-brain; ls $PIPX_BIN_DIR/second-brain; pipx list"
      ],
      "observed": {
        "install": "pass (rc 0; `pipx install --python <py> <wheel>`; \"installed package hermes-second-brain 0.1.0, installed using Python 3.12.3\"; app second-brain exposed; NO --pip-args)",
        "version": "pass (rc 0, `second-brain 0.1.0`)",
        "doctor": "pass (rc 0, ok=true, config.configured=false)",
        "metadata": "importlib.metadata: Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; 5 classifiers; Requires-Dist None; skill_data/SKILL.md 5224 B sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d (= bundle SKILL.md): pass",
        "smoke": "pass: 3 synthetic notes + temp config; index rc 0; search rc 0 (2 cited results); search --json rc 0; no-match rc 0; install-skill --dry-run rc 0 (wrote nothing); real install rc 0 (sha256 = bundle SKILL.md); repeat unchanged; dry-run on identical file rc 0 (Section F)",
        "install_skill": "PASS rc 0; S01-S10 all pass (10/10, 0 not_run; S09 ran, not root); report sha256 4daf14b0ca948d48e917d221d27b5dfa3de72a76eb7bac8f8aa0e4f9c6058470",
        "skill_manual_copy": "not run: the install-skill behaviour is covered by the `install_skill` harness check and the smoke; nothing is carried over from earlier receipts",
        "fts5_fact": "doctor check `fts5` ok \"SQLite 3.45.1; Python 3.12.3\"",
        "bundle": "wheel v3 / README bundle (REL-3, host copy; `sha256sum -c SHA256SUMS` rc 0, 5 OK; six hashes equal the REL-3 handoff, Section B; re-hashed after all runs: unchanged); wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 (old wheel v2 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d is not in the bundle)",
        "hash_pinned_install": "NOT RUN (pipx has no hash-pinned local-wheel form in the runbook; none was run)",
        "wrong_hash_refusal": "NOT RUN (same reason)",
        "uninstall": "pass (`pipx uninstall hermes-second-brain` rc 0; entry point absent (ls rc 2); `pipx list` \"nothing has been installed with pipx\")",
        "network": "pipx itself was obtained from PyPI (network, scratch venv) and pipx created its own shared libraries; the bundle wheel was installed from the local file; network not blocked; no --pip-args (with --no-index pipx fails on its shared pip upgrade)",
        "pip_note": "the pip of the pipx-managed venv is pipx's own shared pip; its version was not recorded by this run (pip: null)"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "4daf14b0ca948d48e917d221d27b5dfa3de72a76eb7bac8f8aa0e4f9c6058470",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09 ran, not root); `skill_command_check.py --cli <installed second-brain> --bundle <bundle copy>` run BEFORE the uninstall"
      }
    },
    {
      "id": "PB-M-v2-pip-cp3.13.5",
      "kind": "path-b-run",
      "origin": "owner-supplied",
      "run": 3,
      "os": "macOS",
      "os_version": "macOS 26.5 build 25F71 (Darwin 25.5.0)",
      "arch": "arm64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "pip",
      "tool_version": "pip 25.1.1",
      "tool_location_class": "pip in a fresh venv made by python3.13 with the venv module (interpreter: conda CPython 3.13.5, origin class conda)",
      "cpython": "3.13.5",
      "interpreter_path": "conda CPython 3.13.5 (python3.13 on PATH; shown as <home>/miniconda3/bin/python3.13 in the result file)",
      "pip": "pip 25.1.1",
      "sqlite": "3.50.2",
      "fts5": true,
      "checks": {
        "install": "pass",
        "version": "pass",
        "doctor": "pass",
        "hash_pinned_install": "pass",
        "uninstall": "pass",
        "skill_manual_copy": "pass",
        "install_skill": "pass"
      },
      "commands": [
        "cd <kit> && shasum -a 256 -c KIT_SHA256SUMS; cd <kit>/bundle && shasum -a 256 -c SHA256SUMS",
        "<home>/miniconda3/bin/python3.13 -m venv <tmp>/pip-venv-cp3.13.5; <venv>/bin/python -m pip --version",
        "<venv>/bin/python -m pip install --no-index --no-deps --require-hashes -r <tmp>/req-cp3.13.5.txt",
        "<venv>/bin/second-brain --version; <venv>/bin/second-brain doctor --json",
        "<home>/miniconda3/bin/python3.13 -B <kit>/skill_command_check.py --cli <venv>/bin/second-brain --bundle <tmp>/bundle --json-out <tmp>/skillcheck-pip-cp3.13.5.json --label pip-cp3.13.5",
        "<venv>/bin/python -m pip uninstall -y hermes-second-brain; <venv>/bin/python -m pip show hermes-second-brain",
        "negative: <venv-n>/bin/python -m pip install --no-index --no-deps --require-hashes -r <tmp>/req-cp3.13.5-bad.txt (last hex digit changed), fresh venv; pip show",
        "mkdir <tmp>/skills/second-brain (twice); the sha256 of the copied SKILL.md compared with the SKILL.md line of the bundle SHA256SUMS"
      ],
      "observed": {
        "host_facts": "Darwin 25.5.0 arm64; macOS 26.5 build 25F71; bash 3.2.57 (GNU bash, version 3.2.57(1)-release, arm64-apple-darwin25); shasum /usr/bin/shasum 6.02; BSD stat; command -v uv: <none>; command -v pipx: <none>",
        "interpreters": "one interpreter ran: python3.13 = CPython 3.13.5 (origin class conda; <home>/miniconda3/bin/python3.13); python3 was the same interpreter (skipped as the same interpreter already run); no CPython 3.12 or 3.14 on PATH",
        "result_lines": "16 pass, 2 not_run (uv and pipx), 0 fail; the result file's own summary: overall NO FAIL (pass=16 not_run=2); evidence for this machine only",
        "kit_manifest": "pass (shasum -a 256 -c KIT_SHA256SUMS in <kit>: 9 files OK, exit 0)",
        "bundle_shasum_c": "pass (cd <kit>/bundle && shasum -a 256 -c SHA256SUMS with /usr/bin/shasum 6.02, exit 0: PROVENANCE.json, SKILL.md, hermes_second_brain-0.1.0-py3-none-any.whl, hermes_second_brain-0.1.0.tar.gz and second-brain-installer.pyz: 5 files OK); the first recorded run of shasum -a 256 -c SHA256SUMS on macOS",
        "wheel_hash": "pass (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d equals the hash pinned in the script); bundle_copy pass (the working copy hash equals the kit hash)",
        "venv": "pass (venv created with python3.13); pip --version pass (pip 25.1.1, python 3.13)",
        "install": "pass (rc 0; same command as hash_pinned_install; Successfully installed hermes-second-brain-0.1.0); no separate plain pip install --no-index --no-deps <wheel> run is shown in the result file",
        "version": "pass (rc 0, second-brain 0.1.0)",
        "doctor": "pass (rc 0, ok=true, fts5 check ok \"SQLite 3.50.2; Python 3.13.5\", config.configured=false)",
        "hash_pinned_install": "pass (rc 0; pip install --no-index --no-deps --require-hashes -r <tmp>/req-cp3.13.5.txt; Successfully installed hermes-second-brain-0.1.0)",
        "wrong_hash_refusal": "pass (rc 1, \"ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE.\"; Expected sha256 97b29bff...c589080 / Got 97b29bff...c58908d, last digit d->0; fresh venv; pip show rc 1 \"Package(s) not found\"; nothing installed)",
        "uninstall": "pass (rc 0, \"Successfully uninstalled hermes-second-brain-0.1.0\"; pip show rc 1 \"Package(s) not found\"; entry point absent)",
        "install_skill": "PASS rc 0; S01-S10 all pass; report sha256 9e2a1f18f6710b5a0e0d2c327d29a41c719eb21dd3ce03d3901e254ac7e81f41; support_claim none",
        "skill_manual_copy": "pass (mkdir <tmp>/skills/second-brain exit 0; the copy's sha256 equals the SKILL.md line of the bundle SHA256SUMS (2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d); second `mkdir` refused: exit 1, \"File exists\"; the other skill untouched); the result file does not echo the cp command or the command that printed the hash",
        "bundle": "six hashes as listed in the harness report of the run (bundle version 0.1.0, 6 files), all equal to the BUILD bundle and to the bundle of PB-L-v2-pip-cp3.14.9: whl 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d | sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 | pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b | SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d | SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf | PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb",
        "fts5_fact": "doctor check fts5 ok \"SQLite 3.50.2; Python 3.13.5\"",
        "cleanup": "pass (the temporary directory the script created was removed, checked with test -e)",
        "limits": "evidence for this one machine only; host skill loading is not tested by the harness; the interpreter behind the CLI is not probed in --cli mode (the receipt records it from the installation); no support claim"
      },
      "not_run_reason": null,
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios_passed": 10,
        "scenarios_total": 10,
        "report_sha256": "9e2a1f18f6710b5a0e0d2c327d29a41c719eb21dd3ce03d3901e254ac7e81f41",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none",
        "scenario_note": "S01-S10 all pass (S09, a read-only directory gives IO_ERROR exit 8, uses a directory whose permission bits forbid writing, not a mounted read-only file system); skill_command_check.py --cli <venv>/bin/second-brain --bundle <tmp>/bundle run before the uninstall; harness mode cli, label pip-cp3.13.5"
      }
    },
    {
      "id": "PB-M-v2-uv-notrun",
      "kind": "path-b-not-run",
      "origin": "owner-supplied",
      "run": 3,
      "os": "macOS",
      "os_version": "macOS 26.5 build 25F71 (Darwin 25.5.0)",
      "arch": "arm64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "uv",
      "tool_version": null,
      "tool_location_class": "not found",
      "cpython": null,
      "interpreter_path": null,
      "pip": null,
      "sqlite": null,
      "fts5": null,
      "checks": {
        "install": "not_run",
        "version": "not_run",
        "doctor": "not_run",
        "hash_pinned_install": "not_run",
        "uninstall": "not_run",
        "skill_manual_copy": "not_run",
        "install_skill": "not_run"
      },
      "commands": [
        "command -v uv"
      ],
      "observed": {
        "command_v": "command -v uv: <none> (as printed by the result file)",
        "install": "nothing installed: the script does not install uv"
      },
      "not_run_reason": "uv not on PATH (command -v uv: nothing); not installed by this script"
    },
    {
      "id": "PB-M-v2-pipx-notrun",
      "kind": "path-b-not-run",
      "origin": "owner-supplied",
      "run": 3,
      "os": "macOS",
      "os_version": "macOS 26.5 build 25F71 (Darwin 25.5.0)",
      "arch": "arm64",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "tool": "pipx",
      "tool_version": null,
      "tool_location_class": "not found",
      "cpython": null,
      "interpreter_path": null,
      "pip": null,
      "sqlite": null,
      "fts5": null,
      "checks": {
        "install": "not_run",
        "version": "not_run",
        "doctor": "not_run",
        "hash_pinned_install": "not_run",
        "uninstall": "not_run",
        "skill_manual_copy": "not_run",
        "install_skill": "not_run"
      },
      "commands": [
        "command -v pipx"
      ],
      "observed": {
        "command_v": "command -v pipx: <none> (as printed by the result file)",
        "install": "nothing installed: the script does not install pipx",
        "branch": "the pipx branch of the script has never been exercised on any host"
      },
      "not_run_reason": "pipx not on PATH (command -v pipx: nothing); not installed by this script; this branch has never been exercised on any host"
    }
  ]
}
```

### 9.3 Receipts as received

### PB-L-v1-pip-cp3.14.9 (old wheel)

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of run 1 is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 1; Linux x86_64; pip 26.2.2; CPython 3.14.9; sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=pass; wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623; network not enforced; source t_8d621bdd comment 551

Tool location class: pip bundled by ensurepip inside scratch venv $S/pip-venv-cp3149

Interpreter: `<uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14`

Commands:

- `<uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14 -m venv $S/pip-venv-cp3149`
- `$S/pip-venv-cp3149/bin/python -m pip --version`
- `$S/pip-venv-cp3149/bin/python -m pip install --no-index --no-deps "$WHEEL"`
- `$S/pip-venv-cp3149/bin/second-brain --version`
- `$S/pip-venv-cp3149/bin/second-brain doctor --json`
- `$S/pip-venv-cp3149/bin/python -m pip uninstall -y hermes-second-brain`
- `echo "$WHEEL --hash=sha256:<wheel sha256>" > $S/req-cp3149.txt; <python3.14> -m venv $S/pip-venv-h-cp3149; $S/pip-venv-h-cp3149/bin/python -m pip install --no-index --no-deps --require-hashes -r $S/req-cp3149.txt`
- `negative: same requirements form, last hex digit 3->0, third fresh venv $S/pip-venv-n-cp3149; pip show hermes-second-brain`
- `mkdir $SKILL_DIR/second-brain; cp $BUNDLE/SKILL.md $SKILL_DIR/second-brain/SKILL.md; sha256sum $SKILL_DIR/second-brain/SKILL.md; mkdir $SKILL_DIR/second-brain (2nd, must fail); rm $SKILL_DIR/second-brain/SKILL.md && rmdir $SKILL_DIR/second-brain`

Observed:

- `install`: exit 0, Successfully installed hermes-second-brain-0.1.0
- `version`: exit 0, 'second-brain 0.1.0'
- `doctor`: exit 0; ok=true; checks=[fts5 ok=true, 'SQLite 3.53.1; Python 3.14.9']; config.configured=false
- `uninstall`: exit 0; entry point gone (ls exit 2); no hermes/second-brain entries left in site-packages (grep exit 1)
- `hash_pinned_install`: form that worked: plain absolute local path + --hash=sha256:<full hex> in a requirements file, pip install --no-index --no-deps --require-hashes -r; exit 0, second-brain --version exit 0, pip show exit 0. Negative (last hash digit changed): exit 1 'THESE PACKAGES DO NOT MATCH THE HASHES', pip show exit 1 'Package(s) not found', no entry point. file:// form not needed, not run.
- `drift_fact`: observed, not a check: appended one line to installed hermes_second_brain/cli.py (sha256 57ce2dad... -> 63ef634e...); pip check exit 0 'No broken requirements found.'; second pip install exit 0 'already installed with the same version' and left the modified file unchanged. No drift detection.
- `skill_manual_copy`: pass: first mkdir exit 0; second mkdir exit 1 'File exists'; copy sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d equals SKILL.md line of bundle SHA256SUMS; decoy other-skill/CANARY sha256 3862f5361ca1a8c053364af5b6b2df9b900325487f4f7b3e6cd13d98345848ef and mtime 1767225600 unchanged; after rm+rmdir only other-skill remains. Tool independent; run once, repeated on both pip receipts.
- `venv_note`: venv exit 0 with bundled ensurepip

### PB-L-v1-pip-cp3.12.3 (old wheel)

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of run 1 is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 1; Linux x86_64; pip 24.0; CPython 3.12.3; sqlite 3.45.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=pass; wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623; network not enforced; source t_8d621bdd comment 551

Tool location class: pip bundled by ensurepip inside scratch venv $S/pip-venv-cp3123

Interpreter: `/usr/bin/python3.12`

Commands:

- `/usr/bin/python3.12 -m venv $S/pip-venv-cp3123`
- `$S/pip-venv-cp3123/bin/python -m pip --version`
- `$S/pip-venv-cp3123/bin/python -m pip install --no-index --no-deps "$WHEEL"`
- `$S/pip-venv-cp3123/bin/second-brain --version`
- `$S/pip-venv-cp3123/bin/second-brain doctor --json`
- `$S/pip-venv-cp3123/bin/python -m pip uninstall -y hermes-second-brain`
- `echo "$WHEEL --hash=sha256:<wheel sha256>" > $S/req-cp3123.txt; /usr/bin/python3.12 -m venv $S/pip-venv-h-cp3123; $S/pip-venv-h-cp3123/bin/python -m pip install --no-index --no-deps --require-hashes -r $S/req-cp3123.txt`
- `negative: same requirements form, last hex digit 3->0, third fresh venv $S/pip-venv-n-cp3123; pip show hermes-second-brain`
- `same skill_manual_copy command sequence as the 3.14.9 receipt (tool independent)`

Observed:

- `install`: exit 0, Successfully installed hermes-second-brain-0.1.0
- `version`: exit 0, 'second-brain 0.1.0'
- `doctor`: exit 0; ok=true; checks=[fts5 ok=true, 'SQLite 3.45.1; Python 3.12.3']; config.configured=false
- `uninstall`: exit 0; entry point gone (ls exit 2); nothing left in site-packages (grep exit 1)
- `hash_pinned_install`: same form and results as 3.14.9: plain absolute path + --hash in requirements file, exit 0; negative exit 1, pip show exit 1, no entry point
- `drift_fact`: same as 3.14.9: pip check exit 0, second install exit 0 'already installed with the same version'; modified file unchanged; no drift detection
- `skill_manual_copy`: pass (same single run; see 3.14.9 receipt)
- `venv_note`: python3.12 -m venv exit 0 using the distro-bundled ensurepip wheel (pip 24.0); the system python3.12 itself has no pip module. So NOT RUN was not needed.

### PB-L-v1-pipx-notrun (old wheel)

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of run 1 is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: NOT RUN; pipx; Linux x86_64; run 1; reason: pipx is not obtainable: no executable, no module in either interpreter, no local wheelhouse; no download/apt/brew/sudo allowed. Result not inferred.; source t_8d621bdd comment 551

Tool location class: not found

Commands:

- `command -v pipx uv`
- `python -m pipx --version (3.14.9 and 3.12.3)`
- `ls ~/.local/bin /usr/local/bin /opt; ls /usr/bin | grep -E '^(uv|uvx|pipx)$'`
- `ls Hermes venv bin | grep -E '^(uv|uvx|pipx)$'`
- `find / -xdev -iname 'pipx*.whl'`

Observed:

- `command_v`: no pipx on PATH (exit 1)
- `python_m_pipx`: No module named pipx on 3.14.9 and on 3.12.3
- `dirs`: ~/.local/bin: claude hermes hermes-acp hermes-agent; /usr/local/bin: cloudflared; /opt: containerd; /usr/bin: no uv/uvx/pipx; Hermes venv bin: no pipx
- `wheelhouse`: no pipx wheel found on the host

NOT RUN reason (as received): pipx is not obtainable: no executable, no module in either interpreter, no local wheelhouse; no download/apt/brew/sudo allowed. Result not inferred.

### PB-L-v1-uv-cp3.14.9 (old wheel)

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of run 1 is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 1; Linux x86_64; uv 0.13.5 (x86_64-unknown-linux-gnu); CPython 3.14.9; sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run; wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623; network not enforced; source t_8d621bdd comment 551

Tool location class: already-present executable in the Hermes tools directory (<hermes-tools-dir>/uv-0.13.5-linux-x64/uv, not on PATH); executed read-only, not copied, not installed; provenance NOT reviewed

Interpreter: `<uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14`

Commands:

- `UV_TOOL_DIR=$S/uv-tools-cp3149 UV_TOOL_BIN_DIR=$S/uv-bin-cp3149 UV_CACHE_DIR=$S/uv-cache UV_PYTHON_INSTALL_DIR=$S/uv-py UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1 (HOME/XDG in scratch)`
- `<hermes-tools-dir>/uv-0.13.5-linux-x64/uv tool install --offline --no-config --python <uv-python-dir>/cpython-3.14.9-linux-x86_64-gnu/bin/python3.14 "$WHEEL"`
- `<uv> tool list`
- `$S/uv-bin-cp3149/second-brain --version`
- `$S/uv-bin-cp3149/second-brain doctor --json`
- `<uv> tool uninstall hermes-second-brain`
- `<uv> tool list`

Observed:

- `obtained`: yes: already-present executable, run as-is (not on PATH; not in /usr/bin, /usr/local/bin, ~/.local/bin; found only in the Hermes tools directory, files uv and uvx)
- `install`: exit 0; 'Installed 1 executable: second-brain'; no interpreter downloaded (UV_PYTHON_DOWNLOADS=never)
- `version`: exit 0, 'second-brain 0.1.0'
- `doctor`: exit 0; ok=true; fts5 ok=true 'SQLite 3.53.1; Python 3.14.9'
- `uninstall`: exit 0 'Uninstalled 1 executable: second-brain'; entry point gone (ls exit 2); uv tool list 'No tools installed'; tool dir keeps only .gitignore and .lock
- `hash_pinned_install`: not run: no uv hash-pinned local-wheel form was executed
- `skill_manual_copy`: recorded on the pip receipts (tool independent), not repeated here

### PB-L-v1-uv-cp3.12.3 (old wheel)

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: old wheel (the wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 of run 1 is the old wheel; this section is kept as history, word for word, and is not the current wheel; old wheel (97b29bff6eb2..., bundle of 2026-11-29) is history too; the current wheel is wheel v3, sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896)

Facts: run 1; Linux x86_64; uv 0.13.5 (x86_64-unknown-linux-gnu); CPython 3.12.3; sqlite 3.45.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run; wheel sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623; network not enforced; source t_8d621bdd comment 551

Tool location class: already-present executable in the Hermes tools directory (<hermes-tools-dir>/uv-0.13.5-linux-x64/uv, not on PATH); executed read-only, not copied, not installed; provenance NOT reviewed

Interpreter: `/usr/bin/python3.12`

Commands:

- `UV_TOOL_DIR=$S/uv-tools-cp3123 UV_TOOL_BIN_DIR=$S/uv-bin-cp3123 (other UV_* as above)`
- `<uv> tool install --offline --no-config --python /usr/bin/python3.12 "$WHEEL"`
- `<uv> tool list`
- `$S/uv-bin-cp3123/second-brain --version`
- `$S/uv-bin-cp3123/second-brain doctor --json`
- `<uv> tool uninstall hermes-second-brain`
- `<uv> tool list`

Observed:

- `obtained`: yes: same already-present executable
- `install`: exit 0; 'Installed 1 executable: second-brain'; no interpreter downloaded
- `version`: exit 0, 'second-brain 0.1.0'
- `doctor`: exit 0; ok=true; fts5 ok=true 'SQLite 3.45.1; Python 3.12.3'
- `uninstall`: exit 0 'Uninstalled 1 executable: second-brain'; entry point gone (ls exit 2); uv tool list 'No tools installed'
- `hash_pinned_install`: not run
- `skill_manual_copy`: recorded on the pip receipts

### 9.4 NOT RUN in Path B

- **pipx**: NOT RUN (PB-L-v1-pipx-notrun). The reason is recorded above; nothing was downloaded or installed, and no result is inferred from another tool.
- **uv `hash_pinned_install`** and **uv `skill_manual_copy`**: NOT RUN on both interpreters (PB-L-v1-uv-cp3.14.9, PB-L-v1-uv-cp3.12.3). The pip results are not carried over.
- **Host skill loading**: no Path B run loaded a skill into a host. The P1 receipt B (section 6) is cited and not reused.
- **Network enforcement**: not enforced; the tools were kept local by `--no-index` and `--offline` only.
- **macOS and every other OS or architecture**: not requested, no row (this list belongs to run 1, the old wheel; the owner-supplied macOS run of the wheel v2 is run 3, section 9.8).
- **Manifest, rollback target, drift detection and ownership rule**: Path B provides none of them; the observed drift fact is recorded as an observation, not as a check.

### 9.5 Receipts of the wheel v2 (run 2)

Label for every receipt below: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. The recording card observed nothing itself.

Where the wheel came from. The wheel v2 (sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, 60329 B) and the sdist of the bundle were built by the sandbox CPython 3.11.18 toolchain (pip 24.0, setuptools 79.0.1, wheel 0.46.3) by the BUILD card t_601ab6e8 with `--source-date-epoch 1700000000`; the bundle is private-blocked, not signed and not published. The trusted orchestrator profile `default` installed it on Linux x86_64 with CPython 3.12.3 (the distro interpreter) and CPython 3.14.9 (the Hermes tools build) using pip and uv. The sandbox never installed it and is never a receipt.

What was run: for pip and uv on both interpreters, the install from the bundle wheel, `second-brain --version`, `doctor --json`, the metadata of the installed distribution read with `importlib.metadata`, the uninstall, and the install-skill harness (`scripts/skill_command_check.py --cli`) before the uninstall; for pip also the hash-pinned install and the wrong-hash refusal. What was NOT run: the uv hash-pinned install and its wrong-hash refusal (no verified uv form), the manual skill copy (`skill_manual_copy`, not stated by the receipts), pipx (absent), twine (absent), macOS (not part of run 2; the owner-supplied macOS run is run 3, section 9.8), host skill loading, other operating systems, architectures and interpreters. Nothing is carried over from run 1 or from one tool or interpreter to another.

As received (comment 604 on card t_ade3d1c2, `WV2 HOST-B RECEIPTS FULL TEXT`; one run per row, no retries; evidence and script kept by the operator in its own folder, which this card cannot read):

- date (UTC) 2026-11-29 about 21:00Z; Linux 6.8.0-147-generic x86_64; all commands ran from a fresh copy of the bundle and a repo copy (`tar --exclude=.git`) under a scratch directory; HOME and XDG pointed into scratch; PYTHONDONTWRITEBYTECODE=1; no repo or bundle-source edit.
- bundle (copy of the BUILD bundle): `sha256sum -c SHA256SUMS` rc 0 (5 OK). Six hashes, all EQUAL to BUILD and HOST-A: whl 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d | sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 | pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b | SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d | SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf | PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb. Re-hashed after all runs: unchanged.
- network enforcement (all rows): not enforced. `unshare -n true` -> "unshare: unshare failed: Operation not permitted" (same as PB-L-v1); only `--no-index` / `--offline` flags kept the tools local.
- interpreter path class: 3.12.3 = system /usr/bin/python3.12 (venv via ensurepip; the plain interpreter has no pip); 3.14.9 = Hermes tools CPython 3.14.9 (python-3.14.9 dir under the Hermes tools directory). uv = already-present `uv-0.13.5-linux-x64/uv` in the Hermes tools directory (not on PATH, run as-is, not copied or installed; provenance not reviewed).
- failures: none (no row failed, no recovery card).
- cleanup: the recursive delete of the scratch directory was BLOCKED by the unattended-session policy, so the scratch tree (venvs, uv dirs, bundle and repo copies, HOME) is NOT deleted; it is pruned after 24 h. Proof that nothing stays installed: every `pip show` after uninstall rc 1, `uv tool list` "No tools installed" on both, entry points absent, no running process.

### PB-L-v2-pip-cp3.14.9

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 2; Linux x86_64; pip 26.2.2; CPython 3.14.9; sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d; network not enforced; source t_ade3d1c2 comment 604

As received (comment 604):

```text
RECEIPT PB-L-v2-pip-cp3.14.9: PASS
id: PB-L-v2-pip-cp3.14.9; tool: pip; tool version: 26.2.2 (ensurepip, scratch venv); interpreter: CPython 3.14.9; sqlite: 3.53.1; fts5: true (doctor check `fts5` ok "SQLite 3.53.1; Python 3.14.9")
install: pass (rc 0, "Successfully installed hermes-second-brain-0.1.0"); version: pass (rc 0, `second-brain 0.1.0`); doctor: pass (rc 0, ok=true, config.configured=false)
hash_pinned_install: pass (rc 0; version rc 0; pip show rc 0); wrong_hash_refusal: pass (rc 1, "ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE."; Expected sha256 97b29bff...c589080 / Got 97b29bff...c58908d; last digit d->0; pip show rc 1 "Package(s) not found", no entry point)
metadata (importlib.metadata, installed dist, read from both plain and pinned venvs): Name hermes-second-brain; Version 0.1.0; Metadata-Version 2.4; License-Expression MIT; License-File ['LICENSE']; Requires-Python >=3.12; classifiers_count 5; packaged skill file hermes_second_brain/skill_data/SKILL.md size 5224 sha256 2cc44c8b...489d (= bundle SKILL.md): pass. pip 26.2.2 accepted the 2.4 metadata / license fields without complaint.
uninstall: pass (rc 0; `pip show` rc 1 "Package(s) not found"; bin/second-brain absent)
harness (--cli, run BEFORE uninstall): verdict PASS rc 0; S01-S10 all pass (S09 ran, not root); cli version second-brain 0.1.0; support_claim none; report sha256 0edc689dcc29aa9cd19c612108004a909ecda951c1e1c7f52ab9f12cb3e4a983
wheel sha256: 97b29bff...908d; network: not enforced; not_run: host skill loading is not proven by installation; macOS; pipx (see its receipt)
```

Commands (as recorded in the JSON):

- `<py> -m venv $V; $V/bin/python -m pip --version; $V/bin/python -m pip install --no-index --no-deps $WHEEL`
- `$V/bin/second-brain --version; $V/bin/second-brain doctor --json; $V/bin/python -B md.py (importlib.metadata, read-only)`
- `python3 -B scripts/skill_command_check.py --cli $V/bin/second-brain --bundle $BUNDLE --json-out ... --label <id>`
- `$V/bin/python -m pip uninstall -y hermes-second-brain; pip show hermes-second-brain`
- `echo "$WHEEL --hash=sha256:<hex>" > req; <py> -m venv $VH; $VH/bin/python -m pip install --no-index --no-deps --require-hashes -r req`
- `negative: same with the last hex digit changed, third fresh venv`

### PB-L-v2-pip-cp3.12.3

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 2; Linux x86_64; pip 24.0; CPython 3.12.3; sqlite 3.45.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d; network not enforced; source t_ade3d1c2 comment 604

As received (comment 604):

```text
RECEIPT PB-L-v2-pip-cp3.12.3: PASS
tool: pip 24.0 (ensurepip, scratch venv); interpreter: CPython 3.12.3 (system); sqlite 3.45.1; fts5 true ("SQLite 3.45.1; Python 3.12.3")
install pass (rc 0); version pass (`second-brain 0.1.0`); doctor pass (rc 0, ok=true, configured=false); hash_pinned_install pass (rc 0, version rc 0); wrong_hash_refusal pass (rc 1, same refusal text, Expected ...589080 / Got ...58908d, pip show rc 1, no entry point); metadata pass (same values as above: MIT, ['LICENSE'], >=3.12, 5 classifiers, skill file 5224 bytes sha 2cc44c8b...489d); uninstall pass (rc 0; pip show rc 1; entry point gone)
Observation (not a failure): pip 24.0 `pip show` prints an empty `License:` line for this wheel (it predates License-Expression display); the installed METADATA still reads License-Expression MIT via importlib.metadata.
harness --cli: PASS rc 0, S01-S10 all pass; report sha256 ae03ff20e3ed4dc513ee66ebc2cfaf1961107ce8d7111332d61025f98f71a6b7
wheel sha256 97b29bff...908d; network not enforced; not_run: host skill loading, macOS
```

Commands (as recorded in the JSON):

- `<py> -m venv $V; $V/bin/python -m pip --version; $V/bin/python -m pip install --no-index --no-deps $WHEEL`
- `$V/bin/second-brain --version; $V/bin/second-brain doctor --json; $V/bin/python -B md.py (importlib.metadata, read-only)`
- `python3 -B scripts/skill_command_check.py --cli $V/bin/second-brain --bundle $BUNDLE --json-out ... --label <id>`
- `$V/bin/python -m pip uninstall -y hermes-second-brain; pip show hermes-second-brain`
- `echo "$WHEEL --hash=sha256:<hex>" > req; <py> -m venv $VH; $VH/bin/python -m pip install --no-index --no-deps --require-hashes -r req`
- `negative: same with the last hex digit changed, third fresh venv`

### PB-L-v2-pipx-notrun

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: NOT RUN; pipx; Linux x86_64; run 2; reason: pipx is absent: `command -v pipx` -> no output, rc 1; `/usr/bin/python3.12 -m pipx --version` -> "No module named pipx" rc 1; `<tools python3.14> -m pipx --version` -> "No module named pipx" rc 1. Nothing installed, no network. PB-L-v2-pipx-cp3.14.9 and PB-L-v2-pipx-cp3.12.3 not created (pipx absent).; source t_ade3d1c2 comment 604

As received (comment 604):

```text
RECEIPT PB-L-v2-pipx-notrun: NOT RUN
probe: `command -v pipx` -> no output, rc 1; `/usr/bin/python3.12 -m pipx --version` -> "No module named pipx" rc 1; `<tools python3.14> -m pipx --version` -> "No module named pipx" rc 1. Nothing installed, no network. PB-L-v2-pipx-cp3.14.9 and PB-L-v2-pipx-cp3.12.3 not created (pipx absent).
```

Commands (as recorded in the JSON):

- `command -v pipx`
- `/usr/bin/python3.12 -m pipx --version`
- `<tools python3.14> -m pipx --version`

NOT RUN reason (as received): pipx is absent: `command -v pipx` -> no output, rc 1; `/usr/bin/python3.12 -m pipx --version` -> "No module named pipx" rc 1; `<tools python3.14> -m pipx --version` -> "No module named pipx" rc 1. Nothing installed, no network. PB-L-v2-pipx-cp3.14.9 and PB-L-v2-pipx-cp3.12.3 not created (pipx absent).

### PB-L-v2-uv-cp3.14.9

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 2; Linux x86_64; uv 0.13.5 (x86_64-unknown-linux-gnu); CPython 3.14.9; sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d; network not enforced; source t_ade3d1c2 comment 604

As received (comment 604):

```text
RECEIPT PB-L-v2-uv-cp3.14.9: PASS (uv hash-pinned cells NOT RUN)
tool: uv 0.13.5 (x86_64-unknown-linux-gnu); interpreter CPython 3.14.9 (--python <tools python>); sqlite 3.53.1; fts5 true
install pass (rc 0, "Installed 1 executable: second-brain", no interpreter downloaded, UV_PYTHON_DOWNLOADS=never); version pass (`second-brain 0.1.0`); doctor pass (rc 0, ok=true, config.configured=false); metadata pass (read with the uv tool env python: same values, 5 classifiers, skill 5224 / 2cc44c8b...489d); uninstall pass ("Uninstalled 1 executable: second-brain"; `uv tool list` "No tools installed"; entry point absent)
hash_pinned_install: NOT RUN; wrong_hash_refusal: NOT RUN (the runbook gives no verified uv hash-pinned local-wheel form; none was run; pip results are not carried over)
harness --cli: PASS rc 0, S01-S10 pass; report sha256 6dacc3821f6784663a0442098378b33c4863e92c17d1103aee6ad3c6f1cc4359
uv accepted the 2.4 wheel with license fields offline. wheel sha256 97b29bff...908d; network not enforced.
```

Commands (as recorded in the JSON):

- `UV_TOOL_DIR UV_TOOL_BIN_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR in $S, UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1; uv --version`
- `uv tool install --offline --no-config --python <py> $WHEEL; uv tool list`
- `$UV_TOOL_BIN_DIR/second-brain --version; $UV_TOOL_BIN_DIR/second-brain doctor --json`
- `python3 -B scripts/skill_command_check.py --cli $UV_TOOL_BIN_DIR/second-brain --bundle $BUNDLE --json-out ... --label <id>`
- `uv tool uninstall hermes-second-brain; uv tool list`

### PB-L-v2-uv-cp3.12.3

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 2; Linux x86_64; uv 0.13.5 (x86_64-unknown-linux-gnu); CPython 3.12.3; sqlite 3.45.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d; network not enforced; source t_ade3d1c2 comment 604

As received (comment 604):

```text
RECEIPT PB-L-v2-uv-cp3.12.3: PASS (uv hash-pinned cells NOT RUN)
uv 0.13.5; interpreter CPython 3.12.3 (/usr/bin/python3.12); sqlite 3.45.1; fts5 true
install pass (rc 0, Installed 1 executable); version pass; doctor pass (ok=true, configured=false); metadata pass (same values); uninstall pass (`No tools installed`); hash-pinned and wrong-hash: NOT RUN (same reason)
harness --cli: PASS rc 0, S01-S10 pass; report sha256 1ac5d10087c80762612d63dc688d6b23300a0f444ae19aa4fd53e15e18d7c2bf
wheel sha256 97b29bff...908d; network not enforced.
```

Commands (as recorded in the JSON):

- `UV_TOOL_DIR UV_TOOL_BIN_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR in $S, UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1; uv --version`
- `uv tool install --offline --no-config --python <py> $WHEEL; uv tool list`
- `$UV_TOOL_BIN_DIR/second-brain --version; $UV_TOOL_BIN_DIR/second-brain doctor --json`
- `python3 -B scripts/skill_command_check.py --cli $UV_TOOL_BIN_DIR/second-brain --bundle $BUNDLE --json-out ... --label <id>`
- `uv tool uninstall hermes-second-brain; uv tool list`

### 9.6 twine probe, sdist rebuild and sdist install (wheel v2)

These three results come from comment 604 as well. They are not Path B rows (the tools are not pip, pipx or uv installs of the wheel) and no row cites them.

TWINE-PROBE: NOT RUN. `command -v twine` rc 1 (no output); `python3 -m twine --version` (Hermes venv CPython 3.14.9) "No module named twine" rc 1; the same on /usr/bin/python3.12 and on the tools python3.14. `twine check` was not run. The stand-in is the stdlib validator of `release_bundle.py verify`, which does not cover README rendering. No `twine check` result exists.

SDIST-REBUILD (`release_bundle.py check-sdist-rebuild <bundle copy>`, informational, one toolchain only). Toolchain probe of the plain interpreters: 3.12.3 has no pip (setuptools 68.1.2 importable); 3.14.9 has pip 26.2.2 but no setuptools, so the host toolchain is NOT sufficient plain and the runbook section E overlay pythons of HOST-A (setuptools 79.0.1 copied locally from the podman image python:3.11-slim, no network) were used.

- CPython 3.12.3 (overlay venv: pip 24.0, setuptools 79.0.1): rc 0, "check-sdist-rebuild: IDENTICAL: the wheel rebuilt offline from the sdist is byte-for-byte the bundle wheel (sha256 97b29bff6eb2)". Differences: none.
- CPython 3.14.9 (overlay venv --system-site-packages: pip 26.2.2, setuptools 79.0.1): rc 0, the same IDENTICAL line (sha256 97b29bff6eb2). Differences: none.

SDIST-INSTALL (the sdist alone installed offline: the overlay python with `-m pip install --no-index --no-deps --no-build-isolation --prefix <scratch>/sdist-prefix <bundle copy>/hermes_second_brain-0.1.0.tar.gz`): rc 0 on both ("Successfully installed hermes-second-brain-0.1.0"). Installed top level: ./bin/second-brain, ./lib/python3.X/site-packages/{hermes_second_brain, hermes_second_brain-0.1.0.dist-info}. Fact: the wheel pip built in that step is NOT byte-equal to the bundle wheel (3.12.3 built 6cfcfe743e9f387e...afc5bf, size 60329; 3.14.9 built b9a52e55046ffdb7...a856f514, size 60329), because that pip path does not use the bundle's fixed build epoch; this is separate from the check-sdist-rebuild result above and not a defect claim.

### 9.7 NOT RUN in Path B (wheel v2)

- **pipx**: NOT RUN (PB-L-v2-pipx-notrun). The probe is recorded above; nothing was installed, and no result is inferred from another tool.
- **uv `hash_pinned_install`** and its wrong-hash refusal: NOT RUN on both interpreters (PB-L-v2-uv-cp3.14.9, PB-L-v2-uv-cp3.12.3). The pip results are not carried over.
- **`skill_manual_copy`**: NOT RUN in every wheel v2 receipt of run 2 (the receipts state no manual copy); the install-skill behaviour is the `install_skill` check. The owner-supplied macOS receipt of run 3 (`PB-M-v2-pip-cp3.13.5`, section 9.8) records a manual copy as pass.
- **twine**: NOT RUN (no twine on the host). **macOS**: run 2 has no macOS receipt; the one owner-supplied macOS run is run 3 (section 9.8), and what it left NOT RUN is listed in section 9.9.
- **Host skill loading**: no Path B run loaded a skill into a host; the `install_skill` check proves that the command wrote and refused as specified, not that a host loads the skill. The P1 receipt B (section 6) is cited and not reused.
- **Network enforcement**: not enforced; the tools were kept local by `--no-index` and `--offline` only.
- **Manifest, rollback target, drift detection and ownership rule**: Path B provides none of them.

### 9.8 Receipts of the wheel v2 on macOS (run 3, owner-supplied)

Label for every receipt below: OWNER-SUPPLIED, not reproduced by any agent. The owner ran the staged macOS Path B kit for the wheel v2 on one Mac on 2026-12-05 and supplied the result file `pathb-result-20261205T091317Z.txt` (13285 B, sha256 832dae030e48568fe0fec7be3a51ad86910f87ea68e92882855a556d3846c718). The trusted orchestrator profile `default` read that file on the VPS and posted its text, unchanged, as the comment `MACOS PATH B RESULT (owner-supplied, verbatim)` on card t_aecb1b3e; the recording card read that comment only. Nothing here was observed or reproduced by an agent: no agent ran anything on macOS. The kit redacted the file: `<home>` stands for the owner's home directory, `<kit>` for the kit folder and `<tmp>` for the temporary directory the script made. This document names no user name and no home path.

Checks reported by `default` on the VPS (not by the owner): the script sha256 (71cd31a01ad61bb7ad574a891059c631aa89881d8f7d509ef0957a564c26f63f), the harness sha256 (07a4de1213f311a879dc6c9eeeeac2e95fe6465d369a5da256b7cd5954f432dd) and the wheel sha256 equal the staged kit files; `KIT_SHA256SUMS` verifies on the VPS copy of the kit; the result file has 16 `pass` and 2 `not_run` RESULT lines and 0 `fail`. The recording card also found that the harness sha256 equals `scripts/skill_command_check.py` of this repository and that the six bundle hashes in the harness report of the run equal the BUILD bundle (the same six hashes as in the receipt `PB-L-v2-pip-cp3.14.9`).

Where the wheel came from. The wheel is the wheel v2 (sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d), built by the sandbox CPython 3.11.18 toolchain in the BUILD card t_601ab6e8 (private-blocked, not signed, not published); the Mac installed the copy of it from the kit and the result file shows its sha256 equal to the pinned hash. The earlier owner-supplied macOS runs (section 5) are for the old wheel and are history.

What the result file shows, as reported: Darwin 25.5.0 arm64, macOS 26.5 build 25F71, bash 3.2.57, `/usr/bin/shasum` 6.02, BSD `stat`; one interpreter, `python3.13` = the conda build of CPython 3.13.5 (SQLite 3.50.2, FTS5 yes); `python3` was the same interpreter and no CPython 3.12 or 3.14 was on PATH; pip 25.1.1 in a fresh venv. `shasum -a 256 -c KIT_SHA256SUMS` (9 files OK) and `shasum -a 256 -c SHA256SUMS` in the bundle (5 files OK) both exited 0: this is the first recorded run of `shasum -a 256 -c SHA256SUMS` on macOS. The hash-pinned install (`--no-index --no-deps --require-hashes`), `second-brain --version` (`second-brain 0.1.0`), `doctor --json` (`ok` true, the `fts5` check ok with "SQLite 3.50.2; Python 3.13.5"), the install-skill harness (`--cli`, verdict PASS, S01-S10 pass, report sha256 9e2a1f18f6710b5a0e0d2c327d29a41c719eb21dd3ce03d3901e254ac7e81f41, `support_claim` none), the pip uninstall (then `pip show` rc 1), the wrong-hash refusal (install rc 1, nothing installed), the manual skill copy (its sha256 equals the `SKILL.md` line; a second `mkdir` is refused) and the removal of the temporary directory all pass.

Result, stated exactly: **TESTED-PASS for exactly one row: macOS arm64 with the conda build of CPython 3.13.5 and pip (owner-supplied run 3; not reproduced by any agent); support_claim none.** uv and pipx on macOS are NOT RUN.

What this does NOT cover and stays NOT RUN: Path A (the installer) on macOS for the wheel v2; macOS CPython 3.12 and 3.14, and python.org and Homebrew builds (the only interpreter was the conda build); uv; pipx (its branch of the script has never run on any host); host skill loading; power loss; real read-only mounts (S09 uses a directory whose permission bits forbid writing); upgrade and rollback on macOS. Network access was not enforced: the kit records no network step and only `--no-index` kept pip local. One conda interpreter on one macOS version is one machine; nothing is carried to another machine, tool or interpreter, and no Linux result is carried to macOS.

The `install` cell comes from the same command as the `hash_pinned_install` cell: the result file shows one install, the hash-pinned one, and no separate plain `pip install --no-index --no-deps <wheel>`.

As received (the RESULT lines of the result file, redacted by the kit):

```text
RESULT kit_manifest pass KIT_SHA256SUMS verified
RESULT bundle_shasum_c pass bundle/SHA256SUMS verified
RESULT wheel_hash pass equals the hash pinned in this script
RESULT bundle_copy pass working copy hash equals kit hash
RESULT env_facts pass recorded (facts, not a verdict)
RESULT pip-cp3.13.5.venv pass venv created
RESULT pip-cp3.13.5.pip_version pass pip 25.1.1 from <tmp>/pip-venv-cp3.13.5/lib/python3.13/site-packages/pip (python 3.13)
RESULT pip-cp3.13.5.install_hash_pinned pass rc 0
RESULT pip-cp3.13.5.version pass second-brain 0.1.0
RESULT pip-cp3.13.5.doctor pass rc 0, ok true
RESULT pip-cp3.13.5.harness pass skill_command_check --cli PASS, report sha256 9e2a1f18f6710b5a0e0d2c327d29a41c719eb21dd3ce03d3901e254ac7e81f41
RESULT pip-cp3.13.5.uninstall pass rc 0
RESULT pip-cp3.13.5.entrypoint_gone pass pip show rc=1, entry point absent
RESULT pip-cp3.13.5.wrong_hash_refusal pass install rc=1 refused, nothing installed
RESULT uv not_run uv not on PATH (command -v uv: nothing); not installed by this script
RESULT pipx not_run pipx not on PATH (command -v pipx: nothing); not installed by this script; this branch has never been exercised on any host
RESULT skill_manual_copy pass copy equals bundle SKILL.md; second mkdir refused; other skill untouched
RESULT cleanup pass the temporary directory this script created was removed (checked with test -e)
overall: NO FAIL (pass=16 not_run=2); evidence for this machine only
```

### PB-M-v2-pip-cp3.13.5

Label: OWNER-SUPPLIED run, not reproduced by any agent; no agent ran anything on macOS (support_claim none).

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 3; macOS arm64; pip 25.1.1; CPython 3.13.5; sqlite 3.50.2; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=pass, install_skill=pass; wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d; network not enforced; source t_aecb1b3e comment -; origin owner-supplied (not reproduced by any agent)

Status: TESTED-PASS for exactly one row: macOS arm64 with the conda build of CPython 3.13.5 and pip (owner-supplied run 3; not reproduced by any agent); support_claim none. All seven checks are `pass`; `install` and `hash_pinned_install` come from one command (see above).

Commands (as recorded in the JSON):

- `cd <kit> && shasum -a 256 -c KIT_SHA256SUMS; cd <kit>/bundle && shasum -a 256 -c SHA256SUMS`
- `<home>/miniconda3/bin/python3.13 -m venv <tmp>/pip-venv-cp3.13.5; <venv>/bin/python -m pip --version`
- `<venv>/bin/python -m pip install --no-index --no-deps --require-hashes -r <tmp>/req-cp3.13.5.txt`
- `<venv>/bin/second-brain --version; <venv>/bin/second-brain doctor --json`
- `<home>/miniconda3/bin/python3.13 -B <kit>/skill_command_check.py --cli <venv>/bin/second-brain --bundle <tmp>/bundle --json-out <tmp>/skillcheck-pip-cp3.13.5.json --label pip-cp3.13.5`
- `<venv>/bin/python -m pip uninstall -y hermes-second-brain; <venv>/bin/python -m pip show hermes-second-brain`
- `negative: <venv-n>/bin/python -m pip install --no-index --no-deps --require-hashes -r <tmp>/req-cp3.13.5-bad.txt (last hex digit changed), fresh venv; pip show`
- `mkdir <tmp>/skills/second-brain (twice); the sha256 of the copied SKILL.md compared with the SKILL.md line of the bundle SHA256SUMS`

Host and interpreter (as reported): Darwin 25.5.0 arm64; macOS 26.5 build 25F71; bash 3.2.57 (GNU bash, version 3.2.57(1)-release, arm64-apple-darwin25); shasum /usr/bin/shasum 6.02; BSD stat; command -v uv: <none>; command -v pipx: <none>. one interpreter ran: python3.13 = CPython 3.13.5 (origin class conda; <home>/miniconda3/bin/python3.13); python3 was the same interpreter (skipped as the same interpreter already run); no CPython 3.12 or 3.14 on PATH.

Bundle: six hashes as listed in the harness report of the run (bundle version 0.1.0, 6 files), all equal to the BUILD bundle and to the bundle of PB-L-v2-pip-cp3.14.9: whl 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d | sdist 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 | pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b | SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d | SHA256SUMS 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf | PROVENANCE.json 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb.

### PB-M-v2-uv-notrun

Label: OWNER-SUPPLIED run, not reproduced by any agent; no agent ran anything on macOS (support_claim none).

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: NOT RUN; uv; macOS arm64; run 3; reason: uv not on PATH (command -v uv: nothing); not installed by this script; source t_aecb1b3e comment -; origin owner-supplied (not reproduced by any agent)

As received (the RESULT line of the result file):

```text
RESULT uv not_run uv not on PATH (command -v uv: nothing); not installed by this script
```

Commands (as recorded in the JSON):

- `command -v uv`

NOT RUN reason (as received): uv not on PATH (command -v uv: nothing); not installed by this script

### PB-M-v2-pipx-notrun

Label: OWNER-SUPPLIED run, not reproduced by any agent; no agent ran anything on macOS (support_claim none).

wheel_generation: wheel v2 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: NOT RUN; pipx; macOS arm64; run 3; reason: pipx not on PATH (command -v pipx: nothing); not installed by this script; this branch has never been exercised on any host; source t_aecb1b3e comment -; origin owner-supplied (not reproduced by any agent)

As received (the RESULT line of the result file):

```text
RESULT pipx not_run pipx not on PATH (command -v pipx: nothing); not installed by this script; this branch has never been exercised on any host
```

Commands (as recorded in the JSON):

- `command -v pipx`

NOT RUN reason (as received): pipx not on PATH (command -v pipx: nothing); not installed by this script; this branch has never been exercised on any host

### 9.9 NOT RUN in Path B on macOS (wheel v2)

- **uv** (PB-M-v2-uv-notrun) and **pipx** (PB-M-v2-pipx-notrun): NOT RUN on macOS. Neither is on PATH and the script does not install them; the pipx branch of the script has never been exercised on any host. No result is inferred from pip.
- **Path A (the installer) on macOS for the wheel v2**: NOT RUN. The earlier owner-supplied macOS runs (section 5) are for the old wheel.
- **macOS CPython 3.12 and 3.14, and python.org and Homebrew builds**: NOT RUN; the only interpreter was the conda build of CPython 3.13.5.
- **Host skill loading**: NOT RUN; the `install_skill` check proves that the command wrote and refused as specified, not that a host loads the skill. The P1 receipt B (section 6) is cited and not reused.
- **Power loss**, **real read-only mounts** and **upgrade and rollback on macOS**: NOT RUN.
- **Network enforcement**: not enforced; only `--no-index` kept pip local.
- **Manifest, rollback target, drift detection and ownership rule**: Path B provides none of them.

### 9.10 Receipts of the wheel v3 / README bundle on Linux (run 4; pip, uv, pipx)

Run 4 is the host-side Path B run of card t_77166802 (REL-4) on the wheel v3 / README bundle (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896), Linux 6.8.0-147-generic x86_64, 2026-12-05T13:31:24Z, network not enforced. Six receipts `PB-L-v3-cp<version>-<tool>`, all PASS with the install-skill harness 10/10: pip, uv and pipx on CPython 3.12.3 and 3.14.9; facts in section 11.5. The hash-pinned install passed for pip only (NOT RUN for uv and pipx); pipx and uv are part of no support claim. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS receipts of 9.8 are the owner-supplied run 3 on the wheel v2 and are history; macOS pipx stays NOT RUN. `PB-L-v2-pipx-notrun` (9.5) stays as recorded: pipx was absent then.

### PB-L-v3-cp3.14.9-pip

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 4; Linux x86_64; pip 26.2.2; CPython 3.14.9; sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896; network not enforced; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 9.2 (receipt `PB-L-v3-cp3.14.9-pip`).

Harness: `skill_command_check.py --cli` PASS 10/10, report sha256 93694c6c21a4f22990cc6a81d8425a7ef99a5d99eaab011897fcf488e4e36671. Hash-pinned install: pass.

### PB-L-v3-cp3.12.3-pip

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 4; Linux x86_64; pip 24.0; CPython 3.12.3; sqlite 3.45.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=pass, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896; network not enforced; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 9.2 (receipt `PB-L-v3-cp3.12.3-pip`).

Harness: `skill_command_check.py --cli` PASS 10/10, report sha256 92fa3e04dfde51f8e0962e964d4892cb64d97d4b57765fced876e0967e8d022b. Hash-pinned install: pass.

### PB-L-v3-cp3.14.9-uv

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 4; Linux x86_64; uv 0.13.5 (x86_64-unknown-linux-gnu); CPython 3.14.9; sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896; network not enforced; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 9.2 (receipt `PB-L-v3-cp3.14.9-uv`).

Harness: `skill_command_check.py --cli` PASS 10/10, report sha256 3a373d508c4ae4e47794184451c0c750fdcb8d4a4885c8fdfb834819e77171e3. Hash-pinned install: not_run.

### PB-L-v3-cp3.12.3-uv

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 4; Linux x86_64; uv 0.13.5 (x86_64-unknown-linux-gnu); CPython 3.12.3; sqlite 3.45.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896; network not enforced; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 9.2 (receipt `PB-L-v3-cp3.12.3-uv`).

Harness: `skill_command_check.py --cli` PASS 10/10, report sha256 b58db2d75582e97f35729ba280b78dc1f24ab189ef15a040bbccbed3da63b25f. Hash-pinned install: not_run.

### PB-L-v3-cp3.14.9-pipx

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 4; Linux x86_64; pipx 1.19.2; CPython 3.14.9; sqlite 3.53.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896; network not enforced; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 9.2 (receipt `PB-L-v3-cp3.14.9-pipx`).

Harness: `skill_command_check.py --cli` PASS 10/10, report sha256 a168e433b5c2df03422a3cb46cc277ed3869b09f36f6de5ff0f54d85af8d319a. Hash-pinned install: not_run.

### PB-L-v3-cp3.12.3-pipx

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: run 4; Linux x86_64; pipx 1.19.2; CPython 3.12.3; sqlite 3.45.1; fts5 true; install=pass, version=pass, doctor=pass, hash_pinned_install=not_run, uninstall=pass, skill_manual_copy=not_run, install_skill=pass; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896; network not enforced; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 9.2 (receipt `PB-L-v3-cp3.12.3-pipx`).

Harness: `skill_command_check.py --cli` PASS 10/10, report sha256 4daf14b0ca948d48e917d221d27b5dfa3de72a76eb7bac8f8aa0e4f9c6058470. Hash-pinned install: not_run.

## 10. Install-skill receipts (wheel v3 current, wheel v2 history)

This section records the install-skill harness reports of Path A (`scripts/skill_command_check.py --pyz`): `H-cp3.12.3` and `H-cp3.14.9` as received from card t_81731bd7 (comment 600, step 3; the wheel v2, history), and `H-v3-cp3.12.3` and `H-v3-cp3.14.9` as received from card t_77166802 (REL-4, comments 668-678; the wheel v3 / README bundle, current; section 10.3), one per interpreter. The harness ran the installer zipapp of the wheel v2 bundle (history rows) or of the wheel v3 / README bundle (pyz sha256 e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b) into a temporary world with an allow-listed environment and then the installed CLI, in 15 scenarios (S01-S10 and A01-A05). The rows of section 10 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) are checked against the block below by `tests/lifecycle/skill_receipts_check.py`. The Path B install-skill results are the `install_skill` check of section 9.

Installing a skill file proves installation only: it is NOT proof that a Hermes host loads the skill, and `host_skill_loading` is NOT RUN in every row. Every row keeps `support_claim` `none`. The receipts are not a platform claim, not a release and not a signature; the bundle is private-blocked and unpublished. The harness reports themselves were kept by the operator in its own evidence folder, which this card cannot read: only their sha256 is recorded.

### 10.1 Receipts (machine-readable)

```json
{
  "schema_version": 1,
  "receipts": [
    {
      "id": "H-cp3.12.3",
      "kind": "install-skill-run",
      "path": "A",
      "mode": "--pyz",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "python_used": "<overlay-312>/bin/python",
      "label": "H-cp3.12.3-overlaypython",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "bundle": {
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
      },
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios": {
          "S01": "pass",
          "S02": "pass",
          "S03": "pass",
          "S04": "pass",
          "S05": "pass",
          "S06": "pass",
          "S07": "pass",
          "S08": "pass",
          "S09": "pass",
          "S10": "pass",
          "A01": "pass",
          "A02": "pass",
          "A03": "pass",
          "A04": "pass",
          "A05": "pass"
        },
        "report_sha256": "4b6a108ffad86a96745a76ba883e8cb8191de3eb126a7a1b23eeec6e21eff1a9",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none"
      },
      "source": {
        "card": "t_81731bd7",
        "comment": 600,
        "label": "WV2 HOST-A RECEIPTS FULL TEXT (step 3; not rerun after t_e256fd6f, per the architect ruling of comment 601; cited in comment 602)"
      },
      "date_utc": "2026-11-29",
      "operator": "default",
      "commands": [
        "python3 -B $REPO/scripts/skill_command_check.py --pyz $BUNDLE/second-brain-installer.pyz --python <overlay-312>/bin/python --bundle $BUNDLE --json-out $EV/skillcheck-H-cp3.12.3-overlaypython.json --label H-cp3.12.3-overlaypython"
      ],
      "observed": {
        "python": "Path A python = the overlay venv of CPython 3.12.3 (pip 24.0, setuptools 79.0.1), because the plain CPython 3.12.3 has no pip; the harness itself ran under python3 (the Hermes venv CPython 3.14.9)",
        "first_run": "first run of the installer zipapp second-brain-installer.pyz outside the gate on CPython 3.12.3",
        "scenarios": "S01-S10 pass; A01-A05 pass (15/15); S09 ran (the process is not root)",
        "bundle_hashes": "the pyz, wheel, SKILL.md and SHA256SUMS of the bundle copy had the BUILD hashes when re-hashed after the harness runs (comment 602); the operator did not re-hash them at harness time"
      },
      "not_run_reason": null
    },
    {
      "id": "H-cp3.14.9",
      "kind": "install-skill-run",
      "path": "A",
      "mode": "--pyz",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "python_used": "<hermes-tools-dir>/python3.14",
      "label": "H-cp3.14.9-nativepython",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d"
      },
      "bundle": {
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
      },
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios": {
          "S01": "pass",
          "S02": "pass",
          "S03": "pass",
          "S04": "pass",
          "S05": "pass",
          "S06": "pass",
          "S07": "pass",
          "S08": "pass",
          "S09": "pass",
          "S10": "pass",
          "A01": "pass",
          "A02": "pass",
          "A03": "pass",
          "A04": "pass",
          "A05": "pass"
        },
        "report_sha256": "235074666699279e76539b15305f06f5723860396bdea65acb254db54903746a",
        "cli_version": null,
        "support_claim": "none"
      },
      "source": {
        "card": "t_81731bd7",
        "comment": 600,
        "label": "WV2 HOST-A RECEIPTS FULL TEXT (step 3; not rerun after t_e256fd6f, per the architect ruling of comment 601; cited in comment 602)"
      },
      "date_utc": "2026-11-29",
      "operator": "default",
      "commands": [
        "python3 -B $REPO/scripts/skill_command_check.py --pyz $BUNDLE/second-brain-installer.pyz --python <hermes-tools-dir>/python3.14 --bundle $BUNDLE --json-out $EV/skillcheck-H-cp3.14.9-nativepython.json --label H-cp3.14.9-nativepython"
      ],
      "observed": {
        "python": "Path A python = the Hermes tools CPython 3.14.9 with the native pip 26.2.2; the installer needs no setuptools",
        "scenarios": "S01-S10 pass; A01-A05 pass (15/15)",
        "bundle_hashes": "the pyz, wheel, SKILL.md and SHA256SUMS of the bundle copy had the BUILD hashes when re-hashed after the harness runs (comment 602); the operator did not re-hash them at harness time"
      },
      "not_run_reason": null
    },
    {
      "id": "H-v3-cp3.12.3",
      "kind": "install-skill-run",
      "path": "A",
      "mode": "--pyz",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "python_used": "<overlay-312>/bin/python",
      "label": "H-v3-cp3.12.3-overlaypython",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "bundle": {
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
      },
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios": {
          "S01": "pass",
          "S02": "pass",
          "S03": "pass",
          "S04": "pass",
          "S05": "pass",
          "S06": "pass",
          "S07": "pass",
          "S08": "pass",
          "S09": "pass",
          "S10": "pass",
          "A01": "pass",
          "A02": "pass",
          "A03": "pass",
          "A04": "pass",
          "A05": "pass"
        },
        "report_sha256": "2e8eff413b088f067d981ca9a2c683926957d08ae83003d2b698dad54d606d78",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none"
      },
      "source": {
        "card": "t_77166802",
        "comment": null,
        "label": "REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)"
      },
      "date_utc": "2026-12-05",
      "operator": "default",
      "commands": [
        "python3 -B $REPO/scripts/skill_command_check.py --pyz $BUNDLE/second-brain-installer.pyz --python <overlay-312>/bin/python --bundle $BUNDLE --json-out $EV/skillcheck-H-v3-cp3.12.3-overlaypython.json --label H-v3-cp3.12.3-overlaypython"
      ],
      "observed": {
        "python": "Path A python = the overlay venv of CPython 3.12.3 (pip 24.0, setuptools 79.0.1), because the plain CPython 3.12.3 has no pip; the harness itself ran under python3 (the Hermes venv CPython 3.14.9)",
        "scenarios": "S01-S10 pass; A01-A05 pass (15/15, 0 not_run); S09 ran (the process is not root)",
        "bundle_hashes": "wheel v3 / README bundle: the bundle copy was re-hashed after the harness runs and after all later runs (SHA256SUMS rc 0, six hashes equal REL-3): wheel 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
      },
      "not_run_reason": null
    },
    {
      "id": "H-v3-cp3.14.9",
      "kind": "install-skill-run",
      "path": "A",
      "mode": "--pyz",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "python_used": "<hermes-tools-dir>/python3.14",
      "label": "H-v3-cp3.14.9-nativepython",
      "wheel": {
        "name": "hermes_second_brain-0.1.0-py3-none-any.whl",
        "sha256": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896"
      },
      "bundle": {
        "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
        "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
      },
      "harness": {
        "verdict": "PASS",
        "exit_code": 0,
        "scenarios": {
          "S01": "pass",
          "S02": "pass",
          "S03": "pass",
          "S04": "pass",
          "S05": "pass",
          "S06": "pass",
          "S07": "pass",
          "S08": "pass",
          "S09": "pass",
          "S10": "pass",
          "A01": "pass",
          "A02": "pass",
          "A03": "pass",
          "A04": "pass",
          "A05": "pass"
        },
        "report_sha256": "d56328629702a4ff59895713b7639e9c8975f09ce47c5350e1f8d87b8e688a50",
        "cli_version": "second-brain 0.1.0",
        "support_claim": "none"
      },
      "source": {
        "card": "t_77166802",
        "comment": null,
        "label": "REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)"
      },
      "date_utc": "2026-12-05",
      "operator": "default",
      "commands": [
        "python3 -B $REPO/scripts/skill_command_check.py --pyz $BUNDLE/second-brain-installer.pyz --python <hermes-tools-dir>/python3.14 --bundle $BUNDLE --json-out $EV/skillcheck-H-v3-cp3.14.9-nativepython.json --label H-v3-cp3.14.9-nativepython"
      ],
      "observed": {
        "python": "Path A python = the Hermes tools CPython 3.14.9 with the native pip 26.2.2; the installer needs no setuptools",
        "scenarios": "S01-S10 pass; A01-A05 pass (15/15, 0 not_run); S09 ran (the process is not root)",
        "bundle_hashes": "wheel v3 / README bundle: the bundle copy was re-hashed after the harness runs and after all later runs (SHA256SUMS rc 0, six hashes equal REL-3): wheel 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, pyz e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, SKILL.md 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
      },
      "not_run_reason": null
    }
  ]
}
```

### 10.2 Receipts as received

### H-cp3.12.3

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

Facts: path A (--pyz); Linux x86_64; CPython 3.12.3; harness verdict PASS (exit 0), 15/15 scenarios pass; report sha256 4b6a108ffad86a96745a76ba883e8cb8191de3eb126a7a1b23eeec6e21eff1a9; cli second-brain 0.1.0; host skill loading NOT RUN; support_claim none; source t_81731bd7 comment 600

Command (as recorded): `python3 -B $REPO/scripts/skill_command_check.py --pyz $BUNDLE/second-brain-installer.pyz --python <overlay-312>/bin/python --bundle $BUNDLE --json-out $EV/skillcheck-H-cp3.12.3-overlaypython.json --label H-cp3.12.3-overlaypython`

Observed:

- `python`: Path A python = the overlay venv of CPython 3.12.3 (pip 24.0, setuptools 79.0.1), because the plain CPython 3.12.3 has no pip; the harness itself ran under python3 (the Hermes venv CPython 3.14.9)
- `first_run`: first run of the installer zipapp second-brain-installer.pyz outside the gate on CPython 3.12.3
- `scenarios`: S01-S10 pass; A01-A05 pass (15/15); S09 ran (the process is not root)
- `bundle_hashes`: the pyz, wheel, SKILL.md and SHA256SUMS of the bundle copy had the BUILD hashes when re-hashed after the harness runs (comment 602); the operator did not re-hash them at harness time

### H-cp3.14.9

Label: host receipt, operator-supplied by the trusted orchestrator (default), not reproduced by another agent.

Facts: path A (--pyz); Linux x86_64; CPython 3.14.9; harness verdict PASS (exit 0), 15/15 scenarios pass; report sha256 235074666699279e76539b15305f06f5723860396bdea65acb254db54903746a; cli -; host skill loading NOT RUN; support_claim none; source t_81731bd7 comment 600

Command (as recorded): `python3 -B $REPO/scripts/skill_command_check.py --pyz $BUNDLE/second-brain-installer.pyz --python <hermes-tools-dir>/python3.14 --bundle $BUNDLE --json-out $EV/skillcheck-H-cp3.14.9-nativepython.json --label H-cp3.14.9-nativepython`

Observed:

- `python`: Path A python = the Hermes tools CPython 3.14.9 with the native pip 26.2.2; the installer needs no setuptools
- `scenarios`: S01-S10 pass; A01-A05 pass (15/15)
- `bundle_hashes`: the pyz, wheel, SKILL.md and SHA256SUMS of the bundle copy had the BUILD hashes when re-hashed after the harness runs (comment 602); the operator did not re-hash them at harness time

No other install-skill harness run exists for Path A: the plain CPython 3.12.3 has no pip, so that interpreter was exercised through its overlay venv only; the harness was not rerun after the test-only fix t_e256fd6f, because that change does not touch the pyz.

### 10.3 Receipts of the wheel v3 / README bundle (Path A, `--pyz`)

The harness `scripts/skill_command_check.py --pyz` ran the installer zipapp `second-brain-installer.pyz` (sha256 e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b, unchanged from the wheel v2 bundle) of the wheel v3 / README bundle on two interpreters: PASS, S01-S10 and A01-A05 15/15, 0 not_run. On CPython 3.12.3 the python under test is the overlay venv (the plain interpreter has no pip); on 3.14.9 it is the native interpreter. Installation proves installation only; host skill loading stays NOT RUN.

### H-v3-cp3.12.3

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: path A (--pyz); Linux x86_64; CPython 3.12.3; harness verdict PASS (exit 0), 15/15 scenarios pass; report sha256 2e8eff413b088f067d981ca9a2c683926957d08ae83003d2b698dad54d606d78; cli second-brain 0.1.0; host skill loading NOT RUN; support_claim none; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 10.1 (receipt `H-v3-cp3.12.3`).

### H-v3-cp3.14.9

wheel_generation: wheel v3 (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, the wheel v3 / README bundle of REL-3 built by the sandbox CPython 3.11.18 toolchain, setuptools 79.0.1; private-blocked, not signed, not published)

Facts: path A (--pyz); Linux x86_64; CPython 3.14.9; harness verdict PASS (exit 0), 15/15 scenarios pass; report sha256 d56328629702a4ff59895713b7639e9c8975f09ce47c5350e1f8d87b8e688a50; cli second-brain 0.1.0; host skill loading NOT RUN; support_claim none; source t_77166802 comment -

Label: host receipt, operator-supplied by the trusted orchestrator (`default`), not reproduced by another agent. Transcribed by REL-5 (card t_866dca52) from the REL HOST LINUX RECEIPTS FULL TEXT series (card t_77166802, comments 668-678, joined sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395); the full JSON is in section 10.1 (receipt `H-v3-cp3.14.9`).

## 11. REL-4 record: Linux evidence on the wheel v3 / README bundle (REL-5)

Card t_866dca52 (REL-5 RECORD) copies the Linux receipts that card t_77166802 (REL-4 HOST-LINUX, operator `default`, 2026-12-05, runs 12:55Z-13:33Z) posted. This section is a record, not a verdict: `support_claim` is none everywhere; nothing here is signed, published, released or a support claim, and host skill loading is NOT proven by installation. The JSON receipts of sections 3, 9 and 10 are transcribed by a script from the joined REL-4 text, not retyped; where a REL-4 field is null (the comment number, the `pip` of a plain interpreter without pip) it stays null.

### 11.1 Source and integrity

The receipts were posted as the series `REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)` in comments 668-678 of card t_77166802 (11 parts, comment 668 = part 1 ... 678 = part 11), plus the closing note, comment 679. Joining the 11 parts in order, each without its `[part i/11]` header line and each followed by one newline, gives 60087 bytes with sha256 f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395. That is the hash REL-4 states in comment 679; REL-5 recomputed it from the comment bodies on the board and it is equal. REL-4 itself says its hash is that of its staged file, whose bodies were copied to the comments by hand; the equality found here covers the joined comment text only. The raw reports, scripts and evidence files stay in the operator's folder, which the recording card cannot read, so no value of this section was checked against them. `source.comment` of the receipts is null as posted; the comment range above is the source.

### 11.2 The bundle under test (the current bundle)

The six files of the REL-3 bundle (card t_21e9bc7e; built by the sandbox CPython 3.11.18 toolchain, pip 24.0, setuptools 79.0.1, wheel 0.46.3; `SOURCE_DATE_EPOCH` 1700000000; private bundle, not signed, not published), as REL-4 re-hashed them on the host (`sha256sum -c SHA256SUMS` rc 0, 5 OK, re-run after all phases: rc 0 again; `release_bundle.py verify` rc 0 with and without `--source-root` on CPython 3.12.3 and 3.14.9):

| File | sha256 | Bytes |
| --- | --- | --- |
| `hermes_second_brain-0.1.0-py3-none-any.whl` (wheel v3) | 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 | 62459 |
| `hermes_second_brain-0.1.0.tar.gz` (sdist) | b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108 | 184353 |
| `second-brain-installer.pyz` | e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b | 229800 |
| `SKILL.md` | 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d | 5224 |
| `SHA256SUMS` | c5cbbb77321a51e6329e50abc84b552fb0bf00f98f5578bc93783d967a4a3e46 | 458 |
| `PROVENANCE.json` | 922ef9eb192042c6666ff2cff84ac20952135b452d6191e8807c609b2f959c45 | 2747 |

The pyz and `SKILL.md` hashes equal those of the earlier bundle of 2026-11-29 (the wheel v2); the wheel, sdist, `SHA256SUMS` and `PROVENANCE.json` are new (REL-3: README bytes and the contributions wording). The wheel v2 (old wheel (97b29bff6eb2..., bundle of 2026-11-29), sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d) is history and is not in the bundle (`grep -rl 97b29bff <bundle>` rc 1).

### 11.3 Gate rows (run 6)

| Row | Interpreter and toolchain | Verdict (exit) | Checks | LG-UNIT tests / skipped / failures / errors | Report json sha256 |
| --- | --- | --- | --- | --- | --- |
| `P2-L-v6-cp3.12.3-overlay` | CPython 3.12.3, overlay pip 24.0 + setuptools 79.0.1 | PASS (0) | 13/13 pass | 5495 / 35 / 0 / 0 | f0af183d40ee5747dbf8d95f305e5c05730d34f37c545c003c3954cc8a5574e0 |
| `P2-L-v6-cp3.14.9-overlay` | CPython 3.14.9, native pip 26.2.2 + overlay setuptools 79.0.1 | PASS (0) | 13/13 pass | 5495 / 37 / 0 / 0 | 387abc98115d44dafc11dd71244db0c323d841e99806ea3b00a861de54cecae3 |
| `P2-L-v6-cp3.12.3-plain` | CPython 3.12.3 plain (no pip, setuptools 68.1.2) | INCOMPLETE (3) | LG-ENV pass (environment_ok false), nine installer checks not_run, LG-UNIT, LG-P1FROZEN, LG-IMMUTABLE pass | 5495 / 221 / 0 / 0 | bc32f3f15d9a628063b82505d4fa0126c8960924c687c97eaa5ac468181de6e7 |
| `P2-L-v6-cp3.14.9-plain` | CPython 3.14.9 plain (pip 26.2.2, no setuptools) | INCOMPLETE (3) | same pattern | 5495 / 217 / 0 / 0 | 71d9cba2e668514abe4d1a92036ea87da30616bb40517569e351961cf60284ea |

The plain rows are INCOMPLETE for an environment reason (no pip 22.3 or setuptools 77 on the interpreter), as the v5 plain rows were; no bundle was built there. That is not a FAIL. The overlay toolchain files came from the local podman image `docker.io/library/python:3.11-slim` (id 896edfbcbf0c) with `--network none`; the RECORD hashes are in the notes of the receipts. The Path A harness (`skill_command_check.py --pyz`) PASS 15/15 on both interpreters is section 10.

### 11.4 Gate-built bundles against the REL-3 bundle: key-by-key diff

REL-4 repeated the gate's own build command once per overlay (`<overlay python> -B scripts/release_bundle.py build --out <out> --source-date-epoch 1700000000`); all six files of each rebuild have exactly the hashes the gate report recorded, so the diffed files are the gate-built files. Result against the REL-3 bundle:

- wheel, sdist, pyz and SKILL.md: EQUAL on both overlays (the same four hashes as in 11.2).
- `SHA256SUMS`: 4 lines identical (SKILL.md, wheel, sdist, pyz); the only differing line is the `PROVENANCE.json` line; so its hash differs only because of that line (3.12.3 overlay c55c9621fd6e6213f0395fd6b9af7023e6eb476ef87fc30917a4d057934f1530, 3.14.9 overlay 75fe33f914ae144a841a8bb17eb99a759f9417561395bfe32ac45e988e7e2228, REL-3 c5cbbb77...).
- `PROVENANCE.json`, CPython 3.12.3 overlay (8daec53f016b27e2677785d0f872e11d5b38f4a9d76259b30870753c542940cb): 7 differing paths, all under `build`: build.build_python_meets_requires (REL-3 false, gate true); build.toolchain.python (REL-3 "3.11.18", gate "3.12.3"); build.toolchain.wheel (REL-3 "0.46.3", gate absent: the host overlay has no `wheel` distribution); build.command[7] ("--ignore-requires-python" in REL-3, "-w" in the gate); build.command[8] ("-w" in REL-3, "{wheel_out}" in the gate); build.command[9] ("{wheel_out}" in REL-3, "{source_copy}" in the gate); build.command[10] ("{source_copy}" in REL-3, absent in the gate). The command list shifts by one because REL-3 has the extra flag `--ignore-requires-python` (its builder CPython 3.11.18 is below `Requires-Python >=3.12`) and the gate command has none.
- `PROVENANCE.json`, CPython 3.14.9 overlay (8abe51b074a1e16a950d264ce0a431317bc9f78292321e7d96805dd7e48716b8): 8 differing paths, all under `build`: the same seven plus build.toolchain.pip (REL-3 "24.0", gate "26.2.2"); build.toolchain.python is "3.14.9".
- Unchanged in `build` on both: builder_platform (machine x86_64, system Linux), source_date_epoch 1700000000, toolchain.implementation CPython, toolchain.setuptools "79.0.1", umask "022" (toolchain.pip "24.0" on 3.12.3 only).
- Outside the `build` object: NOTHING differs on either interpreter (artifacts, non_claims, package, release_status, release_status_reason, reproducibility, reproducible_build_checked, schema_version, source; same key set).

This is an observation for three toolchains only (sandbox CPython 3.11.18, host overlays 3.12.3 and 3.14.9, all setuptools 79.0.1); cross-toolchain equality in general is not claimed.

### 11.5 Path B on the wheel v3 (run 4): pip, uv and pipx

Six rows PASS with the harness `skill_command_check.py --cli` 10/10 (S09 ran, not root): pip 24.0 and uv 0.13.5 and pipx 1.19.2 on CPython 3.12.3 (system `/usr/bin/python3.12`, SQLite 3.45.1) and pip 26.2.2 and uv 0.13.5 and pipx 1.19.2 on CPython 3.14.9 (the Hermes tools build, SQLite 3.53.1), each from the local wheel file. The hash-pinned install and the wrong-hash refusal passed for pip only (refusal rc 1, "THESE PACKAGES DO NOT MATCH THE HASHES"); for uv and pipx they are NOT RUN (no verified hash-pinned local-wheel form). `skill_manual_copy` is NOT RUN in every row.

pipx, stated plainly: pipx 1.19.2 itself came from PyPI into a scratch venv of the Hermes tools CPython 3.14.9 with `pip install pipx` (network used; tool provenance NOT reviewed); the package install used the local wheel and no registry. The form with `--pip-args="--no-index --no-deps"` FAILED: pipx 1.19.2 applies those flags to its own shared pip upgrade ("Could not find a version that satisfies the requirement pip>=26.2.2", rc 1); that probe ran on the wheel v2 (old wheel (97b29bff6eb2..., bundle of 2026-11-29)) and is history, with no receipt row. The working form, used for both pipx rows, is plain `pipx install --python PY WHEEL` without `--pip-args`; then `second-brain --version`, `doctor --json`, `pipx uninstall`, entry point gone (`pipx list`: nothing installed). pipx stays out of any support claim; pipx on macOS stays NOT RUN.

### 11.6 check-sdist-rebuild and twine

`release_bundle.py check-sdist-rebuild <bundle copy>` on CPython 3.12.3 (overlay pip 24.0, setuptools 79.0.1) and on CPython 3.14.9 (pip 26.2.2, setuptools 79.0.1): rc 0, "check-sdist-rebuild: IDENTICAL: the wheel rebuilt offline from the sdist is byte-for-byte the bundle wheel (sha256 0bc29dcb23e4)" on both; informational only, one toolchain per interpreter. twine check: NOT RUN (twine absent: `command -v twine` rc 1; `python3 -m twine`, `/usr/bin/python3.12 -m twine` and the tools python3.14 each "No module named twine"). twine is not available in the sandbox or on the host interpreters; the owner runs it on his Mac. Nothing was installed for it; the sdist and wheel metadata were not checked by twine.

### 11.7 Run history and deviations

The Path B phase was run twice. In run 1 the REL-4 smoke script put `--config` before the subcommand, so `index` and `search` printed a usage error (rc 2); that was an error of the script, not a product result. The whole phase was repeated as run 2 (new venvs, new uv and pipx scratch directories); every receipt of this record is from run 2, and run 1 is kept in the operator's evidence folder. The gate rows and the Path A harness ran once. The REL-4 scratch tree (about 340 MB) was not deleted (the recursive delete was blocked by the unattended policy) and is pruned after 24 hours. Network use: see 11.5 and the run 4 header (`pip install pipx` only).

### 11.8 Reproducibility policy for the owner's own build

`SOURCE_DATE_EPOCH` is the constant 1700000000 and the pinned toolchain is setuptools==79.0.1, so that the owner's Mac build can reproduce the hashes. The owner's build must reproduce the four artifact hashes (wheel, sdist, pyz and SKILL.md of 11.2). `SHA256SUMS` and `PROVENANCE.json` are expected to differ on his machine, because `PROVENANCE.json` records the `build` object (toolchain, builder platform, `build_python_meets_requires`, command, `source_date_epoch`, umask) and `SHA256SUMS` covers it; 11.4 shows exactly that on two other toolchains. For the comparison, `provenance_stable_digest` (REL-3) is the sha256 of the UTF-8 bytes of `json.dumps(PROVENANCE minus the key "build", sort_keys=True, separators=(",", ":"), ensure_ascii=False)`; its value for this bundle is 48440373d5ba0e307269533aad5d6a5501ea7acfd80f8d74e3c6b6ba11d286d9. The owner's Mac build is the independent rebuild with the same toolchain pin, not a toolchain-independent check (RELEASE_BLOCKERS B9, still open).

### 11.9 NOT RUN (explicit)

- macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS receipts PB-M-v2 and P2-M-* stay labelled old wheel, owner-supplied, not reproduced by any agent.
- twine check: NOT RUN (11.6).
- uv and pipx hash-pinned install and wrong-hash refusal: NOT RUN.
- `skill_manual_copy` in every Path B row: NOT RUN. Host skill loading: NOT RUN.
- The gate with `--bundle` (a given bundle) and the production-entry row: NOT RUN (not asked).
- Upload, signing, tagging, push and any account use: not done, not in scope.
- Cross-toolchain reproducibility beyond the three observed toolchains: not claimed.

Statement: `support_claim` none; the bundle is private, not signed and not published; no support claim, no platform claim.
