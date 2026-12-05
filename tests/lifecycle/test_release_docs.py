"""Doc contract for docs/lifecycle/RELEASE_ARTIFACT.md and docs/lifecycle/RELEASE_BLOCKERS.md (P2.4a).

Standard library only. The documents are located relative to this file. The commands printed in the artifact document
are parsed with the script's own argument parser, so a documented command that the script would refuse fails here.
"""

import json
import os
import re
import shlex
import unittest

from lifecycle.release_bundle_support import REPO_ROOT, load_script, real_bundle

rb = load_script()
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
ARTIFACT_PATH = os.path.join(DOCS, "RELEASE_ARTIFACT.md")
BLOCKERS_PATH = os.path.join(DOCS, "RELEASE_BLOCKERS.md")
TESTS_DIR = os.path.join(REPO_ROOT, "tests")

ARTIFACT_HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. Bundle contents",
    "## 3. Build",
    "## 4. Verify",
    "## 5. Checksum verification",
    "## 6. What PROVENANCE.json proves and does not prove",
    "## 7. Reproducibility statement",
    "## 8. Private and unsigned",
    "## 9. Not run and open items",
    "## 10. What the bundle proves and does not prove",
)
BLOCKERS_HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. What blocks a public release",
    "## 3. Verified by this card",
)
NON_CLAIMS = (
    "This document makes no platform support claim.",
    "This is not a public release.",
    "This is not a claim of P1 human acceptance.",
    "The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal opinion; this is not a release.",
)
BLOCK_STATUSES = {"BLOCKED", "NOT DONE", "NOT RUN", "PARTIAL", "FAIL", "OWNER-ACCEPTED"}
OWNER_CATEGORIES = {"human decision", "later phase"}
REQUIRED_BLOCKER_TOPICS = (
    "dependency", "provenance", "license", "contribution policy", "signing", "macOS arm64", "CPython 3.12", "CPython 3.13",
    "security-boundary", "docs labelling", "P1", "P2",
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


def fenced_commands(markdown):
    commands = []
    for block in re.findall(r"```(?:\w*)\n(.*?)```", markdown, re.DOTALL):
        commands.extend(line.strip() for line in block.splitlines() if line.strip() and not line.startswith("#"))
    return commands


class ArtifactDocStructureTest(unittest.TestCase):
    def setUp(self):
        self.text = read(ARTIFACT_PATH)

    def test_required_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^## .+$", self.text, re.MULTILINE), list(ARTIFACT_HEADINGS))

    def test_non_claims_and_private_unsigned_status_are_in_the_scope_section(self):
        scope = squeeze(section(self.text, ARTIFACT_HEADINGS[0]))

        for sentence in NON_CLAIMS:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, scope)
        self.assertIn("private-blocked", scope)
        self.assertIn("unsigned", scope)

    def test_no_host_specific_or_hermes_home_paths(self):
        for forbidden in ("/home/hermes", "~/.hermes", ".hermes/", "HERMES_HOME", "/agent-output"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.text)


class ArtifactDocContentTest(unittest.TestCase):
    def setUp(self):
        self.text = read(ARTIFACT_PATH)

    def test_contents_section_names_the_six_files(self):
        contents = section(self.text, ARTIFACT_HEADINGS[1])

        for name in ("hermes_second_brain-<version>-py3-none-any.whl", "hermes_second_brain-<version>.tar.gz",
                     "second-brain-installer.pyz", "SKILL.md", "SHA256SUMS", "PROVENANCE.json"):
            with self.subTest(name=name):
                self.assertIn(name, contents)
        self.assertIn("exactly six files", contents)
        self.assertIn("`sdist`", contents)

    def test_no_current_state_text_still_says_five_files(self):
        flat = squeeze(self.text)

        for stale in ("exactly five", "five expected files", "the five files are consistent", "schema_version 1"):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, flat)

    def test_the_sdist_section_names_the_allow_list_the_format_and_the_reasons(self):
        sdist = squeeze(section(self.text, ARTIFACT_HEADINGS[1]))
        sdist = sdist[sdist.index("### 2.1 The sdist"):]

        for fragment in ("hermes_second_brain-<version>.tar.gz", "PEP 625", "PKG-INFO", "byte for byte", "LICENSE", "README.md",
                         "pyproject.toml", "src/hermes_second_brain/**/*.py", "src/hermes_second_brain/skill_data/SKILL.md",
                         "regular files only", "sorted bytewise", "uid and gid 0", "mode 0644", "SOURCE_DATE_EPOCH",
                         "USTAR", "ustar\\x0000", "GNU", "PAX", "extended header", "stored blocks", "compresslevel",
                         "cross-toolchain", "not tested"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, sdist)

    def test_the_sdist_section_says_the_gzip_test_asserts_the_writers_layout_not_the_librarys(self):
        sdist = squeeze(section(self.text, ARTIFACT_HEADINGS[1]))
        sdist = sdist[sdist.index("### 2.1 The sdist"):]

        for fragment in ("test_the_bytes_do_not_depend_on_how_zlib_splits_stored_blocks", "CPython 3.12 / zlib 1.3",
                         "CPython 3.14.9 / zlib 1.3.2", "equal bytes for both chunkings", "the writer's own block layout",
                         "not the library's behaviour", "do not depend on either"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, sdist)

    def test_the_sdist_section_says_why_tests_are_not_in_it_and_names_the_denylist(self):
        sdist = squeeze(section(self.text, ARTIFACT_HEADINGS[1]))
        sdist = sdist[sdist.index("### 2.1 The sdist"):]

        self.assertIn("`tests/` is not in the sdist", sdist)
        self.assertIn("owner", sdist)
        for name in ("docs/", "scripts/", "installer/", "adapters/", "processing/", "provenance/", ".worktrees", ".git", "setup.cfg",
                     "*.egg-info", "host paths", "e-mail"):
            with self.subTest(name=name):
                self.assertIn(name, sdist)

    def test_the_doc_says_gnu_was_ruled_out_for_the_pypi_magic_and_names_the_ruling(self):
        flat = squeeze(self.text)

        self.assertIn("PyPI requires the tar header magic", flat)
        self.assertIn("GNU is slated for a warning and then rejection", flat)
        self.assertIn("t_ff0f07d1", flat)
        self.assertEqual(rb.SDIST_TAR_MAGIC, b"ustar\x0000")

    def test_the_verify_section_lists_the_sdist_rules_and_the_rebuild_command_is_not_part_of_verify(self):
        verify = squeeze(section(self.text, ARTIFACT_HEADINGS[3]))

        for fragment in ("exactly the six expected files", "opens the sdist with `tarfile` without extracting",
                         "canonical form", "rebuilds the archive bytes", "PKG-INFO` equal to the wheel's METADATA",
                         "gzip header", "file name", "check-sdist-rebuild", "informational", "not part of `verify`",
                         "the metadata validator also runs on PKG-INFO", "does not render the README"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, verify)

    def test_the_rebuild_command_warns_that_it_runs_package_code_and_verify_does_not(self):
        verify = squeeze(section(self.text, ARTIFACT_HEADINGS[3]))

        self.assertIn("It runs the setuptools build on the content of the sdist, which can execute code from the package sources, "
                      "so run it only on a bundle you built or trust; `verify` is the command that runs nothing.", verify)
        self.assertIn("refuses to build unless the `[build-system]` table of the unpacked `pyproject.toml` is exactly", verify)

    def test_the_checksum_section_says_the_sums_cover_five_files(self):
        checksum = squeeze(section(self.text, ARTIFACT_HEADINGS[4]))

        self.assertIn("covers the wheel, the sdist, the zipapp, `SKILL.md` and `PROVENANCE.json`", checksum)

    def test_the_provenance_section_documents_schema_2_roles_and_flags(self):
        explained = squeeze(section(self.text, ARTIFACT_HEADINGS[5]))

        for fragment in ("schema_version 2", "wheel, sdist, zipapp, skill", "`sdist_sha256_identical`",
                         "true only when the wheel, the sdist and the zipapp were all identical"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, explained)

    def test_the_reproducibility_statement_covers_the_sdist_and_keeps_the_untested_cross_toolchain_limit(self):
        statement = squeeze(section(self.text, ARTIFACT_HEADINGS[6]))

        for fragment in ("a byte-identical sdist", "cross-toolchain equality of the sdist is not tested",
                         "the wheel rebuilt from the sdist"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, statement)

    def test_documented_commands_parse_with_the_scripts_own_parser(self):
        commands = [shlex.split(line) for line in fenced_commands(self.text) if line_starts_script(line)]

        self.assertGreaterEqual(len(commands), 3)
        verbs = set()
        for argv in commands:
            with self.subTest(command=" ".join(argv)):
                arguments = rb.build_parser().parse_args(argv[2:])
                verbs.add(arguments.command)
                if arguments.command == "build":
                    self.assertEqual(rb.parse_epoch(arguments.source_date_epoch), 1700000000)
        self.assertEqual(verbs, {"build", "verify", "check-sdist-rebuild"})

    def test_checksum_commands_for_linux_and_macos_and_the_macos_label(self):
        checksum = squeeze(section(self.text, ARTIFACT_HEADINGS[4]))

        self.assertIn("sha256sum -c SHA256SUMS", checksum)
        self.assertIn("shasum -a 256 -c SHA256SUMS", checksum)
        self.assertIn("NOT RUN", checksum)
        self.assertRegex(checksum, r"shasum -a 256 -c SHA256SUMS[^.]*not exercised|not exercised[^.]*shasum")

    def test_the_macos_checksum_command_ran_once_in_the_owner_supplied_path_b_run_and_nowhere_else(self):
        # card t_aecb1b3e: one owner-supplied macOS Path B run (not reproduced by any agent) ran it on the wheel v2 bundle; 5 files OK
        checksum = squeeze(section(self.text, ARTIFACT_HEADINGS[4]))
        not_run = squeeze(section(self.text, ARTIFACT_HEADINGS[8]))

        for fragment in ("not exercised on any host except once, in the owner-supplied macOS Path B run", "PB-M-v2-pip-cp3.13.5",
                         "not reproduced by any agent", "5 files OK", "On any other macOS host it is NOT RUN"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, checksum)
        for fragment in ("the owner ran the staged Path B kit on 2026-12-05", "a build and a verify of a bundle on macOS for the wheel v2 are NOT RUN",
                         "on any other macOS host", "only one owner-supplied Path B row exists for the wheel v2", "Path A is NOT RUN there"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, squeeze(self.text))
        self.assertNotIn("a macOS kit is staged and has not been run", squeeze(self.text))
        self.assertIn("NOT RUN", not_run)

    def test_exit_codes_and_the_ignore_requires_python_rule_are_documented(self):
        flat = squeeze(self.text).lower()

        for fragment in ("exit status 0", "exit status 1", "exit status 2", "--ignore-requires-python",
                         "build_python_meets_requires", "SOURCE_DATE_EPOCH", "umask 022"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment.lower(), flat)

    def test_every_provenance_key_is_explained_in_the_provenance_section(self):
        with open(os.path.join(real_bundle(), "PROVENANCE.json"), encoding="utf-8") as stream:
            record = json.load(stream)
        explained = section(self.text, ARTIFACT_HEADINGS[5])

        for key in record:
            with self.subTest(key=key):
                self.assertIn("`%s`" % key, explained)
        self.assertIn("does not prove", explained)
        for claim in rb.NON_CLAIMS:
            with self.subTest(claim=claim):
                self.assertIn(claim, squeeze(self.text))

    def test_reproducibility_statement_states_conditions_and_what_is_not_claimed(self):
        statement = squeeze(section(self.text, ARTIFACT_HEADINGS[6])).lower()

        for fragment in ("same toolchain", "same builder", "two clean copies", "CPython 3.11.18", "setuptools 79.0.1",
                         "wheel 0.46.3", "pip 24.0", "not claimed", "cross-host", "cross-toolchain", "zlib",
                         "is not the P1 host-handshake wheel", "3d5b472a"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment.lower(), statement)

    def test_the_doc_pins_no_sandbox_hash_of_a_bundle_file(self):
        with open(os.path.join(real_bundle(), "SHA256SUMS"), encoding="utf-8") as stream:
            digests = [line.split("  ")[0] for line in stream.read().splitlines()]

        # WV2-14, REL-5: section 2.0 (the wheel v3 / README bundle, current) and 2.0a (the wheel v2 bundle, history) name the six hashes on purpose, labelled as built by the sandbox toolchain; they
        # must not appear anywhere else, and never as a claim about another build.
        start = self.text.index("### 2.0 The wheel v3 / README bundle (current)")
        end = self.text.index("### 2.1 ")
        labelled = self.text[start:end]
        outside = self.text[:start] + self.text[end:]
        for needle in ("sandbox CPython 3.11.18 toolchain", "private-blocked, not signed and not published", "old wheel"):
            with self.subTest(label=needle):
                self.assertIn(needle, labelled)
        for digest in digests:
            with self.subTest(digest=digest[:12]):
                self.assertNotIn(digest, outside)

    def test_open_items_no_longer_list_p1_p2_human_acceptance_as_open(self):
        not_run = squeeze(section(self.text, ARTIFACT_HEADINGS[8]))
        open_items = not_run[not_run.index("Open and owned elsewhere:"):]
        open_items = open_items[:open_items.index("none is done")]

        self.assertNotIn("human acceptance", open_items)

    def test_open_items_record_the_owner_acceptance_with_its_exact_scope(self):
        not_run = squeeze(section(self.text, ARTIFACT_HEADINGS[8]))

        for fragment in ("2026-11-28", "B12", "B13", "OWNER-ACCEPTED",
                         "phase accepted by the owner; not a support claim, not a release"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, not_run)
        self.assertIn("none is done", not_run)

    def test_open_items_record_the_owner_decisions_of_2026_11_29_without_closing_anything_else(self):
        not_run = squeeze(section(self.text, ARTIFACT_HEADINGS[8]))
        open_items = not_run[not_run.index("Open and owned elsewhere:"):]
        open_items = open_items[:open_items.index("none is done")]

        for fragment in ("2026-11-29", "B1", "B15", "OWNER-ACCEPTED", "closed as an evidence review with these limits",
                         "owner decision on an evidence review, not a pass, not a support claim and not a release"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, not_run)
        # REL-2: old pin "signing decision" in the open items -> removed from them (B3 is OWNER-ACCEPTED: no signing); the open items name B4, B9 and B14 instead.
        for fragment in ("final license and contribution policy", "no contribution policy (DCO or CLA) is defined yet",
                         "builder identity and epoch policy for the real release (B4:", "STILL OPEN until his own build receipt exists",
                         "the independent rebuild (B9; STILL OPEN until his receipt exists)",
                         "the publication channel and upload (B14; the owner pushes and uploads himself; STILL OPEN until his receipts exist)"):
            with self.subTest(still_open=fragment):
                self.assertIn(fragment, open_items)
        self.assertNotIn("signing decision", open_items)

    def test_open_items_record_the_owner_decisions_of_2026_12_05_without_claiming_a_signature_a_build_a_push_or_an_upload(self):
        not_run = squeeze(section(self.text, ARTIFACT_HEADINGS[8]))
        recorded = not_run[not_run.index("Recorded by the owner on 2026-12-05"):]

        for fragment in ("owner chat; rows B3, B4, B9, B10, B11 and B14 of `RELEASE_BLOCKERS.md`",
                         "B3 signing is OWNER-ACCEPTED as no signing (the release is unsigned)",
                         "B10 is OWNER-ACCEPTED as a risk acceptance without a non-author review (no independent review exists)",
                         "B11 is OWNER-ACCEPTED as README.md being the only user-facing document",
                         "the version 0.1.0 is confirmed by the owner",
                         "OWNER-ACCEPTED is an owner decision, not a pass, not a support claim and not a release",
                         "Nothing is signed, built by the owner, pushed or uploaded"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, recorded)
        for word in ("clean", "safe", "approved", "certified", "supported"):
            with self.subTest(word=word):
                self.assertIsNone(re.search(r"(?i)\b%s\b" % word, recorded))

    def test_not_run_section_lists_the_host_items(self):
        not_run = squeeze(section(self.text, ARTIFACT_HEADINGS[8]))

        for fragment in ("CPython >=3.12", "macOS", "shasum -a 256 -c", "signing", "RELEASE_BLOCKERS.md"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, not_run)


def line_starts_script(line):
    return line.startswith("python3 scripts/release_bundle.py")


class BlockersDocTest(unittest.TestCase):
    def setUp(self):
        self.text = read(BLOCKERS_PATH)
        self.blocker_rows = [row for row in table_rows(section(self.text, BLOCKERS_HEADINGS[1]))][1:]

    def test_required_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^## .+$", self.text, re.MULTILINE), list(BLOCKERS_HEADINGS))

    def test_scope_section_carries_the_non_claims_and_the_private_blocked_status(self):
        scope = squeeze(section(self.text, BLOCKERS_HEADINGS[0]))

        for sentence in NON_CLAIMS:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, scope)
        self.assertIn(rb.RELEASE_STATUS, scope)

    def test_every_blocker_row_is_blocked_not_done_or_not_run_with_an_owner_category(self):
        self.assertGreaterEqual(len(self.blocker_rows), 12)
        for row in self.blocker_rows:
            with self.subTest(row=row[0]):
                self.assertEqual(len(row), 5)
                self.assertIn(row[2], BLOCK_STATUSES)
                self.assertIn(row[3], OWNER_CATEGORIES)

    def test_no_blocker_row_is_done_and_the_word_done_appears_only_in_the_verified_section(self):
        for row in self.blocker_rows:
            self.assertNotIn("DONE", row[2].replace("NOT DONE", ""))
        before_verified = self.text[:self.text.index("\n" + BLOCKERS_HEADINGS[2])]
        self.assertNotRegex(before_verified.replace("NOT DONE", ""), r"\bDONE\b")

    def test_all_required_blocker_topics_are_present(self):
        flat = squeeze(" ".join(" ".join(row) for row in self.blocker_rows)).lower()

        for topic in REQUIRED_BLOCKER_TOPICS:
            with self.subTest(topic=topic):
                self.assertIn(topic.lower(), flat)

    def test_dependency_license_signing_rows_are_blocked_and_the_acceptance_rows_owner_accepted_and_human_owned(self):
        # B1 (dependency and provenance review) became OWNER-ACCEPTED on 2026-11-29 as an owner decision on an evidence review (card t_50e079ac);
        # signing (B3) is OWNER-ACCEPTED since the owner chat of 2026-12-05 (no signing; the release is unsigned; was BLOCKED, REL-2);
        # the license row (B2) is PARTIAL since the owner's MIT LICENSE file exists (WV2-6).
        for keyword, status in (("dependency", "OWNER-ACCEPTED"), ("license", "PARTIAL"), ("signing", "OWNER-ACCEPTED"),
                                ("human product acceptance of P1", "OWNER-ACCEPTED"), ("human product acceptance of P2", "OWNER-ACCEPTED"),
                                ("human acceptance of P3.1", "OWNER-ACCEPTED")):
            rows = [row for row in self.blocker_rows if keyword.lower() in row[1].lower()]
            with self.subTest(keyword=keyword):
                self.assertTrue(rows)
                for row in rows:
                    self.assertEqual((row[2], row[3]), (status, "human decision"))

    def test_platform_rows_stay_not_run_until_receipts_exist(self):
        # P2.4c: a Linux receipt now exists for CPython 3.12.3, so the CPython 3.12 row may be PARTIAL (test_release_blockers_matrix.py
        # ties each status to the recorded receipts); CPython 3.13 has no receipt and stays NOT RUN. macOS arm64 has two owner-supplied
        # runs (run 1 FAIL, the later run 2 PASS for one row), so its row says PARTIAL (never PASS, DONE or anything that reads as support);
        # the Linux CPython 3.12 row is judged without it.
        for keyword, allowed in (("macOS arm64", {"PARTIAL"}), ("CPython 3.12", {"NOT RUN", "PARTIAL"}), ("CPython 3.13", {"NOT RUN"})):
            rows = [row for row in self.blocker_rows if keyword.lower() in row[1].lower()
                    and (keyword == "macOS arm64" or "macos" not in row[1].lower())]
            with self.subTest(keyword=keyword):
                self.assertTrue(rows)
                for row in rows:
                    self.assertIn(row[2], allowed)

    def test_row_ids_are_unique_and_sequential(self):
        ids = [row[0] for row in self.blocker_rows]

        self.assertEqual(ids, ["B%d" % n for n in range(1, len(ids) + 1)])

    def test_verified_section_cites_only_existing_named_tests_and_never_a_review_item(self):
        verified = table_rows(section(self.text, BLOCKERS_HEADINGS[2]))[1:]
        sources = "\n".join(read(os.path.join(directory, name)) for directory, _, files in os.walk(os.path.join(TESTS_DIR, "lifecycle"))
                            for name in files if name.endswith(".py"))

        self.assertGreaterEqual(len(verified), 5)
        for row in verified:
            with self.subTest(row=row[0]):
                self.assertEqual(row[2], "DONE (sandbox)")
                tests = re.findall(r"`(test_[a-z0-9_]+)`", row[3])
                self.assertTrue(tests, "a verified row must name its test")
                for name in tests:
                    self.assertIn("def %s(" % name, sources)
                for forbidden in ("dependency", "license", "signing", "acceptance", "macos", "support"):
                    self.assertNotIn(forbidden, row[1].lower())


if __name__ == "__main__":
    unittest.main()
