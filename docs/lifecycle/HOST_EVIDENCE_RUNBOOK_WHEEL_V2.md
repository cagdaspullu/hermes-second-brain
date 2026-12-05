# Host evidence runbook for wheel v2 (WV2)

For the trusted orchestrator `default`, on a real host, without a human in the loop. It produces the host half of the evidence for the
wheel v2 bundle (a bundle prepared for a package index; nothing is published): the bundle check, the lifecycle gate once per
interpreter (Path A, [LIFECYCLE_GATE.md](LIFECYCLE_GATE.md)), the install-skill harness `scripts/skill_command_check.py`
(contract section 8 of [WHEEL_V2_CONTRACT.md](WHEEL_V2_CONTRACT.md)), the Path B installs with pip and uv
(section 15 of [INSTALL.md](INSTALL.md)), an optional offline metadata check and the informational sdist rebuild. It is written to be
followed copy-paste; the earlier runbook ([HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md)) is the source of the gate
invocation and of the toolchain overlay, and nothing here replaces it.

Status: written by card WV2-8 (the harness and this runbook); the host steps are run by the trusted `default` profile, and the author never runs them; only the sandbox ran: the harness `--cli` mode against a shim that runs this
source tree on CPython 3.11.18 (sandbox only). Path A mode of the harness (`--pyz`) needs CPython 3.12 or newer and the real installer:
it was exercised only with a fake runner and is NOT RUN for real. There is no host evidence for any step below until the host card
records a receipt; this document is never itself a receipt.

## 1. Rules (read first)

1. No Hermes home, no Hermes profile, no Gateway and no real user data is touched: no Gateway restart, no `hermes` command, no
   `~/.config/second-brain` or `~/.local/*` of the operator. The harness and the gate run every child with HOME and the XDG variables inside
   their own temporary tree.
2. Work on a COPY of the repository. Commands write only into `$WORK` and into the temporary trees of the tools, never into `$REPO` and never into `$BUNDLE`.
   Never edit product code, tests, scripts or documents; never commit, push, merge or deploy; never upload anything.
3. Never mark a verdict PASS by hand, never edit a report, never re-run until green without recording every run. A failed or ambiguous step is recorded as such; never fabricate a pass (section F).
4. No step of this runbook uses the network. pip runs with `--no-index`, uv with `--offline`, the metadata check is local. No software is installed: no interpreter, no package into a host
   interpreter, no pipx, no uv, no twine. The only installs are the wheel of the bundle into new venvs and uv tool directories under `$WORK`, which are removed with it.
5. Standard-library and POSIX tools only: `sha256sum`, `tar`, `sed`, `tail`, `ls`, `tee`, `uname`.
6. A PASS is evidence for ONE interpreter x tool x OS x arch row. It is not a support claim. One run per row, one report per run, never merged; the wheel hash depends on the
   toolchain that built it, so receipts of a different bundle are not receipts of this one.
7. Non-claims, stated once for every receipt of this runbook: Not published, not signed, not a release, no support claim, no platform claim, host skill loading is not proven by installation, no legal opinion, no "clean/safe/approved" for provenance, pipx NOT RUN unless a host receipt exists, macOS NOT RUN unless the owner's receipt is recorded by a later card.

## 2. Variables and host facts

Set the two placeholders by hand to the directories the card names. `$BUNDLE` is the six-file bundle (wheel, sdist, `second-brain-installer.pyz`, `SKILL.md`, `SHA256SUMS`,
`PROVENANCE.json`), read only. `$REPO` is a copy of the worktree made as section 3 of [HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md) describes.

```
set -u
export REPO=/path/to/the/repository/copy
export BUNDLE=/path/to/the/bundle
WORK=$(mktemp -d "${TMPDIR:-/tmp}/wv2-host-evidence.XXXXXX")
EV="$WORK/evidence"
mkdir -p "$EV"
echo "work dir: $WORK"
```

`$WORK` must be outside `$REPO` and `$BUNDLE`. Record the facts of the host before any run:

```
uname -srm
PY312=$(command -v python3.12)
PY314=$(command -v python3.14)
"$PY312" --version
"$PY314" --version
"$PY312" -m sqlite3 --version
"$PY314" -m sqlite3 --version
sha256sum --version
```

The receipt ids of this runbook name CPython 3.12.3 and 3.14.9. An interpreter whose `--version` prints another version is not renamed: its rows are NOT RUN and the receipt lists what
`--version` printed. A missing interpreter is NOT RUN with the output of `command -v`. Never install an interpreter.

The harness runs under any CPython 3.11 or newer called `python3`; the interpreter under test is always named by `$PY`.

## A. Bundle check

The bundle has exactly six files. Check the checksums, run the verifier of the repository on the bundle with the source cross-checks, and record the six hashes (the receipts name the
wheel, the sdist, `second-brain-installer.pyz`, `SKILL.md`, `SHA256SUMS` and `PROVENANCE.json`):

```
cd "$BUNDLE" && sha256sum -c SHA256SUMS
python3 -B "$REPO/scripts/release_bundle.py" verify "$BUNDLE" --source-root "$REPO"
ls "$BUNDLE"
cd "$BUNDLE" && sha256sum hermes_second_brain-*-py3-none-any.whl hermes_second_brain-*.tar.gz second-brain-installer.pyz SKILL.md SHA256SUMS PROVENANCE.json | tee "$EV/bundle-sha256.txt"
```

`SHA256SUMS` lists five of the six files (never itself), so `sha256sum -c` prints five `OK` lines. `verify` is read-only and runs nothing from the bundle. Both exit 0 on a good bundle. A different exit
status, or a listing that is not exactly six files, is a FAIL of this step (section F). Passing both does not make the bundle trusted: the list is unsigned and detects corruption only.

## B. Path A: lifecycle gate and install-skill harness

Two interpreters, two rows each: the plain row and the toolchain overlay row. The invocation of the gate, the overlay rule and the helper are those of section 4 and section 4a of
[HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md); the checks are in [LIFECYCLE_GATE.md](LIFECYCLE_GATE.md). The receipt ids are:

| Interpreter | Plain row | Overlay row |
| --- | --- | --- |
| CPython 3.12.3 | `P2-L-v5-cp3.12.3-plain` | `P2-L-v5-cp3.12.3-overlay` |
| CPython 3.14.9 | `P2-L-v5-cp3.14.9-plain` | `P2-L-v5-cp3.14.9-overlay` |

### B1. The toolchain probe (setuptools>=77 rule)

The build of the bundle and of the forged wheel runs `<python> -m pip wheel --no-deps --no-build-isolation --no-index`, so the interpreter under test itself needs pip 22.3 or newer and
setuptools 77 or newer (the licence fields of PEP 639). Probe each interpreter and keep the output:

```
PY=$PY312
RID=P2-L-v5-cp3.12.3-plain
"$PY" -m pip --version > "$EV/pip-$RID.txt" 2>&1
"$PY" -m pip show setuptools >> "$EV/pip-$RID.txt" 2>&1
cat "$EV/pip-$RID.txt"
```

A host that lacks pip 22.3 or setuptools 77 records INCOMPLETE as an environment fact, with the probe output, for that plain row: the gate says so itself (`LG-BUNDLE: not run`, `environment_ok` false, exit 3)
and the verdict is INCOMPLETE, never FAIL. That is not a reason for a `[RECOVERY]` card. Supply a toolchain only by the overlay below, and only when the card names a local source (section 4a of
[HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md): a temporary venv under `$WORK` that receives copied files verified against their `RECORD` hashes; never the network, never a host interpreter's
site-packages). Without a named source the overlay row is NOT RUN with the probe output and the host card still completes.

### B2. The gate, plain row

Run the gate from the copy with `--out` outside it (the copied invocation; one run per row, never reuse an `OUT`). It takes minutes: run it in the background and send a heartbeat on every poll.

```
OUT="$WORK/out-$RID"
cd "$REPO" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PY" -B scripts/lifecycle_gate.py --out "$OUT" > "$EV/gate-$RID.stdout.txt" 2> "$EV/gate-$RID.stderr.txt"
echo "exit=$?" | tee "$EV/gate-$RID.exit.txt"
cp "$OUT/lifecycle_gate_report.json" "$EV/lifecycle_gate_report.$RID.json"
cp "$OUT/lifecycle_gate_report.md" "$EV/lifecycle_gate_report.$RID.md"
```

Exit `0` PASS, `1` FAIL, `3` INCOMPLETE, `2` refused. The gate builds its own bundle when it is not given one, so its `bundle_sha256` can differ from `$BUNDLE` (toolchain). To run the gate on the supplied
bundle instead (a row of its own, only when the card says so; its receipt id gets the suffix `-given` in the card comment, not in this runbook's table), add `--bundle`:

```
cd "$REPO" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PY" -B scripts/lifecycle_gate.py --out "$OUT-given" --bundle "$BUNDLE" > "$EV/gate-$RID-given.stdout.txt" 2> "$EV/gate-$RID-given.stderr.txt"
```

### B3. The gate, overlay row

Only after the plain row showed the toolchain missing and the card names a local source. Build the overlay venv exactly as section 4a does (save its helper as `$WORK/toolchain_overlay.py`; it must print
`problems: 0`), then run the gate once more with `--interpreter` as a row of its own. `SRC_SITE` is the directory the card names:

```
RID=P2-L-v5-cp3.12.3-overlay
OVERLAY="$WORK/overlay-$RID"
"$PY" -m venv --without-pip "$OVERLAY"
python3 -B "$WORK/toolchain_overlay.py" "$SRC_SITE" "$OVERLAY" pip setuptools
"$OVERLAY/bin/python" -m pip --version
"$OVERLAY/bin/python" -m pip show setuptools
OUT="$WORK/out-$RID"
cd "$REPO" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -B scripts/lifecycle_gate.py --out "$OUT" --interpreter "$OVERLAY/bin/python" > "$EV/gate-$RID.stdout.txt" 2> "$EV/gate-$RID.stderr.txt"
echo "exit=$?" | tee "$EV/gate-$RID.exit.txt"
cp "$OUT/lifecycle_gate_report.json" "$EV/lifecycle_gate_report.$RID.json"
cp "$OUT/lifecycle_gate_report.md" "$EV/lifecycle_gate_report.$RID.md"
```

For an interpreter that has a native pip and only lacks setuptools (for example a CPython 3.14.9 from uv) create the overlay with `"$PY" -m venv --system-site-packages "$OVERLAY"` and name only `setuptools` to the helper, as section 4a says.
A source setuptools older than 77 is no candidate. The overlay row is evidence for that interpreter plus that overlay only; the plain row is never changed by it. Repeat B1 to B3 for CPython 3.14.9 with `PY=$PY314` and the ids
`P2-L-v5-cp3.14.9-plain` and `P2-L-v5-cp3.14.9-overlay`.

### B4. The install-skill harness, Path A

The harness `scripts/skill_command_check.py` runs the installer `second-brain-installer.pyz` into a temporary default install root (`--skill-source`, `--skill-dir`), then runs the
install-skill scenarios against the installed command, then the installer again for the interplay cases. It needs an interpreter that the installer accepts: CPython 3.12 or newer with pip 22.3 or newer. Use `$PY` of a row whose
probe showed pip, otherwise the overlay python of that interpreter; if neither has pip the harness row is NOT RUN with the probe output (never FAIL: the installer would refuse with `pip_missing`, an environment fact). The label is the receipt id:

```
python3 -B "$REPO/scripts/skill_command_check.py" --pyz "$BUNDLE/second-brain-installer.pyz" --python "$PY" --bundle "$BUNDLE" --json-out "$EV/skillcheck-$RID.json" --label "$RID" > "$EV/skillcheck-$RID.stdout.txt"
echo "exit=$?" | tee "$EV/skillcheck-$RID.exit.txt"
sha256sum "$EV/skillcheck-$RID.json"
```

For the overlay row the same command takes the overlay python (keep `RID` of the overlay row):

```
python3 -B "$REPO/scripts/skill_command_check.py" --pyz "$BUNDLE/second-brain-installer.pyz" --python "$OVERLAY/bin/python" --bundle "$BUNDLE" --json-out "$EV/skillcheck-$RID.json" --label "$RID" > "$EV/skillcheck-$RID.stdout.txt"
```

Run it once per row that has a usable interpreter; the `sha256sum` line is the harness report digest of the receipt.

What the harness prints and means: one line per scenario (`S01` to `S10` against the installed command, `A01` to `A05` for the installer), the verdict and the report digest. Exit codes: exit 0 PASS, 1 FAIL, 3 INCOMPLETE, 2 refused. PASS needs every
scenario to pass. A scenario that did not run is `not_run` with its reason and makes the verdict INCOMPLETE, never PASS: `S09` (the read-only directory) is `not_run` when the process runs as root or holds a DAC override, and the whole Path A group is `not_run`
on an interpreter below CPython 3.12. A pass is never reported without an observation. Limits that the report states itself: a read that leaves no trace is not observable (the audit-hook unit tests cover reads), and host skill loading is not proven by installation.
`A04` documents existing installer behaviour: the installer refuses a `second-brain/SKILL.md` it does not own, with its own `skill_target_foreign` (exit 3).

## C. Path B: pip and uv, then the install-skill harness

The forms are those of section 15 of [INSTALL.md](INSTALL.md), as the earlier Path B receipts of section 9 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md) ran them; the new receipts for this bundle are `PB-L-v2-pip-cp3.14.9`, `PB-L-v2-pip-cp3.12.3`,
`PB-L-v2-uv-cp3.14.9`, `PB-L-v2-uv-cp3.12.3` and `PB-L-v2-pipx-notrun`. Path B has no manifest, no rollback target, no drift detection and no ownership rule; the checks below are about the installed command only. Take the wheel and its hash from the verified bundle:

```
WHEEL=$(ls "$BUNDLE"/hermes_second_brain-*-py3-none-any.whl)
WHEEL_SHA256=$(sed -n 's/^\([0-9a-f]\{64\}\)  hermes_second_brain-.*-py3-none-any\.whl$/\1/p' "$BUNDLE/SHA256SUMS")
echo "$WHEEL_SHA256"
```

### C1. pip (once per interpreter)

Set `PY=$PY314` with `RID=PB-L-v2-pip-cp3.14.9`, then again with `PY=$PY312` and `RID=PB-L-v2-pip-cp3.12.3`. Each uses its own new venvs under `$WORK`. First the plain install, the installed command, the harness and the uninstall:

```
VENV="$WORK/venv-$RID"
"$PY" -m venv "$VENV"
"$VENV/bin/python" -m pip --version
"$VENV/bin/python" -m pip install --no-index --no-deps "$WHEEL"
"$VENV/bin/second-brain" --version
"$VENV/bin/second-brain" doctor --json
python3 -B "$REPO/scripts/skill_command_check.py" --cli "$VENV/bin/second-brain" --bundle "$BUNDLE" --json-out "$EV/skillcheck-$RID.json" --label "$RID" > "$EV/skillcheck-$RID.stdout.txt"
echo "exit=$?" | tee "$EV/skillcheck-$RID.exit.txt"
sha256sum "$EV/skillcheck-$RID.json"
"$VENV/bin/python" -m pip uninstall -y hermes-second-brain
"$VENV/bin/python" -m pip show hermes-second-brain
```

Recorded results to copy into the receipt: the install exit 0 and `Successfully installed hermes-second-brain-<version>`; `second-brain 0.1.0` (the version in the wheel name); `doctor --json` exit 0 with `ok=true`, the `fts5` check ok (it names the SQLite
and Python versions) and `config.configured=false`; the harness verdict and its digest; the uninstall exit 0; the final `pip show` exit 1 with `Package(s) not found`. The harness installs into directories inside its own temporary tree, never into this venv, and does not need it to be empty.

The hash-pinned install, in its own new venv (a requirements file with exactly one line: the wheel path, then its hash):

```
VENV_H="$WORK/venv-h-$RID"
REQ="$WORK/req-$RID.txt"
"$PY" -m venv "$VENV_H"
echo "$WHEEL --hash=sha256:$WHEEL_SHA256" > "$REQ"
"$VENV_H/bin/python" -m pip install --no-index --no-deps --require-hashes -r "$REQ"
"$VENV_H/bin/second-brain" --version
"$VENV_H/bin/python" -m pip show hermes-second-brain
```

The wrong-hash refusal, in a third new venv, with the last hex digit of the hash changed (never the same digit):

```
VENV_W="$WORK/venv-w-$RID"
REQ_W="$WORK/req-w-$RID.txt"
LAST=$(printf '%s' "$WHEEL_SHA256" | tail -c 1)
if [ "$LAST" = 0 ]; then NEW=1; else NEW=0; fi
BAD_SHA256=$(printf '%s' "$WHEEL_SHA256" | sed 's/.$//')$NEW
"$PY" -m venv "$VENV_W"
echo "$WHEEL --hash=sha256:$BAD_SHA256" > "$REQ_W"
"$VENV_W/bin/python" -m pip install --no-index --no-deps --require-hashes -r "$REQ_W"
"$VENV_W/bin/python" -m pip show hermes-second-brain
```

Expected, as recorded by the earlier receipts: the pinned install exit 0 followed by `second-brain --version` exit 0 and `pip show` exit 0; the wrong-hash install exit 1 with `THESE PACKAGES DO NOT MATCH THE HASHES`, then `pip show` exit 1 with
`Package(s) not found` and no entry point. Any other result is recorded as it is. The hash in the requirements file is only as good as the `SHA256SUMS` it came from; pip does not read `SHA256SUMS`.

### C2. uv (once per interpreter)

uv is NOT installed by this runbook. Use an already-present executable and run it as it is, read-only, never copied: `UV_BIN=$(command -v uv)`. If there is none, the four uv receipts are NOT RUN with the output of
`command -v uv`. If uv is present but not on `PATH`, define `uv() { "$UV_BIN" "$@"; }` first. Set `PY=$PY314` with `RID=PB-L-v2-uv-cp3.14.9`, then `PY=$PY312` with `RID=PB-L-v2-uv-cp3.12.3`. Record `uv --version`.

```
uv --version
S="$WORK/uv-$RID"
mkdir -p "$S"
export UV_TOOL_DIR="$S/uv-tools" UV_TOOL_BIN_DIR="$S/uv-bin" UV_CACHE_DIR="$S/uv-cache" UV_PYTHON_INSTALL_DIR="$S/uv-py" UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1
uv tool install --offline --no-config --python "$PY" "$WHEEL"
"$UV_TOOL_BIN_DIR/second-brain" --version
"$UV_TOOL_BIN_DIR/second-brain" doctor --json
python3 -B "$REPO/scripts/skill_command_check.py" --cli "$UV_TOOL_BIN_DIR/second-brain" --bundle "$BUNDLE" --json-out "$EV/skillcheck-$RID.json" --label "$RID" > "$EV/skillcheck-$RID.stdout.txt"
echo "exit=$?" | tee "$EV/skillcheck-$RID.exit.txt"
sha256sum "$EV/skillcheck-$RID.json"
uv tool uninstall hermes-second-brain
uv tool list
unset UV_TOOL_DIR UV_TOOL_BIN_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR UV_PYTHON_DOWNLOADS UV_NO_CONFIG
```

Expected, as recorded: `Installed 1 executable: second-brain` with no interpreter downloaded, the version and `doctor --json` as for pip, `Uninstalled 1 executable: second-brain` and `No tools installed` from `uv tool list`. No hash-pinned local-wheel form
for uv was ever run, so this runbook gives none and the receipt says NOT RUN for that cell. The runs set HOME and the XDG variables of uv to scratch directories only where the earlier receipts did; do not point them at a real home.

### C3. pipx

pipx is NOT RUN unless pipx is already on the host: `PB-L-v2-pipx-notrun` records the probes and nothing else. Do not install pipx and infer nothing from pip or uv.

```
command -v pipx
"$PY312" -m pipx --version
"$PY314" -m pipx --version
```

If a pipx is found, a pipx receipt needs the same commands as C1 with its own commands and a card that names it; without that the receipt stays `PB-L-v2-pipx-notrun` with the probe output.

## D. Optional: twine check (already-present only)

twine is NOT installed by this runbook. Probe once; when the module is already present, check the metadata of the wheel and the sdist offline (the check reads the files, nothing is sent anywhere); otherwise the step is NOT RUN with the probe facts.

```
python3 -m twine --version
python3 -m twine check "$BUNDLE"/hermes_second_brain-*-py3-none-any.whl "$BUNDLE"/hermes_second_brain-*.tar.gz
```

Record the exact output and exit status of both commands. `No module named twine` is the probe fact for NOT RUN. A `twine check` that exits non-zero is recorded as a FAIL with its output (section F). This step never contacts an index, and no command that sends a file anywhere is part of this runbook.

## E. check-sdist-rebuild

Informational, not part of `verify`. It rebuilds the wheel offline from the unpacked sdist with the interpreter that runs it, so that interpreter needs pip 22.3 or newer and setuptools 77 or newer (an overlay python of section B3, or a native one that passed the probe of B1);
without one the step is NOT RUN with the probe output. The command runs the setuptools build on the content of the sdist, which can execute code from the package sources, so run it only on a bundle you built or trust; `verify` runs nothing.

```
TOOLPY="$OVERLAY/bin/python"
"$TOOLPY" -B "$REPO/scripts/release_bundle.py" check-sdist-rebuild "$BUNDLE"
echo "exit=$?"
```

Exit 0 and a line starting `check-sdist-rebuild: IDENTICAL` mean the wheel rebuilt from the sdist is byte-for-byte the bundle wheel for this toolchain only. Exit 1 prints every difference or the reason the build could not run; record it verbatim, it is a fact and not a FAIL of the bundle by itself.

## F. Receipt templates and failure rules

Put each receipt in the completion handoff or in a comment of the host card, filled from the commands above; write `NOT RUN` with the reason for anything not done. The receipt ids are the nine of
sections B and C. Attach the harness reports and the gate report pairs to the card (`kanban_attach`, one call per file) and do not paste them into comments. Use `$WORK/receipt_lines.py` of section 5 of
[HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md) to print the gate fields.

```text
RECEIPT BUNDLE
date (UTC): <YYYY-MM-DDTHH:MM:SSZ>
operator: default
OS/arch: <uname -srm output>
sha256sum -c SHA256SUMS: <exit status and the five OK lines>
release_bundle.py verify --source-root: <exit status and last line>
six hashes: wheel / sdist / second-brain-installer.pyz / SKILL.md / SHA256SUMS / PROVENANCE.json (from bundle-sha256.txt)
statement: no support claim. Not published, not signed, not a release.
```

```text
RECEIPT <receipt id> (lifecycle gate row)
date (UTC): <YYYY-MM-DDTHH:MM:SSZ>
operator: default
OS/arch: <uname -srm output>
interpreter: <--version output>, implementation CPython
pip: <pip --version>; setuptools: <pip show setuptools Version or absent>; toolchain: <host native, or the overlay source, versions and RECORD hashes>
sqlite: <sqlite version>; fts5: <the gate's fts5_available>
bundle sha256 as the gate recorded them: wheel / sdist / pyz / SKILL.md / SHA256SUMS / PROVENANCE.json
gate verdict and exit code: <PASS | FAIL | INCOMPLETE and 0 | 1 | 3>; per-check table: <receipt_lines.py output>; skip list (LG-UNIT): <every skipped test with its reason>
install-skill harness (Path A): <label, verdict, exit code, harness report digest (sha256 of the JSON), or NOT RUN with the pip probe output>
NOT RUN: <every reason from verdict_reasons; host skill loading is not proven by installation; macOS>
deviations: <anything done differently from this runbook, or none>
support_claim of the gate report and of the harness report: <none, as printed>
statement: no support claim. A PASS above is evidence for ONE interpreter x OS x arch row only.
```

```text
RECEIPT <receipt id> (Path B row)
date (UTC): <YYYY-MM-DDTHH:MM:SSZ>
operator: default
OS/arch: <uname -srm output>
interpreter: <--version output>
tool: <pip --version or uv --version, and where the executable came from>
sqlite and fts5: <the fts5 check of doctor --json, which names the SQLite and Python versions>
wheel sha256 (from SHA256SUMS): <hex>
install: <exit status>; version: <printed line>; doctor: <exit status, ok, config.configured>
hash-pinned install: <exit status>; wrong-hash refusal: <exit status and the refusal line>; uninstall: <exit status and what pip show printed afterwards> (uv: the hash-pinned cells are NOT RUN)
install-skill harness (--cli): <label, verdict, exit code, harness report digest>
NOT RUN: <pipx; host skill loading; macOS; anything else not done>
statement: no support claim. Path B has no manifest, no rollback target, no drift detection and no ownership rule.
```

```text
RECEIPT TWINE-PROBE and RECEIPT SDIST-REBUILD
twine: <twine --version output, or the probe output that says it is absent, then NOT RUN>; twine check: <exit status and output for the wheel and the sdist>
check-sdist-rebuild: <interpreter version, pip and setuptools versions, exit status and the first line of output: IDENTICAL, or every printed difference>
statement: informational; for one toolchain only; no support claim.
```

### F1. Failure rules

- Rule: a failed or ambiguous step is recorded as such; never fabricate a pass. Only a `PASS` verdict that a tool printed may be written as PASS, and only for its own row. INCOMPLETE is never written as PASS, and a `not_run` scenario is never written as passed.
- A FAIL (a gate exit 1, a harness exit 1, a wrong-hash install that succeeded, a checksum that does not match): create a `[RECOVERY]` card for `sbarchitect` with the report attached, the exact check or scenario id and the command, link it as parent of the host card
  and block the host card on it as a dependency. Do not edit product code, do not retry until green, do not hide the run.
- INCOMPLETE for an environment reason (a missing pip, setuptools below 77, an interpreter that is not 3.12.3 or 3.14.9, no uv, no twine, no pipx, `S09` not run because the process is privileged) is listed under NOT RUN with the probe output; it is not a reason for a `[RECOVERY]` card and the host card still completes.
  INCOMPLETE because a check could not run for a reason that the product or the harness could fix is a reason for a `[RECOVERY]` card.
- Exit 2 (refused) or a crash of the gate, the harness or the verifier: record stderr verbatim and create a `[RECOVERY]` card.
- Never fabricate a missing line of a receipt; write `NOT RUN` and the reason.

### F2. Limits of this evidence

A host run is evidence for what ran, nothing more: one Linux host, the interpreters named, the toolchain recorded. The harness proves effects on the file system and the exit codes it observed; it cannot see a read that leaves no trace, and it cannot show that any host loaded the skill.
A checksum tool agreeing with `SHA256SUMS` does not show who built the bundle (unsigned). Cross-toolchain equality of the bundle hashes is unknown and is never claimed. Process death is not power loss.

### F3. Cleanup

Only after the reports are attached to the card:

```
cd /
rm -rf -- "$WORK"
```

The runbook created nothing else: no files in `$REPO` or `$BUNDLE`, no state in any home directory, no process left running; every venv, overlay and uv directory was under `$WORK`. Record the cleanup in the receipt.
