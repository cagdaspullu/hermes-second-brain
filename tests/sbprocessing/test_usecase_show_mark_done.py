"""ShowState (lock-less, creates nothing) and MarkDone (lock, refusals write nothing) over fakes."""

import unittest

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from sb_processing.domain.codec import decode_state, encode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.domain.state import NoteStatus, with_done
from sb_processing.usecases.mark_done import MarkDone
from sb_processing.usecases.ports import CURRENT, PREVIOUS
from sb_processing.usecases.requests import MarkDoneRequest, MarkDoneResult, ShowRequest, StateSummary, StatusCounts
from sb_processing.usecases.show_state import ShowState
from sbprocessing.fakes import (
    CONFIG_FILE, SOURCE_ROOT, STATE_DIR, FakeCheckConfig, FakeStateStore, FakeStateStores, blocked, entry, state_bytes,
)

A, B = entry("a.md", b"alpha"), entry("b.md", b"beta")
TWO_NOTES = state_bytes(A, B)


class ShowCase(unittest.TestCase):
    def setUp(self):
        self.check_config = FakeCheckConfig()
        self.store = FakeStateStore()
        self.stores = FakeStateStores(self.store)

    def show(self):
        return ShowState(self.check_config, self.stores).execute(ShowRequest(CONFIG_FILE))

    def assert_refused(self, code):
        with self.assertRaises(ProcessingError) as raised:
            self.show()
        self.assertIs(code, raised.exception.code)
        self.assertFalse(self.store.wrote)
        self.assertEqual(0, self.store.count("exclusive"))
        return raised.exception


class ShowTest(ShowCase):
    def test_without_a_state_it_reports_absence_and_creates_nothing(self):
        summary = self.show()

        self.assertEqual(StateSummary(False, 0, StatusCounts(0, 0, 0, 0), None, False), summary)
        self.assertEqual(0, self.store.count("exclusive"))
        self.assertFalse(self.store.wrote)

    def test_a_valid_state_is_summarised(self):
        self.store.files = {CURRENT: TWO_NOTES, PREVIOUS: state_bytes(A)}

        summary = self.show()

        self.assertEqual(StateSummary(True, 1, StatusCounts(2, 0, 0, 0), True, True), summary)

    def test_the_counts_follow_the_statuses(self):
        state = decode_state(state_bytes(A, B, errors=[blocked("c.md")]))
        self.store.files[CURRENT] = encode_state(with_done(state, "a.md", A.sha256))

        summary = self.show()

        self.assertEqual(StatusCounts(pending=1, done=1, blocked=1, missing=0), summary.counts)
        self.assertEqual(2, summary.generation)
        self.assertFalse(summary.previous_present)

    def test_a_state_of_another_source_root_is_reported_as_not_matching(self):
        self.store.files[CURRENT] = state_bytes(A, source_root="/fake/another-root")

        summary = self.show()

        self.assertTrue(summary.present)
        self.assertIs(False, summary.root_matches)

    def test_the_lock_is_never_taken_and_nothing_is_written(self):
        self.store.files[CURRENT] = TWO_NOTES

        self.show()

        self.assertEqual(0, self.store.count("exclusive"))
        self.assertFalse(self.store.wrote)

    def test_a_corrupt_state_is_refused_with_the_way_forward_and_not_repaired(self):
        self.store.files = {CURRENT: TWO_NOTES[:-4], PREVIOUS: state_bytes(A)}

        error = self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

        self.assertIn("recover", error.message)
        self.assertEqual(TWO_NOTES[:-4], self.store.files[CURRENT])

    def test_a_missing_current_with_a_previous_generation_is_corrupt_as_in_refresh(self):
        self.store.files = {CURRENT: None, PREVIOUS: state_bytes(A)}

        self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

    def test_an_unsupported_schema_is_refused(self):
        self.store.files[CURRENT] = TWO_NOTES.replace(b'"schema_version":1', b'"schema_version":3')

        self.assert_refused(ProcessingErrorCode.STATE_UNSUPPORTED)

    def test_the_store_is_opened_for_the_state_dir_and_the_summary_names_no_source_root(self):
        self.store.files[CURRENT] = TWO_NOTES

        summary = self.show()

        self.assertEqual([(STATE_DIR, (SOURCE_ROOT,))], [(o.state_dir, o.forbidden_roots) for o in self.stores.opened])
        self.assertEqual([CONFIG_FILE], [request.config_path for request in self.check_config.requests])
        self.assertNotIn(SOURCE_ROOT, repr(summary))

    def test_a_config_error_is_passed_on_before_the_store_is_opened(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "no good")
        self.check_config = FakeCheckConfig(error=error)

        with self.assertRaises(SecondBrainError) as raised:
            self.show()

        self.assertIs(error, raised.exception)
        self.assertEqual([], self.stores.opened)


class MarkDoneCase(unittest.TestCase):
    def setUp(self):
        self.check_config = FakeCheckConfig()
        self.store = FakeStateStore(current=TWO_NOTES)
        self.stores = FakeStateStores(self.store)

    def mark(self, source_path="a.md", sha256=A.sha256):
        return MarkDone(self.check_config, self.stores).execute(MarkDoneRequest(CONFIG_FILE, source_path, sha256))

    def assert_refused(self, code, **arguments):
        before = dict(self.store.files)
        with self.assertRaises(ProcessingError) as raised:
            self.mark(**arguments)
        self.assertIs(code, raised.exception.code)
        self.assertFalse(self.store.wrote)
        self.assertEqual(before, self.store.files)


class MarkDoneTest(MarkDoneCase):
    def test_the_pending_note_holding_that_fingerprint_becomes_done_in_the_next_generation(self):
        result = self.mark()

        state = decode_state(self.store.files[CURRENT])
        self.assertEqual(MarkDoneResult(2, True), result)
        self.assertIs(NoteStatus.DONE, state.get("a.md").status)
        self.assertEqual(A.sha256, state.get("a.md").done_sha256)
        self.assertIs(NoteStatus.PENDING, state.get("b.md").status)

    def test_the_old_generation_is_kept_as_the_previous_one(self):
        self.mark()

        self.assertEqual(TWO_NOTES, self.store.files[PREVIOUS])

    def test_a_failing_directory_sync_is_reported(self):
        self.store.directory_synced = False

        self.assertFalse(self.mark().directory_synced)

    def test_it_runs_under_the_lock_and_needs_no_scan(self):
        self.mark()

        self.assertEqual(1, self.store.count("exclusive"))
        self.assertEqual(1, self.store.count("commit"))

    def test_the_docstring_says_it_is_not_an_ack_and_has_no_production_caller(self):
        self.assertIn("not an ACK", MarkDone.__doc__)
        self.assertIn("no production caller", MarkDone.__doc__)


class MarkDoneRefusalTest(MarkDoneCase):
    def test_an_unknown_note(self):
        self.assert_refused(ProcessingErrorCode.UNKNOWN_NOTE, source_path="nope.md")

    def test_a_stale_fingerprint(self):
        self.assert_refused(ProcessingErrorCode.STALE_FINGERPRINT, sha256="0" * 64)

    def test_a_note_that_is_not_pending(self):
        done = encode_state(with_done(decode_state(TWO_NOTES), "a.md", A.sha256))
        self.store.files[CURRENT] = done

        self.assert_refused(ProcessingErrorCode.NOT_PENDING)

    def test_a_blocked_note_is_not_pending(self):
        self.store.files[CURRENT] = state_bytes(A, errors=[blocked("c.md")])

        self.assert_refused(ProcessingErrorCode.NOT_PENDING, source_path="c.md", sha256="0" * 64)

    def test_without_any_state_the_note_is_unknown_and_nothing_is_locked_or_created(self):
        self.store.files = {CURRENT: None, PREVIOUS: None}

        self.assert_refused(ProcessingErrorCode.UNKNOWN_NOTE)
        self.assertEqual(0, self.store.count("exclusive"))

    def test_a_corrupt_state_is_refused_not_repaired(self):
        self.store.files[CURRENT] = TWO_NOTES[:-3]

        self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

    def test_a_state_of_another_source_root_is_refused(self):
        self.store.files[CURRENT] = state_bytes(A, source_root="/fake/another-root")

        self.assert_refused(ProcessingErrorCode.STATE_ROOT_MISMATCH)

    def test_a_held_lock_is_reported(self):
        self.store.locked = True

        self.assert_refused(ProcessingErrorCode.STATE_LOCKED)

    def test_a_config_error_is_passed_on_before_the_store_is_opened(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "no good")
        self.check_config = FakeCheckConfig(error=error)

        with self.assertRaises(SecondBrainError) as raised:
            self.mark()

        self.assertIs(error, raised.exception)
        self.assertEqual([], self.stores.opened)

    def test_the_store_is_opened_for_the_state_dir_and_forbids_the_source_root(self):
        self.mark()

        self.assertEqual([(STATE_DIR, (SOURCE_ROOT,))], [(o.state_dir, o.forbidden_roots) for o in self.stores.opened])
        self.assertEqual([CONFIG_FILE], [request.config_path for request in self.check_config.requests])


if __name__ == "__main__":
    unittest.main()
