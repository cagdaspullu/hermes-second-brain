"""S3: skill-dir and skill-source hostility. Evidence: CPython 3.11.18 sandbox only.

The installer may write only `<skill dir>/second-brain/SKILL.md` (and its temp name inside that directory). It never opens or lists
anything else in the skill dir; a skill dir shaped like a Hermes home keeps its canary files byte, mode and mtime identical.
"""

import dataclasses
import os
import stat
import tempfile
import unittest

from lifecycle.hostile_support import (AuditRecorder, Decoy, install_versions, read, skill_dir_violations, snapshot_without_lock, write)
from lifecycle.installer_fakes import Harness, RecordingFileSystem, Workspace, sha256_bytes
from lifecycle.recovery_support import sentinel_view
from lifecycle.installer_fakes import CrashAt, SimulatedCrash
from sb_installer.usecases.requests import SkillRequest


class SkillCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)
        self.wheel, self.sha = self.ws.wheel("0.1.0")

    def request(self, skill_dir=None, source=None, sha=None):
        base = self.ws.install_request(self.wheel, self.sha, skill=True)
        skill = SkillRequest(self.ws.skill_source if source is None else source, self.ws.skill_dir if skill_dir is None else skill_dir,
                             sha256_bytes(self.ws.skill_bytes) if sha is None else sha)
        return dataclasses.replace(base, skill=skill)

    def assert_refused(self, request, codes):
        before = self.ws.snapshot(self.ws.top)
        calls = len(self.harness.runner.calls)
        mutations = len(self.harness.fs.mutations())

        report = self.harness.install(request)

        self.assertEqual((report.result, report.exit_code), ("refused", 3), report.error)
        self.assertIn(report.error.code, codes, report.error.message)
        self.assertEqual(self.ws.snapshot(self.ws.top), before, "a refusal writes nothing, not even a lock")
        self.assertEqual((len(self.harness.runner.calls), len(self.harness.fs.mutations())), (calls, mutations))
        return report


class SkillDirIsHostileTest(SkillCase):
    def hostile_dirs(self, ws):
        """label -> skill dir (some of them are created first)."""
        regular_file = ws.path("a-file")
        write(regular_file, b"x")
        link = ws.path("link-to-skills")
        os.symlink(ws.skill_dir, link)
        config_link = ws.path("link-to-config")
        os.symlink(ws.config_dir, config_link)
        os.makedirs(ws.root)
        return {
            "relative": "skills", "relative_with_dotdot": "../skills", "dotdot_segment": os.path.join(ws.skill_dir, "..", "skills"),
            "trailing_dotdot": ws.skill_dir + "/..", "empty": "", "does_not_exist": ws.path("no", "such", "dir"), "regular_file": regular_file,
            "symlink_to_a_dir": link, "symlink_to_the_config_dir": config_link, "filesystem_root": "/", "the_install_root": ws.root,
            "the_config_dir": ws.config_dir, "the_state_dir": ws.state_dir,
            "parent_of_the_config_dir_so_its_child_is_the_config_dir": os.path.dirname(ws.config_dir),
            "parent_of_the_state_dir_so_its_child_is_the_state_dir": os.path.dirname(ws.state_dir),
            "parent_of_the_install_root_so_its_child_is_the_root": os.path.dirname(ws.root),
        }

    def test_a_skill_dir_that_is_not_a_plain_existing_directory_apart_from_user_data_is_refused_with_zero_writes(self):
        labels = list(self.hostile_dirs(Workspace(self)))
        self.assertGreaterEqual(len(labels), 16)
        for label in labels:
            with self.subTest(skill_dir=label):
                self.setUp()
                self.assert_refused(self.request(skill_dir=self.hostile_dirs(self.ws)[label]), ("path_invalid", "skill_dir_invalid"))

    def test_the_second_brain_child_must_be_a_plain_directory_and_skill_md_must_not_be_a_foreign_file_or_link(self):
        decoy = Decoy(self.ws)
        child = os.path.join(self.ws.skill_dir, "second-brain")
        os.symlink(decoy.path, child)
        self.assert_refused(self.request(), ("skill_dir_invalid",))
        os.unlink(child)
        os.makedirs(child)
        os.symlink(decoy.file, os.path.join(child, "SKILL.md"))
        self.assert_refused(self.request(), ("skill_target_foreign",))
        decoy.assert_untouched(self)

    def test_a_planted_temp_name_inside_the_second_brain_dir_fails_the_install_cleanly_and_never_writes_through_it(self):
        decoy = Decoy(self.ws)
        child = os.path.join(self.ws.skill_dir, "second-brain")
        os.makedirs(child)
        txn = f"20261125T120000Z-{self.ws.random.count + 1:08x}"
        os.symlink(decoy.file, os.path.join(child, f".SKILL.md.tmp.{txn}"))

        report = self.harness.install(self.request())

        self.assertEqual((report.result, report.exit_code), ("failed", 4), report.error)
        decoy.assert_untouched(self)
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "manifest.json")))
        self.assertFalse(os.path.lexists(os.path.join(self.ws.root, "journal.json")))


class SkillSourceIsHostileTest(SkillCase):
    def source_case(self, label, builder):
        with self.subTest(source=label):
            self.setUp()
            holder = tempfile.TemporaryDirectory()
            self.addCleanup(holder.cleanup)
            path = os.path.join(holder.name, f"source-{label}")  # outside ws.top: a fifo there must not be opened by the snapshot helper
            data = builder(path)
            sha = sha256_bytes(data) if data is not None else "0" * 64
            self.assert_refused(self.request(source=path, sha=sha), ("skill_source_invalid",))

    def test_a_skill_source_that_is_a_symlink_a_directory_a_fifo_oversized_or_not_utf8_is_refused(self):
        def symlink(path):
            os.symlink(self.ws.skill_source, path)
            return self.ws.skill_bytes

        def directory(path):
            os.makedirs(path)

        def fifo(path):
            os.mkfifo(path)  # never inside ws.top: the snapshot helper would block opening it

        def oversized(path):
            data = b"a" * (1024 * 1024 + 1)
            write(path, data)
            return data

        def not_utf8(path):
            data = b"---\nname: second-brain\n---\n\xff\xfe\xc3\x28 broken\n"
            write(path, data)
            return data

        def nul_bytes(path):
            data = b"---\nname: second-brain\n---\nbody\x00hidden\n"
            write(path, data)
            return data

        for label, builder in (("symlink", symlink), ("directory", directory), ("fifo", fifo), ("oversized", oversized),
                               ("not_utf8", not_utf8), ("nul_bytes", nul_bytes)):
            self.source_case(label, builder)

    def test_a_missing_skill_source_and_a_relative_one_are_refused(self):
        self.assert_refused(self.request(source=self.ws.path("bundle", "missing.md")), ("skill_source_invalid",))
        self.assert_refused(self.request(source="SKILL.md"), ("path_invalid",))

    def test_exactly_one_mebibyte_of_utf8_is_still_accepted(self):
        data = b"---\nname: second-brain\n---\n" + b"a" * (1024 * 1024 - 27)
        write(self.ws.skill_source, data)
        self.ws.skill_bytes = data

        report = self.harness.install(self.request(sha=sha256_bytes(data)))

        self.assertEqual(report.result, "installed", report.error)


class HermesShapedSkillDirTest(SkillCase):
    """The skill dir looks like a Hermes home: config.yaml, .env, auth.json, skills/ - all with canary text."""

    def setUp(self):
        super().setUp()
        self.home_like = self.ws.path("hermes-home")
        os.makedirs(os.path.join(self.home_like, "skills", "other-skill"))
        self.canaries = {os.path.join(self.home_like, "config.yaml"): b"model: canary-config\n", os.path.join(self.home_like, ".env"): b"API_KEY=canary-secret\n",
                         os.path.join(self.home_like, "auth.json"): b'{"token": "canary-token"}', os.path.join(self.home_like, "skills", "other-skill", "SKILL.md"): b"someone else\n"}
        for path, data in self.canaries.items():
            write(path, data)
            os.chmod(path, 0o640)
        self.skills = os.path.join(self.home_like, "skills")
        self.canary_view = {path: (read(path), os.stat(path).st_mode, os.stat(path).st_mtime_ns) for path in self.canaries}
        self.skill_dir_listing = sorted(os.listdir(self.skills))

    def assert_canaries_untouched(self):
        for path, view in self.canary_view.items():
            self.assertEqual((read(path), os.stat(path).st_mode, os.stat(path).st_mtime_ns), view, path)

    def lifecycle(self, harness):
        install_two = []
        for version in ("0.1.0", "0.1.1"):
            wheel, sha = self.ws.wheel(version)
            request = dataclasses.replace(self.ws.install_request(wheel, sha), skill=SkillRequest(self.ws.skill_source, self.skills, sha256_bytes(self.ws.skill_bytes)))
            install_two.append(harness.install(request))
        return install_two

    def test_a_full_lifecycle_touches_only_second_brain_skill_md_and_never_opens_or_lists_anything_else_in_the_dir(self):
        with AuditRecorder() as recorder:
            installed = self.lifecycle(self.harness)
            rolled = self.harness.rollback()
            self.harness.status()
            self.harness.recover()
            removed = self.harness.uninstall()

        self.assertEqual([r.result for r in installed], ["installed", "upgraded"], [r.error for r in installed])
        self.assertEqual((rolled.result, removed.result), ("rolled_back", "uninstalled"))
        self.assertEqual(skill_dir_violations(recorder.paths(), self.skills), [])
        self.assertTrue([p for _, p in recorder.paths() if p.startswith(os.path.join(self.skills, "second-brain"))], "the recorder saw the installer's own writes")
        self.assert_canaries_untouched()
        self.assertEqual(sorted(os.listdir(self.skills)), self.skill_dir_listing, "the skill dir is back to what it was: second-brain was created by the installer and removed with it")

    def test_while_installed_the_only_new_name_is_second_brain_and_holds_exactly_skill_md(self):
        self.lifecycle(self.harness)

        self.assertEqual(sorted(os.listdir(self.skills)), sorted(self.skill_dir_listing + ["second-brain"]))
        self.assertEqual(os.listdir(os.path.join(self.skills, "second-brain")), ["SKILL.md"])
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.skills, "second-brain", "SKILL.md")).st_mode), 0o644)
        self.assert_canaries_untouched()

    def test_a_crash_and_recover_in_the_hermes_shaped_dir_stay_inside_second_brain(self):
        self.lifecycle(self.harness)
        newer = b"---\nname: second-brain\n---\nnewer\n"
        write(self.ws.skill_source, newer)
        wheel, sha = self.ws.wheel("0.2.0")
        request = dataclasses.replace(self.ws.install_request(wheel, sha), skill=SkillRequest(self.ws.skill_source, self.skills, sha256_bytes(newer)))
        with AuditRecorder() as recorder:
            with self.assertRaises(SimulatedCrash):
                Harness(self.ws, faults=CrashAt("after_skill")).install(request)
            report = Harness(self.ws).recover()

        self.assertEqual((report.exit_code, report.error), (0, None))
        self.assertEqual(skill_dir_violations(recorder.paths(), self.skills), [])
        self.assert_canaries_untouched()


class SkillAuditPolicyIsNotVacuousTest(unittest.TestCase):
    def test_the_policy_flags_an_open_of_a_sibling_file_a_listing_of_the_dir_and_a_write_outside_the_child(self):
        skill_dir = "/h/skills"
        paths = [("open", "/h/skills/second-brain/SKILL.md"), ("os.mkdir", "/h/skills/second-brain"), ("os.listdir", "/h/skills/second-brain")]
        self.assertEqual(skill_dir_violations(paths, skill_dir), [])
        for offence in (("open", "/h/skills/config.yaml"), ("os.listdir", "/h/skills"), ("os.rename", "/h/skills/.tmp"), ("open", "/h/skills"),
                        ("os.scandir", "/h/skills"), ("open", "/h/skills/second-brain-x/SKILL.md")):
            self.assertEqual(skill_dir_violations(paths + [offence], skill_dir), [offence])

    def test_the_recorder_sees_a_real_open_and_a_real_listing_of_a_sibling_file(self):
        holder = Workspace(self)
        sibling = os.path.join(holder.skill_dir, "config.yaml")
        write(sibling, b"canary")
        with AuditRecorder() as recorder:
            read(sibling)
            os.listdir(holder.skill_dir)

        self.assertEqual(skill_dir_violations(recorder.paths(), holder.skill_dir), [("open", sibling), ("os.listdir", holder.skill_dir)])


if __name__ == "__main__":
    unittest.main()
