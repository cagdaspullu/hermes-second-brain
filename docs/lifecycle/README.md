# Lifecycle documents (P2)

Index of the install / update / rollback / uninstall documents of the Second Brain package. P2 is additive:
the 163 files of P1 are frozen and recorded in `P1_BASELINE.sha256`.

| Document | Owning card | Status |
| --- | --- | --- |
| `README.md` | P2.1 | exists |
| `PACKAGING_LIFECYCLE.md` | P2.1 | exists |
| `INSTALLER_CONTRACT.md` | P2.2 | exists |
| `RELEASE_ARTIFACT.md` | P2.4a | exists |
| `RELEASE_BLOCKERS.md` | P2.4a | exists |
| `LIFECYCLE_GATE.md` | P2.4b | exists |
| `HOST_EVIDENCE_RUNBOOK_P2.md` | P2.4b | exists |
| `INSTALL.md` | P2.4c | exists |
| `SUPPORT_MATRIX.md` | P2.4c | exists |
| `RECORDED_HOST_RESULTS.md` | P2.4c | exists |
| `WHEEL_V2_CONTRACT.md` | WV2 | exists |
| `HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md` | WV2 | exists |

Status values: `planned` = the file does not exist yet; `exists` = the file is in this directory. A test
(`tests/lifecycle/test_packaging_lifecycle_doc.py`) fails when a status disagrees with the directory.
INSTALLER_CONTRACT.md is created by P2.2 and extended by P2.3.

A host that lacks pip or setuptools gets an INCOMPLETE gate, never a FAIL ([LIFECYCLE_GATE.md](LIFECYCLE_GATE.md), "The build
toolchain"). How a host operator may supply the toolchain offline, in a temporary venv that is deleted with the run, is the
toolchain overlay of section 4a of [HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md).

## Install guide, tested matrix and recorded receipts (P2.4c)

- [INSTALL.md](INSTALL.md) is the user guide for the release bundle. Every command in it names its evidence (a gate check and the receipt that recorded it, a sandbox unit test, or "not exercised").
- [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md) holds the host receipts as received: five runs of the lifecycle gate (runs 1 to 4 on the old wheel, kept as labelled history; run 5 on the wheel v2) on one Linux x86_64 host (CPython 3.14.9 and 3.12.3, each with the plain toolchain and with a temporary
  overlay), RECEIPT M (macOS arm64: NOT RUN for CPython 3.12; two owner-supplied runs on CPython 3.13.5, run 1 with verdict FAIL and the later run 2 with verdict PASS, neither reproduced by any agent: TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none), the P1 host handshake (the only host-skill-loading evidence, not rerun), and labelled sandbox evidence.
- [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) is the tested matrix: one row per OS, architecture, interpreter and toolchain, with package installation and host skill loading kept in separate fields and `support_claim` "none" in every row.
  `tests/lifecycle/test_support_matrix.py` fails when a row says more than its receipt does.
- [RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md) follows the same receipts; the contribution policy of the license row and the rest of the macOS arm64 evidence stay open (B7 is PARTIAL: one macOS arm64 row passes). B1, dependency and provenance review, is OWNER-ACCEPTED as an owner decision on an evidence review with limits, not a pass; B3, signing, is OWNER-ACCEPTED as an owner decision of 2026-12-05 (no signing; the release is unsigned), not a pass; and B15 records the owner acceptance of P3.1 as evidence-complete-so-far.

Path B: installing the same wheel with pip, pipx or uv, outside the installer, is documented in section 15 of [INSTALL.md](INSTALL.md); its receipts are in section 9 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md) and its rows in section 9 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md). Path B has no manifest, no rollback target, no drift detection and no ownership rule; Path A is unchanged. The wheel v2 receipts (Path A run 5, Path B run 2) and the install-skill receipts of section 10 are recorded in the same two documents and checked by `tests/lifecycle/path_b_check.py`, `tests/lifecycle/support_matrix_check.py` and `tests/lifecycle/skill_receipts_check.py`; the receipts of the old wheel stay as history labelled `old wheel`. Installing a skill file proves installation only. None of this is published, signed or a support claim.

The six-file bundle of the wheel v2 (wheel, sdist, installer zipapp, `SKILL.md`, `SHA256SUMS`, `PROVENANCE.json`) is described in [RELEASE_ARTIFACT.md](RELEASE_ARTIFACT.md), with what it proves and does not prove; it is private-blocked and unsigned. `second-brain install-skill`, a command of the wheel v2, writes the one packaged skill file after Path A or after Path B; it is documented in section 16 of [INSTALL.md](INSTALL.md), with its four exit codes and the rule to use one path per skill directory. Host skill loading is NOT RUN for the wheel v2.

None of this is a support claim, a release or a claim of P1 human acceptance.

## The P1 freeze baseline

`P1_BASELINE.sha256` lists every P1 file in `sha256sum` format, paths as printed by `find .` from the worktree
root. Check it from the worktree root; it must print nothing and exit 0:

```
sha256sum --quiet -c docs/lifecycle/P1_BASELINE.sha256
```

New P2 files live only in `docs/lifecycle/`, `installer/`, `tests/lifecycle/` and new files under `scripts/`;
none of them is listed in the baseline. No P1 file may be edited, renamed or deleted by P2 work.
