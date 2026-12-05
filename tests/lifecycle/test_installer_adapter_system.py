"""Lock, host facts, clock and random adapters."""

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest

from sb_installer.adapters.lock import FlockLock
from sb_installer.adapters.system import SystemClock, SystemHost, SystemRandom

from lifecycle.toolchain_support import require_toolchain


class FlockLockTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.path = os.path.join(holder.name, "lock")

    def test_acquire_creates_a_private_lock_file_with_diagnostic_content(self):
        handle = FlockLock().acquire(self.path, {"schema_version": 1, "pid": 7, "host": "h", "txn": "T"})
        self.addCleanup(handle.release)

        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        with open(self.path, encoding="utf-8") as stream:
            self.assertEqual(json.load(stream), {"schema_version": 1, "pid": 7, "host": "h", "txn": "T"})

    def test_a_second_acquire_while_held_is_refused_as_lock_busy(self):
        first = FlockLock().acquire(self.path, {"txn": "A"})
        self.addCleanup(first.release)

        refused = self.probe()

        self.assertEqual((refused.returncode, refused.stdout.strip()), (3, "lock_busy"))
        with open(self.path, encoding="utf-8") as stream:
            self.assertEqual(json.load(stream), {"txn": "A"})

    def test_release_frees_the_lock_and_keeps_the_same_file(self):
        first = FlockLock().acquire(self.path, {"txn": "A"})
        inode = os.stat(self.path).st_ino
        first.release()

        second = FlockLock().acquire(self.path, {"txn": "B"})
        self.addCleanup(second.release)

        self.assertEqual(os.stat(self.path).st_ino, inode)

    def test_garbage_content_is_ignored_and_overwritten(self):
        with open(self.path, "wb") as stream:
            stream.write(b"\xff\x00 garbage that is much longer than the diagnostic document " * 5)
        os.chmod(self.path, 0o600)

        handle = FlockLock().acquire(self.path, {"txn": "A"})
        self.addCleanup(handle.release)

        with open(self.path, encoding="utf-8") as stream:
            self.assertEqual(json.load(stream), {"txn": "A"})

    def test_another_process_is_refused_at_once_while_the_lock_is_held_and_gets_it_after_release(self):
        held = FlockLock().acquire(self.path, {"txn": "A"})
        self.addCleanup(held.release)

        busy = self.probe()
        held.release()
        free = self.probe()

        self.assertEqual((busy.returncode, busy.stdout.strip()), (3, "lock_busy"))
        self.assertEqual((free.returncode, free.stdout.strip()), (0, "acquired"))

    def probe(self):
        """A bounded child: a lock call that blocks instead of failing shows up as a test failure, never as a hang."""
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "installer_lock_probe.py")
        try:
            return subprocess.run([sys.executable, "-B", "-I", script, self.path], capture_output=True, text=True, timeout=30, check=False)
        except subprocess.TimeoutExpired:
            self.fail("the lock probe blocked instead of being refused: LOCK_NB is missing")

    def test_release_twice_is_harmless(self):
        handle = FlockLock().acquire(self.path, {"txn": "A"})

        handle.release()
        handle.release()


class SystemAdapterTest(unittest.TestCase):
    def test_host_facts_describe_this_interpreter(self):
        facts = SystemHost().facts()

        self.assertEqual(facts.os_name, os.name)
        self.assertEqual(facts.python_version, tuple(sys.version_info[:3]))
        self.assertEqual(facts.interpreter, sys.executable)

    def test_host_facts_report_the_pip_version_of_this_interpreter(self):
        require_toolchain(setuptools=False)

        self.assertTrue(SystemHost().facts().pip_version)

    def test_identity_is_pid_and_host_name(self):
        pid, host = SystemHost().identity()

        self.assertEqual(pid, os.getpid())
        self.assertTrue(host)

    def test_clock_stamp_is_utc_compact_and_random_is_hex(self):
        self.assertRegex(SystemClock().utc_stamp(), r"^\d{8}T\d{6}Z$")
        value = SystemRandom().hex(4)
        self.assertRegex(value, r"^[0-9a-f]{8}$")
        self.assertNotEqual(value, SystemRandom().hex(4))


if __name__ == "__main__":
    unittest.main()


class PipProbeTest(unittest.TestCase):
    """The pip preflight reads importlib.metadata in-process; no subprocess."""

    def test_pip_version_comes_from_importlib_metadata(self):
        from unittest import mock
        with mock.patch("importlib.metadata.version", return_value="23.2.1") as version:
            facts = SystemHost().facts()

        version.assert_called_once_with("pip")
        self.assertEqual(facts.pip_version, "23.2.1")

    def test_a_missing_pip_distribution_is_reported_as_none(self):
        import importlib.metadata
        from unittest import mock
        with mock.patch("importlib.metadata.version", side_effect=importlib.metadata.PackageNotFoundError("pip")):
            facts = SystemHost().facts()

        self.assertIsNone(facts.pip_version)
