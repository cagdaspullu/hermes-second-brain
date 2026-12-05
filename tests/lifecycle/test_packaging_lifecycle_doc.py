"""Doc contract for docs/lifecycle/PACKAGING_LIFECYCLE.md, docs/lifecycle/README.md and the P1 freeze baseline.

Only the standard library is used. The documents are located relative to this file, so a scratch copy of
`tests/` and `docs/lifecycle/` can be mutated to prove that a test notices the change.
"""

import hashlib
import os
import re
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(TESTS_DIR))
LIFECYCLE_DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
DOC_PATH = os.path.join(LIFECYCLE_DOCS, "PACKAGING_LIFECYCLE.md")
README_PATH = os.path.join(LIFECYCLE_DOCS, "README.md")
BASELINE_PATH = os.path.join(LIFECYCLE_DOCS, "P1_BASELINE.sha256")

BASELINE_FILE_COUNT = 163
NEW_WORK_PREFIXES = ("./docs/lifecycle/", "./installer/", "./tests/lifecycle/")
P3_PROCESSING_PREFIXES = ("./processing/", "./docs/processing/", "./tests/sbprocessing/")
PV_PROVENANCE_PREFIXES = ("./provenance/", "./docs/provenance/", "./tests/sbprovenance/")
ALLOWED_NEW_PREFIXES = NEW_WORK_PREFIXES + ("./scripts/",) + P3_PROCESSING_PREFIXES + PV_PROVENANCE_PREFIXES
# Wheel v2 (contract section 1): an exact-file allow-list, deliberately NOT a prefix, so no other file under src/ or at
# the repository root can appear. The two lists never overlap (tests/lifecycle/test_wv2_allowed_locations.py).
ALLOWED_NEW_FILES = (
    "./LICENSE",
    "./src/hermes_second_brain/domain/skill_install.py",
    "./src/hermes_second_brain/usecases/install_skill.py",
    "./src/hermes_second_brain/adapters/skill_package.py",
    "./src/hermes_second_brain/adapters/skill_directory.py",
    "./src/hermes_second_brain/skill_data/__init__.py",
    "./src/hermes_second_brain/skill_data/SKILL.md",
)

REQUIRED_HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. Decision D1-D10 (as amended)",
    "## 3. Package format",
    "## 4. Options considered and rejected",
    "## 5. Layout and ownership",
    "## 6. Lifecycle state diagram",
    "## 7. Compatibility rule",
    "## 8. Open items outside P2",
)

NON_CLAIM_SENTENCES = (
    "This document makes no platform support claim.",
    "This is not a public release.",
    "This is not a claim of P1 human acceptance.",
    "The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.",
)

PLANNED_DOCUMENTS = {
    "README.md": "P2.1",
    "PACKAGING_LIFECYCLE.md": "P2.1",
    "INSTALLER_CONTRACT.md": "P2.2",
    "RELEASE_ARTIFACT.md": "P2.4a",
    "RELEASE_BLOCKERS.md": "P2.4a",
    "LIFECYCLE_GATE.md": "P2.4b",
    "HOST_EVIDENCE_RUNBOOK_P2.md": "P2.4b",
    "INSTALL.md": "P2.4c",
    "SUPPORT_MATRIX.md": "P2.4c",
    "RECORDED_HOST_RESULTS.md": "P2.4c",
    "WHEEL_V2_CONTRACT.md": "WV2",
    "HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md": "WV2",
}


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def is_allowed_new_path(relative):
    """True for a new file under an allowed prefix or exactly one of the wheel v2 files."""
    return relative in ALLOWED_NEW_FILES or relative.startswith(ALLOWED_NEW_PREFIXES)


def section(text, heading):
    """Text of one `## ` section, from its heading to the next `## ` heading."""
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


def table_rows(markdown):
    """Cell lists of the pipe-table rows in `markdown` (header and separator rows included)."""
    rows = []
    for line in markdown.splitlines():
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


class DocumentStructureTest(unittest.TestCase):
    def test_required_headings_exist_in_order(self):
        found = re.findall(r"^## .+$", read(DOC_PATH), re.MULTILINE)

        self.assertEqual(found, list(REQUIRED_HEADINGS))

    def test_non_claim_sentences_exist_in_the_scope_section(self):
        scope = " ".join(section(read(DOC_PATH), REQUIRED_HEADINGS[0]).split())

        for sentence in NON_CLAIM_SENTENCES:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, scope)

    def test_names_no_hermes_home_path_as_a_default(self):
        text = read(DOC_PATH)

        for forbidden in ("~/.hermes", ".hermes/", "HERMES_HOME", "/home/hermes"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, text)
        self.assertIn("never looks for or defaults to any Hermes home", " ".join(text.split()))


class ReadmeIndexTest(unittest.TestCase):
    def test_index_lists_every_planned_lifecycle_document_with_its_owning_card(self):
        rows = {row[0].strip("`"): row for row in table_rows(read(README_PATH)) if row[0].strip("`").endswith(".md")}

        self.assertEqual(set(rows), set(PLANNED_DOCUMENTS))
        for name, card in PLANNED_DOCUMENTS.items():
            with self.subTest(document=name):
                self.assertEqual(rows[name][1], card)

    def test_status_is_exists_only_for_files_that_exist_and_planned_otherwise(self):
        rows = {row[0].strip("`"): row for row in table_rows(read(README_PATH)) if row[0].strip("`").endswith(".md")}

        for name, row in rows.items():
            expected = "exists" if os.path.isfile(os.path.join(LIFECYCLE_DOCS, name)) else "planned"
            with self.subTest(document=name):
                self.assertEqual(row[2], expected)

    def test_index_names_the_baseline_file_and_the_no_p1_edit_rule(self):
        text = " ".join(read(README_PATH).split())

        self.assertIn("P1_BASELINE.sha256", text)
        self.assertIn("sha256sum --quiet -c docs/lifecycle/P1_BASELINE.sha256", text)


def baseline_entries():
    entries = []
    for line in read(BASELINE_PATH).splitlines():
        digest, separator, path = line.partition("  ")
        entries.append((digest, path, separator))
    return entries


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


class P1FreezeBaselineTest(unittest.TestCase):
    def test_baseline_lists_exactly_163_well_formed_unique_files(self):
        entries = baseline_entries()

        self.assertEqual(len(entries), BASELINE_FILE_COUNT)
        self.assertEqual(len({path for _, path, _ in entries}), BASELINE_FILE_COUNT)
        for digest, path, separator in entries:
            with self.subTest(path=path):
                self.assertEqual(separator, "  ")
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertTrue(path.startswith("./"))

    def test_baseline_lists_nothing_from_the_new_p2_work(self):
        for _, path, _ in baseline_entries():
            with self.subTest(path=path):
                self.assertFalse(path.startswith(NEW_WORK_PREFIXES))

    def test_p1_baseline_unchanged(self):
        changed = []
        for digest, path, _ in baseline_entries():
            absolute = os.path.join(REPO_ROOT, path)
            if not os.path.isfile(absolute) or sha256_of(absolute) != digest:
                changed.append(path)

        self.assertEqual(changed, [], "P1 files changed or missing (P1 is frozen): " + ", ".join(changed))

    def test_every_file_outside_the_baseline_is_under_an_allowed_p2_location(self):
        listed = {path for _, path, _ in baseline_entries()}
        stray = []
        for directory, subdirectories, files in os.walk(REPO_ROOT):
            subdirectories[:] = [name for name in subdirectories if name not in (".git", "__pycache__")]
            for name in files:
                relative = "./" + os.path.relpath(os.path.join(directory, name), REPO_ROOT).replace(os.sep, "/")
                if relative in listed or relative == "./.git" or relative.endswith(".pyc"):
                    continue
                if not is_allowed_new_path(relative):
                    stray.append(relative)

        self.assertEqual(sorted(stray), [], "new files outside the allowed P2 locations: " + ", ".join(sorted(stray)))


CRASH_POINTS = (
    "after_lock", "after_version_built", "after_verify", "after_journal", "after_backup",
    "after_skill", "after_bin", "after_current", "after_manifest", "after_cleanup",
)
RESULT_VALUES = (
    "installed", "upgraded", "unchanged", "rolled_back", "uninstalled", "recovered", "dry_run", "drift",
    "refused", "failed",
)
EXIT_CODES = (0, 2, 3, 4, 5, 6)
ERROR_CODES = (
    "no_interpreter", "pip_missing", "pip_too_old", "bad_version_id", "orphan_version_dir", "drift_present",
    "lock_busy", "checksums_malformed", "skill_checksum_missing", "skill_args_incomplete",
)
REQUIRED_TERMS = {
    1: ("py3-none-any", "Requires-Python", ">=3.12", "second-brain-installer.pyz", "SKILL.md", "SHA256SUMS",
        "PROVENANCE.json", "venv --without-pip", "--no-index", "--no-deps", "--isolated", "--require-hashes",
        "pip>=22.3", "pip_missing", "pip_too_old", "no_interpreter", "never fetched"),
    2: ("immutable", "Action", "ports", "adapters", "fakes"),
    3: ("--prefix", "XDG_DATA_HOME", "~/.local/share/second-brain", "--bin-dir", "~/.local/bin", "--no-bin-link",
        "--skill-source", "--skill-dir", "bad_version_id", "0700", "first 12 hex",
        "never looks for or defaults to any Hermes home"),
    4: ("package-managed", "user-owned", "derived", "manifest", "schema_version", "preserved and reported"),
    5: ("install", "status", "rollback", "uninstall", "recover", "unchanged", "--dry-run", "--sha256",
        "--checksums", "drift_present", "orphan_version_dir", "skill_args_incomplete", "skill_checksum_missing",
        "checksums_malformed", "non-POSIX", "3.12"),
    6: ("flock", "lock_busy", "umask", "fsync", "process death", "power loss", "COMMIT", "FaultPlan",
        "ROLL BACK", "ROLL FORWARD") + CRASH_POINTS,
    7: ("rollback", "previous version", "refused"),
    8: ("uninstall", "preserved", "nothing to do"),
    9: ("schema_version", "bin_dir_not_on_path", "skill_installed_not_proof_of_host_loading") + RESULT_VALUES,
    10: ("argv", "shell=True", "timeout", "allow-list", "PIP_", "BaseException", "network", "__file__", "lstat"),
}


def decision_sections(text):
    """Map decision number -> text of its `### D<n> ` subsection inside section 2."""
    body = section(text, REQUIRED_HEADINGS[1])
    parts = re.split(r"^### D(\d+) ", body, flags=re.MULTILINE)
    return {int(parts[index]): parts[index + 1] for index in range(1, len(parts), 2)}


class DecisionSectionTest(unittest.TestCase):
    def test_every_decision_d1_to_d10_has_a_heading_in_order(self):
        body = section(read(DOC_PATH), REQUIRED_HEADINGS[1])

        self.assertEqual([int(number) for number in re.findall(r"^### D(\d+) ", body, re.MULTILINE)], list(range(1, 11)))

    def test_every_decision_states_why_and_its_evidence_label(self):
        for number, text in decision_sections(read(DOC_PATH)).items():
            with self.subTest(decision=number):
                self.assertRegex(text, r"(?m)^\*\*Why:\*\* \S")
                self.assertRegex(text, r"(?m)^\*\*Evidence:\*\* .*\b(D|V|NOT RUN)\b")

    def test_every_decision_states_its_binding_terms(self):
        sections = {number: " ".join(text.split()) for number, text in decision_sections(read(DOC_PATH)).items()}

        for number, terms in REQUIRED_TERMS.items():
            for term in terms:
                with self.subTest(decision=number, term=term):
                    self.assertIn(term, sections[number])

    def test_the_ten_crash_points_appear_in_protocol_order(self):
        d6 = decision_sections(read(DOC_PATH))[6]
        positions = [d6.index(name) for name in CRASH_POINTS]

        self.assertEqual(positions, sorted(positions))

    def test_the_exit_code_table_documents_each_code(self):
        d9 = decision_sections(read(DOC_PATH))[9]
        documented = [int(match) for match in re.findall(r"^\| (\d+) \|", d9, re.MULTILINE)]

        self.assertEqual(documented, list(EXIT_CODES))

    def test_the_refusal_error_codes_are_listed(self):
        d9 = decision_sections(read(DOC_PATH))[9]

        for code in ERROR_CODES:
            with self.subTest(code=code):
                self.assertIn("`%s`" % code, d9)


BUNDLE_FILES = (
    "hermes_second_brain-<version>-py3-none-any.whl", "hermes_second_brain-<version>.tar.gz",
    "second-brain-installer.pyz", "SKILL.md", "SHA256SUMS", "PROVENANCE.json",
)
REJECTED_OPTIONS = (
    "pip, pipx or uv only", "Remote one-line shell installer", "System package managers",
    "Vendoring a SQLite", "Editing a Hermes profile or config",
)
LAYOUT = (
    "<root>/", "<root>/manifest.json", "<root>/journal.json", "<root>/lock", "<root>/current", "<root>/versions/",
    "<root>/versions/<id>/", "<root>/versions/<id>/venv/", "<root>/backups/", "<root>/backups/<txn-id>/",
    "<root>/tmp/", "<root>/tmp/<txn-id>/", "<bin-dir>/second-brain", "<skill-dir>/second-brain/",
    "<skill-dir>/second-brain/SKILL.md",
)
OWNERSHIP_COLUMNS = [
    "path pattern", "owner class", "created by", "overwritten when", "removed when", "backup rule", "notes",
]
OWNERSHIP_ROWS = {
    "<root>/": "package-managed",
    "<root>/manifest.json": "package-managed",
    "<root>/journal.json": "package-managed",
    "<root>/lock": "package-managed",
    "<root>/current": "package-managed",
    "<root>/versions/": "package-managed",
    "<root>/versions/<id>/": "package-managed",
    "<root>/versions/<id>/venv/**": "package-managed",
    "<root>/versions/<id>/venv/**/__pycache__/": "derived",
    "<root>/backups/": "package-managed",
    "<root>/backups/<txn-id>/**": "package-managed",
    "<root>/tmp/": "package-managed",
    "<root>/tmp/<txn-id>/**": "package-managed",
    "<bin-dir>/second-brain": "package-managed",
    "<skill-dir>/second-brain/": "package-managed",
    "<skill-dir>/second-brain/SKILL.md": "package-managed",
    "$XDG_CONFIG_HOME/second-brain/**": "user-owned",
    "$XDG_STATE_HOME/second-brain/**": "user-owned",
    "<source-root>/**": "user-owned",
    "<any Hermes home>/**": "user-owned",
    "<skill-dir>/": "user-owned",
    "<bin-dir>/": "user-owned",
    "<root>/<unlisted entry>": "user-owned",
    "<any path not in the manifest>": "user-owned",
}
CRASH_DIAGRAM_TERMS = ("COMMIT", "ROLL BACK", "ROLL FORWARD", "install", "upgrade", "rollback", "uninstall", "recover")
OPEN_ITEMS = (
    "release", "license", "provenance review", "macOS arm64", "CPython 3.12", "CPython 3.13", "APFS",
    "F_FULLFSYNC", "NFS", "power loss", "/etc/pip.conf", "base interpreter",
)


def first_code_block(text):
    start = text.index("```\n") + 4
    return text[start: text.index("\n```", start)]


def normalized(pattern):
    return pattern[:-3] if pattern.endswith("/**") else pattern.rstrip("/") if pattern != "<root>/" else "<root>"


class PackageFormatTest(unittest.TestCase):
    def test_the_bundle_table_lists_exactly_the_six_files(self):
        rows = table_rows(section(read(DOC_PATH), REQUIRED_HEADINGS[2]))
        names = [row[0].strip("`") for row in rows[2:]]

        self.assertEqual(names, list(BUNDLE_FILES))

    def test_the_decision_and_the_format_section_say_six_files_and_the_sums_cover_five(self):
        text = " ".join(read(DOC_PATH).split())

        self.assertIn("The release bundle is one directory with exactly six files", text)
        self.assertIn("One directory with exactly these six files", text)
        self.assertIn("It covers the wheel, the sdist, the zipapp, `SKILL.md` and `PROVENANCE.json`, but not itself", text)
        for stale in ("exactly five files", "exactly these five files"):
            self.assertNotIn(stale, text)

    def test_the_sdist_row_says_what_it_is_and_that_the_installer_does_not_use_it(self):
        rows = table_rows(section(read(DOC_PATH), REQUIRED_HEADINGS[2]))
        row = " ".join(next(r for r in rows if r[0].strip("`") == "hermes_second_brain-<version>.tar.gz"))

        for fragment in ("source distribution", "PKG-INFO", "USTAR", "RELEASE_ARTIFACT.md", "installer does not read it"):
            self.assertIn(fragment, row)

    def test_the_format_section_states_wheel_zipapp_checksum_and_manifest_content(self):
        text = " ".join(section(read(DOC_PATH), REQUIRED_HEADINGS[2]).split())

        for term in (
            "Requires-Python >=3.12", "no `Requires-Dist`", "not part of the wheel", "beside the zipapp",
            "two spaces", "bare name", "sorted bytewise", "not itself", "private-blocked",
            "kind", "sha256", "link target", "mode", "absolute path", "previous version id", "schema_version",
            "INSTALLER_CONTRACT.md",
        ):
            with self.subTest(term=term):
                self.assertIn(term, text)


class RejectedOptionsTest(unittest.TestCase):
    def test_every_rejected_option_has_a_heading_and_a_reason(self):
        body = section(read(DOC_PATH), REQUIRED_HEADINGS[3])
        parts = re.split(r"^### ", body, flags=re.MULTILINE)[1:]

        self.assertEqual([part.splitlines()[0] for part in parts], list(REJECTED_OPTIONS))
        for part in parts:
            with self.subTest(option=part.splitlines()[0]):
                self.assertRegex(part, r"(?m)^\*\*Rejected because:\*\* \S")


class OwnershipTableTest(unittest.TestCase):
    def setUp(self):
        self.text = section(read(DOC_PATH), REQUIRED_HEADINGS[4])
        rows = table_rows(self.text)
        self.header = rows[0]
        self.rows = {row[0].strip("`"): row for row in rows[2:]}

    def test_the_table_has_the_seven_required_columns(self):
        self.assertEqual(self.header, OWNERSHIP_COLUMNS)

    def test_the_table_has_exactly_the_expected_rows_with_their_owner_class(self):
        self.assertEqual({pattern: row[1] for pattern, row in self.rows.items()}, OWNERSHIP_ROWS)

    def test_every_cell_is_filled(self):
        for pattern, row in self.rows.items():
            with self.subTest(row=pattern):
                self.assertEqual(len(row), len(OWNERSHIP_COLUMNS))
                self.assertTrue(all(cell for cell in row))

    def test_the_layout_list_is_exactly_the_d3_layout(self):
        block = first_code_block(self.text)

        self.assertEqual([line.split()[0] for line in block.splitlines() if line.strip()], list(LAYOUT))

    def test_every_layout_path_is_covered_by_a_package_managed_row(self):
        covered = {normalized(pattern) for pattern, row in self.rows.items() if row[1] == "package-managed"}

        for path in LAYOUT:
            with self.subTest(path=path):
                self.assertIn(normalized(path), covered)

    def test_user_owned_rows_are_never_created_overwritten_or_removed_by_the_installer(self):
        for pattern, row in self.rows.items():
            if row[1] != "user-owned":
                continue
            with self.subTest(row=pattern):
                self.assertTrue(row[2].startswith("user"), row[2])
                self.assertEqual(row[3], "never")
                self.assertEqual(row[4], "never")
                self.assertTrue(row[5].startswith("none"), row[5])

    def test_the_default_locations_of_the_user_owned_config_and_state_are_documented(self):
        for default in ("~/.config/second-brain", "~/.local/state/second-brain", "config.toml"):
            with self.subTest(default=default):
                self.assertIn(default, self.rows["$XDG_CONFIG_HOME/second-brain/**"][6] + self.rows["$XDG_STATE_HOME/second-brain/**"][6])

    def test_the_transient_and_link_rows_state_their_rules(self):
        expectations = {
            "<root>/tmp/<txn-id>/**": ("not in the manifest", "transient"),
            "<root>/lock": ("flock",),
            "<root>/current": ("relative symlink", "readlink"),
            "<bin-dir>/second-brain": ("no-clobber", "--no-bin-link"),
            "<skill-dir>/second-brain/SKILL.md": ("--skill-source", "skill_installed_not_proof_of_host_loading"),
        }

        for pattern, terms in expectations.items():
            for term in terms:
                with self.subTest(row=pattern, term=term):
                    self.assertIn(term, self.rows[pattern][6])

    def test_the_section_states_the_match_rule_for_overwrite_and_removal(self):
        text = " ".join(self.text.split())

        self.assertIn("in the manifest and still matches", text)
        self.assertIn("preserved and reported", text)


class StateDiagramTest(unittest.TestCase):
    def test_the_diagram_shows_commit_recovery_and_every_crash_point_in_order(self):
        diagram = first_code_block(section(read(DOC_PATH), REQUIRED_HEADINGS[5]))

        for term in CRASH_DIAGRAM_TERMS:
            with self.subTest(term=term):
                self.assertIn(term, diagram)
        positions = [diagram.index(name) for name in CRASH_POINTS]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(diagram.index("after_current"), diagram.index("COMMIT"))
        self.assertLess(diagram.index("COMMIT"), diagram.index("after_manifest"))


PATH_B_RECEIPTS = (
    "PB-L-v1-pip-cp3.14.9", "PB-L-v1-pip-cp3.12.3", "PB-L-v1-pipx-notrun", "PB-L-v1-uv-cp3.14.9", "PB-L-v1-uv-cp3.12.3",
)


class PathBWordingTest(unittest.TestCase):
    """D1 and the lifecycle index describe Path B (pip, pipx, uv) as documented and evidence-labelled, not as a managed lifecycle."""

    def test_d1_and_the_rejected_option_point_at_path_b_with_its_receipts_and_say_what_it_lacks(self):
        d1 = " ".join(decision_sections(read(DOC_PATH))[1].split())
        rejected = " ".join(section(read(DOC_PATH), REQUIRED_HEADINGS[3]).split())
        rejected = rejected[rejected.index("### pip, pipx or uv only"):rejected.index("### Remote one-line shell installer")]

        for label, text in (("D1", d1), ("rejected option", rejected)):
            for fact in ("Path B", "INSTALL.md", "section 15", "section 9 of RECORDED_HOST_RESULTS.md", "no manifest", "no rollback target",
                         "no ownership rule", "not the managed lifecycle") + PATH_B_RECEIPTS:
                with self.subTest(part=label, fact=fact):
                    self.assertIn(fact, text)
        self.assertIn("decisions D1-D10 of the installer are unchanged", d1)
        self.assertIn("(D1)", rejected)

    def test_the_old_optional_manual_way_sentence_is_gone_and_the_why_of_the_managed_installer_stays(self):
        text = " ".join(read(DOC_PATH).split())

        self.assertNotIn("stay optional manual ways", text)
        self.assertNotIn("remain a documented manual way", text)
        self.assertIn("**Why:** zero runtime dependencies, one artifact for every host, an isolated interpreter environment per version "
                      "that can be kept as a rollback target, and no network at install time.", text)

    def test_the_index_has_one_paragraph_about_path_b_and_no_new_table_row(self):
        text = " ".join(read(README_PATH).split())
        rows = {row[0].strip("`") for row in table_rows(read(README_PATH)) if row[0].strip("`").endswith(".md")}

        for fact in ("Path B", "section 15 of [INSTALL.md](INSTALL.md)", "section 9 of [RECORDED_HOST_RESULTS.md](RECORDED_HOST_RESULTS.md)",
                     "section 9 of [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md)", "no manifest, no rollback target, no drift detection and no ownership rule",
                     "Path A is unchanged"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)
        self.assertEqual(rows, set(PLANNED_DOCUMENTS))


class CompatibilityAndOpenItemsTest(unittest.TestCase):
    def test_package_installed_and_host_loaded_are_separate_facts(self):
        text = " ".join(section(read(DOC_PATH), REQUIRED_HEADINGS[6]).split())

        self.assertIn('"package installed" and "host loaded the skill" are separate facts', text)
        self.assertIn("The installer proves only the first", text)
        self.assertIn("skill_installed_not_proof_of_host_loading", text)

    def test_open_items_are_listed_as_not_run_or_outside_p2(self):
        text = " ".join(section(read(DOC_PATH), REQUIRED_HEADINGS[7]).split())

        for item in OPEN_ITEMS:
            with self.subTest(item=item):
                self.assertIn(item, text)
        self.assertGreaterEqual(text.count("NOT RUN"), 5)
        self.assertIn("until a receipt exists", text)


if __name__ == "__main__":
    unittest.main()
