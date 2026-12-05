import errno
import os
import tempfile
import unittest
from unittest import mock

from fs_helpers import (
    RAW_NAME_UNSUPPORTED_ERRNOS,
    case_alias_groups,
    create_raw_named_file,
    rejecting_raw_names,
    snapshot_tree,
)
from source_fixture import run_with_deadline

RAW_NAME = b"bad-name-\xff.md"


class SnapshotTreeTest(unittest.TestCase):
    def test_snapshotting_a_tree_with_a_fifo_does_not_block_and_lists_it_as_special(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("os.mkfifo is not supported on this platform")
        with tempfile.TemporaryDirectory() as directory:
            os.mkfifo(os.path.join(directory, "pipe.md"))
            with open(os.path.join(directory, "a.md"), "w", encoding="utf-8") as handle:
                handle.write("x")

            snapshot = run_with_deadline(lambda: snapshot_tree(directory), seconds=5)

        self.assertEqual([(entry[0], entry[1]) for entry in snapshot], [("a.md", "file"), ("pipe.md", "special")])


class CreateRawNamedFileTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = os.path.realpath(temporary.name)
        self.raw_path = os.fsencode(self.directory) + b"/" + RAW_NAME

    def test_the_probed_errnos_are_exactly_eilseq_and_einval_compared_by_symbol(self):
        self.assertEqual(RAW_NAME_UNSUPPORTED_ERRNOS, frozenset({errno.EILSEQ, errno.EINVAL}))

    def test_on_this_filesystem_the_file_is_created_with_the_data_or_the_refusal_is_reported_and_nothing_exists(self):
        reason = create_raw_named_file(self.directory, RAW_NAME, b"# bytes name\n")

        if reason is None:
            with open(self.raw_path, "rb") as handle:
                self.assertEqual(handle.read(), b"# bytes name\n")
        else:
            self.assertTrue(reason.startswith("this filesystem rejects non-UTF-8 file names"), reason)
            self.assertFalse(os.path.lexists(self.raw_path))

    def test_the_simulated_rejecting_filesystem_still_accepts_valid_utf8_names(self):
        with rejecting_raw_names():
            self.assertIsNone(create_raw_named_file(self.directory, "fine-é.md".encode("utf-8"), b"x"))
            with open(os.path.join(self.directory, "plain.md"), "w", encoding="utf-8") as handle:
                handle.write("x")

        self.assertEqual(sorted(os.listdir(self.directory)), ["fine-é.md", "plain.md"])

    def test_an_eilseq_refusal_returns_a_reason_naming_the_errno_and_creates_nothing(self):
        with rejecting_raw_names(errno.EILSEQ):
            reason = create_raw_named_file(self.directory, RAW_NAME, b"x")

        self.assertEqual(
            reason,
            f"this filesystem rejects non-UTF-8 file names (errno {errno.EILSEQ} EILSEQ: {os.strerror(errno.EILSEQ)})",
        )
        self.assertEqual(os.listdir(self.directory), [])

    def test_an_einval_refusal_returns_a_reason_naming_the_errno(self):
        with rejecting_raw_names(errno.EINVAL):
            reason = create_raw_named_file(self.directory, RAW_NAME, b"x")

        self.assertIn(f"errno {errno.EINVAL} EINVAL: {os.strerror(errno.EINVAL)}", reason)

    def test_any_other_os_error_from_the_creation_open_propagates_unchanged(self):
        for unlisted in (errno.ENOSPC, errno.EACCES, errno.ENAMETOOLONG, errno.EROFS):
            with self.subTest(errno=errno.errorcode[unlisted]):
                with rejecting_raw_names(unlisted):
                    with self.assertRaises(OSError) as caught:
                        create_raw_named_file(self.directory, RAW_NAME, b"x")
                self.assertEqual(caught.exception.errno, unlisted)

    def test_an_error_after_the_file_was_created_is_not_classified_as_a_refusal(self):
        handle = mock.MagicMock()
        handle.__enter__.return_value.write.side_effect = OSError(errno.EINVAL, "write failed")

        with mock.patch("builtins.open", return_value=handle):
            with self.assertRaises(OSError) as caught:
                create_raw_named_file(self.directory, RAW_NAME, b"x")

        self.assertEqual(caught.exception.errno, errno.EINVAL)


class CaseAliasGroupsTest(unittest.TestCase):
    NFC_E = "\u00e9"
    NFD_E = "e\u0301"

    def test_paths_differing_only_in_the_case_of_a_directory_are_one_group(self):
        groups = case_alias_groups(["Archive/inner.md", "archive/inner.md", "_archive/inner.md"])

        self.assertEqual(groups, [["Archive/inner.md", "archive/inner.md"]])

    def test_case_is_compared_per_component_so_any_component_may_differ(self):
        self.assertEqual(case_alias_groups(["a/B.md", "A/b.md"]), [["A/b.md", "a/B.md"]])

    def test_composed_and_decomposed_spellings_are_one_group(self):
        groups = case_alias_groups([f"{self.NFC_E}.md", f"{self.NFD_E}.md", "other.md"])

        self.assertEqual(groups, [[f"{self.NFD_E}.md", f"{self.NFC_E}.md"]])  # sorted by UTF-8 bytes: "e" < 0xC3

    def test_index_based_parents_keep_every_path_distinct_even_for_names_that_alias(self):
        names = ("archive", "Archive", ".git", ".GIT")
        paths = [f"d{index}/{name}/inner.md" for index, name in enumerate(names)]

        self.assertEqual(case_alias_groups(paths), [])

    def test_the_same_spelling_twice_is_not_an_alias(self):
        self.assertEqual(case_alias_groups(["a.md", "a.md"]), [])

    def test_members_and_groups_are_in_a_stable_order(self):
        groups = case_alias_groups(["b/X.md", "B/x.md", "a/Y.md", "A/y.md"])

        self.assertEqual(groups, [["A/y.md", "a/Y.md"], ["B/x.md", "b/X.md"]])

    def test_it_accepts_any_iterable_and_nothing_is_a_group_of_nothing(self):
        self.assertEqual(case_alias_groups(iter([])), [])


if __name__ == "__main__":
    unittest.main()
