"""The scanner end to end on real temporary trees: real adapter + real use case + diff_scans."""

import errno
import hashlib
import os
import unittest
from unittest import mock

from fs_helpers import (
    PERMISSION_BYPASS_REASON,
    case_alias_groups,
    create_raw_named_file,
    open_ignores_permission_bits,
    rejecting_raw_names,
    snapshot_tree,
)
from source_fixture import CANARY_FILE_NAME, CANARY_TEXT, SourceFixture, recorded_opens, run_with_deadline
from hermes_second_brain.adapters.filesystem_source_tree import FilesystemSourceTrees
from hermes_second_brain.domain.config import ScanSettings
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.domain.scan import MAX_NOTE_BYTES, diff_scans
from hermes_second_brain.usecases.scan_source import ScanSource, ScanSourceRequest

NFD_E = "e\u0301"
NFC_E = "\u00e9"


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ScanFixture(SourceFixture):
    def scan(self, exclude=(), use_default_excludes=True, root=None):
        request = ScanSourceRequest(self.root if root is None else root, ScanSettings(tuple(exclude), use_default_excludes))
        return ScanSource(FilesystemSourceTrees()).execute(request)

    def scanned_paths(self, **options):
        return [entry.source_path for entry in self.scan(**options).entries]

    def errors(self, **options):
        return [(error.source_path, error.reason.value) for error in self.scan(**options).errors]


class ChangeDetectionTest(ScanFixture):
    def test_scan_reports_path_hash_and_size_of_each_note(self):
        self.write_in_root("a.md", "# alpha\n")
        self.write_in_root("sub/b.markdown", "beta")

        result = self.scan()

        self.assertEqual(
            [(e.source_path, e.sha256, e.size_bytes) for e in result.entries],
            [("a.md", sha256("# alpha\n"), 8), ("sub/b.markdown", sha256("beta"), 4)],
        )

    def test_add_update_delete_and_rename_are_detected_between_two_scans(self):
        self.write_in_root("keep.md", "keep")
        self.write_in_root("edit.md", "v1")
        self.write_in_root("remove.md", "bye")
        self.write_in_root("old-name.md", "same body")
        before = self.scan()

        self.write_in_root("added.md", "new")
        self.write_in_root("edit.md", "v2")
        os.remove(os.path.join(self.root, "remove.md"))
        os.rename(os.path.join(self.root, "old-name.md"), os.path.join(self.root, "new-name.md"))
        diff = diff_scans(before.entries, self.scan().entries)

        self.assertEqual([e.source_path for e in diff.added], ["added.md", "new-name.md"])
        self.assertEqual([e.source_path for e in diff.updated], ["edit.md"])
        self.assertEqual([e.source_path for e in diff.deleted], ["old-name.md", "remove.md"])
        self.assertEqual(diff.updated[0].sha256, sha256("v2"))

    def test_identical_content_at_two_paths_gives_two_entries_and_a_copy_is_one_addition(self):
        self.write_in_root("a.md", "twin")
        before = self.scan()
        self.write_in_root("copy/a.md", "twin")
        after = self.scan()

        self.assertEqual(len(after.entries), 2)
        self.assertEqual(after.entries[0].sha256, after.entries[1].sha256)
        self.assertEqual([e.source_path for e in diff_scans(before.entries, after.entries).added], ["copy/a.md"])

    def test_an_unchanged_tree_has_no_differences(self):
        self.write_in_root("a.md", "x")
        self.write_in_root("d/b.md", "y")

        first, second = self.scan(), self.scan()

        self.assertEqual(first, second)
        self.assertEqual(diff_scans(first.entries, second.entries).added, ())


class ExcludeTest(ScanFixture):
    EXCLUDED_DIRECTORIES = (".hidden", ".stversions", ".stfolder", ".git", ".obsidian", "archive", "Archive", "_archive")

    @classmethod
    def excluded_directory_cases(cls):
        """One (parent, excluded directory name) per default-excluded name, used by the writers and the expectations.

        The numbered parent keeps every created path distinct even where two names differ only by case
        (archive / Archive), which cannot coexist on a case-insensitive filesystem such as default APFS.
        """
        return [(f"d{index}", name) for index, name in enumerate(cls.EXCLUDED_DIRECTORIES)]

    @staticmethod
    def note_inside_excluded_directory(parent, name):
        return f"{parent}/{name}/inner.md"

    @staticmethod
    def note_beside_excluded_directory(parent):
        return f"{parent}/keep.md"

    @classmethod
    def exclusion_fixture_paths(cls):
        """Every path the exclusion tests below create."""
        paths = []
        for parent, name in cls.excluded_directory_cases():
            paths += [cls.note_inside_excluded_directory(parent, name), cls.note_beside_excluded_directory(parent)]
        return paths

    def test_every_default_excluded_name_including_both_archive_spellings_gets_its_own_directory(self):
        names = [name for _, name in self.excluded_directory_cases()]
        paths = self.exclusion_fixture_paths()

        self.assertEqual(names, list(self.EXCLUDED_DIRECTORIES))
        self.assertLessEqual({"archive", "Archive"}, set(names))
        self.assertEqual(len(paths), len(set(paths)))

    def test_the_exclusion_fixtures_never_need_two_case_only_paths_to_coexist(self):
        self.assertEqual(case_alias_groups(self.exclusion_fixture_paths()), [])

    def test_each_default_excluded_directory_is_skipped_individually(self):
        kept = []
        for parent, name in self.excluded_directory_cases():
            with self.subTest(directory=name):
                self.write_in_root(self.note_inside_excluded_directory(parent, name), "hidden")
                self.write_in_root(self.note_beside_excluded_directory(parent), "kept")
                kept.append(self.note_beside_excluded_directory(parent))

                self.assertEqual(self.scanned_paths(), sorted(kept, key=lambda p: p.encode("utf-8")))

    def test_default_excluded_files_are_skipped_individually(self):
        for name in (".hidden.md", "._x.md", ".DS_Store"):
            self.write_in_root(name, "hidden")
        self.write_in_root("shown.md", "shown")

        self.assertEqual(self.scanned_paths(), ["shown.md"])

    def test_the_same_content_is_included_when_default_excludes_are_disabled(self):
        inside_excluded_directories = [self.note_inside_excluded_directory(parent, name) for parent, name in self.excluded_directory_cases()]
        for path in inside_excluded_directories:
            self.write_in_root(path, "now visible")
        for name in (".hidden.md", "._x.md"):
            self.write_in_root(name, "now visible")
        self.write_in_root(".DS_Store", "not a note")

        paths = self.scanned_paths(use_default_excludes=False)

        self.assertEqual(
            paths,
            sorted(inside_excluded_directories + [".hidden.md", "._x.md"], key=lambda p: p.encode()),
        )

    def test_custom_globs_remove_paths(self):
        self.write_in_root("drafts/a.md", "1")
        self.write_in_root("x/drafts/b.md", "2")
        self.write_in_root("private/p/c.md", "3")
        self.write_in_root("scratch.tmp.md", "4")
        self.write_in_root("keep.md", "5")

        paths = self.scanned_paths(exclude=["drafts", "private/**", "*.tmp.md"])

        self.assertEqual(paths, ["keep.md"])

    def test_only_markdown_suffixes_are_notes(self):
        for name in ("a.md", "b.MD", "c.markdown", "d.Markdown", "e.txt", "f.md.bak", "g", "h.mdx", "i.pdf"):
            self.write_in_root(name, "x")

        self.assertEqual(self.scanned_paths(), ["a.md", "b.MD", "c.markdown", "d.Markdown"])

    def test_a_directory_named_like_a_note_is_not_read_as_one(self):
        self.make_dir("root/folder.md")
        self.write_in_root("folder.md/inner.md", "inner")

        self.assertEqual(self.scanned_paths(), ["folder.md/inner.md"])


class SymlinkTest(ScanFixture):
    def build_hostile_tree(self):
        self.write_in_root("real.md", "real")
        self.write_in_root("dir/inside.md", "inside")
        self.symlink("real.md", "file-link.md")
        self.symlink("dir", "dir-link")
        self.symlink("nowhere.md", "dangling.md")
        self.symlink("cycle-b.md", "cycle-a.md")
        self.symlink("cycle-a.md", "cycle-b.md")
        self.symlink(".", "dir/up-link")
        self.symlink(self.outside, "outside-dir")
        self.symlink(os.path.join(self.outside, CANARY_FILE_NAME), "outside-file.md")

    def test_no_symlink_is_followed_or_indexed(self):
        self.build_hostile_tree()

        result = self.scan()

        self.assertEqual([e.source_path for e in result.entries], ["dir/inside.md", "real.md"])
        self.assertEqual(result.errors, ())

    def test_disabling_the_default_excludes_does_not_make_symlinks_visible(self):
        self.build_hostile_tree()

        paths = self.scanned_paths(use_default_excludes=False)

        self.assertEqual(paths, ["dir/inside.md", "real.md"])

    def test_the_canary_outside_the_root_is_never_opened_read_hashed_or_returned(self):
        self.build_hostile_tree()

        with recorded_opens() as opened:
            result = self.scan()

        self.assertTrue(opened, "the recorder saw no open events, so it proves nothing")
        self.assertNotIn(CANARY_FILE_NAME, opened)
        self.assertFalse([name for name in opened if CANARY_FILE_NAME in name])
        self.assertNotIn(hashlib.sha256(CANARY_TEXT.encode()).hexdigest(), [e.sha256 for e in result.entries])
        self.assertNotIn(CANARY_FILE_NAME, repr(result))

    def test_the_audit_recorder_would_notice_an_open_of_the_canary(self):
        with recorded_opens() as opened:
            with open(os.path.join(self.outside, CANARY_FILE_NAME), "rb"):
                pass

        self.assertIn(os.path.join(self.outside, CANARY_FILE_NAME), opened)

    def test_a_fifo_is_skipped_without_hanging(self):
        self.make_fifo("pipe.md")
        self.make_fifo("sub/other.md")
        self.write_in_root("ok.md", "ok")

        result = run_with_deadline(self.scan)

        self.assertEqual([e.source_path for e in result.entries], ["ok.md"])
        self.assertEqual(result.errors, ())


class ErrorTest(ScanFixture):
    def test_a_non_utf8_note_is_an_error_and_never_indexed(self):
        self.write_in_root("latin1.md", b"caf\xe9")
        self.write_in_root("ok.md", "ok")

        self.assertEqual(self.scanned_paths(), ["ok.md"])
        self.assertEqual(self.errors(), [("latin1.md", "not_utf8")])

    def test_a_note_over_the_size_limit_is_an_error_and_exactly_the_limit_is_fine(self):
        self.write_in_root("big.md", b"a" * (MAX_NOTE_BYTES + 1))
        self.write_in_root("edge.md", b"b" * MAX_NOTE_BYTES)

        result = self.scan()

        self.assertEqual([(e.source_path, e.size_bytes) for e in result.entries], [("edge.md", MAX_NOTE_BYTES)])
        self.assertEqual([(e.source_path, e.reason.value) for e in result.errors], [("big.md", "too_large")])

    def test_a_note_with_nul_is_an_error(self):
        self.write_in_root("nul.md", b"a\x00b")

        self.assertEqual(self.errors(), [("nul.md", "has_nul")])

    def test_a_note_without_read_permission_is_an_error(self):
        if open_ignores_permission_bits():
            self.skipTest(PERMISSION_BYPASS_REASON)
        locked = self.write_in_root("locked.md", "secret")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o600)

        self.assertEqual(self.scanned_paths(), [])
        self.assertEqual(self.errors(), [("locked.md", "unreadable")])

    def test_a_permission_error_from_the_os_is_reported_as_unreadable(self):
        """Simulated EACCES: chmod 000 cannot be exercised by a process that bypasses permission bits."""
        self.write_in_root("locked.md", "x")
        self.write_in_root("ok.md", "ok")
        real_open = os.open

        def deny_locked(path, flags, *args, **kwargs):
            if path == "locked.md":
                raise PermissionError(errno.EACCES, "Permission denied")
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.object(os, "open", deny_locked), mock.patch.object(
            os, "supports_dir_fd", os.supports_dir_fd | {deny_locked}
        ):
            result = self.scan()

        self.assertEqual([e.source_path for e in result.entries], ["ok.md"])
        self.assertEqual([(e.source_path, e.reason.value) for e in result.errors], [("locked.md", "unreadable")])

    def test_a_directory_without_permission_is_an_error_and_the_scan_continues(self):
        if open_ignores_permission_bits():
            self.skipTest(PERMISSION_BYPASS_REASON)
        locked = self.make_dir("root/locked")
        self.write_in_root("locked/n.md", "x")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o700)
        self.write_in_root("ok.md", "ok")

        self.assertEqual(self.scanned_paths(), ["ok.md"])
        self.assertEqual(self.errors(), [("locked", "unreadable")])

    def test_a_name_that_is_not_valid_utf8_is_a_bad_name_and_never_opened(self):
        refusal = create_raw_named_file(self.root, b"bad-\xff.md", b"x")
        if refusal is not None:
            self.skipTest(refusal)
        self.write_in_root("ok.md", "ok")

        with recorded_opens() as opened:
            result = self.scan()

        self.assertEqual([(e.source_path, e.reason.value) for e in result.errors], [("bad-%FF.md", "bad_name")])
        self.assertEqual([e.source_path for e in result.entries], ["ok.md"])
        self.assertFalse([name for name in opened if "bad-" in name])

    def test_two_names_that_normalise_to_the_same_nfc_name_fail_closed(self):
        self.write_in_root(NFC_E + ".md", "composed")
        self.write_in_root(NFD_E + ".md", "decomposed")
        if len(os.listdir(self.root)) != 2:
            self.skipTest("this filesystem normalises names, so both spellings cannot coexist")

        with self.assertRaises(SecondBrainError) as caught:
            self.scan()

        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)

    def test_a_decomposed_name_is_indexed_under_its_nfc_path_and_read_by_its_raw_name(self):
        self.write_in_root(NFD_E + "/" + NFD_E + ".md", "decomposed")
        if os.listdir(self.root) != [NFD_E]:
            self.skipTest("this filesystem normalises names, so the raw form cannot be created")

        result = self.scan()

        self.assertEqual([(e.source_path, e.sha256) for e in result.entries], [(NFC_E + "/" + NFC_E + ".md", sha256("decomposed"))])
        self.assertEqual(result.errors, ())

    def test_a_missing_source_root_fails_closed_with_io_error(self):
        with self.assertRaises(SecondBrainError) as caught:
            self.scan(root=self.path("missing"))

        self.assertIs(caught.exception.code, ErrorCode.IO_ERROR)


class DeterminismTest(ScanFixture):
    FILES = ("zeta.md", "alpha.md", "mid/one.md", "mid/two.markdown", "a b.md", "\u00e9.md", "Upper.MD", "deep/er/est/n.md")

    def build(self, base_name, order):
        root = self.make_dir(base_name)
        for name in order:
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"body of {name}")
        return root

    def test_creation_order_does_not_change_the_result(self):
        forward = self.scan(root=self.build("forward", self.FILES))
        backward = self.scan(root=self.build("backward", self.FILES[::-1]))

        self.assertEqual(forward, backward)

    def test_entries_are_ordered_by_the_utf8_bytes_of_the_path(self):
        paths = [e.source_path for e in self.scan(root=self.build("tree", self.FILES)).entries]

        self.assertEqual(paths, sorted(self.FILES, key=lambda p: p.encode("utf-8")))

    def test_scanning_twice_yields_equal_results(self):
        root = self.build("tree", self.FILES)

        self.assertEqual(self.scan(root=root), self.scan(root=root))


class SourceUnchangedTest(ScanFixture):
    def build_everything(self):
        self.write_in_root("a.md", "alpha")
        self.write_in_root("sub/b.markdown", "beta")
        self.write_in_root(".git/config.md", "hidden")
        self.write_in_root("latin1.md", b"\xff")
        self.write_in_root("nul.md", b"\x00")
        self.write_in_root("big.md", b"a" * (MAX_NOTE_BYTES + 1))
        self.symlink(self.outside, "outside-dir")
        self.symlink("a.md", "link.md")
        self.symlink("nowhere", "dangling")
        if hasattr(os, "mkfifo"):
            self.make_fifo("pipe.md")

    def test_listing_hashes_modes_and_mtimes_are_identical_after_scanning(self):
        self.build_everything()
        before = snapshot_tree(self.root)
        outside_before = snapshot_tree(self.outside)

        run_with_deadline(self.scan)
        run_with_deadline(lambda: self.scan(use_default_excludes=False))

        self.assertEqual(snapshot_tree(self.root), before)
        self.assertEqual(snapshot_tree(self.outside), outside_before)

    def test_a_hardlinked_note_is_an_ordinary_note_that_is_read_and_never_written(self):
        original = self.write_in_root("a.md", "shared")
        os.link(original, os.path.join(self.root, "hard.md"))
        self.assertEqual(os.stat(original).st_nlink, 2)
        before = snapshot_tree(self.root)

        result = self.scan()

        self.assertEqual([(e.source_path, e.sha256) for e in result.entries], [("a.md", sha256("shared")), ("hard.md", sha256("shared"))])
        self.assertEqual(snapshot_tree(self.root), before)


class BadNameTestSkipContractTest(unittest.TestCase):
    """The real-filesystem bad_name test skips only for a refusal of the name itself, and says exactly why."""

    BAD_NAME_TEST = "test_a_name_that_is_not_valid_utf8_is_a_bad_name_and_never_opened"

    def run_the_bad_name_test_on_a_filesystem_failing_with(self, error_number):
        result = unittest.TestResult()
        with rejecting_raw_names(error_number):
            ErrorTest(self.BAD_NAME_TEST).run(result)
        return result

    def test_a_refused_name_skips_the_test_with_the_precise_reason(self):
        result = self.run_the_bad_name_test_on_a_filesystem_failing_with(errno.EILSEQ)

        self.assertEqual([reason for _, reason in result.skipped], [
            f"this filesystem rejects non-UTF-8 file names (errno {errno.EILSEQ} EILSEQ: {os.strerror(errno.EILSEQ)})",
        ])
        self.assertEqual((result.errors, result.failures), ([], []))

    def test_any_other_error_while_creating_the_name_is_an_error_not_a_skip(self):
        result = self.run_the_bad_name_test_on_a_filesystem_failing_with(errno.ENOSPC)

        self.assertEqual(result.skipped, [])
        self.assertEqual(len(result.errors), 1)


if __name__ == "__main__":
    unittest.main()
