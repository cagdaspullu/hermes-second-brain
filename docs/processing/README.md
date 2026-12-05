# Processing module (P3.1): source fingerprint and pending state

Status: P3.1 only. The evidence is sandbox evidence on CPython 3.11.18 / SQLite 3.46.1 plus the Linux x86_64 host receipt of
card `t_e84d6518` (run 2) for two interpreters, CPython 3.12.3 (system python3) and CPython 3.14.9 (uv-managed): each is a PASS as
one interpreter x Linux x86_64 row; no support claim.
NOT RUN: a real read-only mount, CPython 3.13 on Linux, macOS arm64, power loss. This document makes no support claim and no
release claim.

## What it is

`sb_processing` is the optional processing module of the Second Brain. It keeps one durable, rebuildable record per note:
which notes still need processing and which were settled, derived from the read-only source scan of the first package
(`hermes_second_brain`). The record of a note is its fingerprint (the root-relative path and the SHA-256 of its bytes, exactly
what the P1 index records) plus a status: `pending`, `done`, `blocked` or `missing`. When the bytes of a note change, the
note is `pending` again. The state is one small file (two generations) in the state directory, written with an atomic
replace under a lock, and it can be recovered and rebuilt. The standard library is all it uses.

## What P3.1 delivers

- The fingerprint and the pending-state model, with the pure transition function `reconcile` (contract sections 3 to 5).
- The persistence, the commit protocol and the crash safety of the state file, the lock, `recover` and `rebuild`
  (sections 6 to 9), shown by hard-kill tests at six named points, a real SIGKILL test and a kill soak.
- Ownership, read-only access to the source and the absence of network or LLM use, shown by static scans and an audit-hook
  tripwire (sections 10 and 11).
- A library surface (below), a test-only runner and soak driver, and the contract with its implementation record
  ([PENDING_STATE_CONTRACT.md](PENDING_STATE_CONTRACT.md), section 15).

## What P3.1 does NOT deliver

P3.2-P3.5 are not released. Not part of P3.1: report generation or any write to an output location (P3.2), validation, ACK and
receipts (P3.3), the retry and recovery suite (P3.4), a scheduler (P3.5), a CLI or a JSON contract, an LLM, any network use.
The module is not in the wheel, not in the installer bundle and has no console script (there is no CLI). `mark_done` exists as
a library call and as a state transition; it is not an ACK, and its first production caller is reserved for P3.3.
NOT RUN: a real read-only mount, CPython 3.13 on Linux, macOS arm64, power loss. There is no support claim and no release claim.

## Library surface

No CLI; a library with these entry points (the binding names are in contract section 13):

- `sb_processing.composition.build_processing(environment=None)` returns an object with `refresh(config_path)`,
  `recover(config_path)`, `rebuild(config_path)`, `show(config_path)` and `mark_done(config_path, source_path, sha256)`.
  `config_path` resolves like P1 (`None` means the environment variable or the default file).
- `sb_processing.domain` holds the pure parts: `fingerprint.Fingerprint`, `state` (`NoteStatus`, `NoteRecord`,
  `ProcessingState`, `empty_state`, `with_done`), `reconcile.reconcile`, `codec` (`encode_state`, `decode_state`) and `errors`.
- `sb_processing.usecases` holds the ports and the use cases `RefreshState`, `RecoverState`, `RebuildState`, `ShowState`
  and `MarkDone`; `sb_processing.adapters.state_store.FileStateStore` is the only module family that does I/O.

The package is not installed; code that imports it needs `processing` and `src` on `PYTHONPATH`. The tests do that
themselves (`tests/sbprocessing/__init__.py`).

## Running the tests

From the repository root, with the standard library only:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:installer:tests python3 -B -W error -m unittest discover -s tests/sbprocessing -t tests -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:installer:tests python3 -B -W error -m unittest discover -s tests -t tests
```

The first command runs the processing tests; the second runs the whole suite (several minutes). Tests that need something
the sandbox does not have are skipped with a stated reason: for example the real read-only mount tests need
`SECOND_BRAIN_TEST_RO_SOURCE` (see [../SECURITY_TESTING.md](../SECURITY_TESTING.md)) and the permission-bit tests need a
process without the capability to bypass permission bits. The kill soak is a test-only tool,
`PYTHONPATH=src:installer:tests python3 -B -m sbprocessing.kill_soak --iterations N --seed S --out DIR`; the sandbox runs it
small (`test_kill_soak_small.py`), the host runbook runs it with 300 iterations.

## Reading the evidence document

[P3_1_EVIDENCE.md](P3_1_EVIDENCE.md) has one row per claim with four cells: the claim, the evidence (the test modules and,
for host claims, the host receipt), the level and a note. Level `SANDBOX 3.11.18` means: it ran in the sandbox on CPython
3.11.18 under `-W error`, nothing more. Level `HOST LINUX x86_64` means a row of the host receipt of card `t_e84d6518` (run 2,
written as described in [HOST_EVIDENCE_RUNBOOK_P3_1.md](HOST_EVIDENCE_RUNBOOK_P3_1.md)): one interpreter (CPython 3.12.3 or
CPython 3.14.9) on one operating system and one architecture (Linux x86_64), nothing more; the host cells are filled from that
receipt and from nothing else. Level `NOT RUN` means no run exists and no result is claimed (a real read-only mount, CPython
3.13 on Linux, macOS arm64, power loss). Process death (the crash matrix, the real SIGKILL, the soak) is not power loss.

## Ownership

The directory `<state.dir>/processing/` belongs to the existing user-owned class `$XDG_STATE_HOME/second-brain/**`: it is
created and changed only by this module and never by the installer. The installer never reads, lists, writes, removes, hashes
or chmods it; install, upgrade, rollback and uninstall leave it as it is, and no flag purges it. `sb_processing` writes only
inside that directory (and creates the state directory with mode 0700 when it must), never into the source root, the index, the
configuration file or an output location. `test_installer_never_owns_state.py` and `test_static_capability_scan.py` keep this
true.

## Documents

- [PENDING_STATE_CONTRACT.md](PENDING_STATE_CONTRACT.md): the binding contract and, in section 15, the implementation record.
- [HOST_EVIDENCE_RUNBOOK_P3_1.md](HOST_EVIDENCE_RUNBOOK_P3_1.md): what the trusted orchestrator runs on a real host and how the
  receipt is written.
- [P3_1_EVIDENCE.md](P3_1_EVIDENCE.md): the evidence table.
- Guards: `tests/sbprocessing/test_contract_doc.py`, `tests/sbprocessing/test_contract_matches_code.py` and
  `tests/sbprocessing/test_evidence_doc.py` keep these documents and the code from drifting apart.
