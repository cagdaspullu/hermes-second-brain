"""Every refusal changes nothing: checksums, environment policy, ownership/no-clobber, drift, orphans, lock (A4, A6, A9)."""

import os
import unittest

from sb_installer.adapters.lock import FlockLock
from sb_installer.domain.wheel import make_version_id

from lifecycle.installer_fakes import (Harness, FakeHost, RecordingPlan, STRICT, Workspace, run_bounded, sha256_bytes)
from sb_installer.ports import FaultPlan


class RefusalCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def prepared(self, version="0.1.0", **kwargs):
        wheel, sha = self.ws.wheel(version)
        return self.ws.install_request(wheel, sha, **kwargs)

    def install_ok(self, version="0.1.0", **kwargs):
        report = self.harness.install(self.prepared(version, **kwargs))
        self.assertIn(report.result, ("installed", "upgraded"), report.error)
        return report

    def assert_refused(self, request, code, exit_code=3, harness=None, hung_message="the install did not return in time"):
        harness = harness or self.harness
        before = self.ws.snapshot()
        runner_calls = len(harness.runner.calls)
        mutations = len(harness.fs.mutations())

        report = run_bounded(self, harness.install, request, hung_message=hung_message)

        self.assertEqual((report.error.code, report.exit_code), (code, exit_code), report.error.message)
        self.assertEqual(report.result, "refused" if exit_code in (2, 3) else "failed")
        self.assertEqual(self.ws.snapshot(), before, "a refusal must not change anything")
        self.assertEqual(len(harness.runner.calls), runner_calls)
        self.assertEqual(len(harness.fs.mutations()), mutations)
        return report


class ChecksumRefusalTest(RefusalCase):
    def test_wheel_sha256_mismatch(self):
        wheel, _ = self.ws.wheel()

        self.assert_refused(self.ws.install_request(wheel, "0" * 64), "checksum_mismatch")

    def test_missing_sha256_and_checksums(self):
        wheel, sha = self.ws.wheel()

        request = self.ws.install_request(wheel, sha, explicit_sha=False)

        self.assert_refused(request, "checksum_missing")

    def test_invalid_sha256_value(self):
        wheel, _ = self.ws.wheel()

        self.assert_refused(self.ws.install_request(wheel, "xyz"), "checksum_invalid")

    def test_checksums_file_without_the_wheel_name(self):
        wheel, sha = self.ws.wheel()
        sums = self.ws.path("bundle", "SHA256SUMS")
        with open(sums, "w", encoding="utf-8") as stream:
            stream.write(f"{sha}  other.whl\n")

        self.assert_refused(self.ws.install_request(wheel, sha, explicit_sha=False, checksums_path=sums), "checksum_entry_missing")

    def test_checksums_file_with_a_matching_line_is_accepted(self):
        wheel, sha = self.ws.wheel()
        sums = self.ws.path("bundle", "SHA256SUMS")
        with open(sums, "w", encoding="utf-8") as stream:
            stream.write(f"{sha}  {os.path.basename(wheel)}\n")

        report = self.harness.install(self.ws.install_request(wheel, sha, explicit_sha=False, checksums_path=sums))

        self.assertEqual(report.result, "installed")

    def test_malformed_and_unreadable_checksums_files(self):
        wheel, sha = self.ws.wheel()
        sums = self.ws.path("bundle", "SHA256SUMS")
        with open(sums, "w", encoding="utf-8") as stream:
            stream.write(f"{sha} {os.path.basename(wheel)}\n")

        self.assert_refused(self.ws.install_request(wheel, sha, explicit_sha=False, checksums_path=sums), "checksums_malformed")
        self.assert_refused(self.ws.install_request(wheel, sha, explicit_sha=False, checksums_path=self.ws.path("bundle", "none")),
                            "checksums_unreadable")

    def test_wheel_missing_or_wrongly_named(self):
        self.assert_refused(self.ws.install_request(self.ws.path("bundle", "hermes_second_brain-0.1.0-py3-none-any.whl"), "a" * 64),
                            "wheel_not_found")
        other = self.ws.path("bundle", "other-0.1.0-py3-none-any.whl")
        with open(other, "wb") as stream:
            stream.write(b"x")
        self.assert_refused(self.ws.install_request(other, sha256_bytes(b"x")), "wheel_name_invalid")

    def test_relative_wheel_path_is_refused(self):
        self.assert_refused(self.ws.install_request("hermes_second_brain-0.1.0-py3-none-any.whl", "a" * 64), "path_invalid")

    def test_skill_checksum_mismatch_missing_and_unreadable_source(self):
        self.assert_refused(self.prepared(skill=True, skill_sha="0" * 64), "skill_checksum_mismatch")
        self.assert_refused(self.prepared(skill=True, skill_sha=None), "skill_checksum_missing")
        os.rename(self.ws.skill_source, self.ws.skill_source + ".gone")
        self.assert_refused(self.prepared(skill=True), "skill_source_invalid")

    def test_skill_sha_from_the_checksums_file_line(self):
        wheel, sha = self.ws.wheel()
        sums = self.ws.path("bundle", "SHA256SUMS")
        with open(sums, "w", encoding="utf-8") as stream:
            stream.write(f"{sha}  {os.path.basename(wheel)}\n{sha256_bytes(self.ws.skill_bytes)}  SKILL.md\n")

        report = self.harness.install(self.ws.install_request(wheel, sha, skill=True, skill_sha=None, explicit_sha=False, checksums_path=sums))

        self.assertEqual(report.result, "installed")

    def test_bad_version_id(self):
        wheel, sha = self.ws.wheel("1.0+LOCAL")

        self.assert_refused(self.ws.install_request(wheel, sha), "bad_version_id")


class EnvironmentRefusalTest(RefusalCase):
    def refused_under(self, host, policy=None, code=None):
        harness = Harness(self.ws, **({} if policy is None else {"policy": policy}), host=host)
        return self.assert_refused(self.prepared(), code, harness=harness)

    def test_old_python_is_refused_under_the_strict_policy_with_an_explicit_message(self):
        report = self.refused_under(FakeHost(python_version=(3, 11, 18)), STRICT, "unsupported_python")

        self.assertIn("3.11.18", report.error.message)

    def test_non_posix_missing_pip_old_pip_and_no_interpreter(self):
        self.refused_under(FakeHost(os_name="nt"), None, "unsupported_platform")
        self.refused_under(FakeHost(pip_version=None), None, "pip_missing")
        self.refused_under(FakeHost(pip_version="22.0"), None, "pip_too_old")
        self.refused_under(FakeHost(interpreter=""), None, "no_interpreter")

    def test_the_relaxed_policy_accepts_the_sandbox_interpreter(self):
        report = Harness(self.ws, host=FakeHost(python_version=(3, 11, 18))).install(self.prepared())

        self.assertEqual(report.result, "installed")


class OwnershipRefusalTest(RefusalCase):
    def test_foreign_bin_file_is_never_replaced_and_no_bin_link_installs_around_it(self):
        foreign = os.path.join(self.ws.bin_dir, "second-brain")
        with open(foreign, "wb") as stream:
            stream.write(b"foreign program")
        os.chmod(foreign, 0o755)
        before = os.lstat(foreign)

        self.assert_refused(self.prepared(), "bin_target_foreign")
        report = self.harness.install(self.prepared(bin_link=False))

        self.assertEqual(report.result, "installed")
        after = os.lstat(foreign)
        self.assertEqual((after.st_mtime_ns, after.st_ino, after.st_mode), (before.st_mtime_ns, before.st_ino, before.st_mode))
        with open(foreign, "rb") as stream:
            self.assertEqual(stream.read(), b"foreign program")

    def test_foreign_bin_symlink_is_never_replaced(self):
        os.symlink("/usr/bin/true", os.path.join(self.ws.bin_dir, "second-brain"))

        self.assert_refused(self.prepared(), "bin_target_foreign")

    def test_missing_bin_dir(self):
        request = self.prepared()
        os.rmdir(self.ws.bin_dir)

        self.assert_refused(request, "bin_dir_invalid")

    def test_foreign_skill_file_is_refused(self):
        target = os.path.join(self.ws.skill_dir, "second-brain")
        os.mkdir(target)
        with open(os.path.join(target, "SKILL.md"), "wb") as stream:
            stream.write(b"someone else's skill")

        self.assert_refused(self.prepared(skill=True), "skill_target_foreign")

    def test_fresh_skill_dir_gets_the_skill_with_the_source_bytes(self):
        report = self.install_ok(skill=True)

        installed = os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")
        with open(installed, "rb") as stream:
            self.assertEqual(stream.read(), self.ws.skill_bytes)
        self.assertEqual(os.stat(installed).st_mode & 0o777, 0o644)
        self.assertEqual(sorted(os.listdir(os.path.join(self.ws.skill_dir, "second-brain"))), ["SKILL.md"])
        self.assertIn("skill_installed_not_proof_of_host_loading", [w.code for w in report.warnings])
        self.assertEqual(os.listdir(self.ws.skill_dir), ["second-brain"])

    def test_skill_dir_must_exist_be_plain_and_not_alias_root_config_or_state(self):
        for label, directory in (("missing", self.ws.path("nowhere")), ("config", self.ws.config_dir), ("state", self.ws.state_dir),
                                 ("root", self.ws.root), ("inside root", os.path.join(self.ws.root, "versions")), ("slash", "/")):
            with self.subTest(label):
                os.makedirs(directory, exist_ok=True) if label in ("root", "inside root") else None
                wheel, sha = self.ws.wheel()
                request = self.ws.install_request(wheel, sha, skill=True)
                request = request.__class__(**{**request.__dict__, "skill": request.skill.__class__(self.ws.skill_source, directory, request.skill.sha256)})
                self.assert_refused(request, "skill_dir_invalid")

    def test_skill_dir_symlink_is_refused(self):
        link = self.ws.path("skills-link")
        os.symlink(self.ws.skill_dir, link)
        wheel, sha = self.ws.wheel()
        request = self.ws.install_request(wheel, sha, skill=True)
        request = request.__class__(**{**request.__dict__, "skill": request.skill.__class__(self.ws.skill_source, link, request.skill.sha256)})

        self.assert_refused(request, "skill_dir_invalid")

    def test_user_owned_sentinels_are_never_opened(self):
        opened = []
        sentinels = set(self.ws.sentinels)
        import sys

        def hook(event, args):
            if event == "open" and isinstance(args[0], str) and args[0] in sentinels:
                opened.append(args[0])
        sys.addaudithook(hook)
        self.addCleanup(lambda: sentinels.clear())
        self.install_ok(skill=True)
        self.harness.install(self.prepared(skill=True))
        self.harness.install(self.prepared("0.1.1", skill=True))

        self.assertEqual(opened, [])


class StateRefusalTest(RefusalCase):
    def test_orphan_version_dir(self):
        wheel, sha = self.ws.wheel()
        os.makedirs(os.path.join(self.ws.root, "versions", make_version_id("0.1.0", sha)))

        self.assert_refused(self.ws.install_request(wheel, sha), "orphan_version_dir")

    def test_case_insensitive_collision_with_a_foreign_version_dir(self):
        self.install_ok("0.1.0")
        wheel, sha = self.ws.wheel("0.2.0")
        os.makedirs(os.path.join(self.ws.root, "versions", make_version_id("0.2.0", sha).upper()))

        self.assert_refused(self.ws.install_request(wheel, sha), "bad_version_id")

    def test_an_upper_case_version_dir_in_a_root_without_a_manifest_is_not_installer_made(self):
        wheel, sha = self.ws.wheel()
        os.makedirs(os.path.join(self.ws.root, "versions", make_version_id("0.1.0", sha).upper()))

        self.assert_refused(self.ws.install_request(wheel, sha), "root_not_dedicated")

    def test_root_that_is_a_symlink_or_holds_an_unowned_current_link(self):
        real = self.ws.path("elsewhere")
        os.mkdir(real)
        os.makedirs(os.path.dirname(self.ws.root), exist_ok=True)
        os.symlink(real, self.ws.root)
        self.assert_refused(self.prepared(), "root_invalid")
        os.unlink(self.ws.root)
        os.makedirs(self.ws.root)
        os.symlink("versions/x", os.path.join(self.ws.root, "current"))
        self.assert_refused(self.prepared(), "root_invalid")

    def test_a_journal_that_is_not_valid_is_refused_with_exit_5_and_nothing_is_deleted_or_written(self):
        os.makedirs(self.ws.root)
        with open(os.path.join(self.ws.root, "journal.json"), "w", encoding="utf-8") as stream:
            stream.write("{}")

        self.assert_refused(self.prepared(), "journal_invalid", exit_code=5)

    def test_a_dry_run_never_repairs_and_reports_the_journal_as_present_with_exit_5(self):
        os.makedirs(self.ws.root)
        with open(os.path.join(self.ws.root, "journal.json"), "w", encoding="utf-8") as stream:
            stream.write("{}")

        self.assert_refused(self.prepared(dry_run=True), "journal_present", exit_code=5)

    def test_garbage_manifest_is_refused(self):
        os.makedirs(self.ws.root)
        with open(os.path.join(self.ws.root, "manifest.json"), "w", encoding="utf-8") as stream:
            stream.write("not json")

        self.assert_refused(self.prepared(), "manifest_invalid")

    def test_a_held_lock_is_refused_as_lock_busy_and_changes_nothing_else(self):
        os.makedirs(self.ws.root)
        holder = FlockLock().acquire(os.path.join(self.ws.root, "lock"), {"txn": "other"})
        self.addCleanup(holder.release)

        self.assert_refused(self.prepared(), "lock_busy", hung_message="a held lock must be refused, not waited for")

    def test_options_changed_when_the_same_wheel_is_installed_without_the_requested_option(self):
        self.install_ok(bin_link=False)
        self.assert_refused(self.prepared(bin_link=True), "options_changed")
        self.assert_refused(self.prepared(bin_link=False, skill=True), "options_changed")

    def test_the_retained_previous_version_cannot_be_reinstalled_through_install(self):
        self.install_ok("0.1.0")
        self.install_ok("0.1.1")

        self.assert_refused(self.prepared("0.1.0"), "version_already_retained")

    def test_state_that_changes_between_preflight_and_lock_is_refused(self):
        class CreateSkillDir(FaultPlan):
            def __init__(self, path):
                self.path = path

            def reach(self, point):
                if point == "after_lock":
                    os.mkdir(self.path)

        harness = Harness(self.ws, faults=CreateSkillDir(os.path.join(self.ws.skill_dir, "second-brain")))
        wheel, sha = self.ws.wheel()
        request = self.ws.install_request(wheel, sha, skill=True)
        os.makedirs(self.ws.root)

        report = harness.install(request)

        self.assertEqual((report.error.code, report.exit_code), ("state_changed", 3))
        self.assertIsNone(self.ws.snapshot().get(os.path.join(self.ws.root, "manifest.json")))


class DriftRefusalTest(RefusalCase):
    def setUp(self):
        super().setUp()
        self.install_ok("0.1.0")
        manifest_path = os.path.join(self.ws.root, "manifest.json")
        from sb_installer.domain.manifest import manifest_from_bytes
        with open(manifest_path, "rb") as stream:
            self.manifest = manifest_from_bytes(stream.read())
        self.venv = os.path.join(self.ws.root, "versions", self.manifest.version_id, "venv")

    def assert_drift_blocks_any_install(self):
        self.assert_refused(self.prepared("0.1.0"), "drift_present")
        self.assert_refused(self.prepared("0.1.1"), "drift_present")

    def test_modified_managed_file(self):
        with open(os.path.join(self.venv, "pyvenv.cfg"), "a", encoding="utf-8") as stream:
            stream.write("tampered\n")

        self.assert_drift_blocks_any_install()

    def test_deleted_managed_file(self):
        os.unlink(os.path.join(self.venv, "pyvenv.cfg"))

        self.assert_drift_blocks_any_install()

    def test_unmanaged_file_in_a_managed_dir(self):
        with open(os.path.join(self.venv, "bin", "stray"), "w", encoding="utf-8") as stream:
            stream.write("x")

        self.assert_drift_blocks_any_install()

    def test_retargeted_bin_link(self):
        link = os.path.join(self.ws.bin_dir, "second-brain")
        os.unlink(link)
        os.symlink("/usr/bin/true", link)

        self.assert_drift_blocks_any_install()

    def test_base_interpreter_missing(self):
        python = os.path.join(self.venv, "bin", "python")
        os.unlink(python)
        os.symlink("/nonexistent/python3", python)
        report = self.harness.install(self.prepared("0.1.0"))

        self.assertEqual(report.error.code, "drift_present")

    def test_pycache_is_derived_and_not_drift(self):
        cache = os.path.join(self.venv, "lib", "site-packages", "__pycache__")
        os.makedirs(cache, exist_ok=True)
        with open(os.path.join(cache, "new.pyc"), "wb") as stream:
            stream.write(b"derived")

        report = self.harness.install(self.prepared("0.1.0"))

        self.assertEqual(report.result, "unchanged")


if __name__ == "__main__":
    unittest.main()


class RootEntriesRefusalTest(RefusalCase):
    def test_versions_tmp_or_lock_that_is_not_a_plain_entry_is_refused_before_anything_changes(self):
        for name in ("versions", "tmp", "lock"):
            with self.subTest(name=name):
                self.setUp()
                elsewhere = self.ws.path("elsewhere")
                os.mkdir(elsewhere)
                os.makedirs(self.ws.root)
                os.symlink(elsewhere, os.path.join(self.ws.root, name))
                self.assert_refused(self.prepared(), "root_invalid")
