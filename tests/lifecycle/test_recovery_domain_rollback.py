"""The rollback result (R8) and the rollback plan. Pure unit tests."""

import dataclasses
import unittest

from sb_installer.domain.manifest import Entry, SkillOption
from sb_installer.domain.rollback import build_rollback_manifest, build_rollback_plan, retained_version_agrees

from lifecycle.test_installer_domain_manifest import ID, OLD, ROOT, SHA, SHA2, sample_entries, sample_manifest

SKILL_DIR = "/skills"
SKILL_FILE = "/skills/second-brain/SKILL.md"


def previous_manifest():
    """The manifest as it was before the upgrade: OLD current, an older version still retained next to it."""
    entries = sample_entries(OLD) + tuple(e for e in sample_entries("0.0.8-cccccccccccc") if e.path != "current")
    entries += (Entry("/b/second-brain", "symlink", target=ROOT + "/current/venv/bin/second-brain"),
                Entry(SKILL_DIR + "/second-brain", "dir", "0755"), Entry(SKILL_FILE, "file", "0644", sha256=SHA))
    return sample_manifest(version_id=OLD, previous_id="0.0.8-cccccccccccc", package_version="0.0.9", wheel_sha256=SHA2,
                           skill=SkillOption(SKILL_DIR, SHA, True), entries=entries)


def current_manifest():
    """After the upgrade: ID is current, OLD is the retained previous version."""
    entries = sample_entries(ID) + tuple(e for e in sample_entries(OLD) if e.path != "current")
    entries += (Entry("/b/second-brain", "symlink", target=ROOT + "/current/venv/bin/second-brain"),
                Entry(SKILL_DIR + "/second-brain", "dir", "0755"), Entry(SKILL_FILE, "file", "0644", sha256=SHA2))
    return sample_manifest(version_id=ID, previous_id=OLD, skill=SkillOption(SKILL_DIR, SHA2, True), entries=entries)


class RollbackManifestTest(unittest.TestCase):
    def setUp(self):
        self.result = build_rollback_manifest(previous_manifest())

    def test_the_old_version_is_current_and_nothing_is_previous(self):
        self.assertEqual((self.result.version_id, self.result.previous_id), (OLD, None))

    def test_the_version_pruned_by_the_upgrade_is_not_listed_any_more(self):
        self.assertFalse([e for e in self.result.entries if "0.0.8-cccccccccccc" in e.path])

    def test_it_lists_the_old_version_current_and_the_external_entries_as_they_were(self):
        paths = {e.path for e in self.result.entries}
        expected = {e.path for e in previous_manifest().entries if "0.0.8-cccccccccccc" not in e.path}

        self.assertEqual(paths, expected)
        self.assertIn("current", paths)
        self.assertIn(SKILL_FILE, paths)

    def test_package_fields_are_those_of_the_old_install(self):
        self.assertEqual((self.result.package_version, self.result.wheel_sha256), ("0.0.9", SHA2))
        self.assertEqual(self.result.skill, SkillOption(SKILL_DIR, SHA, True))

    def test_the_input_is_not_modified(self):
        self.assertEqual(previous_manifest().previous_id, "0.0.8-cccccccccccc")


class RetainedVersionAgreementTest(unittest.TestCase):
    def test_equal_when_both_manifests_list_the_same_entries_for_the_retained_version(self):
        self.assertTrue(retained_version_agrees(current_manifest(), previous_manifest()))

    def test_different_when_one_hash_differs(self):
        current = current_manifest()
        changed = tuple(dataclasses.replace(e, sha256="f" * 64) if e.path.endswith("pyvenv.cfg") and OLD in e.path else e for e in current.entries)

        self.assertFalse(retained_version_agrees(dataclasses.replace(current, entries=changed), previous_manifest()))

    def test_different_when_an_entry_is_missing(self):
        current = current_manifest()
        fewer = tuple(e for e in current.entries if not e.path.endswith("pyvenv.cfg") or OLD not in e.path)

        self.assertFalse(retained_version_agrees(dataclasses.replace(current, entries=fewer), previous_manifest()))

    def test_different_when_the_previous_manifest_is_not_the_retained_version(self):
        self.assertFalse(retained_version_agrees(current_manifest(), dataclasses.replace(previous_manifest(), version_id="0.0.1-dddddddddddd")))


class RollbackPlanTest(unittest.TestCase):
    def ops(self, **overrides):
        values = dict(root=ROOT, from_id=ID, to_id=OLD, skill_file=None, skill_action=None, skill_dir=None, remove_bin=None)
        values.update(overrides)
        return [(a.op, a.path) for a in build_rollback_plan(**values)]

    def test_minimal_rollback_locks_swaps_current_commits_and_prunes(self):
        self.assertEqual(self.ops(), [("acquire_lock", ROOT + "/lock"), ("swap_current", ROOT + "/current"),
                                      ("write_manifest", ROOT + "/manifest.json"), ("prune_version", f"{ROOT}/versions/{ID}")])

    def test_skill_bin_and_dir_steps_come_between_the_lock_and_the_swap_in_the_protocol_order(self):
        ops = self.ops(skill_file=SKILL_FILE, skill_action="remove_skill", skill_dir=SKILL_DIR + "/second-brain", remove_bin="/b/second-brain")

        self.assertEqual([op for op, _ in ops], ["acquire_lock", "remove_skill", "remove_dir", "remove_bin", "swap_current", "write_manifest",
                                                 "prune_version"])

    def test_restoring_a_skill_file_does_not_remove_its_directory(self):
        ops = self.ops(skill_file=SKILL_FILE, skill_action="restore_skill")

        self.assertEqual([op for op, _ in ops][1], "restore_skill")
        self.assertNotIn("remove_dir", [op for op, _ in ops])


if __name__ == "__main__":
    unittest.main()
