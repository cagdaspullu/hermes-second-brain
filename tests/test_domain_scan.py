import unittest

from hermes_second_brain.domain.scan import (
    MAX_NOTE_BYTES,
    ScanDiff,
    ScanEntry,
    ScanError,
    ScanErrorReason,
    diff_scans,
)

HASH_A = "a" * 64
HASH_B = "b" * 64


def entry(path, sha256=HASH_A, size_bytes=1):
    return ScanEntry(path, sha256, size_bytes)


class ConstantsTest(unittest.TestCase):
    def test_max_note_bytes_is_eight_mebibytes(self):
        self.assertEqual(MAX_NOTE_BYTES, 8 * 1024 * 1024)

    def test_error_reasons_are_the_documented_vocabulary(self):
        self.assertEqual(
            {reason.value for reason in ScanErrorReason},
            {"unreadable", "not_utf8", "too_large", "has_nul", "bad_name"},
        )

    def test_scan_error_holds_a_path_and_a_reason(self):
        error = ScanError("a/b.md", ScanErrorReason.NOT_UTF8)

        self.assertEqual((error.source_path, error.reason.value), ("a/b.md", "not_utf8"))


class DiffScansTest(unittest.TestCase):
    def test_identical_scans_have_no_changes(self):
        scan = [entry("a.md"), entry("b.md", HASH_B)]

        self.assertEqual(diff_scans(scan, list(scan)), ScanDiff((), (), ()))

    def test_a_new_path_is_added(self):
        diff = diff_scans([entry("a.md")], [entry("a.md"), entry("n.md", HASH_B)])

        self.assertEqual(diff, ScanDiff((entry("n.md", HASH_B),), (), ()))

    def test_a_changed_hash_at_the_same_path_is_updated_and_carries_the_new_entry(self):
        diff = diff_scans([entry("a.md", HASH_A, 1)], [entry("a.md", HASH_B, 2)])

        self.assertEqual(diff, ScanDiff((), (entry("a.md", HASH_B, 2),), ()))

    def test_a_vanished_path_is_deleted_and_carries_the_old_entry(self):
        diff = diff_scans([entry("a.md"), entry("gone.md", HASH_B)], [entry("a.md")])

        self.assertEqual(diff, ScanDiff((), (), (entry("gone.md", HASH_B),)))

    def test_a_rename_is_a_delete_plus_an_add(self):
        diff = diff_scans([entry("old.md", HASH_B)], [entry("new.md", HASH_B)])

        self.assertEqual(diff, ScanDiff((entry("new.md", HASH_B),), (), (entry("old.md", HASH_B),)))

    def test_identical_content_at_two_paths_stays_two_distinct_entries(self):
        diff = diff_scans([], [entry("a.md", HASH_A), entry("b.md", HASH_A)])

        self.assertEqual([e.source_path for e in diff.added], ["a.md", "b.md"])

    def test_copying_a_file_adds_only_the_copy(self):
        diff = diff_scans([entry("a.md")], [entry("a.md"), entry("copy.md")])

        self.assertEqual(diff, ScanDiff((entry("copy.md"),), (), ()))

    def test_all_kinds_of_change_at_once_are_ordered_by_utf8_bytes_of_the_path(self):
        old = [entry("keep.md"), entry("z-del.md"), entry("a-del.md"), entry("upd.md", HASH_A)]
        new = [entry("keep.md"), entry("upd.md", HASH_B), entry("\u00e9-new.md"), entry("b-new.md")]

        diff = diff_scans(old, new)

        self.assertEqual([e.source_path for e in diff.added], ["b-new.md", "\u00e9-new.md"])
        self.assertEqual([e.source_path for e in diff.updated], ["upd.md"])
        self.assertEqual([e.source_path for e in diff.deleted], ["a-del.md", "z-del.md"])

    def test_input_order_does_not_change_the_result(self):
        old = [entry("a.md"), entry("b.md", HASH_B)]
        new = [entry("c.md"), entry("a.md", HASH_B)]

        self.assertEqual(diff_scans(old, new), diff_scans(old[::-1], new[::-1]))

    def test_a_size_change_with_the_same_hash_is_not_an_update(self):
        self.assertEqual(diff_scans([entry("a.md", HASH_A, 1)], [entry("a.md", HASH_A, 9)]), ScanDiff((), (), ()))

    def test_a_scan_with_the_same_path_twice_is_rejected(self):
        with self.assertRaises(ValueError):
            diff_scans([entry("a.md"), entry("a.md", HASH_B)], [])


if __name__ == "__main__":
    unittest.main()
