import hashlib
import unittest
from dataclasses import FrozenInstanceError

from hermes_second_brain.domain.scan import ScanErrorReason
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.domain.state import NoteRecord, NoteStatus, ProcessingState, SCHEMA_VERSION, empty_state, with_done

CORRUPT = ProcessingErrorCode.STATE_CORRUPT


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


ROOT = sha("root")
A, B = sha("a"), sha("b")


def record(**overrides):
    fields = dict(source_path="a.md", status=NoteStatus.PENDING, sha256=A, size_bytes=1, done_sha256=None, reason=None)
    fields.update(overrides)
    return NoteRecord(**fields)


def state_of(*records, generation=1):
    return ProcessingState(SCHEMA_VERSION, ROOT, generation, tuple(records))


class NoteStatusTest(unittest.TestCase):
    def test_has_the_four_statuses_of_the_contract(self):
        self.assertEqual(
            {"pending", "done", "blocked", "missing"},
            {status.value for status in NoteStatus},
        )
        self.assertEqual(4, len(NoteStatus))

    def test_a_status_compares_equal_to_its_string(self):
        self.assertEqual("pending", NoteStatus.PENDING)
        self.assertIs(NoteStatus.DONE, NoteStatus("done"))


class NoteRecordValidTableTest(unittest.TestCase):
    def test_pending(self):
        pending = NoteRecord.pending("a.md", A, 3)

        self.assertEqual(("a.md", NoteStatus.PENDING, A, 3, None, None), self.fields(pending))

    def test_done(self):
        done = NoteRecord.done("a.md", A, 3)

        self.assertEqual(("a.md", NoteStatus.DONE, A, 3, A, None), self.fields(done))

    def test_blocked_with_and_without_a_kept_done_hash(self):
        fresh = NoteRecord.blocked("a.md", "unreadable")
        kept = NoteRecord.blocked("a.md", "not_utf8", A)

        self.assertEqual(("a.md", NoteStatus.BLOCKED, None, None, None, "unreadable"), self.fields(fresh))
        self.assertEqual(("a.md", NoteStatus.BLOCKED, None, None, A, "not_utf8"), self.fields(kept))

    def test_missing_with_and_without_a_kept_done_hash(self):
        fresh = NoteRecord.missing("a.md")
        kept = NoteRecord.missing("a.md", A)

        self.assertEqual(("a.md", NoteStatus.MISSING, None, None, None, None), self.fields(fresh))
        self.assertEqual(("a.md", NoteStatus.MISSING, None, None, A, None), self.fields(kept))

    def test_all_five_p1_scan_error_reasons_are_valid_block_reasons(self):
        for reason in ScanErrorReason:
            with self.subTest(reason=reason.value):
                self.assertEqual(reason.value, NoteRecord.blocked("a.md", reason.value).reason)

    def test_a_record_is_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            NoteRecord.pending("a.md", A, 1).status = NoteStatus.DONE

    def test_size_zero_is_valid(self):
        self.assertEqual(0, NoteRecord.pending("empty.md", A, 0).size_bytes)

    @staticmethod
    def fields(note):
        return (note.source_path, note.status, note.sha256, note.size_bytes, note.done_sha256, note.reason)


class NoteRecordInvalidTableTest(unittest.TestCase):
    def assertCorrupt(self, **overrides):
        with self.assertRaises(ProcessingError) as caught:
            record(**overrides)
        self.assertIs(CORRUPT, caught.exception.code, overrides)

    def test_every_violated_cell_of_the_status_table_is_refused(self):
        refused = {
            "pending without sha": dict(sha256=None),
            "pending without size": dict(size_bytes=None),
            "pending with done_sha256": dict(done_sha256=A),
            "pending with reason": dict(reason="unreadable"),
            "done without sha": dict(status=NoteStatus.DONE, sha256=None, done_sha256=A),
            "done without size": dict(status=NoteStatus.DONE, size_bytes=None, done_sha256=A),
            "done without done_sha256": dict(status=NoteStatus.DONE, done_sha256=None),
            "done with another done_sha256": dict(status=NoteStatus.DONE, done_sha256=B),
            "done with reason": dict(status=NoteStatus.DONE, done_sha256=A, reason="unreadable"),
            "blocked with sha": dict(status=NoteStatus.BLOCKED, reason="unreadable"),
            "blocked with size": dict(status=NoteStatus.BLOCKED, sha256=None, reason="unreadable"),
            "blocked without reason": dict(status=NoteStatus.BLOCKED, sha256=None, size_bytes=None),
            "blocked with an unknown reason": dict(status=NoteStatus.BLOCKED, sha256=None, size_bytes=None, reason="gone"),
            "missing with sha": dict(status=NoteStatus.MISSING, size_bytes=None),
            "missing with size": dict(status=NoteStatus.MISSING, sha256=None),
            "missing with reason": dict(status=NoteStatus.MISSING, sha256=None, size_bytes=None, reason="unreadable"),
        }
        for label, overrides in refused.items():
            with self.subTest(label):
                self.assertCorrupt(**overrides)

    def test_bad_hashes_are_refused_in_every_hash_field(self):
        for bad in (A.upper(), A[:-1], A + "0", "", 5, b"x" * 64):
            with self.subTest(bad=bad):
                self.assertCorrupt(sha256=bad)
                self.assertCorrupt(status=NoteStatus.BLOCKED, sha256=None, size_bytes=None, reason="unreadable", done_sha256=bad)
                self.assertCorrupt(status=NoteStatus.MISSING, sha256=None, size_bytes=None, done_sha256=bad)

    def test_size_must_be_a_non_negative_int_exactly(self):
        for bad in (-1, True, False, 1.0, "1", 2**64 + 0.5):
            with self.subTest(bad=bad):
                self.assertCorrupt(size_bytes=bad)

    def test_a_large_integer_size_is_valid(self):
        self.assertEqual(2**70, record(size_bytes=2**70).size_bytes)

    def test_status_must_be_a_note_status(self):
        for bad in ("pending", None, 1):
            with self.subTest(bad=bad):
                self.assertCorrupt(status=bad)

    def test_reason_must_be_a_string_of_the_p1_enum(self):
        for bad in ("UNREADABLE", "", None, ScanErrorReason.UNREADABLE, 5):
            with self.subTest(bad=bad):
                self.assertCorrupt(status=NoteStatus.BLOCKED, sha256=None, size_bytes=None, reason=bad)

    def test_a_reason_must_be_an_exact_string_not_a_look_alike(self):
        class Spelling(str):
            pass

        for bad in (Spelling("unreadable"), ["unreadable"], {"unreadable"}):
            with self.subTest(bad=bad):
                self.assertCorrupt(status=NoteStatus.BLOCKED, sha256=None, size_bytes=None, reason=bad)

    def test_source_path_must_pass_the_p1_path_rules(self):
        for bad in ("", "/a.md", "../a.md", "a/./b.md", "e\u0301.md", "a//b.md", None, 5):
            with self.subTest(bad=bad):
                self.assertCorrupt(source_path=bad)

    def test_the_message_never_contains_the_note_path_or_hash(self):
        with self.assertRaises(ProcessingError) as caught:
            record(source_path="secret/name.md", sha256=A.upper())

        self.assertNotIn("secret", caught.exception.message)
        self.assertNotIn(A.upper(), caught.exception.message)


class ProcessingStateValidationTest(unittest.TestCase):
    def assertRefused(self, code, *args):
        with self.assertRaises(ProcessingError) as caught:
            ProcessingState(*args)
        self.assertIs(code, caught.exception.code, args)

    def test_a_valid_state_exposes_its_fields(self):
        records = (record(source_path="a.md"), record(source_path="b.md"))

        state = ProcessingState(1, ROOT, 3, records)

        self.assertEqual((1, ROOT, 3, records), (state.schema_version, state.root_id, state.generation, state.records))

    def test_schema_version_constant_is_one(self):
        self.assertEqual(1, SCHEMA_VERSION)

    def test_another_schema_version_is_unsupported_and_a_wrong_type_is_corrupt(self):
        self.assertRefused(ProcessingErrorCode.STATE_UNSUPPORTED, 2, ROOT, 1, ())
        self.assertRefused(ProcessingErrorCode.STATE_UNSUPPORTED, 0, ROOT, 1, ())
        for bad in (True, 1.0, "1", None):
            with self.subTest(bad=bad):
                self.assertRefused(CORRUPT, bad, ROOT, 1, ())

    def test_root_id_is_64_lowercase_hex(self):
        for bad in (ROOT.upper(), ROOT[:-1], ROOT + "0", "", None, 5):
            with self.subTest(bad=bad):
                self.assertRefused(CORRUPT, 1, bad, 1, ())

    def test_generation_is_a_non_negative_int_exactly(self):
        for bad in (-1, True, 1.0, "1", None):
            with self.subTest(bad=bad):
                self.assertRefused(CORRUPT, 1, ROOT, bad, ())
        self.assertEqual(0, ProcessingState(1, ROOT, 0, ()).generation)

    def test_records_must_be_a_tuple_of_note_records(self):
        self.assertRefused(CORRUPT, 1, ROOT, 1, [record()])
        self.assertRefused(CORRUPT, 1, ROOT, 1, (record(), "b.md"))
        self.assertRefused(CORRUPT, 1, ROOT, 1, None)

    def test_records_must_be_sorted(self):
        self.assertRefused(CORRUPT, 1, ROOT, 1, (record(source_path="b.md"), record(source_path="a.md")))

    def test_records_must_not_repeat_a_path(self):
        self.assertRefused(CORRUPT, 1, ROOT, 1, (record(source_path="a.md"), record(source_path="a.md", sha256=B)))

    def test_a_duplicate_is_refused_even_when_not_adjacent_in_the_given_order(self):
        records = (record(source_path="a.md"), record(source_path="b.md"), record(source_path="a.md"))
        self.assertRefused(CORRUPT, 1, ROOT, 1, records)


class SortOrderTest(unittest.TestCase):
    """Records are ordered by the UTF-8 bytes of the path, like the P1 index (BINARY collation)."""

    def assertValidOrder(self, *paths):
        ordered = tuple(record(source_path=path) for path in paths)
        self.assertEqual(ordered, state_of(*ordered).records)
        with self.assertRaises(ProcessingError) as caught:
            state_of(*reversed(ordered))
        self.assertIs(CORRUPT, caught.exception.code)

    def test_a_non_bmp_name_sorts_after_a_higher_bmp_name(self):
        # UTF-8: U+FF5E = EF BD 9E < U+1F600 = F0 9F 98 80; UTF-16 code units: D83D < FF5E (the opposite order).
        self.assertValidOrder("\uff5e.md", "\U0001f600.md")

    def test_the_utf16_utf8_difference_is_real(self):
        first, second = "\uff5e", "\U0001f600"
        self.assertLess(first.encode("utf-8"), second.encode("utf-8"))
        self.assertGreater(first.encode("utf-16-be"), second.encode("utf-16-be"))

    def test_turkish_letters_follow_their_byte_order(self):
        # i (69) < z (7A) < dotted capital I U+0130 (C4 B0) < dotless i U+0131 (C4 B1)
        self.assertValidOrder("i.md", "z.md", "\u0130.md", "\u0131.md")

    def test_a_directory_separator_sorts_by_its_byte_not_before_the_name(self):
        # '-' (2D) < '.' (2E) < '/' (2F), so "a-b.md" < "a.md" < "a/b.md"
        self.assertValidOrder("a-b.md", "a.md", "a/b.md")


class EmptyStateTest(unittest.TestCase):
    def test_is_generation_zero_without_records(self):
        state = empty_state(ROOT)

        self.assertEqual((SCHEMA_VERSION, ROOT, 0, ()), (state.schema_version, state.root_id, state.generation, state.records))

    def test_validates_the_root_id(self):
        with self.assertRaises(ProcessingError):
            empty_state("nope")


class LookupAndCountsTest(unittest.TestCase):
    def setUp(self):
        self.records = (
            NoteRecord.done("a.md", A, 1),
            NoteRecord.pending("b.md", B, 2),
            NoteRecord.blocked("c.md", "has_nul"),
            NoteRecord.missing("d.md", A),
            NoteRecord.pending("e.md", A, 3),
        )
        self.state = state_of(*self.records)

    def test_get_returns_the_record_or_none(self):
        self.assertIs(self.records[1], self.state.get("b.md"))
        self.assertIsNone(self.state.get("zzz.md"))
        self.assertIsNone(empty_state(ROOT).get("a.md"))

    def test_counts_has_all_four_keys(self):
        self.assertEqual(
            {NoteStatus.PENDING: 2, NoteStatus.DONE: 1, NoteStatus.BLOCKED: 1, NoteStatus.MISSING: 1},
            self.state.counts(),
        )

    def test_counts_of_an_empty_state_are_four_zeros(self):
        self.assertEqual({status: 0 for status in NoteStatus}, empty_state(ROOT).counts())
        self.assertEqual(4, len(empty_state(ROOT).counts()))


class WithDoneTest(unittest.TestCase):
    def setUp(self):
        self.pending = NoteRecord.pending("b.md", B, 2)
        self.others = (
            NoteRecord.done("a.md", A, 1),
            NoteRecord.blocked("c.md", "unreadable", A),
            NoteRecord.missing("d.md"),
        )
        self.state = state_of(self.others[0], self.pending, *self.others[1:], generation=4)

    def assertRefused(self, code, path, digest):
        with self.assertRaises(ProcessingError) as caught:
            self.state.with_done(path, digest)
        self.assertIs(code, caught.exception.code)

    def test_success_marks_the_note_done_and_bumps_the_generation(self):
        updated = self.state.with_done("b.md", B)

        self.assertEqual(NoteRecord.done("b.md", B, 2), updated.get("b.md"))
        self.assertEqual(5, updated.generation)
        self.assertEqual((SCHEMA_VERSION, ROOT), (updated.schema_version, updated.root_id))

    def test_success_changes_only_that_record(self):
        updated = self.state.with_done("b.md", B)

        self.assertEqual(tuple(r.source_path for r in self.state.records), tuple(r.source_path for r in updated.records))
        for before, after in zip(self.state.records, updated.records):
            if before.source_path != "b.md":
                self.assertIs(before, after)

    def test_is_pure(self):
        self.state.with_done("b.md", B)

        self.assertIs(self.pending, self.state.get("b.md"))
        self.assertEqual(4, self.state.generation)

    def test_an_unknown_note_is_refused(self):
        self.assertRefused(ProcessingErrorCode.UNKNOWN_NOTE, "nope.md", B)
        with self.assertRaises(ProcessingError) as caught:
            empty_state(ROOT).with_done("a.md", A)
        self.assertIs(ProcessingErrorCode.UNKNOWN_NOTE, caught.exception.code)

    def test_a_note_that_is_not_pending_is_refused(self):
        for path, digest in (("a.md", A), ("c.md", A), ("d.md", A)):
            with self.subTest(path=path):
                self.assertRefused(ProcessingErrorCode.NOT_PENDING, path, digest)

    def test_a_different_hash_is_a_stale_fingerprint(self):
        self.assertRefused(ProcessingErrorCode.STALE_FINGERPRINT, "b.md", A)

    def test_a_malformed_hash_is_a_stale_fingerprint_too(self):
        for bad in (B.upper(), "", None, 5):
            with self.subTest(bad=bad):
                self.assertRefused(ProcessingErrorCode.STALE_FINGERPRINT, "b.md", bad)

    def test_the_checks_run_in_the_order_unknown_then_not_pending_then_stale(self):
        self.assertRefused(ProcessingErrorCode.NOT_PENDING, "a.md", B)  # done AND a wrong hash: not pending first
        self.assertRefused(ProcessingErrorCode.UNKNOWN_NOTE, "nope.md", "bad")

    def test_the_module_function_is_the_same_transition(self):
        self.assertEqual(self.state.with_done("b.md", B), with_done(self.state, "b.md", B))

    def test_done_twice_is_refused(self):
        updated = self.state.with_done("b.md", B)

        with self.assertRaises(ProcessingError) as caught:
            updated.with_done("b.md", B)
        self.assertIs(ProcessingErrorCode.NOT_PENDING, caught.exception.code)


if __name__ == "__main__":
    unittest.main()
