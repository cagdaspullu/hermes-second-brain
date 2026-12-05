"""The real filesystem adapter, against synthetic temp trees."""

import errno
import hashlib
import os
import tempfile
import unittest

from sb_installer.adapters.filesystem import RealFileSystem
from sb_installer.domain.errors import InstallerError
from sb_installer.ports import FileTooLargeError


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FilesystemAdapterTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = os.path.realpath(holder.name)
        self.fs = RealFileSystem()
        self.old_umask = os.umask(0o022)
        self.addCleanup(os.umask, self.old_umask)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def test_lstat_reports_absent_file_symlink_dir_and_other_without_following(self):
        self.fs.write_new_file(self.path("f"), b"x", 0o644)
        os.symlink("f", self.path("l"))
        os.mkdir(self.path("d"), 0o700)
        os.mkfifo(self.path("p"))

        kinds = {name: self.fs.lstat(self.path(name)) for name in ("f", "l", "d", "p", "absent")}

        self.assertIsNone(kinds["absent"])
        self.assertEqual((kinds["f"].kind, kinds["f"].mode), ("file", "0644"))
        self.assertEqual((kinds["l"].kind, kinds["l"].target), ("symlink", "f"))
        self.assertEqual((kinds["d"].kind, kinds["d"].mode), ("dir", "0700"))
        self.assertEqual(kinds["p"].kind, "other")

    def test_make_dir_sets_the_exact_mode_and_refuses_an_existing_path(self):
        self.fs.make_dir(self.path("a"), 0o700)

        self.assertEqual(self.fs.lstat(self.path("a")).mode, "0700")
        with self.assertRaises(FileExistsError):
            self.fs.make_dir(self.path("a"), 0o700)

    def test_write_new_file_uses_the_requested_mode_under_any_umask_and_never_overwrites(self):
        os.umask(0o077)
        self.fs.write_new_file(self.path("a"), b"data", 0o644)
        os.umask(0)
        self.fs.write_new_file(self.path("b"), b"data", 0o600)

        self.assertEqual((self.fs.lstat(self.path("a")).mode, self.fs.lstat(self.path("b")).mode), ("0644", "0600"))
        with self.assertRaises(FileExistsError):
            self.fs.write_new_file(self.path("a"), b"other", 0o600)
        self.assertEqual(self.fs.read_limited(self.path("a"), 100), b"data")

    def test_write_new_file_refuses_a_symlink_at_the_target_even_a_dangling_one(self):
        os.symlink(self.path("nowhere"), self.path("l"))

        with self.assertRaises(FileExistsError):
            self.fs.write_new_file(self.path("l"), b"x", 0o600)
        self.assertFalse(os.path.exists(self.path("nowhere")))

    def test_hash_file_matches_hashlib_and_refuses_symlinks_unless_asked_to_follow(self):
        self.fs.write_new_file(self.path("f"), b"abc", 0o644)
        os.symlink("f", self.path("l"))

        self.assertEqual(self.fs.hash_file(self.path("f")), sha(b"abc"))
        self.assertEqual(self.fs.hash_file(self.path("l"), follow_symlinks=True), sha(b"abc"))
        with self.assertRaises(OSError):
            self.fs.hash_file(self.path("l"))

    def test_read_limited_refuses_a_file_over_the_limit(self):
        self.fs.write_new_file(self.path("f"), b"x" * 11, 0o644)

        with self.assertRaises(FileTooLargeError):
            self.fs.read_limited(self.path("f"), 10)
        self.assertEqual(self.fs.read_limited(self.path("f"), 11), b"x" * 11)

    def test_observe_tree_records_kinds_hashes_modes_and_link_targets_and_skips_pycache(self):
        os.mkdir(self.path("t"), 0o755)
        os.mkdir(self.path("t", "sub"), 0o755)
        self.fs.write_new_file(self.path("t", "sub", "f"), b"abc", 0o644)
        os.symlink("/usr/bin/python3", self.path("t", "python"))
        os.symlink("sub", self.path("t", "lib64"))
        os.mkdir(self.path("t", "sub", "__pycache__"), 0o755)
        self.fs.write_new_file(self.path("t", "sub", "__pycache__", "x.pyc"), b"zz", 0o644)

        tree = {e.path: e for e in self.fs.observe_tree(self.path("t"))}

        self.assertEqual(sorted(tree), [self.path("t"), self.path("t", "lib64"), self.path("t", "python"), self.path("t", "sub"),
                                        self.path("t", "sub", "f")])
        self.assertEqual(tree[self.path("t", "sub", "f")].sha256, sha(b"abc"))
        self.assertEqual(tree[self.path("t", "python")].target, "/usr/bin/python3")
        self.assertEqual(tree[self.path("t", "lib64")].kind, "symlink")
        self.assertEqual(tree[self.path("t", "sub")].mode, "0755")

    def test_observe_tree_does_not_hash_or_open_a_fifo(self):
        os.mkdir(self.path("t"), 0o755)
        os.mkfifo(self.path("t", "p"))

        tree = {e.path: e for e in self.fs.observe_tree(self.path("t"))}

        self.assertEqual(tree[self.path("t", "p")].kind, "other")
        self.assertIsNone(tree[self.path("t", "p")].sha256)

    def test_list_names_returns_none_for_a_non_directory(self):
        self.fs.write_new_file(self.path("f"), b"x", 0o644)
        os.mkdir(self.path("d"))
        self.fs.write_new_file(self.path("d", "b"), b"x", 0o644)
        self.fs.write_new_file(self.path("d", "a"), b"x", 0o644)

        self.assertEqual(self.fs.list_names(self.path("d")), ["a", "b"])
        self.assertIsNone(self.fs.list_names(self.path("f")))
        self.assertIsNone(self.fs.list_names(self.path("absent")))

    def test_symlink_refuses_an_existing_name_and_replace_swaps_atomically(self):
        self.fs.symlink("one", self.path("l"))
        with self.assertRaises(FileExistsError):
            self.fs.symlink("two", self.path("l"))

        self.fs.symlink("two", self.path("tmp-l"))
        self.fs.replace(self.path("tmp-l"), self.path("l"))

        self.assertEqual(os.readlink(self.path("l")), "two")
        self.assertIsNone(self.fs.lstat(self.path("tmp-l")))

    def test_copy_file_creates_a_new_private_copy_and_refuses_to_overwrite(self):
        self.fs.write_new_file(self.path("src"), b"payload", 0o644)

        self.fs.copy_file(self.path("src"), self.path("dst"), 0o600)

        self.assertEqual(self.fs.read_limited(self.path("dst"), 100), b"payload")
        self.assertEqual(self.fs.lstat(self.path("dst")).mode, "0600")
        with self.assertRaises(FileExistsError):
            self.fs.copy_file(self.path("src"), self.path("dst"), 0o600)

    def test_remove_tree_deletes_links_not_their_targets_and_refuses_a_symlink_root(self):
        os.mkdir(self.path("outside"))
        self.fs.write_new_file(self.path("outside", "keep"), b"k", 0o644)
        os.mkdir(self.path("t"))
        os.symlink(self.path("outside"), self.path("t", "link"))
        self.fs.write_new_file(self.path("t", "f"), b"x", 0o644)
        os.symlink(self.path("t"), self.path("alias"))

        with self.assertRaises(InstallerError):
            self.fs.remove_tree(self.path("alias"))
        self.fs.remove_tree(self.path("t"))

        self.assertIsNone(self.fs.lstat(self.path("t")))
        self.assertTrue(os.path.exists(self.path("outside", "keep")))

    def test_remove_file_and_remove_dir_only_remove_what_they_name(self):
        self.fs.write_new_file(self.path("f"), b"x", 0o644)
        os.mkdir(self.path("d"))
        self.fs.write_new_file(self.path("d", "inner"), b"x", 0o644)

        self.fs.remove_file(self.path("f"))
        with self.assertRaises(OSError):
            self.fs.remove_dir(self.path("d"))

        self.assertIsNone(self.fs.lstat(self.path("f")))
        self.assertIsNotNone(self.fs.lstat(self.path("d", "inner")))

    def test_fsync_file_and_dir_succeed_on_real_paths(self):
        self.fs.write_new_file(self.path("f"), b"x", 0o600)

        self.fs.fsync_file(self.path("f"))
        self.fs.fsync_dir(self.tmp)

    def test_fsync_dir_tolerates_unsupported_filesystems(self):
        fs = RealFileSystem(fsync=_unsupported_fsync)

        fs.fsync_dir(self.tmp)

    def test_fsync_dir_reports_other_errors(self):
        fs = RealFileSystem(fsync=_failing_fsync)

        with self.assertRaises(OSError):
            fs.fsync_dir(self.tmp)

    def test_realpath_resolves_links(self):
        os.mkdir(self.path("d"))
        os.symlink("d", self.path("l"))

        self.assertEqual(self.fs.realpath(self.path("l")), self.path("d"))


def _unsupported_fsync(fd):
    raise OSError(errno.EINVAL, "unsupported")


def _failing_fsync(fd):
    raise OSError(errno.EIO, "io error")


if __name__ == "__main__":
    unittest.main()
