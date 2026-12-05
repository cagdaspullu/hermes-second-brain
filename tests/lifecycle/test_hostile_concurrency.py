"""S4: concurrency and locks. Evidence: CPython 3.11.18 sandbox only (Linux flock; NFS and macOS locking are NOT RUN).

A CHILD process holds the real flock mid-transaction (it pauses at a named crash point). Every wait in this file is bounded: the
child ends itself after its own deadline, every join has a timeout and the cleanup kills the child.
"""

import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from sb_installer.adapters.lock import FlockLock
from sb_installer.cli import main

from lifecycle.hostile_support import install_versions, read, snapshot_without_lock, write
import dataclasses

from lifecycle.installer_fakes import Harness, Workspace, composition_for, run_bounded, sha256_bytes
from lifecycle.toolchain_support import require_toolchain

TESTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALLER_DIR = os.path.join(os.path.dirname(TESTS_DIR), "installer")
READY_SECONDS = 30
EXIT_SECONDS = 30


class ChildCase(unittest.TestCase):
    def setUp(self):
        require_toolchain(setuptools=False)  # the child runs the real installer, which refuses an interpreter without pip
        self.ws = Workspace(self)
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.children = []
        self.addCleanup(self.kill_children)

    def kill_children(self):
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=EXIT_SECONDS)
            for pipe in (child.stdout, child.stderr):
                if pipe is not None:
                    pipe.close()

    def child_env(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.ws.home, "PYTHONDONTWRITEBYTECODE": "1",
               "PYTHONPATH": os.pathsep.join((TESTS_DIR, INSTALLER_DIR))}
        return env

    def spawn(self, installer_argv, pause_at=None, tag="child"):
        """Start the pause runner; returns (process, ready path, release path)."""
        ready = os.path.join(self.scratch.name, f"{tag}.ready")
        release = os.path.join(self.scratch.name, f"{tag}.release")
        argv = [sys.executable, "-B", "-W", "error", "-m", "lifecycle.hostile_pause_runner"]
        if pause_at is not None:
            argv += ["--pause-at", pause_at, "--ready", ready, "--release", release, "--wait", str(EXIT_SECONDS)]
        child = subprocess.Popen(argv + list(installer_argv), env=self.child_env(), cwd=self.ws.top, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.children.append(child)
        return child, ready, release

    def wait_ready(self, child, ready):
        deadline = time.monotonic() + READY_SECONDS
        while not os.path.exists(ready):
            if child.poll() is not None:
                self.fail(f"the child ended before it reached the pause point: {child.communicate(timeout=EXIT_SECONDS)}")
            if time.monotonic() > deadline:
                self.fail("the child did not reach its pause point in time")
            time.sleep(0.02)

    def finish(self, child, release):
        write(release, b"go")
        out, err = child.communicate(timeout=EXIT_SECONDS)
        return child.returncode, out.decode(), err.decode()

    def install_argv(self, version="0.2.0", extra=()):
        wheel, sha = self.ws.wheel(version)
        return ["install", "--wheel", wheel, "--sha256", sha, "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json", *extra]

    def cli(self, harness, *argv):
        out, err = io.StringIO(), io.StringIO()
        composition = dataclasses.replace(composition_for(harness), lock=FlockLock())  # the real lock: it can probe
        code = main(list(argv), composition=composition, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()


class SecondCommandWhileTheLockIsHeldTest(ChildCase):
    def commands(self, harness):
        wheel, sha = self.ws.wheel("0.3.0")
        return {
            "install": lambda: harness.install(self.ws.install_request(wheel, sha)),
            "rollback": harness.rollback,
            "uninstall": harness.uninstall,
            "recover": harness.recover,
        }

    def test_every_mutating_command_is_refused_as_lock_busy_with_zero_changes_at_every_pause_point(self):
        for point in ("after_lock", "after_journal", "after_backup", "after_current"):
            with self.subTest(point=point):
                self.setUp()
                install_versions(self, self.ws, versions=("0.1.0", "0.1.1"))
                child, ready, release = self.spawn(self.install_argv("0.2.0"), pause_at=point)
                self.wait_ready(child, ready)
                harness = Harness(self.ws)
                commands = self.commands(harness)  # creates its wheel before the snapshot
                before = self.ws.snapshot(self.ws.top)

                for name, call in commands.items():
                    report = run_bounded(self, call, timeout=EXIT_SECONDS, hung_message=f"{name} blocked on the lock instead of refusing")
                    if (name, point) == ("recover", "after_lock"):  # nothing exists yet that recover could repair: it needs, and takes, no lock
                        self.assertEqual((report.result, report.exit_code), ("unchanged", 0))
                        continue
                    self.assertEqual((report.exit_code, report.error.code), (3, "lock_busy"), (name, point, report.error))
                self.assertEqual(self.ws.snapshot(self.ws.top), before, "a refused command changes nothing, not even the lock's content")

                code, out, err = self.finish(child, release)
                self.assertEqual((code, err), (0, ""), (out, err))
                self.assertEqual(json.loads(out)["result"], "upgraded")
                self.assertEqual(Harness(self.ws).status().exit_code, 0)

    def test_status_stays_read_only_and_reports_the_transaction_in_progress(self):
        install_versions(self, self.ws, versions=("0.1.0", "0.1.1"))
        child, ready, release = self.spawn(self.install_argv("0.2.0"), pause_at="after_backup")
        self.wait_ready(child, ready)
        harness = Harness(self.ws)
        before = self.ws.snapshot(self.ws.top)

        code, out, err = self.cli(harness, "status", "--prefix", self.ws.root, "--json")

        document = json.loads(out)
        self.assertEqual((code, document["error"]["code"]), (5, "journal_present"), document)
        self.assertIn("in progress", document["error"]["message"])
        self.assertEqual(self.ws.snapshot(self.ws.top), before, "status wrote nothing")
        self.finish(child, release)

        after_code, after_out, _ = self.cli(Harness(self.ws), "status", "--prefix", self.ws.root, "--json")
        self.assertEqual((after_code, json.loads(after_out)["result"]), (0, "unchanged"))

    def test_a_killed_holder_frees_the_lock_at_once_and_the_next_command_repairs_the_interrupted_transaction(self):
        install_versions(self, self.ws, versions=("0.1.0",))
        child, ready, release = self.spawn(self.install_argv("0.2.0"), pause_at="after_current")
        self.wait_ready(child, ready)
        self.assertEqual(self.cli(Harness(self.ws), "install", *self.install_argv("0.3.0")[1:])[0], 3, "refused while the holder is alive")

        child.send_signal(signal.SIGKILL)
        child.wait(timeout=EXIT_SECONDS)

        self.assertTrue(os.path.exists(os.path.join(self.ws.root, "journal.json")), "the kill left a journal")
        code, out, _ = self.cli(Harness(self.ws), "status", "--prefix", self.ws.root, "--json")
        document = json.loads(out)
        self.assertEqual((code, document["error"]["code"]), (5, "journal_present"))
        self.assertNotIn("in progress", document["error"]["message"], "nobody holds the lock any more: the transaction is interrupted")
        handle = FlockLock().acquire(os.path.join(self.ws.root, "lock"), {"schema_version": 1, "pid": 1, "host": "probe", "txn": "probe"})
        handle.release()
        report = Harness(self.ws).install(self.ws.install_request(*self.ws.wheel("0.3.0")))
        self.assertEqual(report.result, "upgraded", report.error)
        self.assertEqual([w.code for w in report.warnings].count("recovered_interrupted_transaction"), 1)


class GarbageLockContentTest(unittest.TestCase):
    def test_lock_content_is_diagnostic_only_garbage_is_ignored_and_overwritten(self):
        ws = Workspace(self)
        for garbage in (b"", b"\x00" * 100, b"not json at all", b'{"pid": "evil", "host": 7}', b"x" * 100000, b'{"pid": 1, "host": "other", "txn": "T"}'):
            with self.subTest(content=garbage[:20]):
                install_versions(self, ws, versions=("0.1.0",))
                write(os.path.join(ws.root, "lock"), garbage)
                wheel, sha = ws.wheel("0.1.1")

                report = Harness(ws).install(ws.install_request(wheel, sha))

                self.assertEqual(report.result, "upgraded", report.error)
                document = json.loads(read(os.path.join(ws.root, "lock")))
                self.assertEqual(sorted(document), ["host", "pid", "schema_version", "txn"])
                self.assertEqual(document["host"], "testhost")
                Harness(ws).uninstall()
                ws = Workspace(self)

    def test_a_lock_file_that_is_a_symlink_or_a_directory_is_refused_without_following_it(self):
        ws = Workspace(self)
        os.makedirs(ws.root)
        decoy = os.path.join(ws.top, "decoy-file")
        write(decoy, b"canary")
        os.symlink(decoy, os.path.join(ws.root, "lock"))
        wheel, sha = ws.wheel("0.1.0")

        report = Harness(ws).install(ws.install_request(wheel, sha))

        self.assertEqual((report.exit_code, report.error.code), (3, "root_invalid"))
        self.assertEqual(read(decoy), b"canary")


class RacingInstallersTest(ChildCase):
    def test_four_installers_started_together_leave_one_valid_installation(self):
        argv = self.install_argv("0.1.0")
        children = [self.spawn(argv, tag=f"racer{n}")[0] for n in range(4)]

        results = []
        for child in children:
            out, err = child.communicate(timeout=EXIT_SECONDS * 2)
            results.append((child.returncode, out.decode(), err.decode()))

        codes = sorted(code for code, _, _ in results)
        self.assertEqual(set(codes) - {0, 3}, set(), results)
        self.assertGreaterEqual(codes.count(0), 1)
        self.assertEqual([json.loads(out)["result"] for code, out, _ in results if code == 0].count("installed"), 1)
        for code, out, err in results:
            self.assertEqual(err, "")
            if code == 3:
                self.assertIn(json.loads(out)["error"]["code"], ("lock_busy", "state_changed", "root_invalid", "root_not_dedicated"), out)
        self.assertEqual(Harness(self.ws).status().exit_code, 0)
        self.assertFalse(os.path.exists(os.path.join(self.ws.root, "journal.json")))
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])


if __name__ == "__main__":
    unittest.main()
