"""textscan F1 (fixture files), M1 (binary and symlink entries), the 2 MiB limit and unreadable files (contract 6)."""

import errno
import hashlib
import io
import os
import unittest
from unittest import mock

from sb_provenance import manifest, textscan, walk
from sbprovenance import test_textscan_rules as support

MIB = 1024 * 1024
FIXTURE_NAMES = ["fixtures", "fixture", "testdata", "test_data", "samples", "golden", "Fixtures", "FIXTURE", "TestData",
                 "Test_Data", "SAMPLES", "Golden"]
NOT_FIXTURE_PATHS = ["fixturesx/x.txt", "my_fixtures/x.txt", "sample/x.txt", "samples.txt", "fixtures", "golden.txt",
                     "test-data/x.txt", "data/x.txt"]


def hit_id(rule, path, line, stripped):
    return "H" + hashlib.sha256(("%s|%s|%d|%s" % (rule, path, line, stripped)).encode("utf-8")).hexdigest()[:10]


class FixtureTests(support.World):
    def hits(self, rule):
        return [h for h in self.scan_ok()["result"]["hits"] if h["rule"] == rule]

    def test_each_fixture_directory_name_gives_one_hit_with_the_facts(self):
        data = "caf\u00e9\nline two\n".encode("utf-8")
        for name in FIXTURE_NAMES:
            self.put("%s/x.txt" % name, data)
        found = self.hits("F1_fixture_file")
        self.assertEqual(sorted(h["path"] for h in found), sorted("%s/x.txt" % n for n in FIXTURE_NAMES))
        for h in found:
            self.assertEqual((h["line"], h["excerpt"]), (1, "size=%d lines=2 non_ascii_chars=1" % len(data)))
            self.assertEqual(h["hit_id"], hit_id("F1_fixture_file", h["path"], 1, h["excerpt"]))

    def test_the_component_may_be_anywhere_above_the_file_and_counts_once(self):
        self.put("a/b/Fixtures/c/d.txt", "x\n")
        self.put("fixtures/golden/e.txt", "y\n")
        self.assertEqual(sorted(h["path"] for h in self.hits("F1_fixture_file")),
                         ["a/b/Fixtures/c/d.txt", "fixtures/golden/e.txt"])

    def test_similar_names_and_a_file_called_fixtures_are_not_fixture_files(self):
        for rel in NOT_FIXTURE_PATHS:
            self.put(rel, "x\n")
        self.assertEqual(self.hits("F1_fixture_file"), [])

    def test_facts_for_text_without_final_newline_non_ascii_empty_and_binary_files(self):
        self.put("fixtures/a.txt", "a\nb")
        self.put("fixtures/b.txt", "\u65e5\u672c\u8a9e\n")
        self.put("fixtures/c.txt", b"")
        self.put("fixtures/d.bin", b"\x00\x01\x02")
        found = {h["path"]: h["excerpt"] for h in self.hits("F1_fixture_file")}
        self.assertEqual(found, {
            "fixtures/a.txt": "size=3 lines=2 non_ascii_chars=0",
            "fixtures/b.txt": "size=10 lines=1 non_ascii_chars=3",
            "fixtures/c.txt": "size=0 lines=0 non_ascii_chars=0",
            "fixtures/d.bin": "size=3 lines=0 non_ascii_chars=0",
        })

    def test_a_fixture_file_is_still_scanned_for_the_other_rules(self):
        self.put("testdata/n.txt", "MIT\nx\n")
        rules = [h["rule"] for h in self.scan_ok()["result"]["hits"]]
        self.assertEqual(rules, ["F1_fixture_file", "L2_mit_word"])  # same path and line: ordered by rule id

    def test_a_large_fixture_file_is_listed_but_its_content_is_not_read(self):
        self.put("fixtures/big.txt", b"\xc3\xa9" * (MIB + 1))
        (hit,) = self.hits("F1_fixture_file")
        self.assertEqual(hit["excerpt"], "size=%d lines=1 non_ascii_chars=0" % (2 * MIB + 2))

    def test_a_symlink_inside_a_fixture_directory_is_only_a_non_text_hit(self):
        self.put("fixtures/real.txt", "x\n")
        os.symlink("real.txt", os.path.join(self.root, "fixtures", "link.txt"))
        result = self.scan_ok()["result"]
        by_rule = {}
        for h in result["hits"]:
            by_rule.setdefault(h["rule"], []).append(h["path"])
        self.assertEqual(by_rule, {"F1_fixture_file": ["fixtures/real.txt"], "M1_non_text_file": ["fixtures/link.txt"]})


class NonTextTests(support.World):
    def result(self):
        return self.scan_ok()["result"]

    def test_binary_file_gets_one_m1_hit_with_kind_and_size_and_no_content_hits(self):
        secret_like = (b"\x00" + support.j("AK", "IA", "QWERTYUIOPASDFGH").encode() + b" MIT\n")
        self.put("blob.dat", secret_like)
        self.put("bad.txt", b"MIT \xff\xfe\n")
        result = self.result()
        found = [(h["path"], h["rule"], h["line"], h["excerpt"]) for h in result["hits"]]
        self.assertEqual(found, [
            ("bad.txt", "M1_non_text_file", 0, "kind=binary size=7"),
            ("blob.dat", "M1_non_text_file", 0, "kind=binary size=%d" % len(secret_like)),
        ])
        self.assertEqual(result["scanned_files"], 0)
        self.assertEqual([g["first_line"] for g in result["groups"]], [0, 0])

    def test_symlinks_get_an_m1_hit_and_are_never_read(self):
        outside = os.path.join(self.base, "outside.txt")
        with open(outside, "w") as handle:
            handle.write("MIT " + support.j("AK", "IA", "QWERTYUIOPASDFGH") + "\n")
        self.put("real.txt", "plain\n")
        os.symlink("real.txt", os.path.join(self.root, "link_file"))
        os.symlink(outside, os.path.join(self.root, "link_out"))
        os.symlink("nowhere", os.path.join(self.root, "dangling"))
        os.symlink(".", os.path.join(self.root, "link_dir"))
        opened = []
        real_open = walk.open_file

        def spy(path):
            opened.append(os.fsdecode(path))
            return real_open(path)

        with mock.patch.object(walk, "open_file", side_effect=spy):
            result = self.result()
        self.assertEqual([p for p in map(os.path.basename, opened) if p != "real.txt"], [])
        self.assertEqual(sorted(os.path.basename(p) for p in opened), ["real.txt", "real.txt"])
        expected = []
        for name, target in (("dangling", "nowhere"), ("link_dir", "."), ("link_file", "real.txt"),
                             ("link_out", outside)):
            size = os.lstat(os.path.join(self.root, name)).st_size
            expected.append((name, "M1_non_text_file", 0, "kind=symlink size=%d" % size))
        self.assertEqual([(h["path"], h["rule"], h["line"], h["excerpt"]) for h in result["hits"]], expected)
        self.assertEqual(result["scanned_files"], 1)

    def test_an_empty_file_is_neither_scanned_nor_a_non_text_hit(self):
        self.put("empty.txt", b"")
        result = self.result()
        self.assertEqual((result["hits"], result["scanned_files"]), ([], 0))

    def test_exactly_two_mib_is_scanned_and_one_byte_more_is_skipped_large(self):
        line = "x" * 63 + "\n"
        tail = "MIT " + "x" * 59 + "\n"
        exact = (line * 32767 + tail).encode("ascii")
        self.assertEqual(len(exact), 2 * MIB)
        self.put("exact.txt", exact)
        self.put("over.txt", exact + b"x")
        self.put("huge_binary.bin", b"\x00" * (2 * MIB + 1))
        result = self.result()
        self.assertEqual(result["skipped_large"], [{"path": "over.txt", "size": 2 * MIB + 1}])
        self.assertEqual(result["scanned_files"], 1)
        content = [(h["path"], h["rule"], h["line"]) for h in result["hits"] if h["rule"] != "M1_non_text_file"]
        self.assertEqual(content, [("exact.txt", "L2_mit_word", 32768)])
        self.assertEqual([h["path"] for h in result["hits"] if h["rule"] == "M1_non_text_file"], ["huge_binary.bin"])

    def test_skipped_large_is_sorted_by_path(self):
        for name in ("b.txt", "a.txt"):
            self.put(name, b"y" * (2 * MIB + 5))
        self.assertEqual([e["path"] for e in self.result()["skipped_large"]], ["a.txt", "b.txt"])

    def test_scanned_files_counts_only_text_files_that_were_read(self):
        self.put("one.txt", "a\n")
        self.put("two.py", "b\n")
        self.put("empty", b"")
        self.put("bin.dat", b"\x00")
        self.put("big.txt", b"z" * (2 * MIB + 1))
        os.symlink("one.txt", os.path.join(self.root, "ln"))
        self.assertEqual(self.result()["scanned_files"], 2)

    def test_excluded_and_odd_names_are_not_scanned(self):
        self.put(".git/config", "MIT\n")
        self.put("sub/__pycache__/x.pyc", "MIT\n")
        self.put("sub/__pycache__/notes.txt", "MIT\n")
        self.put("stray.pyc", "MIT\n")
        with open(os.path.join(os.fsencode(self.root), b"bad\\name.txt"), "wb") as handle:
            handle.write(b"MIT\n")
        with open(os.path.join(os.fsencode(self.root), b"bad\xffname.txt"), "wb") as handle:
            handle.write(b"MIT\n")
        self.put("ok.txt", "plain\n")
        result = self.result()
        self.assertEqual((result["hits"], result["scanned_files"]), ([], 1))

    def failing_open(self, name, ok_calls, error):
        """open_file that raises `error` for files called `name` after `ok_calls` successful opens of that file."""
        real_open = walk.open_file
        calls = {"n": 0}

        def seam(path):
            if os.path.basename(os.fsdecode(path)) == name:
                calls["n"] += 1
                if calls["n"] > ok_calls:
                    raise error
            return real_open(path)

        return seam

    def test_a_file_the_walk_cannot_read_is_reported_unreadable_and_not_scanned(self):
        self.put("good.txt", "MIT\n")
        self.put("locked.txt", "MIT\n")
        with mock.patch.object(walk, "open_file", side_effect=self.failing_open("locked.txt", 0, PermissionError(errno.EACCES, "no"))):
            result = self.result()
        self.assertEqual(result["unreadable"], [{"path": "locked.txt", "errno": "EACCES"}])
        self.assertEqual([h["path"] for h in result["hits"]], ["good.txt"])
        self.assertEqual(result["scanned_files"], 1)

    def test_a_file_that_fails_when_the_scan_reads_it_is_reported_unreadable(self):
        self.put("good.txt", "MIT\n")
        self.put("locked.txt", "MIT\n")
        seam = self.failing_open("locked.txt", 1, OSError(errno.EIO, "io"))
        with mock.patch.object(walk, "open_file", side_effect=seam):
            result = self.result()
        self.assertEqual(result["unreadable"], [{"path": "locked.txt", "errno": "EIO"}])
        self.assertEqual([h["path"] for h in result["hits"]], ["good.txt"])
        self.assertEqual(result["scanned_files"], 1)
        # the walk did read it, so it is part of the tree digest
        self.assertEqual(result["tree_digest"], manifest.build_result(self.root)["tree_digest"])

    def test_a_file_that_changes_between_walk_and_scan_is_reported_not_scanned(self):
        self.put("moving.txt", "MIT\n")
        real_open = walk.open_file
        calls = {"n": 0}

        def seam(path):
            calls["n"] += 1
            if calls["n"] == 2:
                return io.BytesIO(b"MIT plus more\n")
            return real_open(path)

        with mock.patch.object(walk, "open_file", side_effect=seam):
            result = self.result()
        self.assertEqual(result["unreadable"], [{"path": "moving.txt", "errno": "CHANGED"}])
        self.assertEqual((result["hits"], result["scanned_files"]), ([], 0))

    def test_unreadable_entries_of_the_walk_and_of_the_scan_are_merged_sorted_by_path(self):
        for name in ("b.txt", "a.txt", "c.txt"):
            self.put(name, "x\n")
        real_open = walk.open_file
        calls = {"a.txt": 0}

        def seam(path):
            name = os.path.basename(os.fsdecode(path))
            if name == "b.txt":
                raise PermissionError(errno.EACCES, "no")  # fails in the walk
            if name == "a.txt":
                calls[name] += 1
                if calls[name] == 2:
                    raise OSError(errno.EIO, "io")  # fails in the content scan
            return real_open(path)

        with mock.patch.object(walk, "open_file", side_effect=seam):
            result = self.result()
        self.assertEqual(result["unreadable"], [{"path": "a.txt", "errno": "EIO"}, {"path": "b.txt", "errno": "EACCES"}])
        self.assertEqual(result["scanned_files"], 1)

    def test_a_symlink_whose_size_cannot_be_read_is_unreadable_but_still_listed(self):
        self.put("real.txt", "x\n")
        os.symlink("real.txt", os.path.join(self.root, "ln"))
        real_lstat = os.lstat

        def seam(path, *args, **kwargs):
            if os.path.basename(os.fsdecode(path)) == "ln":
                raise PermissionError(errno.EACCES, "no")
            return real_lstat(path, *args, **kwargs)

        with mock.patch.object(textscan.os, "lstat", side_effect=seam):
            result = self.result()
        self.assertEqual(result["unreadable"], [{"path": "ln", "errno": "EACCES"}])
        self.assertEqual([(h["path"], h["excerpt"]) for h in result["hits"]], [("ln", "kind=symlink size=0")])


if __name__ == "__main__":
    unittest.main()
