# Compatibility matrix: what was tested, not what is claimed (P2.4c)

## 1. Status, scope and non-claims

Status: this is the compatibility matrix of the Second Brain package lifecycle (install, repeat install, upgrade, interrupted
upgrade recovery, rollback, uninstall, checksum verification). It lists what was tested and nothing else: every row is
copied from a recorded receipt in [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md), and a test
(`tests/lifecycle/test_support_matrix.py`) fails when a row says more than its receipt does. The release status of every
artifact is `private-blocked` ([RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md)).

Non-claims:

- This document makes no platform support claim.
- This is not a public release.
- This is not a claim of P1 human acceptance.
- The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.

pip, pipx and uv install paths (Path B) are not rows of the matrix of sections 3 and 4; their evidence is in section 9. The install-skill receipts of the wheel v3 and of the wheel v2 (Path A harness runs) are in section 10. The current wheel is the wheel v3 / README bundle (section 2); every receipt of an older wheel (the wheel v2 and the old wheel) is history and says so. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit).

## 2. How to read the matrix

**Rows.** One row per OS, architecture and CPython combination that was targeted or appears in a receipt, split by the build
toolchain of the run. `plain` means the interpreter as the host has it. `overlay` means the same interpreter with a temporary
build toolchain (setuptools 79.0.1, plus pip 24.0 on CPython 3.12.3) copied from a local container image into a throw-away
venv, so that the gate could build a bundle; the overlay is described in HOST_EVIDENCE_RUNBOOK_P2.md section 4a and in each
receipt. An overlay row is evidence for that interpreter and that overlay only.

**Lifecycle fields.** `package_install_lifecycle` has seven fields, each backed by one gate check of
[LIFECYCLE_GATE.md](LIFECYCLE_GATE.md): `install` = LG-FRESH, `repeat_install` = LG-IDEMPOTENT, `upgrade` = LG-UPGRADE,
`interrupted_upgrade_recovery` = LG-INTERRUPT, `rollback` = LG-ROLLBACK, `uninstall` = LG-UNINSTALL,
`checksum_verification` = LG-BUNDLE. Each field carries a status and the id of its receipt:

| Status | Meaning |
| --- | --- |
| `TESTED-PASS` | the receipt of the row's latest run records `pass` for that check AND the run verdict is PASS |
| `TESTED-FAIL` | the receipt records `fail` for that check |
| `NOT RUN` | the receipt records `not_run`, `skip` or `sandbox_relaxed`, or there is no receipt for the row; a check that passed inside a run whose verdict is not PASS is never shown as TESTED-PASS |

**Run verdict and history.** `run_verdict` is the verdict of the latest run of that row (PASS, FAIL or INCOMPLETE). The gate
was run six times on the Linux host (runs 1 to 4 on the old wheel, run 5 on the wheel v2, run 6 on the wheel v3); each row cites its latest run and lists the earlier runs under `history` with their
verdicts, so an earlier PASS can never stand in for a later FAIL and an earlier FAIL is not hidden.

**Host skill loading.** `host_skill_loading` is a separate field. Its only possible evidence is the P1 host handshake
(receipt B), recorded in section 6. Its status is `P1-B-PASS` for the rows that receipt covers and `NOT RUN` for every other
row. A P2 run never loaded a skill into a host. `P1-B-PASS` in a row of the wheel v3 (or of the wheel v2) is the P1 receipt as it was recorded and was not rerun on either wheel: the P1 handshake installed the P1 wheel, so it says nothing about the wheel v3, the wheel v2 or the skill file that they carry and `install-skill` writes.

**Wheel generation.** The wheel of the lifecycle runs 1 to 4 and of the two macOS runs is the "old wheel" (sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623 for the Linux runs; the macOS runs describe the wheel built on that Mac). It stays as history, labelled `old wheel`, and is never described as the current wheel. The wheel v2 is the bundle of 2026-11-29 (wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, sdist sha256 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36; receipts `P2-L-v5-*`): history as well, written old wheel (97b29bff6eb2..., bundle of 2026-11-29) in this document. The current wheel is the wheel v3 / README bundle (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896, sdist sha256 b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108; built by the sandbox CPython 3.11.18 toolchain with setuptools 79.0.1 and `SOURCE_DATE_EPOCH` 1700000000, the REL-3 bundle; private-blocked, not signed, not published). The unchanged pyz (e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b) and `SKILL.md` (2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d) are the same files in both bundles; its `SHA256SUMS` is c5cbbb77321a51e6329e50abc84b552fb0bf00f98f5578bc93783d967a4a3e46 and its `PROVENANCE.json` is 922ef9eb192042c6666ff2cff84ac20952135b452d6191e8807c609b2f959c45. Each row whose latest receipt is a gate run states its generation in `wheel_generation` (`wheel v3` for the receipts `P2-L-v6-*`, `wheel v2` for `P2-L-v5-*`, `old wheel` for every earlier one) and the checker rejects a row whose label differs from its latest receipt. The `bundle` block of a row carries the 12-character prefixes of the hashes the gate built itself (`wheel_sha256_12`, the optional `sdist_sha256_12`, `pyz_sha256_12`, `sums_sha256_12`); a plain row has none. For the wheel v3 the gate-built `SHA256SUMS` differs from the REL-3 one (and so does the gate-built `PROVENANCE.json`), only in the `build` object: section 11.4 of RECORDED_HOST_RESULTS.md. Because the older hashes are history, no row of the table of section 4 shows one as a current hash. The four Linux rows now cite the wheel v3 runs (run 6): the two overlay rows PASS, the two plain rows are INCOMPLETE for an environmental reason, and the earlier runs (the old wheel runs 1 to 4 and the wheel v2 run 5) stay under `history`. The macOS row `macos-arm64-cp3.13` describes the old wheel: it was not rerun on the wheel v2 or the wheel v3, so Path A (the installer) on macOS for the new wheel is NOT RUN. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit). The one macOS result for the wheel v2 is the owner-supplied Path B run of section 9 (run 3; not reproduced by any agent): installation evidence for pip on one interpreter, history, not a row of this matrix.

**Support claim.** The field `support_claim` is the string "none" in every row.

**What a row means.** A TESTED-PASS row is evidence for that single row and is not a support claim. The phase 3 exit gate
requires macOS and Linux evidence before any platform support is claimed. The macOS arm64 CPython 3.12 row is NOT RUN (P2-M-NOTRUN).
The macOS arm64 CPython 3.13 row records two owner-supplied runs. Run 1 has verdict FAIL (P2-M-v1-cp3.13.5-conda-plain; LG-UNIT failed, a test
defect fixed in the sandbox) and stays in the row's history; the later run 2 has verdict PASS (P2-M-v2-cp3.13.5-conda-plain). The result is
TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none.
It says that the installer's lifecycle checks passed in that run; it does not say that a Hermes host loads the skill (section 5), and the row's host skill loading stays NOT RUN.
That row is keyed by the interpreter of the runs it records (CPython 3.13.5, a conda build; its toolchain field says so), and its row id keeps the short form. A
lifecycle cell of a FAIL run reads NOT RUN by the rule above, although the checks that passed inside it are recorded `pass`: that was the case of run 1 (twelve of its thirteen checks `pass`, no TESTED-PASS cell).
Linux has receipts for CPython 3.12.3 and 3.14.9 only; CPython 3.13 and 3.15 do not exist on the host.

## 3. Machine-readable matrix

```json
{
  "schema_version": 1,
  "rows": [
    {
      "row_id": "linux-x86_64-cp3.12.3-plain",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "implementation": "CPython",
      "toolchain": "plain",
      "sqlite": "3.45.1",
      "fts5": true,
      "pip": null,
      "run_verdict": "INCOMPLETE",
      "latest_receipt": "P2-L-v6-cp3.12.3-plain",
      "history": [
        {
          "receipt": "P2-L-v1-cp3.12.3-plain",
          "verdict": "FAIL"
        },
        {
          "receipt": "P2-L-v2-cp3.12.3-plain",
          "verdict": "FAIL"
        },
        {
          "receipt": "P2-L-v3-cp3.12.3-plain",
          "verdict": "INCOMPLETE"
        },
        {
          "receipt": "P2-L-v4-cp3.12.3-plain",
          "verdict": "INCOMPLETE"
        },
        {
          "receipt": "P2-L-v5-cp3.12.3-plain",
          "verdict": "INCOMPLETE"
        }
      ],
      "package_install_lifecycle": {
        "install": {
          "status": "NOT RUN",
          "check": "LG-FRESH",
          "receipt": "P2-L-v6-cp3.12.3-plain"
        },
        "repeat_install": {
          "status": "NOT RUN",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-L-v6-cp3.12.3-plain"
        },
        "upgrade": {
          "status": "NOT RUN",
          "check": "LG-UPGRADE",
          "receipt": "P2-L-v6-cp3.12.3-plain"
        },
        "interrupted_upgrade_recovery": {
          "status": "NOT RUN",
          "check": "LG-INTERRUPT",
          "receipt": "P2-L-v6-cp3.12.3-plain"
        },
        "rollback": {
          "status": "NOT RUN",
          "check": "LG-ROLLBACK",
          "receipt": "P2-L-v6-cp3.12.3-plain"
        },
        "uninstall": {
          "status": "NOT RUN",
          "check": "LG-UNINSTALL",
          "receipt": "P2-L-v6-cp3.12.3-plain"
        },
        "checksum_verification": {
          "status": "NOT RUN",
          "check": "LG-BUNDLE",
          "receipt": "P2-L-v6-cp3.12.3-plain"
        }
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "evidence": [],
        "scope": "no P1 receipt B for this row"
      },
      "bundle": {
        "wheel_sha256_12": null,
        "sdist_sha256_12": null,
        "pyz_sha256_12": null,
        "sums_sha256_12": null
      },
      "support_claim": "none",
      "evidence": [
        "P2-L-v6-cp3.12.3-plain",
        "P2-L-v5-cp3.12.3-plain",
        "P2-L-v4-cp3.12.3-plain",
        "P2-L-v1-cp3.12.3-plain",
        "P2-L-v2-cp3.12.3-plain",
        "P2-L-v3-cp3.12.3-plain"
      ],
      "not_run_reason": "package lifecycle: the latest run (P2-L-v6-cp3.12.3-plain, wheel v3 / README bundle) is INCOMPLETE; LG-BUNDLE and the eight installer checks are not_run for an environmental reason (pip and setuptools >=77 are not available on the plain CPython 3.12.3)",
      "date_utc": "2026-12-05",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "linux-x86_64-cp3.12.3-overlay",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "implementation": "CPython",
      "toolchain": "overlay",
      "sqlite": "3.45.1",
      "fts5": true,
      "pip": "24.0",
      "run_verdict": "PASS",
      "latest_receipt": "P2-L-v6-cp3.12.3-overlay",
      "history": [
        {
          "receipt": "P2-L-v2-cp3.12.3-overlay",
          "verdict": "FAIL"
        },
        {
          "receipt": "P2-L-v3-cp3.12.3-overlay",
          "verdict": "PASS"
        },
        {
          "receipt": "P2-L-v4-cp3.12.3-overlay",
          "verdict": "PASS"
        },
        {
          "receipt": "P2-L-v5-cp3.12.3-overlay",
          "verdict": "PASS"
        }
      ],
      "package_install_lifecycle": {
        "install": {
          "status": "TESTED-PASS",
          "check": "LG-FRESH",
          "receipt": "P2-L-v6-cp3.12.3-overlay"
        },
        "repeat_install": {
          "status": "TESTED-PASS",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-L-v6-cp3.12.3-overlay"
        },
        "upgrade": {
          "status": "TESTED-PASS",
          "check": "LG-UPGRADE",
          "receipt": "P2-L-v6-cp3.12.3-overlay"
        },
        "interrupted_upgrade_recovery": {
          "status": "TESTED-PASS",
          "check": "LG-INTERRUPT",
          "receipt": "P2-L-v6-cp3.12.3-overlay"
        },
        "rollback": {
          "status": "TESTED-PASS",
          "check": "LG-ROLLBACK",
          "receipt": "P2-L-v6-cp3.12.3-overlay"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "check": "LG-UNINSTALL",
          "receipt": "P2-L-v6-cp3.12.3-overlay"
        },
        "checksum_verification": {
          "status": "TESTED-PASS",
          "check": "LG-BUNDLE",
          "receipt": "P2-L-v6-cp3.12.3-overlay"
        }
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "evidence": [],
        "scope": "no P1 receipt B for this row"
      },
      "bundle": {
        "wheel_sha256_12": "0bc29dcb23e4",
        "sdist_sha256_12": "b34b032de6a3",
        "pyz_sha256_12": "e45041fe14a7",
        "sums_sha256_12": "c55c9621fd6e"
      },
      "support_claim": "none",
      "evidence": [
        "P2-L-v6-cp3.12.3-overlay",
        "P2-L-v5-cp3.12.3-overlay",
        "P2-L-v4-cp3.12.3-overlay",
        "P2-L-v2-cp3.12.3-overlay",
        "P2-L-v3-cp3.12.3-overlay"
      ],
      "not_run_reason": "host skill loading: no P1 receipt B exists for this interpreter on this OS; P2 did not rerun the handshake",
      "date_utc": "2026-12-05",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "linux-x86_64-cp3.14.9-plain",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "implementation": "CPython",
      "toolchain": "plain",
      "sqlite": "3.53.1",
      "fts5": true,
      "pip": "26.2.2",
      "run_verdict": "INCOMPLETE",
      "latest_receipt": "P2-L-v6-cp3.14.9-plain",
      "history": [
        {
          "receipt": "P2-L-v1-cp3.14.9-plain",
          "verdict": "FAIL"
        },
        {
          "receipt": "P2-L-v2-cp3.14.9-plain",
          "verdict": "INCOMPLETE"
        },
        {
          "receipt": "P2-L-v3-cp3.14.9-plain",
          "verdict": "INCOMPLETE"
        },
        {
          "receipt": "P2-L-v4-cp3.14.9-plain",
          "verdict": "INCOMPLETE"
        },
        {
          "receipt": "P2-L-v5-cp3.14.9-plain",
          "verdict": "INCOMPLETE"
        }
      ],
      "package_install_lifecycle": {
        "install": {
          "status": "NOT RUN",
          "check": "LG-FRESH",
          "receipt": "P2-L-v6-cp3.14.9-plain"
        },
        "repeat_install": {
          "status": "NOT RUN",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-L-v6-cp3.14.9-plain"
        },
        "upgrade": {
          "status": "NOT RUN",
          "check": "LG-UPGRADE",
          "receipt": "P2-L-v6-cp3.14.9-plain"
        },
        "interrupted_upgrade_recovery": {
          "status": "NOT RUN",
          "check": "LG-INTERRUPT",
          "receipt": "P2-L-v6-cp3.14.9-plain"
        },
        "rollback": {
          "status": "NOT RUN",
          "check": "LG-ROLLBACK",
          "receipt": "P2-L-v6-cp3.14.9-plain"
        },
        "uninstall": {
          "status": "NOT RUN",
          "check": "LG-UNINSTALL",
          "receipt": "P2-L-v6-cp3.14.9-plain"
        },
        "checksum_verification": {
          "status": "NOT RUN",
          "check": "LG-BUNDLE",
          "receipt": "P2-L-v6-cp3.14.9-plain"
        }
      },
      "host_skill_loading": {
        "status": "P1-B-PASS",
        "evidence": [
          "P1-B-linux-x86_64-cp3.14.9-20261124"
        ],
        "scope": "Linux x86_64 CPython 3.14.9 as recorded by P1 receipt B (B1-B11 PASS, B12 NOT RUN); the P1 wheel installed by pip, not the P2 installer; not rerun in P2"
      },
      "bundle": {
        "wheel_sha256_12": null,
        "sdist_sha256_12": null,
        "pyz_sha256_12": null,
        "sums_sha256_12": null
      },
      "support_claim": "none",
      "evidence": [
        "P2-L-v6-cp3.14.9-plain",
        "P2-L-v5-cp3.14.9-plain",
        "P2-L-v4-cp3.14.9-plain",
        "P2-L-v1-cp3.14.9-plain",
        "P2-L-v2-cp3.14.9-plain",
        "P2-L-v3-cp3.14.9-plain",
        "P1-B-linux-x86_64-cp3.14.9-20261124"
      ],
      "not_run_reason": "package lifecycle: the latest run (P2-L-v6-cp3.14.9-plain, wheel v3 / README bundle) is INCOMPLETE; LG-BUNDLE and the eight installer checks are not_run for an environmental reason (setuptools is missing on the plain CPython 3.14.9)",
      "date_utc": "2026-12-05",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "linux-x86_64-cp3.14.9-overlay",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "implementation": "CPython",
      "toolchain": "overlay",
      "sqlite": "3.53.1",
      "fts5": true,
      "pip": "26.2.2",
      "run_verdict": "PASS",
      "latest_receipt": "P2-L-v6-cp3.14.9-overlay",
      "history": [
        {
          "receipt": "P2-L-v2-cp3.14.9-overlay",
          "verdict": "PASS"
        },
        {
          "receipt": "P2-L-v3-cp3.14.9-overlay",
          "verdict": "FAIL"
        },
        {
          "receipt": "P2-L-v4-cp3.14.9-overlay",
          "verdict": "PASS"
        },
        {
          "receipt": "P2-L-v5-cp3.14.9-overlay",
          "verdict": "PASS"
        }
      ],
      "package_install_lifecycle": {
        "install": {
          "status": "TESTED-PASS",
          "check": "LG-FRESH",
          "receipt": "P2-L-v6-cp3.14.9-overlay"
        },
        "repeat_install": {
          "status": "TESTED-PASS",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-L-v6-cp3.14.9-overlay"
        },
        "upgrade": {
          "status": "TESTED-PASS",
          "check": "LG-UPGRADE",
          "receipt": "P2-L-v6-cp3.14.9-overlay"
        },
        "interrupted_upgrade_recovery": {
          "status": "TESTED-PASS",
          "check": "LG-INTERRUPT",
          "receipt": "P2-L-v6-cp3.14.9-overlay"
        },
        "rollback": {
          "status": "TESTED-PASS",
          "check": "LG-ROLLBACK",
          "receipt": "P2-L-v6-cp3.14.9-overlay"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "check": "LG-UNINSTALL",
          "receipt": "P2-L-v6-cp3.14.9-overlay"
        },
        "checksum_verification": {
          "status": "TESTED-PASS",
          "check": "LG-BUNDLE",
          "receipt": "P2-L-v6-cp3.14.9-overlay"
        }
      },
      "host_skill_loading": {
        "status": "P1-B-PASS",
        "evidence": [
          "P1-B-linux-x86_64-cp3.14.9-20261124"
        ],
        "scope": "Linux x86_64 CPython 3.14.9 as recorded by P1 receipt B (B1-B11 PASS, B12 NOT RUN); the P1 wheel installed by pip, not the P2 installer; not rerun in P2"
      },
      "bundle": {
        "wheel_sha256_12": "0bc29dcb23e4",
        "sdist_sha256_12": "b34b032de6a3",
        "pyz_sha256_12": "e45041fe14a7",
        "sums_sha256_12": "75fe33f914ae"
      },
      "support_claim": "none",
      "evidence": [
        "P2-L-v6-cp3.14.9-overlay",
        "P2-L-v5-cp3.14.9-overlay",
        "P2-L-v4-cp3.14.9-overlay",
        "P2-L-v2-cp3.14.9-overlay",
        "P2-L-v3-cp3.14.9-overlay",
        "P2-L-v4-prod-entry-cp3.14.9-overlay",
        "P1-B-linux-x86_64-cp3.14.9-20261124"
      ],
      "not_run_reason": null,
      "date_utc": "2026-12-05",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "linux-x86_64-cp3.13",
      "os": "Linux",
      "os_version": null,
      "arch": "x86_64",
      "cpython": "3.13",
      "implementation": "CPython",
      "toolchain": null,
      "sqlite": null,
      "fts5": null,
      "pip": null,
      "run_verdict": "NOT RUN",
      "latest_receipt": "P2-L-v4-absent-cp3.13",
      "history": [],
      "package_install_lifecycle": {
        "install": {
          "status": "NOT RUN",
          "check": "LG-FRESH",
          "receipt": "P2-L-v4-absent-cp3.13"
        },
        "repeat_install": {
          "status": "NOT RUN",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-L-v4-absent-cp3.13"
        },
        "upgrade": {
          "status": "NOT RUN",
          "check": "LG-UPGRADE",
          "receipt": "P2-L-v4-absent-cp3.13"
        },
        "interrupted_upgrade_recovery": {
          "status": "NOT RUN",
          "check": "LG-INTERRUPT",
          "receipt": "P2-L-v4-absent-cp3.13"
        },
        "rollback": {
          "status": "NOT RUN",
          "check": "LG-ROLLBACK",
          "receipt": "P2-L-v4-absent-cp3.13"
        },
        "uninstall": {
          "status": "NOT RUN",
          "check": "LG-UNINSTALL",
          "receipt": "P2-L-v4-absent-cp3.13"
        },
        "checksum_verification": {
          "status": "NOT RUN",
          "check": "LG-BUNDLE",
          "receipt": "P2-L-v4-absent-cp3.13"
        }
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "evidence": [],
        "scope": "no P1 receipt B for this row"
      },
      "bundle": {
        "wheel_sha256_12": null,
        "pyz_sha256_12": null,
        "sums_sha256_12": null
      },
      "support_claim": "none",
      "evidence": [
        "P2-L-v4-absent-cp3.13"
      ],
      "not_run_reason": "python3.13 does not exist on the host (RECEIPT L v4: \"python3.13/3.15 absent\"); no interpreter was installed",
      "date_utc": "2026-11-26",
      "recorded_by": "sbimplementer (P2.4c), copied from the receipts of t_2fd1e956 and t_aece4ee0"
    },
    {
      "row_id": "linux-x86_64-cp3.15",
      "os": "Linux",
      "os_version": null,
      "arch": "x86_64",
      "cpython": "3.15",
      "implementation": "CPython",
      "toolchain": null,
      "sqlite": null,
      "fts5": null,
      "pip": null,
      "run_verdict": "NOT RUN",
      "latest_receipt": "P2-L-v4-absent-cp3.15",
      "history": [],
      "package_install_lifecycle": {
        "install": {
          "status": "NOT RUN",
          "check": "LG-FRESH",
          "receipt": "P2-L-v4-absent-cp3.15"
        },
        "repeat_install": {
          "status": "NOT RUN",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-L-v4-absent-cp3.15"
        },
        "upgrade": {
          "status": "NOT RUN",
          "check": "LG-UPGRADE",
          "receipt": "P2-L-v4-absent-cp3.15"
        },
        "interrupted_upgrade_recovery": {
          "status": "NOT RUN",
          "check": "LG-INTERRUPT",
          "receipt": "P2-L-v4-absent-cp3.15"
        },
        "rollback": {
          "status": "NOT RUN",
          "check": "LG-ROLLBACK",
          "receipt": "P2-L-v4-absent-cp3.15"
        },
        "uninstall": {
          "status": "NOT RUN",
          "check": "LG-UNINSTALL",
          "receipt": "P2-L-v4-absent-cp3.15"
        },
        "checksum_verification": {
          "status": "NOT RUN",
          "check": "LG-BUNDLE",
          "receipt": "P2-L-v4-absent-cp3.15"
        }
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "evidence": [],
        "scope": "no P1 receipt B for this row"
      },
      "bundle": {
        "wheel_sha256_12": null,
        "pyz_sha256_12": null,
        "sums_sha256_12": null
      },
      "support_claim": "none",
      "evidence": [
        "P2-L-v4-absent-cp3.15"
      ],
      "not_run_reason": "python3.15 does not exist on the host (RECEIPT L v4: \"python3.13/3.15 absent\"); no interpreter was installed",
      "date_utc": "2026-11-26",
      "recorded_by": "sbimplementer (P2.4c), copied from the receipts of t_2fd1e956 and t_aece4ee0"
    },
    {
      "row_id": "macos-arm64-cp3.12",
      "os": "macOS",
      "os_version": null,
      "arch": "arm64",
      "cpython": "3.12",
      "implementation": "CPython",
      "toolchain": null,
      "sqlite": null,
      "fts5": null,
      "pip": null,
      "run_verdict": "NOT RUN",
      "latest_receipt": "P2-M-NOTRUN",
      "history": [],
      "package_install_lifecycle": {
        "install": {
          "status": "NOT RUN",
          "check": "LG-FRESH",
          "receipt": "P2-M-NOTRUN"
        },
        "repeat_install": {
          "status": "NOT RUN",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-M-NOTRUN"
        },
        "upgrade": {
          "status": "NOT RUN",
          "check": "LG-UPGRADE",
          "receipt": "P2-M-NOTRUN"
        },
        "interrupted_upgrade_recovery": {
          "status": "NOT RUN",
          "check": "LG-INTERRUPT",
          "receipt": "P2-M-NOTRUN"
        },
        "rollback": {
          "status": "NOT RUN",
          "check": "LG-ROLLBACK",
          "receipt": "P2-M-NOTRUN"
        },
        "uninstall": {
          "status": "NOT RUN",
          "check": "LG-UNINSTALL",
          "receipt": "P2-M-NOTRUN"
        },
        "checksum_verification": {
          "status": "NOT RUN",
          "check": "LG-BUNDLE",
          "receipt": "P2-M-NOTRUN"
        }
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "evidence": [],
        "scope": "no P1 receipt B for this row"
      },
      "bundle": {
        "wheel_sha256_12": null,
        "pyz_sha256_12": null,
        "sums_sha256_12": null
      },
      "support_claim": "none",
      "evidence": [
        "P2-M-NOTRUN"
      ],
      "not_run_reason": "no macOS arm64 execution target is configured for the trusted orchestrator; the terminal backend is local Linux x86_64; no emulation, no P1 macOS result reused, no Linux result used as macOS evidence",
      "date_utc": "2026-11-26",
      "recorded_by": "sbimplementer (P2.4c), copied from the receipts of t_2fd1e956 and t_aece4ee0"
    },
    {
      "row_id": "macos-arm64-cp3.13",
      "os": "macOS",
      "os_version": "Darwin 25.5.0 (macOS 26.5)",
      "arch": "arm64",
      "cpython": "3.13.5",
      "implementation": "CPython",
      "toolchain": "plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1",
      "sqlite": "3.50.2",
      "fts5": true,
      "pip": "25.1",
      "run_verdict": "PASS",
      "latest_receipt": "P2-M-v2-cp3.13.5-conda-plain",
      "history": [
        {
          "receipt": "P2-M-v1-cp3.13.5-conda-plain",
          "verdict": "FAIL"
        }
      ],
      "package_install_lifecycle": {
        "install": {
          "status": "TESTED-PASS",
          "check": "LG-FRESH",
          "receipt": "P2-M-v2-cp3.13.5-conda-plain"
        },
        "repeat_install": {
          "status": "TESTED-PASS",
          "check": "LG-IDEMPOTENT",
          "receipt": "P2-M-v2-cp3.13.5-conda-plain"
        },
        "upgrade": {
          "status": "TESTED-PASS",
          "check": "LG-UPGRADE",
          "receipt": "P2-M-v2-cp3.13.5-conda-plain"
        },
        "interrupted_upgrade_recovery": {
          "status": "TESTED-PASS",
          "check": "LG-INTERRUPT",
          "receipt": "P2-M-v2-cp3.13.5-conda-plain"
        },
        "rollback": {
          "status": "TESTED-PASS",
          "check": "LG-ROLLBACK",
          "receipt": "P2-M-v2-cp3.13.5-conda-plain"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "check": "LG-UNINSTALL",
          "receipt": "P2-M-v2-cp3.13.5-conda-plain"
        },
        "checksum_verification": {
          "status": "TESTED-PASS",
          "check": "LG-BUNDLE",
          "receipt": "P2-M-v2-cp3.13.5-conda-plain"
        }
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "evidence": [],
        "scope": "no P1 receipt B for this row"
      },
      "bundle": {
        "wheel_sha256_12": "aad660ef15c6",
        "pyz_sha256_12": "e45041fe14a7",
        "sums_sha256_12": "7f03cc3d0697"
      },
      "support_claim": "none",
      "evidence": [
        "P2-M-v2-cp3.13.5-conda-plain",
        "P2-M-v1-cp3.13.5-conda-plain"
      ],
      "not_run_reason": "TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none. Still NOT RUN for this row: host skill loading (no P1 receipt B for this row; installation and skill loading are separate facts); python.org and Homebrew CPython 3.12, 3.13 and 3.14 (none appears in the received files; whether the script searched for them is UNKNOWN); `shasum -a 256 -c SHA256SUMS` (the received files show no run of it); the 5 real read-only-mount tests (skipped on that Mac); power loss (process death only). Run 1 (verdict FAIL, LG-UNIT only, a test defect fixed in the sandbox) stays recorded as history.",
      "date_utc": "2026-11-28",
      "recorded_by": "sbimplementer (P2 MAC RUN 2 B, t_14ca00e3), copied from the owner-supplied macOS run 2 as read by default on t_3e40ad12 (comment 532)",
      "wheel_generation": "old wheel"
    }
  ]
}
```

## 4. Human-readable table

The table is the rendering of the block above (`render_table` in `tests/lifecycle/support_matrix_check.py`); a test fails
when the two differ. `P1-B-PASS` in the host skill loading column refers to the P1 receipt of section 6, not to a P2 run.

<!-- matrix-table:begin -->
| Row | OS / arch | CPython | Toolchain | Run verdict | Install | Repeat install | Upgrade | Interrupted upgrade recovery | Rollback | Uninstall | Checksum verification | Host skill loading | Support claim | Wheel generation | Latest receipt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `linux-x86_64-cp3.12.3-plain` | Linux x86_64 | 3.12.3 | plain | INCOMPLETE | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | none | wheel v3 | `P2-L-v6-cp3.12.3-plain` |
| `linux-x86_64-cp3.12.3-overlay` | Linux x86_64 | 3.12.3 | overlay | PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | none | wheel v3 | `P2-L-v6-cp3.12.3-overlay` |
| `linux-x86_64-cp3.14.9-plain` | Linux x86_64 | 3.14.9 | plain | INCOMPLETE | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | P1-B-PASS | none | wheel v3 | `P2-L-v6-cp3.14.9-plain` |
| `linux-x86_64-cp3.14.9-overlay` | Linux x86_64 | 3.14.9 | overlay | PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | P1-B-PASS | none | wheel v3 | `P2-L-v6-cp3.14.9-overlay` |
| `linux-x86_64-cp3.13` | Linux x86_64 | 3.13 | - | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | none | - | `P2-L-v4-absent-cp3.13` |
| `linux-x86_64-cp3.15` | Linux x86_64 | 3.15 | - | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | none | - | `P2-L-v4-absent-cp3.15` |
| `macos-arm64-cp3.12` | macOS arm64 | 3.12 | - | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | none | - | `P2-M-NOTRUN` |
| `macos-arm64-cp3.13` | macOS arm64 | 3.13.5 | plain; conda CPython 3.13.5, pip 25.1, setuptools 78.1.1 | PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | none | old wheel | `P2-M-v2-cp3.13.5-conda-plain` |
<!-- matrix-table:end -->

## 5. Package installation, host skill loading and the model are separate

Package installation, host skill loading and a model following the skill are three separate facts with separate evidence.

1. **Package installation** is what the lifecycle gate checks: the installer put the files named in its manifest on disk with
   the recorded hashes, and the new venv answered `--version` and `doctor --json` before the switch. The `package_install_lifecycle`
   fields describe this layer only.
2. **Host skill loading** is whether a Hermes host discovered, loaded and called the skill. The installer can copy `SKILL.md`
   into an explicit directory, but it never runs Hermes and never looks at a Hermes home. A successful skill copy carries the
   warning `skill_installed_not_proof_of_host_loading`, and the gate result says "installation only - host skill loading is
   NOT proven". The only evidence for this layer is the P1 host handshake of section 6.
3. **A model following the skill** (using the search result faithfully, quoting it exactly, citing it) is a behaviour of a
   model on a given day. Neither the lifecycle gate nor the P1 handshake proves it in general; the handshake observed one
   synthetic question answered correctly, with the quote equal to the returned excerpt (B4, with the caveat recorded in section 6).

An installed package does not imply a loaded skill, and a loaded skill does not imply a correct answer.

## 6. Host skill loading: what P1 receipt B proved

The receipt is `P1-B-linux-x86_64-cp3.14.9-20261124` in RECORDED_HOST_RESULTS.md: HOST-B v3, card t_0ac40bd5 (comment 429),
validated on card t_aa5df243 (comment 430) and recorded in the P1 exit handoff on card t_b81caf48 (comments 437 and 458). It is P1
evidence. P2 did not rerun it, and nothing in P2 loaded a skill into a host.

What was recorded, as received: criteria B1-B11 PASS and B12 NOT RUN (no error document was returned, so the error branch was
not exercised). One fresh disposable handshake on 2026-11-24, 04:01:58Z to 04:03:55Z, on Linux x86_64 with Hermes
v0.22.5+2.g5c58c55.dirty (2026.9.24), CPython 3.14.9 and SQLite 3.53.1, in a separate disposable Hermes home with a synthetic
fixture. Level 1 (installed): only `SKILL.md`, sha256 2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d.
Level 2 (loaded): a stream-json `tool_use` event named `skill_view` for `second-brain`, no preloading. Level 3 (called): a
`terminal` tool call of `second-brain search --json`, its result, every citation resolved `ok`, the answer named
`sqlite-fts5`. B4 (quote equals excerpt) passed with the caveat that the 2-space code-block indent of the answer was removed.

What it does not show, stated plainly:

- The handshake installed the P1 wheel (sha256 3d5b472a1a223bb940fbaa35e2a716fc7f73c3f7a4ac1c9a92919f11003dc359) with pip into a
  venv on the Hermes-bundled CPython 3.14.9 and called it by absolute path. It did not use the P2 bundle wheel and it was
  not the P2 installer; the installer's skill copy is installation only.
- The `SKILL.md` bytes of the handshake have the same sha256 as the `SKILL.md` in the P2 bundles recorded in the L receipts. That
  equality is the only link between the two layers.
- The Hermes-bundled CPython 3.14.9 is not shown to be the same build as the uv-managed 3.14.9 of the L receipts. The receipt covers
  Linux x86_64 and CPython 3.14.9 as a version number; the rows that name it are `linux-x86_64-cp3.14.9-plain` and
  `linux-x86_64-cp3.14.9-overlay`. No other row has host skill loading evidence.
- The evidence is operator-attested: the same operator ran and validated it; sbarchitect recomputed only the `SKILL.md` hash.
- It is not a statement about any later Hermes version, about macOS, or about a model other than the one that ran.

## 7. What a TESTED-PASS covers and what it does not

A TESTED-PASS of a row of the wheel v3 (`P2-L-v6-cp3.12.3-overlay` and `P2-L-v6-cp3.14.9-overlay`, run 6, verdict PASS, all 13 checks `pass`) covers the wheel v3 / README bundle as the gate built it itself on that interpreter with the overlay toolchain (its wheel, sdist, zipapp and `SKILL.md` hashes equalled the REL-3 bundle's; wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896; its `SHA256SUMS` and `PROVENANCE.json` differ, only by the `build` object), the eight installer checks of the gate on it, the unit tests of the tree in that run (5495 tests, 0 failures, 0 errors) and the 163 P1 files unchanged. It is a result for that row and not a support claim. It does not cover the `install-skill` command: that has its own receipts (section 10: H-v3-cp3.12.3 and H-v3-cp3.14.9, installation only), and it does not cover host skill loading. It does not cover the production entry of the installer outside the gate either: no `P2-L-v6-prod-entry` receipt exists, and the installer zipapp ran outside the gate only inside the install-skill harness (H-v3-cp3.12.3 and H-v3-cp3.14.9). The rows of the wheel v2 (run 5) were the same kind of result for that wheel and are history. The rows of the old wheel were the same kind of result for the old wheel and are history.

A TESTED-PASS covers: one OS, architecture, interpreter and toolchain row; the tree as it was in that run; a synthetic fixture in
a temporary tree; installer commands that LIFECYCLE_GATE.md specifies to run through the production installer entry on CPython 3.12 or newer
(the receipt text does not restate which entry each check used; the hard kill of LG-INTERRUPT always uses the test-only runner); checksum
verification with `sha256sum -c SHA256SUMS`.

It does not cover:

- **Power loss.** The interrupted-upgrade evidence is process death only (`os._exit(137)` and in-process aborts).
- **macOS and every other interpreter or OS.** macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit). Both owner-supplied macOS lifecycle-gate runs are for the old wheel: the wheel v2 was not run through the installer on macOS (Path A: NOT RUN). The one macOS result for the wheel v2 is the owner-supplied Path B run of section 9 (pip only; not reproduced by any agent; installation evidence). `shasum -a 256 -c SHA256SUMS` was exercised once, in that Path B run (5 files OK); no gate run shows it. The later owner-supplied macOS run (run 2, P2-M-v2-cp3.13.5-conda-plain, verdict PASS; run 1, P2-M-v1-cp3.13.5-conda-plain, has verdict FAIL and is kept as history)
  is TESTED-PASS for exactly one row: macOS 26.5 arm64 with the conda build of CPython 3.13.5 (owner-supplied run 2; not reproduced by any agent); support_claim none. Every other macOS row and cell is NOT RUN. What this does NOT prove:
  1. One conda interpreter on one macOS version: no python.org or Homebrew CPython, no CPython 3.12 or 3.14, and no other macOS release was run.
  2. Power loss. The interrupted-upgrade evidence is process death only (`os._exit(137)`).
  3. The 5 real read-only-mount tests were skipped on that Mac. The two other macOS skip groups, no `/proc/self/fd` (the descriptor-leak count) and non-UTF-8 and NFC-colliding file names (two tests each), mean the macOS-filesystem branch of those behaviours is untested.
  4. Host skill loading. It stays NOT RUN for macOS: installation and skill loading are separate facts (section 5).
  5. Signing, provenance review, license and public release: still blocked (B1-B14 in RELEASE_BLOCKERS.md). This is not a support claim, and not P1 or P2 acceptance. Since 2026-11-29 B1 reads OWNER-ACCEPTED in RELEASE_BLOCKERS.md as an owner decision on an evidence review with limits; that is not a pass. Since 2026-12-05 B3, B10 and B11 read OWNER-ACCEPTED in RELEASE_BLOCKERS.md as owner decisions of the owner chat; that is not a pass, not a support claim and not a release.
- **The plain rows.** On the plain rows the gate could not build a bundle (the host lacks a build toolchain), so the bundle and the
  eight installer checks are `not_run` there; installing a pre-built bundle on those interpreters was not tested. On
  CPython 3.12.3 plain there is no pip at all, which the installer refuses (`pip_missing`).
- **A real read-only mount** (five tests skipped, as listed for the overlay rows), the production entry repeated outside the gate on the wheel v3 or the wheel v2 (see the second paragraph above; the harness runs H-v3-cp3.12.3 and H-cp3.12.3 are not that),
  NFS locking, the behaviour of the system-wide pip configuration, and an upgrade between two real releases (the gate upgrades to
  a forged 0.1.1 wheel).
- **License** (row B2, PARTIAL: no contribution policy is defined yet) is an open blocker in RELEASE_BLOCKERS.md; **signing** (B3) is OWNER-ACCEPTED as an owner decision of 2026-12-05 (no signing; the release is unsigned), not a pass, not a support claim and not a release; the **provenance and dependency review** (B1) is recorded there as OWNER-ACCEPTED on 2026-11-29, an owner decision on an evidence review with limits, not a pass, not a support claim and not a release.
- **Host skill loading and model behaviour** (sections 5 and 6).

## 8. NOT RUN

Everything in the table with the status NOT RUN has no receipt that ran it, or comes from a run whose verdict is not PASS. In particular: macOS arm64 on CPython 3.12
(P2-M-NOTRUN); the macOS arm64 CPython 3.13 row for everything its run 2 did not cover: host skill loading, python.org and Homebrew CPython 3.12, 3.13 and 3.14, `shasum -a 256 -c SHA256SUMS`, the 5 real read-only-mount tests and power loss (its seven lifecycle cells are TESTED-PASS from run 2, P2-M-v2-cp3.13.5-conda-plain; run 1, verdict FAIL, is history); Linux on CPython 3.13 and 3.15 (P2-L-v4-absent-cp3.13, P2-L-v4-absent-cp3.15); the bundle and installer checks on the
two plain rows (P2-L-v6-cp3.12.3-plain, P2-L-v6-cp3.14.9-plain, both INCOMPLETE on the wheel v3 run; the same two rows were INCOMPLETE on the wheel v2 run 5, P2-L-v5-cp3.12.3-plain and P2-L-v5-cp3.14.9-plain, and on the old wheel run 4, P2-L-v4-cp3.12.3-plain and P2-L-v4-cp3.14.9-plain); host skill loading on every row the P1 receipt does not cover.
The complete list, with its sources, is section 8 of RECORDED_HOST_RESULTS.md.

Refreshed for the wheel v3 / README bundle (each item has no receipt that ran it):

- **macOS with the wheel v3 and with the wheel v2, Path A (the installer and the lifecycle gate)**: NOT RUN. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit). The macOS row describes the old wheel. The owner ran the staged Path B kit for the wheel v2 on 2026-12-05 (owner-supplied, not reproduced by any agent; `PB-M-v2-pip-cp3.13.5`, section 9): that result is pip on one conda interpreter only, and uv and pipx on macOS, macOS CPython 3.12 and 3.14, python.org and Homebrew builds and upgrade and rollback on macOS are NOT RUN.
- **macOS pipx and macOS uv**: NOT RUN (PB-M-v2-pipx-notrun, PB-M-v2-uv-notrun); nothing is inferred from pip, from Linux or from another tool. **twine**: NOT RUN (absent on the host); the stdlib validator of `release_bundle.py verify` is not `twine check`.
- **Power loss** (process death only), **a real read-only mount** (the install-skill scenario S09 uses a directory whose permission bits forbid writing, which is not a mounted read-only file system), **NFS locking** and **a second real release**.
- **Host skill loading** on the wheel v3 and the wheel v2: the P1 receipt was not rerun on them (section 2), and the install-skill receipts prove installation only.
- **twine check** (twine is not available in the sandbox or on the host interpreters; the owner runs it on his Mac), **the production entry on the wheel v3** (no `P2-L-v6-prod-entry` receipt; none on the wheel v2 either), **uv and pipx hash-pinned install** and **the manual skill copy** with the wheel v3 (`skill_manual_copy` is NOT RUN in every wheel v3 receipt of the Linux host; the owner-supplied macOS receipt `PB-M-v2-pip-cp3.13.5` records it as pass), **text-mode output of the installer on a host**, and any interpreter, OS or architecture other than the rows of section 4. No support claim exists.

Not in the list above: pipx on Linux ran on the wheel v3 (`PB-L-v3-cp3.12.3-pipx`, `PB-L-v3-cp3.14.9-pipx`, section 9.3). The earlier Linux probe, in which pipx was not obtainable on the host, is history (`PB-L-v2-pipx-notrun`, wheel v2 run).

## 9. Machine-readable Path B rows

Path B is the set of install paths that put the wheel into a Python environment with pip, pipx or uv. Path A, the installer of sections 1 to 8, is unchanged. This section is separate from sections 3 and 4 on purpose: the seven installer fields of section 3 are tied to checks of the lifecycle gate ([LIFECYCLE_GATE.md](LIFECYCLE_GATE.md)), and the tools of Path B have no such checks. Path B therefore has its own rows (this section), its own receipts (section 9 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md)) and its own checker (`tests/lifecycle/path_b_check.py`, run by `tests/lifecycle/test_path_b_check.py` and `tests/lifecycle/test_path_b_docs.py`). Sections 1 to 8 and their checker keep their schema.

### 9.1 What a Path B row means

A Path B row is installation evidence only. It is one tool (pip, pipx or uv) on one OS, architecture and CPython, and it has seven cells for the wheel v3 (the current rows) and for the wheel v2 (history, 9.5a), and six for the old wheel (the history rows, 9.6). The seventh cell, `install_skill`, is the verdict of the install-skill harness (`scripts/skill_command_check.py --cli <installed second-brain> --bundle <bundle>`) run against the installed executable: `pass` needs the harness verdict PASS and the sha256 of its report, `fail` needs FAIL, and anything else is `not_run`. It exists only for the wheel v2 and the wheel v3; the checker rejects an old wheel receipt that claims it. It shows that the command wrote and refused as specified, not that a host loads the skill. The six older cells are:

- `install`: the wheel was installed from a local file with no index and no dependency resolution (`pip install --no-index --no-deps`, `uv tool install --offline`).
- `version`: `second-brain --version` exited 0 and printed the package version.
- `doctor`: `second-brain doctor --json` exited 0 and reported ok with the FTS5 check ok.
- `hash_pinned_install`: the wheel was installed from a requirements file with `--require-hashes`, and a run with one changed hex digit refused and installed nothing.
- `uninstall`: the tool's own uninstall exited 0 and the entry point was gone.
- `skill_manual_copy`: `SKILL.md` was copied by hand into an explicit skill directory, a second copy of the same directory failed and changed nothing, and a sibling decoy file stayed byte-identical. It is a file copy and nothing else.

Each cell reads TESTED-PASS, TESTED-FAIL or NOT RUN and cites the receipt that says so. TESTED-PASS needs a receipt of the same tool, OS, architecture and CPython that records pass for that check, and none of install, version and doctor failed in that run. TESTED-FAIL needs a receipt that records fail. Everything else is NOT RUN, and a row with a NOT RUN cell carries a reason. A NOT RUN cell is never turned into a pass, and a result is never carried from one tool or interpreter to another. The checker fails when a row says more than its receipt does.

### 9.2 What Path B does not provide

Path B provides no manifest, no rollback target, no drift detection and no ownership rule. Every row repeats this in its `not_provided` field, which is constant text: a test fails if one word changes. The host observed, as a fact and not as a check, that pip reported nothing after an installed `.py` file was modified.

Host skill loading is NOT RUN in every Path B row: no Path B run loaded a skill into a Hermes host. The P1 host handshake of section 6 (P1-B-linux-x86_64-cp3.14.9-20261124) is cited by every row; it installed the P1 wheel, so it is cited and not reused.

The field `support_claim` is the string "none" in every Path B row. This is not a public release. This is not a platform support claim. This is not P1, P2 or P3.1 acceptance. The release status of every artifact stays `private-blocked` ([RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md)).

### 9.3 Where the wheel came from and what was not run

The current wheel is the wheel v3 / README bundle (sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896). It is a pure `py3-none-any` wheel built by the sandbox CPython 3.11.18 toolchain (pip 24.0, setuptools 79.0.1, wheel 0.46.3) in the REL-3 card t_21e9bc7e together with its sdist (sha256 b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108), the installer zipapp, `SKILL.md`, `SHA256SUMS` and `PROVENANCE.json`; the bundle is private-blocked, not signed and not published. The trusted orchestrator profile `default` installed it on Linux x86_64 (card t_77166802, run 4) with pip, uv and pipx on CPython 3.14.9 (the Hermes tools build) and on CPython 3.12.3 (the distro interpreter). The receipts are `PB-L-v3-cp3.14.9-pip`, `PB-L-v3-cp3.12.3-pip`, `PB-L-v3-cp3.14.9-uv`, `PB-L-v3-cp3.12.3-uv`, `PB-L-v3-cp3.14.9-pipx` and `PB-L-v3-cp3.12.3-pipx`; all six installs PASS, including the install-skill harness (S01-S10 pass on each). pipx itself came from PyPI into a scratch venv (network used; tool provenance NOT reviewed); the package install used the local wheel. twine check is NOT RUN (twine is not available in the sandbox or on the host interpreters; the owner runs it on his Mac); `check-sdist-rebuild` is IDENTICAL on both interpreters (section 11.6 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md)). The sandbox never installed it and is never a receipt. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit).

History, the wheel v2 (old wheel (97b29bff6eb2..., bundle of 2026-11-29); sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d, sdist sha256 0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36). It is the wheel of the bundle built by the BUILD card t_601ab6e8 and no longer the current wheel. The trusted orchestrator profile `default` installed it on Linux x86_64 (card t_ade3d1c2, run 2) with pip and with uv on the same two interpreters. The receipts are `PB-L-v2-pip-cp3.14.9`, `PB-L-v2-pip-cp3.12.3`, `PB-L-v2-uv-cp3.14.9`, `PB-L-v2-uv-cp3.12.3` and `PB-L-v2-pipx-notrun`; all four installs PASS, including the install-skill harness (S01-S10 pass on each), and pipx was NOT RUN then. twine was NOT RUN then too; `check-sdist-rebuild` was IDENTICAL on both interpreters, and pip installed the sdist alone offline (rc 0): see section 9.6 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md). The owner ran the staged macOS Path B kit for the wheel v2 on 2026-12-05; that result is recorded as run 3 (owner-supplied, not reproduced by any agent) in the macOS bullet below and in section 9.8 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md).

Old wheel (history). The wheel was built by the sandbox CPython 3.11.18 toolchain and installed on the host. It is a pure `py3-none-any` wheel built by card t_b7f4d805 (sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623); this is the old wheel and no longer the current wheel. The trusted orchestrator profile `default` installed it on Linux x86_64 (card t_8d621bdd) with CPython 3.14.9 (a uv-managed build) and with CPython 3.12.3 (the distro interpreter). CPython 3.11.18 is sandbox evidence only and is never a row.

- Network access was not enforced during the host runs: `unshare` was not permitted, so only the `--no-index` and `--offline` flags kept the tools local.
- pipx was not run in runs 1 and 2 (old wheel and wheel v2): it was not obtainable on the host (no executable, no module in either interpreter, no local wheelhouse) and nothing was downloaded; no result for pipx was inferred from pip or uv. Run 4 (wheel v3 / README bundle) ran it: pipx 1.19.2 came from PyPI into a scratch venv (network used; tool provenance NOT reviewed), the package install used the local wheel, and the working form is plain `pipx install --python PY WHEEL`; the form with `--pip-args="--no-index --no-deps"` FAILED because pipx applies those flags to its own shared pip upgrade. The two pipx rows (`pathb-linux-x86_64-cp3.14.9-pipx-wv3`, `pathb-linux-x86_64-cp3.12.3-pipx-wv3`) are TESTED-PASS for install, version, doctor, uninstall and install_skill; the hash-pinned install and the manual copy are NOT RUN; pipx on macOS stays NOT RUN (`PB-M-v2-pipx-notrun`). No support claim.
- uv is an already-present executable of the Hermes tools directory, executed as it was; its provenance was not reviewed. uv has no `hash_pinned_install` and no `skill_manual_copy` result: both are NOT RUN, and the pip results are not carried over to uv.
- macOS was not requested for Path B: there is no macOS Path B row, and every macOS Path B cell is NOT RUN. (This is the status recorded on 2026-11-29, before the owner-supplied macOS run of 2026-12-05; the bullets below supersede it.)
- Owner acknowledgement, 2026-11-29: the owner acknowledged this section 9 and section 15 of [INSTALL.md](INSTALL.md) as evidence-labelled with `support_claim` none, and requested one macOS Path B diagnostic round. The result is pending: macOS Path B remains NOT RUN until an owner-supplied receipt exists. This is not a support claim, not a release and not a decision about `install-skill`. (Update of 2026-12-05: the result is no longer pending; see the next bullet.)
- macOS, run 3 (owner-supplied, 2026-12-05): the owner ran the staged macOS Path B kit for the wheel v2 and supplied the result file `pathb-result-20261205T091317Z.txt` (13285 B, sha256 832dae030e48568fe0fec7be3a51ad86910f87ea68e92882855a556d3846c718); the trusted orchestrator profile `default` read it and posted its text unchanged on card t_aecb1b3e; no agent ran anything on macOS and nothing was reproduced. The result is TESTED-PASS for exactly one row: macOS arm64 with CPython 3.13.5 (the conda build) and pip (`pathb-macos-arm64-cp3.13.5-pip-wv2`, receipt `PB-M-v2-pip-cp3.13.5`; support_claim none). It covers one Mac (macOS 26.5 build 25F71) and one interpreter, and it includes the first recorded run of `shasum -a 256 -c SHA256SUMS` on macOS (5 files OK). uv and pipx are NOT RUN on macOS (`PB-M-v2-uv-notrun`, `PB-M-v2-pipx-notrun`: neither is on PATH, the script does not install them, and the pipx branch of the script has never run on any host). Path A (the installer) on macOS for the wheel v2, macOS CPython 3.12 and 3.14, python.org and Homebrew builds, host skill loading, power loss, real read-only mounts, and upgrade and rollback on macOS are NOT RUN. The earlier owner-supplied macOS runs (section 5 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md)) are for the old wheel only.
- Other operating systems, other architectures, other CPython versions, a second host, upgrades between versions and power loss were not run, except the one owner-supplied macOS arm64 run recorded above.

### 9.4 Path B rows (machine-readable)

```json
{
  "schema_version": 1,
  "rows": [
    {
      "row_id": "pathb-linux-x86_64-cp3.14.9-pip",
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "tool": "pip",
      "tool_version": "pip 26.2.2",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.14.9"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.14.9"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.14.9"
        },
        "hash_pinned_install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.14.9"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.14.9"
        },
        "skill_manual_copy": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.14.9"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v1-pip-cp3.14.9",
      "evidence": [
        "PB-L-v1-pip-cp3.14.9"
      ],
      "not_run_reason": "host skill loading is NOT RUN: no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS was not requested: no macOS Path B row exists. Network access was not enforced (flags --no-index/--offline only).",
      "date_utc": "2026-11-28T20:52:28Z",
      "recorded_by": "sbimplementer (PB-3, card t_c25befd4)",
      "wheel_generation": "old wheel"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.12.3-pip",
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "tool": "pip",
      "tool_version": "pip 24.0",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.12.3"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.12.3"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.12.3"
        },
        "hash_pinned_install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.12.3"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.12.3"
        },
        "skill_manual_copy": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-pip-cp3.12.3"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v1-pip-cp3.12.3",
      "evidence": [
        "PB-L-v1-pip-cp3.12.3"
      ],
      "not_run_reason": "host skill loading is NOT RUN: no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS was not requested: no macOS Path B row exists. Network access was not enforced (flags --no-index/--offline only).",
      "date_utc": "2026-11-28T20:52:28Z",
      "recorded_by": "sbimplementer (PB-3, card t_c25befd4)",
      "wheel_generation": "old wheel"
    },
    {
      "row_id": "pathb-linux-x86_64-none-pipx",
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": null,
      "tool": "pipx",
      "tool_version": null,
      "checks": {
        "install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-pipx-notrun"
        },
        "version": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-pipx-notrun"
        },
        "doctor": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-pipx-notrun"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-pipx-notrun"
        },
        "uninstall": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-pipx-notrun"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-pipx-notrun"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v1-pipx-notrun",
      "evidence": [
        "PB-L-v1-pipx-notrun"
      ],
      "not_run_reason": "host skill loading is NOT RUN: no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS was not requested: no macOS Path B row exists. Network access was not enforced (flags --no-index/--offline only). pipx is NOT RUN: pipx is not obtainable: no executable, no module in either interpreter, no local wheelhouse; no download/apt/brew/sudo allowed. Result not inferred. Probe facts: command -v pipx: no pipx on PATH (exit 1); python -m pipx: No module named pipx on 3.14.9 and on 3.12.3; directories: ~/.local/bin: claude hermes hermes-acp hermes-agent; /usr/local/bin: cloudflared; /opt: containerd; /usr/bin: no uv/uvx/pipx; Hermes venv bin: no pipx; wheelhouse: no pipx wheel found on the host.",
      "date_utc": "2026-11-28T20:52:28Z",
      "recorded_by": "sbimplementer (PB-3, card t_c25befd4)",
      "wheel_generation": "old wheel"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.14.9-uv",
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.14.9"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.14.9"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.14.9"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-uv-cp3.14.9"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.14.9"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-uv-cp3.14.9"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v1-uv-cp3.14.9",
      "evidence": [
        "PB-L-v1-uv-cp3.14.9"
      ],
      "not_run_reason": "host skill loading is NOT RUN: no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS was not requested: no macOS Path B row exists. Network access was not enforced (flags --no-index/--offline only). hash_pinned_install is NOT RUN: no uv hash-pinned local-wheel form was executed. skill_manual_copy is NOT RUN for uv: that check was recorded once on the pip receipts (it does not depend on the tool) and is not carried over from pip to uv. The uv executable is an already-present binary whose provenance was not reviewed.",
      "date_utc": "2026-11-28T20:52:28Z",
      "recorded_by": "sbimplementer (PB-3, card t_c25befd4)",
      "wheel_generation": "old wheel"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.12.3-uv",
      "os": "Linux",
      "os_version": "Ubuntu 24.04.2 LTS, kernel 6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.12.3"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.12.3"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.12.3"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-uv-cp3.12.3"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v1-uv-cp3.12.3"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v1-uv-cp3.12.3"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v1-uv-cp3.12.3",
      "evidence": [
        "PB-L-v1-uv-cp3.12.3"
      ],
      "not_run_reason": "host skill loading is NOT RUN: no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS was not requested: no macOS Path B row exists. Network access was not enforced (flags --no-index/--offline only). hash_pinned_install is NOT RUN: no uv hash-pinned local-wheel form was executed. skill_manual_copy is NOT RUN for uv: that check was recorded once on the pip receipts (it does not depend on the tool) and is not carried over from pip to uv. The uv executable is an already-present binary whose provenance was not reviewed.",
      "date_utc": "2026-11-28T20:52:28Z",
      "recorded_by": "sbimplementer (PB-3, card t_c25befd4)",
      "wheel_generation": "old wheel"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.14.9-pip-wv2",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "tool": "pip",
      "tool_version": "pip 26.2.2",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.14.9"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.14.9"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.14.9"
        },
        "hash_pinned_install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.14.9"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.14.9"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pip-cp3.14.9"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.14.9"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v2-pip-cp3.14.9",
      "evidence": [
        "PB-L-v2-pip-cp3.14.9"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS is a separate owner-supplied run (run 3, 2026-12-05; rows pathb-macos-arm64-cp3.13.5-pip-wv2, pathb-macos-arm64-none-uv-wv2 and pathb-macos-arm64-none-pipx-wv2): no Linux result is carried over to macOS. Network access was not enforced (flags --no-index/--offline only).",
      "date_utc": "2026-11-29",
      "recorded_by": "sbimplementer (WV2-13, card t_42709e65), copied from the receipts of t_ade3d1c2 (comment 604)",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.12.3-pip-wv2",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "tool": "pip",
      "tool_version": "pip 24.0",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.12.3"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.12.3"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.12.3"
        },
        "hash_pinned_install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.12.3"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.12.3"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pip-cp3.12.3"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-pip-cp3.12.3"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v2-pip-cp3.12.3",
      "evidence": [
        "PB-L-v2-pip-cp3.12.3"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS is a separate owner-supplied run (run 3, 2026-12-05; rows pathb-macos-arm64-cp3.13.5-pip-wv2, pathb-macos-arm64-none-uv-wv2 and pathb-macos-arm64-none-pipx-wv2): no Linux result is carried over to macOS. Network access was not enforced (flags --no-index/--offline only).",
      "date_utc": "2026-11-29",
      "recorded_by": "sbimplementer (WV2-13, card t_42709e65), copied from the receipts of t_ade3d1c2 (comment 604)",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.14.9-uv-wv2",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.14.9"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.14.9"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.14.9"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-uv-cp3.14.9"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.14.9"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-uv-cp3.14.9"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.14.9"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v2-uv-cp3.14.9",
      "evidence": [
        "PB-L-v2-uv-cp3.14.9"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. uv hash_pinned_install is NOT RUN: the runbook gives no verified uv hash-pinned local-wheel form, none was run, and the pip results are not carried over. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS is a separate owner-supplied run (run 3, 2026-12-05; rows pathb-macos-arm64-cp3.13.5-pip-wv2, pathb-macos-arm64-none-uv-wv2 and pathb-macos-arm64-none-pipx-wv2): no Linux result is carried over to macOS. Network access was not enforced (flags --no-index/--offline only).",
      "date_utc": "2026-11-29",
      "recorded_by": "sbimplementer (WV2-13, card t_42709e65), copied from the receipts of t_ade3d1c2 (comment 604)",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.12.3-uv-wv2",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.12.3"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.12.3"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.12.3"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-uv-cp3.12.3"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.12.3"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-uv-cp3.12.3"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v2-uv-cp3.12.3"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v2-uv-cp3.12.3",
      "evidence": [
        "PB-L-v2-uv-cp3.12.3"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. uv hash_pinned_install is NOT RUN: the runbook gives no verified uv hash-pinned local-wheel form, none was run, and the pip results are not carried over. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS is a separate owner-supplied run (run 3, 2026-12-05; rows pathb-macos-arm64-cp3.13.5-pip-wv2, pathb-macos-arm64-none-uv-wv2 and pathb-macos-arm64-none-pipx-wv2): no Linux result is carried over to macOS. Network access was not enforced (flags --no-index/--offline only).",
      "date_utc": "2026-11-29",
      "recorded_by": "sbimplementer (WV2-13, card t_42709e65), copied from the receipts of t_ade3d1c2 (comment 604)",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "pathb-linux-x86_64-none-pipx-wv2",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": null,
      "tool": "pipx",
      "tool_version": null,
      "checks": {
        "install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pipx-notrun"
        },
        "version": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pipx-notrun"
        },
        "doctor": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pipx-notrun"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pipx-notrun"
        },
        "uninstall": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pipx-notrun"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pipx-notrun"
        },
        "install_skill": {
          "status": "NOT RUN",
          "receipt": "PB-L-v2-pipx-notrun"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v2-pipx-notrun",
      "evidence": [
        "PB-L-v2-pipx-notrun"
      ],
      "not_run_reason": "pipx is absent: `command -v pipx` -> no output, rc 1; `/usr/bin/python3.12 -m pipx --version` -> \"No module named pipx\" rc 1; `<tools python3.14> -m pipx --version` -> \"No module named pipx\" rc 1. Nothing installed, no network. PB-L-v2-pipx-cp3.14.9 and PB-L-v2-pipx-cp3.12.3 not created (pipx absent).. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS is a separate owner-supplied run (run 3, 2026-12-05; rows pathb-macos-arm64-cp3.13.5-pip-wv2, pathb-macos-arm64-none-uv-wv2 and pathb-macos-arm64-none-pipx-wv2): no Linux result is carried over to macOS. Network access was not enforced (flags --no-index/--offline only).",
      "date_utc": "2026-11-29",
      "recorded_by": "sbimplementer (WV2-13, card t_42709e65), copied from the receipts of t_ade3d1c2 (comment 604)",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.14.9-pip-wv3",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "tool": "pip",
      "tool_version": "pip 26.2.2",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pip"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pip"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pip"
        },
        "hash_pinned_install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pip"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pip"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.14.9-pip"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pip"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v3-cp3.14.9-pip",
      "evidence": [
        "PB-L-v3-cp3.14.9-pip"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS rows are the owner-supplied run 3 on the wheel v2 and are history. Network access was not enforced (pip --no-index, uv --offline and a local wheel path kept the tools local; the one network use was installing pipx itself from PyPI into a scratch venv).",
      "date_utc": "2026-12-05T13:31:24Z",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.12.3-pip-wv3",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "tool": "pip",
      "tool_version": "pip 24.0",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pip"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pip"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pip"
        },
        "hash_pinned_install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pip"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pip"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.12.3-pip"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pip"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v3-cp3.12.3-pip",
      "evidence": [
        "PB-L-v3-cp3.12.3-pip"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS rows are the owner-supplied run 3 on the wheel v2 and are history. Network access was not enforced (pip --no-index, uv --offline and a local wheel path kept the tools local; the one network use was installing pipx itself from PyPI into a scratch venv).",
      "date_utc": "2026-12-05T13:31:24Z",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.14.9-uv-wv3",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-uv"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-uv"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-uv"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.14.9-uv"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-uv"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.14.9-uv"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-uv"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v3-cp3.14.9-uv",
      "evidence": [
        "PB-L-v3-cp3.14.9-uv"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. uv hash_pinned_install is NOT RUN: no verified uv hash-pinned local-wheel form exists (the runbook gives none), none was run, and the pip results are not carried over. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS rows are the owner-supplied run 3 on the wheel v2 and are history. Network access was not enforced (pip --no-index, uv --offline and a local wheel path kept the tools local; the one network use was installing pipx itself from PyPI into a scratch venv).",
      "date_utc": "2026-12-05T13:31:24Z",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.12.3-uv-wv3",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "tool": "uv",
      "tool_version": "uv 0.13.5 (x86_64-unknown-linux-gnu)",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-uv"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-uv"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-uv"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.12.3-uv"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-uv"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.12.3-uv"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-uv"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v3-cp3.12.3-uv",
      "evidence": [
        "PB-L-v3-cp3.12.3-uv"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. uv hash_pinned_install is NOT RUN: no verified uv hash-pinned local-wheel form exists (the runbook gives none), none was run, and the pip results are not carried over. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS rows are the owner-supplied run 3 on the wheel v2 and are history. Network access was not enforced (pip --no-index, uv --offline and a local wheel path kept the tools local; the one network use was installing pipx itself from PyPI into a scratch venv).",
      "date_utc": "2026-12-05T13:31:24Z",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.14.9-pipx-wv3",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "tool": "pipx",
      "tool_version": "pipx 1.19.2",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pipx"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pipx"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pipx"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.14.9-pipx"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pipx"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.14.9-pipx"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.14.9-pipx"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v3-cp3.14.9-pipx",
      "evidence": [
        "PB-L-v3-cp3.14.9-pipx"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. pipx hash_pinned_install is NOT RUN: no verified pipx hash-pinned local-wheel form exists (the runbook gives none), none was run, and the pip results are not carried over. pipx itself was installed from PyPI into a scratch venv (network used; tool provenance NOT reviewed); the package install used the local wheel. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS rows are the owner-supplied run 3 on the wheel v2 and are history. Network access was not enforced (pip --no-index, uv --offline and a local wheel path kept the tools local; the one network use was installing pipx itself from PyPI into a scratch venv).",
      "date_utc": "2026-12-05T13:31:24Z",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "pathb-linux-x86_64-cp3.12.3-pipx-wv3",
      "os": "Linux",
      "os_version": "6.8.0-147-generic",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "tool": "pipx",
      "tool_version": "pipx 1.19.2",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pipx"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pipx"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pipx"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.12.3-pipx"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pipx"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-L-v3-cp3.12.3-pipx"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-L-v3-cp3.12.3-pipx"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-L-v3-cp3.12.3-pipx",
      "evidence": [
        "PB-L-v3-cp3.12.3-pipx"
      ],
      "not_run_reason": "skill_manual_copy is NOT RUN in this run: the receipt states no manual skill copy. pipx hash_pinned_install is NOT RUN: no verified pipx hash-pinned local-wheel form exists (the runbook gives none), none was run, and the pip results are not carried over. pipx itself was installed from PyPI into a scratch venv (network used; tool provenance NOT reviewed); the package install used the local wheel. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS rows are the owner-supplied run 3 on the wheel v2 and are history. Network access was not enforced (pip --no-index, uv --offline and a local wheel path kept the tools local; the one network use was installing pipx itself from PyPI into a scratch venv).",
      "date_utc": "2026-12-05T13:31:24Z",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "pathb-macos-arm64-cp3.13.5-pip-wv2",
      "os": "macOS",
      "os_version": "macOS 26.5 build 25F71 (Darwin 25.5.0)",
      "arch": "arm64",
      "cpython": "3.13.5",
      "tool": "pip",
      "tool_version": "pip 25.1.1",
      "checks": {
        "install": {
          "status": "TESTED-PASS",
          "receipt": "PB-M-v2-pip-cp3.13.5"
        },
        "version": {
          "status": "TESTED-PASS",
          "receipt": "PB-M-v2-pip-cp3.13.5"
        },
        "doctor": {
          "status": "TESTED-PASS",
          "receipt": "PB-M-v2-pip-cp3.13.5"
        },
        "hash_pinned_install": {
          "status": "TESTED-PASS",
          "receipt": "PB-M-v2-pip-cp3.13.5"
        },
        "uninstall": {
          "status": "TESTED-PASS",
          "receipt": "PB-M-v2-pip-cp3.13.5"
        },
        "skill_manual_copy": {
          "status": "TESTED-PASS",
          "receipt": "PB-M-v2-pip-cp3.13.5"
        },
        "install_skill": {
          "status": "TESTED-PASS",
          "receipt": "PB-M-v2-pip-cp3.13.5"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-M-v2-pip-cp3.13.5",
      "evidence": [
        "PB-M-v2-pip-cp3.13.5"
      ],
      "not_run_reason": "Path A (the installer) on macOS for the wheel v2 is NOT RUN, and so are macOS CPython 3.12 and 3.14 and the python.org and Homebrew builds (only the conda build of CPython 3.13.5 ran; python3 was the same interpreter and no CPython 3.12 or 3.14 was on PATH), uv and pipx on macOS (see their rows), power loss, a real read-only mount (S09 used a directory whose permission bits forbid writing), and upgrade and rollback on macOS. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. The earlier owner-supplied macOS runs (P2-M-v1-cp3.13.5-conda-plain and P2-M-v2-cp3.13.5-conda-plain) cover the old wheel only. This run is owner-supplied and was not reproduced by any agent; no Linux result is carried over to macOS and this result is carried to no other machine. Network access was not enforced (the kit used --no-index only). support_claim none.",
      "date_utc": "2026-12-05T09:13:17Z",
      "recorded_by": "sbimplementer (card t_aecb1b3e), from the owner-supplied result file pathb-result-20261205T091317Z.txt as posted by default; owner-supplied, not reproduced by any agent",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "pathb-macos-arm64-none-uv-wv2",
      "os": "macOS",
      "os_version": "macOS 26.5 build 25F71 (Darwin 25.5.0)",
      "arch": "arm64",
      "cpython": null,
      "tool": "uv",
      "tool_version": null,
      "checks": {
        "install": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-uv-notrun"
        },
        "version": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-uv-notrun"
        },
        "doctor": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-uv-notrun"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-uv-notrun"
        },
        "uninstall": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-uv-notrun"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-uv-notrun"
        },
        "install_skill": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-uv-notrun"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-M-v2-uv-notrun",
      "evidence": [
        "PB-M-v2-uv-notrun"
      ],
      "not_run_reason": "uv not on PATH (command -v uv: nothing); not installed by this script. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. The earlier owner-supplied macOS runs (P2-M-v1-cp3.13.5-conda-plain and P2-M-v2-cp3.13.5-conda-plain) cover the old wheel only. This run is owner-supplied and was not reproduced by any agent; no Linux result is carried over to macOS and this result is carried to no other machine. Network access was not enforced (the kit used --no-index only). support_claim none.",
      "date_utc": "2026-12-05T09:13:17Z",
      "recorded_by": "sbimplementer (card t_aecb1b3e), from the owner-supplied result file pathb-result-20261205T091317Z.txt as posted by default; owner-supplied, not reproduced by any agent",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "pathb-macos-arm64-none-pipx-wv2",
      "os": "macOS",
      "os_version": "macOS 26.5 build 25F71 (Darwin 25.5.0)",
      "arch": "arm64",
      "cpython": null,
      "tool": "pipx",
      "tool_version": null,
      "checks": {
        "install": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-pipx-notrun"
        },
        "version": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-pipx-notrun"
        },
        "doctor": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-pipx-notrun"
        },
        "hash_pinned_install": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-pipx-notrun"
        },
        "uninstall": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-pipx-notrun"
        },
        "skill_manual_copy": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-pipx-notrun"
        },
        "install_skill": {
          "status": "NOT RUN",
          "receipt": "PB-M-v2-pipx-notrun"
        }
      },
      "not_provided": {
        "manifest": "no",
        "rollback_target": "no",
        "drift_detection": "no",
        "ownership_rule": "no"
      },
      "host_skill_loading": {
        "status": "NOT RUN",
        "p1_handshake_cited_not_reused": "P1-B-linux-x86_64-cp3.14.9-20261124"
      },
      "support_claim": "none",
      "latest_receipt": "PB-M-v2-pipx-notrun",
      "evidence": [
        "PB-M-v2-pipx-notrun"
      ],
      "not_run_reason": "pipx not on PATH (command -v pipx: nothing); not installed by this script; this branch has never been exercised on any host. host skill loading is NOT RUN: installing a skill file proves installation only and no Path B run loaded a skill into a Hermes host; the P1 handshake (P1-B-linux-x86_64-cp3.14.9-20261124) installed the P1 wheel and is cited, not reused. The earlier owner-supplied macOS runs (P2-M-v1-cp3.13.5-conda-plain and P2-M-v2-cp3.13.5-conda-plain) cover the old wheel only. This run is owner-supplied and was not reproduced by any agent; no Linux result is carried over to macOS and this result is carried to no other machine. Network access was not enforced (the kit used --no-index only). support_claim none.",
      "date_utc": "2026-12-05T09:13:17Z",
      "recorded_by": "sbimplementer (card t_aecb1b3e), from the owner-supplied result file pathb-result-20261205T091317Z.txt as posted by default; owner-supplied, not reproduced by any agent",
      "wheel_generation": "wheel v2"
    }
  ]
}
```

### 9.5 Human-readable Path B table (wheel v3, current rows)

The table is the rendering of the rows of the block above whose `wheel_generation` is `wheel v3` (`render_table` in `tests/lifecycle/path_b_check.py`); a test fails when the two differ. These are the current rows: their latest receipt installed the wheel v3 / README bundle (wheel sha256 0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896). The column "Not provided" is constant text. The six rows are pip, uv and pipx on CPython 3.12.3 and 3.14.9 (Linux x86_64, run 4); every one of them is installation evidence for one tool, one interpreter and one host, and none is a support claim. macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit); the macOS rows below are the owner-supplied run 3 on the wheel v2 and are history.

<!-- path-b-table:begin -->
| Row | OS / arch | CPython | Tool | Tool version | Install | Version | Doctor | Hash pinned install | Uninstall | Skill manual copy | Install skill | Not provided | Host skill loading | Support claim | Latest receipt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `pathb-linux-x86_64-cp3.14.9-pip-wv3` | Linux x86_64 | 3.14.9 | pip | pip 26.2.2 | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v3-cp3.14.9-pip` |
| `pathb-linux-x86_64-cp3.12.3-pip-wv3` | Linux x86_64 | 3.12.3 | pip | pip 24.0 | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v3-cp3.12.3-pip` |
| `pathb-linux-x86_64-cp3.14.9-uv-wv3` | Linux x86_64 | 3.14.9 | uv | uv 0.13.5 (x86_64-unknown-linux-gnu) | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v3-cp3.14.9-uv` |
| `pathb-linux-x86_64-cp3.12.3-uv-wv3` | Linux x86_64 | 3.12.3 | uv | uv 0.13.5 (x86_64-unknown-linux-gnu) | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v3-cp3.12.3-uv` |
| `pathb-linux-x86_64-cp3.14.9-pipx-wv3` | Linux x86_64 | 3.14.9 | pipx | pipx 1.19.2 | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v3-cp3.14.9-pipx` |
| `pathb-linux-x86_64-cp3.12.3-pipx-wv3` | Linux x86_64 | 3.12.3 | pipx | pipx 1.19.2 | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v3-cp3.12.3-pipx` |
<!-- path-b-table:end -->

### 9.5a Path B rows of the wheel v2 (history)

The table is the rendering of the rows whose `wheel_generation` is `wheel v2`: the wheel of the bundle of 2026-11-29 (old wheel (97b29bff6eb2..., bundle of 2026-11-29); wheel sha256 97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d). These rows are history. The five Linux rows are the host-side run 2; the three macOS rows are the owner-supplied run 3 (not reproduced by any agent). Nothing in this table is carried over to the wheel v3.

<!-- path-b-history-v2-table:begin -->
| Row | OS / arch | CPython | Tool | Tool version | Install | Version | Doctor | Hash pinned install | Uninstall | Skill manual copy | Install skill | Not provided | Host skill loading | Support claim | Latest receipt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `pathb-linux-x86_64-cp3.14.9-pip-wv2` | Linux x86_64 | 3.14.9 | pip | pip 26.2.2 | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v2-pip-cp3.14.9` |
| `pathb-linux-x86_64-cp3.12.3-pip-wv2` | Linux x86_64 | 3.12.3 | pip | pip 24.0 | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v2-pip-cp3.12.3` |
| `pathb-linux-x86_64-cp3.14.9-uv-wv2` | Linux x86_64 | 3.14.9 | uv | uv 0.13.5 (x86_64-unknown-linux-gnu) | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v2-uv-cp3.14.9` |
| `pathb-linux-x86_64-cp3.12.3-uv-wv2` | Linux x86_64 | 3.12.3 | uv | uv 0.13.5 (x86_64-unknown-linux-gnu) | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v2-uv-cp3.12.3` |
| `pathb-linux-x86_64-none-pipx-wv2` | Linux x86_64 | - | pipx | - | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v2-pipx-notrun` |
| `pathb-macos-arm64-cp3.13.5-pip-wv2` | macOS arm64 | 3.13.5 | pip | pip 25.1.1 | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-M-v2-pip-cp3.13.5` |
| `pathb-macos-arm64-none-uv-wv2` | macOS arm64 | - | uv | - | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-M-v2-uv-notrun` |
| `pathb-macos-arm64-none-pipx-wv2` | macOS arm64 | - | pipx | - | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-M-v2-pipx-notrun` |
<!-- path-b-history-v2-table:end -->

### 9.6 Path B rows of the old wheel (history)

The rows below are history, labelled **old wheel**: their receipts installed the old wheel (sha256 e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623), which is no longer the current wheel. They are kept as recorded and are not carried over to the wheel v2 or the wheel v3. They have six cells, not seven: the `install_skill` check exists only for the wheel v2 and the wheel v3, and the checker rejects an old wheel receipt or row that claims it. The table is the rendering of the rows whose `wheel_generation` is `old wheel`.

<!-- path-b-history-table:begin -->
| Row | OS / arch | CPython | Tool | Tool version | Install | Version | Doctor | Hash pinned install | Uninstall | Skill manual copy | Not provided | Host skill loading | Support claim | Latest receipt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `pathb-linux-x86_64-cp3.14.9-pip` | Linux x86_64 | 3.14.9 | pip | pip 26.2.2 | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v1-pip-cp3.14.9` |
| `pathb-linux-x86_64-cp3.12.3-pip` | Linux x86_64 | 3.12.3 | pip | pip 24.0 | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | TESTED-PASS | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v1-pip-cp3.12.3` |
| `pathb-linux-x86_64-none-pipx` | Linux x86_64 | - | pipx | - | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v1-pipx-notrun` |
| `pathb-linux-x86_64-cp3.14.9-uv` | Linux x86_64 | 3.14.9 | uv | uv 0.13.5 (x86_64-unknown-linux-gnu) | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v1-uv-cp3.14.9` |
| `pathb-linux-x86_64-cp3.12.3-uv` | Linux x86_64 | 3.12.3 | uv | uv 0.13.5 (x86_64-unknown-linux-gnu) | TESTED-PASS | TESTED-PASS | TESTED-PASS | NOT RUN | TESTED-PASS | NOT RUN | manifest: no, rollback target: no, drift detection: no, ownership rule: no | NOT RUN | none | `PB-L-v1-uv-cp3.12.3` |
<!-- path-b-history-table:end -->

## 10. Install-skill receipts (wheel v3 current, wheel v2 history)

This section lists the install-skill harness runs of Path A (`scripts/skill_command_check.py --pyz`), one row per interpreter and path. A row is installation evidence only: the harness ran the installer zipapp of the wheel v3 / README bundle (rows `-wv3`) or of the wheel v2 bundle (history rows) in a temporary world and checked that `install-skill` wrote exactly one file with the bundle's bytes, repeated as `unchanged`, refused to overwrite a modified file, refused a relative, missing or symlinked directory, kept every canary of a Hermes-shaped directory, warned, and that the installer's later uninstall removed its own file. Installing a skill file proves installation only: `host_skill_loading` stays NOT RUN in every row and the model-following-the-skill question is untouched. `support_claim` is `none` in every row.

The rows are checked against the receipts of section 10 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md) by `tests/lifecycle/skill_receipts_check.py` (run by `tests/lifecycle/test_skill_receipts_check.py` and `tests/lifecycle/test_wv2_record_docs.py`): a status is TESTED-PASS only when the receipt records the harness verdict PASS, all 15 scenarios pass and the sha256 of the report; an INCOMPLETE or FAIL run is never shown as a pass. The Path B install-skill results are the `install_skill` cells of section 9. Not run: macOS, other interpreters, pipx.

### 10.1 Rows (machine-readable)

```json
{
  "schema_version": 1,
  "rows": [
    {
      "row_id": "skill-linux-x86_64-cp3.12.3-pathA",
      "os": "Linux",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "path": "A",
      "status": "TESTED-PASS",
      "receipt": "H-cp3.12.3",
      "scenarios_passed": 15,
      "scenarios_total": 15,
      "host_skill_loading": {
        "status": "NOT RUN"
      },
      "support_claim": "none",
      "not_run_reason": "host skill loading is NOT RUN: installing a skill file proves installation only, and no host loaded the skill in this run; the harness ran the installer zipapp of the wheel v2 bundle in a temporary world on this interpreter only",
      "date_utc": "2026-11-29",
      "recorded_by": "sbimplementer (WV2-13, card t_42709e65), copied from the receipts of t_81731bd7 (comment 600)",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "skill-linux-x86_64-cp3.14.9-pathA",
      "os": "Linux",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "path": "A",
      "status": "TESTED-PASS",
      "receipt": "H-cp3.14.9",
      "scenarios_passed": 15,
      "scenarios_total": 15,
      "host_skill_loading": {
        "status": "NOT RUN"
      },
      "support_claim": "none",
      "not_run_reason": "host skill loading is NOT RUN: installing a skill file proves installation only, and no host loaded the skill in this run; the harness ran the installer zipapp of the wheel v2 bundle in a temporary world on this interpreter only",
      "date_utc": "2026-11-29",
      "recorded_by": "sbimplementer (WV2-13, card t_42709e65), copied from the receipts of t_81731bd7 (comment 600)",
      "wheel_generation": "wheel v2"
    },
    {
      "row_id": "skill-linux-x86_64-cp3.12.3-pathA-wv3",
      "os": "Linux",
      "arch": "x86_64",
      "cpython": "3.12.3",
      "path": "A",
      "status": "TESTED-PASS",
      "receipt": "H-v3-cp3.12.3",
      "scenarios_passed": 15,
      "scenarios_total": 15,
      "host_skill_loading": {
        "status": "NOT RUN"
      },
      "support_claim": "none",
      "not_run_reason": "host skill loading is NOT RUN: installing a skill file proves installation only, and no host loaded the skill in this run; the harness ran the installer zipapp of the wheel v3 / README bundle (same pyz and SKILL.md hashes as the wheel v2 bundle) in a temporary world on this interpreter only",
      "date_utc": "2026-12-05",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    },
    {
      "row_id": "skill-linux-x86_64-cp3.14.9-pathA-wv3",
      "os": "Linux",
      "arch": "x86_64",
      "cpython": "3.14.9",
      "path": "A",
      "status": "TESTED-PASS",
      "receipt": "H-v3-cp3.14.9",
      "scenarios_passed": 15,
      "scenarios_total": 15,
      "host_skill_loading": {
        "status": "NOT RUN"
      },
      "support_claim": "none",
      "not_run_reason": "host skill loading is NOT RUN: installing a skill file proves installation only, and no host loaded the skill in this run; the harness ran the installer zipapp of the wheel v3 / README bundle (same pyz and SKILL.md hashes as the wheel v2 bundle) in a temporary world on this interpreter only",
      "date_utc": "2026-12-05",
      "recorded_by": "sbimplementer (REL-5, card t_866dca52), copied from the receipts of t_77166802 (comments 668-678, REL HOST LINUX RECEIPTS FULL TEXT)",
      "wheel_generation": "wheel v3"
    }
  ]
}
```

### 10.2 Human-readable table

<!-- skill-table:begin -->
| Row | OS / arch | CPython | Path | Status | Scenarios | Host skill loading | Support claim | Wheel generation | Receipt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `skill-linux-x86_64-cp3.12.3-pathA` | Linux x86_64 | 3.12.3 | A | TESTED-PASS | 15/15 | NOT RUN | none | wheel v2 | `H-cp3.12.3` |
| `skill-linux-x86_64-cp3.14.9-pathA` | Linux x86_64 | 3.14.9 | A | TESTED-PASS | 15/15 | NOT RUN | none | wheel v2 | `H-cp3.14.9` |
| `skill-linux-x86_64-cp3.12.3-pathA-wv3` | Linux x86_64 | 3.12.3 | A | TESTED-PASS | 15/15 | NOT RUN | none | wheel v3 | `H-v3-cp3.12.3` |
| `skill-linux-x86_64-cp3.14.9-pathA-wv3` | Linux x86_64 | 3.14.9 | A | TESTED-PASS | 15/15 | NOT RUN | none | wheel v3 | `H-v3-cp3.14.9` |
<!-- skill-table:end -->
