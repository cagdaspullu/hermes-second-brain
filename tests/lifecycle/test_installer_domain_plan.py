"""The install plan: an ordered tuple of immutable Action values computed without I/O."""

import unittest

from sb_installer.domain.crash_points import CRASH_POINTS
from sb_installer.domain.plan import PlanFacts, SkillTarget, build_install_plan
from sb_installer.domain.report import Action

ROOT = "/r"
TXN = "T1"
ID = "0.1.0-aaaaaaaaaaaa"


def facts(**overrides):
    values = dict(root=ROOT, txn_id=TXN, version_id=ID, wheel_file_name="w.whl", root_exists=False, tmp_exists=False,
                  versions_exists=False, bin_link_path="/b/second-brain", skill=None, prune_ids=(), missing_parents=())
    values.update(overrides)
    return PlanFacts(**values)


def ops(plan):
    return [(a.op, a.path) for a in plan]


class InstallPlanTest(unittest.TestCase):
    def test_fresh_install_lists_every_step_in_protocol_order(self):
        plan = build_install_plan(facts())

        self.assertEqual(ops(plan), [
            ("create_dir", "/r"), ("acquire_lock", "/r/lock"), ("create_dir", "/r/tmp"), ("create_dir", "/r/versions"),
            ("stage_wheel", f"/r/tmp/{TXN}/wheel/w.whl"), ("build_venv", f"/r/versions/{ID}/venv"),
            ("pip_install", f"/r/versions/{ID}/venv"), ("verify_version", f"/r/versions/{ID}/venv"),
            ("link_bin", "/b/second-brain"), ("swap_current", "/r/current"), ("write_manifest", "/r/manifest.json"),
            ("cleanup_staging", f"/r/tmp/{TXN}")])

    def test_every_action_is_an_immutable_value_with_a_reason(self):
        for action in build_install_plan(facts()):
            with self.subTest(op=action.op):
                self.assertIsInstance(action, Action)
                self.assertTrue(action.reason)
                with self.assertRaises(Exception):
                    action.op = "x"

    def test_existing_directories_are_not_planned_again(self):
        plan = build_install_plan(facts(root_exists=True, tmp_exists=True, versions_exists=True))

        self.assertNotIn("create_dir", [a.op for a in plan])

    def test_skill_steps_come_before_the_bin_link_and_create_the_skill_subdir_only_when_absent(self):
        absent = build_install_plan(facts(skill=SkillTarget(dir_path="/s/second-brain", file_path="/s/second-brain/SKILL.md", create_dir=True)))
        present = build_install_plan(facts(skill=SkillTarget(dir_path="/s/second-brain", file_path="/s/second-brain/SKILL.md", create_dir=False)))

        self.assertEqual(ops(absent)[8:11], [("create_dir", "/s/second-brain"), ("write_skill", "/s/second-brain/SKILL.md"), ("link_bin", "/b/second-brain")])
        self.assertEqual(ops(present)[8:10], [("write_skill", "/s/second-brain/SKILL.md"), ("link_bin", "/b/second-brain")])

    def test_no_bin_link_omits_the_link_step(self):
        self.assertNotIn("link_bin", [a.op for a in build_install_plan(facts(bin_link_path=None))])

    def test_prune_steps_follow_the_manifest_commit_and_cleanup(self):
        plan = build_install_plan(facts(prune_ids=("old-1", "old-2")))

        self.assertEqual(ops(plan)[-3:], [("cleanup_staging", f"/r/tmp/{TXN}"), ("prune_version", "/r/versions/old-1"), ("prune_version", "/r/versions/old-2")])

    def test_missing_parents_of_the_root_are_created_first_outermost_first(self):
        plan = build_install_plan(facts(missing_parents=("/a", "/a/b")))

        self.assertEqual(ops(plan)[:4], [("create_dir", "/a"), ("create_dir", "/a/b"), ("create_dir", "/r"), ("acquire_lock", "/r/lock")])
        self.assertIn("never removed", plan[0].reason)

    def test_the_plan_is_the_same_for_the_same_facts(self):
        self.assertEqual(build_install_plan(facts()), build_install_plan(facts()))


class CrashPointTest(unittest.TestCase):
    def test_the_ten_named_crash_points_in_protocol_order(self):
        self.assertEqual(CRASH_POINTS, ("after_lock", "after_version_built", "after_verify", "after_journal", "after_backup",
                                        "after_skill", "after_bin", "after_current", "after_manifest", "after_cleanup"))


if __name__ == "__main__":
    unittest.main()
