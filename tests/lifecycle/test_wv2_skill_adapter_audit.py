"""Audit-hook proof (WV2-4): the real adapters touch only the contract's paths and never list a directory.

A pure `judge` function turns recorded audit events into violations. It is unit-tested with synthetic events (so a
silent tripwire would show), then applied to real runs on Hermes-shaped directories full of canary files, and finally
shown to catch deliberately offending adapters. The recorder is the one of the hostile tests (hostile_support).
"""

import os
import re
import stat
import unittest

from hermes_second_brain.adapters.skill_directory import FilesystemSkillDirectory
from hermes_second_brain.adapters.skill_package import PackagedSkill
from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode

from lifecycle.hostile_support import LIST_EVENTS, PATH_EVENTS, AuditRecorder
from lifecycle.wv2_skill_fs_support import OTHER_BYTES, World, hermes_shaped_home, names, write_file

TEMP_PATTERN = re.compile(r"/\.SKILL\.md\.tmp\.[0-9]+\.[0-9a-f]{8}$")
TEMP = "<TEMP>"


def within(path, base):
    return path == base or path.startswith(base.rstrip("/") + "/")


def touched(events, watch_root):
    """[(event, normalised paths, args)] for every recorded path event that names something at or below `watch_root`."""
    result = []
    for event, args in events:
        paths = tuple(args[index] for index in PATH_EVENTS.get(event, ()) if index < len(args) and isinstance(args[index], str))
        if any(within(path, watch_root) for path in paths):
            result.append((event, tuple(TEMP if TEMP_PATTERN.search(path) else path for path in paths), args))
    return result


def judge(events, watch_root, allowed):
    """Violations: any listing of the watched tree, and any path event that is not in `allowed` ((event, paths) pairs)."""
    violations = []
    for event, paths, _ in touched(events, watch_root):
        if event in LIST_EVENTS:
            violations.append(("listing", event, paths))
        elif (event, paths) not in allowed:
            violations.append(("unexpected", event, paths))
    return violations


def sequence(events, watch_root):
    return [(event, paths) for event, paths, _ in touched(events, watch_root)]


class JudgeTest(unittest.TestCase):
    ROOT = "/w/home"
    TARGET = "/w/home/skills/second-brain/SKILL.md"
    ALLOWED = {("open", (TARGET,)), ("os.remove", (TEMP,))}

    def test_an_allowed_event_is_fine(self):
        self.assertEqual(judge([("open", (self.TARGET, None, 0))], self.ROOT, self.ALLOWED), [])

    def test_a_listing_of_the_watched_tree_is_a_violation_even_when_it_is_in_the_allowed_set(self):
        for event in LIST_EVENTS:
            with self.subTest(event=event):
                found = judge([(event, ("/w/home/skills",))], self.ROOT, {(event, ("/w/home/skills",))})

                self.assertEqual(found, [("listing", event, ("/w/home/skills",))])

    def test_an_open_of_a_canary_is_a_violation(self):
        found = judge([("open", ("/w/home/.env", "r", 0))], self.ROOT, self.ALLOWED)

        self.assertEqual(found, [("unexpected", "open", ("/w/home/.env",))])

    def test_events_outside_the_watched_tree_are_ignored(self):
        events = [("open", ("/usr/lib/x/SKILL.md", "rb", 0)), ("os.listdir", ("/usr/lib",)), ("import", ("x",))]

        self.assertEqual(judge(events, self.ROOT, self.ALLOWED), [])

    def test_a_sibling_with_a_similar_prefix_is_not_inside(self):
        self.assertEqual(judge([("os.listdir", ("/w/home-other",))], self.ROOT, set()), [])

    def test_the_second_path_of_a_link_or_rename_counts(self):
        for event in ("os.rename", "os.link"):
            with self.subTest(event=event):
                found = judge([(event, ("/elsewhere/x", "/w/home/y", None, None))], self.ROOT, set())

                self.assertEqual(len(found), 1)

    def test_a_temp_name_is_normalised(self):
        events = [("os.remove", ("/w/home/skills/second-brain/.SKILL.md.tmp.123.0badc0de", None))]

        self.assertEqual(judge(events, self.ROOT, self.ALLOWED), [])
        self.assertEqual(sequence(events, self.ROOT), [("os.remove", (TEMP,))])

    def test_an_unknown_event_name_is_not_a_path_event(self):
        self.assertEqual(sequence([("os.something", ("/w/home/x",))], self.ROOT), [])


class AuditCase(unittest.TestCase):
    def setUp(self):
        self.world = World(self)
        self.home, self.canary_files, self.canary_dirs = hermes_shaped_home(self.world.root)
        self.skills = os.path.join(self.home, "skills")
        PackagedSkill().read_skill()  # warm the import machinery so no first-import event lands in a recording

    def subdir_of(self, skill_dir):
        return os.path.join(skill_dir, "second-brain")

    def target_of(self, skill_dir):
        return os.path.join(skill_dir, "second-brain", "SKILL.md")

    def allowed_for(self, skill_dir):
        subdir, target = self.subdir_of(skill_dir), self.target_of(skill_dir)
        return {
            ("os.mkdir", (subdir,)),
            ("open", (TEMP,)),
            ("open", (subdir,)),
            ("open", (target,)),
            ("os.link", (TEMP, target)),
            ("os.remove", (TEMP,)),
        }

    def fresh_install_sequence(self, skill_dir, subdir_existed):
        subdir, target = self.subdir_of(skill_dir), self.target_of(skill_dir)
        steps = [] if subdir_existed else [("os.mkdir", (subdir,))]
        return steps + [("open", (TEMP,)), ("os.link", (TEMP, target)), ("os.remove", (TEMP,)), ("open", (subdir,))]

    def fingerprint(self, skip=()):
        """(bytes or None, mode, mtime_ns, inode) of every canary file and directory except those in `skip`."""
        result = {}
        for path in self.canary_files + self.canary_dirs:
            if path in skip:
                continue
            info = os.lstat(path)
            content = None
            if stat.S_ISREG(info.st_mode):
                with open(path, "rb") as handle:
                    content = handle.read()
            result[path] = (content, stat.S_IMODE(info.st_mode), info.st_mtime_ns, info.st_ino)
        return result

    def record(self, action):
        with AuditRecorder() as recorder:
            outcome = action()
        return outcome, list(recorder.events)


class HermesShapedInstallTest(AuditCase):
    def test_a_real_install_touches_only_the_contract_paths_and_every_canary_is_identical_afterwards(self):
        for label, skill_dir in (("home", self.home), ("skills", self.skills)):
            with self.subTest(dir=label):
                names_before = names(skill_dir)
                before = self.fingerprint(skip=(skill_dir,))

                response, events = self.record(lambda: self.world.run(skill_dir=skill_dir))

                self.assertEqual(response.action, rules.ACTION_INSTALLED)
                self.assertEqual(judge(events, self.home, self.allowed_for(skill_dir)), [])
                self.assertEqual(sequence(events, self.home), self.fresh_install_sequence(skill_dir, subdir_existed=False))
                self.assertEqual(self.fingerprint(skip=(skill_dir,)), before)
                self.assertEqual(names(skill_dir), sorted(names_before + ["second-brain"]))
                self.assertEqual(names(self.subdir_of(skill_dir)), ["SKILL.md"])
                os.unlink(self.target_of(skill_dir))  # leave the world as it was for the next sub-test
                os.rmdir(self.subdir_of(skill_dir))

    def test_the_flags_and_modes_of_the_calls_are_the_contract_ones(self):
        previous = os.umask(0o022)
        try:
            _, events = self.record(lambda: self.world.run(skill_dir=self.skills))
        finally:
            os.umask(previous)

        details = {(event, paths): args for event, paths, args in touched(events, self.home)}
        subdir = self.subdir_of(self.skills)
        temp_flags = details[("open", (TEMP,))][2]
        subdir_flags = details[("open", (subdir,))][2]
        self.assertEqual(details[("os.mkdir", (subdir,))][1], 0o755)
        for flag in (os.O_WRONLY, os.O_CREAT, os.O_EXCL, os.O_NOFOLLOW):
            self.assertTrue(temp_flags & flag, flag)
        self.assertFalse(temp_flags & (os.O_TRUNC | os.O_APPEND | os.O_RDWR))
        self.assertTrue(subdir_flags & os.O_NOFOLLOW)
        self.assertEqual(subdir_flags & os.O_ACCMODE, os.O_RDONLY)

    def test_a_second_install_only_reads_the_target_and_changes_nothing(self):
        self.world.run(skill_dir=self.skills)
        before = self.fingerprint(skip=(self.skills,))
        target = self.target_of(self.skills)
        installed = os.lstat(target)

        response, events = self.record(lambda: self.world.run(skill_dir=self.skills))

        self.assertEqual(response.action, rules.ACTION_UNCHANGED)
        self.assertEqual(judge(events, self.home, self.allowed_for(self.skills)), [])
        self.assertEqual(sequence(events, self.home), [("open", (target,))])
        flags = touched(events, self.home)[0][2][2]
        self.assertEqual(flags & os.O_ACCMODE, os.O_RDONLY)
        self.assertFalse(flags & (os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        self.assertEqual(self.fingerprint(skip=(self.skills,)), before)
        after = os.lstat(target)
        self.assertEqual((after.st_ino, after.st_mtime_ns, after.st_mode), (installed.st_ino, installed.st_mtime_ns, installed.st_mode))

    def test_an_install_into_an_existing_second_brain_directory_reads_the_target_first_and_skips_the_mkdir(self):
        os.mkdir(self.subdir_of(self.skills))

        response, events = self.record(lambda: self.world.run(skill_dir=self.skills))

        self.assertEqual(response.action, rules.ACTION_INSTALLED)
        self.assertEqual(judge(events, self.home, self.allowed_for(self.skills)), [])
        self.assertEqual(
            sequence(events, self.home),
            [("open", (self.target_of(self.skills),))] + self.fresh_install_sequence(self.skills, subdir_existed=True),
        )


class DryRunAuditTest(AuditCase):
    def test_a_dry_run_on_a_fresh_directory_produces_no_path_event_at_all(self):
        before = self.fingerprint(skip=(self.skills,))
        names_before = names(self.skills)

        response, events = self.record(lambda: self.world.run(skill_dir=self.skills, dry_run=True))

        self.assertEqual(response.action, rules.ACTION_WOULD_INSTALL)
        self.assertEqual(sequence(events, self.home), [], "no open, mkdir, link, rename or remove event below the Hermes home")
        self.assertEqual(self.fingerprint(skip=(self.skills,)), before)
        self.assertEqual(names(self.skills), names_before)

    def test_a_dry_run_on_an_installed_directory_only_opens_the_target_read_only(self):
        self.world.run(skill_dir=self.skills)
        target = self.target_of(self.skills)

        response, events = self.record(lambda: self.world.run(skill_dir=self.skills, dry_run=True))

        self.assertEqual(response.action, rules.ACTION_WOULD_LEAVE_UNCHANGED)
        self.assertEqual(sequence(events, self.home), [("open", (target,))])
        self.assertEqual(touched(events, self.home)[0][2][2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT), 0)

    def test_a_dry_run_on_a_foreign_file_reads_the_target_refuses_and_changes_nothing(self):
        os.mkdir(self.subdir_of(self.skills))
        target = write_file(self.target_of(self.skills), OTHER_BYTES)

        error, events = self.record(lambda: self.world.error_of(self, dry_run=True, skill_dir=self.skills))

        self.assertEqual(error.code, ErrorCode.SKILL_TARGET_FOREIGN)
        self.assertEqual(sequence(events, self.home), [("open", (target,))])


class RefusalAuditTest(AuditCase):
    def test_refusals_by_the_directory_rules_touch_nothing_below_the_home(self):
        link = self.world.path("link-to-skills")
        os.symlink(self.skills, link)
        before = self.fingerprint(skip=(self.skills,))
        cases = (link, os.path.join(self.home, "config.yaml"), os.path.join(self.home, "missing"), "relative", self.home + "/")

        for text in cases:
            with self.subTest(skill_dir=os.path.basename(text)):
                error, events = self.record(lambda: self.world.error_of(self, skill_dir=text))

                self.assertEqual(error.code, ErrorCode.SKILL_DIR_INVALID)
                self.assertEqual(sequence(events, self.home), [])
        self.assertEqual(self.fingerprint(skip=(self.skills,)), before)

    def test_an_integrity_failure_touches_nothing_below_the_home(self):
        class Tampered:
            def read_skill(self):
                return b"tampered"

        error, events = self.record(lambda: self.world.error_of(self, skill_dir=self.skills, package=Tampered()))

        self.assertEqual(error.code, ErrorCode.SKILL_INTEGRITY)
        self.assertEqual(sequence(events, self.home), [])


class TripwireIsNotVacuousTest(AuditCase):
    """The same judge must catch adapters that list a directory, read a canary, replace instead of link, or add a file."""

    def run_offender(self, offender):
        _, events = self.record(lambda: self.world.run(offender, skill_dir=self.skills))
        return judge(events, self.home, self.allowed_for(self.skills))

    def test_a_listing_adapter_is_caught(self):
        class Listing(FilesystemSkillDirectory):
            def lstat_kind(self, path):
                os.listdir(os.path.dirname(path))
                return super().lstat_kind(path)

        self.assertIn("listing", {kind for kind, _, _ in self.run_offender(Listing())})

    def test_a_scanning_adapter_is_caught(self):
        class Scanning(FilesystemSkillDirectory):
            def read_target(self, path, max_bytes):
                with os.scandir(os.path.dirname(path)) as entries:
                    list(entries)
                return super().read_target(path, max_bytes)

        os.mkdir(self.subdir_of(self.skills))

        self.assertIn("listing", {kind for kind, _, _ in self.run_offender(Scanning())})

    def test_an_adapter_that_reads_a_canary_is_caught(self):
        env_file = os.path.join(self.home, ".env")

        class Peeking(FilesystemSkillDirectory):
            def new_temp_identity(self):
                with open(env_file, "rb"):
                    pass
                return super().new_temp_identity()

        self.assertEqual(self.run_offender(Peeking()), [("unexpected", "open", (env_file,))])

    def test_an_adapter_that_replaces_instead_of_linking_is_caught(self):
        found = self.run_offender(FilesystemSkillDirectory(link=os.replace))

        self.assertTrue([item for item in found if item[1] == "os.rename"], found)

    def test_an_adapter_that_creates_an_extra_file_is_caught(self):
        extra = os.path.join(self.subdir_of(self.skills), "extra")

        class Extra(FilesystemSkillDirectory):
            def make_dir(self, path):
                super().make_dir(path)
                write_file(extra, b"x")

        self.assertIn(("unexpected", "open", (extra,)), self.run_offender(Extra()))


if __name__ == "__main__":
    unittest.main()
