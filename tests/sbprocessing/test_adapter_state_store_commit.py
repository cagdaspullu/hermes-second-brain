"""Commit, previous generation, restore, quarantine and temp clean-up of the file state store (no faults here)."""

import os
import unittest
from unittest import mock

from sb_processing.usecases.ports import CommitResult
from sbprocessing.store_support import GEN1, GEN2, GEN3, StoreCase, mode_of, read_file, snapshot, umask, write_file


class FirstCommitTest(StoreCase):
    def test_the_first_commit_creates_the_state_with_private_modes_whatever_the_umask(self):
        for mask in (0o000, 0o077, 0o022, 0o277):
            with self.subTest(umask=oct(mask)):
                self.setUp()
                with umask(mask):
                    result = self.commit(GEN1)

                self.assertEqual(CommitResult(True), result)
                self.assertEqual(0o700, mode_of(self.state_dir))
                self.assertEqual(0o700, mode_of(self.processing))
                self.assertEqual(0o600, mode_of(self.state_path))
                self.assertEqual(0o600, mode_of(self.lock_path))

    def test_the_first_commit_writes_the_bytes_and_no_previous_generation(self):
        self.commit(GEN1)

        self.assertEqual(GEN1, read_file(self.state_path))
        self.assertFalse(os.path.lexists(self.prev_path))
        self.assertEqual(["lock", "state.json"], self.current_files())

    def test_missing_ancestors_of_the_state_directory_are_created_private(self):
        self.commit(GEN1)

        self.assertEqual(0o700, mode_of(os.path.join(self.root, "state")))

    def test_every_created_directory_has_its_parent_synced(self):
        synced = set()

        def spying_fsync(descriptor):
            synced.add(os.fstat(descriptor).st_ino)

        with self.store(fsync=spying_fsync).exclusive():
            pass

        for parent in (self.root, os.path.join(self.root, "state"), self.state_dir):
            with self.subTest(parent=os.path.relpath(parent, self.root)):
                self.assertIn(os.stat(parent).st_ino, synced)

    def test_an_existing_state_directory_keeps_its_mode(self):
        os.makedirs(self.state_dir)
        os.chmod(self.state_dir, 0o750)

        self.commit(GEN1)

        self.assertEqual(0o750, mode_of(self.state_dir))
        self.assertEqual(0o700, mode_of(self.processing))

    def test_a_state_directory_reached_through_a_symlink_to_a_directory_is_used(self):
        real = os.path.join(self.root, "real-state")
        os.makedirs(real)
        os.symlink(real, self.state_dir_alias())

        with self._store_class(self.state_dir_alias()).exclusive() as session:
            session.commit(GEN1, None)

        self.assertEqual(GEN1, read_file(os.path.join(real, "processing", "state.json")))

    def state_dir_alias(self):
        return os.path.join(self.root, "alias")

    def test_empty_bytes_can_be_committed(self):
        self.commit(b"")

        self.assertEqual(b"", read_file(self.state_path))


class SecondCommitTest(StoreCase):
    def test_the_second_commit_makes_the_previous_generation_equal_to_the_first_state(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)

        self.assertEqual(GEN2, read_file(self.state_path))
        self.assertEqual(GEN1, read_file(self.prev_path))
        self.assertEqual(0o600, mode_of(self.prev_path))

    def test_the_third_commit_rotates_again(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)
        self.commit(GEN3, GEN2)

        self.assertEqual(GEN3, read_file(self.state_path))
        self.assertEqual(GEN2, read_file(self.prev_path))

    def test_the_previous_bytes_are_what_the_caller_says_not_what_is_on_disk(self):
        self.commit(GEN1)
        write_file(self.state_path, b"hand edited")

        self.commit(GEN2, GEN1)

        self.assertEqual(GEN1, read_file(self.prev_path))

    def test_without_previous_bytes_an_existing_previous_generation_is_left_alone(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)

        self.commit(GEN3, None)

        self.assertEqual(GEN3, read_file(self.state_path))
        self.assertEqual(GEN1, read_file(self.prev_path))

    def test_no_temporary_file_remains_after_any_commit(self):
        self.commit(GEN1)
        self.assertEqual([], self.temp_names())
        self.commit(GEN2, GEN1)
        self.assertEqual([], self.temp_names())

    def test_the_commit_reports_a_synced_directory(self):
        self.commit(GEN1)

        self.assertEqual(CommitResult(directory_synced=True), self.commit(GEN2, GEN1))

    def test_a_commit_is_visible_to_a_new_store_instance(self):
        self.commit(GEN1)

        self.assertEqual(GEN1, self.store().read_current())

    def test_only_bytes_are_accepted(self):
        with self.store().exclusive() as session:
            for bad in ("text", bytearray(b"x"), None, 5):
                with self.subTest(new=bad):
                    with self.assertRaises(TypeError):
                        session.commit(bad, None)
            with self.assertRaises(TypeError):
                session.commit(GEN1, "text")
            with self.assertRaises(TypeError):
                session.restore_previous(None)

        self.assertIsNone(self.store().read_current())


class RestorePreviousTest(StoreCase):
    def test_restore_writes_the_given_bytes_to_the_current_state_and_keeps_the_previous_file(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)

        with self.store().exclusive() as session:
            result = session.restore_previous(GEN1)

        self.assertEqual(CommitResult(True), result)
        self.assertEqual(GEN1, read_file(self.state_path))
        self.assertEqual(GEN1, read_file(self.prev_path))
        self.assertEqual([], self.temp_names())
        self.assertEqual(0o600, mode_of(self.state_path))

    def test_restore_works_when_the_current_state_is_missing(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)
        os.rename(self.state_path, os.path.join(self.root, "moved"))

        with self.store().exclusive() as session:
            session.restore_previous(GEN1)

        self.assertEqual(GEN1, read_file(self.state_path))


class QuarantineTest(StoreCase):
    def setUp(self):
        super().setUp()
        self.commit(GEN1)
        self.commit(GEN2, GEN1)

    def test_quarantine_moves_the_current_state_and_names_are_numbered_from_one(self):
        names = []
        for number, content in enumerate((b"bad-1", b"bad-2", b"bad-3"), start=1):
            write_file(self.state_path, content)
            with self.store().exclusive() as session:
                names.append(session.quarantine("current"))
            self.assertFalse(os.path.lexists(self.state_path))
            self.assertEqual(content, read_file(os.path.join(self.quarantine_dir, f"state-{number}.json")))

        self.assertEqual(["state-1.json", "state-2.json", "state-3.json"], names)

    def test_quarantine_moves_the_previous_generation_with_its_own_numbering(self):
        write_file(self.prev_path, b"old-1")
        with self.store().exclusive() as session:
            first = session.quarantine("previous")
        write_file(self.prev_path, b"old-2")
        with self.store().exclusive() as session:
            second = session.quarantine("previous")

        self.assertEqual(["prev-1.json", "prev-2.json"], [first, second])
        self.assertEqual(b"old-1", read_file(os.path.join(self.quarantine_dir, "prev-1.json")))
        self.assertEqual(b"old-2", read_file(os.path.join(self.quarantine_dir, "prev-2.json")))
        self.assertFalse(os.path.lexists(self.prev_path))
        self.assertEqual(GEN2, read_file(self.state_path))

    def test_the_directory_is_created_private_on_first_use_and_only_then(self):
        self.assertFalse(os.path.exists(self.quarantine_dir))

        with umask(0):
            with self.store().exclusive() as session:
                session.quarantine("current")

        self.assertEqual(0o700, mode_of(self.quarantine_dir))
        self.assertEqual(0o600, mode_of(os.path.join(self.quarantine_dir, "state-1.json")))

    def test_the_smallest_unused_number_is_taken_and_nothing_is_overwritten(self):
        os.mkdir(self.quarantine_dir, 0o700)
        write_file(os.path.join(self.quarantine_dir, "state-1.json"), b"keep-1")
        write_file(os.path.join(self.quarantine_dir, "state-3.json"), b"keep-3")
        os.symlink("nowhere", os.path.join(self.quarantine_dir, "state-2.json"))
        before = snapshot(self.quarantine_dir)

        with self.store().exclusive() as session:
            name = session.quarantine("current")

        self.assertEqual("state-4.json", name)
        after = snapshot(self.quarantine_dir)
        for kept in ("state-1.json", "state-2.json", "state-3.json"):
            self.assertEqual(before[kept], after[kept])
        self.assertEqual(GEN2, read_file(os.path.join(self.quarantine_dir, "state-4.json")))

    def test_a_gap_is_filled_with_the_smallest_free_number(self):
        os.mkdir(self.quarantine_dir, 0o700)
        write_file(os.path.join(self.quarantine_dir, "state-1.json"), b"a")
        write_file(os.path.join(self.quarantine_dir, "state-3.json"), b"c")

        with self.store().exclusive() as session:
            self.assertEqual("state-2.json", session.quarantine("current"))

    def test_other_prefixes_do_not_count_for_the_number(self):
        os.mkdir(self.quarantine_dir, 0o700)
        write_file(os.path.join(self.quarantine_dir, "prev-1.json"), b"a")

        with self.store().exclusive() as session:
            self.assertEqual("state-1.json", session.quarantine("current"))

    def test_a_missing_source_is_state_io_and_nothing_changes(self):
        os.remove(self.prev_path)
        before = snapshot(self.processing)

        with self.store().exclusive() as session:
            error = self.assertCode("STATE_IO", session.quarantine, "previous")

        self.assertIn("ENOENT", error.message)
        self.assertEqual(before, snapshot(self.processing))
        self.assertFalse(os.path.exists(self.quarantine_dir))

    def test_an_unknown_target_is_refused(self):
        with self.store().exclusive() as session:
            for bad in ("state.json", "", None, "CURRENT"):
                with self.subTest(which=bad):
                    with self.assertRaises(ValueError):
                        session.quarantine(bad)

        self.assertEqual(GEN2, read_file(self.state_path))

    def test_quarantined_files_are_listed_and_never_removed_by_the_store(self):
        with self.store().exclusive() as session:
            session.quarantine("current")
            session.remove_temporaries()
            session.commit(GEN3, None)

        self.assertEqual(("state-1.json",), self.store().list_names().quarantine)
        self.assertEqual(GEN2, read_file(os.path.join(self.quarantine_dir, "state-1.json")))

    def test_the_processing_directory_is_synced_after_a_move_into_an_existing_quarantine(self):
        os.mkdir(self.quarantine_dir, 0o700)
        synced = []

        def spying_fsync(descriptor):
            synced.append(os.fstat(descriptor).st_ino)

        with self.store(fsync=spying_fsync).exclusive() as session:
            del synced[:]
            session.quarantine("current")

        self.assertEqual(sorted([os.stat(self.quarantine_dir).st_ino, os.stat(self.processing).st_ino]), sorted(synced))

    def test_the_directories_are_synced_after_a_move(self):
        synced = []

        def spying_fsync(descriptor):
            synced.append(os.fstat(descriptor).st_ino)

        with self.store(fsync=spying_fsync).exclusive() as session:
            del synced[:]
            session.quarantine("current")
            quarantine_inode = os.stat(self.quarantine_dir).st_ino
            processing_inode = os.stat(self.processing).st_ino

        self.assertIn(quarantine_inode, synced)
        self.assertIn(processing_inode, synced)


class RemoveTemporariesTest(StoreCase):
    def test_only_regular_state_temp_files_are_removed_and_the_names_are_sorted(self):
        self.commit(GEN1)
        write_file(os.path.join(self.processing, ".state-b.tmp"), b"x")
        write_file(os.path.join(self.processing, ".state-a.tmp"), b"x")
        write_file(os.path.join(self.processing, ".state-.tmp"), b"x")
        os.mkdir(os.path.join(self.processing, ".state-dir.tmp"))
        write_file(os.path.join(self.processing, ".state-dir.tmp", "inner"), b"x")
        os.symlink("state.json", os.path.join(self.processing, ".state-link.tmp"))
        os.symlink("nowhere", os.path.join(self.processing, ".state-dangling.tmp"))
        write_file(os.path.join(self.processing, "foreign.tmp"), b"x")
        write_file(os.path.join(self.processing, ".state-x.txt"), b"x")
        write_file(os.path.join(self.processing, ".state.tmp"), b"x")
        write_file(os.path.join(self.processing, "state.prev.json"), b"x")
        before = snapshot(self.processing)

        with self.store().exclusive() as session:
            removed = session.remove_temporaries()

        self.assertEqual((".state-.tmp", ".state-a.tmp", ".state-b.tmp"), removed)
        after = snapshot(self.processing)
        self.assertEqual(sorted(set(before) - set(after)), sorted(removed))
        for name in set(after):
            self.assertEqual(before[name], after[name])
        self.assertEqual(GEN1, read_file(self.state_path))

    def test_the_names_are_sorted_whatever_order_the_directory_lists_them_in(self):
        self.commit(GEN1)
        for name in (".state-b.tmp", ".state-c.tmp", ".state-a.tmp"):
            write_file(os.path.join(self.processing, name), b"x")
        real_listdir = os.listdir

        def reversed_listdir(path):
            return sorted(real_listdir(path), reverse=True)

        with self.store().exclusive() as session:
            with mock.patch.object(os, "listdir", reversed_listdir):
                removed = session.remove_temporaries()

        self.assertEqual((".state-a.tmp", ".state-b.tmp", ".state-c.tmp"), removed)

    def test_nothing_to_remove_is_an_empty_tuple(self):
        with self.store().exclusive() as session:
            self.assertEqual((), session.remove_temporaries())

    def test_the_directory_is_synced_after_removing(self):
        self.commit(GEN1)
        write_file(os.path.join(self.processing, ".state-a.tmp"), b"x")
        synced = []

        def spying_fsync(descriptor):
            synced.append(os.fstat(descriptor).st_ino)

        with self.store(fsync=spying_fsync).exclusive() as session:
            del synced[:]
            session.remove_temporaries()

        self.assertIn(os.stat(self.processing).st_ino, synced)


if __name__ == "__main__":
    unittest.main()
