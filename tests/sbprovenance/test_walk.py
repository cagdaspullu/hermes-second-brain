"""Tree walk (contract 3.4): ordering, exclusions, symlinks, odd names, kinds, unreadable files, path safety."""

import errno
import hashlib
import os
import tempfile
import unittest
from unittest import mock

from fs_helpers import open_ignores_permission_bits
from sb_provenance import walk
from sbprovenance.tree_support import build_synthetic_tree, write


def paths(result):
    return [record.path for record in result.files]


class WalkOrderTests(unittest.TestCase):
    def test_sorted_by_utf8_bytes_of_the_full_relative_path(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            for rel in ("B.txt", "a.txt", "\u00e9.txt", "a b.txt", "a/x.txt", "Z/y.txt", "_u.txt", "0.txt"):
                write(root, rel, b"x\n")
            result = walk.walk_tree(root)
            self.assertEqual(paths(result), ["0.txt", "B.txt", "Z/y.txt", "_u.txt", "a b.txt", "a.txt", "a/x.txt", "\u00e9.txt"])
            keys = [p.encode("utf-8") for p in paths(result)]
            self.assertEqual(keys, sorted(keys))

    def test_paths_are_relative_posix_without_dot_prefix(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            write(root, "d/e/f.txt", b"x")
            self.assertEqual(paths(walk.walk_tree(root)), ["d/e/f.txt"])

    def test_walk_is_repeatable(self):
        with tempfile.TemporaryDirectory() as base:
            root = build_synthetic_tree(base)
            self.assertEqual(walk.walk_tree(root), walk.walk_tree(root))


class WalkContentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = build_synthetic_tree(self._tmp.name)
        self.result = walk.walk_tree(self.root)
        self.by_path = {record.path: record for record in self.result.files}

    def test_records_hash_size_kind_lines(self):
        record = self.by_path["a.txt"]
        self.assertEqual(
            (record.sha256, record.size, record.kind, record.lines), (hashlib.sha256(b"lower\n").hexdigest(), 6, "text", 1)
        )
        self.assertEqual(self.by_path["\u00e9.txt"].lines, 1)  # no trailing newline still counts one line
        self.assertEqual(self.by_path["sub/x.py"].lines, 2)
        self.assertEqual(self.by_path["bin/data.dat"].kind, "binary")
        self.assertIsNone(self.by_path["bin/data.dat"].lines)
        self.assertEqual(self.by_path["empty.txt"].kind, "empty")
        self.assertEqual(self.by_path["empty.txt"].size, 0)
        self.assertIsNone(self.by_path["empty.txt"].lines)
        self.assertEqual(self.by_path["sub/deep/__init__.py"].kind, "empty")

    def test_git_pycache_and_bytecode_are_excluded_and_counted(self):
        listed = paths(self.result)
        self.assertFalse([p for p in listed if p.startswith(".git") or "__pycache__" in p or p.endswith(".pyc")])
        self.assertEqual(self.result.excluded, {"git_dirs": 1, "pycache_dirs": 2, "bytecode_files": 3})

    def test_nested_git_dir_and_pycache_are_also_excluded(self):
        write(self.root, "deep/er/.git/HEAD", b"ref\n")
        write(self.root, "deep/er/__pycache__/m.pyc", b"\x00")
        result = walk.walk_tree(self.root)
        self.assertEqual(result.excluded, {"git_dirs": 2, "pycache_dirs": 3, "bytecode_files": 4})
        self.assertNotIn("deep/er/.git/HEAD", paths(result))

    def test_symlinks_are_recorded_and_never_followed(self):
        links = {entry.path: entry.target for entry in self.result.symlinks}
        self.assertEqual(links, {"dangling": "nowhere/at/all", "link_dir": "sub", "link_file": "a.txt"})
        listed = paths(self.result)
        self.assertNotIn("link_file", listed)
        self.assertFalse([p for p in listed if p.startswith("link_dir")])
        self.assertEqual([entry.path for entry in self.result.symlinks], sorted(links))

    def test_absolute_symlink_target_is_never_stored(self):
        os.symlink(self._tmp.name, os.path.join(self.root, "abs_link"))
        entry = [e for e in walk.walk_tree(self.root).symlinks if e.path == "abs_link"][0]
        self.assertEqual(entry.target, walk.ABSOLUTE_TARGET_LABEL)
        self.assertNotIn(self._tmp.name, repr(walk.walk_tree(self.root)))

    def test_symlink_inside_excluded_dir_is_not_listed(self):
        os.symlink("..", os.path.join(self.root, ".git", "up"))
        self.assertEqual(sorted(e.path for e in walk.walk_tree(self.root).symlinks), ["dangling", "link_dir", "link_file"])

    def test_symlink_to_directory_cycle_terminates(self):
        os.symlink(".", os.path.join(self.root, "sub", "self"))
        result = walk.walk_tree(self.root)
        self.assertIn("sub/self", [e.path for e in result.symlinks])
        self.assertEqual(len(result.files), len(self.by_path))

    def test_special_files_are_ignored(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("no os.mkfifo on this platform")
        os.mkfifo(os.path.join(self.root, "fifo"))
        self.assertEqual(paths(walk.walk_tree(self.root)), paths(self.result))

    def test_walk_does_not_touch_the_tree(self):
        from sbprovenance.tree_support import snapshot

        before = snapshot(self.root)
        walk.walk_tree(self.root)
        self.assertEqual(snapshot(self.root), before)


class OddNameTests(unittest.TestCase):
    def test_newline_backslash_and_carriage_return_names_are_odd_and_excluded(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            write(root, "ok.txt", b"ok\n")
            write(root, "new\nline.txt", b"x")
            write(root, "back\\slash.txt", b"x")
            write(root, "car\rriage.txt", b"x")
            write(root, "dir\nodd/inner.txt", b"x")
            result = walk.walk_tree(root)
            self.assertEqual(paths(result), ["ok.txt"])
            self.assertEqual(
                result.odd_names,
                ["back\\x5cslash.txt", "car\\x0driage.txt", "dir\\x0aodd/inner.txt", "new\\x0aline.txt"],
            )

    def test_non_utf8_name_is_odd(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            os.mkdir(root)
            bad = os.path.join(os.fsencode(root), b"bad\xffname.txt")
            try:
                with open(bad, "wb") as handle:
                    handle.write(b"x")
            except OSError as error:
                self.skipTest("file system refuses non-UTF-8 names: %s" % error.strerror)
            write(root, "ok.txt", b"x")
            result = walk.walk_tree(root)
            self.assertEqual(paths(result), ["ok.txt"])
            self.assertEqual(result.odd_names, ["bad\\xffname.txt"])

    def test_odd_symlink_is_odd_not_a_symlink_entry(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            os.mkdir(root)
            os.symlink("x", os.path.join(root, "li\nnk"))
            result = walk.walk_tree(root)
            self.assertEqual(result.odd_names, ["li\\x0ank"])
            self.assertEqual(result.symlinks, [])

    def test_escape_name_is_ascii_and_injective_on_escapes(self):
        self.assertEqual(walk.escape_name("plain/path.txt"), "plain/path.txt")
        self.assertEqual(walk.escape_name("a\\b"), "a\\x5cb")
        self.assertEqual(walk.escape_name("a\nb"), "a\\x0ab")
        self.assertEqual(walk.escape_name("\u00e9"), "\\xc3\\xa9")
        self.assertEqual(walk.escape_name("\udcff"), "\\xff")
        self.assertNotEqual(walk.escape_name("a\\x0ab"), walk.escape_name("a\nb"))
        for text in ("\u00e9\n\\", "\udc80x"):
            self.assertTrue(walk.escape_name(text).isascii())


class UnreadableTests(unittest.TestCase):
    def test_open_failure_is_reported_with_errno_name_and_the_walk_goes_on(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            write(root, "a.txt", b"a\n")
            write(root, "locked.txt", b"secret\n")
            write(root, "z.txt", b"z\n")
            real_open = walk.open_file

            def fake(path):
                if os.fsdecode(path).endswith("locked.txt"):
                    raise PermissionError(errno.EACCES, "denied")
                return real_open(path)

            with mock.patch.object(walk, "open_file", side_effect=fake):
                result = walk.walk_tree(root)
            self.assertEqual(paths(result), ["a.txt", "z.txt"])
            self.assertEqual([(u.path, u.errno) for u in result.unreadable], [("locked.txt", "EACCES")])

    def test_read_failure_midway_is_unreadable_too(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            write(root, "a.txt", b"a\n")

            class Broken:
                def read(self, size=-1):
                    raise OSError(errno.EIO, "io")

                def close(self):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

            with mock.patch.object(walk, "open_file", return_value=Broken()):
                result = walk.walk_tree(root)
            self.assertEqual(result.files, [])
            self.assertEqual([(u.path, u.errno) for u in result.unreadable], [("a.txt", "EIO")])

    def test_unknown_errno_is_named_unknown(self):
        self.assertEqual(walk.errno_name(OSError()), "UNKNOWN")
        self.assertEqual(walk.errno_name(FileNotFoundError(errno.ENOENT, "x")), "ENOENT")

    def test_chmod_000_file_is_unreadable_where_permission_bits_apply(self):
        # The sandbox user may hold CAP_DAC_OVERRIDE; then chmod 000 does not stop reads. Assert both outcomes
        # honestly instead of skipping: the result must follow what the platform really does.
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            locked = write(root, "locked.txt", b"secret\n")
            write(root, "ok.txt", b"ok\n")
            os.chmod(locked, 0)
            try:
                ignored = open_ignores_permission_bits()
                result = walk.walk_tree(root)
            finally:
                os.chmod(locked, 0o600)
            if ignored:
                self.assertEqual(paths(result), ["locked.txt", "ok.txt"])
                self.assertEqual(result.unreadable, [])
            else:
                self.assertEqual(paths(result), ["ok.txt"])
                self.assertEqual([(u.path, u.errno) for u in result.unreadable], [("locked.txt", "EACCES")])

    def test_unreadable_directory_is_reported(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "t")
            write(root, "d/inner.txt", b"x")
            write(root, "ok.txt", b"ok\n")
            real_scandir = os.scandir

            def fake_scandir(path):
                if os.path.basename(os.fsdecode(path)) == "d":
                    raise PermissionError(errno.EACCES, "denied")
                return real_scandir(path)

            with mock.patch.object(walk.os, "scandir", side_effect=fake_scandir):
                result = walk.walk_tree(root)
            self.assertEqual(paths(result), ["ok.txt"])
            self.assertEqual([(u.path, u.errno) for u in result.unreadable], [("d", "EACCES")])


class PathSafetyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.root = os.path.join(self.base, "root")
        write(self.root, "a.txt", b"a\n")

    def test_good_root_returns_real_path(self):
        self.assertEqual(walk.check_root(self.root), self.root)
        self.assertEqual(walk.check_root(self.root + os.sep), self.root)

    def test_root_refusals(self):
        link = os.path.join(self.base, "link")
        os.symlink(self.root, link)
        for bad in (os.path.join(self.base, "missing"), os.path.join(self.root, "a.txt"), link, link + os.sep, ""):
            with self.assertRaises(walk.Refusal, msg=bad):
                walk.check_root(bad)

    def test_root_symlink_message_names_the_rule(self):
        link = os.path.join(self.base, "link")
        os.symlink(self.root, link)
        with self.assertRaises(walk.Refusal) as caught:
            walk.check_root(link)
        self.assertIn("symlink", str(caught.exception))
        with self.assertRaises(walk.Refusal) as caught:
            walk.check_root(os.path.join(self.root, "a.txt"))
        self.assertIn("not a directory", str(caught.exception))

    def test_files_inside_a_pycache_directory_are_excluded_whatever_their_name(self):
        write(self.root, "__pycache__/plain.txt", b"x\n")
        self.assertEqual(paths(walk.walk_tree(self.root)), ["a.txt"])

    def test_out_may_be_missing_or_an_empty_directory(self):
        fresh = os.path.join(self.base, "fresh")
        self.assertEqual(walk.check_out(fresh, [self.root]), fresh)
        os.mkdir(fresh)
        self.assertEqual(walk.check_out(fresh, [self.root]), fresh)
        self.assertEqual(os.listdir(fresh), [])

    def test_out_refusals(self):
        full = os.path.join(self.base, "full")
        write(full, "x", b"x")
        a_file = os.path.join(self.base, "afile")
        write(self.base, "afile", b"x")
        inside = os.path.join(self.root, "out")
        os.mkdir(inside)
        via_dots = os.path.join(self.root, "sub", "..", "out2")
        link_in = os.path.join(self.base, "linkout")
        os.symlink(inside, link_in)
        missing_parent = os.path.join(self.base, "nope", "out")
        cases = {
            "not empty": full,
            "a file": a_file,
            "inside root (existing)": inside,
            "inside root (missing)": os.path.join(self.root, "new"),
            "inside root via dots": via_dots,
            "root itself": self.root,
            "symlink into root": link_in,
            "contains root": self.base,
            "missing parent": missing_parent,
        }
        for label, bad in cases.items():
            with self.assertRaises(walk.Refusal, msg=label):
                walk.check_out(bad, [self.root])
        self.assertEqual(os.listdir(self.root).count("new"), 0)
        self.assertFalse(os.path.exists(missing_parent))

    def test_out_contains_root_message_names_the_rule(self):
        with self.assertRaises(walk.Refusal) as caught:
            walk.check_out(self.base, [self.root])
        self.assertIn("contains", str(caught.exception))

    def test_overlap_helper(self):
        self.assertTrue(walk.paths_overlap("/a/b", "/a/b/c"))
        self.assertTrue(walk.paths_overlap("/a/b/c", "/a/b"))
        self.assertTrue(walk.paths_overlap("/a/b", "/a/b"))
        self.assertFalse(walk.paths_overlap("/a/b", "/a/bc"))
        self.assertFalse(walk.paths_overlap("/a/b", "/a/c"))

    def test_reference_specs(self):
        ref = os.path.join(self.base, "ref")
        write(ref, "r.txt", b"r\n")
        ref2 = os.path.join(self.base, "ref2")
        write(ref2, "r.txt", b"r\n")
        parsed = walk.check_references(self.root, ["one=" + ref, "Two.x_y-z=" + ref2])
        self.assertEqual(parsed, [("one", ref), ("Two.x_y-z", ref2)])

    def test_reference_refusals(self):
        ref = os.path.join(self.base, "ref")
        write(ref, "r.txt", b"r\n")
        ref2 = os.path.join(self.base, "ref2")
        write(ref2, "r.txt", b"r\n")
        inside = os.path.join(self.root, "inner")
        write(inside, "r.txt", b"r\n")
        bad_specs = {
            "empty name": ["=" + ref],
            "space": ["a b=" + ref],
            "slash": ["a/b=" + ref],
            "non-ascii": ["\u00e9=" + ref],
            "duplicate": ["x=" + ref, "x=" + ref2],
            "inside subject": ["x=" + inside],
            "contains subject": ["x=" + self.base],
            "the subject itself": ["x=" + self.root],
            "missing": ["x=" + os.path.join(self.base, "nothing")],
            "no equals": ["x" + ref],
        }
        for label, specs in bad_specs.items():
            with self.assertRaises(walk.Refusal, msg=label):
                walk.check_references(self.root, specs)

    def test_name_pattern_is_exact(self):
        for good in ("a", "A-b_c.d", "1", "..", "-"):
            self.assertTrue(walk.valid_reference_name(good), good)
        for bad in ("", "a b", "a/b", "a\n", "\u00e9", "a=b", "a\u200b"):
            self.assertFalse(walk.valid_reference_name(bad), bad)


if __name__ == "__main__":
    unittest.main()
