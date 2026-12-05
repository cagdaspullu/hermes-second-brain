# P2 lifecycle quality gate

The P2 lifecycle gate is the machine-checkable part of the Phase 3 exit gate: "fresh-user install and upgrade/uninstall
test ... user data survives rollback/uninstall; clean package artifact and checksum verification".
`scripts/lifecycle_gate.py` gathers machine-readable evidence for every element that a script can check, on whichever
interpreter runs it, and says plainly what it cannot check. It never fabricates a pass. Unit tests alone do not satisfy
the gate. It follows the conventions of the P1 gate ([../QUALITY_GATE.md](../QUALITY_GATE.md)): standard library only, an
outer-layer tool that is not part of the wheel, a pure `compute_verdict`, a recursion guard, reports in one directory.

Non-claims, stated once: this is not a release, not a claim of P1 human acceptance and not a platform support claim. The
report field `support_claim` is the constant string `"none"`.

## Running it

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B scripts/lifecycle_gate.py --out <dir> [--bundle DIR] [--source-fixture DIR] [--interpreter PATH] [--keep-temp]
```

| Argument | Meaning |
| --- | --- |
| `--out DIR` | required. Receives `lifecycle_gate_report.json` (`schema_version` 2) and `lifecycle_gate_report.md` and nothing else. Refused (exit 2) when it is inside the repository, inside the fixture, a file, or overlaps the harness's own temporary work directory |
| `--bundle DIR` | use this six-file bundle instead of building one. It is verified and tampered only on a copy; `LG-IMMUTABLE` proves it is unchanged |
| `--source-fixture DIR` | the synthetic notes. Defaults to `tests/fixtures/golden`. Any fixture, the default included, needs a regular file `SYNTHETIC_FIXTURE`, a `notes/` directory and `golden_queries.json`, else the harness refuses to start |
| `--interpreter PATH` | run every child process, and take the environment facts, under this interpreter (for example `python3.12`, or the python of a temporary toolchain overlay venv, see [HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md) section 4a). The report records the facts, never the path, and `run.run_label` names the row, so runs under several interpreters stay separate runs with separate reports |
| `--keep-temp` | keep the harness's temporary tree (printed on stderr). By default it is removed at the end |

The harness writes only the two report files into `--out` and its own temporary tree (under `TMPDIR`, removed at the
end). It never writes to the repository (`LG-IMMUTABLE` checks that). Every child process has a timeout; a timeout is a
FAIL of that check with the exact command recorded, never a hang.

Exit status: `0` PASS, `1` FAIL, `3` INCOMPLETE, `2` refused (bad arguments, unsafe paths, recursion; also a fault of the harness itself outside every check, reported as `lifecycle_gate: error: <Type>: <message>` on stderr with no report and no verdict).

Recursion guard: the harness sets `SECOND_BRAIN_LG_ACTIVE=1` in every child environment and refuses to start (exit 2) when
it is already set. `LG-UNIT` runs this repository's whole suite, which contains the harness's own tests; the tests that
start a real harness run skip themselves when that variable is set. Every skip is listed in the `LG-UNIT` evidence, and
the check reads the skip count that the unittest footer itself states (`OK (skipped=N)`, recorded as `skipped_count`):
when the listed skips are fewer than that number the check fails with `skip list incomplete: listed X of N`, so a skip
that the line parser cannot read is never hidden.

## Isolation of the children

Every child process (bundle build, installer, installed CLI, unit suite, probe) is started with an argument list (never a
shell) and an allow-listed environment: `PATH`, `LANG` and `LC_ALL` when set, `HOME` and `TMPDIR` inside the temporary tree,
`XDG_CONFIG_HOME`, `XDG_STATE_HOME`, `XDG_DATA_HOME` and `XDG_CACHE_HOME` inside the temporary tree for the lifecycle
checks, the constant `PYTHONDONTWRITEBYTECODE=1` and the recursion guard. No other variable of the parent reaches a child
(no `PIP_*`, no credentials, no `PYTHONPATH` except the one the harness sets for the source tree or the installer sources). The harness never reads
or writes a real Hermes home, real notes, the real user's `~/.config/second-brain` or `~/.local/*`. The "Hermes
look-alike" is a synthetic directory inside the temporary tree (`.env`, `config.yaml`, `skills/.hub/index.json`,
`skills/.bundled_manifest` and a sibling skill) that holds canary text; it is never a real Hermes home and the harness
never runs `hermes`.

## Verdict

`compute_verdict(check_results, environment)` is pure and unit-tested.

| Verdict | When |
| --- | --- |
| FAIL | any check failed (also a check that crashed or timed out, and a status outside `pass`, `fail`, `skip`, `not_run`, `sandbox_relaxed`, which is refused as an error) |
| INCOMPLETE | no failure, but a required check was `skip`, `not_run` or `sandbox_relaxed`, or is missing, or `environment_ok` is false |
| PASS | every required check is `pass`, none skipped, none `sandbox_relaxed`, and `environment_ok` is true |

`environment_ok` is true only for CPython 3.12 or later on POSIX with pip 22.3 or later, setuptools 77 or later and FTS5. The harness derives it
from the recorded facts as well as from the flag, so a report that claims it for Python 3.11 still cannot be PASS. For
Python before 3.12 the recorded reason is exactly `not CPython >=3.12 evidence`. A run in the 3.11 sandbox is therefore
INCOMPLETE by construction. All required checks are the thirteen below.

### Statuses

| Status | Meaning |
| --- | --- |
| `pass` | every assertion of the check held on the interpreter that ran it, through the production installer entry |
| `fail` | an assertion did not hold, a command timed out, or the check crashed; the reason names the first violation |
| `skip` | the check cannot apply on this machine (for example the baseline file is absent); the reason says why |
| `not_run` | a prerequisite is missing (no bundle, no forged wheel, no test runner, no build toolchain); the reason says which |
| `sandbox_relaxed` | every assertion held, but the installer commands ran through the TEST-ONLY relaxed composition because this interpreter is not CPython 3.12 or newer. It can never make the verdict PASS |

On an interpreter the shipped installer refuses (CPython before 3.12) the harness cannot use the production entry. It
runs the installer through `tests/lifecycle/installer_test_runner.py` (found by file path in the repository, never
shipped), which relaxes only the environment policy and pip's `--ignore-requires-python`. The harness never relaxes the
shipped installer. The production `.pyz` entry is still run once and its observed refusal is recorded
(`production_entry_observed`: exit 3 and "requires CPython 3.12 or newer") in the `LG-FRESH` evidence. The hard kill of
`LG-INTERRUPT` always uses the same test-only runner, because the production entry has no crash hook and must not get
one; on CPython 3.12 or later its relaxation has no effect, so that step does not demote the result.

### The build toolchain: missing is INCOMPLETE, never FAIL

A missing build toolchain is an environment fact, not a defect of the product or of the gate. The bundle build and the
forged-wheel build run `<python> -m pip wheel --no-deps --no-build-isolation --no-index`, so the interpreter under test
itself needs pip 22.3 or later and setuptools 77 or later (the `license` and `license-files` fields of PEP 639 in `pyproject.toml`; setuptools 77 needs no separate `wheel` distribution). The environment probe records `pip_version`, `setuptools_version` and `wheel_version` (`null` when absent), and
the harness decides from those recorded facts, never from parsing the output of a failed child. A missing toolchain is `not_run`, never `fail`:

- The reason texts are exactly `pip >=22.3 not available for this interpreter` and `setuptools >=77 not available for this interpreter`. Either one makes `environment_ok` false, so the verdict can never be PASS. A host with an older setuptools is therefore INCOMPLETE, never a FAIL.
- `LG-BUNDLE` (when it builds the bundle; a given `--bundle` needs no build) and the forged-wheel build, which `LG-DRYRUN`, `LG-NOCLOBBER`, `LG-UPGRADE`, `LG-INTERRUPT` and `LG-ROLLBACK` use, check the recorded facts before any build starts. A missing component makes the check `not_run` with a reason that names it, so the verdict is INCOMPLETE (exit 3). Every installer command also stops as `not_run` when pip is missing, because the installer itself refuses such an interpreter (`pip_missing`).
- A step fails as `fail` only when the recorded facts say the toolchain is complete and the build or command still failed: a real defect is never softened into `not_run`.
- `LG-UNIT`: a unit test that needs real pip or an offline wheel build skips itself through one helper, `require_toolchain` in `tests/lifecycle/toolchain_support.py`, which decides from installed versions only (never by running a build and catching its failure). Every such skip is listed in the `LG-UNIT` evidence and keeps the verdict INCOMPLETE. A test whose subject is the installer's own refusal for a missing pip (`pip_missing`, `pip_too_old`, `no_interpreter`) keeps running with fakes.
- The gate has no feature to install a toolchain. How a host operator may supply one offline, without touching any host interpreter, is the temporary overlay of [HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md) section 4a.

## The checks

| Check | What it checks | What it does NOT prove |
| --- | --- | --- |
| `LG-ENV` | interpreter, SQLite, pip, platform and FTS5 facts (path-free), `environment_ok` and its reason, which installer entry the lifecycle checks used | support of that platform; other interpreters |
| `LG-BUNDLE` | `scripts/release_bundle.py build` (epoch 1700000000) or the given `--bundle`; `release_bundle.py verify` (with `--source-root` for a bundle this run built); the platform tool `sha256sum -c SHA256SUMS` or `shasum -a 256 -c SHA256SUMS` on the bundle (and its refusal of a tampered copy); verify fails on a copy with one flipped byte of the wheel. The bundle must hold exactly one sdist (`hermes_second_brain-<version>.tar.gz`), else the check fails before anything is verified; `verify` itself checks the sdist (see [RELEASE_ARTIFACT.md](RELEASE_ARTIFACT.md)). If neither tool exists the evidence says "not exercised". `not_run` when the recorded facts say pip or setuptools >=77 is missing (see the build toolchain section); `fail` only when the facts say the toolchain is complete and a step still failed | signing, provenance review, or equality of a bundle across toolchains or hosts (a bundle built here has its own hashes) |
| `LG-FRESH` | a fresh install from the bundle through the production entry (`python3 second-brain-installer.pyz install ... --checksums SHA256SUMS`) into a new install root with HOME and XDG in the temp tree; installed `second-brain --version`, `doctor --json` exit 0, `index` and all 18 golden queries through the INSTALLED CLI (every hit's citation resolves with `resolve_citation`); the installed `SKILL.md` bytes equal the bundle's. The result says "installation only - host skill loading is NOT proven" | that Hermes (or any host) loads the skill, or any host handshake |
| `LG-IDEMPOTENT` | a repeat install is `unchanged` (exit 0) and `status` is read-only; the whole tree snapshot (SHA-256, mode, mtime, size) is equal | behaviour after a partial earlier failure (see `LG-INTERRUPT`) |
| `LG-DRYRUN` | `--dry-run` install, upgrade, uninstall and a refused rollback (`no_rollback_target`) each leave the whole tree snapshot equal; the dry-run install does not create the root | that a real run does exactly what the dry-run listed (the plans are compared in the unit tests, not here) |
| `LG-NOCLOBBER` | four unsafe targets are refused with exit 3 and the whole tree is identical afterwards: `--prefix` equal to the seeded config dir (`root_overlaps_user_data`), a `--prefix` that is a non-empty directory with a user file (`root_not_dedicated`), a foreign file at the bin link (`bin_target_foreign`), a foreign `skills/second-brain/SKILL.md` (`skill_target_foreign`); then install, upgrade, rollback and uninstall with the seeded config, state and Hermes look-alike canary files compared (bytes, mode, mtime) after EVERY installer and installed-CLI command of every check | protection against a hostile same-user process or races outside the lock |
| `LG-UPGRADE` | 0.1.0 to a forged 0.1.1 wheel built in a temp copy of `pyproject.toml`, `README.md`, `LICENSE` and `src/` with the version string changed (never in the repository): `upgraded`, installed CLI prints the new version, manifest `version_id` and `previous_id`, the previous version directory retained, `status` clean, previously indexed data still searchable, the repeat is `unchanged` | a real second release; the forged wheel is a test double |
| `LG-INTERRUPT` | the upgrade is killed with `os._exit(137)` at `after_journal`, `after_current` and `after_manifest`: `status` exits 5 while `journal.json` exists, `recover` exits 0 `recovered`, then `status` is clean and the tree equals the whole previous or the whole new state (the new state is compared apart from pip's `direct_url.json` and `RECORD`), no journal, no `tmp/<txn>`, no version directory outside the manifest, a second `recover` changes nothing, the installed CLI prints the version of the settled state. Kills at `after_lock`, `after_version_built` and `after_verify` are recorded as OBSERVED (journal present?, `status` exit) and the next install must repair them and succeed | power loss, `fsync` ordering, NFS locks, or any claim beyond process death |
| `LG-ROLLBACK` | `rolled_back`; installed CLI prints the old version; manifest `version_id` is the old id and `previous_id` is null; the version rolled back from is pruned; `status` clean; skill bytes equal the bundle's; indexed data and sentinels intact; a second rollback is refused (`no_rollback_target`, exit 3) | rollback after more than one upgrade (there is one retained version) |
| `LG-UNINSTALL` | a clean uninstall removes the bin link, skill, `current`, versions, manifest and the empty root; user config, state and look-alike files are identical; a repeated uninstall is `unchanged`. In a second world a user-modified `SKILL.md` and a user file inside the root are preserved byte for byte and reported under `preserved` (exit 0) | deletion of version trees can be undone: it cannot (uninstall rolls forward after its first deletion) |
| `LG-UNIT` | the whole suite, `python3 -B -W error -m unittest discover -s tests -v` with `PYTHONPATH=src`: exit 0, at least one test, at least one test under `tests/lifecycle`; the exact skip list is in the evidence | that the tests are sufficient; the OS-level read-only mount tests stay skipped without a real mount |
| `LG-P1FROZEN` | every file of `docs/lifecycle/P1_BASELINE.sha256` has its recorded SHA-256 (checked in Python, and with `sha256sum --quiet -c` when that tool exists; both must agree). `skip` with the reason when the baseline file is absent (an extracted copy) | that P1 behaviour is correct, only that its files are unchanged |
| `LG-IMMUTABLE` | the fixture tree, the repository tree (without `.git`) and a given `--bundle` are identical before and after the whole run (listing, SHA-256, mode, mtime, size). It runs last. A `__pycache__` created in the repository is a failure | anything outside those trees |

## What the report contains

`lifecycle_gate_report.json` keys: `schema_version` (2: the environment block gained `setuptools_version` and `wheel_version`), `support_claim` (always `"none"`), `verdict`, `verdict_reasons`,
`generated_utc`, `environment` (`python_version`, `python_implementation`, `sqlite_version`, `platform`, `system`,
`machine`, `os_name`, `pip_version`, `setuptools_version`, `wheel_version`, `fts5_available`, `environment_ok`, `environment_reason`: no interpreter path, host
name or user), `run` (`run_label`, `harness_python`, `interpreter_option_used`, `installer_entry_for_lifecycle_checks`,
`bundle_given`, `support_claim`), `bundle_sha256` (the six bundle files, from `LG-BUNDLE`; the sdist is one of them), `checks` (one entry per
required check, in a fixed order: `id`, `title`, `status`, `reason`, `commands`, `evidence`, `duration_seconds`; a check
that never ran is listed as `not_run`) and `not_checked_by_harness`. `commands` are the exact argument lists with the
machine paths replaced by `<python>`, `<repo>`, `<work>`, `<world>` and `<bundle>`; they carry no secrets because the
harness holds none. The same replacement is applied, before the tail window is cut, to every child output text kept in a
`reason` or in `evidence` (for example the `output_tail` of a failed `LG-UNIT`). The Markdown report repeats the verdict, the reasons, the environment, the check table, the
commands, every skipped test and the not-checked list.

## Support-claim rule

A PASS is evidence for ONE interpreter x OS x arch row; it is not a support claim; claims need both OS rows plus human
acceptance. Nothing in this gate or its reports is an acceptance of P1, a
release or a statement of support for macOS arm64 or any other platform. Sandbox results (CPython 3.11.18) are
`sandbox_relaxed` at best and appear only as sandbox evidence, never as a matrix row. A report from a Mac states the Mac
in `environment.platform`; this document never says that host was run unless a receipt says so.

## What the gate does not check

- Host skill loading: the installed `SKILL.md` proves installation only; whether Hermes loads it is NOT proven. The host
  handshake (receipt B of [../HOST_EVIDENCE_RUNBOOK.md](../HOST_EVIDENCE_RUNBOOK.md)) is a separate layer.
- Platform support, a public release, signing, licence and provenance review: the bundle is private-blocked.
- Power loss: the kill tests end a process; no claim about unlink or rename order after power loss.
- Anything on a real Hermes home, real notes or production data: only synthetic data in a temporary tree is used.
- NOT RUN in the sandbox: CPython 3.12 or later, macOS arm64, the production `.pyz` on a supported interpreter, the
  platform checksum tool `shasum -a 256 -c`, a real read-only mount. The host cards HOST-L and HOST-M run those through
  [HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md).

The harness's own tests are `tests/lifecycle/test_lifecycle_gate_*.py`; the helpers are
`tests/lifecycle/lifecycle_gate_support.py`.
