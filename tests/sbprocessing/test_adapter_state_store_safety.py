"""STATE_UNSAFE: hostile or unexpected shapes of the state directory and files, and the forbidden roots."""

import os
import threading
import unittest
from unittest import mock

from sb_processing.adapters import durable_files, state_dir
from sbprocessing.store_support import GEN1, GEN2, StoreCase, read_file, snapshot, write_file


class UnsafeCase(StoreCase):
    def assertEveryOperationUnsafe(self, **store_options):
        """Reads, listing and the exclusive session all refuse; none of them changes anything."""
        before = snapshot(self.root)
        store = self.store(**store_options)

        self.assertCode("STATE_UNSAFE", store.read_current)
        self.assertCode("STATE_UNSAFE", store.read_previous)
        self.assertCode("STATE_UNSAFE", store.list_names)
        with self.assertRaises(Exception) as caught:
            with store.exclusive():
                self.fail("the session must not start")
        self.assertEqual("STATE_UNSAFE", caught.exception.code.value)

        self.assertEqual(before, snapshot(self.root))


class ProcessingDirectoryTest(UnsafeCase):
    def test_a_symlinked_processing_directory_is_unsafe_and_its_target_is_untouched(self):
        target = os.path.join(self.root, "elsewhere")
        os.makedirs(target)
        os.chmod(target, 0o700)
        write_file(os.path.join(target, "state.json"), GEN1)
        os.makedirs(self.state_dir)
        os.symlink(target, self.processing)

        self.assertEveryOperationUnsafe()

    def test_a_dangling_symlink_as_processing_directory_is_unsafe(self):
        os.makedirs(self.state_dir)
        os.symlink(os.path.join(self.root, "nowhere"), self.processing)

        self.assertEveryOperationUnsafe()

    def test_a_regular_file_as_processing_directory_is_unsafe(self):
        os.makedirs(self.state_dir)
        write_file(self.processing, b"not a directory")

        self.assertEveryOperationUnsafe()

    def test_group_or_other_writable_modes_are_unsafe(self):
        for mode in (0o770, 0o720, 0o707, 0o702, 0o777, 0o722):
            with self.subTest(mode=oct(mode)):
                StoreCase.setUp(self)
                self.make_processing(mode)

                self.assertEveryOperationUnsafe()

    def test_modes_that_are_not_group_or_other_writable_are_accepted(self):
        for mode in (0o700, 0o750, 0o755, 0o500):
            with self.subTest(mode=oct(mode)):
                StoreCase.setUp(self)
                self.make_processing(mode)

                self.assertIsNone(self.store().read_current())
                self.assertEqual((), self.store().list_names().temporaries)

    def test_a_directory_owned_by_somebody_else_is_unsafe(self):
        self.make_processing()
        with mock.patch.object(state_dir, "effective_user_id", return_value=os.geteuid() + 1):
            self.assertEveryOperationUnsafe()

    def test_a_really_foreign_owner_is_unsafe(self):
        self.make_processing()
        try:
            os.chown(self.processing, os.geteuid() + 12345, -1)
        except PermissionError:
            self.skipTest("this process may not change an owner; the ownership rule is covered with a patched effective user id")
        self.addCleanup(os.chown, self.processing, os.geteuid(), -1)

        self.assertEveryOperationUnsafe()

    def test_a_state_directory_that_is_a_file_is_unsafe(self):
        os.makedirs(os.path.dirname(self.state_dir))
        write_file(self.state_dir, b"file")

        self.assertEveryOperationUnsafe()

    def test_a_state_directory_whose_parent_is_a_file_is_unsafe_not_an_io_error(self):
        write_file(os.path.join(self.root, "state"), b"file")

        self.assertEveryOperationUnsafe()

    def test_the_quarantine_directory_must_be_a_real_private_directory_too(self):
        self.commit(GEN1)
        target = os.path.join(self.root, "q-target")
        os.makedirs(target)
        os.symlink(target, self.quarantine_dir)

        self.assertCode("STATE_UNSAFE", self.store().list_names)
        with self.store().exclusive() as session:
            self.assertCode("STATE_UNSAFE", session.quarantine, "current")
        self.assertEqual([], os.listdir(target))
        self.assertEqual(GEN1, read_file(self.state_path))

    def test_a_group_writable_quarantine_directory_is_unsafe(self):
        self.commit(GEN1)
        os.mkdir(self.quarantine_dir)
        os.chmod(self.quarantine_dir, 0o770)

        with self.store().exclusive() as session:
            self.assertCode("STATE_UNSAFE", session.quarantine, "current")
        self.assertEqual(GEN1, read_file(self.state_path))


class FileShapeTest(UnsafeCase):
    def setUp(self):
        super().setUp()
        self.commit(GEN1)
        self.commit(GEN2, GEN1)

    def replace_with(self, path, make):
        os.rename(path, path + ".saved")
        make(path)

    def test_symlinked_state_files_are_unsafe_and_the_target_is_not_read(self):
        for name in ("state", "previous"):
            with self.subTest(file=name):
                StoreCase.setUp(self)
                self.commit(GEN1)
                self.commit(GEN2, GEN1)
                path = self.state_path if name == "state" else self.prev_path
                target = os.path.join(self.root, "target-" + name)
                write_file(target, b"target content")
                self.replace_with(path, lambda link: os.symlink(target, link))

                reader = self.store().read_current if name == "state" else self.store().read_previous
                self.assertCode("STATE_UNSAFE", reader)
                with self.store().exclusive() as session:
                    self.assertCode("STATE_UNSAFE", session.read_current if name == "state" else session.read_previous)
                self.assertEqual(b"target content", read_file(target))

    def test_a_dangling_symlink_as_state_file_is_unsafe_not_absent(self):
        self.replace_with(self.state_path, lambda link: os.symlink(os.path.join(self.root, "nowhere"), link))

        self.assertCode("STATE_UNSAFE", self.store().read_current)

    def test_a_directory_where_a_state_file_should_be_is_unsafe(self):
        self.replace_with(self.state_path, os.mkdir)
        self.replace_with(self.prev_path, os.mkdir)

        self.assertCode("STATE_UNSAFE", self.store().read_current)
        self.assertCode("STATE_UNSAFE", self.store().read_previous)

    def test_a_fifo_is_unsafe_and_does_not_hang(self):
        self.replace_with(self.state_path, lambda fifo: os.mkfifo(fifo, 0o600))
        outcome = []

        def read():
            try:
                self.store().read_current()
                outcome.append("returned")
            except Exception as error:  # the test inspects the code below
                outcome.append(error)

        worker = threading.Thread(target=read, daemon=True)
        worker.start()
        worker.join(10)
        if worker.is_alive():
            self.unblock_fifo()
            worker.join(5)
            self.fail("reading a FIFO hung")

        self.assertEqual(1, len(outcome))
        self.assertEqual("STATE_UNSAFE", getattr(outcome[0], "code", None) and outcome[0].code.value)

    def unblock_fifo(self):
        descriptor = os.open(self.state_path, os.O_WRONLY | os.O_NONBLOCK)
        os.close(descriptor)

    def test_a_symlink_to_a_device_is_unsafe(self):
        if not os.path.exists(os.devnull):
            self.skipTest("no null device")
        self.replace_with(self.state_path, lambda link: os.symlink(os.devnull, link))

        self.assertCode("STATE_UNSAFE", self.store().read_current)


class LockFileTest(UnsafeCase):
    def setUp(self):
        super().setUp()
        self.make_processing()

    def test_a_symlinked_lock_file_is_unsafe_and_the_target_is_not_touched(self):
        target = os.path.join(self.root, "lock-target")
        write_file(target, b"keep")
        os.symlink(target, self.lock_path)

        with self.assertRaises(Exception) as caught:
            with self.store().exclusive():
                self.fail("the session must not start")

        self.assertEqual("STATE_UNSAFE", caught.exception.code.value)
        self.assertEqual(b"keep", read_file(target))

    def test_a_directory_or_fifo_as_lock_file_is_unsafe(self):
        for make in (os.mkdir, lambda path: os.mkfifo(path, 0o600)):
            with self.subTest(make=getattr(make, "__name__", "fifo")):
                StoreCase.setUp(self)
                self.make_processing()
                make(self.lock_path)

                with self.assertRaises(Exception) as caught:
                    with self.store().exclusive():
                        self.fail("the session must not start")

                self.assertEqual("STATE_UNSAFE", caught.exception.code.value)

    def test_a_lock_file_that_is_group_writable_is_made_private_by_the_owner(self):
        write_file(self.lock_path, b"", 0o666)

        with self.store().exclusive():
            pass

        self.assertEqual(0o600, os.stat(self.lock_path).st_mode & 0o777)


class NonPosixTest(UnsafeCase):
    def test_without_fcntl_every_operation_is_unsafe_with_a_clear_message_and_nothing_is_created(self):
        before = snapshot(self.root)
        with mock.patch.object(durable_files, "fcntl", None):
            store = self.store()
            errors = [
                self.assertCode("STATE_UNSAFE", store.read_current),
                self.assertCode("STATE_UNSAFE", store.read_previous),
                self.assertCode("STATE_UNSAFE", store.list_names),
            ]
            with self.assertRaises(Exception) as caught:
                with store.exclusive():
                    self.fail("the session must not start")
            errors.append(caught.exception)

        self.assertEqual(before, snapshot(self.root))
        for error in errors:
            self.assertEqual("STATE_UNSAFE", error.code.value)
            self.assertIn("POSIX", error.message)


class ForbiddenRootTest(UnsafeCase):
    def setUp(self):
        super().setUp()
        self.source = os.path.join(self.root, "notes")
        os.makedirs(self.source)
        write_file(os.path.join(self.source, "a.md"), b"note")

    def state_at(self, path):
        self.state_dir = path
        self.processing = os.path.join(path, "processing")

    def test_a_state_directory_inside_the_forbidden_root_is_refused_and_nothing_is_created(self):
        self.state_at(os.path.join(self.source, ".state"))

        self.assertEveryOperationUnsafe(forbidden_roots=(self.source,))

    def test_the_forbidden_root_itself_is_refused(self):
        self.state_at(self.source)

        self.assertEveryOperationUnsafe(forbidden_roots=(self.source,))

    def test_a_state_directory_that_contains_the_forbidden_root_is_refused(self):
        self.state_at(self.root)

        self.assertEveryOperationUnsafe(forbidden_roots=(self.source,))

    def test_a_symlink_alias_into_the_forbidden_root_is_refused(self):
        alias = os.path.join(self.root, "alias")
        os.symlink(self.source, alias)
        self.state_at(alias)

        self.assertEveryOperationUnsafe(forbidden_roots=(self.source,))

    def test_an_alias_below_a_symlinked_parent_is_refused_too(self):
        alias = os.path.join(self.root, "alias")
        os.symlink(self.source, alias)
        self.state_at(os.path.join(alias, "deeper", "state"))

        self.assertEveryOperationUnsafe(forbidden_roots=(self.source,))

    def test_a_forbidden_root_given_as_a_symlink_is_resolved(self):
        alias = os.path.join(self.root, "source-alias")
        os.symlink(self.source, alias)
        self.state_at(os.path.join(self.source, ".state"))

        self.assertEveryOperationUnsafe(forbidden_roots=(alias,))

    def test_a_sibling_whose_name_merely_shares_the_prefix_is_allowed(self):
        self.state_at(os.path.join(self.root, "notes-state"))

        self.commit(GEN1, forbidden_roots=(self.source,))

        self.assertEqual(GEN1, read_file(os.path.join(self.processing, "state.json")))

    def test_an_unrelated_directory_is_allowed_and_every_root_is_checked(self):
        other = os.path.join(self.root, "other-root")
        os.makedirs(other)
        self.state_at(os.path.join(self.root, "state-elsewhere"))

        self.commit(GEN1, forbidden_roots=(other, self.source))

        self.assertEqual(GEN1, self.store(forbidden_roots=(other, self.source)).read_current())

    def test_the_second_of_several_roots_is_enforced(self):
        other = os.path.join(self.root, "other-root")
        os.makedirs(other)
        self.state_at(os.path.join(self.source, ".state"))

        self.assertEveryOperationUnsafe(forbidden_roots=(other, self.source))

    def test_without_forbidden_roots_nothing_is_refused_for_that_reason(self):
        self.state_at(os.path.join(self.source, ".state"))

        self.commit(GEN1)

        self.assertEqual(GEN1, self.store().read_current())

    def test_a_session_started_before_is_not_affected_but_new_ones_are_checked(self):
        self.state_at(os.path.join(self.root, "state-ok"))
        with self.store(forbidden_roots=(self.source,)).exclusive() as session:
            session.commit(GEN1, None)

        self.assertEqual(GEN1, self.store(forbidden_roots=(self.source,)).read_current())


if __name__ == "__main__":
    unittest.main()
