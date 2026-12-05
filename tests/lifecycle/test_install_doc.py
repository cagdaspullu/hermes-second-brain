"""Doc contract for docs/lifecycle/INSTALL.md (P2.4c): the user guide for the release bundle.

Every command block must name its evidence: a gate check or host step with the receipt that recorded it
(`check@receipt-id`), a named unit test (`test:test_name`, sandbox only), or `not exercised`. Documented installer commands
are parsed with the installer's own argument parser, and every error and warning code of the installer contract must appear
in the troubleshooting tables with the contract's exit code. Standard library only.
"""

import hashlib
import os
import re
import shlex
import unittest

from sb_installer.cli import build_parser

from lifecycle import path_b_check as pbc
from lifecycle import skill_receipts_check as skc
from lifecycle import support_matrix_check as smc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
INSTALL_PATH = os.path.join(DOCS, "INSTALL.md")
CONTRACT_PATH = os.path.join(DOCS, "INSTALLER_CONTRACT.md")
TESTS_DIR = os.path.join(REPO_ROOT, "tests")

HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. Prerequisites",
    "## 3. Verify the bundle",
    "## 4. Dry run first",
    "## 5. Install",
    "## 6. Status and repeat install",
    "## 7. Upgrade",
    "## 8. Interrupted upgrade: recover",
    "## 9. Rollback",
    "## 10. Uninstall",
    "## 11. What is owned and what is never touched",
    "## 12. Optional: install the skill file",
    "## 13. Exit codes and troubleshooting",
    "## 14. Evidence behind this guide",
    "## 15. Path B: pip / pipx / uv tool",
    "## 16. install-skill: the skill file from the wheel (Path A and Path B)",
)
NON_CLAIMS = (
    "This document makes no platform support claim.",
    "This is not a public release.",
    "This is not a claim of P1 human acceptance.",
    "The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.",
)
BOLD_NON_CLAIMS = (
    "**This is a private project: nothing here is a public release.**",
    "**The bundle is unsigned.**",
    "**The MIT license text in the LICENSE file applies by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet.**",
    "**No platform support is claimed.**",
)
OPERATIONS = ("--dry-run", "install", "status", "recover", "rollback", "uninstall")
REQUIRED_CODES = (
    "lock_busy", "drift_present", "orphan_version_dir", "root_not_dedicated", "root_overlaps_user_data", "no_rollback_target",
    "backup_invalid", "journal_present", "journal_invalid", "inconsistent_state",
)


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def squeeze(text):
    return " ".join(text.split())


def section(text, heading):
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


def table_rows(markdown):
    rows = []
    for line in markdown.splitlines():
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return [row for row in rows if not set("".join(row)) <= set("-: ")]


def blocks_with_evidence(text):
    """(block body, the Evidence line that follows it or None) for every fenced block."""
    found = []
    for match in re.finditer(r"```[a-z]*\n(.*?)```\n+(Evidence: [^\n]*)?", text, re.DOTALL):
        found.append((match.group(1), match.group(2)))
    return found


def path_b_receipts():
    _, receipts = pbc.load_documents(DOCS)
    return {item["id"]: item for item in receipts["receipts"]}


OLD_WHEEL_LABEL = " (old wheel)"


def path_b_token_problem(token, by_id):
    """None when `key@PB-L-...` names a Path B run receipt that records the key as a passed check or an observed note.

    A receipt of run 1 (PB-L-v1-*, the old wheel) must carry the label ` (old wheel)`; a receipt of run 2 (PB-L-v2-*, the wheel v2) or of
    run 4 (PB-L-v3-*, the wheel v3 / README bundle) must not (REL-5 extends the pattern from v1 and v2 to v3).
    """
    match = re.fullmatch(r"([a-z_]+)@(PB-[LM]-v([123])-[A-Za-z0-9.-]+?)( \(old wheel\))?", token)
    if not match:
        return "unknown Path B evidence form"
    key, receipt_id, generation, label = match.groups()
    if (generation == "1") != (label is not None):
        return "the label (old wheel) must be on the receipts of the old wheel and on no other"
    receipt = by_id.get(receipt_id)
    if receipt is None:
        return "no such receipt"
    if receipt["kind"] != "path-b-run":
        return "the receipt is not a Path B run"
    if receipt["checks"].get(key) == "pass":
        return None
    if key in ("venv_note", "drift_fact") and key in receipt["observed"]:
        return None
    # card t_aecb1b3e: the owner-supplied macOS receipt records the bundle check as an observed note that starts with the word pass
    if key == "bundle_shasum_c" and str(receipt["observed"].get(key, "")).startswith("pass"):
        return None
    return "the receipt does not record %s as pass or as an observed note" % key


def skill_harness_receipts():
    _, receipts = skc.load_documents(DOCS)
    return {item["id"]: item for item in receipts["receipts"]}


def test_sources():
    sources = []
    for directory, _, files in os.walk(TESTS_DIR):
        sources += [read(os.path.join(directory, name)) for name in files if name.endswith(".py")]
    return "\n".join(sources)


class StructureTest(unittest.TestCase):
    def setUp(self):
        self.text = read(INSTALL_PATH)

    def test_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^## .+$", self.text, re.MULTILINE), list(HEADINGS))

    def test_scope_section_carries_the_plain_and_the_bold_non_claims(self):
        scope = squeeze(section(self.text, HEADINGS[0]))

        for sentence in NON_CLAIMS + BOLD_NON_CLAIMS:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, scope)
        self.assertIn("private-blocked", scope)

    def test_no_hermes_home_or_host_path_is_named_as_a_default(self):
        for forbidden in ("~/.hermes", ".hermes/", "HERMES_HOME", "/home/hermes", "/srv/", "/agent-output"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)
        self.assertIn("never looks for or defaults to any Hermes home", squeeze(self.text))

    def test_prerequisites_state_the_interpreter_pip_sqlite_and_prefix_rules(self):
        text = squeeze(section(self.text, HEADINGS[1]))

        for fact in ("CPython 3.12 or newer", "pip 22.3", "FTS5", "second-brain doctor", "pip_missing", "pip_too_old", "unsupported_python",
                     "new or empty directory", "installer root", "root_not_dedicated", "root_overlaps_user_data",
                     "never a prefix such as your home directory or a notes directory"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_every_operation_has_its_section_statements(self):
        expectations = {
            3: ("sha256sum -c SHA256SUMS", "shasum -a 256 -c SHA256SUMS", "not exercised", "does not make the bundle trusted",
                "exactly six files", "the sdist", "check-sdist-rebuild"),
            4: ("--dry-run", "writes nothing"),
            6: ("unchanged", "read-only"),
            7: ("--sha256", "forged", "previous version"),
            8: ("recover", "never reached the journal", "exit 5", "process death", "power loss"),
            9: ("one previous version", "second rollback", "no_rollback_target"),
            10: ("roll-forward", "preserved", "config", "state", "notes"),
            11: ("PACKAGING_LIFECYCLE.md", "Hermes profiles", ".env", "secrets"),
            12: ("skill_installed_not_proof_of_host_loading", "not proof", "SUPPORT_MATRIX.md", "--skill-dir"),
        }
        for number, facts in expectations.items():
            text = squeeze(section(self.text, HEADINGS[number - 1]))
            for fact in facts:
                with self.subTest(section=number, fact=fact):
                    self.assertIn(fact, text)

    def test_links_point_at_existing_documents(self):
        for target in re.findall(r"\]\(([A-Za-z0-9_./-]+\.md)(?:#[^)]*)?\)", self.text):
            with self.subTest(target=target):
                self.assertTrue(os.path.isfile(os.path.join(DOCS, target)))


class CommandEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.text = read(INSTALL_PATH)
        _, self.receipts = smc.load_documents(DOCS)
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}
        self.path_b_by_id = path_b_receipts()

    def test_every_command_block_is_followed_by_an_evidence_line(self):
        blocks = blocks_with_evidence(self.text)

        self.assertGreaterEqual(len(blocks), 12)
        for body, evidence in blocks:
            with self.subTest(block=body.strip().splitlines()[0]):
                self.assertIsNotNone(evidence, "a command block without an Evidence line")

    def test_every_evidence_token_resolves(self):
        sources = test_sources()
        for body, evidence in blocks_with_evidence(self.text):
            for token in [item.strip().rstrip(".") for item in evidence[len("Evidence: "):].split(";")]:
                with self.subTest(token=token):
                    if token == "not exercised":
                        continue
                    if "@PB-" in token:
                        self.assertIsNone(path_b_token_problem(token, self.path_b_by_id))
                        continue
                    harness = re.fullmatch(r"([SA][0-9]{2})@(H-cp3\.[0-9]+\.[0-9]+)", token)
                    if harness:
                        self.assertEqual(skill_harness_receipts()[harness.group(2)]["harness"]["scenarios"][harness.group(1)], "pass")
                        continue
                    named = re.fullmatch(r"test:(test_[a-z0-9_]+) \(sandbox CPython 3\.11\.18\)", token)
                    if named:
                        self.assertIn("def %s(" % named.group(1), sources)
                        continue
                    hosted = re.fullmatch(r"([A-Za-z0-9-]+)@(P2-[A-Za-z0-9.-]+?)( \(old wheel\))?", token)
                    self.assertTrue(hosted, "unknown evidence form")
                    # Receipts of the old wheel (runs 1 to 4) carry the label; receipts of the wheel v2 (run 5) do not.
                    self.assertEqual(re.match(r"P2-L-v[1-4]-", hosted.group(2)) is not None, hosted.group(3) is not None, token)
                    receipt = self.by_id[hosted.group(2)]
                    self.assertIn(receipt["kind"], ("lifecycle-gate", "production-entry"))
                    self.assertIn(receipt["checks"][hosted.group(1)], ("pass", "recorded"))

    def test_a_command_is_never_cited_with_a_sandbox_or_p1_receipt_as_host_evidence(self):
        for _, evidence in blocks_with_evidence(self.text):
            self.assertNotIn("P2-SBX", evidence)
            self.assertNotIn("P1-B", evidence)

    def test_documented_installer_commands_parse_with_the_installers_own_parser(self):
        parsed = 0
        for body, _ in blocks_with_evidence(self.text):
            for line in body.splitlines():
                if "second-brain-installer.pyz" not in line:
                    continue
                words = [re.sub(r"\$\{?[A-Z_]+\}?", "/x", word) for word in shlex.split(line)]
                arguments = build_parser().parse_args(words[2:])
                self.assertIn(arguments.command, ("install", "status", "rollback", "uninstall", "recover"))
                parsed += 1
        self.assertGreaterEqual(parsed, 9)

    def test_every_operation_of_the_installer_is_shown_at_least_once(self):
        commands = " ".join(body for body, _ in blocks_with_evidence(self.text))

        for operation in OPERATIONS:
            with self.subTest(operation=operation):
                self.assertIn(operation, commands)

    def test_the_commands_that_were_not_run_say_so(self):
        text = squeeze(self.text)

        for fact in ("upgrade with `--checksums`",):
            with self.subTest(fact=fact):
                self.assertRegex(text, re.escape(fact) + r"[^.]*not exercised|not exercised[^.]*" + re.escape(fact))

    def test_the_macos_checksum_command_cites_the_owner_supplied_receipt_and_says_where_it_is_not_exercised(self):
        # card t_aecb1b3e: `shasum -a 256 -c SHA256SUMS` ran once on one Mac (owner-supplied, not reproduced by any agent)
        text = squeeze(section(self.text, HEADINGS[2]))

        self.assertIn("On macOS the equivalent is the command below. It ran once, in the owner-supplied macOS Path B run", text)
        self.assertIn("5 files OK", text)
        self.assertIn("not reproduced by any agent", text)
        self.assertIn("on any other host it is not exercised", text)
        self.assertIn("Evidence: bundle_shasum_c@PB-M-v2-pip-cp3.13.5", text)
        self.assertNotIn("neither macOS receipt (the owner-supplied run 1, verdict FAIL, or run 2, verdict PASS) shows a run of it, and no host ran it", text)


class ExitCodeTest(unittest.TestCase):
    def setUp(self):
        self.text = read(INSTALL_PATH)
        contract = read(CONTRACT_PATH)
        errors = section(contract, "## 4. Error and warning codes")
        before_warnings = errors[:errors.index("Warnings (")]
        self.error_exit = {row[0].strip("`"): row[1] for row in table_rows(before_warnings) if re.fullmatch(r"`[a-z_]+`", row[0])}
        warnings_part = errors[errors.index("Warnings ("):]
        self.warnings = [row[0].strip("`") for row in table_rows(warnings_part) if re.fullmatch(r"`[a-z_]+`", row[0])]

    def test_every_exit_code_is_explained(self):
        rows = {row[0]: row for row in table_rows(section(self.text, HEADINGS[12])) if re.fullmatch(r"[0-9]", row[0])}

        self.assertEqual(sorted(rows), ["0", "2", "3", "4", "5", "6"])

    def test_every_error_code_of_the_contract_is_in_the_troubleshooting_table_with_the_contract_exit_code(self):
        rows = {row[1].strip("`"): row[0] for row in table_rows(section(self.text, HEADINGS[12])) if len(row) == 4 and re.fullmatch(r"`[a-z_]+`", row[1])}

        self.assertGreaterEqual(len(self.error_exit), 40)
        self.assertEqual(sorted(set(self.error_exit) - set(rows)), [], "contract codes missing from INSTALL.md")
        for code, exit_code in self.error_exit.items():
            with self.subTest(code=code):
                self.assertEqual(rows[code], exit_code)

    def test_every_warning_code_is_explained(self):
        text = section(self.text, HEADINGS[12])

        self.assertGreaterEqual(len(self.warnings), 5)
        for code in self.warnings:
            with self.subTest(code=code):
                self.assertIn("`%s`" % code, text)

    def test_the_required_troubleshooting_codes_say_what_to_do(self):
        text = squeeze(section(self.text, HEADINGS[12]))

        for code in REQUIRED_CODES:
            with self.subTest(code=code):
                self.assertIn("`%s`" % code, text)
        for fact in ("run `recover`", "read `status`", "debris that `status` does not flag", "makes `status` exit 5 until"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)


PATH_B_HEADING = HEADINGS[14]
# sha256 of everything from "## 2. Prerequisites" to the end of section 14, as it was before Path B was added (PB-4):
# the installer sections of this guide (Path A) must not change when Path B is edited.
# WV2-6 changed one bold non-claim in section 14 (the licence wording of the current state; old digest f35c3748...c476).
# WV2-7 changed section 3 (the bundle has six files, the sdist is named; old digest 26364d05...edab).
# WV2-14 changed sections 2 to 14 (evidence of the wheel v2: P2-L-v5 receipts, old receipts labelled "old wheel", the six-file verify text,
# the pointer to section 16; old digest 143a97b2...a8153).
# t_aecb1b3e changed sections 2, 3 and 14 by exactly the four edits of MACOS_RECORD_EDITS (the owner-supplied macOS Path B result; old digest
# 16a9d6fc...1716, kept below as PATH_A_SECTIONS_SHA256_BEFORE_MACOS_RECORD and checked by reversing the edits).
# REL-2 (card t_a606bba2, owner chat 2026-12-05) changed section 14 by exactly the two edits of REL2_EDITS (the contribution sentence and the sentence
# that listed signing as open); old digest 7fbe8281...9ec6, kept below as PATH_A_SECTIONS_SHA256_BEFORE_REL2 and checked by reversing the edits.
PATH_A_SECTIONS_SHA256 = "01d53d997c5db892fde9c95d4a5e026d378fbe26db0cc9de9049d9163e56ae52"
PATH_A_SECTIONS_SHA256_BEFORE_REL2 = "7fbe828161686901961e2fbd99f230734698df83ba346c9077f7e36f962ec9f6"
REL2_EDITS = (
    (
        "The release is blocked: signing, the part of the license row that the owner deferred, the builder policy, an independent rebuild and the publication decision are open, and",
        "The release is blocked: the contribution policy (none is defined yet), the owner's own build (B4), an independent rebuild (B9) and the publication (B14) are open, signing is an owner decision of 2026-12-05 (B3: no signing, the release is unsigned), and",
    ),
    (
        "contributions are not accepted at this time. No platform support is claimed.**",
        "contributions are welcome; no contribution policy (DCO or CLA) is defined yet. No platform support is claimed.**",
    ),
)
PATH_A_SECTIONS_SHA256_BEFORE_MACOS_RECORD = "16a9d6fcb7095ece945d58cac5199bc8e53db40f5c9ad4492642f88d5b221716"
MACOS_RECORD_EDITS = (
    (
        'Both macOS runs are for the old wheel; the wheel v2 was not run on macOS: NOT RUN (a staged kit exists, it has not been run). That is evidence about installation only, not about a host loading the skill.',
        'Both macOS lifecycle-gate runs are for the old wheel; the wheel v2 was not run through the installer on macOS (Path A: NOT RUN). The one macOS result for the wheel v2 is an owner-supplied Path B run (pip with the conda CPython 3.13.5; not reproduced by any agent; receipt `PB-M-v2-pip-cp3.13.5`, section 15). That is evidence about installation only, not about a host loading the skill.',
    ),
    (
        'On macOS the equivalent is the command below. It is not exercised: neither macOS receipt (the owner-supplied run 1, verdict FAIL, or run 2, verdict PASS) shows a run of it, and no host ran it.',
        'On macOS the equivalent is the command below. It ran once, in the owner-supplied macOS Path B run on the wheel v2 bundle (`PB-M-v2-pip-cp3.13.5`, not reproduced by any agent): exit 0, 5 files OK, with `/usr/bin/shasum` 6.02 on one Mac (macOS 26.5). Neither Path A macOS receipt (the owner-supplied run 1, verdict FAIL, or run 2, verdict PASS; both the old wheel) shows a run of it, and on any other host it is not exercised.',
    ),
    (
        'cd "$BUNDLE" && shasum -a 256 -c SHA256SUMS\n```\n\nEvidence: not exercised',
        'cd "$BUNDLE" && shasum -a 256 -c SHA256SUMS\n```\n\nEvidence: bundle_shasum_c@PB-M-v2-pip-cp3.13.5',
    ),
    (
        'both macOS runs are for the old wheel, and the wheel v2 was not run on macOS: NOT RUN). Not exercised as a PASS run anywhere else: any other macOS interpreter or release, CPython 3.13 on Linux, `shasum -a 256 -c SHA256SUMS`, the production entry',
        'both macOS lifecycle-gate runs are for the old wheel, and the wheel v2 was not run through the installer on macOS: Path A is NOT RUN; the one macOS result for the wheel v2 is the owner-supplied Path B run of section 15). Not exercised as a PASS run anywhere else: any other macOS interpreter or release, CPython 3.13 on Linux, `shasum -a 256 -c SHA256SUMS` (it ran once, in the owner-supplied Path B run on macOS, 5 files OK; no gate run shows it), the production entry',
    ),
)

SCOPE_PATH_B_SENTENCES = (
    "Path B (section 15) installs the same wheel with pip, pipx or uv, outside the installer: it is not a managed lifecycle, "
    "not a release and not a platform support claim.",
    "Path A, the installer described in sections 2 to 14, is unchanged and is not deprecated by Path B.",
)
SKILL_SENTENCE = ("The wheel does not carry `SKILL.md`, pip cannot install it, and the manual copy step follows in the next subsection.")
NOT_PROVIDED_PHRASES = ("no manifest", "no rollback target", "no drift detection", "no ownership rule", "no crash-safe switch")
TABLE_FEATURES = ("Manifest", "Rollback target", "Drift detection", "Ownership rule", "Crash-safe switch")


def path_a_sections_text(text):
    start = text.index("\n## 2. Prerequisites\n") + 1
    end = text.index("\n## 15. ") if "\n## 15. " in text else len(text)
    return text[start:end].rstrip("\n")


class PathBSectionTest(unittest.TestCase):
    """Section 15 documents Path B (pip, pipx, uv). It is not an installer command and not a managed lifecycle."""

    def setUp(self):
        self.text = read(INSTALL_PATH)
        self.section = section(self.text, PATH_B_HEADING)
        self.flat = squeeze(self.section)
        self.by_id = path_b_receipts()
        self.blocks = blocks_with_evidence(self.section)

    def test_path_b_is_section_fifteen_with_the_exact_title_and_install_skill_follows_as_the_last_section(self):
        self.assertEqual(re.findall(r"^## .+$", self.text, re.MULTILINE)[-2:], [HEADINGS[14], HEADINGS[15]])
        self.assertEqual(HEADINGS[14], "## 15. Path B: pip / pipx / uv tool")

    def test_the_installer_sections_two_to_fourteen_are_byte_for_byte_the_ones_before_path_b(self):
        digest = hashlib.sha256(path_a_sections_text(self.text).encode("utf-8")).hexdigest()

        self.assertEqual(digest, PATH_A_SECTIONS_SHA256, "an installer section (2 to 14) of INSTALL.md changed")

    def test_rel2_changed_sections_two_to_fourteen_by_exactly_two_edits(self):
        text = path_a_sections_text(self.text)

        for old, new in REL2_EDITS:
            with self.subTest(edit=new[:60]):
                self.assertEqual(text.count(new), 1)
                self.assertEqual(text.count(old), 0)
                text = text.replace(new, old)
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), PATH_A_SECTIONS_SHA256_BEFORE_REL2)

    def test_the_macos_record_changed_sections_two_to_fourteen_by_exactly_four_edits(self):
        text = path_a_sections_text(self.text)

        for old, new in REL2_EDITS:  # undo the REL-2 edits first: the macOS record edits were made before them
            text = text.replace(new, old)
        for old, new in MACOS_RECORD_EDITS:
            with self.subTest(edit=new[:60]):
                self.assertEqual(text.count(new), 1)
                self.assertEqual(text.count(old), 0)
                text = text.replace(new, old)
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), PATH_A_SECTIONS_SHA256_BEFORE_MACOS_RECORD)

    def test_the_scope_section_names_path_b_and_keeps_every_non_claim(self):
        scope = squeeze(section(self.text, HEADINGS[0]))

        for sentence in SCOPE_PATH_B_SENTENCES + NON_CLAIMS + BOLD_NON_CLAIMS:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, scope)

    def test_every_command_block_names_a_path_b_receipt_or_says_not_exercised(self):
        self.assertGreaterEqual(len(self.blocks), 6)
        for body, evidence in self.blocks:
            with self.subTest(block=body.strip().splitlines()[0]):
                self.assertIsNotNone(evidence, "a Path B command block without an Evidence line")
                for token in [item.strip().rstrip(".") for item in evidence[len("Evidence: "):].split(";")]:
                    named = re.fullmatch(r"test:(test_[a-z0-9_]+) \(sandbox CPython 3\.11\.18\)", token)
                    if named:
                        self.assertIn("def %s(" % named.group(1), test_sources())
                    elif token != "not exercised":
                        self.assertIsNone(path_b_token_problem(token, self.by_id), token)

    def test_a_block_cites_only_receipts_of_its_own_tool(self):
        for body, evidence in self.blocks:
            # The manual skill copy is a plain file copy: the receipts record it once, on the pip receipts.
            tool = "uv" if ("uv tool" in body or "UV_TOOL_BIN_DIR" in body) else "pip" if ("-m pip" in body or "$VENV" in body or "$SKILL_DIR" in body) else None
            with self.subTest(block=body.strip().splitlines()[0]):
                self.assertIsNotNone(tool, "a Path B block that is neither pip nor uv")
                for token in re.findall(r"@(PB-L-v[123]-[a-z]+-cp[0-9.]+[0-9])", evidence or ""):
                    self.assertEqual(self.by_id[token]["tool"], tool)

    def test_every_receipt_is_cited_in_the_section_and_pipx_has_no_command_block(self):
        for receipt_id in self.by_id:
            with self.subTest(receipt=receipt_id):
                self.assertIn(receipt_id, self.section)
        for body, _ in self.blocks:
            self.assertNotIn("pipx", body)

    def test_the_hash_pinned_form_is_the_one_the_host_verified_and_follows_section_three(self):
        blocks = [body for body, _ in self.blocks if "--require-hashes" in body]
        self.assertEqual(len(blocks), 1)
        form = "-m pip install --no-index --no-deps --require-hashes -r"
        self.assertIn(form, blocks[0])
        self.assertIn("--hash=sha256:", blocks[0])
        # The receipts ran the pinned install in a fresh venv: the block creates a second one
        # and installs into it, never into the venv of the plain install.
        self.assertIn('python3 -m venv "$VENV_H"', blocks[0])
        self.assertIn('"$VENV_H/bin/python" -m pip install', blocks[0])
        self.assertNotIn('"$VENV/bin/python"', blocks[0])
        self.assertLess(blocks[0].index("-m venv"), blocks[0].index("--require-hashes"))
        self.assertIn("`VENV_H` is a second new directory", self.section)
        self.assertNotIn("and with nothing else", self.section)
        for receipt_id in ("PB-L-v1-pip-cp3.14.9", "PB-L-v1-pip-cp3.12.3"):
            with self.subTest(receipt=receipt_id):
                self.assertEqual(self.by_id[receipt_id]["checks"]["hash_pinned_install"], "pass")
                self.assertTrue(any(form in command and "--hash=sha256:" in command for command in self.by_id[receipt_id]["commands"]))
        for needle in ("[section 3](#3-verify-the-bundle)", "THESE PACKAGES DO NOT MATCH THE HASHES", "plain absolute", "`file://`",
                       "do not read `SHA256SUMS`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.section)
        self.assertLess(self.section.index("[section 3]"), self.section.index("--require-hashes"))
        for body, _ in self.blocks:
            if "uv tool" in body:
                self.assertNotIn("hash", body)

    def test_the_plain_statements_say_what_path_b_does_not_have(self):
        for phrase in NOT_PROVIDED_PHRASES + ("not a managed lifecycle", "not deprecated"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.flat)
        rows = {row[0]: row for row in table_rows(self.section) if len(row) == 3}
        for feature in TABLE_FEATURES:
            with self.subTest(feature=feature):
                self.assertEqual(rows[next(name for name in rows if name.startswith(feature))][2], "no")

    def test_pipx_is_not_run_and_the_receipts_reason_is_quoted(self):
        reason = self.by_id["PB-L-v1-pipx-notrun"]["not_run_reason"]

        self.assertIn(reason, self.flat)
        for fact in ("NOT RUN", "No module named pipx", "exit 1"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_pipx_was_run_on_the_wheel_v3_and_the_old_not_run_facts_are_history(self):
        # REL-5 (architect ruling D of recovery t_499ea1ba): pipx has two pass receipts for the wheel v3 / README bundle; macOS pipx stays NOT RUN
        for receipt_id in ("PB-L-v3-cp3.12.3-pipx", "PB-L-v3-cp3.14.9-pipx"):
            with self.subTest(receipt=receipt_id):
                self.assertEqual(self.by_id[receipt_id]["kind"], "path-b-run")
                self.assertTrue(any("pipx install" in command for command in self.by_id[receipt_id]["commands"]))
                self.assertIn(receipt_id, self.flat)
        for fact in ("pipx 1.19.2", "from PyPI into a scratch venv", "tool provenance NOT reviewed", "FAILED", "pipx install --python PY WHEEL",
                     "macOS pipx stays NOT RUN", "History, before the wheel v3 receipts: pipx was NOT RUN"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)
        self.assertNotIn("### pipx: NOT RUN", self.section)
        self.assertEqual(self.by_id["PB-M-v2-pipx-notrun"]["kind"], "path-b-not-run")

    def test_the_wheel_v3_receipts_are_recorded_and_the_wheel_v2_receipts_are_named_history(self):
        for fact in ("What the wheel v3 receipts record (run 4)", "What the wheel v2 receipts record (run 2, history)",
                     "macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit)"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.section)

    def test_uv_says_what_the_receipts_say_and_no_more(self):
        for fact in ("uv 0.13.5", "provenance NOT reviewed", "no uv hash-pinned local-wheel form was executed", "NOT RUN"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_macos_has_one_owner_supplied_path_b_run_and_everything_else_is_not_run(self):
        # card t_aecb1b3e replaces "no Path B macOS run exists": one owner-supplied run exists (pip, conda CPython 3.13.5), nothing else on macOS
        self.assertNotIn("no Path B macOS run exists", self.flat)
        self.assertIn("One owner-supplied Path B run exists for macOS (run 3, 2026-12-05: pip with the conda build of CPython 3.13.5 on one Mac; not reproduced by any agent)", self.flat)
        self.assertRegex(self.flat, r"uv, pipx, other macOS interpreters and Path A on macOS are NOT RUN")
        for fact in ("What the macOS receipt records (run 3, owner-supplied)", "PB-M-v2-pip-cp3.13.5", "PB-M-v2-uv-notrun", "PB-M-v2-pipx-notrun",
                     "no agent ran anything on macOS", "TESTED-PASS for exactly one Path B row", "support_claim none",
                     "the `install` and `hash_pinned_install` cells rest on one command", "Nothing is carried from this Mac to another machine",
                     "Update, 2026-12-05: the result is no longer pending"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)
        self.assertNotIn("/Users", self.flat)

    def test_there_is_no_tested_upgrade_or_rollback_and_coexistence_is_not_exercised(self):
        for fact in ("Path B has no tested upgrade path and no tested rollback path", "nothing is retained", "older wheel",
                     "outside this evidence", "bin_target_foreign", "not exercised for Path B", "use one",
                     "sandbox evidence of D1", "PIP_CONFIG_FILE", "no receipt compared a configuration, state or notes directory"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_the_limits_name_what_path_b_does_not_prove(self):
        for fact in ("host skill loading", "RELEASE_BLOCKERS.md", "signing", "provenance", "license", "power loss",
                     "network access was not enforced", "not reproduced by another agent"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_the_skill_file_subsection_replaces_the_forward_reference_and_holds_the_only_copy_commands(self):
        self.assertEqual(self.flat.count(SKILL_SENTENCE), 0)
        self.assertEqual(self.section.count("\n### The skill file: manual copy\n"), 1)
        self.assertNotIn("\n### The skill file\n", self.section)
        for body, _ in self.blocks:
            if "mkdir" in body or "cp " in body or "SKILL.md" in body:
                self.assertIn("$SKILL_DIR", body)
                self.assertNotIn("pip install", body)

    def test_the_owner_acknowledgement_of_2026_11_29_is_recorded_and_macos_stays_not_run(self):
        for fact in ("On 2026-11-29 the owner acknowledged this section and section 9 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) as evidence-labelled with `support_claim` none",
                     "requested one macOS Path B diagnostic round",
                     "The result is pending: macOS Path B remains NOT RUN until an owner-supplied receipt exists",
                     "It is not a support claim, not a release and not a decision about `install-skill`"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_the_provenance_bullet_no_longer_says_the_dependency_and_provenance_review_stays_open(self):
        self.assertNotIn("Dependency and provenance review, license selection and signing stay open", self.flat)
        # REL-2: old pin "The part of the license row that the owner deferred and signing stay open in [RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md)" -> the next one
        # (signing is an owner decision of 2026-12-05: no signing, the release is unsigned).
        self.assertNotIn("The part of the license row that the owner deferred and signing stay open", self.flat)
        for fact in ("The contribution policy of the license row (none is defined yet) stays open, and signing is an owner decision (no signing, the release is unsigned), in [RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md)",
                     "the dependency and provenance review (B1) is recorded there as an owner decision on an evidence review with limits, not a pass",
                     "Path B changes none of its rows"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_no_word_implies_support_a_recommendation_or_a_release(self):
        for word in ("recommend", "production-ready", "officially"):
            with self.subTest(word=word):
                self.assertNotIn(word, self.section.lower())
        self.assertIsNone(re.search(r"\b(is|are|was|were|now|fully)\s+(supported|released)\b", self.section, re.IGNORECASE))


if __name__ == "__main__":
    unittest.main()
