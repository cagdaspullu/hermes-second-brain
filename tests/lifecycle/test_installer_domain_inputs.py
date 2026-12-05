"""Pure domain rules for installer inputs: checksums, wheel names, version ids, error codes."""

import unittest

from sb_installer.domain.checksums import checksum_for, normalize_sha256, parse_sha256sums
from sb_installer.domain.errors import ERROR_EXIT_CODES, InstallerError, exit_code_for
from sb_installer.domain.wheel import WheelName, make_version_id, parse_wheel_file_name

HEX_A = "a" * 64
HEX_B = "b" * 64
WHEEL = "hermes_second_brain-0.1.0-py3-none-any.whl"


class ErrorCodeTest(unittest.TestCase):
    def test_every_error_code_maps_to_one_of_the_documented_exit_codes(self):
        self.assertTrue(ERROR_EXIT_CODES)
        self.assertLessEqual(set(ERROR_EXIT_CODES.values()), {2, 3, 4, 5})

    def test_decision_codes_have_their_fixed_exit_codes(self):
        for code in ("no_interpreter", "pip_missing", "pip_too_old", "bad_version_id", "orphan_version_dir",
                     "drift_present", "lock_busy", "checksums_malformed", "skill_checksum_missing"):
            with self.subTest(code=code):
                self.assertEqual(exit_code_for(code), 3)
        self.assertEqual(exit_code_for("skill_args_incomplete"), 2)

    def test_an_unknown_error_code_cannot_be_raised(self):
        with self.assertRaises(KeyError):
            InstallerError("not_a_code", "x")

    def test_installer_error_carries_code_and_message(self):
        error = InstallerError("lock_busy", "another install holds the lock")

        self.assertEqual((error.code, error.message, error.exit_code), ("lock_busy", "another install holds the lock", 3))


class ChecksumTest(unittest.TestCase):
    def test_normalize_accepts_upper_case_hex_and_returns_lower_case(self):
        self.assertEqual(normalize_sha256("A" * 64), HEX_A)

    def test_normalize_rejects_wrong_length_and_non_hex(self):
        for bad in ("", "abc", "g" * 64, "a" * 63, "a" * 65, " " + "a" * 63):
            with self.subTest(bad=bad):
                with self.assertRaises(InstallerError) as caught:
                    normalize_sha256(bad)
                self.assertEqual(caught.exception.code, "checksum_invalid")

    def test_parse_reads_the_sha256sums_shape(self):
        data = f"{HEX_A}  {WHEEL}\n{HEX_B}  SKILL.md\n".encode()

        self.assertEqual(parse_sha256sums(data), {WHEEL: HEX_A, "SKILL.md": HEX_B})

    def test_parse_rejects_every_other_shape_as_malformed(self):
        cases = {
            "empty": b"",
            "no final newline": f"{HEX_A}  x.whl".encode(),
            "one space": f"{HEX_A} x.whl\n".encode(),
            "binary marker": f"{HEX_A} *x.whl\n".encode(),
            "upper case hex": f"{'A' * 64}  x.whl\n".encode(),
            "short hex": f"{'a' * 63}  x.whl\n".encode(),
            "crlf": f"{HEX_A}  x.whl\r\n".encode(),
            "directory part": f"{HEX_A}  dir/x.whl\n".encode(),
            "dot slash": f"{HEX_A}  ./x.whl\n".encode(),
            "blank line": f"{HEX_A}  x.whl\n\n".encode(),
            "duplicate name": f"{HEX_A}  x.whl\n{HEX_B}  x.whl\n".encode(),
            "not utf-8": b"\xff\xfe\n",
            "nul byte": f"{HEX_A}  x\x00.whl\n".encode(),
            "backslash": f"{HEX_A}  x\\y.whl\n".encode(),
        }
        for label, data in cases.items():
            with self.subTest(label):
                with self.assertRaises(InstallerError) as caught:
                    parse_sha256sums(data)
                self.assertEqual(caught.exception.code, "checksums_malformed")

    def test_checksum_for_names_the_missing_entry(self):
        with self.assertRaises(InstallerError) as caught:
            checksum_for({"other.whl": HEX_A}, WHEEL)

        self.assertEqual(caught.exception.code, "checksum_entry_missing")
        self.assertIn(WHEEL, caught.exception.message)


class WheelNameTest(unittest.TestCase):
    def test_parses_the_project_wheel_name(self):
        self.assertEqual(parse_wheel_file_name(WHEEL), WheelName("hermes_second_brain", "0.1.0", WHEEL))

    def test_rejects_other_distributions_tags_build_tags_and_paths(self):
        for bad in ("other-0.1.0-py3-none-any.whl", "hermes_second_brain-0.1.0-py3-none-any.tar.gz",
                    "hermes_second_brain-0.1.0-1-py3-none-any.whl", "hermes_second_brain-0.1.0-cp312-cp312-linux_x86_64.whl",
                    "dir/hermes_second_brain-0.1.0-py3-none-any.whl", "hermes_second_brain--py3-none-any.whl"):
            with self.subTest(bad=bad):
                with self.assertRaises(InstallerError) as caught:
                    parse_wheel_file_name(bad)
                self.assertEqual(caught.exception.code, "wheel_name_invalid")


class VersionIdTest(unittest.TestCase):
    def test_id_is_version_dash_first_twelve_hex(self):
        self.assertEqual(make_version_id("0.1.0", "0123456789abcdef" * 4), "0.1.0-0123456789ab")

    def test_id_with_characters_outside_the_allowed_set_is_refused(self):
        for version in ("0.1.0/x", "0.1.0 x", "0.1.0\u00e9", "1!0.1", "0.1.0*", "0.1.0\n", "", "..", "A1"):
            with self.subTest(version=version):
                with self.assertRaises(InstallerError) as caught:
                    make_version_id(version, HEX_A)
                self.assertEqual(caught.exception.code, "bad_version_id")

    def test_plus_dot_underscore_and_dash_are_allowed(self):
        self.assertEqual(make_version_id("1.0.0+local_1-x", HEX_A), "1.0.0+local_1-x-" + "a" * 12)


if __name__ == "__main__":
    unittest.main()
