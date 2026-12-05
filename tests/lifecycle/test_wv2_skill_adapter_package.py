"""PackagedSkill adapter (WV2-4): reads the packaged skill bytes, read only; every failure is a port error."""

import unittest

from hermes_second_brain.adapters.skill_package import PackagedSkill
from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError
from hermes_second_brain.usecases.install_skill import InstallSkill, InstallSkillRequest, SkillPortError

from lifecycle.wv2_skill_fakes import DIR, GOOD_BYTES, FakeDirectory, FakeLocations


class _Resource:
    """A resource whose read raises `error`, or yields `data`."""

    def __init__(self, data=b"", error=None):
        self.data = data
        self.error = error
        self.names = []

    def joinpath(self, name):
        self.names.append(name)
        return self

    def read_bytes(self):
        if self.error is not None:
            raise self.error
        return self.data


def resource_files_for(resource, journal=None):
    def files(package):
        if journal is not None:
            journal.append(package)
        return resource

    return files


class PackagedSkillReadTest(unittest.TestCase):
    def test_the_real_package_resource_has_the_recorded_hash(self):
        data = PackagedSkill().read_skill()

        self.assertIsInstance(data, bytes)
        self.assertEqual(rules.sha256_hex(data), rules.SKILL_SHA256)
        self.assertEqual(data, GOOD_BYTES)

    def test_it_asks_for_exactly_the_skill_data_package_and_the_skill_file(self):
        journal, resource = [], _Resource(b"bytes")

        data = PackagedSkill(resource_files=resource_files_for(resource, journal)).read_skill()

        self.assertEqual(data, b"bytes")
        self.assertEqual(journal, ["hermes_second_brain.skill_data"])
        self.assertEqual(resource.names, ["SKILL.md"])

    def test_every_kind_of_failure_becomes_a_port_error_never_a_traceback(self):
        failures = (
            FileNotFoundError("gone"),
            PermissionError("denied"),
            IsADirectoryError("directory"),
            ModuleNotFoundError("no such package"),
            TypeError("not traversable"),
            ValueError("bad"),
            UnicodeError("bad"),
            RuntimeError("anything"),
        )
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                skill = PackagedSkill(resource_files=resource_files_for(_Resource(error=failure)))

                with self.assertRaises(SkillPortError):
                    skill.read_skill()

    def test_a_failure_while_locating_the_package_is_also_a_port_error(self):
        def broken(package):
            raise ModuleNotFoundError(package)

        with self.assertRaises(SkillPortError):
            PackagedSkill(resource_files=broken).read_skill()

    def test_the_port_error_text_carries_no_path_and_no_original_message(self):
        skill = PackagedSkill(resource_files=resource_files_for(_Resource(error=PermissionError("/secret/place"))))

        with self.assertRaises(SkillPortError) as caught:
            skill.read_skill()

        self.assertNotIn("/secret/place", str(caught.exception))

    def test_a_system_exit_or_keyboard_interrupt_is_not_swallowed(self):
        for failure in (KeyboardInterrupt(), SystemExit(3)):
            with self.subTest(failure=type(failure).__name__):
                skill = PackagedSkill(resource_files=resource_files_for(_Resource(error=failure)))

                with self.assertRaises(type(failure)):
                    skill.read_skill()


class PackagedSkillInUseCaseTest(unittest.TestCase):
    def test_an_unreadable_resource_is_the_integrity_failure_and_nothing_is_touched(self):
        directory = FakeDirectory()
        use_case = InstallSkill(
            PackagedSkill(resource_files=resource_files_for(_Resource(error=FileNotFoundError("x")))), FakeLocations(), directory
        )

        with self.assertRaises(SecondBrainError) as caught:
            use_case.execute(InstallSkillRequest(DIR))

        self.assertEqual(caught.exception.code, ErrorCode.SKILL_INTEGRITY)
        self.assertEqual(directory.calls, [])

    def test_wrong_bytes_are_the_integrity_failure(self):
        directory = FakeDirectory()
        use_case = InstallSkill(PackagedSkill(resource_files=resource_files_for(_Resource(b"tampered"))), FakeLocations(), directory)

        with self.assertRaises(SecondBrainError) as caught:
            use_case.execute(InstallSkillRequest(DIR))

        self.assertEqual(caught.exception.code, ErrorCode.SKILL_INTEGRITY)
        self.assertEqual(directory.calls, [])

    def test_the_real_package_installs_through_the_use_case(self):
        directory = FakeDirectory()

        response = InstallSkill(PackagedSkill(), FakeLocations(), directory).execute(InstallSkillRequest(DIR))

        self.assertEqual(response.action, rules.ACTION_INSTALLED)
        self.assertEqual(response.sha256, rules.SKILL_SHA256)


if __name__ == "__main__":
    unittest.main()
