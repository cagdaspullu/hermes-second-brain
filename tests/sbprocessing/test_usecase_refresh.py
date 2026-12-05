"""RefreshState over fakes: orchestration order, fail-closed loading, and what is (not) written."""

import unittest

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import make_root_id
from hermes_second_brain.domain.scan import ScanErrorReason
from sb_processing.domain.codec import decode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.domain.reconcile import Transition
from sb_processing.domain.state import NoteStatus
from sb_processing.usecases.ports import CURRENT, PREVIOUS
from sb_processing.usecases.refresh_state import RefreshState
from sb_processing.usecases.requests import RefreshRequest, RefreshResult, StatusCounts
from sbprocessing.fakes import (
    CONFIG_FILE, SOURCE_ROOT, STATE_DIR, FakeCheckConfig, FakeScanSource, FakeStateStore, FakeStateStores,
    blocked, entry, scan_of, state_bytes,
)

A, B = entry("a.md", b"alpha"), entry("sub/b.md", b"beta")


class RefreshCase(unittest.TestCase):
    def setUp(self):
        self.check_config = FakeCheckConfig()
        self.scan = FakeScanSource(scan_of([A, B]))
        self.store = FakeStateStore()
        self.stores = FakeStateStores(self.store)

    def refresh(self):
        return RefreshState(self.check_config, self.scan, self.stores).execute(RefreshRequest(CONFIG_FILE))

    def assert_refused(self, code):
        with self.assertRaises(ProcessingError) as raised:
            self.refresh()
        self.assertIs(code, raised.exception.code)
        return raised.exception

    def stored(self):
        return decode_state(self.store.files[CURRENT])


class FirstRefreshTest(RefreshCase):
    def test_every_readable_note_becomes_pending_in_generation_one(self):
        result = self.refresh()

        state = self.stored()
        self.assertEqual(1, state.generation)
        self.assertEqual({NoteStatus.PENDING}, {record.status for record in state.records})
        self.assertEqual(["a.md", "sub/b.md"], [record.source_path for record in state.records])
        self.assertEqual(make_root_id(SOURCE_ROOT), state.root_id)
        self.assertEqual(RefreshResult(True, 1, StatusCounts(2, 0, 0, 0), result.transitions, True), result)

    def test_the_transitions_name_the_paths_without_a_before_status(self):
        result = self.refresh()

        self.assertEqual(
            (Transition("a.md", None, NoteStatus.PENDING), Transition("sub/b.md", None, NoteStatus.PENDING)),
            result.transitions,
        )

    def test_the_first_commit_has_no_previous_generation_to_keep(self):
        self.refresh()

        self.assertEqual(1, self.store.count("commit"))
        self.assertIsNone(self.store.files[PREVIOUS])

    def test_every_p1_scan_error_reason_becomes_a_blocked_record_with_that_reason(self):
        for reason in ScanErrorReason:
            with self.subTest(reason=reason.value):
                self.setUp()
                self.scan.result = scan_of([A], [blocked("bad.md", reason)])

                result = self.refresh()

                record = self.stored().get("bad.md")
                self.assertIs(NoteStatus.BLOCKED, record.status)
                self.assertEqual(reason.value, record.reason)
                self.assertEqual(StatusCounts(1, 0, 1, 0), result.counts)


class WiringTest(RefreshCase):
    def test_the_store_is_opened_for_the_configured_state_dir_and_forbids_the_source_root(self):
        self.refresh()

        self.assertEqual([(STATE_DIR, (SOURCE_ROOT,))], [(o.state_dir, o.forbidden_roots) for o in self.stores.opened])

    def test_the_config_is_required_with_the_given_config_path(self):
        self.refresh()

        self.assertEqual([CONFIG_FILE], [request.config_path for request in self.check_config.requests])

    def test_the_scan_asks_for_the_canonical_root_the_scan_settings_and_no_text(self):
        self.refresh()

        (request,) = self.scan.requests
        self.assertEqual(SOURCE_ROOT, request.source_root)
        self.assertEqual(self.check_config.config.scan, request.settings)
        self.assertFalse(request.keep_text)

    def test_the_result_never_contains_the_absolute_source_root(self):
        result = self.refresh()

        self.assertNotIn(SOURCE_ROOT, repr(result))


class UnchangedRefreshTest(RefreshCase):
    def test_a_second_refresh_of_the_same_scan_writes_nothing_and_reports_unchanged(self):
        self.refresh()
        written = self.store.files[CURRENT]
        self.store.events.clear()

        result = self.refresh()

        self.assertFalse(result.changed)
        self.assertEqual(1, result.generation)
        self.assertEqual((), result.transitions)
        self.assertEqual(StatusCounts(2, 0, 0, 0), result.counts)
        self.assertFalse(self.store.wrote)
        self.assertEqual(written, self.store.files[CURRENT])

    def test_an_unchanged_refresh_takes_the_lock_and_reads_the_state_inside_it(self):
        self.store.files[CURRENT] = state_bytes(A, B)

        self.refresh()

        self.assertEqual(1, self.store.count("exclusive"))


class ChangedRefreshTest(RefreshCase):
    def test_a_changed_note_commits_the_next_generation_and_keeps_the_old_bytes_as_previous(self):
        old = state_bytes(A, B)
        self.store.files[CURRENT] = old
        self.scan.result = scan_of([entry("a.md", b"alpha changed"), B])

        result = self.refresh()

        self.assertTrue(result.changed)
        self.assertEqual(2, result.generation)
        self.assertEqual(old, self.store.files[PREVIOUS])
        self.assertEqual(2, self.stored().generation)
        self.assertEqual((Transition("a.md", NoteStatus.PENDING, NoteStatus.PENDING),), result.transitions)

    def test_a_vanished_source_turns_every_record_into_missing_and_erases_nothing(self):
        self.store.files[CURRENT] = state_bytes(A, B)
        self.scan.result = scan_of()

        result = self.refresh()

        self.assertEqual(StatusCounts(0, 0, 0, 2), result.counts)
        self.assertEqual(2, len(self.stored().records))

    def test_a_failing_directory_sync_after_the_commit_is_reported_not_raised(self):
        self.store.directory_synced = False

        result = self.refresh()

        self.assertTrue(result.changed)
        self.assertFalse(result.directory_synced)


class EmptySourceWithoutStateTest(RefreshCase):
    def setUp(self):
        super().setUp()
        self.scan.result = scan_of()

    def test_nothing_is_locked_created_or_written(self):
        result = self.refresh()

        self.assertFalse(result.changed)
        self.assertEqual(0, result.generation)
        self.assertEqual(StatusCounts(0, 0, 0, 0), result.counts)
        self.assertEqual((), result.transitions)
        self.assertEqual(0, self.store.count("exclusive"))
        self.assertFalse(self.store.wrote)

    def test_a_scan_with_only_errors_is_not_empty(self):
        self.scan.result = scan_of([], [blocked("x.md")])

        result = self.refresh()

        self.assertTrue(result.changed)
        self.assertEqual(1, self.store.count("exclusive"))

    def test_a_previous_generation_without_a_current_state_is_not_nothing(self):
        self.store.files[PREVIOUS] = state_bytes(A)

        error = self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

        self.assertIn("recover", error.message)
        self.assertFalse(self.store.wrote)


class FailClosedLoadingTest(RefreshCase):
    def test_a_corrupt_current_state_is_refused_with_the_way_forward_and_nothing_is_written(self):
        self.store.files[CURRENT] = state_bytes(A)[:-5]

        error = self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

        self.assertIn("recover", error.message)
        self.assertIn("rebuild", error.message)
        self.assertFalse(self.store.wrote)

    def test_a_missing_current_with_a_valid_previous_is_corrupt_not_empty(self):
        self.store.files[PREVIOUS] = state_bytes(A)

        self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

        self.assertFalse(self.store.wrote)

    def test_a_missing_current_with_a_corrupt_previous_is_corrupt_too(self):
        self.store.files[PREVIOUS] = b"garbage"

        self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

    def test_an_unsupported_schema_is_refused_and_the_file_is_not_touched(self):
        data = state_bytes(A).replace(b'"schema_version":1', b'"schema_version":2')
        self.store.files[CURRENT] = data

        self.assert_refused(ProcessingErrorCode.STATE_UNSUPPORTED)

        self.assertEqual(data, self.store.files[CURRENT])
        self.assertFalse(self.store.wrote)

    def test_a_state_of_another_source_root_is_refused(self):
        self.store.files[CURRENT] = state_bytes(A, source_root="/fake/another-root")

        error = self.assert_refused(ProcessingErrorCode.STATE_ROOT_MISMATCH)

        self.assertIn("rebuild", error.message)
        self.assertFalse(self.store.wrote)

    def test_the_refusal_names_no_source_root(self):
        self.store.files[CURRENT] = state_bytes(A, source_root="/fake/another-root")

        error = self.assert_refused(ProcessingErrorCode.STATE_ROOT_MISMATCH)

        self.assertNotIn(SOURCE_ROOT, str(error))
        self.assertNotIn("/fake/another-root", str(error))

    def test_an_unreadable_state_is_not_given_the_repair_hint(self):
        self.store.files[CURRENT] = state_bytes(A)
        self.store.read_errors[CURRENT] = ProcessingError(ProcessingErrorCode.STATE_UNSAFE, "the state is a link")

        error = self.assert_refused(ProcessingErrorCode.STATE_UNSAFE)

        self.assertNotIn("rebuild", error.message)

    def test_a_held_lock_is_reported_as_it_is(self):
        self.store.locked = True

        error = self.assert_refused(ProcessingErrorCode.STATE_LOCKED)

        self.assertNotIn("rebuild", error.message)
        self.assertFalse(self.store.wrote)


class FailuresBeforeAnyStateChangeTest(RefreshCase):
    def test_a_config_error_stops_before_the_store_and_the_scan(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "no good")
        self.check_config = FakeCheckConfig(error=error)

        with self.assertRaises(SecondBrainError) as raised:
            self.refresh()

        self.assertIs(error, raised.exception)
        self.assertEqual([], self.stores.opened)
        self.assertEqual([], self.scan.requests)
        self.assertEqual([], self.store.events)

    def test_a_fatal_scan_error_propagates_unchanged_and_the_state_stays(self):
        old = state_bytes(A)
        self.store.files[CURRENT] = old
        error = SecondBrainError(ErrorCode.IO_ERROR, "the source root could not be listed")
        self.scan.error = error

        with self.assertRaises(SecondBrainError) as raised:
            self.refresh()

        self.assertIs(error, raised.exception)
        self.assertFalse(self.store.wrote)
        self.assertEqual(old, self.store.files[CURRENT])
        self.assertEqual(0, self.store.count("exclusive"))


if __name__ == "__main__":
    unittest.main()
