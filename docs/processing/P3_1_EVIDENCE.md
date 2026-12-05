# P3.1 evidence table

Status: P3.1 only (fingerprint and pending state of the processing module). This table says what was run, where, and what
was not. It makes no support claim and no release claim, and no claim about P3.2-P3.5 (not released). The contract is
[PENDING_STATE_CONTRACT.md](PENDING_STATE_CONTRACT.md); the host runs are described in
[HOST_EVIDENCE_RUNBOOK_P3_1.md](HOST_EVIDENCE_RUNBOOK_P3_1.md); an overview is in [README.md](README.md).

## 1. Claims

Levels: `SANDBOX 3.11.18` = ran in the sandbox on CPython 3.11.18 / SQLite 3.46.1 under `-W error` (nothing else);
`HOST LINUX x86_64` = a row of the host receipt `t_e84d6518` (run 2): one named interpreter on one operating system and
architecture, nothing more; `NOT RUN` = no run exists and no result is claimed. The host cells were filled from that receipt
(card P3.1-6) and from nothing else; the receipt rows are in section 3 and each one ends with its non-claim. Process death is
not power loss.

| claim | evidence | level | note |
|---|---|---|---|
| A changed source re-enters pending | `test_acceptance_p31.py`, `test_usecase_refresh.py`, `test_domain_reconcile.py`, `test_contract_matches_code.py` | SANDBOX 3.11.18 | A `done` note whose bytes change becomes `pending` with `done_sha256` cleared; reverting to older bytes is `pending`, not `done`. Every cell of the transition table of contract section 5 is derived from `reconcile` and compared with the document. |
| An unchanged refresh writes nothing | `test_usecase_refresh.py`, `test_acceptance_p31.py`, `test_domain_reconcile.py` | SANDBOX 3.11.18 | No new generation and no temporary file: the state tree is identical before and after, so no new file appears. An unchanged refresh does take the lock (the lock file already exists after a first refresh); an empty source with no state creates nothing at all, not even the lock. |
| The fingerprint equals the P1 index (path, sha256) | `test_fingerprint_matches_index.py`, `test_domain_fingerprint.py` | SANDBOX 3.11.18 | A real P1 index is built over the same tree: the `(path, sha256)` pairs and the `root_id` are equal. Size, mtime and inode are never identity. |
| The state lives outside the source and is never owned by the installer | `test_installer_never_owns_state.py`, `test_adapter_state_store_safety.py`, `test_static_capability_scan.py` | SANDBOX 3.11.18 | A real installer run (install, status, repeat, dry-run upgrade, upgrade, rollback, recover, uninstall) leaves `processing/` untouched; a state directory inside or around the source is refused (`STATE_UNSAFE`). |
| Crash safety against process death at the six named points | `test_crash_matrix.py`, `test_adapter_state_store_faults.py`, `test_adapter_state_store_commit.py`, `test_contract_matches_code.py` | SANDBOX 3.11.18 | Six points x three starting situations x four mutating commands, each a hard death (`os._exit`); after recover `state.json` is exactly generation g or g+1. Process death only. |
| Real SIGKILL | `test_real_sigkill.py`, `test_kill_soak_small.py`, `test_lock_across_processes.py` | SANDBOX 3.11.18 | The kernel ends a process waiting inside the commit; a small soak of 15 iterations with seeded SIGKILLs. The 300-iteration soak is a separate host row below. |
| Recover and rebuild work as specified | `test_usecase_recover.py`, `test_usecase_rebuild.py`, `test_acceptance_p31.py`, `test_crash_matrix.py` | SANDBOX 3.11.18 | Recovery restores the previous generation or quarantines; rebuild quarantines the previous generation first, then the current one; rebuilding an unchanged tree twice gives identical bytes. Receipt-based rebuild is not done (P3.3). |
| A corrupt, unsupported or foreign state fails closed | `test_usecase_refresh.py`, `test_domain_codec.py`, `test_adapter_state_store_read.py`, `test_adapter_state_store_safety.py` | SANDBOX 3.11.18 | `STATE_CORRUPT`, `STATE_UNSUPPORTED`, `STATE_ROOT_MISMATCH` and `STATE_TOO_LARGE` write nothing and name `recover` or `rebuild`. `STATE_UNSAFE` (links, FIFOs, wrong owners, unsafe directories) also writes nothing and carries no repair hint, as the contract (section 8, ruled in t_51cdf1c0) states. |
| The source tree is left byte-identical | `test_source_stays_read_only.py`, `test_audit_tripwire_p31.py`, `test_read_only_mount.py` | SANDBOX 3.11.18 | Listing, types, sha256, modes, mtimes and inodes unchanged after every operation on a normal and a hostile tree; an audit hook sees no write under the source root. The permission-bit tests of `test_read_only_mount.py` are not mount evidence. |
| No network and no LLM | `test_no_network_no_llm.py`, `test_static_capability_scan.py`, `test_audit_tripwire_p31.py` | SANDBOX 3.11.18 | Static scan of every module plus a dynamic audit-event filter: no socket, process, URL, model name or Hermes path. Static scans cannot see capability reached without a named call; the tripwire covers that. |
| Packaging neutrality: nothing of P3.1 is shipped | `test_packaging_neutrality.py`, `test_placement_rules.py`, `test_layers.py` | SANDBOX 3.11.18 | The wheel and the zipapp of the real release bundle have no `processing` member; one console script only; layer rules hold. |
| The contract and the code say the same | `test_contract_matches_code.py`, `test_contract_doc.py`, `test_evidence_doc.py` | SANDBOX 3.11.18 | Statuses, reasons, crash points, error codes, limits, file names, key order, library names and the transition table are compared; corrupted copies of the documents fail. |
| CPython 3.12 or newer, interpreter 3.12.3 (the processing tests, the whole suite and the long-TMPDIR rows) | Receipt `t_e84d6518` run 2, comment 544 (`HOST_EVIDENCE_RUNBOOK_P3_1.md` section 5; rows in section 3) | HOST LINUX x86_64 | PASS under `-W error` on CPython 3.12.3 (system python3, SQLite 3.45.1): processing tests `Ran 811`, OK, skipped 8; whole suite `Ran 3266`, OK, skipped 129, also with `-v`; the two tripwire modules under a 166-character TMPDIR: 21 OK and 40 OK; 0 failures, 0 errors; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.12 or newer, interpreter 3.14.9 (uv-managed; the processing tests, the whole suite and the long-TMPDIR rows) | Receipt `t_e84d6518` run 2, comment 544 (`HOST_EVIDENCE_RUNBOOK_P3_1.md` section 5; rows in section 3) | HOST LINUX x86_64 | PASS under `-W error` on CPython 3.14.9 (uv-managed, SQLite 3.53.1): processing tests `Ran 811`, OK, skipped 8; whole suite `Ran 3266`, OK, skipped 125, also with `-v`; the two tripwire modules under a 166-character TMPDIR: 21 OK and 40 OK; 0 failures, 0 errors; one interpreter x Linux x86_64 row; no support claim |
| Kill soak of 300 iterations, seeds 20261128 and 7, CPython 3.12.3 | Receipt `t_e84d6518` run 2, comment 544 (`kill_soak.py`, runbook section 5; rows in section 3) | HOST LINUX x86_64 | PASS: seed 20261128 killed 123, completed 177, states valid 300, ok; seed 7 killed 130, completed 170, states valid 300, ok; `final_equals_reference` is not quoted in the receipt comment; one interpreter x Linux x86_64 row; no support claim |
| Kill soak of 300 iterations, seeds 20261128 and 7, CPython 3.14.9 | Receipt `t_e84d6518` run 2, comment 544 (`kill_soak.py`, runbook section 5; rows in section 3) | HOST LINUX x86_64 | PASS: seed 20261128 killed 125, completed 175, states valid 300, ok; seed 7 killed 129, completed 171, states valid 300, ok; `final_equals_reference` is not quoted in the receipt comment; one interpreter x Linux x86_64 row; no support claim |
| A real read-only mount | Receipt `t_e84d6518` run 2: step NOT RUN (`test_read_only_mount.py`, `tests/security/test_os_read_only_boundary.py`; runbook section 6) | NOT RUN | Reason in the receipt: the only local image holds CPython 3.11.18, below 3.12; no other image and no existing read-only mount; pulling, building and mounting were not allowed. `HostReadOnlyMountTest` (3 tests) is skipped in the sandbox and in every host run. |
| macOS arm64 | Receipt `t_e84d6518` run 2: NOT RUN (no runner) | NOT RUN | No runner is reachable from the host; the `F_FULLFSYNC` path is never exercised here. |
| CPython 3.13 on Linux | Receipt `t_e84d6518` run 2: NOT RUN | NOT RUN | The receipt names no CPython 3.13 interpreter on the host. |
| Power loss | Receipt `t_e84d6518` run 2: NOT RUN | NOT RUN | The receipt has no evidence for it in this phase; no method exists in the sandbox or in the runbook; process death is not power loss. |

## 2. Sandbox numbers (real runs of card P3.1-5, CPython 3.11.18, SQLite 3.46.1, `-B -W error`)

- Whole suite before this card (a copy of the worktree before any edit): `Ran 3192 tests in 433.720s`, `OK (skipped=28)`, exit status 0.
- Processing tests (`tests/sbprocessing`, verbose) after this card: `Ran 798 tests in 79.921s`, `OK (skipped=7)`, exit status 0.
- Whole suite after this card: `Ran 3265 tests in 327.533s`, `OK (skipped=28)`, exit status 0.
- At the card P3.1-6 (this fill; only this document and `test_evidence_doc.py` changed since the run above), same interpreter and flags: processing tests `Ran 819 tests in 110.102s`, `OK (skipped=7)`, exit status 0; whole suite `Ran 3286 tests in 334.843s`, `OK (skipped=28)`, exit status 0. The figures above are the earlier runs and stay as they were.
- Skips of the processing run (7), each with its reason: one test of `test_acceptance_p31.py` (`process bypasses file permission bits (root or CAP_DAC_OVERRIDE)`) and one of `test_adapter_state_store_read.py` (`this process holds a capability that ignores file modes (DAC override)`), both needing a process whose file permission bits are honoured; the three tests of `HostReadOnlyMountTest` (`host operator must provide a real read-only mount (see docs/SECURITY_TESTING.md)`); the two weak chmod tests of `test_read_only_mount.py` (`process bypasses file permission bits (root or CAP_DAC_OVERRIDE)`). The other 21 skips of the whole suite are in tests of P1 and P2 outside `tests/sbprocessing`; their reasons are not listed here.
- Mutation checks, as reported in the log of each card (not re-run for this table): P3.1-0 24 of 24 killed; P3.1-0a 26 of 26; P3.1-1 about 110 killed, none surviving in the final run; P3.1-2 61 mutants, 58 killed, 3 survivors judged equivalent; P3.1-3 32 mutants, 31 killed, 1 survivor judged equivalent; P3.1-4a 22 killed by its own modules and 3 more killed only by earlier modules; P3.1-4b 35 of 35, and the reviewer's own 14 of 14. This card: 62 mutants of the guards (40 of the four documents, 22 of the code that the guards compare), 62 killed, 0 surviving in the final run; the first run showed one survivor and two unusable definitions, all errors of the mutant definitions (a no-op edit and two wrong match counts), not of the guards, and they were corrected. Process: one mutant at a time on a copy in a temporary directory; the three guard modules decide.
- Kill soak in the sandbox: 15 iterations, seed 20261128, inside `test_kill_soak_small.py`; the number of killed iterations varies with timing and the test asserts only that the soak held.
- At the card P3.1-7 (documentation sync; no product code changed; CPython 3.11.18, SQLite 3.46.1, `-B -W error`): processing tests (`tests/sbprocessing`, verbose) `Ran 836 tests in 83.760s`, `OK (skipped=7)`, exit status 0; whole suite `Ran 3303 tests in 322.014s`, `OK (skipped=28)`, exit status 0. The 17 tests more than at the card P3.1-6 (819 and 3286) are the new guards of `test_evidence_doc.py`. The host rows of section 3 were taken before this card, so their counts do not include these tests. The numbers are those of the last complete run before this bullet was written; the bullet changes no test count.

## 3. Host receipt (card `t_e84d6518`, run 2, comment 544)

Source: the completion and comment 544 of the host card `t_e84d6518`, run 2, made after the fix card `t_645c76b4`; nothing here
comes from anywhere else. Host facts from the receipt: Linux 6.8.0-147-generic x86_64; temp-dir file system ext2/ext3; date
2026-11-28, 17:42Z to 18:21Z; a copy of the worktree, never the worktree itself; `tripwire_runner_p31.py` of the copy has the
sha256 `308c77b2acec8664139650369ec55cb1ea49bc04d27c49aeadda05060e55c343`; the runbook was used unchanged, with its default
TMPDIR of 63 characters. Interpreter A: CPython 3.12.3 (system python3, SQLite 3.45.1, no pip, no setuptools). Interpreter B:
CPython 3.14.9 (uv-managed, SQLite 3.53.1, pip present, no setuptools). Receipt row `baseline`: `sha256sum --quiet -c
docs/lifecycle/P1_BASELINE.sha256` on the copy, exit 0, silent. The long-TMPDIR row runs `test_no_network_no_llm.py` and
`test_audit_tripwire_p31.py` alone (receipt order: 21 OK, then 40 OK). Run 1 of the same card (a different folder, kept
unchanged) FAILED on one P3.1 test, `test_an_injected_socket_a_subprocess_a_spawn_and_os_system_are_each_found`
(`'socket.connect' not found in ['socket.__new__']`, identical on A and B); the fix card `t_645c76b4` changed the runner and
the test, and run 2 below is the re-run: its failures and errors are 0 everywhere. Run 2 replaces no row of run 1; it follows it.

| row | verdict | counts | receipt line |
|---|---|---|---|
| CPython 3.12.3: processing tests, -W error | PASS | Ran 811, OK, skipped 8, failures 0, errors 0 | comment 544 `t_e84d6518`; summary sha256 f5e142d4654a; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.12.3: whole suite, -W error | PASS | Ran 3266, OK, skipped 129, failures 0, errors 0 | comment 544 `t_e84d6518`; summary sha256 e0dee534f8ff; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.12.3: whole suite, -v | PASS | Ran 3266, OK, skipped 129 | comment 544 `t_e84d6518`; summary sha256 c862ac499fd8; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.12.3: long TMPDIR (166 chars), two modules | PASS | 21 OK + 40 OK, skipped 0 | comment 544 `t_e84d6518`; summary sha256 75b4837212c7 and 7381ff304e07; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.12.3: kill soak, seed 20261128, 300 iterations | PASS | killed 123, completed 177, states valid 300, ok | comment 544 `t_e84d6518`; full summary sha256 4fe197d97e4a; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.12.3: kill soak, seed 7, 300 iterations | PASS | killed 130, completed 170, states valid 300, ok | comment 544 `t_e84d6518`; full summary sha256 300eabba5137; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.14.9 (uv-managed): processing tests, -W error | PASS | Ran 811, OK, skipped 8 | comment 544 `t_e84d6518`; summary sha256 46148508d023; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.14.9 (uv-managed): whole suite, -W error | PASS | Ran 3266, OK, skipped 125, failures 0, errors 0 | comment 544 `t_e84d6518`; summary sha256 1e56273b43ff; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.14.9 (uv-managed): whole suite, -v | PASS | Ran 3266, OK, skipped 125 | comment 544 `t_e84d6518`; summary sha256 ae109d9a05c1; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.14.9 (uv-managed): long TMPDIR (166 chars), two modules | PASS | 21 OK + 40 OK | comment 544 `t_e84d6518`; the receipt gives the same hashes as for CPython 3.12.3; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.14.9 (uv-managed): kill soak, seed 20261128, 300 iterations | PASS | killed 125, completed 175, states valid 300, ok | comment 544 `t_e84d6518`; full summary sha256 b253ff14aed9; one interpreter x Linux x86_64 row; no support claim |
| CPython 3.14.9 (uv-managed): kill soak, seed 7, 300 iterations | PASS | killed 129, completed 171, states valid 300, ok | comment 544 `t_e84d6518`; full summary sha256 e8046b74ccac; one interpreter x Linux x86_64 row; no support claim |
| Real read-only mount | NOT RUN | none | comment 544 `t_e84d6518`: the only local image holds CPython 3.11.18 (below 3.12); no other image, no existing read-only mount; pull, build, sudo and mount not allowed |
| CPython 3.13 on Linux | NOT RUN | none | comment 544 `t_e84d6518`: no CPython 3.13 interpreter on the host |
| macOS arm64 | NOT RUN | none | comment 544 `t_e84d6518`: NOT RUN (no runner); not reachable from the host |
| Power loss | NOT RUN | none | comment 544 `t_e84d6518`: no evidence exists in this phase |

Notes quoted from the receipt. Skips of the processing run (8, the same on A and B): 4 installer and packaging tests (A: pip 22.3
or newer and setuptools missing; B: setuptools missing), 3 `HostReadOnlyMountTest` tests (`host operator must provide a real
read-only mount`), 1 foreign-owner test (`this process may not change an owner`). Skips of the whole suite: A 129 = 110 pip or
setuptools missing + 6 pip 22.3 or newer missing + 8 read-only mount + 2 strict-production-entry host gate + 1 permission bits +
1 old-interpreter message + 1 owner; B 125 = 110 setuptools missing + 8 read-only mount + 2 `PurePath.as_uri` deprecated from
CPython 3.14 + 2 host gate + 1 permission bits + 1 old-interpreter message + 1 owner. No failure of a missing toolchain was
reported; those tests skip. The soak summaries of the receipt state `ok` and the counts above; the receipt comment does not quote
`final_equals_reference`, so this table does not either. The interpreter inside the Hermes home (also CPython 3.14.9) was not
run, by the rule of the run.

## 4. What this evidence does not show

- macOS arm64: NOT RUN (no runner). Nothing here says how any of this behaves on macOS, and the `F_FULLFSYNC` path is never exercised.
- Other CPython rows: only CPython 3.12.3 and the uv-managed 3.14.9 ran, each on Linux x86_64 and a temp dir on ext2/ext3. CPython 3.13 on Linux is NOT RUN (no interpreter). Another operating system, architecture or file system is not covered, and each PASS above is one interpreter x Linux x86_64 row, not a statement about CPython 3.12 or newer in general.
- Power loss: NOT RUN. The kill soak ends processes with SIGKILL; process death is not power loss.
- A real read-only mount: NOT RUN (the receipt had no interpreter of 3.12 or newer inside the only local image). The three `HostReadOnlyMountTest` tests were skipped on both interpreters, so the source-stays-read-only claim has sandbox evidence only.
- The installer and packaging tests (4 of the processing run) were skipped on the host for a missing toolchain; the packaging neutrality row is sandbox evidence only.
- The counts differ between the sandbox (CPython 3.11.18: processing tests 819, whole suite 3286) and the host rows (processing tests 811, whole suite 3266, on both host interpreters). Card `t_6dad261b` read the `whole -v` receipt logs of CPython 3.12.3 and CPython 3.14.9 and reports PARTIAL. Both logs have 3266 test lines plus one `setUpClass` skip line, and the same 175 test modules as the sandbox table; only two modules differ, identically on both interpreters. `lifecycle.test_lifecycle_gate_end_to_end`: host 7, sandbox 19 (12 fewer). Both logs carry the line `setUpClass (lifecycle.test_lifecycle_gate_end_to_end.SandboxEndToEndTest) ... skipped '<reason>'` (CPython 3.12.3: `pip >=22.3 not available for this interpreter; setuptools >=61 (and wheel when setuptools <70.1) not available for this interpreter (the offline wheel build and the real installer need it)`; CPython 3.14.9: `setuptools >=61 (and wheel when setuptools <70.1) not available for this interpreter (the offline wheel build and the real installer need it)`), the class has no test line, and its size of 12 is inferred from 19 - 7, not read from a log. `sbprocessing.test_evidence_doc`: host 30, sandbox 38 (8 fewer). No skip, `setUpClass`, error or import line concerns this module in either log, so these 8 are NOT explained by the logs, and this document offers no cause. 12 + 8 = 20 = 3286 - 3266, and the 8 are the whole processing difference (819 - 811). This was read from the receipt logs by card `t_6dad261b` and nothing else; a count is not evidence about another interpreter, and there is no support claim.
- Anything about P3.2-P3.5: not released, not run, not claimed.
- Support or release: no support claim, no release claim, no acceptance claim. The receipt statement stands: a PASS is evidence for one interpreter x OS x arch row only.
