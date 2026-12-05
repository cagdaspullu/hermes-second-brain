"""OS-level read-only boundary.

HostReadOnlyMountTest is the only mount-level evidence in the suite and it needs a HOST OPERATOR: set
SECOND_BRAIN_TEST_RO_SOURCE to a directory on a real read-only mount that holds the synthetic golden notes
(docs/SECURITY_TESTING.md has the exact container command, with the fixtures bound read-only at
/ro-fixture). Without the variable the class is skipped with the reason below; with a directory that is
NOT on a read-only mount it fails before it attempts any change.

WeakChmodCopyTest is NOT mount-level evidence: it only shows what permission bits do on a writable
mount, and is skipped when the process is root.
"""

import errno
import json
import os
import shutil
import unittest

from fs_helpers import PERMISSION_BYPASS_REASON, open_ignores_permission_bits

from .cli_process import run_cli
from .os_denial_probe import attempt_changes, describe, regular_files_below, require_read_only_mount
from .tree_snapshot import exact_snapshot
from .world import GOLDEN_NOTES, SecurityWorld

RO_SOURCE_VARIABLE = "SECOND_BRAIN_TEST_RO_SOURCE"
SKIP_REASON = "host operator must provide a real read-only mount (see docs/SECURITY_TESTING.md)"
ROOT_SKIP_REASON = "euid is 0: root ignores permission bits, so chmod a-w proves nothing"
GOLDEN_QUERY = "persimmon"
GOLDEN_PATH = "english/gardening.md"
AGENT_MODE = '[security]\nmode = "agent"\n'
SOURCE_NOT_READ_ONLY_EXIT = 9
MODES = {"standalone": "", "agent": AGENT_MODE}


class CommandsLeaveSourceUnchanged(SecurityWorld):
    """Shared steps: run every command against a source and prove its bytes did not change."""

    def run_every_command_in_mode(self, source, mode):
        self.write_config(source=source, extra=MODES[mode])
        before = exact_snapshot(source)
        doctor = run_cli(self, "doctor")
        status = run_cli(self, "status")
        index = run_cli(self, "index")
        search = run_cli(self, "search", "--", GOLDEN_QUERY)
        self.assertEqual(exact_snapshot(source), before, f"source changed while running in {mode} mode")
        return doctor, status, index, search

    def assert_all_succeeded(self, outcomes, mode):
        for name, (exit_code, stdout, stderr) in zip(("doctor", "status", "index", "search"), outcomes):
            self.assertEqual(exit_code, 0, f"{mode} {name}: {stdout[:300]} {stderr[:300]}")


@unittest.skipUnless(os.environ.get(RO_SOURCE_VARIABLE), SKIP_REASON)
class HostReadOnlyMountTest(CommandsLeaveSourceUnchanged):
    @classmethod
    def setUpClass(cls):
        cls.ro_source = os.path.realpath(os.environ[RO_SOURCE_VARIABLE])
        require_read_only_mount(cls.ro_source)  # fails the class before any change is attempted

    def test_statvfs_reports_the_mount_as_read_only(self):
        self.assertTrue(os.statvfs(self.ro_source).f_flag & os.ST_RDONLY)

    def test_the_os_itself_denies_every_kind_of_change_with_erofs(self):
        victims = regular_files_below(self.ro_source)

        outcome = attempt_changes(self.ro_source, victims)

        self.assertEqual(outcome, {name: errno.EROFS for name in outcome}, describe(outcome))

    def test_nothing_changed_after_the_denied_changes(self):
        before = exact_snapshot(self.ro_source)

        attempt_changes(self.ro_source, regular_files_below(self.ro_source))

        self.assertEqual(exact_snapshot(self.ro_source), before)

    def test_the_commands_report_the_mount_as_read_only(self):
        self.write_config(source=self.ro_source)

        document = json.loads(run_cli(self, "doctor")[1])

        self.assertIs(document["config"]["source"]["source_mount_read_only"], True)

    def test_every_command_succeeds_and_leaves_the_bytes_unchanged_in_both_modes(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                outcomes = self.run_every_command_in_mode(self.ro_source, mode)
                self.assert_all_succeeded(outcomes, mode)
                results = json.loads(outcomes[3][1])["results"]
                self.assertEqual(results[0]["source_path"], GOLDEN_PATH)


class AgentModeFailsClosedOnAWritableSourceTest(SecurityWorld):
    """Runs in the sandbox: a writable tmp source is not a read-only mount, so agent mode must refuse."""

    def test_agent_mode_exits_nine_for_every_command_that_uses_the_config(self):
        shutil.copytree(GOLDEN_NOTES, self.source, dirs_exist_ok=True)
        self.write_config(extra=AGENT_MODE)

        for command, arguments in (("status", ()), ("index", ()), ("search", ("--", GOLDEN_QUERY))):
            with self.subTest(command=command):
                exit_code, stdout, _ = run_cli(self, command, *arguments)
                if exit_code == 0:
                    self.skipTest("the temp directory itself is on a read-only mount")
                self.assertEqual((exit_code, json.loads(stdout)["error"]["code"]), (SOURCE_NOT_READ_ONLY_EXIT, "SOURCE_NOT_READ_ONLY"))
        self.assertFalse(os.path.exists(self.state))


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, ROOT_SKIP_REASON)
class WeakChmodCopyTest(CommandsLeaveSourceUnchanged):
    """WEAK, in-sandbox, NOT mount-level evidence: permission bits on a writable mount (owner can chmod back)."""

    def setUp(self):
        super().setUp()
        if open_ignores_permission_bits():
            self.skipTest(PERMISSION_BYPASS_REASON)  # e.g. CAP_DAC_OVERRIDE without being root
        shutil.copytree(GOLDEN_NOTES, self.source, dirs_exist_ok=True)
        self.addCleanup(self.restore_write_permission)
        self.remove_write_permission()

    def every_path(self):
        for current, directories, files in os.walk(self.source, topdown=False):
            for name in files + directories:
                path = os.path.join(current, name)
                if not os.path.islink(path):
                    yield path
        yield self.source

    def remove_write_permission(self):
        for path in self.every_path():
            os.chmod(path, os.lstat(path).st_mode & ~0o222)

    def restore_write_permission(self):
        for path in self.every_path():
            os.chmod(path, os.lstat(path).st_mode | 0o200)

    def test_weak_permission_bits_deny_most_changes_with_eacces_but_not_chmod(self):
        outcome = attempt_changes(self.source, regular_files_below(self.source))

        denied = {name: code for name, code in outcome.items() if name not in ("chmod", "utime")}
        self.assertEqual(denied, {name: errno.EACCES for name in denied}, describe(outcome))
        self.assertIsNone(outcome["chmod"], "the owner can always chmod back: permission bits are not a boundary")

    def test_weak_commands_leave_the_bytes_unchanged_in_standalone_mode(self):
        outcomes = self.run_every_command_in_mode(self.source, "standalone")

        self.assert_all_succeeded(outcomes, "standalone")

    def test_weak_a_chmod_copy_is_not_a_read_only_mount_so_agent_mode_refuses_it(self):
        outcomes = self.run_every_command_in_mode(self.source, "agent")

        self.assertEqual([exit_code for exit_code, _, _ in outcomes[1:]], [SOURCE_NOT_READ_ONLY_EXIT] * 3)


if __name__ == "__main__":
    unittest.main()
