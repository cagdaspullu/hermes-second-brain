"""Status is read-only and reports drift (A8 in unit form)."""

import os
import unittest

from sb_installer.domain.manifest import manifest_from_bytes

from lifecycle.installer_fakes import FakeHost, Harness, STRICT, Workspace


class StatusTest(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def install(self, version="0.1.0"):
        wheel, sha = self.ws.wheel(version)
        report = self.harness.install(self.ws.install_request(wheel, sha))
        self.assertEqual(report.result, "installed")
        with open(os.path.join(self.ws.root, "manifest.json"), "rb") as stream:
            self.venv = os.path.join(self.ws.root, "versions", manifest_from_bytes(stream.read()).version_id, "venv")

    def status_without_writing(self):
        before = self.ws.snapshot()
        mutations = len(self.harness.fs.mutations())
        runner_calls = len(self.harness.runner.calls)

        report = self.harness.status()

        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual((len(self.harness.fs.mutations()), len(self.harness.runner.calls)), (mutations, runner_calls))
        return report

    def test_a_clean_installation_reports_unchanged_exit_0_and_the_entry_path(self):
        self.install()

        report = self.status_without_writing()

        self.assertEqual((report.command, report.result, report.exit_code), ("status", "unchanged", 0))
        self.assertEqual(report.entry_path, os.path.join(self.ws.bin_dir, "second-brain"))

    def test_no_installation_is_clean_with_a_warning(self):
        report = self.status_without_writing()

        self.assertEqual((report.result, report.exit_code, [w.code for w in report.warnings]), ("unchanged", 0, ["not_installed"]))

    def test_each_kind_of_drift_is_listed_with_exit_6(self):
        self.install()
        modified = os.path.join(self.venv, "pyvenv.cfg")
        with open(modified, "a", encoding="utf-8") as stream:
            stream.write("changed\n")
        deleted = os.path.join(self.venv, "bin", "second-brain")
        os.unlink(deleted)
        stray = os.path.join(self.venv, "bin", "stray")
        with open(stray, "w", encoding="utf-8") as stream:
            stream.write("x")
        link = os.path.join(self.ws.bin_dir, "second-brain")
        os.unlink(link)
        os.symlink("/usr/bin/true", link)

        report = self.status_without_writing()

        self.assertEqual((report.result, report.exit_code), ("drift", 6))
        found = {(a.op, a.path) for a in report.actions}
        self.assertEqual(found, {("drift_modified", modified), ("drift_missing", deleted), ("drift_unmanaged", stray), ("drift_retargeted", link)})

    def test_a_journal_is_reported_as_an_inconsistent_state_with_exit_5(self):
        self.install()
        with open(os.path.join(self.ws.root, "journal.json"), "w", encoding="utf-8") as stream:
            stream.write("{}")

        report = self.status_without_writing()

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 5, "journal_present"))

    def test_status_does_not_need_pip_but_still_refuses_an_unsupported_python(self):
        relaxed = Harness(self.ws, host=FakeHost(pip_version=None)).status()
        strict = Harness(self.ws, policy=STRICT, host=FakeHost(python_version=(3, 11, 18))).status()

        self.assertEqual(relaxed.exit_code, 0)
        self.assertEqual((strict.error.code, strict.exit_code), ("unsupported_python", 3))


if __name__ == "__main__":
    unittest.main()
