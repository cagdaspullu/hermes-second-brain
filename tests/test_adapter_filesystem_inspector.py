import os
import tempfile
import unittest

from fs_helpers import access_ignores_permission_bits, snapshot_tree
from hermes_second_brain.adapters.filesystem_inspector import FilesystemPathInspector

ACCESS_BYPASS_REASON = "os.access ignores permission bits for this process (root)"


class TempTreeTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = os.path.realpath(temporary.name)

    def make_dir(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def make_file(self, relative, content=b"x"):
        path = os.path.join(self.root, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(content)
        return path


class InspectSourceTest(TempTreeTestCase):
    def test_describes_a_readable_directory(self):
        notes = self.make_dir("notes")

        facts = FilesystemPathInspector().inspect_source(notes)

        self.assertEqual(facts.canonical_root, notes)
        self.assertTrue(facts.exists)
        self.assertTrue(facts.is_directory)
        self.assertTrue(facts.readable)
        self.assertTrue(facts.writable_by_process)
        self.assertIs(facts.mount_read_only, False)

    def test_describes_a_missing_root_without_creating_it(self):
        missing = os.path.join(self.root, "missing")

        facts = FilesystemPathInspector().inspect_source(missing)

        self.assertIsNone(facts.canonical_root)
        self.assertFalse(facts.exists)
        self.assertFalse(facts.is_directory)
        self.assertFalse(facts.readable)
        self.assertFalse(os.path.lexists(missing))

    def test_a_dangling_symlink_root_does_not_exist(self):
        link = os.path.join(self.root, "dangling")
        os.symlink(os.path.join(self.root, "nowhere"), link)

        facts = FilesystemPathInspector().inspect_source(link)

        self.assertFalse(facts.exists)
        self.assertIsNone(facts.canonical_root)

    def test_describes_a_file_as_existing_but_not_a_directory(self):
        note = self.make_file("note.md")

        facts = FilesystemPathInspector().inspect_source(note)

        self.assertTrue(facts.exists)
        self.assertFalse(facts.is_directory)
        self.assertFalse(facts.readable)
        self.assertEqual(facts.canonical_root, note)

    def test_canonicalises_a_symlinked_root_and_dot_dot_components(self):
        real = self.make_dir("real")
        link = os.path.join(self.root, "link")
        os.symlink(real, link)
        indirect = os.path.join(self.root, "real", "..", "link")

        inspector = FilesystemPathInspector()

        self.assertEqual(inspector.inspect_source(link).canonical_root, real)
        self.assertEqual(inspector.inspect_source(indirect).canonical_root, real)

    @unittest.skipIf(access_ignores_permission_bits(), ACCESS_BYPASS_REASON)
    def test_a_directory_without_permissions_is_not_readable(self):
        locked = self.make_dir("locked")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o700)

        facts = FilesystemPathInspector().inspect_source(locked)

        self.assertTrue(facts.exists)
        self.assertTrue(facts.is_directory)
        self.assertFalse(facts.readable)

    def test_a_directory_that_cannot_be_listed_is_not_readable_even_if_access_says_yes(self):
        notes = self.make_dir("notes")

        def refuse(path):
            raise PermissionError("denied")

        facts = FilesystemPathInspector(scandir=refuse).inspect_source(notes)

        self.assertFalse(facts.readable)

    def test_reports_whether_the_process_could_write_without_writing(self):
        notes = self.make_dir("notes")

        facts = FilesystemPathInspector(access=lambda path, mode: not (mode & os.W_OK)).inspect_source(notes)

        self.assertFalse(facts.writable_by_process)
        self.assertTrue(facts.readable)

    def test_reports_a_read_only_mount_from_the_statvfs_flag(self):
        notes = self.make_dir("notes")
        read_only = lambda path: _FakeVfs(os.ST_RDONLY | 0x1000)  # noqa: E731

        facts = FilesystemPathInspector(statvfs=read_only).inspect_source(notes)

        self.assertIs(facts.mount_read_only, True)

    def test_reports_a_writable_mount_when_the_flag_is_clear(self):
        notes = self.make_dir("notes")

        facts = FilesystemPathInspector(statvfs=lambda path: _FakeVfs(0)).inspect_source(notes)

        self.assertIs(facts.mount_read_only, False)

    def test_reports_unknown_mount_state_when_statvfs_fails(self):
        notes = self.make_dir("notes")

        def failing(path):
            raise OSError("no statvfs")

        facts = FilesystemPathInspector(statvfs=failing).inspect_source(notes)

        self.assertIsNone(facts.mount_read_only)

    def test_reports_unknown_mount_state_when_the_platform_has_no_statvfs(self):
        notes = self.make_dir("notes")

        def unsupported(path):
            raise AttributeError("statvfs")

        facts = FilesystemPathInspector(statvfs=unsupported).inspect_source(notes)

        self.assertIsNone(facts.mount_read_only)

    def test_never_modifies_the_source_tree(self):
        self.make_file("notes/a.md", b"alpha")
        self.make_file("notes/sub/b.md", b"beta")
        notes = os.path.join(self.root, "notes")
        before = snapshot_tree(self.root)
        directory_mtime = os.stat(notes).st_mtime_ns

        FilesystemPathInspector().inspect_source(notes)

        self.assertEqual(snapshot_tree(self.root), before)
        self.assertEqual(os.stat(notes).st_mtime_ns, directory_mtime)


class _FakeVfs:
    def __init__(self, flag):
        self.f_flag = flag


class CanonicalizeTest(TempTreeTestCase):
    def test_resolves_symlinks_and_keeps_a_missing_tail(self):
        real = self.make_dir("real")
        link = os.path.join(self.root, "link")
        os.symlink(real, link)

        result = FilesystemPathInspector().canonicalize(os.path.join(link, "not", "yet"))

        self.assertEqual(result, os.path.join(real, "not", "yet"))

    def test_does_not_create_anything(self):
        target = os.path.join(self.root, "state", "deep")

        FilesystemPathInspector().canonicalize(target)

        self.assertFalse(os.path.lexists(os.path.join(self.root, "state")))


class LocationsOverlapTest(TempTreeTestCase):
    def overlap(self, source, state):
        return FilesystemPathInspector().locations_overlap(source, state)

    def test_the_same_directory_overlaps(self):
        notes = self.make_dir("notes")

        self.assertTrue(self.overlap(notes, notes))

    def test_an_existing_state_dir_inside_the_source_overlaps(self):
        notes = self.make_dir("notes")

        self.assertTrue(self.overlap(notes, self.make_dir("notes", "state")))

    def test_a_not_yet_existing_state_dir_inside_the_source_overlaps(self):
        notes = self.make_dir("notes")

        self.assertTrue(self.overlap(notes, os.path.join(notes, "a", "b", "state")))

    def test_a_state_dir_containing_the_source_overlaps(self):
        notes = self.make_dir("data", "notes")

        self.assertTrue(self.overlap(notes, os.path.join(self.root, "data")))

    def test_two_names_for_the_same_directory_overlap(self):
        notes = self.make_dir("notes")
        alias = os.path.join(self.root, "alias")
        os.symlink(notes, alias)

        self.assertTrue(self.overlap(notes, alias))
        self.assertTrue(self.overlap(alias, notes))
        self.assertTrue(self.overlap(notes, os.path.join(alias, "state")))

    def test_unrelated_directories_do_not_overlap(self):
        notes = self.make_dir("notes")
        state = self.make_dir("state")

        self.assertFalse(self.overlap(notes, state))

    def test_a_state_dir_that_does_not_exist_yet_beside_the_source_does_not_overlap(self):
        notes = self.make_dir("notes")

        self.assertFalse(self.overlap(notes, os.path.join(self.root, "state", "second-brain")))

    def test_sibling_names_sharing_a_prefix_do_not_overlap(self):
        notes = self.make_dir("notes")
        sibling = self.make_dir("notes-state")

        self.assertFalse(self.overlap(notes, sibling))

    def test_does_not_create_anything(self):
        notes = self.make_dir("notes")
        before = snapshot_tree(self.root)

        self.overlap(notes, os.path.join(self.root, "state", "x"))

        self.assertEqual(snapshot_tree(self.root), before)


if __name__ == "__main__":
    unittest.main()
