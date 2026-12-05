# Release artifact: bundle, checksums, provenance (P2.4a)

## 1. Status, scope and non-claims

This document describes the private release bundle produced by `scripts/release_bundle.py` and how to check it.
The bundle is `private-blocked` and unsigned: every `PROVENANCE.json` says `release_status = "private-blocked"` with the reason
"signing, builder policy, independent rebuild, publication channel and release approval are not done; no public release is authorized".

This document makes no platform support claim. This is not a public release. This is not a claim of P1 human acceptance.
The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.

What the first card of this document (P2.4a) did not do: no publishing, no signing, no upload, no license text, no version bump; the MIT license file was added later
(card WV2-6, sections 2 and 4). Nothing is published now either. Everything that still
blocks a public release is listed in `RELEASE_BLOCKERS.md`. Evidence labels: results quoted from this card are CPython
3.11.18 sandbox evidence only (no CPython >=3.12, no macOS).

## 2. Bundle contents

A bundle directory holds exactly six files, all side by side (nothing is nested inside the zipapp):

| File | Role | What it is |
| --- | --- | --- |
| `hermes_second_brain-<version>-py3-none-any.whl` | `wheel` | The pure wheel: tag `py3-none-any`, `Requires-Python: >=3.12`, no `Requires-Dist`, console script `second-brain`. Contains only the package modules, the one packaged skill file `hermes_second_brain/skill_data/SKILL.md` (a byte mirror of the skill; the `install-skill` command reads it), the five dist-info files and the licence file `<name>-<version>.dist-info/licenses/LICENSE` (the member name setuptools 79.0.1 wrote in the sandbox build); never config, state, tests or the installer. |
| `hermes_second_brain-<version>.tar.gz` | `sdist` | The source distribution (section 2.1): the PEP 625 name, written by an own deterministic writer and never by setuptools. Its `PKG-INFO` is the wheel's METADATA. |
| `second-brain-installer.pyz` | `zipapp` | The stdlib-only installer from `installer/sb_installer/`, written by an own deterministic writer (sorted members, fixed dates, stored). Not part of the wheel. On an interpreter older than 3.12 it exits 3 with a version message. |
| `SKILL.md` | `skill` | Byte copy of `adapters/hermes/skills/second-brain/SKILL.md`; the build asserts equality. |
| `SHA256SUMS` | checksums | One line for each of the five other files (not itself): `<64 lowercase hex><two spaces><bare name>`, sorted bytewise, LF only, final newline. |
| `PROVENANCE.json` | record | Observed build facts, schema_version 2 (section 6). |

### 2.0 The wheel v3 / README bundle (current)

The current bundle is the wheel v3 / README bundle that the REL-3 card t_21e9bc7e built outside the repository with the sandbox CPython 3.11.18 toolchain (pip 24.0, setuptools 79.0.1, wheel 0.46.3) from a frozen manifest (105 files; sha256 of the manifest 76ae3ecf0c5f5a96c83acb3605bf4eefe2be93e73af09282854f276ce9512899), with `--source-date-epoch 1700000000`. It is the bundle prepared for the owner. It is private-blocked, not signed and not published, and `support_claim` is none. The wheel v2 bundle of 2026-11-29 (section 2.0a) is history, and the old wheel (a five-file bundle without sdist) is history too; neither is described here as current. The six files, as recorded by REL-3 and seen again, equal, by REL-4 (card t_77166802) on the host:

| File | sha256 | Size (bytes) |
| --- | --- | --- |
| `hermes_second_brain-0.1.0-py3-none-any.whl` (wheel v3) | 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896 | 62459 |
| `hermes_second_brain-0.1.0.tar.gz` (sdist) | b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108 | 184353 |
| `second-brain-installer.pyz` | e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b | 229800 |
| `SKILL.md` | 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d | 5224 |
| `SHA256SUMS` | c5cbbb77321a51e6329e50abc84b552fb0bf00f98f5578bc93783d967a4a3e46 | 458 |
| `PROVENANCE.json` | 922ef9eb192042c6666ff2cff84ac20952135b452d6191e8807c609b2f959c45 | 2747 |

Against the bundle of 2026-11-29 the pyz and `SKILL.md` are the same files (the pyz holds only the installer code); the wheel and the sdist are new (their README bytes, the long description, changed with the README, and the contributions wording of `PROVENANCE.json` changed), and so are `SHA256SUMS` and `PROVENANCE.json`. The wheel has 51 members, the sdist 49 files under `hermes_second_brain-0.1.0/`, and the METADATA long description equals `README.md` byte for byte (REL-3). The bundle was built twice from fresh copies with the same epoch and gave six identical hashes (REL-3), and `check-sdist-rebuild` is IDENTICAL (section 4.1).

### 2.0a The wheel v2 bundle (history; old wheel (97b29bff6eb2..., bundle of 2026-11-29))

This bundle is history: it is the wheel v2 bundle of 2026-11-29 that the BUILD card t_601ab6e8 built outside the repository with the sandbox CPython 3.11.18 toolchain (pip 24.0, setuptools 79.0.1, wheel 0.46.3) from a frozen manifest, with `--source-date-epoch 1700000000`. It was private-blocked, not signed and not published, and `support_claim` was none. The six files, as recorded by the BUILD card and seen again, equal, by the HOST-A card (t_81731bd7) and the HOST-B card (t_ade3d1c2) on the host (the pyz and `SKILL.md` rows are the same files as in the current bundle):

| File | sha256 | Size (bytes) |
| --- | --- | --- |
| `hermes_second_brain-0.1.0-py3-none-any.whl` (wheel v2) | 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d | 60329 |
| `hermes_second_brain-0.1.0.tar.gz` (sdist) | 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36 | 184353 |
| `second-brain-installer.pyz` | e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b | 229800 |
| `SKILL.md` | 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d | 5224 |
| `SHA256SUMS` | 0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf | 458 |
| `PROVENANCE.json` | 8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb | 2713 |

What the BUILD card observed: the wheel has 51 members (45 package files including `skill_data/SKILL.md`, and the six dist-info files `licenses/LICENSE`, METADATA, WHEEL, entry_points.txt, top_level.txt and RECORD), all dated with the epoch; the licence member is `hermes_second_brain-0.1.0.dist-info/licenses/LICENSE`; the METADATA is version 2.4 with `License-Expression: MIT`, `License-File: LICENSE`, `Requires-Python: >=3.12`, no `Requires-Dist`, no e-mail address, no `Operating System ::` classifier and no host path; the entry point is `second-brain = hermes_second_brain.cli:main`; the packaged skill file and the `SKILL_SHA256` literal equal the sha256 of the bundle's `SKILL.md`; the sdist has 49 members under `hermes_second_brain-0.1.0/` and its `PKG-INFO` equals the wheel's METADATA; `PROVENANCE.json` has `schema_version` 2, `release_status` private-blocked and `reproducible_build_checked` true. The wheel was built with `--ignore-requires-python` on CPython 3.11.18 (`build_python_meets_requires` false); CPython 3.12 or newer was exercised only on the host receipts (CPython 3.12.3 and 3.14.9).

### 2.1 The sdist (WV2-7)

The file is `hermes_second_brain-<version>.tar.gz` (PEP 625 name; the version is read from the wheel's METADATA). It is written by `scripts/release_bundle.py` with the standard library only (`tarfile`, `struct`, `zlib`): no setuptools sdist, no shell.

- Members: sorted bytewise under the one top directory `hermes_second_brain-<version>/`; regular files only (no directory entries, links or devices); uid and gid 0, empty uname and gname, mode 0644; mtime = `SOURCE_DATE_EPOCH`.
- Allow-list, the whole content: `PKG-INFO` (the wheel's METADATA, byte for byte), `LICENSE`, `README.md`, `pyproject.toml`, `src/hermes_second_brain/**/*.py` and the one skill data file `src/hermes_second_brain/skill_data/SKILL.md`. The writer refuses any other name.
- Denylist behind the allow-list (`verify` rejects these names even if the allow-list were widened by mistake): `tests/`, `docs/`, `scripts/`, `installer/`, `adapters/`, `processing/`, `provenance/`, `.worktrees`, `.git`, agent log file names, `setup.cfg`, `*.egg-info`, `__pycache__` and `.pyc` files, secret-like names; in any member's content host paths (`/home/`, `/srv/`, `/Users/`, `/workspace`, `.worktrees`) and e-mail addresses.
- Why `tests/` is not in the sdist: the sdist holds exactly what the wheel is built from. The tests are about 47 thousand lines and are not needed to build or to install, and whether to ship them is a decision for the owner. `tests/` is not in the sdist today; putting them in later means changing the allow-list, the verifier and this section together.
- Format: USTAR (`tarfile.USTAR_FORMAT`), header magic `ustar\x0000`, one constant `SDIST_TAR_FORMAT`. PyPI requires the tar header magic `ustar\x0000`; GNU is slated for a warning and then rejection (its magic is `ustar  \0`), so the first contract text (GNU) was replaced on the architect's ruling of card t_ff0f07d1. PAX would give the same bytes for our content but permits extended headers, which would make the output depend on a name; USTAR cannot carry one. A non-ASCII name, a name over 100 bytes or any extended header makes the writer raise or `verify` reject. No `tarfile` default is used anywhere in the sdist path.
- Gzip: the tar is wrapped in a gzip member whose header holds the epoch as mtime, no file name and a zero flags byte, and whose deflate data are stored blocks (level 0, `compresslevel` 0 in effect). Reason: stored blocks do not depend on a compression algorithm or on the zlib build, so the bytes are a function of the content alone. The writer lays the stored blocks out itself (at most 65535 bytes each) and does not call `gzip.GzipFile(compresslevel=0)`, because that call splits the blocks by the size of its `write` calls: the same tar gave different bytes for different chunk sizes in the probe (test `test_the_bytes_do_not_depend_on_how_zlib_splits_stored_blocks`). The probe was on CPython 3.12 / zlib 1.3; on CPython 3.14.9 / zlib 1.3.2 the standard library gave equal bytes for both chunkings, so the test asserts the writer's own block layout and not the library's behaviour, and the bytes of the writer do not depend on either.
- Limits: cross-toolchain equality of the sdist is not tested, that is the same bytes from another Python version, another tarfile or another host. PyPI's acceptance of this archive is inferred from its documented rules (name, one top directory, `PKG-INFO` present, header magic) and has not been exercised; nothing is uploaded.

## 3. Build

```
python3 scripts/release_bundle.py build --out /tmp/second-brain-bundle --source-date-epoch 1700000000
```

`--out` must be a new or empty directory outside the repository (a path inside the repository, a symbolic link, a file or a
non-empty directory is refused). `--source-date-epoch` is an integer from 315532800 (1980-01-01, the first zip
timestamp) to 4354819198 (2107-12-31, the last one) and is recorded. The build never touches the network, never runs the installer and writes only to `--out` and to
temporary directories it removes again.

Recipe (architect-approved, offline): copy ONLY `pyproject.toml`, `README.md`, `LICENSE` and `src/` to a clean temporary directory (no
`__pycache__`, `.pyc`, `.git`, `build`, `dist`, `*.egg-info`, `.venv`; file modes normalised to 0644 and directories to 0755),
run with `SOURCE_DATE_EPOCH=<N>` and umask 022:

```
<python> -m pip wheel --no-deps --no-build-isolation --no-index -w <wheel_out> <source_copy>
```

`--ignore-requires-python` is added only when the running interpreter is older than the package's `Requires-Python`
(a sandbox with CPython 3.11); it is recorded as `build_python_meets_requires: false`. A build on CPython >=3.12 records
`true`. The child process gets a minimal environment (`PATH`, a temporary `HOME` and `TMPDIR`, `SOURCE_DATE_EPOCH`,
`PIP_CONFIG_FILE` set to the null device, `PYTHONDONTWRITEBYTECODE`); no value of the caller's environment is passed on. The staged copy holds the `.py` files of `src/` and the one skill data file, nothing else of `src/`.
The sdist is written from that staged copy after the wheel build, with the wheel's METADATA as `PKG-INFO`. The wheel, the sdist
and the zipapp are built twice from two fresh copies in different temporary directories and compared. The epoch must fit the 32-bit time of the gzip header (at most 4294967295), else the build is refused.

The build refuses (exit status 1, nothing written) when `LICENSE` is not the pinned MIT text (`LICENSE_SHA256` in the script), when
`src/hermes_second_brain/skill_data/SKILL.md` differs from `adapters/hermes/skills/second-brain/SKILL.md`, or when the built wheel has no single
`dist-info/licenses/LICENSE` member equal to the staged `LICENSE` (setuptools only warns when a license file pattern matches nothing).

Exit status 0 = bundle written; exit status 1 = the build failed (pip failed or timed out, a source is missing or is a symbolic
link) and nothing is left in `--out`; exit status 2 = refused (bad arguments or an unsafe `--out`).

## 4. Verify

```
python3 scripts/release_bundle.py verify /tmp/second-brain-bundle
python3 scripts/release_bundle.py verify /tmp/second-brain-bundle --source-root .
```

`verify` reads the bundle and changes nothing. It checks: exactly the six expected files (wheel, sdist, zipapp, `SKILL.md`, `SHA256SUMS`, `PROVENANCE.json`; extra, missing, linked or nested files
fail); `SHA256SUMS` in the one accepted shape and equal to the recomputed digests; the wheel with `zipfile` only (tag
`py3-none-any`, `Requires-Python >=3.12`, no `Requires-Dist`, exactly the console script `second-brain`, every `RECORD` hash and size,
members only `hermes_second_brain/**/*.py`, exactly the one file `hermes_second_brain/skill_data/SKILL.md` and exactly METADATA, WHEEL, RECORD, entry_points.txt, top_level.txt and `licenses/LICENSE` in the dist-info directory (a second data file, a second or missing licence member, or a licence member whose bytes are not the pinned MIT text fail), modes 0644 or
0664, stored or deflated, every member date equal to the recorded epoch, and a denylist as a second net: `tests/`, `installer/`, `adapters/` at the top
level, `__pycache__`, `.pyc`, `.env`, `*.pem`, `id_*`); the zipapp (shebang, members only `__main__.py` and
`sb_installer/**/*.py` sorted bytewise, stored, fixed dates, the generated `__main__.py`); and `PROVENANCE.json` (exact keys, value types,
constant `release_status`, hashes and sizes equal to the files, the artifacts in the order wheel, sdist, zipapp, skill, internally consistent reproducibility fields, no absolute path); and the sdist (`verify` opens the sdist with `tarfile` without extracting anything). The sdist rules:

- the container: a gzip header with method 8, a zero flags byte, no file name and an mtime equal to the recorded epoch; exactly one complete gzip member (no data after it), inflated up to a fixed bound;
- the tar: every 512-byte header has the magic `ustar\x0000`, no pax extended header (typeflag `x` or `g`), no GNU long-name or long-link member (`L`, `K`), no use of the USTAR prefix field; names are ASCII;
- every member: regular files only; safe names (no absolute or `..` names, no duplicates); under the top directory `hermes_second_brain-<version>/`; on the allow-list and not on the denylist; mode 0644, uid and gid 0, empty uname and gname, mtime equal to the epoch; not larger than the member limit; members sorted bytewise; the required members present;
- the canonical form: `verify` rebuilds the archive bytes from the members with the same writer and requires them to equal the file, which proves the tar format, the order, the padding and the gzip layout together;
- the cross-checks with the wheel: `PKG-INFO` equal to the wheel's METADATA byte for byte; the metadata validator also runs on PKG-INFO (the rules below); the `LICENSE` member equal to the wheel's licence member and to the pinned text; the version in the file name equal to the wheel's version; with `--source-root`, every `src/` member, `LICENSE`, `README.md` and `pyproject.toml` equal to the source bytes and the member set equal to the allow-list of the source tree;
- no host path and no e-mail address in any member.

Without any source root it also checks that the wheel's `skill_data/SKILL.md` member equals the bundle's `SKILL.md` and that the literal
`SKILL_SHA256 = "<64 hex>"` in the wheel's `domain/skill_install.py` equals the sha256 of that member, and it runs the metadata validator on the
wheel's METADATA: the required fields, Metadata-Version 2.1 to 2.4, the name, the version, a one-line summary, the Markdown content type, a
non-empty description, `Requires-Python: >=3.12`, `License-Expression: MIT`, `License-File: LICENSE`, no `Requires-Dist`, no e-mail field and no `@` in
any header value, classifiers only from the allowed set of `pyproject.toml` (never `Operating System ::`, `License ::` or
`Programming Language :: Python :: 3.x`; a status of at most Alpha) and `Project-URL` only the owner's repository. The validator is not
`twine check`. It does not render the README (readme_renderer), does not know the PyPI classifier registry, applies no PyPI server-side rule and
uploads nothing.

With `--source-root DIR` it also compares the wheel members (the packaged skill file and the licence member included) and the zipapp members and bytes with that checkout, the `SKILL.md`
bytes, the console script with `[project.scripts]`, and recomputes `source.tree_sha256`. Without it these cross-checks are not
performed and the output says `source cross-check: not performed (no --source-root)`.

Exit status 0 = pass; exit status 1 = at least one finding (each line names the failing artifact: `FAIL <artifact>: <message>`);
exit status 2 = refused (BUNDLE_DIR or `--source-root` is not a directory, bad arguments). A pass means the six files are consistent
with each other; it does not prove who built them (section 6).

### 4.1 check-sdist-rebuild (informational, not part of verify)

```
python3 scripts/release_bundle.py check-sdist-rebuild /tmp/second-brain-bundle
```

The command is informational and not part of `verify`: `verify` never runs it and never needs a build tool. It runs the setuptools build on the content of the sdist, which can execute code from the package sources, so run it only on a bundle you built or trust; `verify` is the command that runs nothing. Before any build it refuses to build unless the `[build-system]` table of the unpacked `pyproject.toml` is exactly `requires = ["setuptools>=77"]` and `build-backend = "setuptools.build_meta"` with no other key (so no `backend-path` and no other backend; the one constant `SDIST_BUILD_SYSTEM` in the script); a refusal prints the reason, exits 1 and starts no pip. That check does not make the package sources trusted, which is why the sentence above stands. The command leaves the bundle unchanged. It checks that the sdist passes its own rules, unpacks it into a scratch directory under the temporary directory (the members are written by this script, nothing is extracted by `tarfile`), runs the recorded wheel command (`pip wheel --no-deps --no-build-isolation --no-index`, offline, `SOURCE_DATE_EPOCH` and umask 022 as recorded) on the unpacked tree, and compares the new wheel with the bundle wheel member by member (names, order, bytes, dates, attributes, compression method), ignoring nothing. It prints every difference. Exit status 0 = the wheel is identical; 1 = a difference, or the build could not run (a missing file, a recorded command that is not the known recipe, a failing pip; the reason is printed); 2 = refused (not a directory). The scratch directory is removed afterwards. It proves, for one toolchain, that the sdist is enough to rebuild the wheel; it says nothing about another toolchain.

## 5. Checksum verification

Run these inside the bundle directory, with the tool that ships with the operating system:

- Linux: `sha256sum -c SHA256SUMS` (exercised in the sandbox for this card: exit 0 for a good bundle).
- macOS: `shasum -a 256 -c SHA256SUMS` — not exercised on any host except once, in the owner-supplied macOS Path B run on the wheel v2 bundle (receipt PB-M-v2-pip-cp3.13.5, not reproduced by any agent: exit 0, 5 files OK). On any other macOS host it is NOT RUN, and neither Path A macOS receipt, the owner-supplied run 1 (FAIL) or run 2 (PASS), shows a run of it.

The format is the plain two-space form that both tools read. `SHA256SUMS` covers the wheel, the sdist, the zipapp, `SKILL.md` and
`PROVENANCE.json`; it does not cover itself. A checksum file next to the files it covers detects accidents and partial
copies, not a deliberate swap of both (section 8).

## 6. What PROVENANCE.json proves and does not prove

Keys (schema_version 2; observed facts only: no host name, user, absolute path, time of the build or version-control data):
`schema_version`, `release_status`, `release_status_reason`, `package` (name and version read from the wheel's METADATA),
`artifacts` (role, name, sha256, size of the wheel, the sdist, the zipapp and the skill, in the order wheel, sdist, zipapp, skill), `source` (`tree_sha256` over the sorted
`relpath NUL sha256 LF` lines of every file that went into the wheel (`LICENSE` and the skill data file included), the sdist or the zipapp plus `SKILL.md`; `vcs_revision` is always null),
`build` (epoch, umask, the command with placeholders, `build_python_meets_requires`, interpreter/setuptools/wheel/pip versions,
system and machine), `reproducibility` (`builds_compared`, `wheel_sha256_identical`, `sdist_sha256_identical`, `pyz_sha256_identical`, scope, the observed difference or null),
`reproducible_build_checked` (true only when the wheel, the sdist and the zipapp were all identical) and `non_claims`. Schema 2 replaced schema 1 of the earlier five-file bundle; the strict key checks of `verify` follow schema 2 only.

It proves: which exact files were hashed, under which toolchain and epoch, that the wheel, the sdist and the zipapp came out byte-identical
from two clean copies (or, if not, what differed), and that the record has not been edited without also editing `SHA256SUMS`.

It does not prove: who built the bundle, that the source is the reviewed or committed source, that the bundle is the same on
another host or toolchain, or that any dependency or license review took place. Non-claims recorded in every file: not signed;
no SLSA level; licensed under the MIT licence by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet; provenance and dependency review is an owner-accepted evidence review with named limits; no claim that the project is clean, safe or approved; no independent
rebuild; no support claim.

## 7. Reproducibility statement

Observed: on the same toolchain (CPython 3.11.18, setuptools 79.0.1, wheel 0.46.3, pip 24.0, Linux x86_64), with a fixed
`SOURCE_DATE_EPOCH` and umask 022, two clean copies built in different temporary directories gave a byte-identical wheel, a byte-identical sdist and a
byte-identical zipapp, and separate invocations of `build` into different output directories agreed file by file. The build
directory, locale, time zone, stale `build/` or egg-info directories, file creation order and the checkout's umask are not inputs.
The epoch and the umask are inputs: a different epoch or umask gives different bytes.

Claimed: "reproducible on the same toolchain, same builder, two clean copies". `reproducible_build_checked` is true only when the wheel, the sdist and the zipapp
were all identical in that comparison; otherwise it is false and `difference` states what differed. A further observation (informational, see section 4.1; `check-sdist-rebuild` is never part of `verify`): the wheel rebuilt offline from the sdist was compared with the bundle wheel. The BUILD card t_601ab6e8 recorded `check-sdist-rebuild` as IDENTICAL: the wheel rebuilt from the sdist is byte for byte the bundle wheel of the wheel v2, history (sha256 97b29bff6eb2), with no difference, on the one sandbox toolchain (CPython 3.11.18, setuptools 79.0.1). The HOST-B card t_ade3d1c2 recorded the same IDENTICAL line, with no difference, on CPython 3.12.3 (an overlay venv with pip 24.0 and setuptools 79.0.1) and on CPython 3.14.9 (an overlay venv with the system site packages, pip 26.2.2 and setuptools 79.0.1), both from a copy of the bundle (section 9.6 of RECORDED_HOST_RESULTS.md). That is a result for those three toolchains, one at a time: it says nothing about another toolchain, and it is not an independent rebuild. The same card installed the sdist alone, offline, with pip into a scratch prefix (rc 0 on both interpreters); the wheel that pip built in that step was not byte equal to the bundle wheel, because that pip path does not use the bundle's fixed build epoch, which is a separate fact and not a defect claim. The HOST-A card recorded that the bundles the lifecycle gate built itself on the two overlay rows (P2-L-v5-cp3.12.3-overlay, P2-L-v5-cp3.14.9-overlay) had the same wheel, sdist, zipapp and `SKILL.md` hashes as the BUILD bundle; their `SHA256SUMS` and `PROVENANCE.json` differed from it, and the host operator did not diff the contents, so no reason is given.

The wheel v3 / README bundle adds these observations (REL-3 and REL-4; informational): a second build from a fresh copy on the sandbox gave six identical hashes; `check-sdist-rebuild` is IDENTICAL on CPython 3.12.3 and on CPython 3.14.9 (each with setuptools 79.0.1; section 11.6 of RECORDED_HOST_RESULTS.md); and the gate-built bundles of the two overlay rows have a wheel, sdist, pyz and SKILL.md equal to the REL-3 files, while their `SHA256SUMS` and `PROVENANCE.json` differ, only in the `build` object (7 paths on CPython 3.12.3, 8 on CPython 3.14.9; section 11.4). The policy for the owner's own build: `SOURCE_DATE_EPOCH=1700000000` is a constant and the toolchain is setuptools==79.0.1, so that the owner's Mac build can reproduce the hashes. The owner's build must reproduce the four artifact hashes, wheel, sdist, pyz and SKILL.md (section 2.0). `SHA256SUMS` and `PROVENANCE.json` are expected to differ on his machine, because `PROVENANCE.json` records the `build` object (toolchain, builder platform, `build_python_meets_requires`, command, `source_date_epoch`, umask) and `SHA256SUMS` covers it. For the comparison, `provenance_stable_digest` is the sha256 of the UTF-8 bytes of `json.dumps(PROVENANCE minus the key "build", sort_keys=True, separators=(",", ":"), ensure_ascii=False)`; its value for the current bundle is 48440373d5ba0e307269533aad5d6a5501ea7acfd80f8d74e3c6b6ba11d286d9. This is evidence for three toolchains only; the owner's rebuild is not a toolchain-independent check.

Not claimed: cross-toolchain or cross-host equality (UNKNOWN: the wheel's compressed bytes depend on the zlib in use; the zipapp
and the sdist are stored and do not, but cross-toolchain equality of the sdist is not tested either); equality on CPython >=3.12; equality with a bundle built by someone else (no independent rebuild exists).
A sandbox-built bundle (built with `--ignore-requires-python` on CPython 3.11.18) has hashes that differ from any host-built
bundle; never present a sandbox hash as "the bundle". Its wheel is not the P1 host-handshake wheel (the P1 receipts record a
wheel whose sha256 begins 3d5b472a) and must never be called that. One manual comparison in the sandbox (not an automated test) found the same 44 member names
and 44 of 44 identical member contents; the whole-file hashes differ because the member timestamps of the P1 wheel are
build times and not the fixed epoch.

## 8. Private and unsigned

The bundle is private and unsigned. There is no signature, no key and no transparency-log entry; signing options (for example
cosign sign-blob, minisign or gpg --detach-sign) were only read about, not tried, and the decision (owner chat, 2026-12-05: no signing; the release is unsigned) is row B3 of
`RELEASE_BLOCKERS.md`. Without a signature, anyone who can replace the bundle directory can replace the files and the checksum
file together. Treat the bundle as a local build product; do not publish or upload it.

## 9. Not run and open items

- Build and verify on CPython >=3.12 were NOT RUN when this section was first written. Since then the host ran (receipts in RECORDED_HOST_RESULTS.md): `verify` with `--source-root` on CPython 3.12.3 and 3.14.9 (HOST-A, rc 0), the build of a bundle on the two overlay rows of the gate (P2-L-v5-cp3.12.3-overlay and P2-L-v5-cp3.14.9-overlay, PASS), and the installer zipapp inside the gate and, for CPython 3.12.3, once outside it inside the install-skill harness (H-cp3.12.3).
- NOT RUN: `twine check` of the wheel v3 / README bundle (twine is not available in the sandbox or on the host interpreters; the owner runs it on his Mac).
- NOT RUN: build and verify on macOS (for the wheel v2 the owner ran the staged Path B kit on 2026-12-05, owner-supplied and not reproduced by any agent: pip with the conda CPython 3.13.5 only, which included `shasum -a 256 -c SHA256SUMS` on the bundle, 5 files OK; a build and a verify of a bundle on macOS for the wheel v2 are NOT RUN; macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit)); `shasum -a 256 -c SHA256SUMS` on any other macOS host; the production entry of the installer (`install`, `status`, `repeat-install`) on the wheel v2 outside the gate on any interpreter (no `P2-L-v5-prod-entry` and no `P2-L-v6-prod-entry` receipt exists; the old wheel has one for CPython 3.14.9); `twine check` (twine was absent on the host: TWINE-PROBE in section 9.6 of RECORDED_HOST_RESULTS.md); any upload. The host receipts are in RECORDED_HOST_RESULTS.md. For macOS the only host receipt of a build and verify is the owner-supplied run 2
  (P2-M-v2-cp3.13.5-conda-plain; LG-BUNDLE built and verified a bundle there): TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none.
- NOT RUN: the wheel rebuilt from the sdist on a toolchain other than the three named in section 7; PyPI's acceptance of the archive (inferred from its documented rules, never exercised; nothing is uploaded).
- Open and owned elsewhere: final license and contribution policy (B2 is PARTIAL: the license file is present; no contribution policy (DCO or CLA) is defined yet),
  the builder identity and epoch policy for the real release (B4: the owner builds it himself on his Mac with the epoch 1700000000; STILL OPEN until his own build receipt exists),
  the independent rebuild (B9; STILL OPEN until his receipt exists), the publication channel and upload (B14; the owner pushes and uploads himself; STILL OPEN until his receipts exist),
  and a platform matrix with receipts (no platform is claimed). All are rows in
  `RELEASE_BLOCKERS.md`; none is done.
- Recorded by the owner: human product acceptance of P1 (B12) and of P2 (B13) was granted on 2026-11-28 and is shown as
  OWNER-ACCEPTED in `RELEASE_BLOCKERS.md`. Scope: phase accepted by the owner; not a support claim, not a release. It closes no
  open item above.
- Recorded by the owner on 2026-11-29 (rows B1 and B15 of `RELEASE_BLOCKERS.md`): B1, dependency and provenance review, is
  OWNER-ACCEPTED and closed as an evidence review with these limits (the limits are named in the row); that is an owner decision on an
  evidence review, not a pass, not a support claim and not a release. B15 records P3.1 as OWNER-ACCEPTED as evidence-complete-so-far.
  Scope: phase accepted by the owner; not a support claim, not a release. This text does not change the reason text of the release
  status, which the build script produces.
- Recorded by the owner on 2026-12-05 (owner chat; rows B3, B4, B9, B10, B11 and B14 of `RELEASE_BLOCKERS.md`): B3 signing is OWNER-ACCEPTED as no signing
  (the release is unsigned); B10 is OWNER-ACCEPTED as a risk acceptance without a non-author review (no independent review exists); B11 is OWNER-ACCEPTED as
  README.md being the only user-facing document (the developer and evidence documents under docs/ are not shipped). B4, B9 and B14 keep their status and stay
  open until the owner's own receipts exist; the version 0.1.0 is confirmed by the owner (the package version literal is not changed). OWNER-ACCEPTED is an
  owner decision, not a pass, not a support claim and not a release. Nothing is signed, built by the owner, pushed or uploaded. This text does not change the
  reason text of the release status, which the build script produces.
- The script is one outer-layer file (`scripts/release_bundle.py`, standard library only, not part of the wheel).

## 10. What the bundle proves and does not prove

It proves, as recorded and for the toolchains and hosts named:

- The six files exist with the hashes of section 2.0, `SHA256SUMS` lists the other five, and `PROVENANCE.json` agrees with the files: `verify` passed with and without `--source-root` on the BUILD card (CPython 3.11.18, sandbox), `sha256sum -c SHA256SUMS` passed (5 OK), and `verify` with `--source-root` passed on CPython 3.12.3 and 3.14.9 on the host (HOST-A).
- The wheel, the sdist and the zipapp came out byte-identical from two clean copies on one toolchain (BUILD), and the gate built the same wheel, sdist, zipapp and `SKILL.md` on two host overlay rows (HOST-A). The wheel rebuilt offline from the sdist is byte for byte the bundle wheel on the three toolchains of section 7.
- The wheel and the sdist carry the pinned MIT licence text (`licenses/LICENSE` in the wheel, `LICENSE` in the sdist), the metadata passes the stdlib validator of section 4, and the skill file packaged in the wheel equals the bundle's `SKILL.md`.
- The wheel installs and answers `--version` and `doctor --json` with pip and with uv on CPython 3.12.3 and 3.14.9 (Path B receipts `PB-L-v2-*`), and the installer's lifecycle gate passes on the two overlay rows (`P2-L-v5-*`). Each is a result for one OS, architecture, interpreter and toolchain row on one Linux host, and no more.

It does not prove:

- who built the bundle, that the source is the reviewed or committed source (`vcs_revision` is always null), or that it is the same on another host or toolchain; there is no independent rebuild;
- that the bundle is signed (it is not) or that anything is published (nothing is);
- that PyPI would accept it: the validator is not `twine check`, twine was NOT RUN, and the README rendering, the PyPI classifier registry, the server-side limits, the name rules and an upload were not exercised;
- that a host loads the skill: installation is not proof, and host skill loading is NOT RUN for the wheel v2;
- support on any platform: on macOS only one owner-supplied Path B row exists for the wheel v2 (pip, conda CPython 3.13.5; not reproduced by any agent) and Path A is NOT RUN there; the Linux rows are rows, not a platform claim;
- a legal opinion on the licence, or a dependency and provenance review beyond the owner's evidence review with named limits (B1 in `RELEASE_BLOCKERS.md`).

The release status stays `private-blocked`, `support_claim` is none and there is no support claim; section 8 says what is open.
