"""P3.1 end to end: real temporary directories, the real P1 adapters and the real state store.

The two backlog claims, each as tests named after what they claim: "a changed source re-enters pending" and
"the state can be rebuilt and recovered". Synthetic data only; nothing outside the temporary base is touched.
"""

import errno
import hashlib
import os
import stat
import unittest
from unittest import mock

from fs_helpers import open_ignores_permission_bits
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.index_snapshot import make_root_id
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.usecases.requests import RecoveryAction, StatusCounts
from sbprocessing.tree_support import ProcessingWorld, picture, read_bytes, write_bytes
from security.hostile_tree import build_normal_tree
from security.tree_snapshot import exact_snapshot
from security.world import write_text

NOTES = {"a.md": "# alpha\n\nalpha note body\n", "sub/b.md": "# beta\n\nbeta note\n"}
PENDING, DONE, BLOCKED, MISSING = "pending", "done", "blocked", "missing"
TOO_LARGE_BYTES = 8 * 1024 * 1024 + 1


class AcceptanceWorld(ProcessingWorld):
    def setUp(self):
        super().setUp()
        for relative, text in NOTES.items():
            self.write_note(relative, text)

    def assert_refused(self, code, operation=None):
        with self.assertRaises(ProcessingError) as raised:
            (operation or self.refresh)()
        self.assertIs(code, raised.exception.code)
        return raised.exception

    def settle_everything(self):
        for relative in NOTES:
            self.mark_done(relative)


class FirstRefreshTest(AcceptanceWorld):
    def test_the_first_refresh_makes_every_note_pending_in_generation_one(self):
        result = self.refresh()

        self.assertTrue(result.changed)
        self.assertEqual(1, result.generation)
        self.assertEqual(StatusCounts(2, 0, 0, 0), result.counts)
        self.assertEqual({"a.md": PENDING, "sub/b.md": PENDING}, self.statuses())
        self.assertEqual(1, self.current().generation)
        self.assertEqual(make_root_id(self.source), self.current().root_id)

    def test_the_state_files_are_private_and_nothing_else_is_created(self):
        self.refresh()

        self.assertEqual(0o700, stat.S_IMODE(os.lstat(self.processing_dir).st_mode))
        for name in ("state.json", "lock"):
            with self.subTest(file=name):
                self.assertEqual(0o600, stat.S_IMODE(os.lstat(os.path.join(self.processing_dir, name)).st_mode))
        self.assertEqual(["lock", "state.json"], self.processing_files())

    def test_nothing_is_written_under_the_source_root(self):
        before = exact_snapshot(self.source)

        self.refresh()

        self.assertEqual(before, exact_snapshot(self.source))

    def test_the_result_does_not_contain_the_absolute_source_root(self):
        self.assertNotIn(self.source, repr(self.refresh()))
        self.assertNotIn(self.source, self.state_bytes().decode("ascii"))

    def test_normal_notes_of_a_nested_tree_are_all_found(self):
        build_normal_tree(self)

        self.refresh()

        self.assertEqual({"a.md", "sub/b.md", "sub/deep/c.markdown"}, set(self.statuses()))


class UnchangedRefreshTest(AcceptanceWorld):
    def test_a_second_refresh_changes_nothing_not_even_the_inode_or_the_mtime(self):
        self.refresh()
        info, data, files = os.lstat(self.state_path), self.state_bytes(), self.processing_files()

        result = self.refresh()

        after = os.lstat(self.state_path)
        self.assertFalse(result.changed)
        self.assertEqual(1, result.generation)
        self.assertEqual(data, self.state_bytes())
        self.assertEqual((info.st_ino, info.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.assertEqual(files, self.processing_files())
        self.assertFalse(os.path.lexists(self.prev_path))

    def test_the_whole_state_tree_is_identical_after_an_unchanged_refresh(self):
        self.refresh()
        before = self.state_tree_picture()

        self.refresh()

        self.assertEqual(before, self.state_tree_picture())

    def test_a_changed_refresh_keeps_the_old_generation_as_previous(self):
        self.refresh()
        first = self.state_bytes()
        self.write_note("a.md", "# alpha\n\nedited\n")

        result = self.refresh()

        self.assertEqual(2, result.generation)
        self.assertEqual(first, read_bytes(self.prev_path))
        self.assertEqual(["lock", "state.json", "state.prev.json"], self.processing_files())

    def test_an_empty_source_without_any_state_creates_nothing_at_all(self):
        for relative in NOTES:
            os.unlink(self.note(relative))
        before = picture(self.base)

        result = self.refresh()

        self.assertFalse(result.changed)
        self.assertEqual(0, result.generation)
        self.assertEqual(before, picture(self.base))
        self.assertFalse(os.path.lexists(self.state))


class SettledNotesTest(AcceptanceWorld):
    def test_mark_done_then_an_unchanged_refresh_keeps_the_note_done(self):
        self.refresh()
        self.mark_done("a.md")

        result = self.refresh()

        self.assertFalse(result.changed)
        self.assertEqual({"a.md": DONE, "sub/b.md": PENDING}, self.statuses())
        self.assertEqual(self.records()["a.md"].sha256, self.records()["a.md"].done_sha256)

    def test_mark_done_with_a_stale_fingerprint_is_refused_and_writes_nothing(self):
        self.refresh()
        stale = self.records()["a.md"].sha256
        self.write_note("a.md", "# alpha\n\nchanged after the fingerprint was taken\n")
        self.refresh()
        before = self.state_tree_picture()

        self.assert_refused(
            ProcessingErrorCode.STALE_FINGERPRINT, lambda: self.processing.mark_done(self.config, "a.md", stale)
        )

        self.assertEqual(before, self.state_tree_picture())


class ChangedSourceReEntersPendingTest(AcceptanceWorld):
    def setUp(self):
        super().setUp()
        self.refresh()
        self.settle_everything()
        self.done_hash = self.records()["a.md"].sha256

    def test_one_appended_byte_turns_a_done_note_pending_and_clears_done_sha256(self):
        with open(self.note("a.md"), "ab") as handle:
            handle.write(b"\n")

        result = self.refresh()

        record = self.records()["a.md"]
        self.assertTrue(result.changed)
        self.assertEqual((PENDING, None), (record.status.value, record.done_sha256))
        self.assertNotEqual(self.done_hash, record.sha256)
        self.assertEqual(DONE, self.statuses()["sub/b.md"])

    def test_changing_the_note_back_to_the_old_bytes_is_still_pending(self):
        original = read_bytes(self.note("a.md"))
        write_bytes(self.note("a.md"), original + b"more\n")
        self.refresh()

        write_bytes(self.note("a.md"), original)
        self.refresh()

        self.assertEqual((PENDING, None), (self.statuses()["a.md"], self.records()["a.md"].done_sha256))

    def test_touching_only_the_mtime_keeps_the_note_done_and_writes_nothing(self):
        before = self.state_bytes()
        os.utime(self.note("a.md"), (1_000_000, 1_000_000))

        result = self.refresh()

        self.assertFalse(result.changed)
        self.assertEqual(before, self.state_bytes())
        self.assertEqual(DONE, self.statuses()["a.md"])

    def test_rewriting_the_same_bytes_keeps_the_note_done(self):
        write_bytes(self.note("a.md"), read_bytes(self.note("a.md")))

        result = self.refresh()

        self.assertFalse(result.changed)
        self.assertEqual(DONE, self.statuses()["a.md"])

    def test_a_new_note_appears_as_pending(self):
        self.write_note("sub/new.md", "# new\n")

        self.refresh()

        self.assertEqual({"a.md": DONE, "sub/b.md": DONE, "sub/new.md": PENDING}, self.statuses())


class DisappearingNotesTest(AcceptanceWorld):
    def setUp(self):
        super().setUp()
        self.refresh()
        self.settle_everything()
        self.done_hash = self.records()["a.md"].sha256
        self.original = read_bytes(self.note("a.md"))

    def test_a_deleted_done_note_is_missing_and_remembers_what_was_settled(self):
        os.unlink(self.note("a.md"))

        self.refresh()

        record = self.records()["a.md"]
        self.assertEqual((MISSING, None, self.done_hash), (record.status.value, record.sha256, record.done_sha256))

    def test_restoring_identical_bytes_makes_the_note_done_again(self):
        os.unlink(self.note("a.md"))
        self.refresh()

        write_bytes(self.note("a.md"), self.original)
        self.refresh()

        self.assertEqual(DONE, self.statuses()["a.md"])

    def test_restoring_different_bytes_makes_the_note_pending_and_forgets_the_old_fact(self):
        os.unlink(self.note("a.md"))
        self.refresh()

        write_bytes(self.note("a.md"), self.original + b"different\n")
        self.refresh()

        self.assertEqual((PENDING, None), (self.statuses()["a.md"], self.records()["a.md"].done_sha256))

    def test_a_renamed_note_is_a_disappearance_plus_a_new_pending_path(self):
        os.rename(self.note("a.md"), self.note("renamed.md"))

        self.refresh()

        self.assertEqual({"a.md": MISSING, "renamed.md": PENDING, "sub/b.md": DONE}, self.statuses())
        self.assertEqual(self.done_hash, self.records()["a.md"].done_sha256)

    def test_an_emptied_source_never_erases_a_fact(self):
        for relative in NOTES:
            os.unlink(self.note(relative))

        self.refresh()

        self.assertEqual({"a.md": MISSING, "sub/b.md": MISSING}, self.statuses())
        self.assertTrue(all(record.done_sha256 for record in self.records().values()))

    def test_an_unmounted_source_looks_like_an_empty_directory_and_erases_nothing(self):
        moved = self.source + "-away"
        os.rename(self.source, moved)
        os.mkdir(self.source)

        result = self.refresh()
        self.assertEqual(StatusCounts(0, 0, 0, 2), result.counts)

        os.rmdir(self.source)
        os.rename(moved, self.source)
        self.refresh()

        self.assertEqual({"a.md": DONE, "sub/b.md": DONE}, self.statuses())
        self.assertEqual(5, self.current().generation)  # 1 refresh, 2 settled notes, 1 unmounted, 1 restored


class BlockedNotesTest(AcceptanceWorld):
    def setUp(self):
        super().setUp()
        self.refresh()
        self.mark_done("a.md")
        self.original = read_bytes(self.note("a.md"))

    def assert_blocked(self, relative, broken, reason):
        write_bytes(self.note(relative), broken)
        self.refresh()
        record = self.records()[relative]
        self.assertEqual((BLOCKED, reason, None, None), (record.status.value, record.reason, record.sha256, record.size_bytes))
        return record

    def test_a_note_that_is_not_utf8_is_blocked_with_the_p1_reason(self):
        record = self.assert_blocked("sub/b.md", b"\xff\xfe not utf-8\n", "not_utf8")

        self.assertIsNone(record.done_sha256)

    def test_a_note_with_a_nul_character_is_blocked_with_the_p1_reason(self):
        self.assert_blocked("sub/b.md", b"text\x00more\n", "has_nul")

    def test_a_note_that_is_too_large_is_blocked_with_the_p1_reason(self):
        self.assert_blocked("sub/b.md", b"x" * TOO_LARGE_BYTES, "too_large")

    @unittest.skipIf(open_ignores_permission_bits(), "process bypasses file permission bits (root or CAP_DAC_OVERRIDE)")
    def test_an_unreadable_note_is_blocked_with_the_p1_reason(self):
        os.chmod(self.note("sub/b.md"), 0)

        self.refresh()

        self.assertEqual((BLOCKED, "unreadable"), (self.statuses()["sub/b.md"], self.records()["sub/b.md"].reason))

    def test_a_note_the_operating_system_refuses_to_open_is_blocked_as_unreadable_and_fixed_when_it_opens(self):
        real_open = os.open

        def refuse_b(path, flags, *arguments, **options):
            if path in ("b.md", b"b.md") and options.get("dir_fd") is not None:
                raise PermissionError(errno.EACCES, "denied")
            return real_open(path, flags, *arguments, **options)

        with mock.patch("os.open", refuse_b), mock.patch("os.supports_dir_fd", os.supports_dir_fd | {refuse_b}):
            self.refresh()
        record = self.records()["sub/b.md"]
        self.assertEqual((BLOCKED, "unreadable", None), (record.status.value, record.reason, record.sha256))

        self.refresh()

        self.assertEqual(PENDING, self.statuses()["sub/b.md"])

    def test_fixing_a_blocked_note_makes_it_pending(self):
        write_bytes(self.note("sub/b.md"), b"\xff")
        self.refresh()

        write_bytes(self.note("sub/b.md"), b"# fixed\n")
        self.refresh()

        self.assertEqual(PENDING, self.statuses()["sub/b.md"])
        self.assertIsNone(self.records()["sub/b.md"].reason)

    def test_a_done_note_that_becomes_unreadable_keeps_its_fact_and_is_done_again_when_the_bytes_return(self):
        write_bytes(self.note("a.md"), self.original + b"\x00")
        self.refresh()
        record = self.records()["a.md"]
        self.assertEqual((BLOCKED, "has_nul"), (record.status.value, record.reason))
        self.assertIsNotNone(record.done_sha256)

        write_bytes(self.note("a.md"), self.original)
        self.refresh()

        self.assertEqual(DONE, self.statuses()["a.md"])

    def test_a_blocked_done_note_that_returns_with_other_bytes_is_pending(self):
        write_bytes(self.note("a.md"), b"\xff")
        self.refresh()

        write_bytes(self.note("a.md"), self.original + b"other\n")
        self.refresh()

        self.assertEqual((PENDING, None), (self.statuses()["a.md"], self.records()["a.md"].done_sha256))


class RecoverTest(AcceptanceWorld):
    def two_generations(self):
        self.refresh()
        self.first = self.state_bytes()
        self.write_note("a.md", "# alpha\n\nsecond generation\n")
        self.refresh()
        self.second = self.state_bytes()

    def truncate_current(self):
        write_bytes(self.state_path, self.state_bytes()[:-9])

    def test_a_corrupt_current_state_is_refused_by_refresh_and_not_one_byte_of_the_state_tree_changes(self):
        self.two_generations()
        self.truncate_current()
        before = self.state_tree_picture()

        error = self.assert_refused(ProcessingErrorCode.STATE_CORRUPT)

        self.assertIn("recover", error.message)
        self.assertEqual(before, self.state_tree_picture())

    def test_recover_restores_the_previous_generation_and_quarantines_the_damaged_file(self):
        self.two_generations()
        damaged = self.state_bytes()[:-9]
        write_bytes(self.state_path, damaged)

        report = self.recover()

        self.assertIs(RecoveryAction.RESTORED_FROM_PREVIOUS, report.action)
        self.assertEqual(("state-1.json",), report.quarantined)
        self.assertEqual(self.first, self.state_bytes())
        self.assertEqual(damaged, read_bytes(os.path.join(self.quarantine_dir, "state-1.json")))

    def test_a_refresh_after_recover_re_derives_the_lost_generation_byte_for_byte(self):
        self.two_generations()
        self.truncate_current()
        self.recover()

        self.refresh()

        self.assertEqual(self.second, self.state_bytes())

    def test_a_fact_that_was_settled_only_in_the_lost_generation_is_pending_again(self):
        self.refresh()
        self.mark_done("a.md")
        self.truncate_current()
        self.recover()

        self.refresh()

        self.assertEqual({"a.md": PENDING, "sub/b.md": PENDING}, self.statuses())

    def test_both_generations_corrupt_are_quarantined_and_the_next_refresh_makes_everything_pending(self):
        self.two_generations()
        self.truncate_current()
        write_bytes(self.prev_path, b"not json")

        report = self.recover()

        self.assertIs(RecoveryAction.REBUILT_EMPTY, report.action)
        self.assertEqual(["prev-1.json", "state-1.json"], self.quarantine_files())
        self.assertFalse(os.path.lexists(self.state_path))
        self.refresh()
        self.assertEqual(1, self.current().generation)
        self.assertEqual({"a.md": PENDING, "sub/b.md": PENDING}, self.statuses())

    def test_recover_leaves_a_valid_state_byte_identical(self):
        self.two_generations()
        before = self.state_tree_picture()

        report = self.recover()

        self.assertIs(RecoveryAction.NONE, report.action)
        self.assertEqual(before, self.state_tree_picture())

    def test_recover_removes_orphan_temporaries_and_reports_them(self):
        self.refresh()
        write_bytes(os.path.join(self.processing_dir, ".state-orphan.tmp"), b"half")

        report = self.recover()

        self.assertEqual((".state-orphan.tmp",), report.removed_temporaries)
        self.assertEqual(["lock", "state.json"], self.processing_files())

    def test_recover_with_no_state_directory_is_absent_and_creates_nothing(self):
        before = picture(self.base)

        report = self.recover()

        self.assertIs(RecoveryAction.ABSENT, report.action)
        self.assertEqual(before, picture(self.base))

    def test_the_index_directory_is_never_touched_by_recover(self):
        self.two_generations()
        write_bytes(os.path.join(self.state, "index", "index.sqlite"), b"pretend index")
        self.truncate_current()
        before = picture(os.path.join(self.state, "index"))

        self.recover()

        self.assertEqual(before, picture(os.path.join(self.state, "index")))


class RebuildTest(AcceptanceWorld):
    def test_rebuild_quarantines_both_generations_and_starts_again_at_generation_one(self):
        self.refresh()
        self.mark_done("a.md")
        previous, current = read_bytes(self.prev_path), self.state_bytes()

        result = self.rebuild()

        self.assertEqual(["prev-1.json", "state-1.json"], self.quarantine_files())
        self.assertEqual(previous, read_bytes(os.path.join(self.quarantine_dir, "prev-1.json")))
        self.assertEqual(current, read_bytes(os.path.join(self.quarantine_dir, "state-1.json")))
        self.assertEqual((True, 1), (result.changed, result.generation))
        self.assertEqual({"a.md": PENDING, "sub/b.md": PENDING}, self.statuses())
        self.assertFalse(os.path.lexists(self.prev_path))

    def test_rebuilding_an_unchanged_tree_twice_gives_byte_identical_state(self):
        self.refresh()
        self.rebuild()
        first = self.state_bytes()

        self.rebuild()

        self.assertEqual(first, self.state_bytes())
        self.assertEqual(["state-1.json", "state-2.json"], self.quarantine_files())

    def test_rebuild_is_the_way_out_of_a_corrupt_state(self):
        self.refresh()
        write_bytes(self.state_path, b"garbage")

        self.rebuild()

        self.assertEqual(1, self.current().generation)
        self.assertEqual(b"garbage", read_bytes(os.path.join(self.quarantine_dir, "state-1.json")))

    def test_rebuild_without_any_state_behaves_like_the_first_refresh(self):
        result = self.rebuild()

        self.assertEqual(1, result.generation)
        self.assertFalse(os.path.lexists(self.quarantine_dir))
        self.assertEqual({"a.md": PENDING, "sub/b.md": PENDING}, self.statuses())

    def test_a_state_of_another_source_root_fails_closed_and_rebuild_resolves_it(self):
        self.refresh()
        elsewhere = os.path.join(self.base, "other-source")
        write_text(os.path.join(elsewhere, "z.md"), "# z\n")
        self.write_config(source=elsewhere)
        before = self.state_tree_picture()

        error = self.assert_refused(ProcessingErrorCode.STATE_ROOT_MISMATCH)

        self.assertIn("rebuild", error.message)
        self.assertEqual(before, self.state_tree_picture())
        self.assertFalse(self.show().root_matches)
        self.rebuild()
        self.assertEqual({"z.md": PENDING}, self.statuses())
        self.assertEqual(make_root_id(elsewhere), self.current().root_id)


class UnsupportedStateTest(AcceptanceWorld):
    def test_an_unknown_schema_or_kind_is_refused_and_the_file_is_not_overwritten(self):
        self.refresh()
        good = self.state_bytes()
        for label, old, new in (
            ("schema", b'"schema_version":1', b'"schema_version":2'),
            ("kind", b"second-brain-processing-state", b"second-brain-other-state"),
        ):
            with self.subTest(change=label):
                write_bytes(self.state_path, good.replace(old, new))
                altered = self.state_bytes()
                before = self.state_tree_picture()

                self.assert_refused(ProcessingErrorCode.STATE_UNSUPPORTED)

                self.assertEqual(altered, self.state_bytes())
                self.assertEqual(before, self.state_tree_picture())


class ConfigAndSourceErrorsTest(AcceptanceWorld):
    def operations(self):
        yield "refresh", lambda: self.processing.refresh(self.config)
        yield "recover", lambda: self.processing.recover(self.config)
        yield "rebuild", lambda: self.processing.rebuild(self.config)
        yield "show", lambda: self.processing.show(self.config)
        yield "mark_done", lambda: self.processing.mark_done(self.config, "a.md", "0" * 64)

    def assert_every_operation_fails_with_a_p1_error_and_creates_nothing(self, code):
        before = picture(self.base)
        for name, operation in self.operations():
            with self.subTest(operation=name):
                with self.assertRaises(SecondBrainError) as raised:
                    operation()
                self.assertIs(code, raised.exception.code)
        self.assertEqual(before, picture(self.base))
        self.assertFalse(os.path.lexists(self.state))
        self.assertFalse(os.path.lexists(os.path.join(self.source, "processing")))

    def test_a_missing_config_file(self):
        os.unlink(self.config)

        self.assert_every_operation_fails_with_a_p1_error_and_creates_nothing(ErrorCode.CONFIG_INVALID)

    def test_an_invalid_config_file(self):
        write_text(self.config, "this is = not [valid\n")

        self.assert_every_operation_fails_with_a_p1_error_and_creates_nothing(ErrorCode.CONFIG_INVALID)

    def test_a_state_directory_inside_the_source_root(self):
        self.write_config(state=os.path.join(self.source, "state"))

        self.assert_every_operation_fails_with_a_p1_error_and_creates_nothing(ErrorCode.CONFIG_INVALID)

    def test_a_source_root_that_does_not_exist(self):
        self.write_config(source=os.path.join(self.base, "no-such-source"))

        self.assert_every_operation_fails_with_a_p1_error_and_creates_nothing(ErrorCode.CONFIG_INVALID)

    def test_a_source_error_after_a_good_refresh_leaves_the_state_exactly_as_it_was(self):
        self.refresh()
        before = self.state_tree_picture()
        self.write_config(source=os.path.join(self.base, "no-such-source"))

        with self.assertRaises(SecondBrainError):
            self.refresh()

        self.assertEqual(before, self.state_tree_picture())


class ShowTest(AcceptanceWorld):
    def test_show_without_a_state_reports_absence_and_creates_nothing(self):
        before = picture(self.base)

        summary = self.show()

        self.assertFalse(summary.present)
        self.assertEqual(before, picture(self.base))

    def test_show_summarises_the_state_and_leaves_the_tree_untouched(self):
        self.refresh()
        self.mark_done("a.md")
        before = self.state_tree_picture()

        summary = self.show()

        self.assertEqual((True, 2, StatusCounts(1, 1, 0, 0), True, True), (summary.present, summary.generation, summary.counts, summary.root_matches, summary.previous_present))
        self.assertEqual(before, self.state_tree_picture())

    def test_show_refuses_a_corrupt_state_and_repairs_nothing(self):
        self.refresh()
        write_bytes(self.state_path, b"{")
        before = self.state_tree_picture()

        self.assert_refused(ProcessingErrorCode.STATE_CORRUPT, self.show)

        self.assertEqual(before, self.state_tree_picture())


class DeterminismTest(AcceptanceWorld):
    def test_the_same_source_and_history_give_byte_identical_state_in_two_state_directories(self):
        second_state = os.path.join(self.base, "state-two", "second-brain")
        second_config = write_text(os.path.join(self.base, "config", "second.toml"), self.config_text(state=second_state))

        for config in (self.config, second_config):
            self.processing.refresh(config)
            self.processing.mark_done(config, "a.md", hashlib.sha256(read_bytes(self.note("a.md"))).hexdigest())
            write_bytes(self.note("sub/b.md"), b"# beta changed\n")
            self.processing.refresh(config)
            write_bytes(self.note("sub/b.md"), NOTES["sub/b.md"].encode("utf-8"))

        self.assertEqual(self.state_bytes(), read_bytes(os.path.join(second_state, "processing", "state.json")))


if __name__ == "__main__":
    unittest.main()
