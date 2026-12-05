"""Pure helpers of scripts/release_bundle.py: epoch, Requires-Python, wheel command, checksum text, tree digest.

Evidence: CPython 3.11.18 sandbox only. No build runs here.
"""

import hashlib
import unittest

from lifecycle.release_bundle_support import load_script

rb = load_script()


class ParseEpochTest(unittest.TestCase):
    def test_accepts_an_integer_at_or_after_1980(self):
        self.assertEqual(rb.parse_epoch("1700000000"), 1700000000)
        self.assertEqual(rb.parse_epoch("315532800"), 315532800)

    def test_refuses_dates_before_zip_epoch_and_non_integers(self):
        for text in ("315532799", "0", "-1", "1.5", "abc", "", "1e9", " 1700000000", "0x10"):
            with self.subTest(text=text):
                with self.assertRaises(rb.Refused):
                    rb.parse_epoch(text)


class RequiresPythonTest(unittest.TestCase):
    def test_minimum_is_read_from_a_greater_equal_specifier(self):
        self.assertEqual(rb.parse_requires_python(">=3.12"), (3, 12))

    def test_any_other_specifier_is_refused_rather_than_guessed(self):
        for spec in (">3.12", ">=3", "~=3.12", ">=3.12,<4", "3.12", ""):
            with self.subTest(spec=spec):
                with self.assertRaises(rb.Refused):
                    rb.parse_requires_python(spec)

    def test_interpreter_meets_requirement_from_312_on(self):
        self.assertFalse(rb.python_meets((3, 11, 18), (3, 12)))
        self.assertTrue(rb.python_meets((3, 12, 0), (3, 12)))
        self.assertTrue(rb.python_meets((3, 14, 1), (3, 12)))


class WheelCommandTest(unittest.TestCase):
    def test_argv_follows_the_architect_recipe(self):
        argv = rb.wheel_command("/usr/bin/pythonX", "/o", "/s", ignore_requires_python=False)

        self.assertEqual(argv, ["/usr/bin/pythonX", "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
                                "--no-index", "-w", "/o", "/s"])

    def test_ignore_requires_python_is_added_only_when_asked(self):
        argv = rb.wheel_command("py", "/o", "/s", ignore_requires_python=True)

        self.assertIn("--ignore-requires-python", argv)
        self.assertEqual(argv[-2:], ["/o", "/s"])

    def test_recorded_command_uses_placeholders_not_paths(self):
        recorded = rb.recorded_wheel_command(ignore_requires_python=True)

        self.assertEqual(recorded[0], "{python}")
        self.assertEqual(recorded[-2:], ["{wheel_out}", "{source_copy}"])
        self.assertIn("--ignore-requires-python", recorded)
        self.assertNotIn("--ignore-requires-python", rb.recorded_wheel_command(ignore_requires_python=False))


class ChecksumTextTest(unittest.TestCase):
    def test_lines_are_hex_two_spaces_bare_name_sorted_bytewise_with_final_newline(self):
        digests = {"b.txt": "b" * 64, "SKILL.md": "a" * 64, "a.whl": "c" * 64}

        text = rb.sums_text(digests)

        self.assertEqual(text, "a" * 64 + "  SKILL.md\n" + "c" * 64 + "  a.whl\n" + "b" * 64 + "  b.txt\n")

    def test_parse_roundtrip_and_rejection_of_other_shapes(self):
        digests = {"x": "0" * 64, "y": "f" * 64}
        self.assertEqual(rb.parse_sums(rb.sums_text(digests)), digests)
        for bad in ("0" * 64 + " x\n", "0" * 64 + " *x\n", "0" * 64 + "  ./x\n", "0" * 64 + "  d/x\n",
                    "0" * 64 + "  x\r\n", "0" * 64 + "  x", "A" * 64 + "  x\n", "0" * 63 + "  x\n",
                    "0" * 64 + "  x\n" + "0" * 64 + "  x\n", "\n"):
            with self.subTest(bad=bad):
                with self.assertRaises(rb.Malformed):
                    rb.parse_sums(bad)

    def test_unsorted_input_is_malformed(self):
        text = "1" * 64 + "  b\n" + "2" * 64 + "  a\n"

        with self.assertRaises(rb.Malformed):
            rb.parse_sums(text)


class TreeDigestTest(unittest.TestCase):
    def test_digest_is_sha256_of_sorted_path_nul_hash_lines(self):
        entries = {"b/y": "2" * 64, "a/x": "1" * 64}
        expected = hashlib.sha256(("a/x\0" + "1" * 64 + "\n" + "b/y\0" + "2" * 64 + "\n").encode("utf-8")).hexdigest()

        self.assertEqual(rb.tree_digest(entries), expected)

    def test_digest_changes_when_a_hash_or_a_path_changes(self):
        base = rb.tree_digest({"a": "1" * 64})

        self.assertNotEqual(base, rb.tree_digest({"a": "2" * 64}))
        self.assertNotEqual(base, rb.tree_digest({"b": "1" * 64}))


class SdistConstantsTest(unittest.TestCase):
    def test_the_provenance_schema_is_2_and_the_roles_are_in_the_documented_order(self):
        self.assertEqual(rb.SCHEMA_VERSION, 2)
        self.assertEqual(rb.ARTIFACT_ROLES, ("wheel", "sdist", "zipapp", "skill"))

    def test_the_bundle_has_six_files_five_of_them_covered_by_the_sums(self):
        self.assertEqual(rb.BUNDLE_FILE_COUNT, 6)
        self.assertEqual(rb.SUMS_COVERED_COUNT, 5)

    def test_the_sdist_gzip_level_is_documented_as_stored_blocks(self):
        self.assertEqual(rb.SDIST_STORED_BLOCK_BYTES, 65535)


class ConstantsTest(unittest.TestCase):
    def test_release_status_constants_are_the_card_text(self):
        self.assertEqual(rb.RELEASE_STATUS, "private-blocked")
        self.assertEqual(rb.RELEASE_STATUS_REASON, "signing, builder policy, independent rebuild, publication channel and "
                                                   "release approval are not done; no public release is authorized")

    def test_non_claims_cover_the_card_list(self):
        joined = " | ".join(rb.NON_CLAIMS)
        for phrase in ("not signed", "no SLSA level", "licensed under the MIT licence by the owner's choice",
                       "no legal opinion", "contributions are welcome; no contribution policy (DCO or CLA) is defined yet",
                       "owner-accepted evidence review with named limits", "no independent rebuild", "no support claim"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, joined)


if __name__ == "__main__":
    unittest.main()
