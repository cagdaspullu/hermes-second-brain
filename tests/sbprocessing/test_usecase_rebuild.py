"""RebuildState over fakes (contract section 8, `rebuild`): previous generation first, then current, then a fresh refresh."""

import unittest

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from sb_processing.domain.codec import decode_state, encode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.domain.state import NoteStatus, with_done
from sb_processing.usecases.ports import CURRENT, PREVIOUS
from sb_processing.usecases.rebuild_state import RebuildState
from sb_processing.usecases.requests import RebuildRequest, StatusCounts
from sbprocessing.fakes import (
    CONFIG_FILE, SOURCE_ROOT, STATE_DIR, FakeCheckConfig, FakeScanSource, FakeStateStore, FakeStateStores, blocked,
    entry, scan_of, state_bytes,
)

A, B = entry("a.md", b"alpha"), entry("sub/b.md", b"beta")
OLDER, CURRENT_BYTES = state_bytes(A), state_bytes(A, B)


class RebuildCase(unittest.TestCase):
    def setUp(self):
        self.check_config = FakeCheckConfig()
        self.scan = FakeScanSource(scan_of([A, B]))
        self.store = FakeStateStore(current=CURRENT_BYTES, previous=OLDER)
        self.stores = FakeStateStores(self.store)

    def rebuild(self):
        return RebuildState(self.check_config, self.scan, self.stores).execute(RebuildRequest(CONFIG_FILE))

    def stored(self):
        return decode_state(self.store.files[CURRENT])


class ResetOfAValidStateTest(RebuildCase):
    def test_the_previous_generation_is_quarantined_first_then_the_current_one(self):
        self.rebuild()

        written = [event for event in self.store.events if event.startswith(("quarantine", "commit"))]
        self.assertEqual(["quarantine_previous", "quarantine_current", "commit"], written)
        self.assertEqual({"prev-1.json": OLDER, "state-1.json": CURRENT_BYTES}, self.store.quarantined)

    def test_the_new_state_is_generation_one_with_every_readable_note_pending_and_no_previous_generation(self):
        result = self.rebuild()

        state = self.stored()
        self.assertEqual(1, state.generation)
        self.assertEqual({NoteStatus.PENDING}, {record.status for record in state.records})
        self.assertIsNone(self.store.files[PREVIOUS])
        self.assertTrue(result.changed)
        self.assertEqual(1, result.generation)
        self.assertEqual(StatusCounts(2, 0, 0, 0), result.counts)

    def test_everything_happens_in_one_lock_hold(self):
        self.rebuild()

        self.assertEqual(1, self.store.count("exclusive"))
        self.assertEqual(1, self.store.count("released"))

    def test_a_note_that_was_done_is_pending_again(self):
        old = decode_state(CURRENT_BYTES)
        done = with_done(with_done(old, "a.md", A.sha256), "sub/b.md", B.sha256)
        self.store.files[CURRENT] = encode_state(done)

        self.rebuild()

        self.assertEqual({NoteStatus.PENDING}, {record.status for record in self.stored().records})

    def test_scan_errors_become_blocked_records(self):
        self.scan.result = scan_of([A], [blocked("bad.md")])

        self.rebuild()

        self.assertIs(NoteStatus.BLOCKED, self.stored().get("bad.md").status)


class ResetOfAnUnusableStateTest(RebuildCase):
    def test_a_damaged_state_is_quarantined_too(self):
        self.store.files = {CURRENT: CURRENT_BYTES[:-9], PREVIOUS: b"garbage"}

        self.rebuild()

        self.assertEqual(1, self.stored().generation)
        self.assertEqual(2, len(self.store.quarantined))

    def test_a_state_of_another_source_root_is_resolved(self):
        self.store.files = {CURRENT: state_bytes(A, source_root="/fake/another-root"), PREVIOUS: None}

        self.rebuild()

        self.assertEqual(1, self.stored().generation)
        self.assertEqual(["state-1.json"], sorted(self.store.quarantined))

    def test_a_file_that_cannot_be_read_but_exists_is_quarantined(self):
        for code in (ProcessingErrorCode.STATE_TOO_LARGE, ProcessingErrorCode.STATE_UNSAFE):
            with self.subTest(code=code):
                self.setUp()
                self.store.files = {CURRENT: b"x", PREVIOUS: None}
                self.store.read_errors[CURRENT] = ProcessingError(code, "unreadable")

                self.rebuild()

                self.assertEqual({"state-1.json": b"x"}, self.store.quarantined)
                self.assertEqual(1, self.stored().generation)

    def test_a_previous_generation_without_a_current_state_is_quarantined(self):
        self.store.files = {CURRENT: None, PREVIOUS: OLDER}

        self.rebuild()

        self.assertEqual({"prev-1.json": OLDER}, self.store.quarantined)
        self.assertEqual(1, self.stored().generation)

    def test_an_input_output_failure_while_reading_is_not_mistaken_for_a_file(self):
        self.store.read_errors[PREVIOUS] = ProcessingError(ProcessingErrorCode.STATE_IO, "EACCES")

        with self.assertRaises(ProcessingError) as raised:
            self.rebuild()

        self.assertIs(ProcessingErrorCode.STATE_IO, raised.exception.code)
        self.assertEqual({}, self.store.quarantined)


class RebuildWhenNothingExistsTest(RebuildCase):
    def setUp(self):
        super().setUp()
        self.store.files = {CURRENT: None, PREVIOUS: None}

    def test_it_behaves_like_the_first_refresh(self):
        result = self.rebuild()

        self.assertEqual({}, self.store.quarantined)
        self.assertEqual(1, result.generation)
        self.assertEqual(1, self.stored().generation)
        self.assertEqual(0, self.store.count("quarantine_current") + self.store.count("quarantine_previous"))

    def test_with_an_empty_source_nothing_is_locked_or_created(self):
        self.scan.result = scan_of()

        result = self.rebuild()

        self.assertFalse(result.changed)
        self.assertEqual(0, result.generation)
        self.assertEqual(0, self.store.count("exclusive"))
        self.assertFalse(self.store.wrote)


class RebuildOfAnExistingStateFromAnEmptySourceTest(RebuildCase):
    def test_the_state_is_reset_and_reported_as_changed_without_writing_a_new_one(self):
        self.scan.result = scan_of()

        result = self.rebuild()

        self.assertTrue(result.changed)
        self.assertEqual(0, result.generation)
        self.assertEqual({CURRENT: None, PREVIOUS: None}, self.store.files)
        self.assertEqual(2, len(self.store.quarantined))
        self.assertEqual(0, self.store.count("commit"))


class RebuildFailsBeforeChangingAnythingTest(RebuildCase):
    def test_a_config_error_changes_nothing(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "no good")
        self.check_config = FakeCheckConfig(error=error)

        with self.assertRaises(SecondBrainError):
            self.rebuild()

        self.assertEqual([], self.store.events)
        self.assertEqual([], self.stores.opened)

    def test_a_fatal_scan_error_changes_nothing_and_quarantines_nothing(self):
        self.scan.error = SecondBrainError(ErrorCode.IO_ERROR, "the source root could not be listed")

        with self.assertRaises(SecondBrainError):
            self.rebuild()

        self.assertFalse(self.store.wrote)
        self.assertEqual({CURRENT: CURRENT_BYTES, PREVIOUS: OLDER}, self.store.files)

    def test_a_held_lock_changes_nothing(self):
        self.store.locked = True

        with self.assertRaises(ProcessingError) as raised:
            self.rebuild()

        self.assertIs(ProcessingErrorCode.STATE_LOCKED, raised.exception.code)
        self.assertFalse(self.store.wrote)

    def test_the_store_is_opened_for_the_state_dir_and_forbids_the_source_root_and_no_text_is_scanned(self):
        self.rebuild()

        self.assertEqual([(STATE_DIR, (SOURCE_ROOT,))], [(o.state_dir, o.forbidden_roots) for o in self.stores.opened])
        self.assertFalse(self.scan.requests[0].keep_text)
        self.assertNotIn(SOURCE_ROOT, repr(self.rebuild()))


if __name__ == "__main__":
    unittest.main()
