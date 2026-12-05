import hashlib
import random
import re
import unittest
from dataclasses import FrozenInstanceError

from hermes_second_brain.domain.scan import ScanEntry, ScanError, ScanErrorReason, ScanResult
from sb_processing.domain.reconcile import Reconciled, Transition, reconcile
from sb_processing.domain.state import NoteRecord, NoteStatus, ProcessingState, SCHEMA_VERSION, empty_state

PENDING, DONE, BLOCKED, MISSING = NoteStatus.PENDING, NoteStatus.DONE, NoteStatus.BLOCKED, NoteStatus.MISSING


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


ROOT = sha("root")
X, Y = sha("old bytes"), sha("new bytes")


def state_of(*records, generation=7):
    return ProcessingState(SCHEMA_VERSION, ROOT, generation, tuple(records))


def readable(path, digest, size=5):
    return ScanEntry(path, digest, size)


def scan_of(entries=(), errors=()):
    return ScanResult(tuple(entries), tuple(errors))


def blocked_scan(path, reason):
    return scan_of(errors=[ScanError(path, ScanErrorReason(reason))])


PATH = "n.md"


class TransitionTableTest(unittest.TestCase):
    """Every cell of the 5x3 table of PENDING_STATE_CONTRACT section 5 (15 cells, kept/cleared variants split out)."""

    def cells(self):
        pending = NoteRecord.pending(PATH, X, 5)
        done = NoteRecord.done(PATH, X, 5)
        blocked_kept = NoteRecord.blocked(PATH, "unreadable", X)
        blocked_plain = NoteRecord.blocked(PATH, "unreadable")
        missing_kept = NoteRecord.missing(PATH, X)
        missing_plain = NoteRecord.missing(PATH)
        read_x, read_y = scan_of([readable(PATH, X)]), scan_of([readable(PATH, Y, 9)])
        block = blocked_scan(PATH, "not_utf8")
        absent = scan_of()
        return [
            # (cell, previous record or None, scan, expected record)
            ("none/READABLE", None, read_x, NoteRecord.pending(PATH, X, 5)),
            ("none/BLOCKED", None, block, NoteRecord.blocked(PATH, "not_utf8")),
            ("pending/READABLE same", pending, read_x, pending),
            ("pending/READABLE new hash", pending, read_y, NoteRecord.pending(PATH, Y, 9)),
            ("pending/BLOCKED", pending, block, NoteRecord.blocked(PATH, "not_utf8")),
            ("pending/ABSENT", pending, absent, NoteRecord.missing(PATH)),
            ("done/READABLE same hash", done, read_x, done),
            ("done/READABLE other hash clears done_sha256", done, read_y, NoteRecord.pending(PATH, Y, 9)),
            ("done/BLOCKED keeps done_sha256", done, block, NoteRecord.blocked(PATH, "not_utf8", X)),
            ("done/ABSENT keeps done_sha256", done, absent, NoteRecord.missing(PATH, X)),
            ("blocked(kept)/READABLE equal -> done", blocked_kept, read_x, NoteRecord.done(PATH, X, 5)),
            ("blocked(kept)/READABLE other -> pending cleared", blocked_kept, read_y, NoteRecord.pending(PATH, Y, 9)),
            ("blocked(none)/READABLE -> pending", blocked_plain, read_x, NoteRecord.pending(PATH, X, 5)),
            ("blocked(kept)/BLOCKED new reason keeps", blocked_kept, block, NoteRecord.blocked(PATH, "not_utf8", X)),
            ("blocked(none)/BLOCKED new reason", blocked_plain, block, NoteRecord.blocked(PATH, "not_utf8")),
            ("blocked(kept)/ABSENT keeps", blocked_kept, absent, NoteRecord.missing(PATH, X)),
            ("blocked(none)/ABSENT", blocked_plain, absent, NoteRecord.missing(PATH)),
            ("missing(kept)/READABLE equal -> done", missing_kept, read_x, NoteRecord.done(PATH, X, 5)),
            ("missing(kept)/READABLE other -> pending cleared", missing_kept, read_y, NoteRecord.pending(PATH, Y, 9)),
            ("missing(none)/READABLE -> pending", missing_plain, read_x, NoteRecord.pending(PATH, X, 5)),
            ("missing(kept)/BLOCKED keeps", missing_kept, block, NoteRecord.blocked(PATH, "not_utf8", X)),
            ("missing(none)/BLOCKED", missing_plain, block, NoteRecord.blocked(PATH, "not_utf8")),
            ("missing(kept)/ABSENT unchanged", missing_kept, absent, missing_kept),
            ("missing(none)/ABSENT unchanged", missing_plain, absent, missing_plain),
        ]

    def test_every_cell(self):
        for label, previous, scan, expected in self.cells():
            with self.subTest(label):
                state = state_of(*([previous] if previous else []))

                result = reconcile(state, scan)

                self.assertEqual((expected,), result.state.records)
                self.assertEqual(previous != expected, result.changed)

    def test_each_cell_of_the_table_is_covered(self):
        covered = {re.sub(r"\(.*?\)", "", label.split(" ")[0]) for label, *_ in self.cells()}

        everything = {f"{previous}/{observation}" for previous in ("pending", "done", "blocked", "missing") for observation in ("READABLE", "BLOCKED", "ABSENT")}
        self.assertEqual(everything | {"none/READABLE", "none/BLOCKED"}, covered)  # none/ABSENT cannot occur

    def test_the_transition_reports_the_statuses_before_and_after(self):
        result = reconcile(state_of(NoteRecord.done(PATH, X, 5)), scan_of([readable(PATH, Y)]))

        self.assertEqual((Transition(PATH, DONE, PENDING),), result.transitions)

    def test_a_new_path_has_no_before_status(self):
        result = reconcile(empty_state(ROOT), scan_of([readable(PATH, X)]))

        self.assertEqual((Transition(PATH, None, PENDING),), result.transitions)

    def test_pending_to_pending_with_new_bytes_is_a_real_transition(self):
        result = reconcile(state_of(NoteRecord.pending(PATH, X, 5)), scan_of([readable(PATH, Y, 6)]))

        self.assertTrue(result.changed)
        self.assertEqual((Transition(PATH, PENDING, PENDING),), result.transitions)

    def test_size_only_change_of_a_pending_note_is_a_real_transition(self):
        result = reconcile(state_of(NoteRecord.pending(PATH, X, 5)), scan_of([readable(PATH, X, 6)]))

        self.assertTrue(result.changed)
        self.assertEqual(6, result.state.get(PATH).size_bytes)

    def test_a_blocked_note_with_a_new_reason_is_a_transition_from_blocked_to_blocked(self):
        result = reconcile(state_of(NoteRecord.blocked(PATH, "unreadable")), blocked_scan(PATH, "has_nul"))

        self.assertEqual((Transition(PATH, BLOCKED, BLOCKED),), result.transitions)

    def test_every_scan_error_reason_blocks_a_note(self):
        for reason in ScanErrorReason:
            with self.subTest(reason=reason.value):
                result = reconcile(empty_state(ROOT), scan_of(errors=[ScanError(PATH, reason)]))

                self.assertEqual(NoteRecord.blocked(PATH, reason.value), result.state.get(PATH))


class AcceptanceTest(unittest.TestCase):
    def test_a_changed_done_note_re_enters_pending(self):
        done = state_of(NoteRecord.done(PATH, X, 5))

        changed = reconcile(done, scan_of([readable(PATH, Y)])).state

        self.assertEqual(NoteRecord.pending(PATH, Y, 5), changed.get(PATH))

    def test_bytes_reverting_to_the_old_content_are_pending_not_done(self):
        done = state_of(NoteRecord.done(PATH, X, 5))
        edited = reconcile(done, scan_of([readable(PATH, Y)])).state

        reverted = reconcile(edited, scan_of([readable(PATH, X)])).state

        self.assertEqual(NoteRecord.pending(PATH, X, 5), reverted.get(PATH))

    def test_a_done_note_that_is_unreadable_for_a_while_is_done_again_with_the_same_bytes(self):
        done = state_of(NoteRecord.done(PATH, X, 5))
        blocked = reconcile(done, blocked_scan(PATH, "unreadable")).state

        back = reconcile(blocked, scan_of([readable(PATH, X)])).state

        self.assertEqual(NoteRecord.done(PATH, X, 5), back.get(PATH))

    def test_a_done_note_that_returns_with_other_bytes_after_missing_is_pending(self):
        done = state_of(NoteRecord.done(PATH, X, 5))
        gone = reconcile(done, scan_of()).state

        back = reconcile(gone, scan_of([readable(PATH, Y)])).state

        self.assertEqual(NoteRecord.pending(PATH, Y, 5), back.get(PATH))


class NoChangeTest(unittest.TestCase):
    def test_an_unchanged_observation_returns_the_very_same_state_object(self):
        state = state_of(NoteRecord.done("a.md", X, 5), NoteRecord.pending("b.md", Y, 5), NoteRecord.blocked("c.md", "has_nul"), NoteRecord.missing("d.md", X))
        scan = scan_of([readable("a.md", X), readable("b.md", Y)], [ScanError("c.md", ScanErrorReason.HAS_NUL)])

        result = reconcile(state, scan)

        self.assertIs(state, result.state)
        self.assertFalse(result.changed)
        self.assertEqual((), result.transitions)
        self.assertEqual(7, result.state.generation)

    def test_an_empty_state_and_an_empty_scan_stay_generation_zero(self):
        state = empty_state(ROOT)

        result = reconcile(state, scan_of())

        self.assertIs(state, result.state)
        self.assertFalse(result.changed)
        self.assertEqual(0, result.state.generation)

    def test_reconciling_the_same_scan_twice_changes_nothing_the_second_time(self):
        scan = scan_of([readable("a.md", X)], [ScanError("b.md", ScanErrorReason.NOT_UTF8)])
        first = reconcile(empty_state(ROOT), scan)

        second = reconcile(first.state, scan)

        self.assertTrue(first.changed)
        self.assertFalse(second.changed)
        self.assertIs(first.state, second.state)


class ChangedStateTest(unittest.TestCase):
    def test_the_generation_grows_by_exactly_one_and_only_changed_records_differ(self):
        untouched = (NoteRecord.done("a.md", X, 5), NoteRecord.blocked("c.md", "has_nul"), NoteRecord.missing("d.md", X))
        state = state_of(untouched[0], NoteRecord.pending("b.md", X, 5), *untouched[1:])
        scan = scan_of([readable("a.md", X), readable("b.md", Y)], [ScanError("c.md", ScanErrorReason.HAS_NUL)])

        result = reconcile(state, scan)

        self.assertEqual(8, result.state.generation)
        self.assertEqual((SCHEMA_VERSION, ROOT), (result.state.schema_version, result.state.root_id))
        self.assertEqual(NoteRecord.pending("b.md", Y, 5), result.state.get("b.md"))
        for record in untouched:
            self.assertIs(record, result.state.get(record.source_path))
        self.assertEqual(("b.md",), tuple(t.source_path for t in result.transitions))

    def test_the_input_state_is_not_modified(self):
        state = state_of(NoteRecord.done(PATH, X, 5))

        reconcile(state, scan_of([readable(PATH, Y)]))

        self.assertEqual(state_of(NoteRecord.done(PATH, X, 5)), state)

    def test_the_first_observation_of_an_empty_state_is_generation_one(self):
        self.assertEqual(1, reconcile(empty_state(ROOT), scan_of([readable(PATH, X)])).state.generation)

    def test_records_missing_from_the_scan_become_missing_and_are_never_deleted(self):
        state = state_of(NoteRecord.done("a.md", X, 5), NoteRecord.pending("b.md", Y, 5))

        result = reconcile(state, scan_of())

        self.assertEqual(
            (NoteRecord.missing("a.md", X), NoteRecord.missing("b.md")),
            result.state.records,
        )
        self.assertEqual(
            (Transition("a.md", DONE, MISSING), Transition("b.md", PENDING, MISSING)),
            result.transitions,
        )

    def test_the_result_types_are_frozen_value_objects(self):
        result = reconcile(empty_state(ROOT), scan_of([readable(PATH, X)]))

        self.assertIsInstance(result, Reconciled)
        self.assertEqual(Reconciled(result.state, result.transitions, True), result)
        with self.assertRaises(FrozenInstanceError):
            result.changed = False


class OrderAndDeterminismTest(unittest.TestCase):
    def sample_scan(self):
        entries = [readable(f"dir/n{i:02d}.md", sha(f"c{i}"), i) for i in range(12)]
        errors = [
            ScanError("dir/bad1.md", ScanErrorReason.UNREADABLE),
            ScanError("dir/bad2.md", ScanErrorReason.NOT_UTF8),
            ScanError("dir/bad2.md", ScanErrorReason.UNREADABLE),
            ScanError("dir/bad3.md", ScanErrorReason.HAS_NUL),
        ]
        return entries, errors

    def previous_state(self):
        return state_of(
            NoteRecord.blocked("dir/bad3.md", "unreadable", sha("k")),
            NoteRecord.missing("dir/gone.md", sha("g")),
            NoteRecord.done("dir/n03.md", sha("c3"), 3),
            NoteRecord.done("dir/n04.md", sha("other"), 4),
            NoteRecord.pending("dir/n05.md", sha("zzz"), 4),
        )

    def test_input_order_does_not_matter(self):
        entries, errors = self.sample_scan()
        reference = reconcile(self.previous_state(), scan_of(entries, errors))
        generator = random.Random(20261128)

        for round_number in range(25):
            with self.subTest(round=round_number):
                generator.shuffle(entries)
                generator.shuffle(errors)

                result = reconcile(self.previous_state(), scan_of(entries, errors))

                self.assertEqual(reference, result)

    def test_the_same_input_gives_equal_results(self):
        entries, errors = self.sample_scan()

        self.assertEqual(
            reconcile(self.previous_state(), scan_of(entries, errors)),
            reconcile(self.previous_state(), scan_of(entries, errors)),
        )

    def test_records_and_transitions_are_sorted_by_utf8_bytes(self):
        paths = ["\U0001f600.md", "\uff5e.md", "z.md", "\u0131.md", "i.md", "\u0130.md", "a/b.md", "a-b.md", "a.md"]
        entries = [readable(path, X) for path in paths]
        expected = tuple(sorted(paths, key=lambda path: path.encode("utf-8")))

        for ordered in (entries, list(reversed(entries))):
            result = reconcile(empty_state(ROOT), scan_of(ordered))

            self.assertEqual(expected, tuple(record.source_path for record in result.state.records))
            self.assertEqual(expected, tuple(transition.source_path for transition in result.transitions))

    def test_the_utf8_order_differs_from_the_utf16_order_in_the_fixture(self):
        names = ["\U0001f600.md", "\uff5e.md"]

        self.assertNotEqual(sorted(names, key=lambda name: name.encode("utf-16-be")), sorted(names, key=lambda name: name.encode("utf-8")))

    def test_old_and_new_paths_interleave_in_byte_order(self):
        state = state_of(NoteRecord.pending("b.md", X, 1), NoteRecord.pending("d.md", X, 1))

        result = reconcile(state, scan_of([readable(p, X) for p in ("e.md", "a.md", "c.md")]))

        self.assertEqual(
            ("a.md", "b.md", "c.md", "d.md", "e.md"),
            tuple(record.source_path for record in result.state.records),
        )
        self.assertEqual(("a.md", "b.md", "c.md", "d.md", "e.md"), tuple(t.source_path for t in result.transitions))


class ConflictingObservationTest(unittest.TestCase):
    def test_a_readable_entry_wins_over_an_error_for_the_same_path(self):
        scan = scan_of([readable("x/%FF.md", X)], [ScanError("x/%FF.md", ScanErrorReason.BAD_NAME)])

        result = reconcile(empty_state(ROOT), scan)

        self.assertEqual((NoteRecord.pending("x/%FF.md", X, 5),), result.state.records)

    def test_the_error_alone_blocks_the_note(self):
        result = reconcile(empty_state(ROOT), scan_of(errors=[ScanError("x/%FF.md", ScanErrorReason.BAD_NAME)]))

        self.assertEqual((NoteRecord.blocked("x/%FF.md", "bad_name"),), result.state.records)

    def test_the_collision_does_not_depend_on_the_order_of_the_inputs(self):
        entries = [readable("x/%FF.md", X), readable("y.md", Y)]
        errors = [ScanError("x/%FF.md", ScanErrorReason.BAD_NAME), ScanError("z.md", ScanErrorReason.HAS_NUL)]

        forward = reconcile(empty_state(ROOT), scan_of(entries, errors))
        backward = reconcile(empty_state(ROOT), scan_of(entries[::-1], errors[::-1]))

        self.assertEqual(forward, backward)
        self.assertEqual(PENDING, forward.state.get("x/%FF.md").status)

    def test_several_errors_for_one_path_use_the_first_reason_by_value(self):
        reasons = list(ScanErrorReason)
        ordered = sorted(reasons, key=lambda reason: reason.value)
        errors = [ScanError(PATH, reason) for reason in reasons]

        for arrangement in (errors, errors[::-1]):
            result = reconcile(empty_state(ROOT), scan_of(errors=arrangement))

            self.assertEqual(ordered[0].value, result.state.get(PATH).reason)
        self.assertEqual("bad_name", ordered[0].value)

    def test_the_first_reason_is_chosen_by_value_not_by_enum_declaration_order(self):
        errors = [ScanError(PATH, ScanErrorReason.UNREADABLE), ScanError(PATH, ScanErrorReason.NOT_UTF8)]

        result = reconcile(empty_state(ROOT), scan_of(errors=errors))

        self.assertEqual("not_utf8", result.state.get(PATH).reason)

    def test_the_same_path_listed_twice_as_an_entry_is_refused(self):
        with self.assertRaises(ValueError):
            reconcile(empty_state(ROOT), scan_of([readable(PATH, X), readable(PATH, Y)]))

    def test_an_invalid_path_in_the_scan_is_refused(self):
        for scan in (scan_of([readable("../a.md", X)]), scan_of(errors=[ScanError("/a.md", ScanErrorReason.UNREADABLE)])):
            with self.subTest(scan=scan):
                with self.assertRaises(ValueError):
                    reconcile(empty_state(ROOT), scan)

    def test_an_invalid_hash_in_the_scan_is_refused(self):
        with self.assertRaises(ValueError):
            reconcile(empty_state(ROOT), scan_of([readable(PATH, X.upper())]))


if __name__ == "__main__":
    unittest.main()
