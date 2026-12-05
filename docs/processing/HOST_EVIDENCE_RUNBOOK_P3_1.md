# P3.1 host-evidence runbook (receipt P)

For the trusted orchestrator `default`, on a real Linux x86_64 host, without a human in the loop. It produces the host half
of the P3.1 evidence for the processing module ([PENDING_STATE_CONTRACT.md](PENDING_STATE_CONTRACT.md),
[P3_1_EVIDENCE.md](P3_1_EVIDENCE.md)): the processing tests and the whole test suite run once per available CPython 3.12 or
newer interpreter, the kill soak run twice per interpreter, and, only if it can be obtained without privilege, network or
installs, the real read-only mount tests. The P2 runbook ([../lifecycle/HOST_EVIDENCE_RUNBOOK_P2.md](../lifecycle/HOST_EVIDENCE_RUNBOOK_P2.md))
and the P1 runbook ([../HOST_EVIDENCE_RUNBOOK.md](../HOST_EVIDENCE_RUNBOOK.md)) are separate documents with separate
receipts; nothing here replaces them. Nothing in this runbook claims a result: a result exists only after a run, and only
in the receipt of that run.

## Rules (read first)

1. This runbook never touches a Hermes home, a Hermes profile, a Gateway or any real user data: no Gateway restart, no
   `hermes` command, no `~/.hermes`, no `~/.config/second-brain`, no `~/.local/*` of the operator. Every test child gets
   `HOME` and `TMPDIR` inside `$WORK`.
2. No repository writes. Work on a COPY of the worktree in a temporary directory. Never edit product code, tests,
   scripts or documents of the worktree; never commit, push, merge or deploy.
3. Never mark a result PASS by hand, never edit a log, never re-run until green without recording every run. A FAIL or an
   INCOMPLETE is reported as it is (section 8). The verdict of a row comes from `summarize_run.py` (section 5), nothing else.
4. No network access is needed or allowed; no package and no interpreter is installed into a host interpreter or into any
   persistent location. A toolchain that is missing (no pip, no setuptools, no wheel) is a recorded finding (section 8), never
   hidden and never a PASS.
5. A PASS is evidence for ONE interpreter x OS x arch row. It is not a support claim. Every receipt ends with the
   statement "no support claim".
6. One run per interpreter, one set of evidence files per interpreter, never merged. A second whole-suite run with `-v`
   (section 5) is the only allowed repeat and is recorded as a row of its own.
7. Power loss and macOS arm64 are NOT RUN in this phase. They are written as NOT RUN in the receipt with that reason; they
   are never emulated, never inferred from process-death results and never copied from a Linux row.

## 1. Preconditions and variables

```
set -u
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/p31-host-evidence.XXXXXX")
WORKTREE=<absolute path of the worktree of the card (the directory that holds pyproject.toml, processing/ and tests/)>
EVIDENCE="$WORK/evidence"
mkdir -p "$EVIDENCE" "$WORK/home" "$WORK/tmp"
echo "work dir: $WORK"
uname -srm | tee "$EVIDENCE/host-uname.txt"
command -v sha256sum tar
```

`WORK` must be outside the worktree. The host must be Linux x86_64 (`uname -srm` ends with `x86_64`); on any other host
write receipt P as `NOT RUN: not a Linux x86_64 host` and stop. Receipts record the date in UTC and the operator `default`.
`SECOND_BRAIN_CONFIG` and `SECOND_BRAIN_TEST_RO_SOURCE` must not be set in the environment of the test runs; the command
prefix below removes them.

Save this helper to `$WORK/probe.py` (standard library only). It prints the facts of the interpreter that runs it and
whether the interpreter is eligible (CPython 3.12 or newer). It prints no path.

```
import hashlib
import os
import platform
import sqlite3
import sys

implementation = platform.python_implementation()
eligible = implementation == "CPython" and sys.version_info >= (3, 12)
print("implementation:", implementation)
print("version:", platform.python_version())
print("identity:", hashlib.sha256(os.path.realpath(sys.executable).encode("utf-8")).hexdigest()[:16])
print("sqlite:", sqlite3.sqlite_version)
print("platform:", platform.platform(), platform.machine())
print("eligible:", "yes" if eligible else "no")
```

Save this helper to `$WORK/summarize_run.py` (standard library only). It only reads a log and prints one JSON line; it
changes nothing. It is the only source of a verdict. `unittest` mode reads a unittest log and the exit status; `soak` mode
reads the JSON line printed by `kill_soak`, the exit status and the expected number of iterations.

```
import json
import re
import sys

TOOLCHAIN = re.compile(r"No module named '?(pip|setuptools|wheel)\b|bdist_wheel|ensurepip")


def unittest_summary(log, exit_status):
    ran = re.search(r"^Ran (\d+) tests? in ", log, re.MULTILINE)
    status = re.findall(r"^(OK|FAILED)(?: \((.*)\))?$", log, re.MULTILINE)
    counts = dict(re.findall(r"(\w+)=(\d+)", status[-1][1])) if status else {}
    blocks = re.split(r"^={70}$", log, flags=re.MULTILINE)[1:]
    failures = []
    for block in blocks:
        head = re.match(r"\n(FAIL|ERROR): (.+?)\n", block)
        if head:
            failures.append({"kind": head.group(1), "test": head.group(2), "toolchain": bool(TOOLCHAIN.search(block))})
    skips = re.findall(r"^(\S+) \((\S+)\) \.\.\. skipped '(.*)'$", log, re.MULTILINE)
    summary = {
        "ran": int(ran.group(1)) if ran else None,
        "status": status[-1][0] if status else None,
        "skipped": int(counts.get("skipped", 0)),
        "failures": int(counts.get("failures", 0)),
        "errors": int(counts.get("errors", 0)),
        "failed_tests": failures,
        "skip_reasons": [{"test": f"{name} ({where})", "reason": reason} for name, where, reason in skips],
        "exit": exit_status,
    }
    if not ran or not status:
        summary["verdict"] = "INCOMPLETE"
        summary["reason"] = "no unittest summary in the log"
    elif status[-1][0] == "OK" and exit_status == 0:
        summary["verdict"] = "PASS"
    elif failures and all(item["toolchain"] for item in failures) and len(failures) == summary["failures"] + summary["errors"]:
        summary["verdict"] = "INCOMPLETE"
        summary["reason"] = "every failure is a missing toolchain component"
    else:
        summary["verdict"] = "FAIL"
    return summary


def soak_summary(text, exit_status, iterations):
    try:
        report = json.loads(text.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"verdict": "FAIL", "reason": "no JSON summary", "exit": exit_status}
    held = exit_status == 0 and report.get("ok") is True and report.get("iterations") == iterations
    return {"verdict": "PASS" if held else "FAIL", "exit": exit_status, **{key: report.get(key) for key in (
        "iterations", "killed", "completed_before_kill", "states_found_valid", "recoveries_by_action", "final_equals_reference", "python", "ok")}}


mode, log_path, exit_path = sys.argv[1:4]
with open(log_path, encoding="utf-8", errors="replace") as handle:
    text = handle.read()
with open(exit_path, encoding="utf-8") as handle:
    exit_status = int(re.search(r"exit=(\d+)", handle.read()).group(1))
if mode == "unittest":
    print(json.dumps(unittest_summary(text, exit_status), sort_keys=True))
else:
    print(json.dumps(soak_summary(text, exit_status, int(sys.argv[4])), sort_keys=True))
```

## 2. Host facts and interpreter candidates (record before running)

Candidates are the names `python3`, `python3.12`, `python3.13`, `python3.14`, `python3.15`, plus every interpreter that
`uv python list --only-installed` prints when `uv` exists (read-only; never `uv python install`, never `uv venv`, never a
download), plus any interpreter the host card lists.

```
for CAND in python3 python3.12 python3.13 python3.14 python3.15; do
  if command -v "$CAND" > /dev/null; then
    echo "== $CAND"; "$CAND" -VV; "$CAND" "$WORK/probe.py"
  else
    echo "== $CAND: not found"
  fi
done 2>&1 | tee "$EVIDENCE/candidates.txt"
command -v uv > /dev/null && uv python list --only-installed 2>&1 | tee "$EVIDENCE/uv-installed.txt"
```

Keep an interpreter only when `probe.py` prints `eligible: yes` (CPython 3.12 or newer). A candidate that is older, not
CPython or missing is listed in the receipt under NOT RUN with the reason; no interpreter is installed to fill a row. Two
names with the same `identity:` are one interpreter and one run. Give each kept interpreter a row label such as
`linux-x86_64-cpython-3.12.3` (lower case, no spaces) and set `PY` and `LABEL` for the sections below.

## 3. Copy the worktree to a temporary directory (no repository writes)

```
mkdir -p "$WORK/repo"
tar -C "$WORKTREE" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$WORK/repo" -xf -
cd "$WORK/repo"
ls processing/sb_processing/__init__.py tests/sbprocessing/kill_soak.py docs/lifecycle/P1_BASELINE.sha256 tests/fixtures/golden/notes
sha256sum --quiet -c docs/lifecycle/P1_BASELINE.sha256; echo "exit=$?" | tee "$EVIDENCE/baseline.exit.txt"
sha256sum docs/lifecycle/P1_BASELINE.sha256 | tee "$EVIDENCE/baseline.sha256.txt"
```

`sha256sum --quiet -c` prints nothing and exits 0 when the frozen P1 files are unchanged in the copy. Any other result is a
FAIL of the row `baseline`: record it, create a `[RECOVERY]` card (section 8) and stop; the copy is not the tree this
runbook was written for.

## 4. The command prefix

Every test and soak command below starts with this prefix, so the children see no real home, no config variable and a
temporary directory inside `$WORK`:

```
ENVP=(env -u SECOND_BRAIN_CONFIG -u SECOND_BRAIN_TEST_RO_SOURCE HOME="$WORK/home" TMPDIR="$WORK/tmp" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:installer:tests)
```

The commands are exactly the documented test commands (`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:installer:tests "$PY" -B -W error -m unittest discover ...`)
with the prefix in front of the interpreter.

## 5. Per interpreter: tests and soak

Run this block once per kept interpreter, from the copy, with its own `PY` and `LABEL`. The whole suite takes several
minutes and the soaks about ten minutes each, and one blocking command cannot send heartbeats: save the block as a script
file and run it in the background (with the terminal tool: `background=true`, notify on exit), then poll the evidence files
and call `kanban_heartbeat` on every poll (at least once an hour) while polling.

```
cd "$WORK/repo"
ENVP=(env -u SECOND_BRAIN_CONFIG -u SECOND_BRAIN_TEST_RO_SOURCE HOME="$WORK/home" TMPDIR="$WORK/tmp" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:installer:tests)
{ uname -srm; stat -f -c %T "$WORK/tmp"; "$PY" -VV; "$PY" "$WORK/probe.py"; } > "$EVIDENCE/facts-$LABEL.txt" 2>&1

# (a) the processing tests, verbose: Ran / OK / skipped / failed and every skip reason
"${ENVP[@]}" "$PY" -B -W error -m unittest discover -s tests/sbprocessing -t tests -v > "$EVIDENCE/fast-$LABEL.log" 2>&1
echo "exit=$?" > "$EVIDENCE/fast-$LABEL.exit.txt"
python3 -B "$WORK/summarize_run.py" unittest "$EVIDENCE/fast-$LABEL.log" "$EVIDENCE/fast-$LABEL.exit.txt" | tee "$EVIDENCE/fast-$LABEL.summary.json"

# (b) the WHOLE suite
"${ENVP[@]}" "$PY" -B -W error -m unittest discover -s tests -t tests > "$EVIDENCE/whole-$LABEL.log" 2>&1
echo "exit=$?" > "$EVIDENCE/whole-$LABEL.exit.txt"
python3 -B "$WORK/summarize_run.py" unittest "$EVIDENCE/whole-$LABEL.log" "$EVIDENCE/whole-$LABEL.exit.txt" | tee "$EVIDENCE/whole-$LABEL.summary.json"

# (c) the kill soak, two runs (seed 20261128, then seed 7), 300 iterations each, each into a new temporary --out
for SEED in 20261128 7; do
  "${ENVP[@]}" "$PY" -B -m sbprocessing.kill_soak --iterations 300 --seed "$SEED" --out "$WORK/soak-$LABEL-$SEED" > "$EVIDENCE/soak-$LABEL-seed$SEED.json" 2> "$EVIDENCE/soak-$LABEL-seed$SEED.stderr.txt"
  echo "exit=$?" > "$EVIDENCE/soak-$LABEL-seed$SEED.exit.txt"
  cp "$WORK/soak-$LABEL-$SEED/soak.json" "$EVIDENCE/soak-$LABEL-seed$SEED.full.json"
  python3 -B "$WORK/summarize_run.py" soak "$EVIDENCE/soak-$LABEL-seed$SEED.json" "$EVIDENCE/soak-$LABEL-seed$SEED.exit.txt" 300 | tee "$EVIDENCE/soak-$LABEL-seed$SEED.summary.json"
done
```

Notes on the block:

- `summarize_run.py` runs under the host's `python3`, never under the interpreter under test, so a broken candidate cannot
  produce its own verdict. Any CPython 3.8 or newer will do for the helper.
- The skip reasons of the processing tests are in the verbose log (`... skipped '<reason>'`) and in `skip_reasons` of the
  summary. Copy every one into the receipt. The whole-suite log of the card's command does not print skip reasons: when
  `skipped` of the whole run is larger than `skipped` of the processing run, run the whole suite ONE more time with `-v`
  added (log `whole-v-$LABEL.log`, same prefix, same helper) and record it as the row `whole-v`; its skip reasons are the
  ones to report.
- `kill_soak` refuses a `--out` that exists and is not empty; never reuse an `--out`. Exit status `0` means everything
  held, `1` it did not, `2` a usage error. The JSON line holds `iterations`, `killed`, `completed_before_kill`,
  `states_found_valid`, `recoveries_by_action`, `final_equals_reference`, `python` and `ok`. `killed` varies from run to run;
  `ok` is what counts. The soak is PROCESS-DEATH evidence (real SIGKILLs) on this one platform; it says nothing about
  power loss.
- A failure caused by a missing pip, setuptools or wheel toolchain is a toolchain finding. `summarize_run.py` marks every
  failed test whose block names a missing toolchain component (`toolchain: true`); if every failure is one of those the
  verdict of that row is INCOMPLETE, otherwise FAIL. List each toolchain finding by test name with its message under
  "toolchain findings" in the receipt (section 7). No toolchain is installed and no overlay is built by this runbook.
- The first command of the block writes the filesystem and interpreter facts of the row to `facts-$LABEL.txt`: kernel
  (`uname -srm`), the file-system type of the temporary directory that the tests use (`stat -f -c %T`), `python -VV` and the
  probe (CPython version, SQLite library version, platform). The state of the tests lives on that file system, so the receipt
  must name it.

## 6. Real read-only mount (only if obtainable without privilege, network or installs)

`tests/sbprocessing/test_read_only_mount.py` (class `HostReadOnlyMountTest`) and the P1 `tests/security/test_os_read_only_boundary.py`
need a directory on a REAL read-only mount that holds a copy of the synthetic golden notes, passed in
`SECOND_BRAIN_TEST_RO_SOURCE` (see [../SECURITY_TESTING.md](../SECURITY_TESTING.md)). Without the variable they skip; a
directory that is not on a read-only mount makes them fail before they attempt anything. Neither a `chmod` copy nor a
writable copy is mount evidence.

Allowed ways to get such a mount, in this order: (a) rootless podman with an image that already exists locally and holds
CPython 3.12 or newer, started with `--network none --pull=never` and the fixture mounted `:ro`; (b) a read-only bind or
mount that already exists on the host and that the host card names, holding the fixture. Not allowed: `sudo`, `mount`,
`unshare`, a pulled or built image, any network, any installation.

```
command -v podman && podman --version
podman images --format '{{.Repository}}:{{.Tag}} {{.ID}}' 2>&1 | tee "$EVIDENCE/podman-images.txt"
IMAGE=<a local image from the list above>
podman run --rm --network none --pull=never "$IMAGE" python3 -VV
```

Use an image only when the last command prints CPython 3.12 or newer. If podman is absent, rootless podman does not work,
no local image holds CPython 3.12 or newer, or no existing read-only mount is named by the card, write the row as
`NOT RUN` with that exact reason and go to section 7. If an image is usable:

```
cd "$WORK/repo"
mkdir -p "$WORK/ro-fixture"
cp -R tests/fixtures/golden/notes/. "$WORK/ro-fixture/"
RO_RUN=(podman run --rm --network none --pull=never --userns=keep-id
  -v "$WORK/ro-fixture":/ro-fixture:ro -v "$WORK/repo":/repo:ro
  -e SECOND_BRAIN_TEST_RO_SOURCE=/ro-fixture -e PYTHONDONTWRITEBYTECODE=1 -w /repo "$IMAGE")
"${RO_RUN[@]}" env PYTHONPATH=src:installer:tests python3 -B -W error -m unittest discover -s tests/sbprocessing -t tests -p test_read_only_mount.py -v > "$EVIDENCE/ro-processing.log" 2>&1
echo "exit=$?" > "$EVIDENCE/ro-processing.exit.txt"
"${RO_RUN[@]}" env PYTHONPATH=src python3 -B -W error -m unittest discover -s tests/security -t tests -p test_os_read_only_boundary.py -v > "$EVIDENCE/ro-p1-boundary.log" 2>&1
echo "exit=$?" > "$EVIDENCE/ro-p1-boundary.exit.txt"
for NAME in ro-processing ro-p1-boundary; do
  python3 -B "$WORK/summarize_run.py" unittest "$EVIDENCE/$NAME.log" "$EVIDENCE/$NAME.exit.txt" | tee "$EVIDENCE/$NAME.summary.json"
done
```

The second command is the P1 boundary test; run it only if the tests can run inside that image (it needs only the standard
library and `PYTHONPATH=src`); otherwise write that row as NOT RUN with the reason. In the processing run, the tests of
`HostReadOnlyMountTest` must show `ok`, not `skipped`: a run in which they were skipped (`skipped '<reason>'` for the
host class) is not mount evidence and the row is NOT RUN, whatever the exit status. The weak and control tests of
`test_read_only_mount.py` may run and pass; they are not mount evidence. Record the image name and id, the CPython version
printed by the image and the file-system facts of the mount (`findmnt -n -o OPTIONS /ro-fixture` inside the same image, if
`findmnt` exists there; otherwise the `ST_RDONLY` statement of the test log). The fixture is the synthetic golden notes;
the state directory of these runs is a temporary directory inside the container, never inside `/ro-fixture`.

## 7. Receipt and where to post it

Record the SHA-256 of every evidence file, then fill the receipt:

```
( cd "$EVIDENCE" && sha256sum -- * ) | tee "$WORK/evidence.sha256"
```

Copy the files of `$EVIDENCE` and `$WORK/evidence.sha256` into the orchestrator's OWN agent-output folder (a new
sub-folder `p3-1-host-evidence-$STAMP/` there), never into the repository and never into a Hermes home. Post the receipt as
`kanban_complete(summary, metadata)` of the host card: `summary` holds the receipt table and the statement below,
`metadata` holds the machine-readable verdicts per row and the sha256 list of the evidence files. Do not paste logs into
comments.

```
RECEIPT P (processing module P3.1)
date (UTC): <YYYY-MM-DDTHH:MM:SSZ>
operator: default
OS/arch: <uname -srm output>
file system of the test temporary directory: <stat -f -c %T output>
repository copy: <worktree card id and the sha256 of docs/lifecycle/P1_BASELINE.sha256 as copied>
interpreters run: <one line per interpreter: label, version, implementation, sqlite version>
rows:
| interpreter | step | verdict | counts | evidence files (sha256) |
|---|---|---|---|---|
| (all) | baseline (P1_BASELINE.sha256 on the copy) | PASS/FAIL | exit status | baseline.exit.txt <sha256> |
| <label> | processing tests (fast) | PASS/FAIL/INCOMPLETE | Ran N, OK/FAILED, skipped S, failed F | fast-<label>.log <sha256>, fast-<label>.summary.json <sha256> |
| <label> | whole suite | PASS/FAIL/INCOMPLETE | Ran N, OK/FAILED, skipped S, failed F | whole-<label>.log <sha256>, whole-<label>.summary.json <sha256> |
| <label> | whole suite -v (only when needed for skip reasons) | PASS/FAIL/INCOMPLETE | Ran N, skipped S | whole-v-<label>.log <sha256> |
| <label> | kill soak seed 20261128 x 300 | PASS/FAIL | killed K, completed C, ok | soak-<label>-seed20261128.json <sha256>, ...full.json <sha256> |
| <label> | kill soak seed 7 x 300 | PASS/FAIL | killed K, completed C, ok | soak-<label>-seed7.json <sha256>, ...full.json <sha256> |
| <image id> | real read-only mount: processing tests | PASS/FAIL/INCOMPLETE/NOT RUN | Ran N, skipped S | ro-processing.log <sha256> |
| <image id> | real read-only mount: P1 boundary test | PASS/FAIL/INCOMPLETE/NOT RUN | Ran N, skipped S | ro-p1-boundary.log <sha256> |
| (all) | power loss | NOT RUN | - | no evidence exists in this phase |
| (all) | macOS arm64 | NOT RUN | - | no evidence exists in this phase |
| <others> | every candidate interpreter that was not run | NOT RUN | - | reason per candidate |
skip list: <every skipped test of the processing run with its reason, and of the whole-v run if there is one>
toolchain findings: <every failure caused by a missing pip, setuptools or wheel: test name and message; or "none">
failed tests: <every failed or errored test by name, per interpreter; or "none">
NOT RUN: <every candidate not run and why; real read-only mount and why; power loss; macOS arm64; any other platform>
deviations: <anything done differently from this runbook, or "none">
cleanup done: <the temporary directory removed, yes/no, and what else was removed>
statement: no support claim. A PASS above is evidence for ONE interpreter x OS x arch row only.
```

The verdict column is copied from `summarize_run.py` (`verdict`), never typed by hand. The card that fills the host cells of
[P3_1_EVIDENCE.md](P3_1_EVIDENCE.md) copies from this receipt and from nothing else.

## 8. FAIL, INCOMPLETE and refusals

- `FAIL` of any row: the receipt says FAIL and names the first failing test (or the soak `problems`). Create a `[RECOVERY]`
  card for `sbarchitect` with the evidence files attached, the exact command and the interpreter label, and block the host
  card on it. Do not edit product code, do not retry until green, do not hide the run. A FAIL of a soak is a real finding:
  keep `soak-<label>-seed<N>.full.json` (it lists the problems).
- `INCOMPLETE`: the log has no unittest summary, or every failure is a missing toolchain component. A missing pip, setuptools
  or wheel is an environmental finding, never a reason for a `[RECOVERY]` card: list it under "toolchain findings" and "NOT RUN",
  and the host card COMPLETES. Any other INCOMPLETE (for example no summary line) gets a `[RECOVERY]` card.
- A crash of a helper or of the soak itself (exit status 2, a traceback): record stderr verbatim in the receipt and create a
  `[RECOVERY]` card.
- Only `PASS` from `summarize_run.py` may be written as PASS, and only for that interpreter x OS x arch row. INCOMPLETE is
  never reported as PASS.

## 9. Cleanup

```
cd /
rm -rf -- "$WORK"
```

Only after the evidence files are in the orchestrator's agent-output folder and the receipt is posted. The runbook created
nothing else: no files in the worktree, no state in any home directory, no process left running. Record "cleanup done" in the
receipt. If a soak or a test run was interrupted, check that no `python` child of the run is left (`ps -o pid,etime,args` of
your own user) before cleaning up.

## 10. Limits of this evidence

Process death (a real SIGKILL, `os._exit`) is not power loss: the soak and the crash matrix show what a killed process
leaves, not what a failing disk or a lost cache leaves. A run on one interpreter x OS x arch row says nothing about
another row. Locking on network file systems is unknown. A copy-based `chmod` is not a read-only mount. A host result is
evidence for what ran, nothing more; the sandbox results in [P3_1_EVIDENCE.md](P3_1_EVIDENCE.md) are CPython 3.11.18 only.
