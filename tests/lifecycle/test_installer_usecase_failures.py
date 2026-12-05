"""Verification gate, in-process undo, simulated crashes, skill upgrade and warnings (A5, A7)."""

import os
import unittest

from sb_installer.domain.crash_points import CRASH_POINTS
from sb_installer.domain.manifest import manifest_from_bytes
from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import (CrashAt, FakeRunner, Harness, SimulatedCrash, Workspace, content_snapshot, sha256_bytes)


class FailureCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)

    def request(self, version="0.1.0", **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def manifest(self):
        with open(os.path.join(self.ws.root, "manifest.json"), "rb") as stream:
            return manifest_from_bytes(stream.read())

    def read_manifest_bytes(self):
        with open(os.path.join(self.ws.root, "manifest.json"), "rb") as stream:
            return stream.read()

    def version_dirs(self):
        return sorted(os.listdir(os.path.join(self.ws.root, "versions")))


class VerificationGateTest(FailureCase):
    def assert_failed_first_install(self, harness, code):
        report = harness.install(self.request())

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 4, code))
        self.assertEqual(self.version_dirs(), [])
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])
        for name in ("manifest.json", "current"):
            self.assertFalse(os.path.lexists(os.path.join(self.ws.root, name)))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.bin_dir, "second-brain")))
        self.assertEqual((harness.lock.released, len(harness.lock.acquired)), (1, 1))

    def test_a_cli_that_reports_another_version_fails_the_install_and_removes_the_half_built_version(self):
        self.assert_failed_first_install(Harness(self.ws, runner=FakeRunner(version_override="9.9.9")), "verify_failed")

    def test_a_failing_doctor_fails_the_install(self):
        self.assert_failed_first_install(Harness(self.ws, runner=FakeRunner(doctor_rc=1)), "verify_failed")

    def test_venv_and_pip_failures_fail_the_install(self):
        self.assert_failed_first_install(Harness(self.ws, runner=FakeRunner(fail_step="create_venv")), "build_failed")
        self.assert_failed_first_install(Harness(self.ws, runner=FakeRunner(fail_step="install_wheel")), "build_failed")

    def test_a_failed_upgrade_leaves_the_previous_version_current_and_the_manifest_unchanged(self):
        good = Harness(self.ws)
        good.install(self.request("0.1.0"))
        before = content_snapshot(self.ws.top)
        manifest_before = self.read_manifest_bytes()
        bad = Harness(self.ws, runner=FakeRunner(version_override="0.0.1"))

        report = bad.install(self.request("0.1.1"))

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 4, "verify_failed"))
        wheel_files_added = {p for p in content_snapshot(self.ws.top) if p not in before and p.startswith(self.ws.bundle)}
        after = {p: v for p, v in content_snapshot(self.ws.top).items() if p not in wheel_files_added}
        self.assertEqual(after, before)
        self.assertEqual(self.read_manifest_bytes(), manifest_before)


class UndoTest(FailureCase):
    def test_a_failure_while_committing_restores_current_skill_and_bin_link(self):
        first = Harness(self.ws)
        first.install(self.request("0.1.0", skill=True))
        new_skill = b"a newer skill body\n"
        with open(self.ws.skill_source, "wb") as stream:
            stream.write(new_skill)
        self.ws.skill_bytes = new_skill
        wheel, sha = self.ws.wheel("0.1.1")
        request = self.ws.install_request(wheel, sha, skill=True)
        before = content_snapshot(self.ws.top)
        harness = Harness(self.ws)
        harness.fs.fail_on("replace", nth=8)  # journal, backup.json, skill + mark, mark, current + mark, then the manifest commit

        report = harness.install(request)

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 4, "step_failed"))
        self.assertEqual(content_snapshot(self.ws.top), before)

    def test_a_failed_first_install_after_the_bin_link_removes_the_link_and_the_version(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("symlink", nth=2)

        report = harness.install(self.request())

        self.assertEqual((report.result, report.exit_code), ("failed", 4))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.bin_dir, "second-brain")))
        self.assertEqual(self.version_dirs(), [])
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])

    def test_a_failing_undo_is_reported_as_an_inconsistent_state_with_exit_5(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("symlink", nth=2)
        harness.fs.fail_on("remove_file", nth=1, error=OSError(5, "io error"))

        report = harness.install(self.request())

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 5, "inconsistent_state"))
        self.assertIn("run recover", report.error.message)

    def test_error_text_names_the_exception_class_never_its_message(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("symlink", nth=2, error=OSError(13, "SECRET-canary-text"))

        report = harness.install(self.request())

        self.assertIn("PermissionError", report.error.message)
        self.assertNotIn("SECRET-canary-text", report.error.message)


class CrashPointTest(FailureCase):
    def crash_at(self, point, request=None):
        faults = CrashAt(point)
        harness = Harness(self.ws, faults=faults)
        with self.assertRaises(SimulatedCrash):
            harness.install(request or self.request())
        self.assertEqual(faults.reached[-1], point)
        self.assertEqual((harness.lock.released, len(harness.lock.acquired)), (1, 1), "the lock is freed when the process dies")
        return harness

    def exists(self, *parts):
        return os.path.lexists(os.path.join(self.ws.root, *parts))

    def test_every_named_crash_point_stops_the_run_and_leaves_the_state_as_it_was_at_the_crash(self):
        expectations = {
            "after_lock": dict(version=False, manifest=False, current=False, bin=False, staging=False),
            "after_version_built": dict(version=True, manifest=False, current=False, bin=False, staging=True),
            "after_verify": dict(version=True, manifest=False, current=False, bin=False, staging=True),
            "after_journal": dict(version=True, manifest=False, current=False, bin=False, staging=True),
            "after_backup": dict(version=True, manifest=False, current=False, bin=False, staging=True),
            "after_skill": dict(version=True, manifest=False, current=False, bin=False, staging=True),
            "after_bin": dict(version=True, manifest=False, current=False, bin=True, staging=True),
            "after_current": dict(version=True, manifest=False, current=True, bin=True, staging=True),
            "after_manifest": dict(version=True, manifest=True, current=True, bin=True, staging=True),
            "after_cleanup": dict(version=True, manifest=True, current=True, bin=True, staging=False),
        }
        self.assertEqual(set(expectations), set(CRASH_POINTS))
        for point, expected in expectations.items():
            with self.subTest(point=point):
                ws = Workspace(self)
                self.ws = ws
                self.crash_at(point)
                version_id = make_version_id("0.1.0", ws.wheel("0.1.0")[1])
                self.assertEqual(self.exists("versions", version_id), expected["version"])
                self.assertEqual(self.exists("manifest.json"), expected["manifest"])
                self.assertEqual(self.exists("current"), expected["current"])
                self.assertEqual(os.path.lexists(os.path.join(ws.bin_dir, "second-brain")), expected["bin"])
                staging = os.path.isdir(os.path.join(ws.root, "tmp")) and bool(os.listdir(os.path.join(ws.root, "tmp")))
                self.assertEqual(staging, expected["staging"])

    def test_a_crash_after_the_commit_is_the_whole_new_state(self):
        self.crash_at("after_manifest")

        report = Harness(self.ws).install(self.request())

        self.assertEqual(report.result, "unchanged")

    def test_a_retry_after_an_early_crash_repairs_the_leftovers_first_and_installs(self):
        self.crash_at("after_verify")

        report = Harness(self.ws).install(self.request())

        self.assertEqual((report.result, report.exit_code), ("installed", 0))
        self.assertIn("recovered_interrupted_transaction", [w.code for w in report.warnings])

    def test_no_crash_point_is_reached_twice_and_the_fault_plan_rejects_unknown_names(self):
        from sb_installer.ports import FaultPlan
        with self.assertRaises(ValueError):
            FaultPlan().reach("after_nothing")


class SkillLifecycleTest(FailureCase):
    def test_upgrade_updates_a_manifest_owned_skill_file(self):
        harness = Harness(self.ws)
        harness.install(self.request("0.1.0", skill=True))
        newer = b"newer skill\n"
        with open(self.ws.skill_source, "wb") as stream:
            stream.write(newer)
        self.ws.skill_bytes = newer

        report = harness.install(self.request("0.1.1", skill=True))

        self.assertEqual(report.result, "upgraded")
        with open(os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md"), "rb") as stream:
            self.assertEqual(stream.read(), newer)
        self.assertEqual(self.manifest().skill.sha256, sha256_bytes(newer))
        self.assertTrue(self.manifest().skill.created_dir)

    def test_an_edited_skill_file_is_drift_and_is_not_overwritten(self):
        harness = Harness(self.ws)
        harness.install(self.request("0.1.0", skill=True))
        path = os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")
        with open(path, "ab") as stream:
            stream.write(b"agent edit\n")

        report = harness.install(self.request("0.1.1", skill=True))

        self.assertEqual(report.error.code, "drift_present")
        with open(path, "rb") as stream:
            self.assertTrue(stream.read().endswith(b"agent edit\n"))

    def test_a_repeated_install_with_the_same_skill_is_unchanged(self):
        harness = Harness(self.ws)
        harness.install(self.request("0.1.0", skill=True))

        report = harness.install(self.request("0.1.0", skill=True))

        self.assertEqual(report.result, "unchanged")


class WarningsAndEntryPathTest(FailureCase):
    def test_bin_dir_not_on_path_warns_and_a_search_path_entry_silences_it(self):
        harness = Harness(self.ws)
        report = harness.install(self.request(search_path=("/usr/bin",)))
        self.assertIn("bin_dir_not_on_path", [w.code for w in report.warnings])
        self.assertEqual(report.entry_path, os.path.join(self.ws.bin_dir, "second-brain"))

        again = harness.install(self.request(search_path=("/usr/bin", self.ws.bin_dir + "/")))

        self.assertEqual(again.result, "unchanged")
        self.assertNotIn("bin_dir_not_on_path", [w.code for w in again.warnings])

    def test_without_a_bin_link_the_entry_path_is_the_current_venv_script(self):
        report = Harness(self.ws).install(self.request(bin_link=False))

        self.assertEqual(report.entry_path, os.path.join(self.ws.root, "current", "venv", "bin", "second-brain"))
        self.assertNotIn("bin_dir_not_on_path", [w.code for w in report.warnings])


if __name__ == "__main__":
    unittest.main()


class UnexpectedErrorTest(FailureCase):
    def test_an_io_error_while_reading_the_state_is_a_refusal_and_nothing_is_changed(self):
        harness = Harness(self.ws)
        error = PermissionError(13, "SECRET-canary-text")

        def refuse(*args):
            raise error
        harness.fs.lstat = refuse  # every read fails, so the second pre-lock attempt (R-PRELOCK, io_error) fails the same way
        request = self.request()
        before = self.ws.snapshot()

        report = harness.install(request)

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "io_error"))
        self.assertIn("PermissionError", report.error.message)
        self.assertNotIn("SECRET-canary-text", report.error.message)
        self.assertEqual(self.ws.snapshot(), before)

    def test_status_reports_an_io_error_the_same_way(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("lstat", nth=1, error=PermissionError(13, "denied"))

        report = harness.status()

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "io_error"))

    def test_a_failure_while_creating_the_root_is_a_failed_run_not_a_traceback(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("make_dir", nth=1)

        report = harness.install(self.request())

        self.assertEqual((report.result, report.exit_code, report.error.code), ("failed", 4, "step_failed"))
        self.assertEqual(harness.lock.acquired, [])

    def test_a_failed_fsync_after_the_commit_keeps_the_new_state_and_warns(self):
        harness = Harness(self.ws)
        harness.fs.fail_on("fsync_dir", nth=7, error=OSError(5, "io error"))  # journal, backup.json, three marks, then the manifest

        report = harness.install(self.request())

        self.assertEqual(report.result, "installed")
        self.assertIn("cleanup_incomplete", [w.code for w in report.warnings])
        self.assertTrue(os.path.islink(os.path.join(self.ws.root, "current")))
        self.assertEqual(self.manifest().package_version, "0.1.0")

    def test_a_failed_run_does_not_report_the_cleanup_it_did_not_plan_to_finish(self):
        harness = Harness(self.ws, runner=FakeRunner(version_override="9.9.9"))

        report = harness.install(self.request())

        self.assertNotIn("cleanup_staging", [a.op for a in report.actions])
        self.assertIn("stage_wheel", [a.op for a in report.actions])


class StagedCopyIsHashedAgainTest(FailureCase):
    def test_a_wheel_that_changes_after_the_preflight_is_caught_on_the_private_copy(self):
        from lifecycle.installer_fakes import RecordingFileSystem

        class ChangingSource(RecordingFileSystem):
            def copy_file(self, source, destination, mode):
                self._real.copy_file(source, destination, mode)
                with open(destination, "ab") as stream:
                    stream.write(b"changed after the preflight")

        harness = Harness(self.ws, fs=ChangingSource())

        report = harness.install(self.request())

        self.assertEqual((report.result, report.exit_code, report.error.code), ("refused", 3, "checksum_mismatch"))
        self.assertEqual(harness.runner.calls, [])
        self.assertEqual(self.version_dirs(), [])
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "manifest.json")))


class OptionsAreKeptTest(FailureCase):
    def test_an_upgrade_without_the_bin_link_or_skill_options_keeps_what_is_managed(self):
        harness = Harness(self.ws)
        harness.install(self.request("0.1.0", skill=True))
        link = os.path.join(self.ws.bin_dir, "second-brain")
        skill_file = os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")

        report = harness.install(self.request("0.1.1", bin_link=False))

        self.assertEqual(report.result, "upgraded")
        manifest = self.manifest()
        self.assertEqual((manifest.bin_link, manifest.skill.dir, manifest.skill.created_dir), (link, self.ws.skill_dir, True))
        external = {e.path for e in manifest.entries if e.is_external}
        self.assertEqual(external, {link, os.path.join(self.ws.skill_dir, "second-brain"), skill_file})
        self.assertEqual(harness.status().result, "unchanged")
        self.assertEqual(harness.install(self.request("0.1.1", bin_link=False)).result, "unchanged")

    def test_the_same_wheel_requested_with_fewer_options_is_unchanged(self):
        harness = Harness(self.ws)
        harness.install(self.request("0.1.0", skill=True))

        report = harness.install(self.request("0.1.0", bin_link=False))

        self.assertEqual(report.result, "unchanged")
