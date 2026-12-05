# Packaging and lifecycle mechanism (P2.1)

## 1. Status, scope and non-claims

Status: decision record and ownership contract for the install / update / rollback / uninstall lifecycle
of the `hermes-second-brain` package (backlog P2.1). It selects the mechanism and fixes what every installed
file is and who owns it. No installer code exists in this card; the installer is built in P2.2 and P2.3.

Non-claims:

- This document makes no platform support claim.
- This is not a public release.
- This is not a claim of P1 human acceptance.
- The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.

Evidence labels used below: **D** = documentation read only; **V** = verified by experiment on the sandbox
(CPython 3.11.18); **NOT RUN** = needs a host (CPython >=3.12 or macOS) and has no receipt. Sandbox results
are CPython 3.11.18 evidence only (AD-2).

## 2. Decision D1-D10 (as amended)

Normative. "Must" means the installer (P2.2, P2.3) and its tests are bound by it. Each decision carries one
short reason and the evidence label of its weakest premise.

### D1 Mechanism: pure wheel + stdlib installer zipapp + private venv per version

The release bundle is one directory with exactly six files: the pure wheel
`hermes_second_brain-<version>-py3-none-any.whl` (`py3-none-any`, `Requires-Python >=3.12`, no
`Requires-Dist`), the sdist `hermes_second_brain-<version>.tar.gz` (the installer does not read it), the
stdlib-only installer zipapp `second-brain-installer.pyz` (source
`installer/sb_installer/`, not part of the wheel), `SKILL.md` (byte copy of the adapter file), `SHA256SUMS`
and `PROVENANCE.json`. The wheel, the sdist, `SKILL.md`, `SHA256SUMS` and `PROVENANCE.json` sit beside the zipapp, never
inside it.

The installer makes one private venv per version, in place at its final path (a venv is not relocatable):
`venv --without-pip`, then pip from the interpreter that runs the installer installs the wheel into it.

- venv argv: `[sys.executable, -I, -m, venv, --without-pip, <root>/versions/<id>/venv]`.
- pip argv: `[sys.executable, -I, -m, pip, --python, <venv>/bin/python, install, --no-index, --no-deps,
  --isolated, --no-cache-dir, --no-compile, --disable-pip-version-check, --require-hashes, -r,
  <root>/tmp/<txn-id>/requirements.txt]`.
- `requirements.txt` (mode 0600) has one line: `<dist-name> @ <file URI of the staged wheel>
  --hash=sha256:<hex>`. The staged wheel is a private copy (mode 0600) of the checksum-verified wheel; the
  copy is hashed again and only the copy is installed (TOCTOU), and `--require-hashes` is the second check.
- The pip source is `sys.executable` only: no `--python` flag, no search by name. An empty `sys.executable`
  is refused as `no_interpreter`. Before any write the installer checks in-process, with no subprocess,
  that the installed pip is `pip>=22.3` (needed for `--python`); otherwise it refuses with `pip_missing` or
  `pip_too_old`. pip is never fetched, bundled or bootstrapped (no ensurepip fallback, no bundled pip
  zipapp).
- pipx, uv and plain pip install the same wheel by hand. That is documented as Path B in section 15 of
  INSTALL.md, with evidence labels that name the host receipts of section 9 of RECORDED_HOST_RESULTS.md (for the
  wheel v2: PB-L-v2-pip-cp3.14.9, PB-L-v2-pip-cp3.12.3, PB-L-v2-uv-cp3.14.9, PB-L-v2-uv-cp3.12.3 and
  PB-L-v2-pipx-notrun; for the old wheel, history: PB-L-v1-pip-cp3.14.9, PB-L-v1-pip-cp3.12.3, PB-L-v1-uv-cp3.14.9,
  PB-L-v1-uv-cp3.12.3 and PB-L-v1-pipx-notrun; pipx: NOT RUN in both). Path B is still not the managed lifecycle: it has no manifest, no
  rollback target and no ownership rule. The decisions D1-D10 of the installer are unchanged by Path B.

**Why:** zero runtime dependencies, one artifact for every host, an isolated interpreter environment per
version that can be kept as a rollback target, and no network at install time.
**Evidence:** V (CPython 3.11.18 sandbox): `--isolated` alone still reads `<venv>/pip.conf`,
`PIP_CONFIG_FILE` and the system pip config, and `PYTHONPATH` can shadow pip, hence `-I` and the child
environment of D10; a venv moved after creation breaks its console script. D: pip 22.3 as the floor for
`--python`. NOT RUN in the sandbox: the whole flow on CPython >=3.12 and on macOS (the host receipts are in RECORDED_HOST_RESULTS.md).

### D2 Layers

Same spirit as AD-1. A pure domain/planning layer: an install plan is a list of immutable `Action` values and
needs no I/O. Use cases (install and status; rollback, uninstall and recover in P2.3) work over ports
(filesystem, venv/pip runner, clock, lock, fault plan). Real adapters (filesystem, subprocess) implement the
ports; the CLI is a thin composition root. Unit tests use fakes; a few integration tests use the real
filesystem and a real venv. Dependencies point inward; `sb_installer` imports only the standard library.

**Why:** a crash-safe transaction can only be tested exhaustively when every side effect is a port a fake can
interrupt.
**Evidence:** D (design; verified by the P2.2 tests, not by this card).

### D3 Paths and layout

The layout list and its ownership are in section 5. Rules:

- root is `--prefix`, else `$XDG_DATA_HOME/second-brain`, else `~/.local/share/second-brain`. The bin dir is
  `--bin-dir`, else `~/.local/bin`. An `XDG_*` variable that is unset, empty or not absolute is ignored.
  macOS keeps `~/.config` and `~/.local`; `~/.local/bin` is not guaranteed to be on PATH there.
- The version id is `<package version>-<first 12 hex of the wheel sha256>` and may contain only
  `[0-9a-z._+-]`; anything else is refused as `bad_version_id`, as is an id that collides case-insensitively
  with an existing `versions/` entry.
- root, `tmp/` and `backups/` are created with mode 0700; `<root>/lock` is created once and never replaced.
- `current` and the bin link are examined with lstat before any write: absent or a symlink only, anything
  else is refused. A first install uses a plain `os.symlink` (EEXIST means not free). A replacement is a
  temporary symlink in the same directory plus `os.replace`, and only when the literal readlink string equals
  the manifest value. `realpath` is used only for containment and aliasing checks, never for owned links or
  deletion targets.
- The bin link `<bin-dir>/second-brain` is created only if absent or already manifest-owned and never replaces
  a foreign file or link; `--no-bin-link` skips it.
- The skill file is written only when the operator passes both `--skill-source FILE` and `--skill-dir DIR`
  (one without the other is `skill_args_incomplete`). DIR must already exist, be absolute, not be a symlink,
  not be `/` and not be the same directory as root, the config dir or the state dir. The installer touches
  only `<DIR>/second-brain/`, never lists DIR, has no default for it and never looks for or defaults to any
  Hermes home.
- The wheel v2 adds a second, separate way to write the same one file: `second-brain install-skill --skill-dir DIR`,
  documented as a Path B convenience that is also usable after Path A (section 16 of INSTALL.md). It reads and
  writes none of the installer's manifest, journal or lock, and it has no uninstall. The rule of the installer is
  unchanged: it writes the file only with `--skill-source` and `--skill-dir`, and its uninstall removes only the file
  it wrote. Use a single path per skill directory: Path A after install-skill is refused with `skill_target_foreign`,
  and install-skill after Path A gives `unchanged` for equal bytes. Installation is not proof that a host loaded
  the skill, and none of this is a support claim.

**Why:** XDG paths need no privilege; one root makes uninstall and ownership decidable; an explicit skill
directory keeps every write to a Hermes-owned tree an operator decision.
**Evidence:** V (sandbox): `os.replace` silently clobbers a regular file, fails with EISDIR onto a real
directory and with EXDEV across file systems, hence the lstat preflight. D: Hermes documents skills as
`<hermes-home>/skills/[category/]<name>/SKILL.md` and has no local-install command. Limit: a skill of the same
name elsewhere is not detected (that would need listing the directory). NOT RUN: APFS case-insensitivity and
the macOS default locations.

### D4 Ownership classes and manifest

Three classes. **package-managed:** everything under `<root>` except user data, plus the bin symlink, the
installed `SKILL.md` and its directory if the installer created it; the installer may create, overwrite and
remove these, subject to the match rule below. **user-owned:** never read, written, listed, chmod-ed or
deleted; see the table in section 5. **derived:** `__pycache__` directories inside a version dir; owned by that
dir, not hashed, removed with it.

The manifest (`schema_version` 1, JSON) lists every managed file, symlink and directory with its kind, its
sha256 (files) or link target (symlinks) and its mode. Managed paths outside root (the bin link, `SKILL.md`)
are listed with absolute paths, stored as given (no `~` expansion). It also records the version id, the
previous version id, the pip and Python versions (x.y.z), the wheel sha256, and the real path of root and of the
skill dir at install time. Size limits when reading: manifest at most 5 MiB and 20,000 entries; journal and
backup.json at most 1 MiB.

Match rule: an overwrite or removal of a path is allowed only if the path is in the manifest and still matches
it. A path that differs (user-modified) is preserved and reported.

**Why:** the manifest turns "is this mine?" into a checkable fact; anything not in it is never touched.
**Evidence:** D (design; verified by the P2.2/P2.3 tests).

### D5 Operations

- `install --wheel W (--sha256 HEX | --checksums SHA256SUMS) [--skill-source F --skill-dir D
  [--skill-sha256 HEX]] [--prefix P] [--bin-dir B] [--no-bin-link] [--dry-run] [--json]`
- `status`, and from P2.3 `rollback`, `uninstall` and `recover`.

Rules:

- Wheel checksum verification is mandatory. `--checksums` accepts only the `SHA256SUMS` shape (64 lowercase hex,
  two spaces, bare name, LF) with one matching line per name; anything else is `checksums_malformed`. A skill
  sha256 is mandatory too: `--skill-sha256` or a `SKILL.md` line in the checksums file, else
  `skill_checksum_missing`. `--skill-source` without `--skill-dir` (or the reverse) is `skill_args_incomplete`.
- `install` of the same wheel sha256 with the same options and a clean status is `unchanged` with zero writes.
  A different wheel is an upgrade through the same code path. If `status` logic finds drift (a modified or
  missing managed file, an unmanaged file in a managed dir, a retargeted link, or a venv whose
  `bin/python` does not resolve, `base_interpreter_missing`), install of any wheel is refused as
  `drift_present`. A `versions/<id>` that is not in the manifest is refused as `orphan_version_dir`.
- `--dry-run` prints the identical plan and writes nothing: no mkdir, no venv, no temp file, no lock and no
  subprocess, anywhere.
- `status` is read-only, runs no subprocess and reports drift; it may probe an existing lock file with a
  shared non-blocking lock.
- No flag purges user data; there is none in the MVP.
- The installer refuses on non-POSIX systems and on CPython below 3.12 through an injected environment policy,
  so tests can run on the 3.11 sandbox; this is never a CLI flag.

**Why:** one code path for install and upgrade keeps the crash analysis small; refusing on drift keeps the
installer from burying a user's edit.
**Evidence:** V (sandbox) for the argv and drift mechanics; D for the rest. NOT RUN: CPython >=3.12.

### D6 Transaction protocol and crash points

Order: preflight (verify checksums; ownership and no-clobber of every target; all-or-nothing, any refusal
changes nothing) -> lock -> build `versions/<id>` completely off to the side -> verify it
(`<new venv>/bin/second-brain --version` equals the wheel version and `doctor --json` exits 0; failure aborts
before any switch) -> journal and backup of everything that will change (hash-verified before the first
mutation) -> skill file (temp file + `os.replace`) -> bin link (temp symlink + `os.replace`) -> `current` swap
(temp symlink + `os.replace`) -> manifest atomic replace (COMMIT) -> remove journal -> prune: keep exactly the
previous version as rollback target and remove older ones, each only if it still matches (D8).

Named crash points, used verbatim by a `FaultPlan` port (never an environment variable or CLI flag), in this
order: `after_lock`, `after_version_built`, `after_verify`, `after_journal`, `after_backup`, `after_skill`,
`after_bin`, `after_current`, `after_manifest`, `after_cleanup`.

Recovery rule: a journal present and the manifest id different from the journal target means ROLL BACK to the
journaled previous state; the manifest id equal to the journal target means ROLL FORWARD (finish cleanup).
Invariant: after any single crash plus `recover`, the install is exactly the whole previous state or the whole
new state, and user data is untouched. Recovery also removes `<root>/tmp/<txn-id>`, an orphan version dir and
journal-listed temporary links and files.

Lock and durability:

- The lock is `fcntl.flock(LOCK_EX|LOCK_NB)` on `<root>/lock`. A busy lock is refused as `lock_busy`. The file
  holds `{"schema_version":1,"pid","host","txn"}` for diagnosis only; it is never parsed to decide anything and
  garbage content is ignored and overwritten. A dead holder's lock is free at once; its interrupted
  transaction leaves a journal, every mutating command first runs recover, and `status` reports exit 5 until
  then.
- The installer sets `os.umask(0o022)` once at CLI start and restores it in `finally`. `manifest.json`,
  `journal.json` and `backup.json` are created with mode 0600.
- fsync policy for `manifest.json`, `journal.json` and `backup.json` only: write a temp file in the same
  directory, flush, fsync the file, `os.replace`, fsync the directory (tolerating EINVAL/ENOTSUP). Where the
  platform defines `fcntl.F_FULLFSYNC` it is used instead of plain fsync; the constant is never hard-coded.
  There is no per-file fsync inside venvs. All fsync calls go through the filesystem port so a fake can record
  their order.
- Crash tests simulate process death (SIGKILL or `os._exit`). No claim is made for power loss.

**Why:** a single atomic rename of the manifest is the only commit point, so every crash maps to "before" or
"after"; flock frees itself when the holder dies, a marker file would not.
**Evidence:** V (sandbox): the flock is free at once after SIGKILL while an exclusive-create marker stays
stale; 150 SIGKILLs during manifest writes left no bad manifest. NOT RUN in the sandbox: macOS (APFS rename, `F_FULLFSYNC`),
NFS locking (unknown, no claim) and power loss.

### D7 Rollback

A `rollback` repoints `current` to the retained previous version after verifying that version's files against its
backed-up manifest, and restores the skill file and the bin link. It is journaled like install. With no
previous version it is refused and nothing changes.

**Why:** keeping exactly one previous version bounds disk use and makes the recovery target unambiguous.
**Evidence:** D (design; verified by the P2.3 tests). The previous version still depends on the same base
interpreter (see section 8).

### D8 Uninstall

Uninstall removes only manifest-listed items that still match. A user-modified managed file, an unknown file
inside root and everything user-owned are preserved and listed. A link is removed only if its literal readlink
equals the manifest value; `SKILL.md` only if its sha256 matches, otherwise it is kept and reported (agents may
edit it). Root is removed only if it is empty afterwards. A repeated uninstall finds nothing to do and exits 0.
Deleting modified files "like pip" is rejected.

**Why:** the installer must never destroy work it cannot prove it wrote.
**Evidence:** D (design; verified by the P2.3 tests).

### D9 Output and exit codes

Text by default. With `--json` the document has `schema_version` 1 and the keys `command`, `result`,
`dry_run`, `actions` (`op`, `path`, `reason`), `preserved`, `warnings` and `error` (`code`, `message`).
`result` is one of `installed`, `upgraded`, `unchanged`, `rolled_back`, `uninstalled`, `recovered`, `dry_run`,
`drift`, `refused`, `failed`. Output contains paths and counts only, never environment values, file contents
or secrets.

| Exit | Meaning |
| --- | --- |
| 0 | success, unchanged, dry run or clean status |
| 2 | usage error |
| 3 | refused: precondition, checksum, no-clobber or lock; nothing changed |
| 4 | failed and the previous state was restored |
| 5 | inconsistent state: run `recover` |
| 6 | `status` found drift |

Refusal and usage codes fixed by this decision (the full list is defined in INSTALLER_CONTRACT.md, P2.2):

| Code | Exit |
| --- | --- |
| `no_interpreter` | 3 |
| `pip_missing` | 3 |
| `pip_too_old` | 3 |
| `bad_version_id` | 3 |
| `orphan_version_dir` | 3 |
| `drift_present` | 3 |
| `lock_busy` | 3 |
| `checksums_malformed` | 3 |
| `skill_checksum_missing` | 3 |
| `skill_args_incomplete` | 2 |

Warnings: `bin_dir_not_on_path` (the success output shows the absolute entry path; PATH itself is never
echoed) and `skill_installed_not_proof_of_host_loading` (section 7). pip records the staged wheel path in
`direct_url.json` inside the venv; the file is informational and the staged copy is gone after install.

**Why:** a stable machine-readable shape and distinct exit codes let a script tell "nothing changed" from
"run recover".
**Evidence:** D (design; verified by the P2.2 tests).

### D10 Safety

- subprocess only with argv lists: no `shell=True`, no `os.system`, an explicit timeout on every call (venv 120
  s, pip 300 s, each verify command 60 s; module constants, injectable in tests).
- Child environment is an allow-list: `PATH`, `LANG`, `LC_ALL` (when set), `HOME` and `TMPDIR` pointing at
  empty 0700 directories under `<root>/tmp/<txn-id>`, constant `PYTHONDONTWRITEBYTECODE=1`, and for the pip
  child constant `PIP_CONFIG_FILE=os.devnull`. No `XDG_*`, no other `PIP_*` and no other parent value, so the
  verify run can never read the user's real config or state.
- No network module is imported anywhere in `installer/`; pip runs with `--no-index`.
- Managed paths below root must not be symlinks unless recorded in the manifest (lstat / `O_NOFOLLOW`).
- `except Exception` only, never `BaseException`, so a simulated crash leaves the state as at the crash.
- No use of `__file__` and no on-disk resource read in `installer/` (inside a zipapp `__file__` is not a file).
- Threat model: one user. Malicious code of the same user and races outside the lock are not defended.
- The sandbox integration tests may pass `--ignore-requires-python` to pip only through a test-only
  constructor argument of the pip adapter, never a CLI flag.

**Why:** the installer runs with the user's own rights and touches only their tree; the narrowest possible
child environment keeps a hostile or accidental setting from changing what gets installed or read.
**Evidence:** V (sandbox) for the environment findings in D1; D for the rest.

## 3. Package format

### 3.1 The release bundle

One directory with exactly these six files. The wheel, the sdist, `SKILL.md`, `SHA256SUMS` and `PROVENANCE.json` sit
beside the zipapp, never inside it.

| File | Role | Notes |
| --- | --- | --- |
| `hermes_second_brain-<version>-py3-none-any.whl` | the package | pure wheel, `Requires-Python >=3.12`, no `Requires-Dist`; only `hermes_second_brain/**/*.py` plus the `.dist-info` files (METADATA, WHEEL, RECORD, entry_points.txt, top_level.txt); no tests, installer or adapter files |
| `hermes_second_brain-<version>.tar.gz` | the source distribution | the source distribution for a package index (PEP 625 name): `PKG-INFO` (the wheel's METADATA), `LICENSE`, `README.md`, `pyproject.toml`, `src/hermes_second_brain/**/*.py` and the one skill data file; no tests; USTAR tar in a stored-block gzip; written and checked by `release_bundle.py`, see RELEASE_ARTIFACT.md; the installer does not read it |
| `second-brain-installer.pyz` | the installer | stdlib-only zipapp of `installer/sb_installer/`; not part of the wheel; needs CPython >=3.12 and says so before importing anything else |
| `SKILL.md` | the Hermes skill | byte copy of `adapters/hermes/skills/second-brain/SKILL.md`; installed only on explicit operator request (D3) |
| `SHA256SUMS` | checksums | see 3.2 |
| `PROVENANCE.json` | observed build facts | see 3.3 |

How the bundle is built and verified (reproducible-build recipe, wheel verifier, zipapp writer) is specified in
RELEASE_ARTIFACT.md (P2.4a); this document only fixes what the bundle is.

### 3.2 SHA256SUMS

Lines of `<64 lowercase hex><two spaces><bare name>` and an LF: no `./` or directory part, sorted bytewise, a
final newline, no `*` marker. It covers the wheel, the sdist, the zipapp, `SKILL.md` and `PROVENANCE.json`, but not itself.
`sha256sum -c SHA256SUMS` run inside the bundle directory is the check on Linux (V on the sandbox). The macOS
command `shasum -a 256 -c SHA256SUMS` is documentation only and not exercised by this design record (it ran once, on one Mac, in the owner-supplied macOS Path B run: section 9.8 of RECORDED_HOST_RESULTS.md). The installer's `--checksums`
parser accepts only this shape (D5).

### 3.3 PROVENANCE.json

Observed facts only (artifact names, hashes and sizes, source tree digest, build tool versions, reproducibility
result) and the constant `release_status` value `private-blocked`. It contains no hostname, user name, absolute
path, current time or version-control data, and it claims no signature, no SLSA level, no license review and no
independent rebuild.

### 3.4 What the installer records

The manifest, `journal.json` and `backup.json` are JSON with `schema_version` 1. The manifest content is fixed
here; the exact key spelling is fixed in INSTALLER_CONTRACT.md (P2.2).

- the package name and version, the wheel file name and its sha256, the version id and the previous version id;
- one entry per managed file, symlink and directory: its absolute path (as given) or its path relative to root,
  its kind, its sha256 (files) or link target (symlinks) and its mode;
- the options that decide the managed set (bin link on or off, skill installed or not);
- the pip version and the Python version (x.y.z) used for the build, and the real path of root and of the skill
  dir at install time.

`journal.json` exists only while a transaction is open or after a crash and names the previous and the target
state and every temporary file or link the transaction may have left. `backup.json` records the hashes of the
items saved under `<root>/backups/<txn-id>/`.

## 4. Options considered and rejected

### pip, pipx or uv only

**Rejected because:** a plain `pip install` has no manifest, no ownership rule, no retained rollback target and
no crash-safe switch between versions, and none of pip, pipx and uv checks `SHA256SUMS`. They are not the managed
lifecycle (D1). Installing the same wheel with them is documented as Path B in section 15 of INSTALL.md, with
evidence labels that name the host receipts of section 9 of RECORDED_HOST_RESULTS.md (wheel v2: PB-L-v2-pip-cp3.14.9,
PB-L-v2-pip-cp3.12.3, PB-L-v2-uv-cp3.14.9, PB-L-v2-uv-cp3.12.3; old wheel, history: PB-L-v1-pip-cp3.14.9,
PB-L-v1-pip-cp3.12.3, PB-L-v1-uv-cp3.14.9, PB-L-v1-uv-cp3.12.3; pipx is NOT RUN in both: PB-L-v2-pipx-notrun and
PB-L-v1-pipx-notrun). Since the wheel v2, `second-brain install-skill` is a Path B convenience for the one skill
file and is also usable after Path A (section 16 of INSTALL.md); it is no lifecycle either. Path B has
no manifest, no rollback target and no ownership rule, and it does not change the decisions D1-D10 of the installer.

### Remote one-line shell installer

**Rejected because:** it is the "download a script and pipe it to a shell" option, listed as option C in the
P2 planning decision (that record is not part of this repository). It needs the network, executes code before any
checksum can be compared, and conflicts with the offline, no-network installer (D10) and with the private,
unreleased status of the package.

### System package managers

**Rejected because:** deb, rpm or brew packaging needs root or a separate ecosystem, a maintainer and a release
process. The wheel needs none of that, and privileged changes are outside what P2 may do. This can be revisited
after a release exists.

### Vendoring a SQLite

**Rejected because:** shipping our own SQLite means platform-specific binary artifacts instead of one
`py3-none-any` wheel, plus a supply-chain surface. The package uses the SQLite of the interpreter and the verify
step runs `doctor --json`, which reports a missing FTS5 as an error instead of working around it.

### Editing a Hermes profile or config

**Rejected because:** the installer has no right to change another program's profile, configuration, `.env` or
credentials and never looks for them (D3, D4). The skill file is an explicit opt-in write into a directory the
operator names, and enabling or reloading it in Hermes is an operator action (section 7).

## 5. Layout and ownership

### 5.1 Layout

```
<root>/                              # --prefix | $XDG_DATA_HOME/second-brain | ~/.local/share/second-brain
<root>/manifest.json                 # state; atomic replace is the COMMIT point
<root>/journal.json                  # only while a transaction is open or after a crash
<root>/lock                          # flock target, created once
<root>/current                       # relative symlink to versions/<id>
<root>/versions/                     # one directory per retained version
<root>/versions/<id>/                # id = <package version>-<first 12 hex of the wheel sha256>
<root>/versions/<id>/venv/           # the private venv
<root>/backups/                      # created 0700
<root>/backups/<txn-id>/             # copies and hashes needed to roll back one transaction
<root>/tmp/                          # created 0700
<root>/tmp/<txn-id>/                 # transient staging, never in the manifest
<bin-dir>/second-brain               # symlink to <root>/current/venv/bin/second-brain; --bin-dir | ~/.local/bin
<skill-dir>/second-brain/            # only with --skill-source and --skill-dir
<skill-dir>/second-brain/SKILL.md    # the only file the installer writes there
```

### 5.2 Ownership table

Every path the installer may create, overwrite or remove is a row, and so is every location it must never
touch. "Package-managed" and "derived" paths belong to the installer; "user-owned" paths are never read,
written, listed, chmod-ed or deleted.

| path pattern | owner class | created by | overwritten when | removed when | backup rule | notes |
| --- | --- | --- | --- | --- | --- | --- |
| `<root>/` | package-managed | install (mode 0700) | never | uninstall, only if empty afterwards | none | the directory itself; user data inside it is never deleted; the root must be new, empty or an existing installer root and never the config dir, the state dir, or a directory inside or above them |
| `<root>/manifest.json` | package-managed | install, at COMMIT | every install, upgrade, rollback and uninstall step that changes state (atomic replace) | uninstall | previous manifest copied to the transaction backup | created 0600; fsync policy of D6; lists everything else |
| `<root>/journal.json` | package-managed | install, upgrade, rollback, before the first mutation | never (one per transaction) | transaction end, or recover | none | exists only while a transaction is open or after a crash; created 0600 |
| `<root>/lock` | package-managed | first mutating command | never replaced; content overwritten per run | uninstall | none | flock target; content is diagnostic only and never parsed to decide anything |
| `<root>/current` | package-managed | install | upgrade, rollback, recover (temp symlink in the same dir plus os.replace) | uninstall | link target saved in the backup | relative symlink to `versions/<id>`; replaced only when the literal readlink equals the manifest value; leftover temp name `.current.tmp.<txn-id>` |
| `<root>/versions/` | package-managed | install | never | uninstall, only if empty | none | one directory per retained version |
| `<root>/versions/<id>/` | package-managed | install, upgrade | never (a new id gets a new directory) | prune, uninstall, recover (orphan) | the previous version is kept as the rollback target | an id not in the manifest is an orphan: install refuses `orphan_version_dir` |
| `<root>/versions/<id>/venv/**` | package-managed | install, upgrade | never (built once, in place, never moved) | prune, uninstall | no copy; the previous version dir itself is the backup | every file hashed in the manifest; depends on the base interpreter (section 8) |
| `<root>/versions/<id>/venv/**/__pycache__/` | derived | the interpreter, at run time | the interpreter | with its version dir | none | not hashed; not drift; owned by the version dir |
| `<root>/backups/` | package-managed | first journaled transaction (mode 0700) | never | uninstall, only if empty | none | holds one directory per transaction |
| `<root>/backups/<txn-id>/**` | package-managed | install, upgrade, rollback | never | next successful transaction, recover | is the backup | hashes in `backup.json` (0600); hash-verified before the first mutation |
| `<root>/tmp/` | package-managed | first transaction (mode 0700) | never | uninstall, only if empty | none | transient staging area |
| `<root>/tmp/<txn-id>/**` | package-managed | install, upgrade | never | transaction success, abort, recover | none | transient and not in the manifest: staged wheel copy, requirements.txt, private HOME and TMPDIR of the child processes |
| `<bin-dir>/second-brain` | package-managed | install, only if absent or already manifest-owned | upgrade, rollback, only when its literal readlink equals the manifest value | uninstall, same condition | link target saved in the backup | symlink to `<root>/current/venv/bin/second-brain`; no-clobber: a foreign file or link is never replaced; `--no-bin-link` skips it; leftover temp name `.second-brain.tmp.<txn-id>` |
| `<skill-dir>/second-brain/` | package-managed | install, only if the installer created it | never | uninstall, only if the installer created it and it is empty afterwards | none | only with `--skill-source` and `--skill-dir`; the installer touches nothing else in the skill dir |
| `<skill-dir>/second-brain/SKILL.md` | package-managed | install, with a mandatory sha256 | upgrade, only if the file still matches the manifest sha256 | uninstall, only if it still matches | previous bytes saved in the backup | temp name `.SKILL.md.tmp.<txn-id>` inside the same directory; `--skill-source` and `--skill-dir` only together; warning `skill_installed_not_proof_of_host_loading`; an edited file is kept and reported |
| `$XDG_CONFIG_HOME/second-brain/**` | user-owned | user (never the installer) | never | never | none (never touched) | default `~/.config/second-brain`, including `config.toml`; macOS keeps `~/.config` |
| `$XDG_STATE_HOME/second-brain/**` | user-owned | user or the second-brain CLI, not the installer | never | never | none (never touched) | default `~/.local/state/second-brain`; index and state; a reinstall or uninstall leaves it as it is |
| `<source-root>/**` | user-owned | user | never | never | none (never touched) | the Markdown source notes; never read by the installer |
| `<any Hermes home>/**` | user-owned | user or Hermes | never | never | none (never touched) | profiles, `config.yaml`, `.env` and auth files; the installer never looks for or defaults to any Hermes home |
| `<skill-dir>/` | user-owned | user (must already exist) | never | never | none (never touched) | the directory itself and every other entry in it; never listed |
| `<bin-dir>/` | user-owned | user | never | never | none (never touched) | the directory and every entry except `second-brain` |
| `<root>/<unlisted entry>` | user-owned | user or another program | never | never | none (never touched) | anything under root that is not in the manifest is preserved and reported by status and uninstall |
| `<any path not in the manifest>` | user-owned | user or anything else, never the installer | never | never | none (never touched) | the installer owns only what it recorded |

### 5.3 Rules

- An overwrite or removal of a path is allowed only if the path is in the manifest and still matches it. A path
  that differs (user-modified) is preserved and reported.
- Preflight checks every target before the first change; one refusal means nothing changes.
- Paths under root that are symlinks are managed only if the manifest records them; `current` is the one
  expected symlink (D10).
- No operation and no flag purges user data. Uninstall leaves the user-owned rows exactly as they were.
- The version directory is the unit of retention: exactly the previous version is kept next to the current one.

## 6. Lifecycle state diagram

```
STATES  ABSENT -> INSTALLED(N) -> INSTALLED(N+1) + previous N   (INTERRUPTED = journal present, exit 5)

INSTALL / UPGRADE        one code path; a different wheel sha256 is an upgrade
  preflight              any refusal => exit 3, nothing changed
  lock                   flock on <root>/lock, busy => lock_busy
    crash after_lock             no journal yet: nothing to recover
  build versions/<id> off to the side, then verify (--version, doctor --json)
    crash after_version_built    orphan version dir only; recover removes it
    crash after_verify           same; verify failure aborts before any switch
  journal + backup, hash-verified before the first mutation
    crash after_journal          journal present, manifest id != target => ROLL BACK
    crash after_backup           ROLL BACK
  skill file (temp + os.replace)
    crash after_skill            ROLL BACK
  bin link (temp symlink + os.replace)
    crash after_bin              ROLL BACK
  current swap (temp symlink + os.replace)
    crash after_current          ROLL BACK
  manifest atomic replace        COMMIT: the only commit point
    crash after_manifest         manifest id == target => ROLL FORWARD (finish cleanup)
  remove journal, prune (keep exactly the previous version, remove older ones that still match)
    crash after_cleanup          whole new state; recover also removes leftover orphans and tmp/<txn-id>

ROLLBACK     rollback is refused (exit 3) without a retained previous version; else verify its files against its
             backed-up manifest, restore skill and bin link, repoint current, COMMIT; journaled like install
UNINSTALL    uninstall removes only manifest-listed items that still match; preserve and list the rest;
             remove <root> only if empty; a repeat finds nothing to do and exits 0
RECOVER      journal present: manifest id != journal target => ROLL BACK, == target => ROLL FORWARD;
             also removes <root>/tmp/<txn-id>, orphan version dirs and journal-listed temp files

INVARIANT    after any single crash plus recover: exactly the whole previous state or the whole new state;
             user data untouched. Crash tests simulate process death, not power loss.
```

## 7. Compatibility rule

"package installed" and "host loaded the skill" are separate facts with separate evidence. The installer
proves only the first: that the files named in the manifest exist with the recorded hashes, and that the new
venv answered `--version` and `doctor --json` before the switch. It does not run Hermes, does not look at a
Hermes home, and cannot know whether a running Hermes has discovered, loaded or called the skill. A successful
skill install therefore carries the warning `skill_installed_not_proof_of_host_loading`. Evidence that a host
loaded and used the skill is the separate host handshake (P1 receipts; AD-9 levels 1 to 3) and is recorded in
its own place, never inferred from an install result.

## 8. Open items outside P2

These stay open after P2.1 and are not decided or claimed here. Everything that needs CPython >=3.12 or macOS
is NOT RUN in the sandbox and stays NOT RUN there until a receipt exists; host receipts, including the one macOS row of the owner-supplied run 2, are recorded in RECORDED_HOST_RESULTS.md.

- **Release:** no public release. Signing: the owner decided on 2026-12-05 (owner chat) that there is none; the release is unsigned (B3 OWNER-ACCEPTED).
  Builder identity and epoch policy: the owner builds the real release himself on his Mac with the constant epoch 1700000000 (owner chat, 2026-12-05);
  STILL OPEN until his own build receipt exists (B4). Private and blocked.
- **License:** the MIT license text in the LICENSE file applies by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet. A license inventory is input only, not a review.
- **Provenance review:** no authorship or provenance review of the source tree.
- **CPython 3.12 and CPython 3.13:** NOT RUN for the installer until a receipt exists. Sandbox results are
  CPython 3.11.18 only and are never presented as evidence for a newer interpreter (AD-2).
- **macOS arm64:** two owner-supplied gate runs exist (not reproduced by any agent): run 1 has verdict FAIL (LG-UNIT only, a test defect fixed in the sandbox) and the later run 2 has verdict PASS. The result is
  TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none. The received files do not show, and these stay NOT RUN as separate facts: APFS rename and case-insensitivity
  behaviour, `F_FULLFSYNC`, `shasum -a 256 -c`, and whether `~/.local/bin` is on PATH. The P1 macOS results
  recorded in HOST_EVIDENCE_RUNBOOK.md concern the P1 test suite only, not the installer.
- **Real read-only mount and the production `.pyz` entry point:** NOT RUN.
- **NFS locking:** unknown; no claim is made for a root on NFS.
- **Power loss:** not tested; only process death is simulated (D6), and no claim is made for power loss.
- **`/etc/pip.conf`:** pip's system configuration is not controlled without root; the child environment of D10
  and `--isolated` are the only defence, and its behaviour on a real host is NOT RUN.
- **Base interpreter dependence:** a venv symlinks to the interpreter that created it. If that base
  interpreter is moved or removed, every version dir, including the rollback target, stops working;
  `status` reports it as `base_interpreter_missing`.
- **Skill name shadowing:** a skill with the same name elsewhere in a Hermes home is not detected.
- **Host evidence:** CPython >=3.12, macOS arm64 and a real Hermes handshake belong to the host cards
  HOST-L t_2fd1e956 and HOST-M t_aece4ee0.
