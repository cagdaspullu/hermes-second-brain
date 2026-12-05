"""RecoverState over fakes (contract section 8): temp clean-up, restore from the previous generation, quarantine."""

import unittest

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.usecases.ports import CURRENT, PREVIOUS
from sb_processing.usecases.recover_state import RecoverState
from sb_processing.usecases.requests import RecoveryAction, RecoveryReport, RecoverRequest
from sbprocessing.fakes import (
    CONFIG_FILE, SOURCE_ROOT, STATE_DIR, FakeCheckConfig, FakeStateStore, FakeStateStores, entry, state_bytes,
)

GOOD = state_bytes(entry("a.md", b"alpha"))
OLDER = state_bytes(entry("a.md", b"alpha"), entry("b.md", b"beta"))
DAMAGED = GOOD[:-7]


class RecoverCase(unittest.TestCase):
    def setUp(self):
        self.check_config = FakeCheckConfig()
        self.store = FakeStateStore()
        self.stores = FakeStateStores(self.store)

    def recover(self):
        return RecoverState(self.check_config, self.stores).execute(RecoverRequest(CONFIG_FILE))

    def report(self, action, quarantined=(), removed=()):
        return RecoveryReport(action, tuple(quarantined), tuple(removed))


class NothingToRecoverTest(RecoverCase):
    def test_without_any_state_the_action_is_absent_and_nothing_is_locked_or_created(self):
        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.ABSENT), report)
        self.assertEqual(0, self.store.count("exclusive"))
        self.assertFalse(self.store.wrote)

    def test_orphan_temporaries_alone_are_removed_and_the_action_is_absent(self):
        self.store.temporaries = [".state-b.tmp", ".state-a.tmp"]

        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.ABSENT, removed=[".state-a.tmp", ".state-b.tmp"]), report)
        self.assertEqual([], self.store.temporaries)

    def test_quarantined_files_alone_do_not_count_as_a_state(self):
        self.store.quarantined = {"state-1.json": b"old"}

        self.assertEqual(self.report(RecoveryAction.ABSENT), self.recover())
        self.assertEqual({"state-1.json": b"old"}, self.store.quarantined)

    def test_a_valid_current_state_is_left_alone(self):
        self.store.files = {CURRENT: GOOD, PREVIOUS: OLDER}

        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.NONE), report)
        self.assertEqual({CURRENT: GOOD, PREVIOUS: OLDER}, self.store.files)
        self.assertFalse(any(event.startswith(("commit", "restore", "quarantine")) for event in self.store.events))

    def test_a_valid_current_state_with_a_damaged_previous_one_is_left_alone(self):
        self.store.files = {CURRENT: GOOD, PREVIOUS: DAMAGED}

        self.assertEqual(self.report(RecoveryAction.NONE), self.recover())
        self.assertEqual({CURRENT: GOOD, PREVIOUS: DAMAGED}, self.store.files)
        self.assertEqual({}, self.store.quarantined)

    def test_a_state_of_another_source_root_is_valid_and_is_not_touched(self):
        other = state_bytes(entry("a.md"), source_root="/fake/another-root")
        self.store.files = {CURRENT: other, PREVIOUS: None}

        self.assertEqual(self.report(RecoveryAction.NONE), self.recover())
        self.assertEqual(other, self.store.files[CURRENT])

    def test_temporaries_are_removed_before_the_state_is_judged_and_reported_with_the_action(self):
        self.store.files[CURRENT] = GOOD
        self.store.temporaries = [".state-x.tmp"]

        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.NONE, removed=[".state-x.tmp"]), report)
        events = [event for event in self.store.events if event in ("remove_temporaries", "read_current")]
        self.assertEqual(["read_current", "remove_temporaries", "read_current"], events)  # lock-less look, then locked


class RestoreFromPreviousTest(RecoverCase):
    def test_a_damaged_current_is_quarantined_and_the_previous_generation_restored(self):
        self.store.files = {CURRENT: DAMAGED, PREVIOUS: OLDER}

        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.RESTORED_FROM_PREVIOUS, ["state-1.json"]), report)
        self.assertEqual(OLDER, self.store.files[CURRENT])
        self.assertEqual(OLDER, self.store.files[PREVIOUS])
        self.assertEqual({"state-1.json": DAMAGED}, self.store.quarantined)

    def test_the_damaged_file_is_moved_aside_before_the_restore(self):
        self.store.files = {CURRENT: DAMAGED, PREVIOUS: OLDER}

        self.recover()

        written = [event for event in self.store.events if event.startswith(("quarantine", "restore"))]
        self.assertEqual(["quarantine_current", "restore_previous"], written)

    def test_a_missing_current_with_a_valid_previous_is_restored_with_nothing_to_quarantine(self):
        self.store.files = {CURRENT: None, PREVIOUS: OLDER}

        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.RESTORED_FROM_PREVIOUS), report)
        self.assertEqual(OLDER, self.store.files[CURRENT])

    def test_an_unsupported_schema_is_not_valid_and_is_quarantined_not_overwritten(self):
        newer = GOOD.replace(b'"schema_version":1', b'"schema_version":2')
        self.store.files = {CURRENT: newer, PREVIOUS: OLDER}

        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.RESTORED_FROM_PREVIOUS, ["state-1.json"]), report)
        self.assertEqual({"state-1.json": newer}, self.store.quarantined)

    def test_an_unreadable_current_that_is_too_large_or_unsafe_counts_as_damaged(self):
        for code in (ProcessingErrorCode.STATE_TOO_LARGE, ProcessingErrorCode.STATE_UNSAFE):
            with self.subTest(code=code):
                self.setUp()
                self.store.files = {CURRENT: b"x", PREVIOUS: OLDER}
                self.store.read_errors[CURRENT] = ProcessingError(code, "unreadable")

                report = self.recover()

                self.assertEqual(self.report(RecoveryAction.RESTORED_FROM_PREVIOUS, ["state-1.json"]), report)
                self.assertEqual(OLDER, self.store.files[CURRENT])


class BothGenerationsLostTest(RecoverCase):
    def test_both_damaged_files_are_quarantined_and_no_state_remains(self):
        self.store.files = {CURRENT: DAMAGED, PREVIOUS: b"garbage"}

        report = self.recover()

        self.assertEqual(self.report(RecoveryAction.REBUILT_EMPTY, ["state-1.json", "prev-1.json"]), report)
        self.assertEqual({CURRENT: None, PREVIOUS: None}, self.store.files)
        self.assertEqual({"state-1.json": DAMAGED, "prev-1.json": b"garbage"}, self.store.quarantined)

    def test_a_damaged_current_without_a_previous_is_quarantined(self):
        self.store.files = {CURRENT: DAMAGED, PREVIOUS: None}

        self.assertEqual(self.report(RecoveryAction.REBUILT_EMPTY, ["state-1.json"]), self.recover())
        self.assertIsNone(self.store.files[CURRENT])

    def test_a_damaged_previous_without_a_current_is_quarantined(self):
        self.store.files = {CURRENT: None, PREVIOUS: DAMAGED}

        self.assertEqual(self.report(RecoveryAction.REBUILT_EMPTY, ["prev-1.json"]), self.recover())
        self.assertIsNone(self.store.files[PREVIOUS])

    def test_quarantine_names_continue_after_earlier_ones(self):
        self.store.quarantined = {"state-1.json": b"older"}
        self.store.files = {CURRENT: DAMAGED, PREVIOUS: None}

        self.assertEqual(self.report(RecoveryAction.REBUILT_EMPTY, ["state-2.json"]), self.recover())


class RecoverNeverDoesMoreThanItShouldTest(RecoverCase):
    def test_the_config_is_required_for_the_state_dir_and_the_store_forbids_the_source_root(self):
        self.recover()

        self.assertEqual([CONFIG_FILE], [request.config_path for request in self.check_config.requests])
        self.assertEqual([(STATE_DIR, (SOURCE_ROOT,))], [(o.state_dir, o.forbidden_roots) for o in self.stores.opened])

    def test_a_config_error_changes_nothing(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "no good")
        self.check_config = FakeCheckConfig(error=error)

        with self.assertRaises(SecondBrainError) as raised:
            self.recover()

        self.assertIs(error, raised.exception)
        self.assertEqual([], self.stores.opened)
        self.assertEqual([], self.store.events)

    def test_a_held_lock_is_reported_and_nothing_is_written(self):
        self.store.files[CURRENT] = DAMAGED
        self.store.locked = True

        with self.assertRaises(ProcessingError) as raised:
            self.recover()

        self.assertIs(ProcessingErrorCode.STATE_LOCKED, raised.exception.code)
        self.assertFalse(self.store.wrote)

    def test_an_input_output_failure_while_reading_is_not_mistaken_for_damage(self):
        self.store.files[CURRENT] = GOOD
        self.store.read_errors[CURRENT] = ProcessingError(ProcessingErrorCode.STATE_IO, "EACCES")

        with self.assertRaises(ProcessingError) as raised:
            self.recover()

        self.assertIs(ProcessingErrorCode.STATE_IO, raised.exception.code)
        self.assertFalse(any(event.startswith(("quarantine", "restore", "commit")) for event in self.store.events))

    def test_the_report_names_files_only(self):
        self.store.files = {CURRENT: DAMAGED, PREVIOUS: OLDER}

        self.assertNotIn(SOURCE_ROOT, repr(self.recover()))


if __name__ == "__main__":
    unittest.main()
