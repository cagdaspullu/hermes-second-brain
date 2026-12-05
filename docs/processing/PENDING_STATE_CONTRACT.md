# P3.1 pending-state contract (design decided 2026-11-28; implementation record in section 15)

Status: design decided 2026-11-28; implemented in P3.1 as recorded in section 15 (sandbox evidence on CPython 3.11.18, plus the Linux x86_64 host receipt of card t_e84d6518 run 2 for CPython 3.12.3 and 3.14.9, one interpreter x Linux x86_64 row each; no support claim, no release claim).

## 1. Purpose, scope, non-goals

P3.1 defines and implements the source fingerprint and the pending-state contract of the optional processing module.
Acceptance (backlog): a changed source re-enters pending; the state can be rebuilt and recovered as specified.

Not in P3.1 (not released): report generation or any output-root write (P3.2), validation, ACK and receipts (P3.3), the retry/recovery suite (P3.4), any scheduler (P3.5), a CLI, a JSON contract, an LLM, any network use. No support claim, no release claim.

## 2. Placement (D-P31-1)

- New top-level package `processing/sb_processing/`, a sibling of `installer/`. Standard library only.
- It is NOT under `src/` (the wheel is built from `src/` only, and the P1 capability scan covers `src/hermes_second_brain` only), NOT in `installer/`, NOT in the wheel, NOT in the installer zipapp. No console script, no `__main__`, no CLI.
- Layers, same rules as AD-1: `domain/` (pure, no I/O), `usecases/` (ports and use cases, no I/O), `adapters/` (the only I/O), `composition.py` (the only module that imports adapters).
- P1 reuse: `domain/` and `usecases/` may import `hermes_second_brain.domain.*` and `hermes_second_brain.usecases.*` (config value objects, `scan_source`, `ScanEntry`/`ScanError`, `SourcePath`, ports). Only `composition.py` and `adapters/` may import P1 adapters. No P1 file is edited.
- Tests: `tests/sbprocessing/` (new). Its `__init__.py` puts `<repo>/processing` on `sys.path`, exactly like `tests/lifecycle/__init__.py` does for `installer/`. The documented test command does not change.
- Documents: `docs/processing/` (new). No existing document is edited.

## 3. Fingerprint (D-P31-2)

`Fingerprint(source_path, sha256)`: `source_path` is the P1 source path (root-relative, POSIX, each component NFC, AD-5); `sha256` is the lowercase hex SHA-256 of the raw file bytes. Both are exactly what the P1 scan produces (`ScanEntry`). Size, mtime, inode and ctime are never part of the identity (`size_bytes` is stored for information only). A rename is a disappearance plus a new path. Equal content at two paths stays two records. A fingerprint of the same tree equals the `(path, sha256)` rows of the P1 index.

## 4. State model (D-P31-3)

A record per note path. Statuses (`NoteStatus` values): `pending`, `done`, `blocked`, `missing`.

| status | `sha256` (observed now) | `size_bytes` | `done_sha256` | `reason` |
|---|---|---|---|---|
| pending | set | set | null | null |
| done | set | set | equal to `sha256` | null |
| blocked | null | null | null or set | one of the P1 scan error reasons: `unreadable`, `not_utf8`, `too_large`, `has_nul`, `bad_name` |
| missing | null | null | null or set | null |

`done_sha256` is the fingerprint hash that was settled by `mark_done`. It is kept while a note is blocked or missing, and cleared the moment the note is observed with different bytes. State object: `schema_version` 1, `root_id` (sha256 hex of the canonical source root exactly as the P1 index builds `meta.root_id`; the absolute path is never stored), `generation` (integer, starts at 1, +1 on every committed change), `records` sorted by the UTF-8 bytes of `source_path`. No clock, no timestamp and no random value is stored: the same source and the same history give byte-identical state.

## 5. Transitions (D-P31-4)

`reconcile(state, scan)` is a pure function. Per note path, observation = READABLE(sha, size) | BLOCKED(reason) | ABSENT (present in state, not in the scan). Previous status on the left:

| previous | READABLE | BLOCKED(reason) | ABSENT |
|---|---|---|---|
| none | pending | blocked, done_sha256 null | n/a |
| pending | pending (hash/size updated) | blocked, done_sha256 null | missing, done_sha256 null |
| done | same hash as done_sha256: done; else pending and done_sha256 cleared | blocked, done_sha256 kept | missing, done_sha256 kept |
| blocked | done_sha256 set and equal: done; else pending and done_sha256 cleared | blocked(new reason), done_sha256 kept | missing, done_sha256 kept |
| missing | done_sha256 set and equal: done; else pending and done_sha256 cleared | blocked, done_sha256 kept | missing |

Rules: nothing is ever deleted from the state in P3.1 (no pruning; an unmounted or empty source therefore turns records into `missing`, it cannot erase `done` facts). Reconciling an unchanged observation changes nothing and writes nothing (no new generation, no temp file). A changed `done` note ALWAYS becomes `pending` (acceptance). Content that reverts to older bytes after a change is `pending`, not `done` (conservative: re-processing is the safe direction).

`mark_done(path, sha256)` (pure transition + use case; its only production caller will be P3.3, which is not released): the record must exist (`UNKNOWN_NOTE`), be `pending` (`NOT_PENDING`) and hold exactly that `sha256` (`STALE_FINGERPRINT`); then it becomes `done` with `done_sha256 = sha256`. It is NOT an ACK: no validation, no receipt, no output, no source read. It does not scan.

## 6. Persistence (D-P31-5)

Location: `<state.dir>/processing/` (state dir from the P1 config, AD-3; never inside the source root). Contents: `state.json` (current generation), `state.prev.json` (previous generation), `lock`, `quarantine/` (corrupt files moved aside; the code never deletes them), temporary files `.state-*.tmp`.

`state.json` is one JSON object, key order fixed by construction: `schema_version`, `kind` (`"second-brain-processing-state"`), `root_id`, `generation`, `records` (each: `source_path`, `status`, `sha256`, `size_bytes`, `done_sha256`, `reason`), `content_sha256` (sha256 hex of the canonical encoding of the object WITHOUT this key). Canonical encoding: `json.dumps(obj, ensure_ascii=True, separators=(",", ":"))` plus one `\n`, UTF-8. Strict decoding: duplicate keys, unknown or missing keys, `NaN`/`Infinity`, wrong types (`type(v) is int`, `type(v) is str`), a wrong `content_sha256`, an invalid source path (absolute, `.`/`..`, not NFC, empty component), records not sorted or duplicated, a status that violates the table in section 4, a trailing garbage byte: all are `STATE_CORRUPT`. Limits: `MAX_STATE_BYTES` 64 MiB (read at most MAX+1), `MAX_RECORDS` 500,000 (`STATE_TOO_LARGE`). `schema_version` other than 1 or another `kind`: `STATE_UNSUPPORTED` (never migrated, never overwritten). `root_id` different from the current root: `STATE_ROOT_MISMATCH`.

Modes: `<state.dir>/processing` 0700, files 0600. Adapter safety: the directory must be a real directory (lstat, not a symlink), owned by the effective user and not group/other writable; files are opened with `O_NOFOLLOW` and must be regular files (`fstat`); anything else is `STATE_UNSAFE` and nothing is written. Non-POSIX systems: refuse (`STATE_UNSAFE`). The directory and files are created only when something must be written; `show` and every failing load create nothing.

## 7. Commit protocol and crash safety (D-P31-6)

All mutating operations hold the lock for the whole load -> decide -> write sequence. A write of generation g+1:

1. read and validate the current `state.json` (g); if it is valid, write its exact bytes to a temp file in the same directory (0600), fsync it, `os.replace` it onto `state.prev.json`, fsync the directory;
2. write the new bytes to a temp file, fsync it, `os.replace` onto `state.json` (THE COMMIT POINT), fsync the directory. The fsync of a file uses the same platform routine as the installer's durable writer (macOS `F_FULLFSYNC` where the installer uses it). Directory fsync, as built: the errnos the installer tolerates (`EINVAL`, `ENOTSUP`, `EOPNOTSUPP`) are tolerated; a failing directory fsync after the PREVIOUS-generation replace (step 1) is `STATE_IO` and nothing is committed; after the COMMIT replace (step 2) it is not raised, because the new state already stands, and `CommitResult.directory_synced` is False; any other failing directory fsync (directory creation, quarantine, removal of temporary files) is `STATE_IO`; a restore from the previous generation reports it like a commit.

Fixed crash-point names (used by tests; each is a hard process death with no cleanup): `after_lock`, `before_prev_replace`, `after_prev_replace`, `after_state_temp_written`, `after_commit_replace`, `after_commit_dirsync`. Required outcome after ANY single crash plus `recover`: `state.json` is exactly generation g or exactly generation g+1 (both valid, `content_sha256` correct), never a mixture; `state.prev.json` is valid or absent; temp files are gone after `recover`; a following `refresh` of the same source converges to byte-identical `state.json` as an uninterrupted run. Power loss, not only process death, is NOT RUN in the sandbox (no evidence is claimed for it).

## 8. Load, recovery and rebuild (D-P31-7)

- `refresh`: load `state.json`. Valid: use it. Absent (and no `state.prev.json`): start from the empty state. Invalid state: `STATE_CORRUPT`, `STATE_UNSUPPORTED`, `STATE_ROOT_MISMATCH` or `STATE_TOO_LARGE` -> FAIL CLOSED, write nothing, say which error and that `recover` or `rebuild` is the way forward; `STATE_UNSAFE` -> FAIL CLOSED, write nothing, say which error, and carry NO `recover`/`rebuild` hint (an unsafe processing directory or file is not repaired by either; the operator makes the path safe). `refresh` never repairs silently. A `state.json` that is missing while a valid `state.prev.json` exists is `STATE_CORRUPT` too (a crash cannot produce it with the protocol above, so it is evidence of outside interference).
- `recover` (explicit; never reads the source, never changes a valid current state): (a) remove orphan temp files that match `.state-*.tmp` and are regular files (never anything else); (b) if `state.json` is valid: action `none`; (c) else if `state.prev.json` is valid: move the invalid `state.json` (if any) to `quarantine/`, then restore the previous generation to `state.json` with the normal durable write; action `restored_from_previous`; (d) else move every invalid file to `quarantine/`; action `rebuilt_empty` (no `state.json` remains, the next `refresh` builds a fresh state in which every readable note is `pending`); nothing exists at all: action `absent`. A restored previous generation can lack transitions of the lost generation; the next `refresh` re-derives them from the source, and anything that was `done` only in the lost generation becomes `pending` again (the safe direction). Recovery returns a report: `action`, the quarantined names, the removed temp names.
- `rebuild` (explicit reset, even if the current state is valid): under the lock, move `state.prev.json` FIRST and then `state.json` to `quarantine/` (this order matters: a crash between the two moves must leave a valid `state.json` and no previous generation, never a previous generation without a current one), fsync the directory after each move, then run a `refresh` from the empty state: generation 1, every readable note `pending`, every scan error `blocked`. Rebuilding an unchanged tree twice gives byte-identical `state.json`.
- Quarantine file names: `state-<n>.json`, `prev-<n>.json`, with `n` the smallest unused positive integer (no clock). Quarantining uses `os.rename` inside the same directory tree after checking the target is absent, under the lock.
- Known limit, written in the contract: until P3.3 defines receipts, `done` facts exist only in this state. A state lost in both generations resets every note to `pending`. That is the safe direction (re-processing, never a false `done`); P3.2/P3.3 must make reprocessing idempotent. Receipt-based rebuild is reserved for P3.3 and is not implemented.

## 9. Locking (D-P31-8)

`fcntl.flock(LOCK_EX | LOCK_NB)` on `<processing>/lock` (created 0600, opened with `O_NOFOLLOW`). Contention is `STATE_LOCKED` at once; there is no waiting and no retry. The OS releases the lock when the process dies, so a crash leaves no stale lock. `show` takes no lock and creates nothing (an atomic replace gives it a consistent view).

## 10. Ownership (D-P31-9)

The directory `<state.dir>/processing/` belongs to the existing user-owned class `$XDG_STATE_HOME/second-brain/**` of the P2 ownership table (D4): created and changed only by this module, never by the installer. The installer never reads, lists, writes, removes, hashes or chmods it; reinstall, upgrade, rollback and uninstall leave it as it is; no flag purges it. `sb_processing` writes only inside `<state.dir>/processing/` (and creates `<state.dir>` with 0700 when it must). It never writes `<state.dir>/index/`, the source root, the config file, or any output location (there is none in P3.1).

## 11. Source stays read-only, no network (D-P31-10)

The only access to the source tree is the P1 read-only source-tree adapter through the P1 `scan_source` use case. The source tree must be byte-identical (listing, file types, sha256, mtimes, modes) before and after `refresh`, `recover`, `rebuild` and `show`, on normal and hostile trees. Scans of `sb_processing` forbid network modules, subprocess/exec, ctypes, and any write-capable call outside the one state-store adapter module (each allow-listed by function and reason, stale entries fail). No LLM, no model, no network. Real read-only mount behaviour is NOT RUN in the sandbox.

## 12. Errors (D-P31-11)

`ProcessingError(code, message)` with `ProcessingErrorCode`: `STATE_CORRUPT`, `STATE_UNSUPPORTED`, `STATE_ROOT_MISMATCH`, `STATE_LOCKED`, `STATE_UNSAFE`, `STATE_TOO_LARGE`, `STATE_IO` (any other OSError on the state, with `errno` name only), `UNKNOWN_NOTE`, `NOT_PENDING`, `STALE_FINGERPRINT`. P1 `SecondBrainError` (config invalid, source root unreadable, I/O) passes through unchanged and changes no state. Messages never contain note content, environment values or the absolute source root; paths inside the state dir may appear. Any failure before the commit point leaves the previous generation in place; the commit point is a single atomic replace.

## 13. Library surface (D-P31-12)

Names are binding so later cards find them: `sb_processing.domain.fingerprint.Fingerprint`; `sb_processing.domain.state` (`NoteStatus`, `NoteRecord`, `ProcessingState`, `empty_state(root_id)`, `with_done`); `sb_processing.domain.reconcile.reconcile` returning `Reconciled(state, transitions)` with `Transition(source_path, before, after)`; `sb_processing.domain.codec` (`encode_state`, `decode_state`); `sb_processing.domain.errors`; `sb_processing.usecases.ports` (`StateStore`; its `exclusive()` context manager is the lock and yields a `StateSession`); use cases `RefreshState`, `RecoverState`, `RebuildState`, `ShowState`, `MarkDone`; `sb_processing.adapters.state_store.FileStateStore`; `sb_processing.composition.build_processing(environment=None)` returning an object with `refresh(config_path)`, `recover(config_path)`, `rebuild(config_path)`, `show(config_path)`, `mark_done(config_path, source_path, sha256)`. `config_path` resolves like P1 (AD-3). The test-only driver `tests/sbprocessing/state_runner.py` (not shipped, like `tests/lifecycle/installer_test_runner.py`) offers subprocess entry points for crash and lock tests. No product CLI.

## 14. Evidence rules and non-claims

Sandbox evidence is CPython 3.11.18 / SQLite 3.46.1 only. Any statement about CPython 3.12+, macOS, a real read-only mount, power loss or a real host needs its own run; until then it is NOT RUN. No support claim, no release claim, no claim about P3.2-P3.5.

## 15. Implementation record

Recorded by card P3.1-5 on 2026-11-28 for the worktree as it stood after cards P3.1-0 to P3.1-4b. "Implemented" means: the sandbox tests named below pass on CPython 3.11.18 / SQLite 3.46.1 under `-W error`. That is not a host result, not a support claim and not a release claim (section 14 applies). The code and this document are tied together by `tests/sbprocessing/test_contract_matches_code.py` and `tests/sbprocessing/test_contract_doc.py`.

### 15.1 Status of every section

| section | status | proven by (all under `tests/sbprocessing/`) |
|---|---|---|
| 1 Purpose, scope, non-goals | implemented | `test_acceptance_p31.py`, `test_packaging_neutrality.py` |
| 2 Placement | implemented | `test_placement_rules.py`, `test_layers.py`, `test_packaging_neutrality.py` |
| 3 Fingerprint | implemented | `test_domain_fingerprint.py`, `test_fingerprint_matches_index.py` |
| 4 State model | implemented | `test_domain_state.py`, `test_domain_codec.py` |
| 5 Transitions | implemented | `test_domain_reconcile.py`, `test_usecase_show_mark_done.py`, `test_usecase_refresh.py`, `test_contract_matches_code.py` |
| 6 Persistence | implemented | `test_domain_codec.py`, `test_adapter_state_store_read.py`, `test_adapter_state_store_safety.py`, `test_adapter_state_store_commit.py` |
| 7 Commit protocol and crash safety | implemented (process death only) | `test_adapter_state_store_commit.py`, `test_adapter_state_store_faults.py`, `test_crash_matrix.py`, `test_real_sigkill.py`, `test_kill_soak_small.py`, `test_runner_contract.py` |
| 8 Load, recovery and rebuild | implemented | `test_usecase_refresh.py`, `test_usecase_recover.py`, `test_usecase_rebuild.py`, `test_acceptance_p31.py`, `test_crash_matrix.py` |
| 9 Locking | implemented | `test_adapter_state_store_lock.py`, `test_lock_across_processes.py` |
| 10 Ownership | implemented | `test_installer_never_owns_state.py`, `test_static_capability_scan.py` |
| 11 Source stays read-only, no network | implemented (no real read-only mount run) | `test_source_stays_read_only.py`, `test_audit_tripwire_p31.py`, `test_no_network_no_llm.py`, `test_static_capability_scan.py`, `test_read_only_mount.py` |
| 12 Errors | implemented | `test_domain_errors.py`, `test_adapter_state_store_faults.py`, `test_usecase_refresh.py` |
| 13 Library surface | implemented | `test_contract_matches_code.py`, `test_layers.py`, `test_runner_contract.py` |
| 14 Evidence rules and non-claims | implemented as rules | `test_contract_doc.py`, `test_evidence_doc.py`, `test_read_only_mount.py` |
| 15 Implementation record | this section | `test_contract_matches_code.py`, `test_contract_doc.py` |

### 15.2 Edits made to this document by P3.1-5

- (a) Section 7, the last sentence of step 2, now states the directory fsync as built by card P3.1-2. It said: "a failing directory fsync is an error, not ignored, except where the installer documents the same best-effort exception (reuse the rule, do not invent a new one)". As built: the errnos the installer tolerates (`EINVAL`, `ENOTSUP`, `EOPNOTSUPP`) are tolerated everywhere; a failing directory fsync after the PREVIOUS-generation replace is `STATE_IO` and nothing is committed; after the COMMIT replace it is not raised (the new state stands) and `CommitResult.directory_synced` is False; any other failing directory fsync (directory creation, quarantine, removal of temporary files) is `STATE_IO`; a restore from the previous generation reports it like a commit.
- (b) The title and the status line were updated, and this section was added. Apart from (a), (c) and (d), no binding decision was changed.
- (c) Section 8, the `refresh` bullet, now says: invalid state `STATE_CORRUPT`, `STATE_UNSUPPORTED`, `STATE_ROOT_MISMATCH` or `STATE_TOO_LARGE` -> FAIL CLOSED, write nothing, say which error and that `recover` or `rebuild` is the way forward; `STATE_UNSAFE` -> FAIL CLOSED, write nothing, say which error, and carry NO `recover`/`rebuild` hint. Authorised by the architect ruling t_51cdf1c0 (see 15.3); applied by card P3.1-5b. The code was not changed.
- (d) Section 13 now says `sb_processing.usecases.ports` holds (`StateStore`; its `exclusive()` context manager is the lock and yields a `StateSession`), where it named a separate lock class. Authorised by the same ruling (see 15.3); applied by card P3.1-5b. The code was not changed. Section 15.1 row 8 is plain `implemented`: the former deviation is now the contract.

### 15.3 Names as built

- Architect ruling t_51cdf1c0, section 13 (no lock class). Section 13 used to say that `sb_processing.usecases.ports` holds "`StateStore`, a `StateLock`". No such class was built, and none is added. Section 13 now says: (`StateStore`; its `exclusive()` context manager is the lock and yields a `StateSession`). Reason: the lock is `StateStore.exclusive()`, a context manager that takes the lock (`STATE_LOCKED` at once when it is held) and yields a `StateSession`; the session is what the holder of the lock may do (`read_current`, `read_previous`, `commit`, `restore_previous`, `quarantine`, `remove_temporaries`). The ports module also holds `CommitResult`, `StoreListing`, `CURRENT` and `PREVIOUS`. `tests/sbprocessing/test_contract_matches_code.py` pins this: the old class name may appear in this document only here, as the quoted old text, and it must not exist in the ports.
- Architect ruling t_51cdf1c0, section 8 (`STATE_UNSAFE` has no repair hint). Section 8 used to say: "Invalid in any way (`STATE_CORRUPT`, `STATE_UNSUPPORTED`, `STATE_ROOT_MISMATCH`, `STATE_UNSAFE`): FAIL CLOSED, write nothing, say which error and that `recover` or `rebuild` is the way forward." Section 8 now says: `STATE_CORRUPT`, `STATE_UNSUPPORTED`, `STATE_ROOT_MISMATCH` or `STATE_TOO_LARGE` -> FAIL CLOSED, write nothing, say which error and that `recover` or `rebuild` is the way forward; `STATE_UNSAFE` -> FAIL CLOSED, write nothing, say which error, and carry NO `recover`/`rebuild` hint. Reason: `STATE_UNSAFE` covers an unsafe, linked or foreign-owned processing directory, a forbidden state directory, a non-regular or linked file, and a non-POSIX platform; `recover` and `rebuild` open the same store and fail with the same `STATE_UNSAFE` for the directory-level causes, so a hint would sometimes be wrong. The operator must make the path safe. The behaviour is as built: nothing is written and the error is named (`processing/sb_processing/usecases/refresh_state.py`, `_FAIL_CLOSED_CODES`; `test_usecase_refresh.py` asserts the absence of the hint for `STATE_UNSAFE`). `tests/sbprocessing/test_contract_matches_code.py` pins the code fact, the section 8 wording and this record, and fails if any `docs/processing/*.md` document says that a ruling is pending.
- `Reconciled` has a third field, `changed` (False exactly when the very same state object is returned).
- Use cases take a request object and the `StateStores` port (`open(state_dir, forbidden_roots)`); `composition.build_processing` binds `FileStateStores`. Results are `RefreshResult`, `RecoveryReport` (with `RecoveryAction` values `none`, `restored_from_previous`, `rebuilt_empty`, `absent`), `StateSummary` and `MarkDoneResult`, all in `sb_processing.usecases.requests`.

### 15.4 Limits as built

- `MAX_STATE_BYTES` is 64 MiB (67,108,864 bytes) and `MAX_RECORDS` is 500,000: `encode_state` and `decode_state` refuse more with `STATE_TOO_LARGE`; the store reads at most `MAX_STATE_BYTES` + 1 bytes of a file.
- Modes: the processing directory and `quarantine/` are 0700, every file is 0600.
- Temporary files are named `.state-<16 hex characters>.tmp`; at most 8 random names are tried per file.
- The lock never waits and never retries (`STATE_LOCKED` at once). Quarantine file names are `state-<n>.json` and `prev-<n>.json`, `n` the smallest unused positive integer; nothing in `quarantine/` is ever removed by the code.
- Scan limits (note size, file kinds, hidden names) are those of the P1 scan; this module adds none.

### 15.5 Open items, not done in P3.1

- Pruning of `missing` records: nothing is ever removed from the state.
- Receipt-based rebuild: reserved for P3.3 (not released).
- A CLI: none planned.
- Power-loss evidence: NOT RUN.
- macOS arm64: NOT RUN.
- CPython 3.12.3 and 3.14.9 (Linux x86_64): run (PASS), receipt t_e84d6518 run 2, see P3_1_EVIDENCE.md sections 1 and 3; CPython 3.13 on Linux: NOT RUN (no interpreter on the host); any other interpreter, operating system, architecture: NOT RUN.
- A real read-only mount: NOT RUN.
