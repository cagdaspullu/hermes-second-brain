# Host evidence runbook (receipts A and B)

The code sandbox that built P1 is CPython 3.11.18 / SQLite 3.46.1 with no git, no real read-only mount, no
macOS and no Hermes host. Everything it ran is sandbox evidence only. This runbook lists the exact commands
that produce the evidence the sandbox cannot: receipt **A** (runtime, package and security evidence on a
CPython 3.12 or later host) and receipt **B** (the real Hermes host handshake, defined in
[HERMES_ADAPTER.md](HERMES_ADAPTER.md)). The gate itself is described in [QUALITY_GATE.md](QUALITY_GATE.md).

Rules for every command below:

- Commands run on the host, outside the code sandbox, in a scratch directory made with `mktemp -d`. Only that
  directory is ever deleted, and only in the last step.
- Nothing here commits, pushes, merges, tags, restarts a service or touches a production profile, production
  notes, a secret or a credential. The notes are the synthetic golden fixture.
- A step you did not run is recorded `NOT RUN`, never filled in. A failed step is recorded `FAIL` with its
  output. Partial evidence is not a pass.
- No support is claimed for any platform, macOS arm64 included. Owner-supplied macOS arm64 results are in
  [Recorded host results](#recorded-host-results), as received.

## Receipt A

### Step 0: set up and record the host

The host was noted as CPython 3.14.9 / SQLite 3.53.1 in earlier notes (AD-2). That is not verified by this
repository: record what the commands print, not what is written here.

```
export REPO=/path/to/the/worktree
export EVID="$(mktemp -d)"
export PY=python3
export WHEEL=<path of the wheel named in the [P1 QG] card metadata>
export EXPECTED_SHA256=<sha256 from the same metadata>
case "$EVID" in /tmp/*|"${TMPDIR:-/tmp}"/*) echo "scratch: $EVID" ;; *) echo "unexpected scratch location: $EVID"; false ;; esac
date -u +%Y-%m-%dT%H:%M:%SZ
uname -srm
"$PY" --version
"$PY" -c 'import platform, sqlite3; print(platform.python_implementation(), platform.python_version(), "SQLite", sqlite3.sqlite_version)'
"$PY" -m pip --version
sha256sum "$WHEEL"
test "$(sha256sum "$WHEEL" | cut -d' ' -f1)" = "$EXPECTED_SHA256" && echo "wheel sha256 matches"
```

The Python must be CPython 3.12 or later and pip must be 22.3 or later (`pip --python` needs it). If not,
stop: nothing below counts as evidence on that interpreter. Record every output line. The wheel sha256 must
equal the expected value; if it does not, say so in the receipt and use the sha256 you actually installed.

### Step i: worktree status and the whitespace check

```
cd "$REPO"
git status --short
git diff --cached --quiet && echo "nothing staged before the check"
git add -N . && git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check .; echo "git diff --check exit=$?"
git reset -q
git status --short
```

`git add -N .` only records intent to add the new files so `git diff --check` can see them; `git reset -q`
undoes it. Run `git reset -q` only if nothing was staged before (the third command says so); otherwise skip
the reset and unstage by hand. Exit 0 with no output is clean. Findings are listed in the receipt, not fixed
here. Do not commit.

The check is the one line in the block above and must be run exactly as written, with the
`-c core.whitespace=...` option and the `.` pathspec: `git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check .`

Why: the golden fixture `tests/fixtures/golden/notes/windows/crlf.md` has CRLF line endings on purpose, and a
plain `git diff --check` reports every CR before the line feed as trailing whitespace. `cr-at-eol` makes git
treat a CR at the end of a line as part of the line ending. It does not relax anything else: the option list
spells out `blank-at-eol` (actual trailing spaces and tabs), `blank-at-eof` (blank lines at the end of a
file) and `space-before-tab`, so each of those findings is still an error and still gives a non-zero exit.
Do not drop any of the four names, do not use `-c core.whitespace=cr-at-eol` alone (that replaces the list
and would switch the other checks off), and do not convert or normalize the fixture to make the check pass.
A `whitespace` attribute set in a `.gitattributes` file takes precedence over `core.whitespace`; none is
expected here, so list one in the receipt if you find it.

### Step ii: clean install from the wheel into a fresh venv, doctor, fail-closed

Use the wheel from Step 0. It declares `Requires-Python >=3.12`, so on a CPython 3.12 or later host neither
command needs `--ignore-requires-python` (the sandbox needed it only because it is 3.11).

```
"$PY" -m venv --without-pip "$EVID/venv"
"$PY" -m pip --python "$EVID/venv/bin/python" install --no-index --no-deps "$WHEEL"
mkdir "$EVID/outside" && cd "$EVID/outside"
env -u PYTHONPATH -u SECOND_BRAIN_CONFIG "$EVID/venv/bin/second-brain" --version; echo "exit=$?"
env -u PYTHONPATH -u SECOND_BRAIN_CONFIG "$EVID/venv/bin/second-brain" doctor --json; echo "exit=$?"
env -u PYTHONPATH "$EVID/venv/bin/python" -c 'import hermes_second_brain; print(hermes_second_brain.__file__)'
```

Expected: `second-brain 0.1.0`, exit 0; the doctor document has `"ok": true` and an `fts5` check whose detail shows
the SQLite and Python versions, exit 0; the printed package path is inside `$EVID/venv`, not under `$REPO/src`.

If you have no built wheel, you may build one from a copy with the host's own backend, but the receipt then
names a different artefact (its own sha256), which the receipt reviewer must accept separately:

```
mkdir "$EVID/build-src" && cp -R "$REPO/src" "$REPO/pyproject.toml" "$REPO/README.md" "$EVID/build-src/"
find "$EVID/build-src" -name __pycache__ -type d -prune -exec rm -r {} +
"$PY" -m pip wheel --no-deps --no-build-isolation --no-index -w "$EVID/wheelhouse" "$EVID/build-src"
```

Fail-closed demonstration (it changes nothing in SQLite or on disk). First the repository's own tests that
inject an FTS5 or index failure, then the denied-FTS5 probe:

```
cd "$REPO"
for pattern in "test_adapter_sqlite_*.py" "test_cli_index.py" "test_cli_search.py" "test_sqlite_fts5_*.py"; do
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PY" -B -W error -m unittest discover -s tests -t tests -p "$pattern" -v || echo "FAILED: $pattern"
done
```

Save the probe below as `$EVID/fts5_denied_probe.py` and run it with the venv's Python from the empty
`$EVID/outside` directory. It installs a SQLite authorizer that denies `CREATE VIRTUAL TABLE`, so FTS5 looks
unavailable inside that one throwaway process:

```python
# file: fts5_denied_probe.py
"""Fail-closed probe: with FTS5 denied by a SQLite authorizer, doctor fails and index writes nothing."""

import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile

from hermes_second_brain.cli import main

real_connect = sqlite3.connect


def authorizer(action, arg1, arg2, database, source):
    return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_CREATE_VTABLE else sqlite3.SQLITE_OK


def connect_without_fts5(*args, **kwargs):
    connection = real_connect(*args, **kwargs)
    connection.set_authorizer(authorizer)
    return connection


def run(argv, environment):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv, environment=environment)
    return code, json.loads(out.getvalue())


with tempfile.TemporaryDirectory() as scratch:
    notes, state = os.path.join(scratch, "notes"), os.path.join(scratch, "state")
    os.makedirs(notes)
    with open(os.path.join(notes, "a.md"), "w", encoding="utf-8") as handle:
        handle.write("# alpha\n\nfirst note\n")
    config = os.path.join(scratch, "config.toml")
    with open(config, "w", encoding="utf-8") as handle:
        handle.write(f'schema_version = 1\n[source]\nroot = "{notes}"\n[state]\ndir = "{state}"\n')
    environment = {"XDG_CONFIG_HOME": os.path.join(scratch, "xdg"), "XDG_STATE_HOME": os.path.join(scratch, "xdg-state")}
    sqlite3.connect = connect_without_fts5
    doctor_code, doctor = run(["doctor", "--json"], environment)
    index_code, index = run(["index", "--json", "--config", config], environment)
    sqlite3.connect = real_connect
    evidence = {
        "doctor_exit": doctor_code,
        "doctor_ok": doctor["ok"],
        "doctor_fts5_ok": [c["ok"] for c in doctor["checks"] if c["name"] == "fts5"],
        "index_exit": index_code,
        "index_error_code": index["error"]["code"],
        "state_dir_created": os.path.exists(state),
    }
    print(json.dumps(evidence))
    expected = (doctor_code == 1 and doctor["ok"] is False and index_code == 4
                and index["error"]["code"] == "FTS5_UNAVAILABLE" and not os.path.exists(state))
    sys.exit(0 if expected else 1)
```


```
cd "$EVID/outside" && env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 "$EVID/venv/bin/python" -B "$EVID/fts5_denied_probe.py"; echo "exit=$?"
```

Expected: one JSON line with `doctor_exit` 1, `doctor_ok` false, `index_exit` 4, `index_error_code`
`FTS5_UNAVAILABLE`, `state_dir_created` false, and exit 0 (the probe exits 0 only when all of that holds).

### Step iii: the full unittest suite on CPython 3.12 or later, with warnings as errors

```
cd "$REPO"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PY" -B -W error -m unittest discover -s tests -t tests -v > "$EVID/unit.log" 2>&1; echo "exit=$?"
tail -n 5 "$EVID/unit.log"
grep -n "skipped" "$EVID/unit.log"
```

Record the `Ran N tests` line, `OK` or `FAILED`, and every skip with its reason. Expected skips on a normal
host: the mount-level module (needs step v) and, when running as root, the permission-bit tests.

### Step iv: the quality-gate harness on CPython 3.12 or later

```
cd "$REPO"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PY" -B scripts/quality_gate.py --out "$EVID/gate" --wheel "$WHEEL"; echo "exit=$?"
cat "$EVID/gate/quality_gate_report.md"
```

Exit codes: 0 PASS, 1 FAIL, 3 INCOMPLETE, 2 refused. On a normal host the expected verdict is `INCOMPLETE` for
one reason only: `QG-SECURITY: skipped - needs real read-only mount`. Every other check must be `pass` and
`environment_ok` must be true. A different reason, or any `fail`, is recorded as it is. To get a `PASS` from
the harness itself, run it inside the read-only container of step v (the optional command there).

### Step v: read-only mount denial (podman)

`IMAGE` is a local image that has Python and needs no network. Adapt the image and tag to what the host has.
The image's Python may be 3.11: that still proves operating-system-level denial but is not CPython 3.12
evidence, so record `python3 --version` from inside the image too. The golden notes are bound read-only at
`/ro-fixture` (the module searches for `english/gardening.md`, so the mounted directory is
`tests/fixtures/golden/notes`, not the whole `golden` directory) and the repository is bound read-only at
`/work`. If SELinux blocks the bind mounts, add `--security-opt label=disable`; do not use `:Z`.

```
export IMAGE=<local python image:tag>
podman run --rm --network none "$IMAGE" python3 --version
podman run --rm --network none \
  -v "$REPO/tests/fixtures/golden/notes:/ro-fixture:ro" \
  -v "$REPO:/work:ro" \
  -e SECOND_BRAIN_TEST_RO_SOURCE=/ro-fixture -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work/src \
  -w /work "$IMAGE" \
  python3 -B -W error -m unittest discover -s tests/security -t tests -p test_os_read_only_boundary.py -v \
  > "$EVID/ro-mount.log" 2>&1; echo "exit=$?"
cat "$EVID/ro-mount.log"
```

Expected: exit 0, `Ran N tests` with N above zero, `OK`, and the `HostReadOnlyMountTest` tests listed as `ok`
(not `skipped`), including `test_statvfs_reports_the_mount_as_read_only`,
`test_the_os_itself_denies_every_kind_of_change_with_erofs`, `test_nothing_changed_after_the_denied_changes`
and `test_the_commands_report_the_mount_as_read_only` (the last one asserts `source_mount_read_only` is true).
If the module is reported `skipped`, the variable did not reach the container: that is not a pass.

Optional full harness run inside the same kind of container. A `PASS` verdict needs an image with CPython 3.12
or later, pip and setuptools (the wheel is built offline inside the container); otherwise `QG-INSTALL` is a
skip or the environment is not evidence, and the verdict stays `INCOMPLETE`:

```
mkdir "$EVID/gate-ro"
podman run --rm --network none \
  -v "$REPO/tests/fixtures/golden/notes:/ro-fixture:ro" -v "$REPO:/work:ro" -v "$EVID/gate-ro:/out" \
  -e SECOND_BRAIN_TEST_RO_SOURCE=/ro-fixture -e PYTHONDONTWRITEBYTECODE=1 \
  -w /work "$IMAGE" \
  python3 -B scripts/quality_gate.py --out /out
```

### Step vi: clean up

Delete only the scratch directory made in step 0. The guard refuses anything else.

```
cd "$HOME"
case "$EVID" in /tmp/*|"${TMPDIR:-/tmp}"/*) rm -r "$EVID" && echo "removed $EVID" ;; *) echo "refusing to delete $EVID" ;; esac
test ! -e "$EVID" && echo "scratch gone"
cd "$REPO" && git status --short
```

Podman containers were started with the remove-on-exit flag; no image is deleted. Record the final
`git status --short` next to the one from step i: they must match.

### Receipt A template

Copy this block into the record. Leave a field empty until you have the output.

```text
RECEIPT A - host runtime, package and security evidence
Date (UTC):
Operator:
Host OS / architecture (uname -srm):
CPython version (implementation + version):
SQLite version:
pip version:
Wheel path:
Wheel sha256 (installed):            matches the expected value: yes / no (expected: )
Repository path and state (git status --short before / after):

Step 0 host record:                  command / exit / output excerpt:      PASS / FAIL / NOT RUN
Step i  git diff --check (CRLF-aware):
        command run (must be exactly: git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check .):
                                     exit / output excerpt:                PASS / FAIL / NOT RUN
        staged before the check (yes/no); git status --short identical before / after: yes / no
Step ii install from the wheel (fresh --without-pip venv, no --ignore-requires-python):
                                     command / exit / output excerpt:      PASS / FAIL / NOT RUN
        second-brain --version:      output:                               PASS / FAIL / NOT RUN
        second-brain doctor --json:  exit / ok / fts5 detail:              PASS / FAIL / NOT RUN
        imported package path inside the venv:                              PASS / FAIL / NOT RUN
        fail-closed (injected-failure tests + denied-FTS5 probe):
                                     probe JSON line / exit:               PASS / FAIL / NOT RUN
Step iii full suite, CPython >=3.12, -W error:
                                     Ran N tests / OK or FAILED / skips:   PASS / FAIL / NOT RUN
Step iv scripts/quality_gate.py:     exit / verdict / reasons / per-check statuses:   PASS / INCOMPLETE / FAIL / NOT RUN
Step v  podman :ro run:              image + python3 --version in the image / exit / HostReadOnlyMountTest tests ok /
                                     source_mount_read_only true:          PASS / FAIL / NOT RUN
Step vi clean-up:                    scratch removed / git status unchanged:   DONE / NOT DONE
Deviations (anything done differently from this runbook, and why):
macOS arm64 (only if you ran it; else NOT RUN): record it in Recorded host results. No support claim for any platform.
```

## Receipt B: the Hermes host handshake

The commands and the three evidence levels (installed, loaded, called) are in the "Install into a disposable
test root" and "Host handshake runbook" sections of [HERMES_ADAPTER.md](HERMES_ADAPTER.md). Follow them there;
this section only fixes what the receipt must contain. Use a separate disposable `HERMES_HOME` root (never the
default or production profile or any profile under the production root), no Gateway restart, no bot tokens, and
the synthetic fixture with an operator-generated nonce. Each level is recorded separately; a later level never
stands in for an earlier one. The package under test is the wheel validated by receipt A.

```text
RECEIPT B - Hermes host handshake (see docs/HERMES_ADAPTER.md)
Date (UTC):
Operator:
Host OS / architecture:
hermes --version:
Disposable HERMES_HOME root (label, not the production root or profile):
hermes gateway status noted before starting (and unchanged after):
Python / SQLite used by the venv that holds second-brain:
Wheel sha256 installed in that venv (same as receipt A):
second-brain visible on the terminal tool's PATH (yes / no / used absolute path):
Fixture and nonce phrase (synthetic notes only):
Control search by hand (command and output kept):

Level 1 installed:  ls -lR listing / sha256 of the installed SKILL.md equals the repo copy / hermes skills list shows second-brain:
                    PASS / FAIL / NOT RUN
Level 2 loaded:     one-shot run without -s preloading; the stream-json tool_use event with name skill_view for second-brain (verbatim):
                    PASS / FAIL / NOT RUN
Level 3 called:     the tool_use event with name terminal (command contains second-brain and search --json), its tool_result,
                    the final answer, every citation source_path:line_start-line_end checked with resolve_citation (verdict each):
                    PASS / FAIL / NOT RUN
Error-handling case (for example a query before indexing) shown truthfully, if run:
Observed stream-json event shapes (skill_view, terminal tool_use / tool_result):
Cleanup done (disposable root deleted, no skill added to a production home, Gateway status unchanged), date:
Deviations:
No Gateway restart, no production profile, no credentials in this receipt: confirmed yes / no
```

## Recorded host results

Results a host operator supplied, recorded as received. The sandbox did not produce them. None of them is a
support claim.

### macOS arm64, owner-supplied run of the pre-remediation source: FAIL (historical)

- Status: owner-supplied, not rerun by this worker.
- Host: native macOS arm64, CPython 3.13.5, SQLite 3.50.2. Source: the uncommitted P1 source before the
  test-fixture remediation (the pre-remediation source).
- Full suite: FAIL, 1105 tests, 1 failure, 10 errors, 9 skips.
- Quality gate: FAIL. QG-UNIT and QG-SECURITY failed; ENV, INSTALL, REBUILD, MUTATE, CITATIONS, IMMUTABLE and
  ADAPTER passed.
- Causes, both in test fixtures; no product defect was found:
  - `tests/security/hostile_tree.py` created a file whose name is not valid UTF-8 unconditionally. APFS refuses
    it with OSError EILSEQ (errno 92). That gave the 10 errors, one per test that builds the hostile tree.
  - `tests/test_scan_source_filesystem.py` ExcludeTest wrote `archive/inner.md` and `Archive/inner.md` into one
    root; they alias on a case-insensitive APFS volume. That gave the 1 failure. A second test of that class
    could not exercise "Archive" there.
- The real read-only-mount tests were skipped because no mount was supplied. That is a separate item, not
  related to the two causes.
- The remediated source: the fixture fixes were first checked on the Linux sandbox only (CPython 3.11.18 /
  SQLite 3.46.1), with a simulated rejecting filesystem. The owner-supplied macOS arm64 runs of the remediated
  source are recorded in the next section; this FAIL stays as the history that led to the remediation.

### macOS arm64, owner-supplied runs of the post-remediation source: quality gate passed

- Status: owner-supplied, not agent-reproduced. Recorded as received; no agent ran or re-ran them.
- Host: native macOS arm64, CPython 3.13.5 and CPython 3.12.16. CPython 3.12 is now run (3.12.16, owner-supplied).
- Quality gate: the owner reports that the quality gate passed on both interpreters, with an APFS read-only image
  supplied as the real read-only mount. SQLite versions and per-check counts of these two runs are not recorded
  here.
- Not verified: the Mac extracted-copy checksum is not verified. The 14/14 hash match applies only to the VPS
  worktree and says nothing about the Mac copy.
- Not claimed: broad macOS support. Broad macOS support stays unclaimed; these are two owner-supplied results on
  one platform, and they are not a statement about other macOS versions, filesystems or interpreters.
- Not rerun: no new macOS run is claimed after the platform-wording fix. That fix only changed report and
  document wording; it changed no product behaviour and no verdict logic.

### Obtaining a real read-only mount on macOS (recipe UNVERIFIED by the agent)

The recipe below was not run by the agent. The owner reports a post-remediation run with an APFS read-only
image (see above), but the exact commands the owner used were not supplied. Adapt it, then record what you saw.

```
hdiutil create -srcfolder <copy of tests/fixtures/golden/notes> -fs APFS -volname SBRO -format UDZO sbro.dmg
hdiutil attach -readonly -mountpoint <empty directory> sbro.dmg    # newer macOS: diskutil image attach --readOnly --mountPoint <empty directory> sbro.dmg
python3 -c 'import os, sys; print(bool(os.statvfs(sys.argv[1]).f_flag & os.ST_RDONLY))' <empty directory>    # must print True
export SECOND_BRAIN_TEST_RO_SOURCE=<empty directory>    # then run the Step v unittest command for test_os_read_only_boundary.py
hdiutil detach <empty directory>
```

Whether macOS sets ST_RDONLY for such a mount is unverified; the test module fails (it does not skip) when the
flag is not set.

## What stays NOT RUN

- macOS arm64, beyond the owner-supplied results above: nothing is agent-reproduced. FTS5 of the installed
  Python, the tokenizer fixture, APFS name normalisation, `ST_RDONLY` on a read-only volume and the case-alias
  state-directory check have no agent-reproduced evidence; agent mode stays disabled there until a human accepts
  the evidence. No support is claimed.
- Anything the receipts above leave `NOT RUN`.
