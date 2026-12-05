import hashlib
import unittest

from fake_source_tree import FakeSourceTree, FakeTreeOpener, Link, Special, UnlistableDir, UnreadableFile
from hermes_second_brain.domain.config import ScanSettings
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.scan import MAX_NOTE_BYTES, ScanEntry
from hermes_second_brain.usecases.scan_source import ScanSource, ScanSourceRequest

NFC_E = "\u00e9"
NFD_E = "e\u0301"


def scan(nodes, exclude=(), use_default_excludes=True, listing_order=None):
    tree = FakeSourceTree(nodes, listing_order)
    result = scan_tree(tree, exclude, use_default_excludes)
    return result, tree


def scan_tree(tree, exclude=(), use_default_excludes=True):
    opener = FakeTreeOpener(tree)
    request = ScanSourceRequest("/notes", ScanSettings(tuple(exclude), use_default_excludes))
    return ScanSource(opener).execute(request)


def paths(result):
    return [entry.source_path for entry in result.entries]


def error_pairs(result):
    return [(error.source_path, error.reason.value) for error in result.errors]


class KeepTextTest(unittest.TestCase):
    NODES = {"a.md": "İstanbul\r\n".encode("utf-8"), "bad.md": b"\xff"}

    def scan_keeping(self, keep_text):
        request = ScanSourceRequest("/notes", ScanSettings((), True), keep_text=keep_text)
        return ScanSource(FakeTreeOpener(FakeSourceTree(self.NODES))).execute(request)

    def test_entries_carry_the_decoded_text_when_asked(self):
        result = self.scan_keeping(True)

        self.assertEqual([entry.text for entry in result.entries], ["İstanbul\r\n"])
        self.assertEqual(result.entries[0].sha256, hashlib.sha256(self.NODES["a.md"]).hexdigest())

    def test_entries_carry_no_text_by_default(self):
        self.assertEqual([entry.text for entry in self.scan_keeping(False).entries], [None])

    def test_the_text_does_not_take_part_in_comparing_entries(self):
        with_text = self.scan_keeping(True).entries[0]
        without_text = self.scan_keeping(False).entries[0]

        self.assertEqual(with_text, without_text)
        self.assertNotIn("stanbul", repr(with_text))


class NotesTest(unittest.TestCase):
    def test_returns_a_note_with_its_sha256_and_size(self):
        result, _ = scan({"a.md": b"# alpha\n"})

        self.assertEqual(result.entries, (ScanEntry("a.md", hashlib.sha256(b"# alpha\n").hexdigest(), 8),))
        self.assertEqual(result.errors, ())

    def test_recognises_markdown_suffixes_case_insensitively_and_ignores_other_files(self):
        nodes = {
            "lower.md": b"x", "upper.MD": b"x", "mixed.Md": b"x", "long.markdown": b"x", "LONG.MARKDOWN": b"x",
            "notes.txt": b"x", "image.png": b"x", "noext": b"x", "md": b"x", "md.bak": b"x", "x.md.txt": b"x",
        }

        result, tree = scan(nodes)

        self.assertEqual(paths(result), ["LONG.MARKDOWN", "long.markdown", "lower.md", "mixed.Md", "upper.MD"])
        self.assertEqual(sorted(path for path, _ in tree.reads), paths(result))

    def test_a_file_named_just_dot_md_has_no_suffix_and_is_not_a_note(self):
        result, _ = scan({".md": b"x", "a.md": b"x"}, use_default_excludes=False)

        self.assertEqual(paths(result), ["a.md"])

    def test_descends_into_directories_and_reports_root_relative_posix_paths(self):
        result, _ = scan({"top.md": b"1", "d1": {"mid.md": b"2", "d2": {"deep.md": b"3"}}})

        self.assertEqual(paths(result), ["d1/d2/deep.md", "d1/mid.md", "top.md"])

    def test_entries_are_ordered_by_the_utf8_bytes_of_the_normalised_path(self):
        nodes = {"b.md": b"1", "a b.md": b"1", "a": {"b.md": b"1"}, "Z.md": b"1", NFC_E + ".md": b"1", "\U0001f600.md": b"1"}

        result, _ = scan(nodes)

        expected = sorted(["b.md", "a b.md", "a/b.md", "Z.md", NFC_E + ".md", "\U0001f600.md"], key=lambda p: p.encode("utf-8"))
        self.assertEqual(paths(result), expected)

    def test_identical_content_at_two_paths_gives_two_entries(self):
        result, _ = scan({"a.md": b"same", "b.md": b"same"})

        self.assertEqual(paths(result), ["a.md", "b.md"])
        self.assertEqual(result.entries[0].sha256, result.entries[1].sha256)

    def test_an_empty_tree_has_no_entries_and_no_errors(self):
        result, _ = scan({})

        self.assertEqual((result.entries, result.errors), ((), ()))

    def test_an_nfd_name_is_reported_in_nfc_form(self):
        result, _ = scan({NFD_E + ".md": b"x", NFD_E: {"n.md": b"y"}})

        self.assertEqual(paths(result), [NFC_E + ".md", NFC_E + "/n.md"])

    def test_hashes_the_bytes_once_with_the_size_limit_plus_one_as_read_limit(self):
        _, tree = scan({"a.md": b"x"})

        self.assertEqual(tree.reads, [("a.md", MAX_NOTE_BYTES + 1)])

    def test_a_bom_is_kept_in_the_hash_and_the_note_is_accepted(self):
        data = b"\xef\xbb\xbf# bom\n"

        result, _ = scan({"bom.md": data})

        self.assertEqual(result.entries[0].sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(result.entries[0].size_bytes, len(data))

    def test_a_note_of_exactly_the_size_limit_is_accepted(self):
        result, _ = scan({"edge.md": b"a" * MAX_NOTE_BYTES})

        self.assertEqual(paths(result), ["edge.md"])
        self.assertEqual(result.entries[0].size_bytes, MAX_NOTE_BYTES)

    def test_scanning_opens_the_tree_at_the_requested_root_and_closes_it(self):
        opener = FakeTreeOpener(FakeSourceTree({"a.md": b"x"}))

        ScanSource(opener).execute(ScanSourceRequest("/some/root", ScanSettings((), True)))

        self.assertEqual((opener.roots, opener.closed), (["/some/root"], 1))

    def test_a_very_deep_tree_does_not_recurse(self):
        nodes = {"leaf.md": b"x"}
        for _ in range(1200):
            nodes = {"d": nodes}

        result, _ = scan(nodes)

        self.assertEqual(len(result.entries), 1)


class DefaultExcludesTest(unittest.TestCase):
    EXCLUDED_DIRECTORIES = (".hidden", ".stversions", ".stfolder", ".git", ".obsidian", "archive", "Archive", "_archive", "archives")
    EXCLUDED_FILES = (".hidden.md", "._x.md", ".DS_Store")

    def test_excluded_directories_are_pruned_and_never_listed(self):
        for name in self.EXCLUDED_DIRECTORIES:
            with self.subTest(directory=name):
                result, tree = scan({"keep.md": b"k", name: {"inner.md": b"i", "sub": {"deep.md": b"d"}}})

                self.assertEqual(paths(result), ["keep.md"])
                self.assertEqual(tree.listed, [""])
                self.assertEqual(result.errors, ())

    def test_excluded_files_are_not_read(self):
        for name in self.EXCLUDED_FILES:
            with self.subTest(file=name):
                result, tree = scan({"keep.md": b"k", name: b"x"})

                self.assertEqual(paths(result), ["keep.md"])
                self.assertEqual([path for path, _ in tree.reads], ["keep.md"])

    def test_the_same_content_is_included_when_default_excludes_are_disabled(self):
        for name in self.EXCLUDED_DIRECTORIES:
            with self.subTest(directory=name):
                result, _ = scan({name: {"inner.md": b"i"}}, use_default_excludes=False)

                self.assertEqual(paths(result), [f"{name}/inner.md"])
        for name in ("._x.md", ".hidden.md"):
            with self.subTest(file=name):
                result, _ = scan({name: b"x"}, use_default_excludes=False)

                self.assertEqual(paths(result), [name])

    def test_disabling_the_defaults_never_disables_the_symlink_and_special_file_rules(self):
        nodes = {"link.md": Link(), "linked": Link(), "pipe.md": Special(), ".hidden": {"h.md": b"h"}}

        result, tree = scan(nodes, use_default_excludes=False)

        self.assertEqual(paths(result), [".hidden/h.md"])
        self.assertEqual([path for path, _ in tree.reads], [".hidden/h.md"])
        self.assertEqual(tree.listed, ["", ".hidden"])
        self.assertEqual(result.errors, ())

    def test_a_file_named_archive_is_not_a_directory_and_is_kept(self):
        result, _ = scan({"archive.md": b"x", "archived": {"a.md": b"y"}})

        self.assertEqual(paths(result), ["archive.md", "archived/a.md"])


class CustomExcludesTest(unittest.TestCase):
    def test_a_glob_without_slash_prunes_a_directory_at_any_depth(self):
        result, tree = scan({"a.md": b"1", "x": {"drafts": {"d.md": b"2"}, "n.md": b"3"}}, exclude=["drafts"])

        self.assertEqual(paths(result), ["a.md", "x/n.md"])
        self.assertNotIn("x/drafts", tree.listed)

    def test_a_double_star_glob_excludes_below_a_directory(self):
        nodes = {"private": {"p.md": b"1", "q": {"r.md": b"2"}}, "pub.md": b"3", "x": {"private": {"s.md": b"4"}}}

        result, _ = scan(nodes, exclude=["private/**"])

        self.assertEqual(paths(result), ["pub.md", "x/private/s.md"])

    def test_a_star_glob_excludes_matching_files(self):
        result, _ = scan({"a.tmp.md": b"1", "b.md": b"2", "d": {"c.tmp.md": b"3"}}, exclude=["*.tmp.md"])

        self.assertEqual(paths(result), ["b.md"])


class SymlinkAndSpecialFileTest(unittest.TestCase):
    def test_symlinks_and_special_files_are_never_listed_read_or_indexed(self):
        nodes = {
            "file-link.md": Link(), "dir-link": Link(), "dangling.md": Link(), "pipe.md": Special(),
            "real.md": b"r", "d": {"inner-link.md": Link(), "sock.md": Special()},
        }

        result, tree = scan(nodes)

        self.assertEqual(paths(result), ["real.md"])
        self.assertEqual(tree.reads, [("real.md", MAX_NOTE_BYTES + 1)])
        self.assertEqual(tree.listed, ["", "d"])
        self.assertEqual(result.errors, ())


class ScanErrorsTest(unittest.TestCase):
    def test_unreadable_note_is_an_error_and_is_not_indexed(self):
        result, _ = scan({"ok.md": b"x", "locked.md": UnreadableFile()})

        self.assertEqual(paths(result), ["ok.md"])
        self.assertEqual(error_pairs(result), [("locked.md", "unreadable")])

    def test_unlistable_subdirectory_is_an_error_and_the_scan_continues(self):
        result, _ = scan({"ok.md": b"x", "d": UnlistableDir(), "e": {"n.md": b"y"}})

        self.assertEqual(paths(result), ["e/n.md", "ok.md"])
        self.assertEqual(error_pairs(result), [("d", "unreadable")])

    def test_unlistable_root_fails_closed_with_io_error(self):
        with self.assertRaises(SecondBrainError) as caught:
            scan_tree(FakeSourceTree(UnlistableDir()))

        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)

    def test_failure_to_open_the_root_propagates(self):
        failure = SecondBrainError(ErrorCode.IO_ERROR, "cannot open root")
        opener = FakeTreeOpener(FakeSourceTree({}), open_error=failure)

        with self.assertRaises(SecondBrainError) as caught:
            ScanSource(opener).execute(ScanSourceRequest("/notes", ScanSettings((), True)))

        self.assertIs(caught.exception, failure)

    def test_non_utf8_note_is_an_error(self):
        result, _ = scan({"latin1.md": b"caf\xe9", "good.md": b"ok"})

        self.assertEqual(paths(result), ["good.md"])
        self.assertEqual(error_pairs(result), [("latin1.md", "not_utf8")])

    def test_a_lone_surrogate_encoded_as_utf8_is_not_valid_text(self):
        result, _ = scan({"s.md": b"\xed\xa0\x80"})

        self.assertEqual(error_pairs(result), [("s.md", "not_utf8")])

    def test_a_note_one_byte_over_the_limit_is_too_large(self):
        result, _ = scan({"big.md": b"a" * (MAX_NOTE_BYTES + 1)})

        self.assertEqual(result.entries, ())
        self.assertEqual(error_pairs(result), [("big.md", "too_large")])

    def test_a_note_containing_nul_is_an_error(self):
        result, _ = scan({"nul.md": b"before\x00after"})

        self.assertEqual(result.entries, ())
        self.assertEqual(error_pairs(result), [("nul.md", "has_nul")])

    def test_errors_are_ordered_by_the_utf8_bytes_of_their_path(self):
        nodes = {"z.md": b"\xff", "a": {"n.md": b"\xff"}, "b.md": b"\x00"}

        result, _ = scan(nodes)

        self.assertEqual([e.source_path for e in result.errors], ["a/n.md", "b.md", "z.md"])

    def test_a_name_that_is_not_valid_utf8_is_a_bad_name_and_never_read(self):
        result, tree = scan({"\udcff\udc80.md": b"x", "ok.md": b"y", "d": {"\udcfe.md": b"z"}})

        self.assertEqual(paths(result), ["ok.md"])
        self.assertEqual(error_pairs(result), [("%FF%80.md", "bad_name"), ("d/%FE.md", "bad_name")])
        self.assertEqual([path for path, _ in tree.reads], ["ok.md"])

    def test_a_directory_with_a_bad_name_is_reported_and_never_listed(self):
        result, tree = scan({"\udcffdir": {"n.md": b"x"}})

        self.assertEqual(error_pairs(result), [("%FFdir", "bad_name")])
        self.assertEqual(tree.listed, [""])

    def test_excluded_or_non_note_entries_with_bad_names_are_ignored_quietly(self):
        nodes = {".\udcff.md": b"x", "\udcff.txt": b"x", "\udcfflink.md": Link(), "\udcff.pipe": Special()}

        result, _ = scan(nodes)

        self.assertEqual((result.entries, result.errors), ((), ()))


class NormalisationCollisionTest(unittest.TestCase):
    def assert_io_error(self, nodes):
        with self.assertRaises(SecondBrainError) as caught:
            scan(nodes)
        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)

    def test_two_files_with_the_same_nfc_name_fail_closed(self):
        self.assert_io_error({NFC_E + ".md": b"a", NFD_E + ".md": b"b"})

    def test_two_directories_with_the_same_nfc_name_fail_closed(self):
        self.assert_io_error({"d": {NFC_E: {"a.md": b"1"}, NFD_E: {"b.md": b"2"}}})

    def test_a_note_and_a_directory_cannot_share_an_nfc_name_either(self):
        self.assert_io_error({NFC_E + ".md": {"a.md": b"1"}, NFD_E + ".md": b"2"})

    def test_names_that_are_only_similar_do_not_collide(self):
        result, _ = scan({"e.md": b"1", NFC_E + ".md": b"2"})

        self.assertEqual(len(result.entries), 2)

    def test_colliding_entries_that_are_excluded_do_not_matter(self):
        result, _ = scan({"." + NFC_E + ".md": b"1", "." + NFD_E + ".md": b"2", "ok.md": b"3"})

        self.assertEqual(paths(result), ["ok.md"])

    def test_collision_is_not_masked_by_a_read_failure(self):
        self.assert_io_error({NFC_E + ".md": UnreadableFile(), NFD_E + ".md": b"b"})


class DeterminismTest(unittest.TestCase):
    NODES = {
        "b.md": b"b", "a.md": b"a", "z": {"y.md": b"y", "x": {"w.md": b"w"}}, "bad.md": b"\xff",
        ".git": {"c.md": b"c"}, NFD_E + ".md": b"e", "link.md": Link(),
    }

    def test_the_same_tree_yields_an_identical_result_each_time(self):
        first, _ = scan(self.NODES)
        second, _ = scan(self.NODES)

        self.assertEqual(first, second)

    def test_listing_order_does_not_change_the_result(self):
        forward, _ = scan(self.NODES)
        backward, _ = scan(self.NODES, listing_order=lambda names: names[::-1])
        by_length, _ = scan(self.NODES, listing_order=lambda names: sorted(names, key=lambda n: (len(n), n)))

        self.assertEqual(forward, backward)
        self.assertEqual(forward, by_length)


if __name__ == "__main__":
    unittest.main()
