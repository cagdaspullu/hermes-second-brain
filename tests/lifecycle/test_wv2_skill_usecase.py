"""InstallSkill use case with in-memory fakes (WV2-3): order of checks, refusals, dry runs, success shape."""

import dataclasses
import unittest

from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError, exit_code_for
from hermes_second_brain.usecases.install_skill import (
    InstallSkill, InstallSkillRequest, InstallSkillResponse, SkillPortError, TargetRead,
)

from lifecycle.test_wv2_skill_domain import DIR_REFUSALS
from lifecycle.wv2_skill_fakes import (
    DIR, GOOD_BYTES, GOOD_SHA256, MUTATING_CALLS, PROTECTED, SUBDIR, TARGET, TEMP_PATH,
    FakeDirectory, FakeLocations, FakePackage, world_with_target,
)

ALLOWED_DIRECTORY_CALLS = {"lstat_kind", "realpath", "read_target", "new_temp_identity", *MUTATING_CALLS}


class World:
    def __init__(self, directory=None, package=None, locations=None):
        self.journal = []
        self.directory = directory if directory is not None else FakeDirectory()
        self.package = package if package is not None else FakePackage()
        self.locations = locations if locations is not None else FakeLocations()
        self.directory.journal = self.journal
        self.package.journal = self.journal
        self.locations.journal = self.journal
        self.use_case = InstallSkill(self.package, self.locations, self.directory)

    def run(self, skill_dir=DIR, dry_run=False):
        return self.use_case.execute(InstallSkillRequest(skill_dir=skill_dir, dry_run=dry_run))

    def refusal(self, skill_dir=DIR, dry_run=False):
        try:
            self.run(skill_dir, dry_run)
        except SecondBrainError as error:
            return error
        raise AssertionError("the request was not refused")


class UseCaseTestCase(unittest.TestCase):
    def assert_nothing_mutated(self, world):
        self.assertEqual(world.directory.mutating(), [], "a refusal must not call a mutating port")

    def assert_only_allowed_paths(self, world):
        for path in world.directory.paths_named():
            if path in (DIR, SUBDIR, TARGET) or TEMP_PATH.match(path):
                continue
            if isinstance(path, str) and path in world.directory.realpaths.values():
                continue
            self.fail(f"the use case named an unexpected path: {path}")
        self.assertTrue(set(world.directory.names()) <= ALLOWED_DIRECTORY_CALLS)

    def assert_refused(self, world, code, **kwargs):
        error = world.refusal(**kwargs)
        self.assertIs(error.code, code)
        self.assert_nothing_mutated(world)
        return error


class RequestAndResponseShapeTest(unittest.TestCase):
    def test_request_fields_and_defaults(self):
        request = InstallSkillRequest(skill_dir="/x")

        self.assertEqual([f.name for f in dataclasses.fields(InstallSkillRequest)], ["skill_dir", "dry_run"])
        self.assertFalse(request.dry_run)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            request.dry_run = True

    def test_response_fields_in_document_order_and_frozen(self):
        self.assertEqual(
            [f.name for f in dataclasses.fields(InstallSkillResponse)],
            ["action", "dry_run", "skill_file", "sha256", "created_dir", "warnings"],
        )
        response = World().run()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            response.action = "x"


class DirTextRefusalTest(UseCaseTestCase):
    def test_every_text_rule_refuses_before_any_port_is_touched(self):
        for label, text in DIR_REFUSALS:
            for dry_run in (False, True):
                with self.subTest(rule=label, dry_run=dry_run):
                    world = World()
                    self.assert_refused(world, ErrorCode.SKILL_DIR_INVALID, skill_dir=text, dry_run=dry_run)
                    self.assertEqual(world.journal, [])


class DirFactsRefusalTest(UseCaseTestCase):
    def test_dir_missing_file_symlink_or_other_is_refused_after_one_lstat(self):
        for kind in (rules.KIND_ABSENT, rules.KIND_FILE, rules.KIND_SYMLINK, rules.KIND_OTHER):
            for dry_run in (False, True):
                with self.subTest(kind=kind, dry_run=dry_run):
                    world = World(FakeDirectory({DIR: (kind, None)}))
                    self.assert_refused(world, ErrorCode.SKILL_DIR_INVALID, dry_run=dry_run)
                    self.assertEqual(world.directory.names(), ["lstat_kind"])
                    self.assertEqual(world.locations.calls, [])

    def test_the_filesystem_root_is_refused_after_the_lstat_and_before_the_overlap_check(self):
        world = World(FakeDirectory({"/": (rules.KIND_DIR, None)}))

        self.assert_refused(world, ErrorCode.SKILL_DIR_INVALID, skill_dir="/")
        self.assertEqual(world.journal, ["read_skill", "lstat_kind"])


class OverlapRefusalTest(UseCaseTestCase):
    def test_dir_or_dir_second_brain_inside_any_protected_location_is_refused(self):
        for label, protected in PROTECTED:
            cases = {
                "dir equals": {DIR: protected},
                "dir below": {DIR: protected + "/sub/skills"},
                "child equals": {SUBDIR: protected},
                "child below": {SUBDIR: protected + "/deeper"},
                "dir above only via child": {DIR: protected.rsplit("/", 1)[0], SUBDIR: protected},
            }
            for case, realpaths in cases.items():
                for dry_run in (False, True):
                    with self.subTest(location=label, case=case, dry_run=dry_run):
                        world = World(FakeDirectory(realpaths=realpaths))
                        error = self.assert_refused(world, ErrorCode.SKILL_DIR_INVALID, dry_run=dry_run)
                        self.assertIn(label, error.message)
                        self.assertNotIn("read_target", world.directory.names())

    def test_a_dir_apart_from_every_protected_location_is_accepted(self):
        World().run()

    def test_the_inspected_pair_is_the_realpath_of_dir_and_of_dir_second_brain(self):
        world = World()

        world.run()

        self.assertEqual([args for name, args in world.directory.calls if name == "realpath"], [(DIR,), (SUBDIR,)])

    def test_locations_are_asked_after_the_lstat_and_before_the_subdir_state(self):
        world = World()

        world.run()

        self.assertEqual(world.journal[:3], ["read_skill", "lstat_kind", "protected_locations"])


class IntegrityTest(UseCaseTestCase):
    def test_tampered_bytes_fail_with_skill_integrity_before_any_directory_fact(self):
        for data in (GOOD_BYTES + b"x", GOOD_BYTES[:-1], b"", GOOD_BYTES.replace(b"s", b"S", 1), b"\xff" + GOOD_BYTES):
            for dry_run in (False, True):
                with self.subTest(size=len(data), dry_run=dry_run):
                    world = World(package=FakePackage(data))
                    self.assert_refused(world, ErrorCode.SKILL_INTEGRITY, dry_run=dry_run)
                    self.assertEqual(world.directory.calls, [])
                    self.assertEqual(world.locations.calls, [])

    def test_an_unreadable_or_missing_packaged_resource_is_skill_integrity(self):
        for failure in (SkillPortError("missing"), FileNotFoundError("gone"), OSError("denied"), ModuleNotFoundError("none")):
            with self.subTest(failure=type(failure).__name__):
                world = World(package=FakePackage(error=failure))
                self.assert_refused(world, ErrorCode.SKILL_INTEGRITY)
                self.assertEqual(world.directory.calls, [])

    def test_a_bad_dir_text_wins_over_a_damaged_package_and_reads_nothing(self):
        world = World(package=FakePackage(b"tampered"))

        self.assert_refused(world, ErrorCode.SKILL_DIR_INVALID, skill_dir="relative")
        self.assertEqual(world.package.calls, [])

    def test_the_check_uses_the_constant_not_a_value_supplied_by_the_port(self):
        self.assertEqual(GOOD_SHA256, rules.SKILL_SHA256)
        World().run()


class SubdirRefusalTest(UseCaseTestCase):
    def test_second_brain_that_is_not_a_plain_directory_is_refused(self):
        for kind in (rules.KIND_FILE, rules.KIND_SYMLINK, rules.KIND_OTHER):
            for dry_run in (False, True):
                with self.subTest(kind=kind, dry_run=dry_run):
                    world = World(FakeDirectory({SUBDIR: (kind, b"x")}))
                    self.assert_refused(world, ErrorCode.SKILL_DIR_INVALID, dry_run=dry_run)
                    self.assertNotIn("read_target", world.directory.names())


class TargetRefusalTest(UseCaseTestCase):
    FOREIGN_WORLDS = (
        ("different bytes", lambda: world_with_target(rules.KIND_FILE, GOOD_BYTES + b"\n")),
        ("empty file", lambda: world_with_target(rules.KIND_FILE, b"")),
        ("symlink", lambda: world_with_target(rules.KIND_SYMLINK, None)),
        ("directory", lambda: world_with_target(rules.KIND_DIR, None)),
        ("fifo-like", lambda: world_with_target(rules.KIND_OTHER, None)),
        ("oversize", lambda: world_with_target(rules.KIND_FILE, b"x" * (rules.SKILL_MAX_BYTES + 1))),
        ("oversize with the right prefix", lambda: world_with_target(rules.KIND_FILE, GOOD_BYTES + b"x" * rules.SKILL_MAX_BYTES)),
    )

    def test_a_foreign_target_is_refused_and_nothing_is_replaced(self):
        for label, make in self.FOREIGN_WORLDS:
            for dry_run in (False, True):
                with self.subTest(target=label, dry_run=dry_run):
                    directory = make()
                    before = dict(directory.entries)
                    world = World(directory)
                    self.assert_refused(world, ErrorCode.SKILL_TARGET_FOREIGN, dry_run=dry_run)
                    self.assertEqual(directory.entries, before)

    def test_the_read_is_bounded_by_the_size_limit(self):
        world = World(world_with_target(rules.KIND_FILE, GOOD_BYTES))

        world.run()

        self.assertIn(("read_target", (TARGET, rules.SKILL_MAX_BYTES)), world.directory.calls)

    def test_a_port_that_returns_more_than_the_bound_is_not_trusted(self):
        directory = world_with_target(rules.KIND_FILE, GOOD_BYTES)
        big = b"x" * (rules.SKILL_MAX_BYTES + 1)
        directory.read_target = lambda path, max_bytes: TargetRead(rules.TARGET_REGULAR, big)

        self.assert_refused(World(directory), ErrorCode.SKILL_TARGET_FOREIGN)


    def test_a_regular_report_without_bytes_is_not_trusted(self):
        directory = world_with_target(rules.KIND_FILE, GOOD_BYTES)
        directory.read_target = lambda path, max_bytes: TargetRead(rules.TARGET_REGULAR, None)

        self.assert_refused(World(directory), ErrorCode.SKILL_TARGET_FOREIGN)


class FactReadFailureTest(UseCaseTestCase):
    def test_a_failing_fact_read_is_io_error_and_mutates_nothing(self):
        for name in ("lstat_kind", "realpath", "read_target"):
            for failure in (OSError("denied"), SkillPortError("denied")):
                with self.subTest(port=name, failure=type(failure).__name__):
                    world = World(world_with_target(rules.KIND_FILE, GOOD_BYTES), None)
                    world.directory.fail_on[name] = failure
                    self.assert_refused(world, ErrorCode.IO_ERROR)

    def test_a_failing_protected_locations_lookup_is_io_error(self):
        world = World(locations=FakeLocations(error=SkillPortError("no home")))

        self.assert_refused(world, ErrorCode.IO_ERROR)


class SuccessTest(UseCaseTestCase):
    def assert_response(self, response, action, dry_run, created_dir):
        self.assertEqual(response.action, action)
        self.assertEqual(response.dry_run, dry_run)
        self.assertEqual(response.skill_file, TARGET)
        self.assertEqual(response.sha256, rules.SKILL_SHA256)
        self.assertEqual(response.created_dir, created_dir)
        self.assertEqual([(w.code, w.message) for w in response.warnings], [(rules.WARNING_CODE, rules.WARNING_MESSAGE)])

    def test_install_into_a_dir_without_second_brain(self):
        world = World()

        response = world.run()

        self.assert_response(response, "installed", False, True)
        self.assertEqual(world.directory.entries[TARGET], (rules.KIND_FILE, GOOD_BYTES))
        self.assert_only_allowed_paths(world)

    def test_install_into_an_existing_second_brain_dir(self):
        world = World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}))

        response = world.run()

        self.assert_response(response, "installed", False, False)
        self.assertNotIn("make_dir", world.directory.names())

    def test_an_equal_target_is_unchanged_and_nothing_is_written(self):
        world = World(world_with_target(rules.KIND_FILE, GOOD_BYTES))

        response = world.run()

        self.assert_response(response, "unchanged", False, False)
        self.assertEqual(world.directory.mutating(), [])
        self.assert_only_allowed_paths(world)

    def test_the_trailing_dir_path_is_given_as_is_in_skill_file(self):
        self.assertEqual(World(FakeDirectory({"/a/b": (rules.KIND_DIR, None)})).run("/a/b").skill_file, "/a/b/second-brain/SKILL.md")

    def test_the_warning_is_in_every_success_response(self):
        worlds = (
            lambda: World(),
            lambda: World(FakeDirectory({SUBDIR: (rules.KIND_DIR, None)})),
            lambda: World(world_with_target(rules.KIND_FILE, GOOD_BYTES)),
        )
        for index, make in enumerate(worlds):
            for dry_run in (False, True):
                with self.subTest(world=index, dry_run=dry_run):
                    warnings = make().run(dry_run=dry_run).warnings
                    self.assertEqual([w.code for w in warnings], ["skill_installed_not_proof_of_host_loading"])

    def test_the_use_case_never_lists_a_directory(self):
        for name in ("listdir", "scandir", "iterdir", "list_dir", "walk"):
            self.assertFalse(hasattr(FakeDirectory(), name))
        world = World()
        world.run()
        self.assertTrue(set(world.directory.names()) <= ALLOWED_DIRECTORY_CALLS)

    def test_the_order_of_a_full_install(self):
        world = World()

        world.run()

        self.assertEqual(
            world.journal,
            ["read_skill", "lstat_kind", "protected_locations", "realpath", "realpath", "lstat_kind",
             "new_temp_identity", "make_dir", "create_temp", "link_no_clobber", "remove_file", "fsync_dir"],
        )


class DryRunTest(UseCaseTestCase):
    CASES = (
        ("second-brain absent", lambda: FakeDirectory(), "would_install", True),
        ("target absent", lambda: FakeDirectory({SUBDIR: (rules.KIND_DIR, None)}), "would_install", False),
        ("target equal", lambda: world_with_target(rules.KIND_FILE, GOOD_BYTES), "would_leave_unchanged", False),
    )

    def test_a_dry_run_reports_would_actions_and_calls_no_mutating_port(self):
        for label, make, action, created_dir in self.CASES:
            with self.subTest(state=label):
                directory = make()
                before = dict(directory.entries)
                world = World(directory)

                response = world.run(dry_run=True)

                self.assertEqual((response.action, response.dry_run, response.created_dir), (action, True, created_dir))
                self.assertEqual(response.skill_file, TARGET)
                self.assertEqual(response.sha256, rules.SKILL_SHA256)
                self.assertEqual(directory.mutating(), [])
                self.assertNotIn("new_temp_identity", directory.names())
                self.assertEqual(directory.entries, before)
                self.assertEqual([w.code for w in response.warnings], [rules.WARNING_CODE])

    def test_a_dry_run_reads_the_target_when_second_brain_exists_and_not_otherwise(self):
        absent = World(FakeDirectory())
        absent.run(dry_run=True)
        present = World(world_with_target(rules.KIND_FILE, GOOD_BYTES))
        present.run(dry_run=True)

        self.assertNotIn("read_target", absent.directory.names())
        self.assertIn("read_target", present.directory.names())


class ExitCodeTest(UseCaseTestCase):
    def test_refusals_map_to_the_documented_exit_codes(self):
        cases = (
            (lambda: World().refusal("relative"), 11),
            (lambda: World(world_with_target(rules.KIND_FILE, b"other")).refusal(), 12),
            (lambda: World(package=FakePackage(b"bad")).refusal(), 13),
            (lambda: World(FakeDirectory(fail_on={"lstat_kind": OSError("x")})).refusal(), 8),
        )
        for make, status in cases:
            with self.subTest(status=status):
                self.assertEqual(exit_code_for(make().code), status)


class MessageHygieneTest(UseCaseTestCase):
    def test_messages_hold_no_file_contents_and_no_given_path(self):
        secret = b"SECRET-CONTENT-MARKER"
        worlds = (
            World(world_with_target(rules.KIND_FILE, secret)),
            World(FakeDirectory({DIR: (rules.KIND_FILE, None)})),
            World(FakeDirectory(realpaths={DIR: PROTECTED[0][1]})),
        )
        for world in worlds:
            error = world.refusal()
            with self.subTest(code=error.code.name):
                self.assertNotIn(secret.decode(), error.message)
                self.assertNotIn(DIR, error.message)


if __name__ == "__main__":
    unittest.main()
