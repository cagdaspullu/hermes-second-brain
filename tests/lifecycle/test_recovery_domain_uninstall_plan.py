"""The uninstall plan (R10): order of the removals and which optional ones appear. Pure unit tests."""

import unittest

from sb_installer.domain.uninstall import UninstallFacts, build_uninstall_plan

ROOT = "/r"
V1, V2 = "0.1.0-" + "a" * 12, "0.1.1-" + "b" * 12


def facts(**changes):
    values = dict(root=ROOT, bin_path="/b/second-brain", skill_file="/s/second-brain/SKILL.md", skill_dir="/s/second-brain", has_current=True,
                  version_ids=(V2, V1), remove_versions_dir=True, has_backups=True, has_tmp=True, remove_root=True)
    values.update(changes)
    return UninstallFacts(**values)


def ops(plan):
    return [(a.op, a.path) for a in plan]


class UninstallPlanTest(unittest.TestCase):
    def test_a_full_install_is_removed_in_the_documented_order(self):
        self.assertEqual(ops(build_uninstall_plan(facts())), [
            ("acquire_lock", "/r/lock"), ("remove_bin", "/b/second-brain"), ("remove_skill", "/s/second-brain/SKILL.md"),
            ("remove_dir", "/s/second-brain"), ("remove_current", "/r/current"), ("remove_version", f"/r/versions/{V2}"),
            ("remove_version", f"/r/versions/{V1}"), ("remove_dir", "/r/versions"), ("remove_manifest", "/r/manifest.json"),
            ("remove_backups", "/r/backups"),
            ("remove_tmp", "/r/tmp"), ("remove_lock", "/r/lock"), ("remove_root", "/r")])

    def test_steps_that_do_not_apply_are_left_out(self):
        plan = build_uninstall_plan(facts(bin_path=None, skill_file=None, skill_dir=None, has_current=False, version_ids=(V1,),
                                          remove_versions_dir=False, has_backups=False, has_tmp=False, remove_root=False))

        self.assertEqual(ops(plan), [("acquire_lock", "/r/lock"), ("remove_version", f"/r/versions/{V1}"), ("remove_manifest", "/r/manifest.json"),
                                     ("remove_lock", "/r/lock")])

    def test_the_commit_point_is_the_manifest_removal_and_it_comes_after_every_managed_item(self):
        names = [a.op for a in build_uninstall_plan(facts())]

        commit = names.index("remove_manifest")
        managed = [i for i, n in enumerate(names) if n in ("remove_bin", "remove_skill", "remove_current", "remove_version")]
        skeleton = [i for i, n in enumerate(names) if n in ("remove_backups", "remove_tmp", "remove_lock", "remove_root")]
        self.assertTrue(all(i < commit for i in managed))
        self.assertTrue(all(i > commit for i in skeleton))

    def test_the_same_facts_give_the_same_plan(self):
        self.assertEqual(build_uninstall_plan(facts()), build_uninstall_plan(facts()))


if __name__ == "__main__":
    unittest.main()
