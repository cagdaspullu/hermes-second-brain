# Installing the Second Brain package from the release bundle (P2.4c)

## 1. Status, scope and non-claims

Status: user guide for the installer in `second-brain-installer.pyz`, which installs, upgrades, rolls back and removes the
Second Brain package from a six-file bundle ([RELEASE_ARTIFACT.md](RELEASE_ARTIFACT.md)). The bundle is `private-blocked`
([RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md)). The exact behaviour is the contract in [INSTALLER_CONTRACT.md](INSTALLER_CONTRACT.md); the design is
[PACKAGING_LIFECYCLE.md](PACKAGING_LIFECYCLE.md).

**This is a private project: nothing here is a public release.** **The bundle is unsigned.** **The MIT license text in the LICENSE file applies by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet.**
**No platform support is claimed.**

Non-claims:

- This document makes no platform support claim.
- This is not a public release.
- This is not a claim of P1 human acceptance.
- The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.

Path B (section 15) installs the same wheel with pip, pipx or uv, outside the installer: it is not a managed lifecycle, not a release and not a platform support claim.
Path A, the installer described in sections 2 to 14, is unchanged and is not deprecated by Path B.
`second-brain install-skill` (section 16) writes the one skill file packaged in the wheel (the wheel v2 and the wheel v3 have it) and can be used after Path A and after Path B; it is not a lifecycle either.

**Licence.** The file `LICENSE` holds the MIT licence text by the owner's choice. The wheel carries it as `dist-info/licenses/LICENSE` and the sdist carries it as `LICENSE`; `release_bundle.py verify` checks both against the pinned text. There is no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet.

**Wheel generations.** The current wheel is the wheel v3 / README bundle (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, sdist sha256 b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108; built by the sandbox CPython 3.11.18 toolchain with setuptools 79.0.1 and `SOURCE_DATE_EPOCH` 1700000000, the REL-3 bundle; private-blocked, not signed, not published). The pyz (e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b) and `SKILL.md` (2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d) of the two bundles are the same files; `SHA256SUMS` is c5cbbb77321a51e6329e50abc84b552fb0bf00f98f5578bc93783d967a4a3e46 and `PROVENANCE.json` is 922ef9eb192042c6666ff2cff84ac20952135b452d6191e8807c609b2f959c45. Receipts named `P2-L-v6-*`, `PB-L-v3-*` and `H-v3-*` are for it: the Linux gate run 6, the Path B run 4 (pip, uv and pipx on CPython 3.12.3 and 3.14.9) and the install-skill harness, all from REL-4. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit). The earlier wheel is history: the wheel v2 of the bundle of 2026-11-29, written old wheel (97b29bff6eb2..., bundle of 2026-11-29) in this document (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, sdist sha256 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36). Receipts named `P2-L-v5-*`, `PB-L-v2-*`, `PB-M-v2-*` and `H-cp*` are for it, and the `Evidence:` lines of sections 2 to 14 still cite them as the host evidence of the commands; the same gate checks passed on the wheel v3 in `P2-L-v6-*` (section 4 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md)). Receipts named `P2-L-v1-*` to `P2-L-v4-*`, `PB-L-v1-*` and the macOS receipts `P2-M-v1-*` and `P2-M-v2-*` are for the oldest wheel (sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623), kept as history (`P2-M-NOTRUN` records that no macOS runner existed): an `Evidence:` token that names one ends with `(old wheel)`, and neither older wheel is described as the current one. Where a command has a receipt only for an older wheel, the evidence line says so: the production-entry runs of `install-dry-run`, `install`, `status` and `repeat-install` exist for the oldest wheel only, and no `P2-L-v5-prod-entry` or `P2-L-v6-prod-entry` receipt exists. The policy for the owner's own build: `SOURCE_DATE_EPOCH` is the constant 1700000000 and the toolchain is setuptools==79.0.1; the owner's build must reproduce the four artifact hashes (wheel, sdist, pyz, `SKILL.md`), while `SHA256SUMS` and `PROVENANCE.json` are expected to differ on his machine (the `build` object); the `provenance_stable_digest` for the comparison is 48440373d5ba0e307269533aad5d6a5501ea7acfd80f8d74e3c6b6ba11d286d9 ([RELEASE_ARTIFACT.md](RELEASE_ARTIFACT.md)).

How the evidence is shown. Every command block below is followed by an `Evidence:` line. `check@receipt` names a gate check or a
host step and the receipt in [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md) that recorded it as `pass` (or, for host facts, as
`recorded`); the receipts are for CPython 3.12.3 and 3.14.9 on one Linux x86_64 host with a temporary build toolchain, and for no other
interpreter, OS or architecture. `test:name (sandbox CPython 3.11.18)` names a unit test that ran in the sandbox only. `not exercised`
means no test, gate or host run ever ran that command. `S03@H-cp3.12.3` names a scenario of the install-skill harness (`scripts/skill_command_check.py`) and the report receipt of section 10 of RECORDED_HOST_RESULTS.md that records it as `pass`, and `install_skill@PB-L-v2-pip-cp3.12.3` names the `install_skill` check of a Path B receipt. The commands below use `--json` because the host runs used it; the same
commands without `--json` print text, which only sandbox unit tests exercised. Paths such as `$BUNDLE` are placeholders you set
yourself. One difference matters: the gate's own install, dry-run and upgrade runs always passed the skill options of section 12, while
the host's production-entry runs (`install-dry-run`, `install`, `status`, `repeat-install`; old wheel only) did not. A gate check cited under a block
without skill options therefore covers the same code path with those options added, not the identical command line. What the evidence means, and what it does not, is in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md).

## 2. Prerequisites

- **CPython 3.12 or newer**, running the installer. The installer uses the interpreter that runs it (`sys.executable`); it never searches for another.
  An older interpreter is refused with exit 3 (`unsupported_python`): the `.pyz` prints "second-brain-installer requires CPython 3.12 or newer" and changes nothing.
- **pip 22.3 or newer** for that same interpreter. Missing pip is `pip_missing`, older pip is `pip_too_old` (exit 3); install pip for this
  interpreter, for example the distro package `python3-pip`. The installer does not create a venv with pip, does not download pip and never uses the network.
- **The standard-library `sqlite3` with FTS5.** The installer runs `doctor --json` of the new venv before it switches to it, and after the install you can run
  `second-brain doctor` yourself (step 5).
- **A POSIX system.** One Linux x86_64 host with CPython 3.12.3 and 3.14.9, each with a temporary build toolchain (the overlay rows), is where the Linux lifecycle gate runs have the verdict PASS; macOS arm64 has two owner-supplied runs (not reproduced by any agent): run 1 has verdict FAIL and the later run 2 has verdict PASS, and the result is TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none. Both macOS lifecycle-gate runs are for the old wheel; the wheel v2 was not run through the installer on macOS (Path A: NOT RUN). The one macOS result for the wheel v2 is an owner-supplied Path B run (pip with the conda CPython 3.13.5; not reproduced by any agent; receipt `PB-M-v2-pip-cp3.13.5`, section 15). That is evidence about installation only, not about a host loading the skill.
- **An install root** (`--prefix`) that is a new or empty directory, or an existing installer root (one that contains the installer's `manifest.json`).
  It must not be, lie inside or contain your configuration directory or your state directory; the installer refuses otherwise with exit 3
  (`root_not_dedicated`, `root_overlaps_user_data`) and changes nothing. Choose a dedicated directory, never a prefix such as your home directory or a notes directory.
  Without `--prefix` the root is `$XDG_DATA_HOME/second-brain` or `~/.local/share/second-brain`.
- **A bin directory** (`--bin-dir`) that already exists; the `second-brain` link is created there and nothing else in it is touched. It defaults to `~/.local/bin`, which is not
  guaranteed to be on `PATH` (the installer warns with `bin_dir_not_on_path`).

Check the interpreter, SQLite and pip before you start (replace `python3` with the interpreter you will run the installer with):

```
python3 -c 'import sqlite3,platform;print(platform.python_version(), sqlite3.sqlite_version)'
python3 -m pip --version
```

Evidence: host-facts@P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel)

The receipts record these facts for CPython 3.14.9 (pip 26.2.2, SQLite 3.53.1) and 3.12.3 (no pip on the plain interpreter, SQLite 3.45.1).

## 3. Verify the bundle

The bundle directory holds exactly six files: the wheel, the sdist, `second-brain-installer.pyz`, `SKILL.md`, `SHA256SUMS` and `PROVENANCE.json`. Check them against `SHA256SUMS`
before you run anything (it lists the five files other than itself). The installer reads only the wheel, the zipapp, `SKILL.md` and `SHA256SUMS`; the sdist is for a package index and is only checked here. On Linux:

```
cd "$BUNDLE" && sha256sum -c SHA256SUMS
```

Evidence: sha256sum-c-SHA256SUMS@P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel); LG-BUNDLE@P2-L-v5-cp3.14.9-overlay; LG-BUNDLE@P2-L-v5-cp3.12.3-overlay

On macOS the equivalent is the command below. It ran once, in the owner-supplied macOS Path B run on the wheel v2 bundle (`PB-M-v2-pip-cp3.13.5`, not reproduced by any agent): exit 0, 5 files OK, with `/usr/bin/shasum` 6.02 on one Mac (macOS 26.5). Neither Path A macOS receipt (the owner-supplied run 1, verdict FAIL, or run 2, verdict PASS; both the old wheel) shows a run of it, and on any other host it is not exercised.

```
cd "$BUNDLE" && shasum -a 256 -c SHA256SUMS
```

Evidence: bundle_shasum_c@PB-M-v2-pip-cp3.13.5

Passing this check shows the files are the files the checksum list names; it does not make the bundle trusted. A maintainer with a checkout can also run `python3 scripts/release_bundle.py verify "$BUNDLE"` (the rules for all six files) and the informational `check-sdist-rebuild` of [RELEASE_ARTIFACT.md](RELEASE_ARTIFACT.md) section 4.1; neither is needed to install. Run the checks in this order: `sha256sum -c SHA256SUMS` first, then `release_bundle.py verify`. The HOST-A card recorded `sha256sum -c SHA256SUMS` rc 0 (5 OK) and `release_bundle.py verify <bundle> --source-root <repo>` rc 0 on a copy of the wheel v2 bundle, with CPython 3.12.3 and with CPython 3.14.9 (run 5 header in section 4 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md); `LG-BUNDLE` passed in P2-L-v5-cp3.12.3-overlay and P2-L-v5-cp3.14.9-overlay), and the BUILD card (t_601ab6e8) and the HOST-B card (t_ade3d1c2) recorded `check-sdist-rebuild` as IDENTICAL (BUILD: CPython 3.11.18 in the sandbox; HOST-B: CPython 3.12.3 and 3.14.9, each with an overlay of setuptools 79.0.1; section 9.6 of RECORDED_HOST_RESULTS.md). `verify` is a check of self-consistency: the six files agree with each other and with `SHA256SUMS`. It does not prove who built them, it is not a signature (the bundle is not signed), and it is not `twine check`: twine was NOT RUN (it was absent on the host), so the README rendering and the PyPI classifier registry are not checked and nothing is uploaded. The production-entry receipts named in this guide belong to the old five-file bundle (old wheel), made before the sdist existed. The list sits next to the files and is not signed, so it detects corruption, not a
malicious provider. The installer repeats the check for the wheel itself (it needs `--checksums` or `--sha256` and refuses without one) and compares its hash again after copying it to a private staging directory.

## 4. Dry run first

A dry run prints the plan and writes nothing: it does not create the install root, takes no lock and starts no subprocess. It runs the same checks as a real run (checksum, paths, ownership, drift), so a refusal
shows up here, with exit 3 and nothing changed. If an earlier run was interrupted, a dry run reports exit 5 and does not repair it (section 8).

Set `BUNDLE` (the verified bundle directory), `PREFIX` (the install root, section 2) and `BIN_DIR` (an existing directory), then:

```
python3 "$BUNDLE/second-brain-installer.pyz" install --wheel "$BUNDLE/hermes_second_brain-0.1.0-py3-none-any.whl" --checksums "$BUNDLE/SHA256SUMS" --prefix "$PREFIX" --bin-dir "$BIN_DIR" --dry-run --json
```

Evidence: install-dry-run@P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel)

The gate's `LG-DRYRUN` check (passed in P2-L-v5-cp3.14.9-overlay and P2-L-v5-cp3.12.3-overlay) ran a dry-run install, upgrade and uninstall and a refused rollback with the skill options added, and compared the whole tree before and after. The wheel name carries the version of the bundle you hold (`0.1.0` is the version of the bundles recorded in the receipts). On an interpreter older than CPython 3.12 the same command prints the refusal and exits 3; that was observed in the
sandbox only.

Evidence: test:test_the_old_python_production_entry_refusal_is_recorded_as_observed (sandbox CPython 3.11.18)

## 5. Install

The same command without `--dry-run`. The installer takes an exclusive lock, builds a private venv for this version beside any older one, installs the wheel into it from a private copy with `--require-hashes`, runs the new
`second-brain --version` and `doctor --json` there, and only then switches the `current` link and writes the manifest. Nothing is fetched from a network.

```
python3 "$BUNDLE/second-brain-installer.pyz" install --wheel "$BUNDLE/hermes_second_brain-0.1.0-py3-none-any.whl" --checksums "$BUNDLE/SHA256SUMS" --prefix "$PREFIX" --bin-dir "$BIN_DIR" --json
```

Evidence: install@P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel)

The gate's `LG-FRESH` check (passed in P2-L-v5-cp3.14.9-overlay and P2-L-v5-cp3.12.3-overlay) ran the install with the skill options added. The result is `installed` with exit 0 and the absolute `entry_path` of the `second-brain` command. If `$BIN_DIR` is not on your `PATH` the output carries the warning `bin_dir_not_on_path`: call the command by its path, or add the
directory to your own `PATH` yourself; the ownership table in PACKAGING_LIFECYCLE.md lists no shell profile among the paths the installer may write. Optional: `--no-bin-link` creates no link in the bin directory.

Evidence for the option: test:test_no_bin_link_flag_skips_the_link (sandbox CPython 3.11.18)

Check the installed command and its environment:

```
"$BIN_DIR/second-brain" --version
"$BIN_DIR/second-brain" doctor --json
```

Evidence: second-brain-version@P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel); LG-FRESH@P2-L-v5-cp3.14.9-overlay; LG-FRESH@P2-L-v5-cp3.12.3-overlay

## 6. Status and repeat install

`status` compares the manifest with the disk. It is read-only: it takes no lock, starts no subprocess and writes nothing. Exit 0 means unchanged, exit 6 means drift (a managed file was modified or removed, an
unexpected file sits in a managed directory, a link was retargeted, or the venv's base interpreter is gone), exit 5 means a journal exists (section 8).

```
python3 "$BUNDLE/second-brain-installer.pyz" status --prefix "$PREFIX" --bin-dir "$BIN_DIR" --json
```

Evidence: status@P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel); LG-IDEMPOTENT@P2-L-v5-cp3.14.9-overlay; LG-IDEMPOTENT@P2-L-v5-cp3.12.3-overlay

Running the same install command again is a no-op: the result is `unchanged`, exit 0, the action list is empty and the whole tree is byte-for-byte equal afterwards. A repeat install that finds drift is refused with
`drift_present` (exit 3); read `status`, then decide.

```
python3 "$BUNDLE/second-brain-installer.pyz" install --wheel "$BUNDLE/hermes_second_brain-0.1.0-py3-none-any.whl" --checksums "$BUNDLE/SHA256SUMS" --prefix "$PREFIX" --bin-dir "$BIN_DIR" --json
```

Evidence: repeat-install@P2-L-v4-prod-entry-cp3.14.9-overlay (old wheel); LG-IDEMPOTENT@P2-L-v5-cp3.14.9-overlay; LG-IDEMPOTENT@P2-L-v5-cp3.12.3-overlay

## 7. Upgrade

An upgrade is the same install command with a different wheel. The new version is built and verified beside the old one; afterwards exactly one previous version is kept for rollback, and an older one is
removed only if it still matches the manifest. The gate ran the upgrade from the recorded 0.1.0 bundle to a forged 0.1.1 wheel built in a temporary copy of the sources (a test double, not a second release),
giving the wheel's hash with `--sha256`, and with the three skill options of section 12 (`$SKILL_SHA256` is the sha256 of `SKILL.md`):

```
python3 "$BUNDLE/second-brain-installer.pyz" install --wheel "$NEW_WHEEL" --sha256 "$NEW_WHEEL_SHA256" --skill-source "$BUNDLE/SKILL.md" --skill-dir "$SKILL_DIR" --skill-sha256 "$SKILL_SHA256" --prefix "$PREFIX" --bin-dir "$BIN_DIR" --json
```

Evidence: LG-UPGRADE@P2-L-v5-cp3.14.9-overlay; LG-UPGRADE@P2-L-v5-cp3.12.3-overlay

If you never installed the skill, leave the three skill options out; that variant of the upgrade was not run, and only the install without skill options has a host receipt. An upgrade with `--checksums` of a second real release is not exercised: no second real release exists. The result is `upgraded`, exit 0; the previous version stays on disk as the rollback target. A wheel that is the retained previous
version is refused (`version_already_retained`; use `rollback`), and an upgrade is refused while drift is present (`drift_present`).

## 8. Interrupted upgrade: recover

If the installer process dies while it installs, upgrades, rolls back or uninstalls (a crash, a kill, a closed terminal), the lock is free at once and the next command settles the interrupted transaction.
What you see depends on how far it got:

- An interrupted install that never reached the journal leaves debris that `status` does not flag (exit 0). The next install, or `recover`, removes that debris automatically.
- An interrupted install that reached the journal makes `status` exit 5 (`journal_present`) until the transaction is settled; every `--dry-run` reports exit 5 too and repairs nothing.
- Every command that changes something (install, upgrade, rollback, uninstall) first settles an interrupted transaction by itself and reports the warning `recovered_interrupted_transaction`. To settle it without
  doing anything else, run `recover`. It has no `--dry-run`. The result is `recovered` when something was repaired and `unchanged` otherwise, both exit 0.

```
python3 "$BUNDLE/second-brain-installer.pyz" recover --prefix "$PREFIX" --json
```

Evidence: LG-INTERRUPT@P2-L-v5-cp3.14.9-overlay; LG-INTERRUPT@P2-L-v5-cp3.12.3-overlay

What was tested: the gate killed an upgrade with `os._exit(137)` after the journal was written, after `current` was switched and after the manifest was written, then ran `recover` and checked that the tree equalled the whole
previous or the whole new state. That is process death only: no test cut power, and nothing here makes a claim about power loss. The hard kill of this check uses a test-only entry because the production entry
has no crash hook.

## 9. Rollback

Rollback goes back to the one previous version that an upgrade retained. Nothing else is kept: after a rollback there is no further rollback target, and a second rollback is refused with exit 3 (`no_rollback_target`).
The version rolled back from is removed only if it still matches the manifest. Your configuration, state and notes are not touched. A dry run shows the plan first; with nothing to roll back to it is refused the same way.

```
python3 "$BUNDLE/second-brain-installer.pyz" rollback --prefix "$PREFIX" --dry-run --json
python3 "$BUNDLE/second-brain-installer.pyz" rollback --prefix "$PREFIX" --json
```

Evidence: LG-ROLLBACK@P2-L-v5-cp3.14.9-overlay; LG-ROLLBACK@P2-L-v5-cp3.12.3-overlay; LG-DRYRUN@P2-L-v5-cp3.14.9-overlay; LG-DRYRUN@P2-L-v5-cp3.12.3-overlay

The retained version depends on the same base interpreter as the current one: if that interpreter is moved or removed, every version directory, including the rollback target, stops working (`status` reports it as drift).

## 10. Uninstall

Uninstall removes only what the manifest lists and what still matches it: the bin link, the skill file the installer wrote, `current`, the version directories, the manifest, and the empty root. It is roll-forward after its
first deletion: version trees are not backed up, so an uninstall cannot be undone once it has deleted something, and an interrupted one is completed by `recover`. Anything you changed is preserved and listed under `preserved` (exit 0):
a `SKILL.md` you edited, a retargeted link, an unknown file in the root or in a version directory. There is no flag that deletes your data. Your config, state and notes are never touched, so a reinstall finds them as they were;
remove them yourself if you want them gone.

```
python3 "$BUNDLE/second-brain-installer.pyz" uninstall --prefix "$PREFIX" --dry-run --json
python3 "$BUNDLE/second-brain-installer.pyz" uninstall --prefix "$PREFIX" --json
```

Evidence: LG-UNINSTALL@P2-L-v5-cp3.14.9-overlay; LG-UNINSTALL@P2-L-v5-cp3.12.3-overlay; LG-DRYRUN@P2-L-v5-cp3.14.9-overlay; LG-DRYRUN@P2-L-v5-cp3.12.3-overlay

A second uninstall is `unchanged`. The gate also ran an uninstall after a user edited `SKILL.md` and left a file in the root: both were preserved byte for byte and reported.

## 11. What is owned and what is never touched

The installer owns only the paths it recorded in its manifest: the install root (`manifest.json`, `journal.json`, `lock`, `current`, `versions/`, `backups/`, `tmp/`), the one `second-brain` link in the bin directory, and, only if you
asked for it, `<skill-dir>/second-brain/SKILL.md`. The complete table, with when each path is created, overwritten and removed, is section 5.2 of
[PACKAGING_LIFECYCLE.md](PACKAGING_LIFECYCLE.md). The installer never touches, lists or changes: your configuration directory, your state directory (index and data), your notes, any other entry of the bin directory or
the skill directory, any Hermes profiles or homes, any `.env` files and any secrets. It never looks for or defaults to any Hermes home. An existing foreign file where it would create the link or the skill file is refused
(`bin_target_foreign`, `skill_target_foreign`), never replaced.

The gate seeded a configuration directory, a state directory and a look-alike of a Hermes home (with canary files) inside a temporary tree and compared them byte for byte, mode and mtime after every installer and installed-CLI command: LG-NOCLOBBER
and the other checks passed in the overlay rows of P2-L-v5-cp3.14.9-overlay and P2-L-v5-cp3.12.3-overlay. That is a test with synthetic data; it is not a defence against a hostile process of the same user or against races outside the lock.

## 12. Optional: install the skill file

The bundle carries `SKILL.md`, the Hermes skill text. The installer can copy it into a directory you name. It has no default directory and does not look for one; pass `--skill-source` and `--skill-dir` together. The directory
must already exist, be absolute, not be a symbolic link, not be `/`, and not be the install root, the configuration directory or the state directory. The skill file needs a checksum: a `SKILL.md` line in the same
`SHA256SUMS`, or `--skill-sha256`. The installer touches only `<DIR>/second-brain/SKILL.md` and never lists the directory.

```
python3 "$BUNDLE/second-brain-installer.pyz" install --wheel "$BUNDLE/hermes_second_brain-0.1.0-py3-none-any.whl" --checksums "$BUNDLE/SHA256SUMS" --skill-source "$BUNDLE/SKILL.md" --skill-dir "$SKILL_DIR" --prefix "$PREFIX" --bin-dir "$BIN_DIR" --json
```

Evidence: LG-FRESH@P2-L-v5-cp3.14.9-overlay; LG-FRESH@P2-L-v5-cp3.12.3-overlay; A01@H-cp3.14.9; A01@H-cp3.12.3

**Installing the file is not proof that a host loads it.** The output carries the warning `skill_installed_not_proof_of_host_loading`, and the gate says "installation only - host skill loading is NOT proven". Whether a Hermes host loads and
calls the skill is a separate fact with separate evidence; the only receipt is a P1 handshake that P2 did not rerun, recorded in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) section 6. The installer never runs Hermes. A skill of the same name
elsewhere in a skill directory is not detected, because the installer never lists it. The wheel v2 has a second way to write the same file, `second-brain install-skill` (section 16); use one of the two ways for a given skill directory.

## 13. Exit codes and troubleshooting

| Exit | Meaning |
| --- | --- |
| 0 | success, unchanged, dry run or clean status |
| 2 | usage error: unknown command or flag, a missing required option, or options that must come together |
| 3 | refused: a precondition, checksum, ownership, drift or lock check failed; nothing was changed |
| 4 | failed after the lock was taken; the previous state was restored |
| 5 | inconsistent state: an interrupted transaction left a journal; run `recover` |
| 6 | `status` found drift; read `status` |

With `--json` the same information is one JSON document on stdout (`result`, `actions`, `preserved`, `warnings`, `error` with a `code`). Find the code below. A refusal at exit 2 or 3 changed nothing.
An interrupted install that never reached the journal leaves debris that `status` does not flag (exit 0) and that the next install or `recover` removes automatically; an interrupted install that reached the journal
makes `status` exit 5 until `recover` has run. Exit 6 has no error code: `status` lists the drift (`drift_modified`, `drift_missing`, `drift_unmanaged`, `drift_retargeted`, `drift_base_interpreter_missing`); read `status`, then decide whether
to restore the file or to uninstall (uninstall preserves what you modified).

| Exit | Code | What it means | What to do |
| --- | --- | --- | --- |
| 2 | `usage_error` | unknown command or flag, missing `--wheel`, or both `--sha256` and `--checksums` | fix the command line |
| 2 | `skill_args_incomplete` | `--skill-source` and `--skill-dir` were not given together | give both, or neither |
| 3 | `unsupported_platform` | not a POSIX system | use Linux or macOS; nothing else is handled |
| 3 | `unsupported_python` | CPython older than 3.12 | run the `.pyz` with CPython 3.12 or newer |
| 3 | `no_interpreter` | the interpreter's own path is empty | start the installer with a normal interpreter |
| 3 | `pip_missing` | pip is not available for the running interpreter | install pip 22.3 or newer for this interpreter, for example the distro package `python3-pip` |
| 3 | `pip_too_old` | pip older than 22.3 | upgrade pip for this interpreter |
| 3 | `path_invalid` | a directory option is relative, empty, starts with `~`, or holds a bad byte | give an absolute path (the installer never expands `~`) |
| 3 | `wheel_not_found` | the wheel cannot be read | check the path |
| 3 | `wheel_name_invalid` | the file name is not `hermes_second_brain-<version>-py3-none-any.whl` | use the wheel from the bundle, unrenamed |
| 3 | `checksum_missing` | neither `--sha256` nor `--checksums` was given | give one; wheel verification is mandatory |
| 3 | `checksum_invalid` | a `--sha256` or `--skill-sha256` value is not 64 hex digits | correct the value |
| 3 | `checksum_mismatch` | the wheel's sha256 differs from the expected value | do not install; fetch the bundle again and verify it (section 3) |
| 3 | `checksums_malformed` | the checksums file is not in the `SHA256SUMS` shape | use the `SHA256SUMS` of the bundle, unedited |
| 3 | `checksums_unreadable` | the checksums file cannot be read | check the path and permissions |
| 3 | `checksum_entry_missing` | the checksums file has no line for the wheel's name | use the `SHA256SUMS` that belongs to this wheel |
| 3 | `skill_checksum_missing` | a skill was requested without `--skill-sha256` or a `SKILL.md` line | add one |
| 3 | `skill_checksum_mismatch` | the skill source differs from the expected sha256 | use the `SKILL.md` of the bundle |
| 3 | `skill_source_invalid` | the skill source cannot be read or is larger than 1 MiB | use the `SKILL.md` of the bundle |
| 3 | `skill_dir_invalid` | the skill directory is missing, a symlink, `/`, the root, the config dir or the state dir (or inside one), or `<dir>/second-brain` is not a plain directory | pass an existing, dedicated, absolute directory |
| 3 | `skill_target_foreign` | `<dir>/second-brain/SKILL.md` exists and the installer does not own it | move it away yourself; the installer never replaces it |
| 3 | `bin_dir_invalid` | the bin directory does not exist, or it (or the link path) is or lies inside the root, config dir or state dir | pass an existing directory outside those |
| 3 | `bin_target_foreign` | `<bin-dir>/second-brain` exists and the installer does not own it | move it away, choose another `--bin-dir`, or use `--no-bin-link` |
| 3 | `root_invalid` | the root or a parent is not a plain directory, a managed entry is not a plain entry, or `current` exists without a manifest | inspect the root; choose a clean prefix |
| 3 | `root_overlaps_user_data` | the root is, lies inside or contains the config dir or the state dir | choose a different `--prefix`; nothing was changed |
| 3 | `root_not_dedicated` | an existing root without `manifest.json` holds entries that are not the installer's | use a new or empty directory as `--prefix` |
| 3 | `bad_version_id` | the version id has characters outside `[0-9a-z._+-]` or collides case-insensitively with an existing version | use an unmodified bundle wheel |
| 3 | `version_already_retained` | the wheel is the retained previous version | use `rollback` instead |
| 3 | `orphan_version_dir` | `versions/<id>` exists and the manifest does not list it | run `recover`, which reports or removes it; do not delete it by hand while a journal exists |
| 3 | `drift_present` | the manifest and the disk differ; any wheel is refused | read `status`, then restore the file or uninstall |
| 3 | `options_changed` | the installed wheel was requested again with a bin link or skill option the installation does not manage, or a different one | options only add or keep; check `--bin-dir`, `--skill-dir` and the skill hash against `status` |
| 3 | `manifest_invalid` | `manifest.json` is unreadable, too large or fails validation | do not edit it; inspect the root, restore it or uninstall by hand with care |
| 3 | `lock_busy` | another installer holds the lock | wait for it to finish and run the command again; the installer never waits |
| 3 | `state_changed` | the installation changed between the check and the lock | run the command again |
| 3 | `io_error` | an unexpected I/O error while reading the state; nothing was changed | check permissions and free space, then run again |
| 3 | `no_rollback_target` | there is no retained previous version, or no backup that describes the step back (for example a second rollback) | nothing to do; rollback goes back one version only |
| 3 | `backup_invalid` | a backup differs from its record, or more than one backup qualifies; nothing was changed | do not edit the root by hand; read `status` |
| 4 | `build_failed` | creating the venv or pip failed or timed out | the previous state was restored; check the interpreter and pip, then run again |
| 4 | `verify_failed` | the new command did not report the wheel's version or `doctor --json` failed (for example no FTS5) | the previous state was restored; fix the interpreter's SQLite or the bundle |
| 4 | `step_failed` | an unexpected error in a step | the previous state was restored; run again; if it repeats, keep the output |
| 5 | `journal_present` | `journal.json` exists: an interrupted transaction | run `recover` |
| 5 | `journal_invalid` | `journal.json` is unreadable or invalid, or the manifest fits neither side of it | nothing is deleted; do not edit the root; keep the output and ask for help |
| 5 | `inconsistent_state` | an undo step failed, a recovery step stopped, or an uninstall that had started deleting cannot continue | run `recover` |

Exit 6 is `status` only. Warnings do not change the exit code:

| Warning | What it means |
| --- | --- |
| `bin_dir_not_on_path` | the bin directory is not on `PATH`; call the command by its absolute `entry_path` |
| `skill_installed_not_proof_of_host_loading` | the skill file is installed; that does not prove any host loaded it |
| `not_installed` | `status` found no manifest |
| `cleanup_incomplete` | a step after the commit failed; the new state is complete and the next command finishes the cleanup |
| `recovered_interrupted_transaction` | the command repaired an interrupted transaction before it ran |
| `transaction_in_progress` | `status` found another installer holding the lock, so the state may change until that installer has finished; wait and run `status` again (shown in a sandbox test of `status`, not exercised on a host) |

## 14. Evidence behind this guide

Everything this guide says about what ran comes from the receipts in [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md) (latest run, run 5 on the wheel v2: P2-L-v5-cp3.14.9-overlay and P2-L-v5-cp3.12.3-overlay, both PASS; the two plain rows P2-L-v5-cp3.14.9-plain and P2-L-v5-cp3.12.3-plain are INCOMPLETE and ran no
installer check) and is tabulated per row in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md). Exercised as a PASS run on one macOS row only (TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none; owner-supplied run 1 on that row was a FAIL and is history; both macOS lifecycle-gate runs are for the old wheel, and the wheel v2 was not run through the installer on macOS: Path A is NOT RUN; the one macOS result for the wheel v2 is the owner-supplied Path B run of section 15). Not exercised as a PASS run anywhere else: any other macOS interpreter or release, CPython 3.13 on Linux, `shasum -a 256 -c SHA256SUMS` (it ran once, in the owner-supplied Path B run on macOS, 5 files OK; no gate run shows it), the production entry (`install`, `status`, `repeat-install`) of the wheel v2 on any interpreter (no `P2-L-v5-prod-entry` receipt exists; the installer zipapp ran outside the gate on CPython 3.12.3 once, inside the install-skill harness only, H-cp3.12.3, installation only), the text
output of the installer on a host, a power loss, a real read-only mount, and an upgrade between two real releases. The release is blocked: the contribution policy (none is defined yet), the owner's own build (B4), an independent rebuild (B9) and the publication (B14) are open, signing is an owner decision of 2026-12-05 (B3: no signing, the release is unsigned), and the dependency and provenance review (B1) is an owner decision on an evidence review with limits, not a pass
([RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md)). **This is a private project: nothing here is a public release. The bundle is unsigned. The MIT license text in the LICENSE file applies by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet. No platform support is claimed.**

## 15. Path B: pip / pipx / uv tool

Path B installs the wheel of the bundle with pip, pipx or uv instead of the installer. Path A (sections 2 to 14) is unchanged and is not deprecated. This section is documentation with evidence labels: it is not a release, not a support claim, not an acceptance of P1, P2 or P3.1, and nothing in it is a managed lifecycle. Path B has no manifest, no rollback target, no drift detection, no ownership rule and no crash-safe switch, and pip, pipx and uv do not verify `SHA256SUMS`. Path B is not a managed lifecycle in any of its steps.

How the evidence is shown here. A command block of this section is followed by an `Evidence:` line of the form `key@receipt`, or by `not exercised`. The receipt is one of the Path B receipts of section 9 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md); the key is one of its checks recorded as `pass` (`install`, `version`, `doctor`, `hash_pinned_install`, `uninstall`) or one of its observed notes (`venv_note`, `drift_fact`). The five receipts come from one run (run 1, 2026-11-28) on one Linux x86_64 host (Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic): `PB-L-v1-pip-cp3.14.9` and `PB-L-v1-pip-cp3.12.3` (pip with CPython 3.14.9 and 3.12.3), `PB-L-v1-uv-cp3.14.9` and `PB-L-v1-uv-cp3.12.3` (uv with the same two interpreters) and `PB-L-v1-pipx-notrun` (pipx: NOT RUN at that time, old wheel; history). They are host receipts supplied by the operator and not reproduced by another agent. Note that network access was not enforced: both `unshare` attempts failed, so the runs relied on `--no-index` or `--offline` only. All five name one wheel, the **old wheel** (sha256 `e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623`), which is history and not the current wheel. The current receipts (run 4, 2026-12-05, one Linux x86_64 host, kernel 6.8.0-147-generic) name the **wheel v3 / README bundle** (sha256 `0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896`): `PB-L-v3-cp3.14.9-pip`, `PB-L-v3-cp3.12.3-pip`, `PB-L-v3-cp3.14.9-uv`, `PB-L-v3-cp3.12.3-uv`, `PB-L-v3-cp3.14.9-pipx` and `PB-L-v3-cp3.12.3-pipx`. The receipts of run 2 (2026-11-29) name the wheel v2, history (old wheel (97b29bff6eb2..., bundle of 2026-11-29), sha256 `97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d`): `PB-L-v2-pip-cp3.14.9`, `PB-L-v2-pip-cp3.12.3`, `PB-L-v2-uv-cp3.14.9`, `PB-L-v2-uv-cp3.12.3` and `PB-L-v2-pipx-notrun` (pipx: NOT RUN at that time); the macOS receipts `PB-M-v2-*` of the owner-supplied run 3 are for the wheel v2 as well and stay history. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); macOS pipx stays NOT RUN. Compare the wheel with the wheel line of your own `SHA256SUMS`, because a different hash means the receipts are about another file. The rows are in section 9 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md). In the commands below `$VENV`, `$WHEEL`, `$S` and the other variables are placeholders you set yourself; the receipts used scratch directories.

### Path A or Path B

| Feature | Path A: the installer (sections 2 to 14) | Path B: pip, pipx or uv |
| --- | --- | --- |
| Manifest | yes (section 11) | no |
| Rollback target | yes: one previous version after an upgrade (section 9) | no |
| Drift detection | yes: `status` (section 6) | no |
| Ownership rule | yes: only what the manifest lists (section 11) | no |
| Crash-safe switch | yes, for process death only: `recover` (section 8) | no |
| Wheel checked against `SHA256SUMS` | yes: `--checksums` or `--sha256` is required (section 3) | no: pip, pipx and uv do not read `SHA256SUMS` |

Choose Path A when you need an upgrade with a rollback target, a drift check or a recorded list of what was installed: only Path A has them. Choose Path B only if you accept that it has none of them.

### Prerequisites for Path B

- **CPython 3.12 or newer.** The wheel's metadata says `Requires-Python: >=3.12`; that is a metadata fact. The Linux receipts ran CPython 3.14.9 and 3.12.3 and the owner-supplied macOS receipt ran the conda build of CPython 3.13.5: no other interpreter was run for Path B.
- **pip, for the pip steps.** In the receipts pip came from a new venv (bundled by `ensurepip`): pip 26.2.2 with CPython 3.14.9 and pip 24.0 with CPython 3.12.3. On that host the system `python3.12` has no `pip` module, and `python3.12 -m venv` still worked with the distribution's bundled wheel. Evidence for the venv step: `venv_note@PB-L-v2-pip-cp3.12.3`; `venv_note@PB-L-v1-pip-cp3.14.9` (old wheel); `venv_note@PB-L-v1-pip-cp3.12.3` (old wheel).
- **pipx or uv, already installed by you, for their steps.** This guide does not say how to obtain either. The uv of the receipts was uv 0.13.5 (x86_64-unknown-linux-gnu), an already-present executable that was not on `PATH`, run as it was; its provenance NOT reviewed. At probe time (wheel v2 run, history: `PB-L-v2-pipx-notrun`) no pipx could be found on the host. For run 4 (wheel v3 / README bundle) pipx 1.19.2 was installed from PyPI into a scratch venv (network used; tool provenance NOT reviewed) and then ran the local wheel (`PB-L-v3-cp3.14.9-pipx`, `PB-L-v3-cp3.12.3-pipx`; see the pipx part of this section). This guide still does not say how to obtain pipx.
- **The standard-library `sqlite3` with FTS5**, as in section 2: run `second-brain doctor` after the install. The receipts show FTS5 present in SQLite 3.53.1 (CPython 3.14.9) and SQLite 3.45.1 (CPython 3.12.3); an interpreter without FTS5 was not run (not exercised).
- Path B has no install root, no `--prefix` and no `--bin-dir`: the tool decides where files go (the venv's own `bin` directory for pip, the uv tool directories for uv). The prefix rules of section 2 do not apply to it.

### What the wheel v3 receipts record (run 4)

The receipts of run 4 (wheel v3 / README bundle) record, for pip (`PB-L-v3-cp3.14.9-pip`, `PB-L-v3-cp3.12.3-pip`): `install`, `version`, `doctor`, `hash_pinned_install` and `uninstall` pass, the wrong-hash refusal pass (rc 1, `THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE`, `pip show` rc 1) and `install_skill` pass (harness S01-S10, 10/10). For uv (`PB-L-v3-cp3.14.9-uv`, `PB-L-v3-cp3.12.3-uv`, `uv tool install --offline --no-config --python <py> <wheel>`) and for pipx (`PB-L-v3-cp3.14.9-pipx`, `PB-L-v3-cp3.12.3-pipx`, `pipx install --python <py> <wheel>`): `install`, `version`, `doctor`, `uninstall` and `install_skill` pass; `hash_pinned_install` is NOT RUN (no verified hash-pinned local-wheel form for uv or pipx), and `skill_manual_copy` is NOT RUN in every wheel v3 receipt. All six passed on CPython 3.12.3 and 3.14.9 on that one host; none is a support claim, and the receipts are host receipts supplied by the operator and not reproduced by another agent. The commands of the blocks below were read from the earlier runs; the `Evidence:` lines of the pip and uv blocks name receipts of the wheel v2 and the old wheel, and the wheel v3 receipts above record the same checks as `pass` for the new wheel.

### What the wheel v2 receipts record (run 2, history)

The receipts of run 2 (wheel v2) record, for pip (`PB-L-v2-pip-cp3.14.9`, `PB-L-v2-pip-cp3.12.3`): `install` pass (rc 0), `version` pass (`second-brain 0.1.0`), `doctor` pass (rc 0, ok=true, config.configured=false), `hash_pinned_install` pass (rc 0, version rc 0), the wrong-hash refusal pass (rc 1, `THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE`, `pip show` rc 1, no entry point), `uninstall` pass (rc 0, `pip show` rc 1, entry point gone) and `install_skill` pass (the install-skill harness, scenarios S01-S10). For uv (`PB-L-v2-uv-cp3.14.9`, `PB-L-v2-uv-cp3.12.3`): `install` pass (rc 0, `Installed 1 executable`), `version` pass, `doctor` pass (ok=true, configured=false), `uninstall` pass (`No tools installed` afterwards) and `install_skill` pass. `hash_pinned_install` is NOT RUN for uv (no verified uv form), `skill_manual_copy` is NOT RUN in every wheel v2 receipt, and pipx is NOT RUN (`PB-L-v2-pipx-notrun`). One observation, not a failure: with pip 24.0 on CPython 3.12.3, `pip show` printed an empty `License:` line for this wheel, while `importlib.metadata` read `License-Expression` MIT (receipt `PB-L-v2-pip-cp3.12.3`). Network access was not enforced in run 2 either. The `Recorded result` sentences below were read from run 1 (the old wheel); the `Evidence:` lines name the receipts of both runs, and the old wheel ones end with `(old wheel)`.

### Verify the bundle first

Do [section 3](#3-verify-the-bundle) first: `sha256sum -c SHA256SUMS` covers the wheel and `SKILL.md`, and it is the only check of the bundle files that Path B uses. Its limits are those of section 3: the list is not signed, so it detects corruption, not a malicious provider. pip, pipx and uv do not read `SHA256SUMS` and never compare the wheel with it. pip can compare the wheel with a hash that you give it (see "pip", below); that compares it with the number you typed, which is not the same as checking the file against `SHA256SUMS`.

### pip

Set `VENV` (a new directory) and `WHEEL` (the absolute path of `hermes_second_brain-0.1.0-py3-none-any.whl` in the verified bundle; `0.1.0` is the version in the receipts). Replace `python3` with the CPython 3.12 or newer that you want. The receipts ran the same steps with `/usr/bin/python3.12` and with a CPython 3.14.9 binary, each in its own new venv.

```
python3 -m venv "$VENV"
"$VENV/bin/python" -m pip --version
```

Evidence: venv_note@PB-L-v1-pip-cp3.14.9 (old wheel); venv_note@PB-L-v2-pip-cp3.12.3; venv_note@PB-L-v1-pip-cp3.12.3 (old wheel)

The receipts list `pip --version` among their commands and give the tool version in their header (pip 26.2.2 and pip 24.0); they record no separate result for that command. Install the wheel from the file, with no index and no dependencies:

```
"$VENV/bin/python" -m pip install --no-index --no-deps "$WHEEL"
```

Evidence: install@PB-L-v2-pip-cp3.14.9; install@PB-L-v1-pip-cp3.14.9 (old wheel); install@PB-L-v2-pip-cp3.12.3; install@PB-L-v1-pip-cp3.12.3 (old wheel)

Recorded result (old wheel, run 1): exit 0 and `Successfully installed hermes-second-brain-0.1.0`. This form checks no hash. To make pip refuse a wheel whose hash differs from the one you give it, write a requirements file with exactly one line (the wheel path, then its hash) and add `--require-hashes`. In the receipts this ran in its own new venv, not on top of the install above. `VENV_H` is a second new directory; do not reuse `VENV`:

```
python3 -m venv "$VENV_H"
echo "$WHEEL --hash=sha256:$WHEEL_SHA256" > "$REQ"
"$VENV_H/bin/python" -m pip install --no-index --no-deps --require-hashes -r "$REQ"
```

Evidence: hash_pinned_install@PB-L-v2-pip-cp3.14.9; hash_pinned_install@PB-L-v1-pip-cp3.14.9 (old wheel); hash_pinned_install@PB-L-v2-pip-cp3.12.3; hash_pinned_install@PB-L-v1-pip-cp3.12.3 (old wheel)

`$WHEEL_SHA256` is the 64 hexadecimal digits of the wheel, taken from its line of the `SHA256SUMS` you verified in section 3 (the receipts wrote `--hash=sha256:` followed by the full hash of the wheel), and `$REQ` is a new file. The form that worked is a plain absolute local path followed by `--hash=sha256:<full hex>`; a `file://` form was not needed and was not run. Recorded result (old wheel, run 1): exit 0, then `second-brain --version` exit 0 and `pip show hermes-second-brain` exit 0. The refusal was recorded too: with the last hex digit of the hash changed (3 to 0) in a third new venv, pip exited 1 with `THESE PACKAGES DO NOT MATCH THE HASHES`, `pip show hermes-second-brain` exited 1 with `Package(s) not found` and no entry point existed afterwards. Evidence for the refusal: `hash_pinned_install@PB-L-v2-pip-cp3.14.9`; `hash_pinned_install@PB-L-v2-pip-cp3.12.3` (the refusal is the `wrong_hash_refusal` note of these receipts); `hash_pinned_install@PB-L-v1-pip-cp3.14.9` (old wheel); `hash_pinned_install@PB-L-v1-pip-cp3.12.3` (old wheel). The hash in your file is only as good as the `SHA256SUMS` it came from.

Check the installed command and its environment (the receipts ran this after the install without a hash):

```
"$VENV/bin/second-brain" --version
"$VENV/bin/second-brain" doctor --json
```

Evidence: version@PB-L-v2-pip-cp3.14.9; version@PB-L-v1-pip-cp3.14.9 (old wheel); version@PB-L-v2-pip-cp3.12.3; version@PB-L-v1-pip-cp3.12.3 (old wheel); doctor@PB-L-v2-pip-cp3.14.9; doctor@PB-L-v1-pip-cp3.14.9 (old wheel); doctor@PB-L-v2-pip-cp3.12.3; doctor@PB-L-v1-pip-cp3.12.3 (old wheel)

Recorded result (old wheel, run 1): `second-brain 0.1.0` (exit 0) and `doctor --json` exit 0 with `ok=true`, the `fts5` check ok (`SQLite 3.53.1; Python 3.14.9` and `SQLite 3.45.1; Python 3.12.3`) and `config.configured=false`.

Remove the package with the uninstall command of pip:

```
"$VENV/bin/python" -m pip uninstall -y hermes-second-brain
```

Evidence: uninstall@PB-L-v2-pip-cp3.14.9; uninstall@PB-L-v1-pip-cp3.14.9 (old wheel); uninstall@PB-L-v2-pip-cp3.12.3; uninstall@PB-L-v1-pip-cp3.12.3 (old wheel)


Recorded result (old wheel, run 1): exit 0, the entry point gone, and nothing left of the package in `site-packages`. Taking the venv directory itself away is not exercised.

### pipx

pipx was run on the wheel v3 / README bundle in `PB-L-v3-cp3.14.9-pipx` and `PB-L-v3-cp3.12.3-pipx` (pipx 1.19.2; install, version, doctor and uninstall pass, harness 10/10); the command is `pipx install --python PY WHEEL`, plain, with no `--pip-args`. pipx itself came from PyPI into a scratch venv (network used; tool provenance NOT reviewed); the package install used the local wheel. The form with `--pip-args="--no-index --no-deps"` FAILED: pipx 1.19.2 applies those flags to its own shared pip upgrade ("Could not find a version that satisfies the requirement pip>=26.2.2", rc 1); that probe ran on the wheel v2 (old wheel (97b29bff6eb2..., bundle of 2026-11-29)) and is history. pipx hash-pinned install is NOT RUN, `skill_manual_copy` is NOT RUN, and macOS pipx stays NOT RUN (`PB-M-v2-pipx-notrun`, the owner-supplied run 3). pipx stays out of any support claim. The pipx facts are in section 11.5 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md); this guide shows no fenced command block for pipx.

History, before the wheel v3 receipts: pipx was NOT RUN (`PB-L-v1-pipx-notrun`). The receipt gives this reason, as recorded: "pipx is not obtainable: no executable, no module in either interpreter, no local wheelhouse; no download/apt/brew/sudo allowed. Result not inferred." The probes: `command -v pipx` found nothing (exit 1); `python -m pipx --version` printed `No module named pipx` for CPython 3.14.9 and for 3.12.3; no `pipx`, `uv` or `uvx` was found in the executable directories that the receipt lists (the uv used below sits in another directory); and no pipx wheel was found on the host. At that time this guide had no pipx command: nothing had been run, and no result was inferred from pip or uv. In those receipts the pipx install, version, doctor, hash-pinned install, uninstall and skill copy cells are all NOT RUN. The wheel v2 run recorded pipx as NOT RUN too (`PB-L-v2-pipx-notrun`; section 9.7 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md)); nothing is inferred from pip or uv.

### uv

uv was run in the old wheel receipts `PB-L-v1-uv-cp3.14.9` and `PB-L-v1-uv-cp3.12.3` and in the wheel v2 receipts `PB-L-v2-uv-cp3.14.9` and `PB-L-v2-uv-cp3.12.3`. The runs used uv 0.13.5 (x86_64-unknown-linux-gnu), the already-present executable described in the prerequisites; it was executed read-only, not copied and not installed, and its provenance NOT reviewed. They set the `UV_*` variables below to scratch directories (and `HOME` and the XDG directories too), told uv to download no interpreter (`UV_PYTHON_DOWNLOADS=never`) and to read no configuration file, and passed `--offline --no-config --python <interpreter>`. `$PYTHON` is the CPython 3.12 or newer that you want and `$S` is a scratch directory.

```
export UV_TOOL_DIR="$S/uv-tools" UV_TOOL_BIN_DIR="$S/uv-bin" UV_CACHE_DIR="$S/uv-cache" UV_PYTHON_INSTALL_DIR="$S/uv-py" UV_PYTHON_DOWNLOADS=never UV_NO_CONFIG=1
uv tool install --offline --no-config --python "$PYTHON" "$WHEEL"
"$UV_TOOL_BIN_DIR/second-brain" --version
"$UV_TOOL_BIN_DIR/second-brain" doctor --json
uv tool uninstall hermes-second-brain
uv tool list
```

Evidence: install@PB-L-v2-uv-cp3.14.9; install@PB-L-v1-uv-cp3.14.9 (old wheel); install@PB-L-v2-uv-cp3.12.3; install@PB-L-v1-uv-cp3.12.3 (old wheel); version@PB-L-v2-uv-cp3.14.9; version@PB-L-v1-uv-cp3.14.9 (old wheel); version@PB-L-v2-uv-cp3.12.3; version@PB-L-v1-uv-cp3.12.3 (old wheel); doctor@PB-L-v2-uv-cp3.14.9; doctor@PB-L-v1-uv-cp3.14.9 (old wheel); doctor@PB-L-v2-uv-cp3.12.3; doctor@PB-L-v1-uv-cp3.12.3 (old wheel); uninstall@PB-L-v2-uv-cp3.14.9; uninstall@PB-L-v1-uv-cp3.14.9 (old wheel); uninstall@PB-L-v2-uv-cp3.12.3; uninstall@PB-L-v1-uv-cp3.12.3 (old wheel)

Recorded result (old wheel, run 1): the install exit 0 with `Installed 1 executable: second-brain` and no interpreter downloaded; `second-brain 0.1.0`; `doctor --json` exit 0 with `ok=true` and the `fts5` check ok (`SQLite 3.53.1; Python 3.14.9` and `SQLite 3.45.1; Python 3.12.3`); the removal with exit 0 and `Uninstalled 1 executable: second-brain`, the entry point gone and `uv tool list` printing `No tools installed` (with CPython 3.14.9 the uv tool directory kept only `.gitignore` and `.lock`). Two uv cells are NOT RUN. One is the hash-pinned install: the receipts say that no uv hash-pinned local-wheel form was executed, so this guide gives no hash-pinning form for uv, and the pip form above is a pip command that is not shown to work with uv. The other is the manual skill copy, a plain file copy that the receipts record once, on the pip receipts, and did not repeat for uv.

### The skill file: manual copy

The old wheel does not carry `SKILL.md`, and pip, pipx and uv cannot install a skill file. The wheel v2 carries the skill text as package data and has the command `second-brain install-skill` (section 16), which writes that one file into a directory you name; the copy by hand below stays documented as the alternative, and it is the only way to place the file next to an old wheel. Use one of the two ways for a given skill directory (section 16, "One path per skill directory"). The manual copy has host receipts for the old wheel (run 1) and, for the wheel v2, one owner-supplied macOS receipt (`PB-M-v2-pip-cp3.13.5`); `skill_manual_copy` is NOT RUN in every wheel v2 receipt of the Linux host (run 2). Its commands copy `SKILL.md` from the bundle and do not depend on the wheel.

Do [section 3](#3-verify-the-bundle) first: `sha256sum -c SHA256SUMS` covers `SKILL.md`. Then set `BUNDLE` (the verified bundle directory) and `SKILL_DIR` (a directory you name; there is no default and nothing looks for one). The rules for `SKILL_DIR` are those of section 12: it must already exist, be absolute, be a real directory and not a symbolic link, not `/`, and not the install root, the configuration directory or the state directory. Run the three lines one after another and stop at the first one that fails:

```
mkdir "$SKILL_DIR/second-brain"
cp "$BUNDLE/SKILL.md" "$SKILL_DIR/second-brain/SKILL.md"
sha256sum "$SKILL_DIR/second-brain/SKILL.md"
```

Evidence: skill_manual_copy@PB-L-v1-pip-cp3.14.9 (old wheel); skill_manual_copy@PB-L-v1-pip-cp3.12.3 (old wheel); test:test_a_copy_lands_at_the_one_path_with_the_hash_of_the_sha256sums_line (sandbox CPython 3.11.18); test:test_the_copy_creates_nothing_but_the_directory_and_the_file (sandbox CPython 3.11.18); test:test_an_existing_entry_makes_mkdir_fail_and_the_block_changes_nothing (sandbox CPython 3.11.18)

`mkdir` has no `-p` on purpose. If `second-brain` already exists in `SKILL_DIR` (as a directory, a file or a link), `mkdir` fails with `File exists`: stop, and do not run the `cp` line or the `sha256sum` line. Nothing has been changed, and nothing is merged into a directory that is not yours. The printed hash must equal the hash on the `SKILL.md` line of the `SHA256SUMS` you verified. On macOS use `shasum -a 256 "$SKILL_DIR/second-brain/SKILL.md"` for the last line; that form is not exercised. The commands touch only that one directory and that one file; the sandbox tests compare the rest of the temporary tree before and after, with a decoy skill directory beside it, byte for byte with mode and mtime.

To remove them again:

```
rm "$SKILL_DIR/second-brain/SKILL.md" && rmdir "$SKILL_DIR/second-brain"
```

Evidence: skill_manual_copy@PB-L-v1-pip-cp3.14.9 (old wheel); skill_manual_copy@PB-L-v1-pip-cp3.12.3 (old wheel); test:test_removal_takes_exactly_the_file_and_the_directory (sandbox CPython 3.11.18)

`rmdir` removes an empty directory only, so a file that you added next to `SKILL.md` stays and the command fails. Nothing is recorded anywhere: there is no manifest, removal is manual, and there is no drift detection. If the copied file is edited or replaced later, nothing notices.

What the evidence is. The host receipts of the old wheel (run 1) record this copy once, as one run in a scratch directory with a decoy skill directory beside it: the first `mkdir` exited 0, the second exited 1 with `File exists`, the copied file's hash equalled the `SKILL.md` line of the bundle's `SHA256SUMS`, the decoy's hash and mtime did not change, and after the removal only the decoy was left. The run is on the pip receipts only and is tool independent (it is a plain file copy); it was not repeated for uv and pipx has no run. For the wheel v2 the owner-supplied macOS receipt (`PB-M-v2-pip-cp3.13.5`, not reproduced by any agent) records a manual copy once: the hash of the copy equalled the `SKILL.md` line of the bundle's `SHA256SUMS` and a second `mkdir` was refused. Its result file does not echo the copy command or the hash command, so it does not show that the lines of this subsection were the ones that ran. It is a host receipt supplied by the operator and not reproduced by another agent. The sandbox tests named above run the lines of this subsection with `/bin/sh` on synthetic data.

**Copying the file is not proof that a Hermes host loads it.** Whether a host loads and uses the skill is a separate fact, described in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) sections 5 and 6. The only receipt about it is the P1 handshake `P1-B-linux-x86_64-cp3.14.9-20261124`, which installed the P1 wheel with pip and is not reused for any Path B row.

A later Path A install with `--skill-dir` pointing at the same `SKILL_DIR` finds a `second-brain/SKILL.md` that its manifest does not own and refuses it as a foreign file (`skill_target_foreign`). That is read from the installer contract and not run: not exercised for Path B. For a file that `install-skill` wrote, the same refusal was run by the Path A harness (scenario A04 in H-cp3.12.3 and H-cp3.14.9; section 16).

### What the macOS receipt records (run 3, owner-supplied)

The owner ran the staged macOS Path B kit for the wheel v2 on one Mac on 2026-12-05 and supplied the result. The receipts are `PB-M-v2-pip-cp3.13.5`, `PB-M-v2-uv-notrun` and `PB-M-v2-pipx-notrun` (section 9.8 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md); the rows are in section 9 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md)). They are owner-supplied and not reproduced by any agent: no agent ran anything on macOS. The host, as reported: Darwin 25.5.0 arm64, macOS 26.5 build 25F71, bash 3.2.57, `/usr/bin/shasum` 6.02 and BSD `stat`. The interpreter was the conda build of CPython 3.13.5 (SQLite 3.50.2, FTS5 yes) with pip 25.1.1 in a fresh venv; it was the only interpreter (no CPython 3.12 or 3.14 on `PATH`). The receipt records: `shasum -a 256 -c SHA256SUMS` on the bundle (5 files OK); the hash-pinned install (`--no-index --no-deps --require-hashes`), which was the one install of the run, so the `install` and `hash_pinned_install` cells rest on one command; `second-brain --version` (`second-brain 0.1.0`); `doctor --json` (ok, the `fts5` check ok); the wrong-hash refusal (install rc 1, nothing installed); the uninstall (`pip show` rc 1, entry point gone); the install-skill harness (`--cli`, PASS, S01-S10); and a manual skill copy (its hash equals the `SKILL.md` line, a second `mkdir` is refused). That is TESTED-PASS for exactly one Path B row: macOS arm64 with the conda build of CPython 3.13.5 and pip; support_claim none. NOT RUN on macOS: uv and pipx (neither is on `PATH`, the script does not install them, and the pipx branch has never run on any host), Path A (the installer) for the wheel v2, macOS CPython 3.12 and 3.14, python.org and Homebrew builds, host skill loading, power loss, real read-only mounts, and upgrade and rollback. Nothing is carried from this Mac to another machine, tool or interpreter, and no Linux result is carried to macOS.

### Upgrade and rollback

Path B has no tested upgrade path and no tested rollback path, and nothing is retained: no previous version, no backup and no manifest. No receipt installed a second version. Installing a different wheel, or reinstalling an older wheel, over an existing Path B install is outside this evidence: not exercised. Use Path A (sections 7 and 9) when you need an upgrade with a rollback target.

### Uninstall

Each tool has its own uninstall, and the receipts ran only that: the uninstall of pip and the uninstall of uv shown above, and the uninstall of pipx recorded in `PB-L-v3-cp3.14.9-pipx` and `PB-L-v3-cp3.12.3-pipx` (`pipx uninstall` rc 0, entry point gone, `pipx list` empty), with the results recorded there; macOS pipx stays NOT RUN (`PB-M-v2-pipx-notrun`). The receipts record what those commands removed (the entry point and the package files in `site-packages` for pip; the uv tool and its executable for uv). They do not show what happens to your configuration, state or notes: no receipt compared a configuration, state or notes directory before and after, and the no-clobber check of section 11 is about the installer, not about Path B. So this guide makes no claim about those directories for Path B: not exercised for Path B. The `doctor` runs reported `config.configured=false` in the scratch environment of the runs, which says that no configuration was set there and nothing more.

### Coexistence with Path A

The installer refuses to replace a file or link at `<bin-dir>/second-brain` that it does not own (`bin_target_foreign`, sections 11 and 13). A `second-brain` command that a Path B tool put into the bin directory you give the installer would therefore be refused as foreign, unless you choose another `--bin-dir` or use `--no-bin-link`. Both paths can put a `second-brain` command on your `PATH` (the installer's bin link, a venv's `bin` directory, the uv tool bin directory), and which one runs depends on the order of `PATH`; use one of them. This is read from the installer contract and not run: not exercised for Path B, because no run installed Path B and Path A on the same host or into the same bin directory.

### The pip configuration pitfall

The design record of the installer (D1 in [PACKAGING_LIFECYCLE.md](PACKAGING_LIFECYCLE.md)) has this evidence from the sandbox: `--isolated` alone still reads `<venv>/pip.conf`, the file named by `PIP_CONFIG_FILE` and the system pip configuration file. The installer protects itself against that with `-I` and a fixed child environment; the pip commands above do not. Plain pip in your shell reads those files and your `PIP_*` variables, which can change where it looks for packages and what it requires. This is sandbox evidence of D1 (CPython 3.11.18 only, observed with the installer's design, not with a Path B run); the Path B receipts do not record the pip configuration of the host account, so whether a configuration file influenced them is not recorded. Check the pip configuration of the account that runs the install before you rely on `--no-index`.

### What Path B does not provide

Path B has no manifest, no rollback target, no drift detection, no ownership rule and no crash-safe switch; the table above says so for each. The host runs observed one thing about drift, as a fact and not as a check: after one line was appended to an installed file of the package (`hermes_second_brain/cli.py`), `pip check` exited 0 with `No broken requirements found.`, and a second `pip install` of the same version exited 0 with `already installed with the same version` and left the modified file unchanged. Neither command reported the change.

Evidence for the drift observation: drift_fact@PB-L-v1-pip-cp3.14.9 (old wheel); drift_fact@PB-L-v1-pip-cp3.12.3 (old wheel)

### What Path B does not prove

- **Host skill loading.** No Path B run loaded a skill into a Hermes host; the host skill loading cell is NOT RUN in every Path B row. The only receipt about a host loading the skill is the P1 handshake recorded in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) section 6, which installed the P1 wheel and is not reused here. The skill file of Path B is a file copy, or the file that `install-skill` writes, and nothing more.
- **Other interpreters, systems and macOS.** The Linux receipts are CPython 3.14.9 and 3.12.3 on one Linux x86_64 host (Ubuntu 24.04.2 LTS). One owner-supplied Path B run exists for macOS (run 3, 2026-12-05: pip with the conda build of CPython 3.13.5 on one Mac; not reproduced by any agent). Nothing here is a claim about macOS beyond that one row; uv, pipx, other macOS interpreters and Path A on macOS are NOT RUN. No other CPython, distribution, architecture or pip version was run.
- **A closed network.** Network access was not enforced in the runs (see the start of this section).
- **Process death and power loss.** No Path B install was interrupted, and no test cut power.
- **Signing, provenance and license.** The bundle is unsigned, the provenance of the uv executable was not reviewed, and the MIT license text in the LICENSE file applies by the owner's choice (no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet). The contribution policy of the license row (none is defined yet) stays open, and signing is an owner decision (no signing, the release is unsigned), in [RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md); the dependency and provenance review (B1) is recorded there as an owner decision on an evidence review with limits, not a pass. Path B changes none of its rows.
- **Reproduction.** The Linux receipts are host receipts supplied by the operator and not reproduced by another agent. The macOS receipts of run 3 are owner-supplied and not reproduced by any agent.
- **Owner acknowledgement and macOS.** On 2026-11-29 the owner acknowledged this section and section 9 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) as evidence-labelled with `support_claim` none, and requested one macOS Path B diagnostic round. The result is pending: macOS Path B remains NOT RUN until an owner-supplied receipt exists. It is not a support claim, not a release and not a decision about `install-skill`. Update, 2026-12-05: the result is no longer pending. The owner ran the kit and the receipt exists (run 3, `PB-M-v2-pip-cp3.13.5`, owner-supplied, not reproduced by any agent; see "What the macOS receipt records"); the sentences above are the status of 2026-11-29.

**This is a private project: nothing here is a public release. The bundle is unsigned. The MIT license text in the LICENSE file applies by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet. No platform support is claimed.**


## 16. install-skill: the skill file from the wheel (Path A and Path B)

`second-brain install-skill` is a command of the installed package. The wheel v2 and the wheel v3 have it; the old wheel does not. It writes the skill text that is packaged inside the wheel to one place and nothing else, and it works the same after Path A (the `second-brain` link of the installer) and after Path B (pip, pipx or uv). It is not a lifecycle: it keeps no manifest, has no rollback target, no drift check and no uninstall. The exact behaviour is the contract in [CLI_CONTRACT_V1.md](../CLI_CONTRACT_V1.md); this section is the user guide with its evidence. Preparation only: nothing here is a release, a signature or a support claim.

Set `SECOND_BRAIN` to the absolute path of the installed command (`$BIN_DIR/second-brain` after Path A, `$VENV/bin/second-brain` after pip, `$UV_TOOL_BIN_DIR/second-brain` after uv) and `SKILL_DIR` to a directory you name. There is no default and nothing looks for a Hermes directory. Run the command with `--dry-run` first: it runs every check and the read of the target, refuses exactly like a real run, and writes nothing.

```
"$SECOND_BRAIN" install-skill --skill-dir "$SKILL_DIR" --dry-run --json
```

Evidence: S02@H-cp3.14.9; S02@H-cp3.12.3; install_skill@PB-L-v2-pip-cp3.14.9; install_skill@PB-L-v2-pip-cp3.12.3; install_skill@PB-L-v2-uv-cp3.14.9; install_skill@PB-L-v2-uv-cp3.12.3

Then the same command without `--dry-run`:

```
"$SECOND_BRAIN" install-skill --skill-dir "$SKILL_DIR" --json
```

Evidence: S03@H-cp3.14.9; S03@H-cp3.12.3; install_skill@PB-L-v2-pip-cp3.14.9; install_skill@PB-L-v2-pip-cp3.12.3; install_skill@PB-L-v2-uv-cp3.14.9; install_skill@PB-L-v2-uv-cp3.12.3

Without `--json` the command prints three lines on stdout (`install-skill: <action> <skill file>`, `sha256: <hex>`, `warning: <code>: <message>`) and nothing on stderr; an error is `error: <CODE>: <message>` on stderr:

```
"$SECOND_BRAIN" install-skill --skill-dir "$SKILL_DIR"
```

Evidence: test:test_text_mode_prints_three_lines_on_stdout_and_nothing_on_stderr (sandbox CPython 3.11.18)

### What it writes, and what it never does

- It writes exactly one file, `<DIR>/second-brain/SKILL.md`, with the bytes packaged in the wheel; their sha256 must equal the value recorded in the program (2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d, the same as the `SKILL.md` of the bundle), otherwise nothing is written (exit 13). It creates the directory `<DIR>/second-brain` only when it is absent. While it writes it also creates, and then removes, one temporary file `<DIR>/second-brain/.SKILL.md.tmp.<pid>.<8 hex>`. The target is created by a no-clobber hard link, so a file is never replaced.
- Actions: `installed` (the file was written), `unchanged` (the file was already there with the packaged bytes; nothing is written), and for `--dry-run` `would_install` and `would_leave_unchanged`. Every success output carries the warning `skill_installed_not_proof_of_host_loading`, also for `unchanged` and for a dry run.
- It never lists `DIR` or `<DIR>/second-brain`, never replaces a file, never reads a config (it has no `--config`, and works with no config at all), never runs Hermes or any other process, and never detects a Hermes directory: `DIR` is always the one you give. It has no `--force`, no `--skill-source` and no uninstall; removal is manual (the removal lines of section 15 apply to this file too).
- `DIR` must already exist, be absolute and normalised (no `.` or `..` segment, no doubled or trailing slash; `~` is not expanded, the working directory is not used), not be a symbolic link, not be `/`, and neither it nor `<DIR>/second-brain` may be, or lie inside, the default install root, the configuration directory or the state directory (`$XDG_DATA_HOME`, `$XDG_CONFIG_HOME` and `$XDG_STATE_HOME` with `second-brain` appended; where a variable is unset, empty or relative, `~/.local/share`, `~/.config` and `~/.local/state` with `second-brain` appended) or the Python environment the command runs from. `<DIR>/second-brain` must be absent or a plain directory. The target must be absent, or a regular file with the packaged bytes (`unchanged`); another file, a link, a directory, a FIFO or a file over 1 MiB is refused.
- Limits the command has: a custom `state.dir` from a config file and a custom installer `--prefix` are not known to it. The threat model is the one of the installer, the same user; a hostile concurrent process of the same user is out of scope.

### Exit codes

| Exit | Code | Meaning | What to do |
| --- | --- | --- | --- |
| 0 | success | `installed`, `unchanged`, or a dry run that found nothing to refuse | nothing; read the warning: the file is installed, which is not proof that a host loaded it |
| 2 | usage error | `--skill-dir` is missing, or an unknown flag such as `--config` | give `--skill-dir DIR`; there is no other option |
| 8 | `IO_ERROR` | `DIR`, `<DIR>/second-brain` or the target cannot be inspected, read or written (permission, I/O), or a racing writer removed the target; a temporary file or a directory this run created is cleaned up | fix the permission or the file system problem and run again; a dry run shows the same refusal without writing |
| 11 | `SKILL_DIR_INVALID` | a rule for `DIR` is broken (relative, `~`, not normalised, missing, a symbolic link, `/`, one of the protected directories or the Python environment), or `<DIR>/second-brain` exists and is not a plain directory | pass an existing, dedicated, absolute directory that is not a link; nothing was written |
| 12 | `SKILL_TARGET_FOREIGN` | `<DIR>/second-brain/SKILL.md` exists with other bytes, or as a link, directory, FIFO or a file over 1 MiB | move it away yourself and run again; the command never replaces it |
| 13 | `SKILL_INTEGRITY` | the skill text packaged in the wheel is missing, unreadable or does not match its recorded sha256 | do not use this wheel: fetch the bundle again and verify it (section 3); nothing was written |
| 70 | `INTERNAL_ERROR` | an unexpected exception; the output names the class only | keep the output; run again once |

Evidence per row, in the same words as the receipts: exit 2 is scenario S08 (a missing `--skill-dir` is a usage error), exit 8 is S09 (a read-only directory gives `IO_ERROR`), exit 11 is S06 (unsafe directories are refused), and exit 12 is S05 (a modified file is refused and kept); each is recorded as `pass` in `S08@H-cp3.14.9`, `S08@H-cp3.12.3`, `S09@H-cp3.14.9`, `S09@H-cp3.12.3`, `S06@H-cp3.14.9`, `S06@H-cp3.12.3`, `S05@H-cp3.14.9` and `S05@H-cp3.12.3`, and by `install_skill@PB-L-v2-pip-cp3.14.9`, `install_skill@PB-L-v2-pip-cp3.12.3`, `install_skill@PB-L-v2-uv-cp3.14.9` and `install_skill@PB-L-v2-uv-cp3.12.3` (S01-S10). Exit 13 and exit 70 have sandbox tests only (CPython 3.11.18): `test_a_tampered_package_is_exit_13_and_writes_nothing` and `test_an_unexpected_exception_is_exit_70_with_the_class_name_only`; no host run produced either. A Hermes-shaped directory with canary files kept every canary byte, mode and mtime (S07, recorded as `pass` in `S07@H-cp3.14.9` and `S07@H-cp3.12.3`), and no configuration file is needed (S10). Without `--json` the host harness also runs text mode in S03 and S04 as its script defines them; the receipts record only that those scenarios passed.

### One path per skill directory

Use one path per skill directory: the installer of Path A (`--skill-source` and `--skill-dir`, section 12), `install-skill`, or the manual copy of section 15. The commands do not share records: `install-skill` never reads or writes the installer manifest, journal or lock.

- `install-skill` run after Path A gives `unchanged` when the file the installer wrote has the same bytes (scenario A02, the installed command sees the installer's file as unchanged: `A02@H-cp3.14.9`, `A02@H-cp3.12.3`). That result says nothing about who owns the file: the installer's manifest still owns it and `install-skill` does not know that. A modified or older file gives exit 12.
- A run of Path A made after `install-skill` on the same directory is refused by the installer with `skill_target_foreign`, its existing behaviour, because its manifest does not own the file (scenario A04, the installer refuses a file `install-skill` wrote: `A04@H-cp3.14.9`, `A04@H-cp3.12.3`). Move the file away yourself if you want to switch to Path A.
- The installer's uninstall never removes a file `install-skill` wrote: it removes its own file and keeps the foreign one (scenario A05: `A05@H-cp3.14.9`, `A05@H-cp3.12.3`). `install-skill` has no uninstall, so removal is manual: delete the one file and then the empty `<DIR>/second-brain` directory yourself, as in section 15.
- The installed command refuses the install root and the Python environment of the installer (scenario A03: `A03@H-cp3.14.9`, `A03@H-cp3.12.3`), because `install-skill` knows the default install root and the environment it runs from.

### Installation is not proof of host loading

Installation is not proof of host loading. The file `<DIR>/second-brain/SKILL.md` being present, with the warning `skill_installed_not_proof_of_host_loading` on every success, shows that a file was written; it does not show that a Hermes host discovered, loaded or called the skill, and the command never runs Hermes. Host skill loading is NOT RUN in every wheel v2 receipt: the only receipt about a host loading the skill is the P1 handshake recorded in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) section 6, which installed the P1 wheel and was not rerun on the wheel v2. A skill of the same name elsewhere in a skill directory is not detected, because the command never lists anything.

### The manual copy stays the alternative

The manual copy of Path B ([section 15](#15-path-b-pip--pipx--uv-tool), "The skill file: manual copy") is still documented and still works with the `SKILL.md` of the bundle: it needs no wheel and no installed command. Its host receipts are for the old wheel and, for the wheel v2, one owner-supplied macOS receipt; for the wheel v2 on the Linux host the manual copy is NOT RUN. Use it when you want to see every step yourself, or `install-skill` when you want the refusals above.

### What was run, by which receipt

- Path A, wheel v2: the install-skill harness (`scripts/skill_command_check.py --pyz`) ran the installer zipapp into a temporary world and then the installed command, in 15 scenarios (S01-S10 for the command, A01-A05 for the interplay with the installer). `H-cp3.12.3` ran with the overlay venv of CPython 3.12.3 (pip 24.0, setuptools 79.0.1) as the installer's interpreter, because the plain CPython 3.12.3 has no pip; the receipt calls it the first run of the installer zipapp outside the gate on CPython 3.12.3. `H-cp3.14.9` ran with the CPython 3.14.9 of the host tools and its own pip 26.2.2. Both are recorded as verdict PASS with all 15 scenarios `pass` (section 10 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md)); they were not rerun after the test-only fix of card t_e256fd6f, and the bundle files had the BUILD hashes when they were hashed again after the runs (the operator did not hash them at harness time).
- Path A and Path B, wheel v3 / README bundle (REL-4, 2026-12-05): the same harness ran against the installer zipapp (`H-v3-cp3.12.3` and `H-v3-cp3.14.9`: PASS 15/15, the 3.12.3 run with the overlay venv) and against the installed command of pip, uv and pipx on CPython 3.12.3 and 3.14.9 (`install_skill` pass, S01-S10, 10/10, in the six `PB-L-v3-*` receipts of section 15); host skill loading stays NOT RUN, and the manual copy is NOT RUN on the wheel v3.
- Path B, wheel v2: the same harness against the installed command (`--cli`, before the uninstall) is the `install_skill` check, recorded as `pass` (S01-S10) in `PB-L-v2-pip-cp3.14.9`, `PB-L-v2-pip-cp3.12.3`, `PB-L-v2-uv-cp3.14.9` and `PB-L-v2-uv-cp3.12.3`. pipx is NOT RUN (`PB-L-v2-pipx-notrun`).
- Path B, wheel v2, macOS: the owner-supplied run 3 (not reproduced by any agent) ran the same harness against the installed command of pip with the conda CPython 3.13.5 (`--cli`, before the uninstall); the `install_skill` check is `pass` (S01-S10) in `PB-M-v2-pip-cp3.13.5`. uv and pipx on macOS are NOT RUN (`PB-M-v2-uv-notrun`, `PB-M-v2-pipx-notrun`).
- Sandbox only (CPython 3.11.18): the unit tests named in the blocks and in the exit-code evidence above, and the boundary tests of the repository that prove the command writes nothing but the one file and that the read-only commands never open a skill directory.
- NOT RUN or not exercised: Path A on macOS for the wheel v2, uv and pipx on macOS, macOS interpreters other than the conda CPython 3.13.5 of the one owner-supplied run, host skill loading, the manual copy on the wheel v2 on Linux, exit 13 and exit 70 on a host, a real read-only mount (S09 uses a directory whose permission bits forbid writing, not a mounted read-only file system), power loss, and any interpreter other than CPython 3.12.3 and 3.14.9 on the one Linux x86_64 host of the receipts (and the conda CPython 3.13.5 of the one owner-supplied macOS run). The Linux receipts are host receipts supplied by the operator and not reproduced by another agent; the macOS receipt is owner-supplied and not reproduced by any agent.

**This is a private project: nothing here is a public release. The bundle is unsigned. The MIT license text in the LICENSE file applies by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet. No platform support is claimed.**
