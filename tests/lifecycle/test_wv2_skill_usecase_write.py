"""InstallSkill write protocol with in-memory fakes (WV2-3): exact steps, racing writer, failures and cleanup."""

import unittest

from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.usecases.install_skill import SkillPortError

from lifecycle.test_wv2_skill_usecase import UseCaseTestCase, World
from lifecycle.wv2_skill_fakes import DIR, GOOD_BYTES, SUBDIR, TARGET, FakeDirectory, world_with_target

TEMP = SUBDIR + "/.SKILL.md.tmp.4242.0badc0de"


class ProtocolStepsTest(UseCaseTestCase):
    def test_a_fresh_install_runs_the_steps_in_order(self):
        world = World()

        world.run()

        self.assertEqual(
            world.directory.mutating(),
            [
                ("make_dir", (SUBDIR,)),
                ("create_temp", (TEMP, GOOD_BYTES)),
                ("link_no_clobber", (TEMP, TARGET)),
                ("remove_file", (TEMP,)),
                ("fsync_dir", (SUBDIR,)),
            ],
        )
        self.assertEqual(world.directory.entries[TARGET], (rules.KIND_FILE, GOOD_BYTES))
        self.assertEqual(world.directory.leftover_temps(), [])

    def test_no_make_dir_when_second_brain_already_exists(self):
        world = World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}))

        world.run()

        self.assertEqual([name for name, _ in world.directory.mutating()], ["create_temp", "link_no_clobber", "remove_file", "fsync_dir"])

    def test_the_temp_name_comes_from_the_port_identity(self):
        world = World(FakeDirectory(temp_identity=(7, "00ff00ff")))

        world.run()

        self.assertIn(("create_temp", (SUBDIR + "/.SKILL.md.tmp.7.00ff00ff", GOOD_BYTES)), world.directory.mutating())

    def test_a_malformed_temp_identity_from_the_port_writes_nothing(self):
        world = World(FakeDirectory(temp_identity=(1, "../../etc")))

        with self.assertRaises(ValueError):
            world.run()
        self.assertEqual(world.directory.mutating(), [])


class RaceTest(UseCaseTestCase):
    def test_a_racing_writer_with_equal_bytes_gives_unchanged_and_removes_the_temp(self):
        world = World(FakeDirectory(race_target=(rules.KIND_FILE, GOOD_BYTES)))

        response = world.run()

        self.assertEqual(response.action, "unchanged")
        self.assertFalse(response.dry_run)
        self.assertEqual([w.code for w in response.warnings], [rules.WARNING_CODE])
        self.assertEqual(world.directory.leftover_temps(), [])
        self.assertEqual(world.directory.entries[TARGET], (rules.KIND_FILE, GOOD_BYTES))

    def test_a_racing_writer_with_other_bytes_is_foreign_and_left_untouched(self):
        racer = (rules.KIND_FILE, b"racer's text")
        world = World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}, race_target=racer))

        error = world.refusal()

        self.assertIs(error.code, ErrorCode.SKILL_TARGET_FOREIGN)
        self.assertEqual(world.directory.entries[TARGET], racer)
        self.assertEqual(world.directory.leftover_temps(), [])

    def test_a_racing_non_regular_target_is_foreign(self):
        for kind in (rules.KIND_SYMLINK, rules.KIND_DIR, rules.KIND_OTHER):
            with self.subTest(kind=kind):
                world = World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}, race_target=(kind, None)))
                self.assertIs(world.refusal().code, ErrorCode.SKILL_TARGET_FOREIGN)
                self.assertEqual(world.directory.leftover_temps(), [])

    def test_a_target_that_vanishes_after_the_exists_report_is_an_io_error(self):
        world = World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}, race_vanish=True))

        self.assertIs(world.refusal().code, ErrorCode.IO_ERROR)
        self.assertEqual(world.directory.leftover_temps(), [])

    def test_the_second_brain_dir_this_run_created_is_not_removed_when_a_racer_filled_it(self):
        world = World(FakeDirectory(race_target=(rules.KIND_FILE, b"racer")))

        world.refusal()

        self.assertIn(SUBDIR, world.directory.entries)
        self.assertEqual(world.directory.entries[TARGET], (rules.KIND_FILE, b"racer"))

    def test_the_race_is_re_evaluated_by_reading_the_target_again(self):
        world = World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}, race_target=(rules.KIND_FILE, GOOD_BYTES)))

        world.run()

        self.assertEqual(world.directory.names().count("read_target"), 2)


class FailureCleanupTest(UseCaseTestCase):
    STEPS = ("make_dir", "create_temp", "link_no_clobber", "remove_file", "fsync_dir")

    def test_a_failure_at_any_step_is_io_error(self):
        for step in self.STEPS:
            for failure in (OSError("disk"), SkillPortError("disk")):
                with self.subTest(step=step, failure=type(failure).__name__):
                    world = World(FakeDirectory(fail_on={step: (failure, 1)}))
                    self.assertIs(world.refusal().code, ErrorCode.IO_ERROR)

    def test_a_failure_before_the_link_leaves_neither_temp_nor_created_dir(self):
        for step in ("create_temp", "link_no_clobber"):
            with self.subTest(step=step):
                world = World(FakeDirectory(fail_on={step: (OSError("disk"), 1)}))
                world.refusal()
                self.assertEqual(world.directory.leftover_temps(), [])
                self.assertNotIn(SUBDIR, world.directory.entries)
                self.assertNotIn(TARGET, world.directory.entries)

    def test_a_failure_before_the_link_keeps_a_second_brain_dir_that_existed(self):
        world = World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}, fail_on={"create_temp": (OSError("disk"), 1)}))

        world.refusal()

        self.assertIn(SUBDIR, world.directory.entries)
        self.assertNotIn("remove_empty_dir", world.directory.names())

    def test_a_failed_make_dir_removes_nothing(self):
        world = World(FakeDirectory(fail_on={"make_dir": (OSError("disk"), 1)}))

        world.refusal()

        self.assertEqual([name for name, _ in world.directory.mutating()], ["make_dir"])

    def test_a_failure_after_the_link_removes_the_temp_and_reports_io_error(self):
        world = World(FakeDirectory(fail_on={"fsync_dir": (OSError("disk"), 1)}))

        self.assertIs(world.refusal().code, ErrorCode.IO_ERROR)
        self.assertEqual(world.directory.leftover_temps(), [])

    def test_a_failure_of_the_temp_removal_is_retried_once_in_cleanup(self):
        world = World(FakeDirectory(fail_on={"remove_file": (OSError("disk"), 1)}))

        self.assertIs(world.refusal().code, ErrorCode.IO_ERROR)
        self.assertEqual(world.directory.leftover_temps(), [])

    def test_a_failing_cleanup_does_not_mask_the_original_error(self):
        world = World(FakeDirectory(fail_on={"link_no_clobber": OSError("disk"), "remove_file": OSError("again"), "remove_empty_dir": OSError("again")}))

        error = world.refusal()

        self.assertIs(error.code, ErrorCode.IO_ERROR)
        self.assertNotIn("again", error.message)

    def test_io_error_messages_hold_no_system_text_and_no_path(self):
        world = World(FakeDirectory(fail_on={"create_temp": (OSError(13, "Permission denied: /secret/place"), 1)}))

        error = world.refusal()

        self.assertNotIn("secret", error.message)
        self.assertNotIn("Permission", error.message)
        self.assertNotIn(DIR, error.message)

    def test_an_interrupt_during_the_write_cleans_up_and_propagates_unchanged(self):
        world = World(FakeDirectory(fail_on={"link_no_clobber": (KeyboardInterrupt(), 1)}))

        with self.assertRaises(KeyboardInterrupt):
            world.run()
        self.assertEqual(world.directory.leftover_temps(), [])
        self.assertNotIn(SUBDIR, world.directory.entries)

    def test_a_secondbrainerror_from_a_port_passes_through(self):
        failure = SecondBrainError(ErrorCode.SKILL_DIR_INVALID, "from the port")
        world = World(FakeDirectory(fail_on={"make_dir": (failure, 1)}))

        self.assertIs(world.refusal(), failure)


class NoTargetReplacementTest(UseCaseTestCase):
    def test_no_remove_is_ever_aimed_at_the_target_or_the_dir(self):
        scenarios = (
            World(),
            World(world_with_target(rules.KIND_FILE, GOOD_BYTES)),
            World(FakeDirectory(race_target=(rules.KIND_FILE, b"racer"))),
            World(FakeDirectory(fail_on={"fsync_dir": (OSError("x"), 1)})),
        )
        for index, world in enumerate(scenarios):
            with self.subTest(scenario=index):
                try:
                    world.run()
                except SecondBrainError:
                    pass
                for name, args in world.directory.mutating():
                    if name == "remove_file":
                        self.assertEqual(args, (TEMP,))
                    if name == "remove_empty_dir":
                        self.assertEqual(args, (SUBDIR,))
                    self.assertNotIn(DIR, args)


if __name__ == "__main__":
    unittest.main()
