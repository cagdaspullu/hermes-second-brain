"""Hash guard of the packaged skill text (WV2-3): adapter file == package mirror == constant. Standard library only."""

import hashlib
import os
import re
import stat
import unittest

from hermes_second_brain.domain import skill_install as rules

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
ADAPTER_FILE = os.path.join(REPO_ROOT, "adapters", "hermes", "skills", "second-brain", "SKILL.md")
MIRROR_DIR = os.path.join(REPO_ROOT, "src", "hermes_second_brain", "skill_data")
MIRROR_FILE = os.path.join(MIRROR_DIR, "SKILL.md")
MIRROR_INIT = os.path.join(MIRROR_DIR, "__init__.py")
DOMAIN_SOURCE = os.path.join(REPO_ROOT, "src", "hermes_second_brain", "domain", "skill_install.py")
OLD_BUNDLE_SKILL_SHA256 = "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d"
EDIT_RULE = (
    "Edit rule for the skill text, three steps: (1) edit adapters/hermes/skills/second-brain/SKILL.md, "
    "(2) copy it byte for byte to src/hermes_second_brain/skill_data/SKILL.md, "
    "(3) update SKILL_SHA256 in src/hermes_second_brain/domain/skill_install.py."
)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_file(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def guard_skill_triple(adapter_bytes, mirror_bytes, constant):
    """Raise AssertionError (naming the three-step edit rule) unless adapter file, package copy and constant agree."""
    problems = []
    if adapter_bytes != mirror_bytes:
        problems.append("the package copy differs from the adapter file")
    if hashlib.sha256(adapter_bytes).hexdigest() != constant:
        problems.append("sha256 of the adapter file differs from SKILL_SHA256")
    if hashlib.sha256(mirror_bytes).hexdigest() != constant:
        problems.append("sha256 of the package copy differs from SKILL_SHA256")
    if problems:
        raise AssertionError("; ".join(problems) + ". " + EDIT_RULE)


class SkillMirrorTest(unittest.TestCase):
    def test_adapter_file_package_copy_and_constant_agree(self):
        guard_skill_triple(read_bytes(ADAPTER_FILE), read_bytes(MIRROR_FILE), rules.SKILL_SHA256)

    def test_adapter_file_and_package_copy_are_byte_equal(self):
        self.assertEqual(read_bytes(ADAPTER_FILE), read_bytes(MIRROR_FILE), EDIT_RULE)

    def test_adapter_file_hash_equals_the_constant(self):
        self.assertEqual(sha256_file(ADAPTER_FILE), rules.SKILL_SHA256, EDIT_RULE)

    def test_package_copy_hash_equals_the_constant(self):
        self.assertEqual(sha256_file(MIRROR_FILE), rules.SKILL_SHA256, EDIT_RULE)

    def test_the_text_is_unchanged_from_the_old_bundle(self):
        self.assertEqual(rules.SKILL_SHA256, OLD_BUNDLE_SKILL_SHA256)

    def test_the_constant_is_one_literal_on_one_line_a_regex_can_read(self):
        with open(DOMAIN_SOURCE, encoding="utf-8") as source:
            found = re.findall(r'^SKILL_SHA256 = "([0-9a-f]{64})"$', source.read(), re.MULTILINE)

        self.assertEqual(found, [rules.SKILL_SHA256])

    def test_the_package_copy_is_a_regular_file_and_not_a_link(self):
        status = os.lstat(MIRROR_FILE)

        self.assertTrue(stat.S_ISREG(status.st_mode))
        self.assertFalse(stat.S_ISLNK(status.st_mode))

    def test_the_package_directory_is_a_plain_directory(self):
        self.assertTrue(stat.S_ISDIR(os.lstat(MIRROR_DIR).st_mode))

    def test_the_package_init_is_an_empty_regular_file(self):
        status = os.lstat(MIRROR_INIT)

        self.assertTrue(stat.S_ISREG(status.st_mode))
        self.assertEqual(status.st_size, 0)

    def test_the_package_copy_is_within_the_size_bound(self):
        self.assertLessEqual(os.lstat(MIRROR_FILE).st_size, rules.SKILL_MAX_BYTES)


class GuardFailureMessageTest(unittest.TestCase):
    """The guard is not vacuous: every kind of disagreement fails, and the message tells the three edit steps."""

    ORIGINAL = b"skill text\n"
    CHANGED = b"skill text!\n"
    CONSTANT = hashlib.sha256(ORIGINAL).hexdigest()

    def failure(self, adapter, mirror, constant):
        with self.assertRaises(AssertionError) as caught:
            guard_skill_triple(adapter, mirror, constant)
        return str(caught.exception)

    def test_agreeing_triple_passes(self):
        guard_skill_triple(self.ORIGINAL, self.ORIGINAL, self.CONSTANT)

    def test_a_changed_mirror_fails(self):
        self.assertIn("package copy differs", self.failure(self.ORIGINAL, self.CHANGED, self.CONSTANT))

    def test_a_changed_adapter_file_fails(self):
        self.assertIn("adapter file differs", self.failure(self.CHANGED, self.ORIGINAL, self.CONSTANT))

    def test_a_changed_constant_fails(self):
        self.assertIn("SKILL_SHA256", self.failure(self.ORIGINAL, self.ORIGINAL, "0" * 64))

    def test_the_message_names_the_three_steps_in_order(self):
        message = self.failure(self.CHANGED, self.ORIGINAL, self.CONSTANT)
        positions = [message.index(step) for step in ("(1) edit adapters/hermes/skills/second-brain/SKILL.md", "(2) copy it", "(3) update SKILL_SHA256")]

        self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()
