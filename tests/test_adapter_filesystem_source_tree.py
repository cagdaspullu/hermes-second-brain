import os
import unittest
from unittest import mock

from fs_helpers import PERMISSION_BYPASS_REASON, open_ignores_permission_bits
from source_fixture import CANARY_FILE_NAME, SourceFixture, recorded_opens, run_with_deadline
from hermes_second_brain.adapters.filesystem_source_tree import FilesystemSourceTrees
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.source_path import SourcePath
from hermes_second_brain.usecases.ports import EntryKind, TreeUnreadable

NFD_E = "e\u0301"
NFC_E = "\u00e9"


def kinds(entries):
    return {entry.name: entry.kind for entry in entries}


class TreeFixture(SourceFixture):
    def open_tree(self, root=None):
        session = FilesystemSourceTrees().open(self.root if root is None else root)
        tree = session.__enter__()
        self.addCleanup(session.__exit__, None, None, None)
        return tree


class ListDirTest(TreeFixture):
    def test_classifies_regular_files_directories_and_all_kinds_of_symlink(self):
        self.write_in_root("note.md", "x")
        self.make_dir("root/dir")
        self.write_in_root("target-file.md", "x")
        self.symlink("target-file.md", "file-link.md")
        self.symlink("dir", "dir-link")
        self.symlink("missing-target", "dangling-link")
        self.symlink("loop-b", "loop-a")
        self.symlink("loop-a", "loop-b")
        self.symlink(self.outside, "outside-dir-link")
        self.symlink(os.path.join(self.outside, CANARY_FILE_NAME), "outside-file-link.md")
        self.symlink(".", "self-link")

        found = kinds(self.open_tree().list_dir(SourcePath.root()))

        self.assertEqual(found["note.md"], EntryKind.FILE)
        self.assertEqual(found["dir"], EntryKind.DIR)
        for name in ("file-link.md", "dir-link", "dangling-link", "loop-a", "loop-b", "outside-dir-link", "outside-file-link.md", "self-link"):
            with self.subTest(name):
                self.assertEqual(found[name], EntryKind.SYMLINK)

    def test_a_fifo_is_other(self):
        self.make_fifo("pipe.md")

        found = kinds(self.open_tree().list_dir(SourcePath.root()))

        self.assertEqual(found, {"pipe.md": EntryKind.OTHER})

    def test_lists_a_nested_directory_and_the_root_repeatedly(self):
        self.write_in_root("a/b/n.md", "x")
        tree = self.open_tree()

        self.assertEqual(kinds(tree.list_dir(SourcePath.parse("a/b"))), {"n.md": EntryKind.FILE})
        self.assertEqual(kinds(tree.list_dir(SourcePath.root())), {"a": EntryKind.DIR})
        self.assertEqual(kinds(tree.list_dir(SourcePath.root())), {"a": EntryKind.DIR})

    def test_names_are_returned_exactly_as_stored_on_disk(self):
        self.write_in_root(NFD_E + ".md", "x")

        names = [entry.name for entry in self.open_tree().list_dir(SourcePath.root())]

        self.assertEqual(names, [NFD_E + ".md"])

    def test_a_missing_directory_is_unreadable(self):
        with self.assertRaises(TreeUnreadable):
            self.open_tree().list_dir(SourcePath.parse("nope"))

    def test_a_directory_swapped_for_a_symlink_is_never_followed(self):
        self.write_in_root("d/n.md", "x")
        tree = self.open_tree()
        tree.list_dir(SourcePath.root())
        os.rename(os.path.join(self.root, "d"), os.path.join(self.base, "moved"))
        os.symlink(self.outside, os.path.join(self.root, "d"))

        with self.assertRaises(TreeUnreadable):
            tree.list_dir(SourcePath.parse("d"))

    def test_an_intermediate_directory_swapped_for_a_symlink_is_never_followed(self):
        self.write_in_root("d/e/n.md", "x")
        tree = self.open_tree()
        os.rename(os.path.join(self.root, "d"), os.path.join(self.base, "moved"))
        os.symlink(self.base, os.path.join(self.root, "d"))

        with self.assertRaises(TreeUnreadable):
            tree.list_dir(SourcePath.parse("d/e"))

    def test_a_directory_without_permissions_is_unreadable(self):
        if open_ignores_permission_bits():
            self.skipTest(PERMISSION_BYPASS_REASON)
        locked = self.make_dir("root/locked")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o700)

        with self.assertRaises(TreeUnreadable):
            self.open_tree().list_dir(SourcePath.parse("locked"))


class ReadBytesTest(TreeFixture):
    def test_reads_the_whole_file(self):
        self.write_in_root("a.md", b"hello \xe2\x82\xac\n")

        self.assertEqual(self.open_tree().read_bytes(SourcePath.parse("a.md"), 1000), b"hello \xe2\x82\xac\n")

    def test_reads_at_most_the_limit(self):
        self.write_in_root("a.md", b"0123456789" * 20000)

        data = self.open_tree().read_bytes(SourcePath.parse("a.md"), 150000)

        self.assertEqual(data, (b"0123456789" * 20000)[:150000])

    def test_reads_an_empty_file(self):
        self.write_in_root("empty.md", b"")

        self.assertEqual(self.open_tree().read_bytes(SourcePath.parse("empty.md"), 10), b"")

    def test_reads_a_note_in_a_nested_directory(self):
        self.write_in_root("a/b/n.md", "nested")

        self.assertEqual(self.open_tree().read_bytes(SourcePath.parse("a/b/n.md"), 100), b"nested")

    def test_opens_a_listed_file_by_its_raw_name_although_the_identity_is_nfc(self):
        self.write_in_root(NFD_E + "/" + NFD_E + ".md", "decomposed")
        tree = self.open_tree()
        directory = SourcePath.parse(NFD_E)
        self.assertEqual([entry.name for entry in tree.list_dir(SourcePath.root())], [NFD_E])
        self.assertEqual([entry.name for entry in tree.list_dir(directory)], [NFD_E + ".md"])

        data = tree.read_bytes(directory.child(NFD_E + ".md"), 100)

        self.assertEqual(data, b"decomposed")
        self.assertEqual(directory.text, NFC_E)

    def test_a_symlink_is_refused_and_its_target_is_never_opened(self):
        self.symlink(os.path.join(self.outside, CANARY_FILE_NAME), "link.md")
        tree = self.open_tree()

        with recorded_opens() as opened:
            with self.assertRaises(TreeUnreadable):
                tree.read_bytes(SourcePath.parse("link.md"), 100)

        self.assertNotIn(CANARY_FILE_NAME, opened)

    def test_a_file_swapped_for_a_symlink_after_listing_is_refused(self):
        self.write_in_root("a.md", "plain")
        tree = self.open_tree()
        tree.list_dir(SourcePath.root())
        os.remove(os.path.join(self.root, "a.md"))
        os.symlink(os.path.join(self.outside, CANARY_FILE_NAME), os.path.join(self.root, "a.md"))

        with self.assertRaises(TreeUnreadable):
            tree.read_bytes(SourcePath.parse("a.md"), 100)

    def test_a_fifo_is_refused_without_blocking(self):
        self.make_fifo("pipe.md")
        tree = self.open_tree()

        def attempt():
            with self.assertRaises(TreeUnreadable):
                tree.read_bytes(SourcePath.parse("pipe.md"), 100)

        run_with_deadline(attempt)

    def test_a_directory_is_not_a_readable_file(self):
        self.make_dir("root/d.md")

        with self.assertRaises(TreeUnreadable):
            self.open_tree().read_bytes(SourcePath.parse("d.md"), 100)

    def test_a_missing_file_is_unreadable(self):
        with self.assertRaises(TreeUnreadable):
            self.open_tree().read_bytes(SourcePath.parse("gone.md"), 100)

    def test_a_file_without_permissions_is_unreadable(self):
        if open_ignores_permission_bits():
            self.skipTest(PERMISSION_BYPASS_REASON)
        locked = self.write_in_root("locked.md", "secret")
        os.chmod(locked, 0)

        with self.assertRaises(TreeUnreadable):
            self.open_tree().read_bytes(SourcePath.parse("locked.md"), 100)

    def test_reading_never_changes_the_file(self):
        target = self.write_in_root("a.md", "stay")
        before = os.stat(target)

        self.open_tree().read_bytes(SourcePath.parse("a.md"), 100)

        after = os.stat(target)
        self.assertEqual((before.st_mtime_ns, before.st_size, before.st_mode), (after.st_mtime_ns, after.st_size, after.st_mode))
        with open(target, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "stay")


class OpenRootTest(TreeFixture):
    def assert_io_error(self, root):
        with self.assertRaises(SecondBrainError) as caught:
            with FilesystemSourceTrees().open(root):
                pass
        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)

    def test_a_missing_root_is_io_error(self):
        self.assert_io_error(self.path("does-not-exist"))

    def test_a_root_that_is_a_file_is_io_error(self):
        self.assert_io_error(self.write("a-file", "x"))

    def test_a_root_that_is_a_symlink_is_not_followed(self):
        link = self.path("root-link")
        os.symlink(self.root, link)

        self.assert_io_error(link)

    def test_fails_closed_when_the_platform_has_no_fd_relative_operations(self):
        with mock.patch.object(os, "supports_dir_fd", set()):
            self.assert_io_error(self.root)
        with mock.patch.object(os, "supports_fd", set()):
            self.assert_io_error(self.root)

    @unittest.skipUnless(os.path.isdir("/proc/self/fd"), "needs /proc/self/fd to count descriptors")
    def test_leaves_no_file_descriptor_open(self):
        self.write_in_root("a/b/n.md", "x")
        before = len(os.listdir("/proc/self/fd"))

        with FilesystemSourceTrees().open(self.root) as tree:
            tree.list_dir(SourcePath.root())
            tree.list_dir(SourcePath.parse("a/b"))
            tree.read_bytes(SourcePath.parse("a/b/n.md"), 10)
            with self.assertRaises(TreeUnreadable):
                tree.read_bytes(SourcePath.parse("a/missing.md"), 10)

        self.assertEqual(len(os.listdir("/proc/self/fd")), before)


if __name__ == "__main__":
    unittest.main()
