"""WV2-6: the licence statements of the current state, swept over README, docs and scripts (contract section 3).

The owner chose MIT. Statements that described the earlier state ("unlicensed", "licence undecided", "no licence has been
chosen") must be gone from the documents of the current state; history (recorded host receipts, the contract text that
quotes the old sentences, test vectors of the text scanner) keeps its words and is listed below with the reason.
Standard library only.
"""

import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STALE = re.compile(r"(?i)unlicensed|license is undecided|licen[sc]e.{0,40}undecided|no license has been chosen|not licensed|"
                   r"project is unlicensed|none chosen")
NO_LICENSE = re.compile(r"(?i)\bno licen[sc]e(?=\s*[(.;,]|\s*$)")
NEW_SENTENCE = ("The project is private; the MIT license text in the LICENSE file applies by the owner's choice, with no legal "
                "opinion; this is not a release.")
OLD_SENTENCE = "The project is private and " + "unlicensed; nothing here grants a license."
DOCS_WITH_THE_SENTENCE = ("INSTALLER_CONTRACT.md", "RECORDED_HOST_RESULTS.md", "RELEASE_BLOCKERS.md", "INSTALL.md",
                          "SUPPORT_MATRIX.md", "RELEASE_ARTIFACT.md", "PACKAGING_LIFECYCLE.md")
# Files where an old phrase may stay, with the reason. Everything else must be free of the phrases.
LEFT_AS_HISTORY = {
    "docs/lifecycle/WHEEL_V2_CONTRACT.md": "the contract quotes the old sentences as the text to be replaced",
    "docs/provenance/README.md": "describes what the provenance tools do not create; still true",
}
SWEPT_ROOTS = ("README.md", "docs", "scripts", "src", "installer", "adapters", "processing")


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def swept_files():
    for root in SWEPT_ROOTS:
        base = os.path.join(REPO_ROOT, root)
        if os.path.isfile(base):
            yield root, base
            continue
        for directory, _, files in os.walk(base):
            for name in sorted(files):
                if name.endswith((".md", ".py", ".toml", ".txt")) and "__pycache__" not in directory:
                    path = os.path.join(directory, name)
                    yield os.path.relpath(path, REPO_ROOT).replace(os.sep, "/"), path


class CurrentStateWordingTest(unittest.TestCase):
    def test_no_swept_file_calls_the_project_unlicensed_or_the_licence_undecided(self):
        found = []
        for relative, path in swept_files():
            if relative in LEFT_AS_HISTORY:
                continue
            for number, line in enumerate(read(path).splitlines(), start=1):
                if STALE.search(line) or NO_LICENSE.search(line):
                    found.append("%s:%d: %s" % (relative, number, line.strip()[:120]))

        self.assertEqual(found, [])

    def test_the_old_sentence_is_gone_from_docs_and_tests(self):
        found = []
        for relative, path in list(swept_files()) + [("tests/lifecycle/" + n, os.path.join(REPO_ROOT, "tests", "lifecycle", n))
                                                      for n in sorted(os.listdir(os.path.join(REPO_ROOT, "tests", "lifecycle")))
                                                      if n.endswith(".py")]:
            if relative in LEFT_AS_HISTORY:
                continue
            if OLD_SENTENCE in read(path):
                found.append(relative)

        self.assertEqual(found, [])

    def test_the_new_sentence_stands_in_every_lifecycle_document_that_had_the_old_one(self):
        for name in DOCS_WITH_THE_SENTENCE:
            with self.subTest(document=name):
                self.assertIn(NEW_SENTENCE, " ".join(read(os.path.join(REPO_ROOT, "docs", "lifecycle", name)).split()))

    def test_every_history_exception_is_a_real_file(self):
        for relative in LEFT_AS_HISTORY:
            with self.subTest(path=relative):
                self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, relative)))

    def test_the_wording_never_claims_a_legal_review_a_support_claim_or_a_release(self):
        for name in DOCS_WITH_THE_SENTENCE:
            text = " ".join(read(os.path.join(REPO_ROOT, "docs", "lifecycle", name)).split())
            with self.subTest(document=name):
                self.assertNotRegex(text, r"(?i)\b(legally (reviewed|approved|cleared)|licen[sc]e (review|approval) (was|is) done)\b")


class ArchitectureDecisionsDocTest(unittest.TestCase):
    def test_the_adapter_decision_no_longer_says_the_licence_is_undecided(self):
        text = read(os.path.join(REPO_ROOT, "docs", "ARCHITECTURE_DECISIONS.md"))

        self.assertNotIn("license undecided", text)
        self.assertIn("`license`/`author` (the skill file carries no licence or author field; the project licence is the MIT `LICENSE` file at the repository root)", text)


class ReleaseArtifactDocTest(unittest.TestCase):
    def setUp(self):
        self.text = " ".join(read(os.path.join(REPO_ROOT, "docs", "lifecycle", "RELEASE_ARTIFACT.md")).split())

    def test_the_status_reason_of_the_script_is_quoted(self):
        from lifecycle.release_bundle_support import load_script
        self.assertIn('with the reason "' + load_script().RELEASE_STATUS_REASON + '"', self.text)

    def test_the_wheel_row_names_the_licence_member_and_the_skill_data_file(self):
        for fragment in ("`hermes_second_brain/skill_data/SKILL.md`", "`<name>-<version>.dist-info/licenses/LICENSE`",
                         "the five dist-info files", "never config, state, tests or the installer"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.text)

    def test_the_recipe_stages_the_licence_and_the_build_refusals_are_listed(self):
        for fragment in ("`pyproject.toml`, `README.md`, `LICENSE` and `src/`", "`LICENSE_SHA256`", "differs from `adapters/hermes/skills/second-brain/SKILL.md`",
                         "no single `dist-info/licenses/LICENSE` member"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.text)

    def test_the_verify_section_describes_the_licence_the_skill_data_and_the_validator_with_its_limits(self):
        for fragment in ("exactly the one file `hermes_second_brain/skill_data/SKILL.md`", "`licenses/LICENSE`",
                         "equals the bundle's `SKILL.md`", "`SKILL_SHA256 = \"<64 hex>\"`", "metadata validator",
                         "The validator is not `twine check`", "does not render the README (readme_renderer)",
                         "does not know the PyPI classifier registry", "applies no PyPI server-side rule", "uploads nothing"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.text)

    def test_the_old_wheel_description_is_gone(self):
        self.assertNotIn("The unchanged pure wheel", self.text)
        self.assertNotIn("Contains only the package modules and the five dist-info files", self.text)


if __name__ == "__main__":
    unittest.main()
