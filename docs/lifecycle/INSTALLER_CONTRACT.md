# Installer contract (P2.2, extended in P2.3)

## 1. Status, scope and non-claims

Status: contract of `installer/sb_installer/` as built in P2.2 and P2.3: `install` (fresh install and upgrade through one
code path), `status`, `--dry-run`, the manifest, no-clobber ownership rules, checksum verification and the version gate (P2.2),
and the journal, the backup store, recovery, `rollback`, `uninstall` and `recover` (P2.3, section 12). It restates decisions
D1-D10 of PACKAGING_LIFECYCLE.md as implemented; where this file is more specific, it wins for the code that exists.

Non-claims:

- This document makes no platform support claim.
- This is not a public release.
- This is not a claim of P1 human acceptance.
- The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.

Evidence labels: everything run so far ran on the CPython 3.11.18 sandbox (no git, no network). The sandbox is older
than the package's `Requires-Python >=3.12`, so the shipped CLI refuses it (section 8). The integration tests therefore
run the installer through a test-only entry, `tests/lifecycle/installer_test_runner.py`, that relaxes the environment
policy to 3.11 and adds pip's `--ignore-requires-python` through a constructor argument of the pip adapter. That entry
is not part of `installer/`, is not shipped and is never reachable from the command line. Results are CPython 3.11.18
sandbox evidence only. CPython >=3.12, macOS arm64, the production zipapp entry and a real Hermes host are NOT RUN. The
crash tests simulate process death by raising a `BaseException` at a named crash point, and by ending a real process with
`os._exit(137)` through the test-only runner; there is no power-loss claim.

## 2. Commands and flags

Commands: `install`, `status`, `rollback`, `uninstall` and `recover`. Entry: `python3 -m sb_installer <command> ...` with `<repo>/installer` on `PYTHONPATH` (the release zipapp is P2.4a).
`sb_installer.cli.main(argv, composition=None)` takes an optional composition; the default is the strict production
composition (section 8).

`install --wheel FILE (--sha256 HEX | --checksums SHA256SUMS) [options]`

| Flag | Meaning |
| --- | --- |
| `--wheel FILE` | required; the wheel to install; must be named `hermes_second_brain-<version>-py3-none-any.whl` |
| `--sha256 HEX` | expected sha256 of the wheel (64 hex digits, any case) |
| `--checksums SHA256SUMS` | file in the SHA256SUMS shape that has a line for the wheel's name (and for `SKILL.md`) |
| `--skill-source FILE` | the `SKILL.md` to install; needs `--skill-dir` |
| `--skill-dir DIR` | existing directory that receives `second-brain/SKILL.md`; needs `--skill-source` |
| `--skill-sha256 HEX` | expected sha256 of the skill file; otherwise a `SKILL.md` line of `--checksums` |
| `--no-bin-link` | do not create the `second-brain` symlink in the bin dir |
| `--dry-run` | print the plan and write nothing (section 6) |
| `--prefix DIR` | install root; default `$XDG_DATA_HOME/second-brain`, else `~/.local/share/second-brain` |
| `--bin-dir DIR` | directory of the `second-brain` symlink; default `~/.local/bin` |
| `--json` | print one JSON document on stdout |

`status [--prefix DIR] [--bin-dir DIR] [--json]` reads the manifest and compares it with the disk. It takes no lock, starts
no subprocess and writes nothing.

Rules for the arguments:

- Giving both `--sha256` and `--checksums` is a usage error (exit 2). Giving neither is a refusal (exit 3, `checksum_missing`):
  wheel verification is mandatory.
- `--skill-source` and `--skill-dir` only together; `--skill-sha256` needs both (otherwise `skill_args_incomplete`, exit 2).
  A skill sha256 is mandatory when a skill is installed.
- Relative paths given as `--wheel`, `--checksums`, `--skill-source`, `--skill-dir`, `--prefix` or `--bin-dir` are made
  absolute against the current directory; `~` is never expanded. An `XDG_*` variable that is unset, empty or not
  absolute is ignored.
- There is no flag that relaxes the environment policy, purges user data or selects another interpreter.

`rollback [--prefix DIR] [--dry-run] [--json]`, `uninstall [--prefix DIR] [--dry-run] [--json]` and `recover [--prefix DIR] [--json]`
(P2.3, section 12). They take no `--bin-dir`: the manifest records the bin link. `recover` has no `--dry-run`; `status` and
every `--dry-run` never repair. `rollback` and `uninstall` first run the settle step of section 12.4.

## 3. Output and exit codes

Text is the default. Success and dry-run text goes to stdout; a refusal, usage error or failure goes to stderr. With
`--json`, stdout holds one document (also for errors) with these keys:

- `schema_version`: `1`.
- `command`: `install`, `status`, `rollback`, `uninstall` or `recover`.
- `result`: one of `installed`, `upgraded`, `unchanged`, `rolled_back`, `uninstalled`, `recovered`, `dry_run`, `drift`,
  `refused`, `failed`. `install` produces `installed`, `upgraded`, `unchanged`, `dry_run`, `refused` and `failed`; `status` `unchanged`,
  `drift` and `failed`; `rollback` `rolled_back`, `dry_run`, `refused` and `failed`; `uninstall` `uninstalled`, `unchanged`, `dry_run`,
  `refused` and `failed`; `recover` `recovered`, `unchanged`, `refused` and `failed`.
- `dry_run`: boolean.
- `actions`: list of objects with `op`, `path` and `reason`. For `install` these are the plan actions (section 5); an
  `unchanged` result has none. For `status` they are the findings: `op` is `drift_modified`, `drift_missing`,
  `drift_unmanaged`, `drift_retargeted` or `drift_base_interpreter_missing`.
- `preserved`: list of objects with `path` and `reason`: paths the installer kept because they differ from the manifest.
- `warnings`: list of objects with `code` and `message` (section 4).
- `error`: `null`, or an object with `code` and `message` (section 4).
- `entry_path`: the absolute path of the `second-brain` entry: the bin link when one is managed, else
  `<root>/current/venv/bin/second-brain`; `null` when nothing is installed. PATH itself is never echoed.

A dry run of an already installed wheel reports `unchanged` with `dry_run` true; any other dry run reports `dry_run`.

The output contains paths and counts only: never an environment value, never file contents, never child process output.

| Exit | Meaning |
| --- | --- |
| 0 | success, unchanged, dry run or clean status |
| 2 | usage error |
| 3 | refused: precondition, checksum, no-clobber, drift or lock; nothing changed |
| 4 | failed and the previous state was restored |
| 5 | inconsistent state: run `recover`; `status` and every `--dry-run` report it while a journal exists; a mutating command repairs first and reports it only when it cannot |
| 6 | `status` found drift |

## 4. Error and warning codes

Errors, with the exit code each one produces. A code whose exit is 2 or 3 means nothing was changed (a run that stopped
after the lock reports the state it restored).

| Code | Exit | Meaning |
| --- | --- | --- |
| `usage_error` | 2 | unknown command or flag, missing `--wheel`, both `--sha256` and `--checksums` |
| `skill_args_incomplete` | 2 | `--skill-source` and `--skill-dir` not given together |
| `unsupported_platform` | 3 | not a POSIX system |
| `unsupported_python` | 3 | CPython older than the policy minimum (3.12 in production) |
| `no_interpreter` | 3 | `sys.executable` is empty |
| `pip_missing` | 3 | pip is not available for the running interpreter |
| `pip_too_old` | 3 | pip older than 22.3 |
| `path_invalid` | 3 | a directory option (`--prefix`, `--bin-dir`, `--skill-dir`) is relative, empty or starts with `~` (never resolved against the working directory), or a path holds a NUL byte or is not valid UTF-8 |
| `wheel_not_found` | 3 | the wheel cannot be read |
| `wheel_name_invalid` | 3 | the file name is not `hermes_second_brain-<version>-py3-none-any.whl` |
| `checksum_missing` | 3 | neither `--sha256` nor `--checksums` |
| `checksum_invalid` | 3 | a `--sha256` or `--skill-sha256` value is not 64 hex digits |
| `checksum_mismatch` | 3 | the wheel's sha256 differs from the expected value (also if it changes while being staged) |
| `checksums_malformed` | 3 | the checksums file is not in the SHA256SUMS shape |
| `checksums_unreadable` | 3 | the checksums file cannot be read |
| `checksum_entry_missing` | 3 | the checksums file has no line for the wheel's name |
| `skill_checksum_missing` | 3 | a skill was requested without `--skill-sha256` or a `SKILL.md` line |
| `skill_checksum_mismatch` | 3 | the skill source differs from the expected sha256 |
| `skill_source_invalid` | 3 | the skill source cannot be read or is larger than 1 MiB |
| `skill_dir_invalid` | 3 | the skill dir is missing, a symlink, `/`, the install root, the config dir or the state dir (or inside one), or `<dir>/second-brain` is not a plain directory |
| `skill_target_foreign` | 3 | `<dir>/second-brain/SKILL.md` exists and the manifest does not own it |
| `bin_dir_invalid` | 3 | the bin dir does not exist, or (when a bin link is requested) it is, or after resolving links lies inside, the install root, the config dir or the state dir, or its link path (`second-brain` in it) would be, or lie inside, one of them (for example `--bin-dir` is the parent of an absent config dir); `install --dry-run` refuses it too, and `status`, `rollback`, `uninstall` and `recover` apply the same predicate to the manifest's bin link (`manifest_invalid`), so an accepted install is never refused afterwards |
| `bin_target_foreign` | 3 | `<bin-dir>/second-brain` exists and the manifest does not own it |
| `root_invalid` | 3 | the root (or a parent) is not a plain directory, `tmp`, `versions` or `lock` is not a plain entry, or `current` exists without a manifest (with a manifest, a changed `current` is `drift_present`) |
| `root_overlaps_user_data` | 3 | the root is, lies inside or contains the config dir or the state dir (compared by realpath, before anything is listed; a dry run refuses the same way) |
| `root_not_dedicated` | 3 | an existing root without `manifest.json` holds an entry that is not `lock`, `tmp`, `versions` or `backups`, or `tmp/`, `backups/` or `versions/` holds an entry that is not a directory named like a transaction id or a version id; the message names the first such path relative to the root (a dry run refuses the same way) |
| `bad_version_id` | 3 | the version id has characters outside `[0-9a-z._+-]`, or collides case-insensitively with an existing `versions/` entry |
| `version_already_retained` | 3 | the wheel is the retained previous version |
| `orphan_version_dir` | 3 | `versions/<id>` exists and the manifest does not list it |
| `drift_present` | 3 | the manifest and the disk differ; any wheel is refused until `status` is read |
| `options_changed` | 3 | see section 10 |
| `manifest_invalid` | 3 | `manifest.json` is unreadable, too large or fails validation |
| `lock_busy` | 3 | another installer holds the lock; also what `install` and `upgrade` answer when a failure before the lock is race-sensitive and the lock is held (section 11.2) |
| `state_changed` | 3 | the installation changed between the preflight and the lock; also the install root appeared while `install` or `upgrade` was creating it (section 11.2) |
| `io_error` | 3 | an unexpected I/O error while reading the state; nothing was changed; the message names the exception class only |
| `build_failed` | 4 | creating the venv or pip failed or timed out |
| `verify_failed` | 4 | the new CLI did not report the wheel's version or `doctor --json` failed |
| `step_failed` | 4 | an unexpected error in a step; the message names the exception class only |
| `no_rollback_target` | 3 | `rollback` found no retained previous version, or no backup that describes the step back (a second rollback, a single install, nothing installed) |
| `backup_invalid` | 3 | a backup item differs from its `backup.json`, `backup.json` is unreadable or has the wrong shape, more than one backup qualifies as the rollback target, or the backed-up manifest disagrees with the retained version; nothing was changed |
| `journal_present` | 5 | `journal.json` exists: `status` and every `--dry-run` report it; run `recover` |
| `journal_invalid` | 5 | `journal.json` is unreadable or fails validation (section 12.2), or the manifest belongs to neither side of it; nothing is deleted |
| `inconsistent_state` | 5 | an undo step failed, a recovery step stopped, or an uninstall that had started deleting cannot continue; run `recover` |

Warnings (`warnings[].code`):

| Code | Meaning |
| --- | --- |
| `bin_dir_not_on_path` | the bin dir is not on PATH; call the entry path directly |
| `skill_installed_not_proof_of_host_loading` | the skill file is installed; that does not prove any host loaded it |
| `not_installed` | `status` found no manifest |
| `cleanup_incomplete` | a step after the commit (fsync of the root, journal update or removal, staging removal, pruning, backup retention) failed; the new state is complete and the next command finishes the cleanup |
| `recovered_interrupted_transaction` | a mutating command repaired an interrupted transaction before it ran |

## 5. Plan and action vocabulary

An install plan is an ordered tuple of immutable actions (`op`, `path`, `reason`) computed by a pure function from the
facts found in the preflight. The same facts give the same plan, a dry run prints it and a real run executes and reports
exactly it (the transaction id in `tmp/<txn-id>` is the only run-unique token).

| Op | Meaning |
| --- | --- |
| `create_dir` | create a missing parent of the root, the root (0700), `tmp/` (0700), `versions/` or `<skill-dir>/second-brain` |
| `acquire_lock` | create `<root>/lock` if absent and take an exclusive flock |
| `stage_wheel` | private 0600 copy of the checksum-verified wheel, hashed again, plus `requirements.txt` |
| `build_venv` | `venv --without-pip` in place at `versions/<id>/venv` |
| `pip_install` | install the staged wheel with pip |
| `verify_version` | the new CLI must report the wheel's version and `doctor --json` must exit 0 |
| `write_skill` | temp file plus replace of `<skill-dir>/second-brain/SKILL.md` |
| `link_bin` | first creation of the bin symlink (an owned link is never replaced) |
| `swap_current` | point `current` at the new version |
| `write_manifest` | atomic replace of `manifest.json` (the commit point) |
| `cleanup_staging` | remove `tmp/<txn-id>` |
| `prune_version` | remove the version before the previous one, if it still matches the manifest (rollback: the version rolled back from) |
| `restore_skill` | rollback or recovery: put back the previous `SKILL.md` |
| `remove_skill` | remove `SKILL.md` (rollback, recovery, uninstall) |
| `remove_dir` | remove an empty directory the installer created (skill directory, `versions/`) |
| `remove_bin` | remove the bin link if it still points at the entry script |
| `restore_bin` | recovery: recreate the bin link of the restored state |
| `remove_current` | remove `current` if it still points where the manifest says |
| `remove_version` | uninstall and recovery: remove the listed files of a version that still match, or a leftover version directory |
| `remove_manifest` | uninstall: remove `manifest.json` (the commit point of the uninstall) |
| `remove_backups`, `remove_tmp` | remove the transaction directories under `backups/` and `tmp/` (and the directory if nothing else is in it) |
| `remove_lock`, `remove_root` | uninstall: remove the lock file while it is held, then the root if it is empty |
| `remove_temp`, `remove_journal` | recovery: remove a temp file named in the journal or found by name, and the journal itself |

Transaction order and the ten named crash points, each reached after the step it names. A `FaultPlan` port (a no-op by
default, never an environment variable or flag) lets a test stop the run there:

1. preflight (read-only, all-or-nothing), then the root is created and the lock taken: `after_lock`
2. the lock is held and the state is re-checked; staging, build and pip: `after_version_built`
3. verification of the new version: `after_verify`
4. journal (section 12.2): `after_journal`
5. backup, then its verification (section 12.3): `after_backup`
6. skill file: `after_skill`
7. bin link: `after_bin`
8. `current` swap: `after_current`
9. manifest commit: `after_manifest`
10. staging removal, pruning, backup retention and, last, the journal: `after_cleanup`

A failure before the commit undoes the switch steps in reverse order in-process, removes the half-built version dir, the staging
dir, the backup and the journal and reports exit 4 (or exit 5 when an undo step itself failed; then the journal and the backup stay
and `recover` finishes the job). A simulated crash is a `BaseException` that
no step catches, so the disk stays exactly as it was at the crash.

## 6. Dry-run semantics

`--dry-run` runs the whole preflight (reads and hashes only) and prints the plan that a real run would execute. It
writes nothing: no mkdir (not even a missing parent of the root), no venv, no temp file, no lock, no subprocess, anywhere.
Tests prove this with a recursive snapshot (path, kind, mode, size, sha256, mtime_ns, inode, link target) before and
after, and with `sys.addaudithook`: zero events for opens with write flags, mkdir, rename, remove, rmdir, symlink,
chmod, shutil, `subprocess.Popen`, exec and posix_spawn. Refusals are reported the same way in a dry run as in a real
run.

## 7. Manifest schema v1

`<root>/manifest.json`, JSON, created mode 0600, written by atomic replace (temp file in the same directory, flush, fsync
of the file, `os.replace`, fsync of the directory). The replace is the commit point. Only `manifest.json`, `journal.json`
and `backup.json` are fsynced; there is no per-file fsync inside venvs. Reading is limited to 5 MiB and 20,000
entries, unknown keys are rejected and every path must be one of: `current`, something under `versions/<id>` of a
retained id, the bin link, or the skill dir and file.

| Key | Meaning |
| --- | --- |
| `schema_version` | `1` |
| `package` | `name` (`hermes-second-brain`) and `version` of the installed wheel |
| `wheel` | `file_name` and `sha256` of the installed wheel |
| `version_id` | `<package version>-<first 12 hex of the wheel sha256>`; the directory name under `versions/` |
| `previous_id` | the retained previous version id, or `null` |
| `pip_version` | pip that installed the wheel (x.y.z) |
| `python_version` | the interpreter that ran the installer (x.y.z) |
| `root` | the install root as given (absolute, not expanded) |
| `root_realpath_at_install` | real path of the root when installed |
| `options` | `bin_link`: `null` or an object with `path`; `skill`: `null` or an object with `dir`, `sha256` and `created_dir` |
| `skill_dir_realpath_at_install` | real path of the skill dir, or `null` |
| `entries` | every managed path, sorted by `path` |

Entry fields: `path` (relative to the root, or absolute for the bin link and the skill dir and file), `kind` (`file`,
`symlink` or `dir`), `mode` (four octal digits; files and dirs), `sha256` (files) and `target` (symlinks: the literal link
string). `__pycache__` directories inside a version dir are derived: they are not listed and never count as drift.
Entries of the current and of the previous version are listed; the version before that is pruned.

## 8. Environment policy

The use cases get an injected policy; the shipped CLI builds the strict one: POSIX and CPython 3.12 or newer. On the 3.11
sandbox the production entry therefore refuses with exit 3 and `unsupported_python` (message names both versions); the
relaxed policy exists only in the test-only runner, never a command line flag. Before any write the installer also checks,
in-process and without a subprocess, that `sys.executable` is set and that the pip of that interpreter is `pip>=22.3`
(`pip_missing`, `pip_too_old`; hint: install pip>=22.3 for this interpreter). pip is never fetched or bootstrapped.

`status` needs only the platform and Python checks.

The CLI sets `os.umask(0o022)` once and restores it in `finally`. Child processes (venv, pip, the verify commands) are
started with argv lists only (never a shell), an explicit timeout (venv 120 s, pip 300 s, each verify command 60 s;
constructor arguments) and an allow-list environment: `PATH`, `LANG` and `LC_ALL` when set, `HOME` and `TMPDIR` pointing at
empty 0700 directories under `<root>/tmp/<txn-id>`, constant `PYTHONDONTWRITEBYTECODE=1`, and for pip the constant
`PIP_CONFIG_FILE` set to the null device. No `XDG_*`, no other `PIP_*` and no other value of the parent is passed, so the
verify run never reads the user's real config or state. The argv are exactly those of PACKAGING_LIFECYCLE.md section 2
(D1). No network module is imported anywhere in `installer/`.

## 9. What is verified before the switch

1. The wheel's sha256 equals `--sha256` or its line in `--checksums`; the file name is the package's wheel name. The
   `--checksums` parser accepts only 64 lowercase hex digits, two spaces, a bare name and LF, one line per name.
2. The skill source's sha256 equals its expected value.
3. Ownership of every target (section 10) and drift of the existing installation; one refusal changes nothing.
4. The wheel is copied to a private copy in the staging dir (mode 0600), the copy is hashed again and only the copy is
   installed; pip also runs with `--require-hashes` against `requirements.txt` (`<dist-name> @ <file URI built by the pure domain function> --hash=sha256:<hex>`).
5. `<new venv>/bin/second-brain --version` prints `second-brain <wheel version>` and `doctor --json` exits 0. Any failure
   aborts before any switch: the half-built version dir and the staging dir are removed, `current`, the bin link, the skill
   file and the manifest are untouched, and the result is `failed` with exit 4.

## 10. Idempotence, upgrade, drift and ownership

- **unchanged:** the installed wheel's sha256 equals the requested one, the requested options are already managed and the
  drift check is clean. The result is `unchanged`, exit 0, with no lock, no subprocess and no write: mtimes and inodes
  are identical afterwards.
- **upgrade:** a different wheel takes the same code path. The new version is built beside the old one; afterwards exactly
  the previous version is kept next to it and the one before is pruned, but only if it still matches the manifest
  (otherwise it is kept and listed under `preserved`).
- **drift_present:** if the drift logic of `status` finds a modified or missing managed file, an unmanaged file in a managed
  directory, a retargeted link, or a venv whose `bin/python` does not resolve, install of any wheel is refused and nothing
  changes. `__pycache__` directories are derived and ignored.
- **orphan_version_dir:** `versions/<id>` exists and the manifest does not list it; `version_already_retained`: the wheel
  is the retained previous version (use `rollback`).
- **options_changed:** the installed wheel is requested again with a bin link or a skill file the installation does not
  manage yet or with a different sha256, or a bin link or skill dir that differs from the managed one. Options only
  ever add or keep: omitting `--skill-source` or passing `--no-bin-link` on a later run keeps what is managed.
- **no-clobber:** the bin link is created only when `<bin-dir>/second-brain` is absent and is never replaced, whatever it
  is, unless the manifest owns it; the skill file is written only when `<dir>/second-brain/SKILL.md` is absent or
  manifest-owned and unmodified. The installer touches nothing else in the skill dir, never lists it and never opens
  another file there. It never replaces a foreign file, directory or link. The root must be new, empty, or an existing installer root;
  it must not be, lie inside or contain the config dir or the state dir.
- **user-owned:** the config dir, the state dir, the Markdown notes and any Hermes home are never read, written, listed or
  chmod-ed; the skill dir must not be, or lie inside, the root, the config dir or the state dir.
- `current` and the bin link are examined with lstat; replacement is a temp link in the same directory plus `os.replace`
  and only when the literal link string equals the manifest value.

## 11. Known limits

- Crash safety was tested by simulating process death at the named crash points; there is no power-loss claim. An
  interrupted transaction is repaired by `recover` or by the settle step of the next mutating command (section 12.4).
- A failed first install leaves the root skeleton (root, `lock`, `tmp/`, `versions/`) and any parent directories that were
  created; the manifest, `current`, the bin link and the skill file are not created. Created parents are never removed.
- A venv depends on the base interpreter that created it; if that interpreter moves or is removed every version dir,
  including the retained previous one, stops working (`drift_base_interpreter_missing`).
- pip records the staged wheel path in `direct_url.json` inside the venv; the file is informational and the staged copy is
  gone after install. The system-wide pip configuration file is not controlled without root (NOT RUN on a host).
- Skill same-name shadowing (a skill of the same name elsewhere) is not detected. A symlink swap is atomic for readers of the
  link itself; opening a file through it can fail rarely and transiently (observed about 1 in 3e5 on ext4).
- Locking on NFS is unknown and makes no claim. The installer serves one user: malicious code of the same user and races
  outside the lock are not defended, except the pre-lock races of `install` and `upgrade` (section 11.2).
- The skill source is limited to 1 MiB and the checksums file to 64 KiB.
- `status` probes an existing lock file read-only (`flock` `LOCK_SH|LOCK_NB`, never creating, truncating or writing it) and then adds the
  warning `transaction_in_progress`; it never takes the lock. The probe holds the shared flock only momentarily, so an installer that
  starts in the same instant can see a spurious `lock_busy` (exit 3, nothing changed); run it again (the pre-lock probe of `install` and `upgrade` has the same trade-off, section 11.2). NOT RUN: CPython >=3.12, macOS (APFS rename, `F_FULLFSYNC`), the production
  zipapp entry and a real read-only mount.

### 11.1 Threat model and limits (P2.3b)

Who is the adversary. The installer serves one user on one machine. It defends that user against mistakes and against hostile
*data*: a wrong or tampered argument, manifest, journal, backup record, wheel name, skill source or skill dir, a planted
symlink or FIFO, a full disk, a second installer process, and a poisoned environment. It does not defend against hostile
*code* that runs as the same user (see "NOT DEFENDED" below). Every defence below is proven by an executable test in
`tests/lifecycle/`; a refusal is exit 2 or 3 with an error code, writes nothing and prints no traceback.

Defended (test module):

- Symlink attacks inside the install root (`test_hostile_symlinks`): a symlinked `versions`, `backups`, `tmp`, `lock`, `current`,
  `manifest.json` or `journal.json`, a retained version dir replaced by a link, and a link swapped in between the preflight and a
  step (FaultPlan hook) are refused or reported as drift by `install`, `status`, `rollback`, `uninstall` and `recover`, and
  never followed or deleted through; a decoy tree outside the root stays byte, mode and mtime identical. A symlink in a *parent* of the prefix is the operator's
  choice and is followed: the prefix is resolved once, both the given and the resolved path are recorded, and a parent link that is later
  retargeted to another directory is refused.
- A tampered manifest (`test_hostile_manifest`): `../` traversal, absolute paths outside the root, bin dir or skill dir, paths in the
  config or state dir, a `current` target outside `versions/`, a bin link that is not `<bin-dir>/second-brain` pointing at
  `<root>/current/venv/bin/second-brain`, a skill dir that is, or lies inside, the root, the config dir or the state dir, wrong
  schema_version, malformed or deeply nested JSON, duplicate paths, modes out of range, more than 20,000 entries or a file over
  5 MiB: every command refuses it with `manifest_invalid`; a path named by the manifest is removed only if it lies in the validated
  root, bin or skill location and still matches by hash or literal link target.
- A tampered journal or backup record (`test_hostile_records`): traversal or absolute paths, a transaction name outside the pattern,
  wrong types, wrong schema_version or more than 1 MiB: `recover` stops with `journal_invalid` (exit 5) or `backup_invalid` (exit 3)
  and deletes nothing; a backed-up SKILL.md is checked against the committed manifest before anything is written back, and a
  backup directory whose `backup.json` is invalid is kept and reported, not swept.
- The skill dir (`test_hostile_skill`): a relative, `..`, symlinked, file, missing, `/`, root, config or state dir is refused; a
  skill dir shaped like a Hermes home (`config.yaml`, `.env`, `auth.json`, `skills/`) is never listed, and no file in it other
  than `<dir>/second-brain/SKILL.md` and its temp name is opened (audit hook); a skill source that is a symlink, directory, FIFO,
  over 1 MiB or not UTF-8 is refused. The installer never reads the Hermes home variable (static scan in `test_hostile_secrets`).
- Concurrency (`test_hostile_concurrency`): a second mutating command while another process holds the flock exits 3 `lock_busy`
  with zero changes at every pause point; `status` stays read-only and reports the transaction; a killed holder frees the lock
  at once and the next command repairs the interrupted transaction; garbage lock content is ignored and overwritten; a lock path
  that is a symlink or directory is refused; four installers started together leave one valid installation. Every wait is bounded.
- Permissions (`test_hostile_permissions`): a read-only prefix or parent, bin dir or skill dir fails cleanly (exit 3 or 4) with no
  half-built version dir, no journal and the previous state intact; umask 077 and 022 give identical manifests and no
  group or world writable managed path; records are 0600 and the skeleton directories 0700. The write-permission tests skip in a
  process that bypasses permission bits (root or CAP_DAC_OVERRIDE, as in the sandbox) and run again in a child with every capability
  dropped (`setpriv`); if `setpriv` is missing the tests are reported as skipped, never as passed.
- Resource faults (`test_hostile_resource_faults`): out of space at the venv build, the backup write and the manifest write, a
  failing pip and a child that times out end with exit 4 and the previous state restored; a backup that no longer matches its hash
  stops the run with `backup_invalid` before the first change; faults after the commit leave the new state with a
  `cleanup_incomplete` warning; a crash before the manifest replace leaves the old manifest valid.
- Secrets and output (`test_hostile_secrets`): canary values of `SB_TEST_SECRET`, `ANTHROPIC_API_KEY`, the Hermes home variable,
  `PIP_INDEX_URL` and `PIP_CONFIG_FILE` and canary file contents never appear in stdout, stderr, JSON, the manifest, the journal, backup
  records or any error; the environment of the venv, pip and verify children is the allowlist and nothing else.
- No network (`test_hostile_no_network`): the installer, pip and the new venv raise no `socket.*` audit event during a full cycle except exactly one tolerated shape, pip's IPv6 loopback
  probe (a stream socket of the platform's own `AF_INET6` created and bound to `::1` port 0; nothing connected, resolved or sent); every other `socket.*` event fails the test. The allowance takes
  `AF_INET6` and `SOCK_STREAM` from the running platform (10 on Linux, 30 on macOS), never a Linux literal. Pip runs with `--no-index --isolated --no-deps`. The positive controls prove the hook can see a socket.
- Arguments (`test_hostile_arguments`): a relative path, an empty value or `~` as a directory option, NUL bytes, non-UTF-8 names, a megabyte-long path,
  option-like or injected wheel names, a FIFO as wheel, unknown flags, a huge argument list, and `--prefix` spellings of the
  config or state dir (trailing slash, `..`, doubled slash, symlink) are refused or normalised into the one real directory; undecodable bytes are shown escaped in text output.
  `BinDirOverlapTest` (same module): a `--bin-dir` that is, or lies inside, the install root, config dir or state dir (also through a symlink)
  is refused by `install` and `install --dry-run` with `bin_dir_invalid`, nothing written; so is the parent of an absent config dir or state dir
  (the link path `second-brain` would be that dir); an accepted bin dir is accepted by every later command.

NOT DEFENDED (limits, not bugs):

- Malicious code running as the same user: it can edit the installer, the manifest and the installed files directly.
- The races between two same-user processes outside the lock, and changes made by a process that ignores the lock; only the checks
  stated in this contract run between a preflight and the step it protects (a swapped link is detected where a step re-checks it).
  `install` and `upgrade` re-check once before the lock (section 11.2); `rollback`, `uninstall` and `recover` have no such re-check.
- A power loss or a crash of the machine: the crash tests simulate process death only; NFS or any other file system with unusual
  lock or rename semantics; a user who edits the managed files and then installs (that is reported as drift, not repaired).
- Same-name shadowing of a skill elsewhere, the system-wide pip configuration file (no root), and the base interpreter being removed.
- Anything the sandbox cannot show: the permission tests prove behaviour only in the capability-dropped child; hostile tests
  prove behaviour in the CPython 3.11.18 sandbox only. NOT RUN: CPython >=3.12, macOS, the production zipapp entry and a real
  read-only mount.

### 11.2 Races before the lock (install and upgrade)

Rule R-PRELOCK: everything `install` and `upgrade` decide before they hold the lock (the settle step, the preflight and the creation of
the install root with its missing parents) is advisory. The lock file lives inside the root, which the preflight must approve before
the root is created, so the lock cannot be taken first; a racing installer can change what was read.

- A pre-lock attempt is race-sensitive when it ends in an error whose code is one of `orphan_version_dir`, `bin_target_foreign`,
  `journal_present`, `journal_invalid`, `drift_present`, `root_invalid`, `root_not_dedicated`, `manifest_invalid`, `options_changed`,
  `state_changed`, `version_already_retained`, `bad_version_id`, `io_error` (the constant `RACE_SENSITIVE` in
  `usecases/install.py`), or when the mkdir of the root or of a missing parent fails with `FileExistsError` (a lost mkdir race).
  `journal_invalid` is in the set because the winner may remove `journal.json` between the loser's check and its read.
- Every other refusal (usage, environment and input codes such as `checksum_mismatch`, `wheel_not_found`, `bin_dir_invalid`,
  `root_overlaps_user_data`, `unsupported_python`) and every other exception (`PermissionError`, out of space) is decided once,
  never probed and never retried: a failed step stays `step_failed` (exit 4) exactly as before.
- On a race-sensitive failure the command probes `<root>/lock` read-only (the probe of `status`; a lock without a probe counts as not
  held). Held: the answer is `lock_busy` (exit 3, nothing else changed; directories the command itself already made stay and are
  listed in `actions`). Not held: the whole pre-lock phase runs once more with a new transaction id.
- At most 2 attempts. The command never waits: no sleep, no poll, no timeout.
- What the first attempt already did is not lost: the directories it made and the repair notices of its settle step
  (`recovered_interrupted_transaction`) reach the report whatever the second attempt ends in (installed, unchanged, `lock_busy` or the
  failure itself), each once.
- A failure of the second attempt is probed again: held is `lock_busy`; not held reports the failure as it is, except a lost mkdir
  race, which is `state_changed` (exit 3) with "the install root appeared while it was being prepared; nothing else was changed; run
  the command again". A lost mkdir race is never exit 4 and never exit 5.
- After the lock is taken the existing re-check against the preflight stays: a loser that gets the lock after the winner finished
  answers `state_changed`, or `unchanged` when the second attempt already saw the finished installation.
- A dry run is excluded: no probe, no second attempt, no lock.
- Trade-off: the probe holds a shared `flock` for microseconds, so an installer that starts in that instant can see a spurious
  `lock_busy` (exit 3, nothing changed); run it again.
- Not covered: `rollback`, `uninstall` and `recover` are not covered by this rule; for them races outside the lock stay a limit.
- Evidence: `test_installer_prelock_race` (deterministic doubles) and `RacingInstallersTest` (real processes), CPython 3.11.18 sandbox
  only. NOT RUN: CPython >=3.12, macOS, a real host.

## 12. Journal, backup, recovery, rollback and uninstall (P2.3)

### 12.1 The protocol as built

`install`, `rollback` and `uninstall` are transactions over the same steps. Order for an install or upgrade (the crash point
named in section 5 is reached after the step it follows):

1. preflight (read-only, all-or-nothing); a mutating command first runs the settle step (12.4) and then repeats the preflight
2. lock (12.9), `after_lock`
3. build `versions/<id>` off to the side, `after_version_built`; verify it, `after_verify`
4. write `journal.json` atomically, `after_journal`
5. copy everything that will change into `backups/<txn-id>/`, `after_backup`; then re-read and re-hash every copied item
   (`verify_backup`): a mismatch is `backup_invalid` (exit 3), the journal, the backup, the new version and the staging are
   removed and nothing else was changed
6. skill file, `after_skill`; bin link, `after_bin`; `current` swap, `after_current`
7. atomic replace of `manifest.json` = COMMIT, `after_manifest`
8. cleanup: staging, pruning, backup retention, and last the journal, `after_cleanup`

After the commit every step is best effort: a failure becomes the warning `cleanup_incomplete` and never turns the
committed result into a failure. The cleanup steps run in order and stop at the first failure; the later steps, the removal
of the backups and, last, of the journal, are then left undone on purpose. A process killed during the cleanup, and a
cleanup that stopped, both leave a journal whose target equals the manifest and the backup it needs, and recovery rolls
forward and finishes the cleanup.

`manifest.json`, `journal.json` and `backup.json` are written by one helper: a temp file in the same directory (mode 0600),
fsync of the file, `os.replace`, fsync of the directory. A failing directory fsync before the commit stops the transaction; after
the commit it is a warning.

### 12.2 journal.json (schema 1)

Written before the first mutation of the switch steps, mode 0600, at most 1 MiB. The key set is exactly:

| Key | Meaning |
| --- | --- |
| `schema_version` | `1` |
| `txn` | the transaction id `<UTC stamp>-<8 hex>` |
| `operation` | `install`, `upgrade`, `rollback` or `uninstall` |
| `from_id` | the version id the transaction starts from; `null` for a first install |
| `to_id` | the version id it ends in; `null` for an uninstall |
| `steps` | list of `name` and `done`: `write_skill`, `link_bin`, `swap_current`, `write_manifest` (an uninstall has `delete`) |
| `temp_paths` | every temp name derived from the txn id: `.current.tmp.<txn>`, `.manifest.json.tmp.<txn>`, `.journal.json.tmp.<txn>`, their `.undo` forms and the two `.SKILL.md.tmp.<txn>` names |
| `bin_link` | the bin link path the transaction may change, else `null` |
| `skill_dir` | the skill directory it may change, else `null` |
| `skill_sha256` | sha256 of the skill file the transaction writes, else `null` |
| `skill_dir_created` | the transaction creates the skill directory (install or upgrade) |
| `bin_link_created` | the transaction creates the bin link (install or upgrade) |
| `version_ids` | the retained version ids (an uninstall only) |
| `deleting` | an uninstall has started deleting (12.7); always `false` otherwise |

A journal that is not UTF-8 JSON, has another key set or schema, is larger than 1 MiB, names a `txn` or version id that is not
installer-made, lists a temp path that is not derived from its own txn id, or names a skill dir that is missing, a link, or the
install root, config dir or state dir, is `journal_invalid` (exit 5). Recovery reads and checks the journal before it takes the
lock and then deletes nothing: the report says what was left.

### 12.3 backups/<txn-id>/ and backup.json (schema 1)

`<root>/backups/` and each `<txn-id>` directory are mode 0700, files 0600; `backups` must be a plain directory (never a link).
Every item of `backup.json` is hashed. The key set is exactly:

| Key | Meaning |
| --- | --- |
| `schema_version` | `1` |
| `txn` | the transaction id; equals the directory name |
| `operation` | `install`, `upgrade`, `rollback` or `uninstall` |
| `from_id`, `to_id` | as in the journal (`null` on a first install, `null` for `to_id` on an uninstall) |
| `skill_owned_before` | the previous manifest owned a skill file |
| `skill_dir_created`, `bin_link_created` | the transaction creates the directory or the link |
| `items` | objects with `name`, `kind`, and `sha256`, `mode`, `size` (files) or `target` (links) |

Items: `manifest.json` (the previous manifest, at most 5 MiB), `current` (kind `symlink`, `target` = the literal previous link
string; stored in `backup.json` only) and `SKILL.md` (at most 1 MiB, only when the manifest owned that file and it still
matched; a foreign file is never copied and never used). Backup sources are read with lstat and `read_limited` without
following links; the filesystem copy helper is not used.

Retention: after every committed install or upgrade exactly one directory stays under `backups/`: the transaction just
committed, and only if the manifest names a `previous_id`. A first install and a rollback leave `backups/` empty (the directory
itself stays). Rollback target: the single `backups/<txn>` whose `backup.json` has `to_id` equal to the manifest's `version_id`
and `from_id` equal to its `previous_id`; none is `no_rollback_target` (exit 3); more than one, or an unreadable `backup.json`,
is `backup_invalid` (exit 3). Names in `backups/` that are not transaction ids are ignored.

### 12.4 Recovery: the settle step, the table and the debris sweep

`recover`, and the first step of every mutating command (`install` without `--dry-run`, `rollback`, `uninstall`), run
the same procedure. Nothing is written when there is nothing to repair, not even the lock file:

1. read `journal.json` and `manifest.json`; an invalid journal stops here (exit 5, nothing deleted); a root that is, lies inside
   or contains the config or state dir, or whose `tmp`, `versions`, `backups` or `lock` is not a plain entry, is refused as in the preflight
2. look for debris (below); with no journal and no debris the result is `unchanged`, zero writes
3. take the lock: busy is `lock_busy` (exit 3, nothing changed); only after that anything is removed
4. repair the journal by the recovery table, then sweep the debris, then release the lock
5. the mutating command then repeats its own preflight and runs

`status` and every `--dry-run` never repair and never take the lock: with a journal they report `journal_present` (exit 5);
with debris only, `status` is clean. The recovery table (the decision is a pure function of the journal and the version id of
the committed manifest; every row has a unit test):

| Row | Operation | Found | Action | Resulting state |
| --- | --- | --- | --- | --- |
| 1 | install | no manifest | `roll_back` | nothing installed: bin link, skill file, current and the new version dir removed |
| 2 | install | manifest id equals the target | `roll_forward` | the new install: journal, staging and backups cleaned up |
| 3 | upgrade | manifest id equals the source | `roll_back` | the previous version: skill, bin link and current restored, the new version dir removed |
| 4 | upgrade | manifest id equals the target | `roll_forward` | the new version: older versions pruned, one backup kept |
| 5 | rollback | manifest id equals the source | `roll_back` | the version before the rollback: skill, bin link and current restored |
| 6 | rollback | manifest id equals the target | `roll_forward` | the rolled-back version: the version rolled back from is pruned, no backup kept |
| 7 | uninstall | deleting is false | `uninstall_roll_back` | the install intact: only journal, backup and staging debris removed |
| 8 | uninstall | deleting is true, any manifest | `uninstall_roll_forward` | uninstalled: the deletion is finished from the backed-up manifest |
| 9 | install, upgrade or rollback | manifest id is neither source nor target | `journal_invalid` | nothing deleted; exit 5 |
| 10 | uninstall | deleting is false and the manifest id is not the source | `journal_invalid` | nothing deleted; exit 5 |
| 11 | install | a manifest that is not the target | `journal_invalid` | nothing deleted; exit 5 |

Roll back converges the paths the transaction may have touched to what the committed manifest says: `current` is repointed (temp
link plus replace, only when it points at the source or the target of the transaction), the bin link is removed (only if it points
at the entry script) or recreated, the skill file is restored from the transaction's own backup or removed (and its directory
if the transaction created it and it is empty), the new version directory is removed unless the manifest retains it, the temp
paths of the journal, `tmp/<txn>` and `backups/<txn>` are removed, and the journal last. Roll forward prunes versions the
manifest no longer retains (only if they still match the backed-up manifest, else they are preserved and reported), removes
temp paths and staging, applies the backup retention and removes the journal last. Every step looks at the disk first, so a
second run is harmless.

Debris, found by installer-made names only: `tmp/<txn-id>` directories; root-level temp names (`.current.tmp.<txn>`,
`.manifest.json.tmp.<txn>`, `.journal.json.tmp.<txn>` and their `.undo` forms); a `versions/<id>` directory that the manifest
does not retain AND that the `requirements.txt` of an interrupted transaction's staging directory names; and `backups/<txn-id>`
directories other than the rollback target. Every other name is user-owned and preserved. A version directory that no staging
directory names (for example an older version kept because a file in it was modified) is reported under `preserved` and never
deleted. Crashes at `after_lock`, `after_version_built` and `after_verify` leave debris without a journal.

### 12.5 Crash points per operation and the result of `recover`

Points each operation passes through: install and upgrade all ten; rollback `after_lock`, `after_journal`, `after_backup`,
`after_skill`, `after_bin`, `after_current`, `after_manifest`, `after_cleanup` (no build, no verify); uninstall `after_lock`,
`after_journal`, `after_backup`, `after_manifest`, `after_cleanup`; `recover` itself `after_lock` (a crash there is repaired by a
second `recover`). The table is the observed result of the in-process crash matrix (a `SimulatedCrash`, a `BaseException`, is raised
at the point; then `status`, `recover`, and the original command run again from the crashed state):

| Operation | Crash point | `status` before recover | `recover` | State after | Original command run again |
| --- | --- | --- | --- | --- | --- |
| first_install | `after_lock` | exit 0 | unchanged (exit 0) | previous | installed (exit 0) |
| first_install | `after_version_built` | exit 0 | recovered (exit 0) | previous | installed (exit 0) |
| first_install | `after_verify` | exit 0 | recovered (exit 0) | previous | installed (exit 0) |
| first_install | `after_journal` | exit 5 | recovered (exit 0) | previous | installed (exit 0) |
| first_install | `after_backup` | exit 5 | recovered (exit 0) | previous | installed (exit 0) |
| first_install | `after_skill` | exit 5 | recovered (exit 0) | previous | installed (exit 0) |
| first_install | `after_bin` | exit 5 | recovered (exit 0) | previous | installed (exit 0) |
| first_install | `after_current` | exit 5 | recovered (exit 0) | previous | installed (exit 0) |
| first_install | `after_manifest` | exit 5 | recovered (exit 0) | new | unchanged (exit 0) |
| first_install | `after_cleanup` | exit 0 | unchanged (exit 0) | new | unchanged (exit 0) |
| upgrade | `after_lock` | exit 0 | unchanged (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_version_built` | exit 0 | recovered (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_verify` | exit 0 | recovered (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_journal` | exit 5 | recovered (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_backup` | exit 5 | recovered (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_skill` | exit 5 | recovered (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_bin` | exit 5 | recovered (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_current` | exit 5 | recovered (exit 0) | previous | upgraded (exit 0) |
| upgrade | `after_manifest` | exit 5 | recovered (exit 0) | new | unchanged (exit 0) |
| upgrade | `after_cleanup` | exit 0 | unchanged (exit 0) | new | unchanged (exit 0) |
| rollback | `after_lock` | exit 0 | unchanged (exit 0) | previous | rolled_back (exit 0) |
| rollback | `after_journal` | exit 5 | recovered (exit 0) | previous | rolled_back (exit 0) |
| rollback | `after_backup` | exit 5 | recovered (exit 0) | previous | rolled_back (exit 0) |
| rollback | `after_skill` | exit 5 | recovered (exit 0) | previous | rolled_back (exit 0) |
| rollback | `after_bin` | exit 5 | recovered (exit 0) | previous | rolled_back (exit 0) |
| rollback | `after_current` | exit 5 | recovered (exit 0) | previous | rolled_back (exit 0) |
| rollback | `after_manifest` | exit 5 | recovered (exit 0) | new | refused (exit 3) |
| rollback | `after_cleanup` | exit 0 | unchanged (exit 0) | new | refused (exit 3) |
| uninstall | `after_lock` | exit 0 | unchanged (exit 0) | previous | uninstalled (exit 0) |
| uninstall | `after_journal` | exit 5 | recovered (exit 0) | previous | uninstalled (exit 0) |
| uninstall | `after_backup` | exit 5 | recovered (exit 0) | previous | uninstalled (exit 0) |
| uninstall | `after_manifest` | exit 5 | recovered (exit 0) | new | unchanged (exit 0) |
| uninstall | `after_cleanup` | exit 0 | unchanged (exit 0) | new | unchanged (exit 0) |

Invariant, tested for every cell: after the crash and `recover` the tree is exactly the whole previous state or exactly the
whole new state (manifest, versions, `current`, bin link, skill file, compared with an uninterrupted run); user-owned sentinels
(config, state, Hermes look-alike files) are identical in bytes, mode and mtime; no journal, temp file, staging or half-built
version directory remains and the lock is free; a second `recover` changes nothing; the original command run again from the
crashed state succeeds without a manual `recover` (for a rollback that had already committed, the rerun is refused with
`no_rollback_target` because the rollback is done). The same recovery was also run after a real process was ended with
`os._exit(137)` at `after_journal`, `after_current` and `after_manifest` (tests only). These tests simulate process death. They make
no power-loss claim.

### 12.6 `rollback` (D7, R8)

`rollback [--prefix DIR] [--dry-run] [--json]` goes back to the retained previous version. Preconditions, checked before anything
changes (all-or-nothing, exit 3): a manifest with a `previous_id` (else `no_rollback_target`); no drift (`drift_present`, which also
catches a tampered retained version); exactly one qualifying backup whose items match `backup.json` (`backup_invalid`); and the
retained version's entries in the backed-up manifest equal those in the current manifest. Steps in protocol order: skill file (put
back the previous bytes, or remove the file the upgrade created and its directory if the installer created it and it is empty),
bin link (removed only if the upgrade created it and it still points at the entry script), `current` (temp link plus replace, only if
the literal link string equals the manifest value), manifest commit, journal removal, then pruning of the version rolled back from
(only if it still matches, else preserved and reported). The new manifest is built from the backed-up manifest with `previous_id`
`null` and without any entry of the pruned older version; it is never copied verbatim. A first rollback leaves
the retained version as the only version, no backup and no rollback target: a second `rollback` is refused with
`no_rollback_target` and changes nothing. The rollback record is the result `rolled_back`, the action list and the manifest fields
`version_id` and `previous_id`; there is no new manifest key. `--dry-run` runs the same preflight and writes nothing.

### 12.7 `uninstall` (D8, R10)

`uninstall [--prefix DIR] [--dry-run] [--json]` removes only the items the manifest lists and that still match, in this order:
bin link (literal link string equal), `SKILL.md` (sha256 equal) and its directory (only if the installer created it and it is
empty), `current`, the version trees, the empty `versions/` directory, `manifest.json` (the commit point of the uninstall), then
`journal.json`, `backups/` and `tmp/` (transaction directories by name only), `lock` (removed while still held) and finally the root
directory, only if it is empty. A file the user modified keeps its ancestors; unknown files in the root or a version tree, a
modified `SKILL.md` and a retargeted link are preserved and listed under `preserved` (exit 0). Drift is not a refusal here.
No flag purges user data; there is none. User-owned paths (config dir, state dir, notes, any Hermes home) are never opened, listed
or changed. Version trees are not backed up, so an uninstall cannot be undone once it deleted something: the journal is rewritten with
`deleting: true` before the first deletion. Recovery then behaves as follows: `deleting` false (crash at `after_lock`, `after_journal`
or `after_backup`) means nothing was deleted and the uninstall is rolled back (only journal, backup and debris are removed); `deleting`
true is always rolled forward from the backed-up manifest with the same match-before-delete rule (documented property: uninstall is
roll-forward after its first deletion). If `journal.json` cannot be removed after the commit, the uninstall still reports
`uninstalled` with the warning `cleanup_incomplete`, stops there and keeps `backups/` and `tmp/`; the next `recover` finishes it. When
`manifest.json` is already gone the commit has passed and nothing is manifest-listed any more, so that recovery needs no backup: it
removes the transaction directories under `backups/` and `tmp/` (by name only), the journal, `lock` and the root if it is empty. A journal
with the manifest still present needs the backed-up manifest to finish. A second uninstall, or an uninstall of a root without `manifest.json`, is `unchanged`
with zero writes. `--dry-run` prints the same action list as the real run (the transaction id is the only difference).

### 12.8 `recover`

`recover [--prefix DIR] [--json]` has no `--dry-run`. Result `recovered` when anything was repaired or removed, `unchanged` with zero
writes otherwise. Exit codes: 0, 3 (`lock_busy`, `root_invalid`, `root_overlaps_user_data`), 5 (`journal_invalid`, `inconsistent_state`).

### 12.9 Lock

`<root>/lock` is created once and never replaced. The lock is `flock(LOCK_EX|LOCK_NB)`; the file content (pid, host, txn) is diagnostic only
and never read for a decision. A process that dies releases the lock at once; the interrupted transaction it leaves is repaired
by the next command's settle step (or `recover`). A live holder, including a `recover` in progress, is refused with `lock_busy`
(exit 3, nothing changed) and the command never waits. NFS is unknown and makes no claim.

### 12.10 JSON examples

An upgrade that was rolled back (`rollback --json`; paths shortened):

```json
{
  "actions": [
    {"op": "acquire_lock", "path": "/home/u/.local/share/second-brain/lock", "reason": "serialise installers with an exclusive flock"},
    {"op": "swap_current", "path": "/home/u/.local/share/second-brain/current", "reason": "point current back at 0.1.0-aaaaaaaaaaaa"},
    {"op": "write_manifest", "path": "/home/u/.local/share/second-brain/manifest.json", "reason": "atomic replace of the manifest (commit point)"},
    {"op": "prune_version", "path": "/home/u/.local/share/second-brain/versions/0.1.1-bbbbbbbbbbbb", "reason": "remove the version rolled back from if it still matches"}
  ],
  "command": "rollback",
  "dry_run": false,
  "entry_path": "/home/u/.local/bin/second-brain",
  "error": null,
  "preserved": [],
  "result": "rolled_back",
  "schema_version": 1,
  "warnings": []
}
```

An uninstall that kept a modified skill file and a file the user added to the root (`uninstall --json`; `actions` shortened):

```json
{
  "actions": [
    {"op": "acquire_lock", "path": "/home/u/.local/share/second-brain/lock", "reason": "serialise installers with an exclusive flock"},
    {"op": "remove_manifest", "path": "/home/u/.local/share/second-brain/manifest.json", "reason": "commit point of the uninstall"}
  ],
  "command": "uninstall",
  "dry_run": false,
  "entry_path": null,
  "error": null,
  "preserved": [
    {"path": "/home/u/.local/share/second-brain/idea.md", "reason": "not created by the installer"},
    {"path": "/skills/second-brain/SKILL.md", "reason": "modified since install"}
  ],
  "result": "uninstalled",
  "schema_version": 1,
  "warnings": []
}
```

A recovery that rolled an interrupted upgrade back (`recover --json`):

```json
{
  "actions": [
    {"op": "swap_current", "path": "/home/u/.local/share/second-brain/current", "reason": "point current back at 0.1.0-aaaaaaaaaaaa"},
    {"op": "remove_version", "path": "/home/u/.local/share/second-brain/versions/0.1.1-bbbbbbbbbbbb", "reason": "built by the interrupted transaction, never switched to"},
    {"op": "remove_journal", "path": "/home/u/.local/share/second-brain/journal.json", "reason": "the interrupted transaction is settled"}
  ],
  "command": "recover",
  "dry_run": false,
  "entry_path": null,
  "error": null,
  "preserved": [],
  "result": "recovered",
  "schema_version": 1,
  "warnings": []
}
```

### 12.11 Claims and limits

- The crash tests simulate process death (an in-process `BaseException` and `os._exit(137)` of a real process). They make no
  power-loss claim, and no claim that an unlink or rename sequence survives power loss. The fsync policy of section 7 applies.
- Uninstall is roll-forward after its first deletion; version trees are not backed up.
- A version directory that no interrupted transaction names is never deleted by `recover`; it is reported. A version directory kept
  because a file in it was modified stays reported until the user removes it.
- Rollback needs the one retained previous version and its backup; there is no second step back.
- The retained previous version depends on the same base interpreter as the current one (section 11).
- Evidence label: CPython 3.11.18 sandbox only. NOT RUN: CPython >=3.12, macOS (APFS rename, `F_FULLFSYNC`), the production zipapp
  entry, a real read-only mount, power loss.

## 13. Not yet implemented

Explicitly, not yet implemented: the release bundle and the zipapp (P2.4a), the lifecycle gate harness (P2.4b), the installation guide
and the support matrix (P2.4c). The hostile-input and concurrency suite (P2.3b) is implemented; its threat model is section 11.1.
