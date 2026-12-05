"""Path confinement of the real CLI (child processes) against hostile trees and hostile config.

Documented behaviour (also in docs/SECURITY_TESTING.md):
- Symlinks (file, directory, dangling, cyclic, pointing outside the root) and non-regular files are never
  followed, opened or indexed; hidden and archive directories are excluded by default.
- A configured source root that contains '..' components or is itself a symlink is canonicalised with
  realpath(strict) and the canonical path is what is used and shown (status), not the spelled one.
- scan.exclude can only remove paths; a glob that could be read as widening access ('..' component,
  absolute, '/' or '!' first, backslash, NUL, empty, over 256 characters, over 256 globs) is rejected
  with CONFIG_INVALID (exit 3) and the error names the offending scan.exclude[N].
- The state directory may not equal, lie under or contain the source root, also when the overlap only
  appears after resolving '..' or a symlink; such a config fails closed and writes nothing.
"""

import hashlib
import json
import os
import unittest

from fs_helpers import rejecting_raw_names
from hermes_second_brain.adapters.sqlite_index_dump import dump_logical_index

from .cli_process import run_cli
from .hostile_tree import LONG_NAME, build_hostile_tree
from .tree_snapshot import exact_snapshot
from .world import CANARY_CONTENT, CANARY_FILE_NAME, SecurityWorld

CONFIG_INVALID_EXIT = 3
INDEX_COMPLETE_EXIT = 0
INDEX_INCOMPLETE_EXIT = 10
EXPECTED_INDEXED_NOTES = sorted(
    [
        "a.md", "sub/b.md", "sub/deep/c.markdown", "normal.md", "hard.md", "dots..inside..name.md", "-leading.md",
        LONG_NAME, "unicode-çay-İstanbul-日本.md",
    ],
    key=lambda path: path.encode("utf-8"),
)


def index_file(world):
    return os.path.join(world.state, "index", "index.sqlite3")


def parsed_error(stdout):
    return json.loads(stdout)["error"]


def expected_index_exit(created):
    """The only reportable problem in the hostile tree is the non-UTF-8 name, and only if it could be created."""
    return INDEX_INCOMPLETE_EXIT if created.expects_bad_name else INDEX_COMPLETE_EXIT


def expected_error_reasons(created):
    return ["bad_name"] if created.expects_bad_name else []


class SymlinkAndSpecialFileConfinementTest(SecurityWorld):
    def test_only_regular_notes_inside_the_root_are_indexed_and_nothing_outside_is_read(self):
        created = build_hostile_tree(self)

        exit_code, stdout, stderr = run_cli(self, "index")

        self.assertEqual(exit_code, expected_index_exit(created))  # exactly the non-UTF-8 file name is reported, where one can exist
        dumped = dump_logical_index(index_file(self))
        self.assertEqual([path for path, *_ in dumped["notes"]], EXPECTED_INDEXED_NOTES)
        self.assertEqual([error["reason"] for error in json.loads(stdout)["errors"]], expected_error_reasons(created))
        everything = json.dumps(dumped, ensure_ascii=False) + stdout + stderr
        self.assertNotIn(CANARY_CONTENT, everything)
        self.assertNotIn(CANARY_FILE_NAME, everything)

    def test_search_never_returns_the_canary_through_any_link(self):
        build_hostile_tree(self)
        run_cli(self, "index")

        for query in ("CANARY", CANARY_CONTENT, "never", "b91c4d0e"):
            with self.subTest(query=query):
                exit_code, stdout, _ = run_cli(self, "search", "--", query)
                self.assertEqual((exit_code, json.loads(stdout)["results"]), (0, []))

    def test_switching_the_default_excludes_off_still_never_follows_links_or_opens_special_files(self):
        created = build_hostile_tree(self)
        self.write_config(extra="[scan]\nuse_default_excludes = false\n")

        exit_code, stdout, stderr = run_cli(self, "index")

        self.assertEqual(exit_code, expected_index_exit(created))
        indexed = {path for path, *_ in dump_logical_index(index_file(self))["notes"]}
        self.assertLessEqual({"..foo.md", ".hidden/hidden-note.md", "archive/old.md"}, indexed)  # only the defaults went away
        self.assertFalse(indexed & {"link-file.md", "pipe.md", "escape.md", "absolute-escape.md", "cycle-a.md"})
        self.assertFalse([path for path in indexed if path.startswith(("link-dir/", "escape-dir/", "loop-dir/"))])
        self.assertNotIn(CANARY_CONTENT, json.dumps(dump_logical_index(index_file(self)), ensure_ascii=False) + stdout + stderr)


class HostileTreeOnAFilesystemThatRejectsNonUtf8NamesTest(SecurityWorld):
    """The raw name is refused only while the tree is built; the CLI child process is real and unpatched."""

    def test_the_index_is_complete_without_errors_and_still_indexes_exactly_the_notes_it_should(self):
        with rejecting_raw_names():
            created = build_hostile_tree(self)
        self.assertFalse(created.expects_bad_name)

        exit_code, stdout, stderr = run_cli(self, "index")

        self.assertEqual(exit_code, INDEX_COMPLETE_EXIT)
        self.assertEqual(json.loads(stdout)["errors"], [])
        dumped = dump_logical_index(index_file(self))
        self.assertEqual([path for path, *_ in dumped["notes"]], EXPECTED_INDEXED_NOTES)
        self.assertNotIn(CANARY_CONTENT, json.dumps(dumped, ensure_ascii=False) + stdout + stderr)


class ConfiguredRootCanonicalisationTest(SecurityWorld):
    def setUp(self):
        super().setUp()
        self.write_note("a.md", "# alpha\n\nfirst\n")

    def assert_canonical_root_is_used(self, spelled_root):
        self.write_config(source=spelled_root)

        status = json.loads(run_cli(self, "status")[1])
        self.assertEqual(status["config"]["source_root"], self.source)
        self.assertEqual(run_cli(self, "index")[0], 0)
        meta = dict(dump_logical_index(index_file(self))["meta"])
        self.assertEqual(meta["root_id"], hashlib.sha256(os.fsencode(self.source)).hexdigest())

    def test_a_root_with_dotdot_components_is_canonicalised(self):
        self.assert_canonical_root_is_used(os.path.join(self.base, "sibling-root", "..", "source"))

    def test_a_root_that_is_itself_a_symlink_is_canonicalised(self):
        link = os.path.join(self.base, "root-link")
        os.symlink(self.source, link)

        self.assert_canonical_root_is_used(link)

    def test_a_root_reached_through_a_symlinked_ancestor_is_canonicalised(self):
        os.symlink(self.base, os.path.join(self.outside, "up"))

        self.assert_canonical_root_is_used(os.path.join(self.outside, "up", "source"))

    def test_a_dangling_root_symlink_fails_closed(self):
        os.symlink(os.path.join(self.base, "missing"), os.path.join(self.base, "dangling-root"))
        self.write_config(source=os.path.join(self.base, "dangling-root"))

        for command in ("status", "index"):
            with self.subTest(command=command):
                exit_code, stdout, _ = run_cli(self, command)
                self.assertEqual((exit_code, parsed_error(stdout)["code"]), (CONFIG_INVALID_EXIT, "CONFIG_INVALID"))


class ExcludeGlobsCannotWidenAccessTest(SecurityWorld):
    def write_excludes(self, globs):
        self.write_config(extra=f"[scan]\nexclude = {json.dumps(globs)}\n")

    def assert_rejected_naming(self, globs, expected_key):
        self.write_excludes(globs)

        for command in ("status", "index", "search"):
            with self.subTest(command=command):
                arguments = ("--", "alpha") if command == "search" else ()
                exit_code, stdout, _ = run_cli(self, command, *arguments)
                error = parsed_error(stdout)
                self.assertEqual((exit_code, error["code"]), (CONFIG_INVALID_EXIT, "CONFIG_INVALID"))
                self.assertIn(expected_key, error["message"])
        self.assertFalse(os.path.exists(self.state))

    def test_widening_looking_globs_are_rejected_with_the_offending_index(self):
        unsafe = ("..", "../secret", "a/../b", "a/..", "/etc", "/", "!keep", "a\\b", "a\u0000b", "", "x" * 257)
        for glob in unsafe:
            with self.subTest(glob=glob):
                self.assert_rejected_naming(["fine", glob], "scan.exclude[1]")

    def test_more_than_256_globs_are_rejected(self):
        self.assert_rejected_naming(["x"] * 257, "scan.exclude")

    def test_accepted_globs_only_remove_notes_from_the_index(self):
        self.write_note("a.md", "# alpha\n")
        self.write_note("drafts/b.md", "# beta\n")
        self.write_note("sub/c.md", "# gamma\n")
        paths_by_exclude = {}
        for name, globs in (("none", []), ("drafts", ["drafts"]), ("everything", ["**"]), ("deep", ["**/c.md"])):
            self.write_excludes(globs)
            self.assertEqual(run_cli(self, "index")[0], 0)
            paths_by_exclude[name] = {path for path, *_ in dump_logical_index(index_file(self))["notes"]}

        self.assertEqual(paths_by_exclude["none"], {"a.md", "drafts/b.md", "sub/c.md"})
        for name in ("drafts", "everything", "deep"):
            self.assertLess(paths_by_exclude[name], paths_by_exclude["none"])


class StateDirectoryMustStayOutsideSourceTest(SecurityWorld):
    def setUp(self):
        super().setUp()
        self.write_note("a.md", "# alpha\n")

    def assert_every_command_fails_closed(self, state, nothing_created_at=()):
        self.write_config(state=state)
        before = exact_snapshot(self.source)

        for command in ("status", "index", "search"):
            with self.subTest(command=command, state=state):
                arguments = ("--", "alpha") if command == "search" else ()
                exit_code, stdout, _ = run_cli(self, command, *arguments)
                self.assertEqual((exit_code, parsed_error(stdout)["code"]), (CONFIG_INVALID_EXIT, "CONFIG_INVALID"))
        self.assertEqual(exact_snapshot(self.source), before)
        for path in nothing_created_at:
            self.assertFalse(os.path.lexists(path), path)

    def test_state_dir_equal_to_the_source_root(self):
        self.assert_every_command_fails_closed(self.source)

    def test_state_dir_inside_the_source_root_even_when_it_does_not_exist_yet(self):
        inside = os.path.join(self.source, "state")

        self.assert_every_command_fails_closed(inside, nothing_created_at=[inside])

    def test_state_dir_containing_the_source_root(self):
        self.assert_every_command_fails_closed(self.base)

    def test_state_dir_inside_the_source_root_spelled_with_dotdot(self):
        spelled = os.path.join(self.base, "sibling-root", "..", "source", "state")

        self.assert_every_command_fails_closed(spelled, nothing_created_at=[os.path.join(self.source, "state")])

    def test_state_dir_that_is_a_symlink_to_the_source_root(self):
        link = os.path.join(self.base, "state-link")
        os.symlink(self.source, link)

        self.assert_every_command_fails_closed(link)

    def test_state_dir_below_a_symlink_to_the_source_root(self):
        link = os.path.join(self.base, "state-link")
        os.symlink(self.source, link)

        self.assert_every_command_fails_closed(os.path.join(link, "inner"), nothing_created_at=[os.path.join(self.source, "inner")])

    def test_state_dir_that_is_a_symlink_to_a_not_yet_existing_place_inside_the_source(self):
        link = os.path.join(self.base, "dangling-state")
        os.symlink(os.path.join(self.source, "later"), link)

        self.assert_every_command_fails_closed(link, nothing_created_at=[os.path.join(self.source, "later")])

    def test_state_dir_that_is_a_symlink_to_a_directory_containing_the_source_root(self):
        link = os.path.join(self.base, "up-link")
        os.symlink(self.base, link)

        self.assert_every_command_fails_closed(link)

    def test_a_state_dir_beside_the_source_root_is_accepted(self):
        self.write_config(state=os.path.join(self.base, "state", "second-brain"))

        self.assertEqual(run_cli(self, "index")[0], 0)
        self.assertEqual(os.listdir(self.source), ["a.md"])


if __name__ == "__main__":
    unittest.main()
