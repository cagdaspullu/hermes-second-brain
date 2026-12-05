"""Lock-less reads of the file state store: bytes in, bytes out, nothing created, nothing decoded."""

import errno
import os
import unittest
from unittest import mock

from sb_processing.adapters import state_dir
from sb_processing.domain import codec
from sb_processing.domain.errors import ProcessingErrorCode
from sb_processing.usecases.ports import CommitResult, StoreListing
from sbprocessing.store_support import GEN1, GEN2, StoreCase, snapshot, write_file


class AbsentStateTest(StoreCase):
    def test_a_missing_state_directory_reads_as_none_and_creates_nothing(self):
        before = snapshot(self.root)

        self.assertIsNone(self.store().read_current())
        self.assertIsNone(self.store().read_previous())
        self.assertEqual(StoreListing((), ()), self.store().list_names())

        self.assertEqual(before, snapshot(self.root))
        self.assertFalse(os.path.exists(self.state_dir))

    def test_an_existing_state_directory_without_processing_stays_untouched(self):
        os.makedirs(self.state_dir)
        before = snapshot(self.root)

        self.assertIsNone(self.store().read_current())
        self.assertIsNone(self.store().read_previous())
        self.assertEqual(StoreListing((), ()), self.store().list_names())

        self.assertEqual(before, snapshot(self.root))

    def test_a_processing_directory_without_files_reads_as_none_and_creates_nothing(self):
        self.make_processing()
        before = snapshot(self.root)

        self.assertIsNone(self.store().read_current())
        self.assertIsNone(self.store().read_previous())
        self.assertEqual(StoreListing((), ()), self.store().list_names())

        self.assertEqual(before, snapshot(self.root))
        self.assertEqual([], self.current_files())


class ReadBytesTest(StoreCase):
    def test_reads_return_the_exact_bytes_of_the_files(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)
        binary = bytes(range(256)) + b"\r\n\x00caf\xc3\xa9"
        write_file(self.state_path, binary)

        self.assertEqual(binary, self.store().read_current())
        self.assertEqual(GEN1, self.store().read_previous())

    def test_an_empty_file_is_empty_bytes_not_none(self):
        self.make_processing()
        write_file(self.state_path, b"")

        self.assertEqual(b"", self.store().read_current())

    def test_reads_do_not_decode_or_validate(self):
        self.make_processing()
        write_file(self.state_path, b"\xff\xfe not json at all")

        self.assertEqual(b"\xff\xfe not json at all", self.store().read_current())

    def test_a_read_does_not_change_anything(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)
        before = snapshot(self.root)

        self.store().read_current()
        self.store().read_previous()
        self.store().list_names()

        self.assertEqual(before, snapshot(self.root))

    def test_a_session_reads_the_same_files(self):
        self.commit(GEN1)
        self.commit(GEN2, GEN1)

        with self.store().exclusive() as session:
            self.assertEqual(GEN2, session.read_current())
            self.assertEqual(GEN1, session.read_previous())

    def test_a_session_on_a_fresh_directory_reads_none(self):
        with self.store().exclusive() as session:
            self.assertIsNone(session.read_current())
            self.assertIsNone(session.read_previous())

    def test_reads_work_while_the_lock_is_held_in_this_process(self):
        self.commit(GEN1)

        with self.store().exclusive():
            self.assertEqual(GEN1, self.store().read_current())
            self.assertEqual(StoreListing((), ()), self.store().list_names())


class SizeLimitTest(StoreCase):
    def test_the_limit_is_the_one_of_the_domain_codec(self):
        self.assertIs(codec.MAX_STATE_BYTES, state_dir.MAX_STATE_BYTES)

    def test_a_file_of_exactly_the_limit_is_read_and_one_byte_more_is_too_large(self):
        self.make_processing()
        write_file(self.state_path, b"x" * 40)
        with mock.patch.object(state_dir, "MAX_STATE_BYTES", 40):
            self.assertEqual(b"x" * 40, self.store().read_current())
            write_file(self.state_path, b"x" * 41)

            self.assertCode("STATE_TOO_LARGE", self.store().read_current)

    def test_a_previous_generation_over_the_limit_is_too_large_too(self):
        self.make_processing()
        write_file(self.prev_path, b"x" * 9)
        with mock.patch.object(state_dir, "MAX_STATE_BYTES", 8):
            self.assertCode("STATE_TOO_LARGE", self.store().read_previous)

    def test_a_real_file_one_byte_over_64_mib_is_too_large(self):
        self.make_processing()
        descriptor = os.open(self.state_path, os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            os.ftruncate(descriptor, codec.MAX_STATE_BYTES + 1)
        finally:
            os.close(descriptor)

        self.assertCode("STATE_TOO_LARGE", self.store().read_current)

    def test_a_huge_file_is_not_read_beyond_the_limit_plus_one(self):
        self.make_processing()
        write_file(self.state_path, b"x" * 100)
        requested = []
        real_read = os.read

        def spying_read(descriptor, count):
            requested.append(count)
            return real_read(descriptor, count)

        with mock.patch.object(state_dir, "MAX_STATE_BYTES", 10), mock.patch.object(os, "read", spying_read):
            self.assertCode("STATE_TOO_LARGE", self.store().read_current)

        self.assertTrue(requested)
        self.assertLessEqual(max(requested), 11)


class IoErrorTest(StoreCase):
    def setUp(self):
        super().setUp()
        self.make_processing()
        write_file(self.state_path, b"secret-note-content")

    def test_a_permission_error_is_state_io_with_the_errno_name_only(self):
        real_open = os.open

        def refusing_open(path, flags, *arguments):
            if os.path.basename(path) == "state.json":
                raise PermissionError(errno.EACCES, "Permission denied", path)
            return real_open(path, flags, *arguments)

        with mock.patch.object(os, "open", refusing_open):
            error = self.assertCode("STATE_IO", self.store().read_current)

        self.assertIn("EACCES", error.message)
        self.assertNotIn(self.root, error.message)
        self.assertNotIn("secret-note-content", error.message)

    def test_a_really_unreadable_file_is_state_io(self):
        os.chmod(self.state_path, 0)
        if self.permissions_are_ignored(self.state_path):
            self.skipTest("this process holds a capability that ignores file modes (DAC override)")

        error = self.assertCode("STATE_IO", self.store().read_current)

        self.assertIn("EACCES", error.message)

    def permissions_are_ignored(self, path):
        try:
            os.close(os.open(path, os.O_RDONLY))
        except PermissionError:
            return False
        return True

    def test_any_other_oserror_is_translated_with_its_errno_name(self):
        with mock.patch.object(os, "read", side_effect=OSError(errno.EIO, "boom with /some/path")):
            error = self.assertCode("STATE_IO", self.store().read_current)

        self.assertIn("EIO", error.message)
        self.assertNotIn("/some/path", error.message)
        self.assertIs(ProcessingErrorCode.STATE_IO, error.code)

    def test_an_unlistable_processing_directory_is_state_io(self):
        with mock.patch.object(os, "listdir", side_effect=PermissionError(errno.EACCES, "denied")):
            error = self.assertCode("STATE_IO", self.store().list_names)

        self.assertIn("EACCES", error.message)


class ListNamesTest(StoreCase):
    def test_temporaries_and_quarantine_names_are_listed_sorted(self):
        self.make_processing()
        write_file(os.path.join(self.processing, ".state-bbb.tmp"), b"x")
        write_file(os.path.join(self.processing, ".state-aaa.tmp"), b"x")
        write_file(os.path.join(self.processing, "state.json"), b"x")
        write_file(os.path.join(self.processing, ".state-zzz.txt"), b"x")
        write_file(os.path.join(self.processing, "other.tmp"), b"x")
        os.mkdir(self.quarantine_dir, 0o700)
        write_file(os.path.join(self.quarantine_dir, "state-2.json"), b"x")
        write_file(os.path.join(self.quarantine_dir, "prev-1.json"), b"x")
        before = snapshot(self.root)

        listing = self.store().list_names()

        self.assertEqual(StoreListing((".state-aaa.tmp", ".state-bbb.tmp"), ("prev-1.json", "state-2.json")), listing)
        self.assertEqual(before, snapshot(self.root))

    def test_only_regular_temporary_files_are_listed_as_temporaries(self):
        self.make_processing()
        os.mkdir(os.path.join(self.processing, ".state-dir.tmp"))
        os.symlink("state.json", os.path.join(self.processing, ".state-link.tmp"))
        write_file(os.path.join(self.processing, ".state-file.tmp"), b"x")

        self.assertEqual((".state-file.tmp",), self.store().list_names().temporaries)

    def test_the_listing_is_empty_for_a_missing_quarantine_directory(self):
        self.make_processing()
        write_file(os.path.join(self.processing, ".state-x.tmp"), b"x")

        self.assertEqual(StoreListing((".state-x.tmp",), ()), self.store().list_names())


class ValueObjectTest(unittest.TestCase):
    def test_the_result_types_are_immutable_values(self):
        self.assertEqual(CommitResult(True), CommitResult(directory_synced=True))
        self.assertNotEqual(CommitResult(True), CommitResult(False))
        with self.assertRaises(AttributeError):
            CommitResult(True).directory_synced = False
        with self.assertRaises(AttributeError):
            StoreListing((), ()).temporaries = (".state-x.tmp",)


if __name__ == "__main__":
    unittest.main()
