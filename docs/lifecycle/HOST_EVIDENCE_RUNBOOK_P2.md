# P2 host-evidence runbook (receipts L and M)

This is the v4 runbook of the old wheel and is kept as history. The v5 runs on the wheel v2 follow [HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md](HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md); sha256 values of the old wheel (`e8c35b17...`) below describe that old wheel only and are not the current wheel.

For the trusted orchestrator `default`, on a real host, without a human in the loop. It produces the host half of the P2
evidence: the lifecycle gate ([LIFECYCLE_GATE.md](LIFECYCLE_GATE.md)) run once per available CPython 3.12 or newer
interpreter on Linux x86_64 (receipt L, card HOST-L) and, if and only if a real macOS arm64 runner is reachable, on macOS
arm64 (receipt M, card HOST-M). The P1 runbook ([../HOST_EVIDENCE_RUNBOOK.md](../HOST_EVIDENCE_RUNBOOK.md)) is a separate
document with separate receipts (A, B); nothing here replaces it.

## Rules (read first)

1. This runbook never touches a Hermes home, a Hermes profile, a Gateway or any real user data: no Gateway restart, no
   `hermes` command, no `~/.hermes`, no `~/.config/second-brain`, no `~/.local/*` of the operator. The harness runs every child with HOME and XDG_*
   inside its own temporary tree.
2. No repository writes. Work on a COPY of the worktree in a temporary directory. Never edit product code, tests,
   scripts or documents of the worktree; never commit, push, merge or deploy.
3. Never mark a verdict PASS by hand, never edit a report, never re-run until green without recording every run. A FAIL
   or INCOMPLETE is reported as it is (section 6).
4. No network access is needed or allowed for the harness; no package is installed into a host interpreter or into any
   persistent location. If an interpreter lacks `pip>=22.3` or `setuptools>=77` (the PEP 639 licence fields of `pyproject.toml`; no
   `wheel` distribution is needed from setuptools 77 on), that is a recorded finding: `LG-BUNDLE` is `not_run` and the gate is INCOMPLETE (exit 3), never FAIL, and
   `LG-UNIT` lists the tests it skipped for the missing component. The only way to supply a toolchain is the temporary
   toolchain overlay (section 4a), and only when the card names a local source.
5. A PASS is evidence for ONE interpreter x OS x arch row. It is not a support claim; claims need both OS rows plus human
   acceptance. Every receipt ends with the statement "no support claim".
6. One run per interpreter, one report pair per interpreter, never merged. Linux and macOS are never merged either.

## 1. Preconditions and variables

```
set -u
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/p2-host-evidence.XXXXXX")
WORKTREE=<absolute path of the worktree of the card (the directory that holds pyproject.toml and scripts/)>
mkdir -p "$WORK/evidence"
echo "work dir: $WORK"
```

`WORK` must be outside the worktree. Receipts record the date in UTC and the operator `default`.

## 2. Host facts (record before running)

```
uname -srm
```

Find every CPython 3.12 or newer interpreter on the host. Candidates are the names `python3.12`, `python3.13`,
`python3.14`, `python3.15` and `python3`, plus any interpreter the host card lists. For each candidate that exists:

```
PY=<candidate>      # for example python3.12
command -v "$PY"
"$PY" --version
"$PY" -m pip --version
"$PY" -m sqlite3 --version
```

`python -m sqlite3 --version` exists from CPython 3.12 on and prints the SQLite library version. Keep an interpreter
only when `--version` says CPython 3.12 or newer (the harness decides again from its own probe and records
`environment_ok`); a candidate that is older or missing is listed in the receipt under "NOT RUN" with the reason. A
candidate that has no pip, no setuptools or no wheel is still run once: the gate records which component is missing and
the verdict is INCOMPLETE for that environmental reason (section 4a, section 6). Two names that resolve to the same
interpreter are one run. Do not install interpreters.

Also check the checksum tool of the platform (the harness uses `sha256sum` on Linux and `shasum -a 256` on macOS):

```
command -v sha256sum || command -v shasum
```

## 3. Copy the worktree to a temporary directory (no repository writes)

```
mkdir -p "$WORK/repo"
tar -C "$WORKTREE" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$WORK/repo" -xf -
cd "$WORK/repo"
ls scripts/lifecycle_gate.py docs/lifecycle/P1_BASELINE.sha256 tests/fixtures/golden/SYNTHETIC_FIXTURE
```

The copy must contain `docs/lifecycle/P1_BASELINE.sha256` so that `LG-P1FROZEN` can run (without it that check is
`skip` and the verdict INCOMPLETE). The `.git` entry of a worktree is not copied; the harness does not need git.

## 4. Run the gate once per interpreter

Run the harness with the interpreter under test, from the copy, with `--out` outside the copy. `LABEL` names the row
(for example `linux-x86_64-cpython-3.12.3`).

```
LABEL=<row label, lower case, no spaces>
OUT="$WORK/out-$LABEL"
cd "$WORK/repo"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PY" -B scripts/lifecycle_gate.py --out "$OUT" > "$WORK/evidence/gate-$LABEL.stdout.txt" 2> "$WORK/evidence/gate-$LABEL.stderr.txt"
echo "exit=$?" | tee "$WORK/evidence/gate-$LABEL.exit.txt"
cp "$OUT/lifecycle_gate_report.json" "$WORK/evidence/lifecycle_gate_report.$LABEL.json"
cp "$OUT/lifecycle_gate_report.md" "$WORK/evidence/lifecycle_gate_report.$LABEL.md"
```

The whole run takes a few minutes (it builds the bundle and runs the whole unit suite), and one blocking command cannot
send heartbeats. Save the block above as a script file and run it in the background (with the terminal tool:
`background=true`, notify on exit), then poll its evidence files and call `kanban_heartbeat` on every poll (at least once
an hour) while polling. Exit status: `0` PASS, `1` FAIL, `3` INCOMPLETE, `2` refused (the harness
printed why on stderr and wrote no report; record that as a finding). If the harness script must run under a different
Python than the one that is tested, run it with any Python 3.11 or newer and add `--interpreter "$PY"`; the report then
records the facts of `$PY`, never its path. Repeat this section for every interpreter, each with its own `LABEL` and
`OUT`. Never reuse an `OUT` directory.

The report holds the SHA-256 of the six bundle files (`bundle_sha256`). They differ between interpreters and hosts when
the toolchain differs; cross-toolchain equality is unknown and is never claimed.

If the report says the toolchain is missing (`environment_reason` names pip or setuptools, `LG-BUNDLE` is `not_run`), the
plain row is finished: keep its report pair as it is. Continue with section 4a only if the card names a local source.

## 4a. Toolchain overlay (only after the plain run showed the toolchain missing)

The bundle build and the forged-wheel build run `<python> -m pip wheel --no-deps --no-build-isolation --no-index`, so the
interpreter under test itself needs `pip>=22.3` and `setuptools>=77`. The harness
has no feature to supply them; it only has `--interpreter`. The overlay is a temporary venv under `$WORK` that receives
pure-Python files copied from a local offline source, and the gate runs once more with `--interpreter` set to that venv's
python as a separate row. Rules:

- (a) Use it only after the plain run showed the toolchain missing and the card names a local source. Without both, do nothing here.
- (b) never the network, never `sudo`, never a host interpreter's site-packages, never a persistent location. The overlay venv lives under `$WORK` and is deleted at cleanup (section 9).
- (c) The overlay is files copied from the source named by the card and verified against the `RECORD` hashes of that source. Record the versions and the sha256 of each `RECORD` that the helper prints in the receipt line `toolchain:`.
- (d) A PASS or INCOMPLETE obtained that way is evidence for that interpreter plus that overlay, and the receipt says so. The report pair is its own row (`LABEL="$LABEL-overlay"`). cross-toolchain equality of bundle hashes is not claimed: the wheel hash depends on the setuptools version.
- (e) If the card names NO local source (the scout result says there is none), the toolchain-less row stays INCOMPLETE for an environmental reason: the HOST card COMPLETES (it is not blocked and creates no recovery card) and the receipt lists the missing component under NOT RUN.

Facts copied from the read-only scout (card t_72020847, run by `default` on the host; they are the scout's findings, not
re-run here):

- Recommended source S1: the local podman image `docker.io/library/python:3.11-slim` (image id 896edfbcbf0c), directory `/usr/local/lib/python3.11/site-packages`: pip 24.0, setuptools 79.0.1, wheel 0.46.3, packaging 26.3. `RECORD` sha256 begins: pip 678901740b48, setuptools 1502c7cf2990, wheel 22114df5c050, packaging c72404c2eacd.
- The scout copied the files out with `podman run --rm --network none --read-only --pull=never --userns=keep-id` and a bind-mounted output directory under its `$WORK` (no registry, no network). The image strips test directories and console scripts; their `RECORD` rows stay, and every file that is present matched its `RECORD` hash (0 mismatches).
- On CPython 3.14.9 (pip 26.2.2 native, no setuptools) a `venv --system-site-packages` plus the S1 setuptools files built exactly one wheel `hermes_second_brain-0.1.0-py3-none-any.whl` (46020 bytes, sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623). On CPython 3.12.3 (no pip) a `venv --without-pip` plus the S1 pip and setuptools files built the byte-identical wheel.
- The system setuptools 68.1.2 alone is not enough: it fails on 3.14.9 (`AttributeError: install_layout`) and has no `bdist_wheel` on 3.12.3 (it needs the `wheel` distribution).
- The wheel sha256 depends on the toolchain version (the files of one wheel are the same; the dist-info `METADATA` and `WHEEL` differ). The P1 wheel hash `3d5b472a...dc359` was built by an unrecorded toolchain and is not reproduced by setuptools 79.0.1; that is not a defect claim.
- Repeated in this repository's sandbox on CPython 3.11.18 only (not a host): the helper below copied the S1 files from the sandbox interpreter's site-packages (the same image content: `RECORD` sha256 equal for pip and setuptools), `python -m pip --version` worked in the overlay venv, one wheel with the same sha256 e8c35b17...6623 was built, and `scripts/lifecycle_gate.py --interpreter <overlay python>` recorded `LG-BUNDLE` `pass`.
- not exercised on a host: this helper, the gate with `--interpreter` set to an overlay, CPython 3.12 or newer with the helper's copy, and macOS.

Save this helper to `$WORK/toolchain_overlay.py` (standard library only). It takes the directory that holds the copied
source files (a `site-packages` layout), the overlay venv directory and the distribution names; it finds the venv's own
`lib/python3.<minor>/site-packages` itself (3.12 and 3.14 differ, nothing to type). It copies every file that the
`RECORD` of each named distribution lists (never rows outside site-packages, never `__pycache__`), checks every copied
file against the `RECORD` hash, prints the version and the sha256 of each `RECORD`, counts test files that the source
image stripped and exits 1 on any other missing file or any hash difference.

```
import base64
import csv
import hashlib
import pathlib
import shutil
import sys

source = pathlib.Path(sys.argv[1])
venv_dir = pathlib.Path(sys.argv[2])
wanted = sys.argv[3:]
(target,) = sorted(venv_dir.glob("lib/python3.*/site-packages"))


def digest(path):
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest()).rstrip(b"=").decode("ascii")


problems, copied, stripped = [], 0, 0
for name in wanted:
    (dist_info,) = sorted(source.glob(f"{name}-*.dist-info"))
    record = dist_info / "RECORD"
    print(f"{name} {dist_info.name[len(name) + 1:-len('.dist-info')]} RECORD sha256 {hashlib.sha256(record.read_bytes()).hexdigest()}")
    for relative, expected, _ in csv.reader(record.read_text(encoding="utf-8").splitlines()):
        parts = pathlib.PurePosixPath(relative).parts
        if parts[0] == ".." or "__pycache__" in parts:
            continue
        origin, destination = source / relative, target / relative
        if not origin.is_file():
            if {"test", "tests"} & set(parts[:-1]):
                stripped += 1  # container images delete test directories; their RECORD rows stay
            else:
                problems.append(f"missing in the source: {relative}")
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, destination)
        copied += 1
        if expected and digest(destination) != expected:
            problems.append(f"hash differs from RECORD: {relative}")
print(f"files copied: {copied}; test files absent from the source: {stripped}; problems: {len(problems)}")
for problem in problems:
    print("  " + problem)
sys.exit(1 if problems else 0)
```

```
OVERLAY="$WORK/overlay-$LABEL"
SRC_SITE=<directory under $WORK that holds the site-packages files copied out of the local source the card names>

# A: the interpreter has no pip (for example /usr/bin/python3.12): the overlay brings pip and setuptools.
"$PY" -m venv --without-pip "$OVERLAY"
python3 -B "$WORK/toolchain_overlay.py" "$SRC_SITE" "$OVERLAY" pip setuptools
# B: the interpreter has a native pip >=22.3 and only setuptools is missing (for example CPython 3.14.9 from uv):
#    "$PY" -m venv --system-site-packages "$OVERLAY"
#    python3 -B "$WORK/toolchain_overlay.py" "$SRC_SITE" "$OVERLAY" setuptools
# A source setuptools older than 77 is no candidate: it cannot build this project (the gate says INCOMPLETE).

"$OVERLAY/bin/python" -m pip --version
```

The helper must print `problems: 0` and exit 0; otherwise remove the overlay, record the helper output in the receipt and
treat the overlay row as NOT RUN. Then run the gate for the overlay as a row of its own (same block as section 4, new
label and `--interpreter`; the harness itself runs under `python3`):

```
LABEL="$LABEL-overlay"
OUT="$WORK/out-$LABEL"
cd "$WORK/repo"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B scripts/lifecycle_gate.py --out "$OUT" --interpreter "$OVERLAY/bin/python" > "$WORK/evidence/gate-$LABEL.stdout.txt" 2> "$WORK/evidence/gate-$LABEL.stderr.txt"
echo "exit=$?" | tee "$WORK/evidence/gate-$LABEL.exit.txt"
cp "$OUT/lifecycle_gate_report.json" "$WORK/evidence/lifecycle_gate_report.$LABEL.json"
cp "$OUT/lifecycle_gate_report.md" "$WORK/evidence/lifecycle_gate_report.$LABEL.md"
```

Run it in the background with heartbeats as in section 4. Section 5 prints its receipt lines and the reports are attached
like any other pair. The overlay never changes the plain row: both rows appear in the receipt.

## 5. Extract the receipt lines and attach the reports

Save this helper to `$WORK/receipt_lines.py` and run it on each report. It only reads the JSON and prints the lines the
receipt needs; it changes nothing.

```
import json
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
environment = report["environment"]
print("verdict:", report["verdict"], "| support_claim:", report["support_claim"], "| run_label:", report["run"]["run_label"])
for key in ("python_version", "python_implementation", "pip_version", "setuptools_version", "wheel_version", "sqlite_version", "platform", "machine", "fts5_available", "environment_ok", "environment_reason"):
    print(f"{key}: {environment[key]}")
print("bundle sha256:")
for name, digest in (report["bundle_sha256"] or {}).items():
    print(f"  {name}: {digest}")
print("| check | status | reason |")
for check in report["checks"]:
    print(f"| {check['id']} | {check['status']} | {check['reason'][:160]} |")
print("skipped tests (LG-UNIT):")
for check in report["checks"]:
    for skipped in check["evidence"].get("skipped", []):
        print(f"  {skipped['test']}: {skipped['reason']}")
print("not run / not satisfied:")
for reason in report["verdict_reasons"]:
    print("  -", reason)
print("not checked by the harness:")
for item in report["not_checked_by_harness"]:
    print("  -", item)
```

```
python3 -B "$WORK/receipt_lines.py" "$WORK/evidence/lifecycle_gate_report.$LABEL.json"
```

Attach both reports of every run to the host card with the Kanban tool (`kanban_attach`, base64 content, one call per file,
the file names above) and put the receipt (below) in the completion handoff of the card. Do not paste reports into
comments. Reports carry no secrets and no machine paths; if one does, stop and report it as a finding.

## 6. FAIL, INCOMPLETE and refusals

- `FAIL` (exit 1): the receipt says FAIL and names the first violation from `verdict_reasons`. Create a `[RECOVERY]`
  card for `sbarchitect` with the report attached, the exact check id and the command from `commands`, and block the
  host card on it. Do not edit product code, do not retry until green, do not hide the run. A `FAIL` of `LG-BUNDLE` with a
  complete toolchain is a real finding (the report records `pip_version`, `setuptools_version` and
  `wheel_version`) and is handled like any other FAIL; a missing toolchain alone is never a FAIL.
- `INCOMPLETE` (exit 3) on a CPython 3.12 or newer host: some check was `skip`, `not_run` or `sandbox_relaxed`, or the
  environment was not evidence. List every reason from `verdict_reasons` under "NOT RUN" and create a `[RECOVERY]` card
  for `sbarchitect` when a check could not run for a reason that the product or harness could fix. A missing `pip`,
  `setuptools` or `wheel` is never a reason for a `[RECOVERY]` card: it is an environmental finding that the gate words as
  `LG-BUNDLE: not run - ...` and `environment: ...`; list it under NOT RUN, add the overlay row of section 4a if the card
  names a local source, and if it names none the host card COMPLETES. INCOMPLETE is never reported as PASS.
- `refused` (exit 2) or a crash of the harness itself: record stderr verbatim in the receipt and create a `[RECOVERY]`
  card.
- Only a `PASS` verdict from the harness may be written as PASS, and only for that interpreter x OS x arch row.

## 7. Receipt template

Use `RECEIPT L` for Linux x86_64 and `RECEIPT M` for macOS arm64. Fill every field from the commands above; write
`NOT RUN` with the reason for anything not done.

```
RECEIPT <L|M>
date (UTC): <YYYY-MM-DDTHH:MM:SSZ>
operator: default
OS/arch: <uname -srm output>
repository copy: <worktree card id and the sha256 of docs/lifecycle/P1_BASELINE.sha256 as copied>
interpreters run: <one line per interpreter: version, implementation>
pip: <pip --version per interpreter>
toolchain: <setuptools/wheel/pip versions and source, or "host native">
           (for an overlay row: the versions, the source named by the card, the sha256 of each RECORD and the "files copied" and
           "problems" lines that toolchain_overlay.py printed; the row is evidence for that interpreter plus that overlay only)
sqlite: <sqlite version per interpreter>
bundle sha256 (per interpreter): wheel / pyz / SKILL.md / SHA256SUMS / PROVENANCE.json
harness verdict per interpreter: <label: PASS | FAIL | INCOMPLETE and exit code>
per-check status table (per interpreter): <the table printed by receipt_lines.py>
skip list (LG-UNIT): <every skipped test with its reason>
NOT RUN: <every candidate interpreter not run and why; macOS if no runner; every reason from verdict_reasons;
          host skill loading is NOT proven (installation only); power loss; support for any platform>
deviations: <anything done differently from this runbook, or "none">
cleanup done: <the temporary directory removed (overlay venvs included), yes/no, and what else was removed>
statement: no support claim. A PASS above is evidence for ONE interpreter x OS x arch row only.
```

## 8. macOS arm64 (receipt M)

Only if a real macOS arm64 runner is reachable for the card (HOST-M). Run sections 1 to 7 there with the host's own
interpreters (`shasum -a 256 -c` is the checksum tool; the `tar` flags used above also work with the macOS `bsdtar`). If no
real runner is reachable, write receipt M as `NOT RUN: no macOS arm64 runner is reachable` and stop: never emulate macOS
on Linux, never copy Linux results into receipt M, never claim a macOS row from a sandbox report.

macOS interpreters may be conda builds (a miniconda or conda environment), not python.org or Homebrew builds. For every interpreter record in receipt M
`sys.version`, `platform.platform()`, `platform.machine()` and whether the interpreter is a conda build (`conda`) or not. `socket.AF_INET6` is 30 on macOS and 10 on
Linux: never compare a socket family, or any other platform constant, with a Linux number in a receipt, a test or a report.

## 9. Cleanup

```
cd /
rm -rf -- "$WORK"
```

Only after the reports are attached to the card. The runbook created nothing else: no files in the worktree, no state in
any home directory, no process left running; the overlay venvs and the files copied out of the local source are inside
`$WORK` and are removed with it. Record "cleanup done" in the receipt. If `--keep-temp` was used, the
temporary tree the harness printed on stderr is removed as well.

## 10. Limits of this evidence

Process death (`os._exit(137)`) is not power loss. A checksum tool agreeing with `SHA256SUMS` does not prove who built
the bundle (unsigned). The skill installed by the lifecycle checks is not proof that Hermes loads it. Locking on network
file systems is unknown. A host result is evidence for what ran, nothing more.
