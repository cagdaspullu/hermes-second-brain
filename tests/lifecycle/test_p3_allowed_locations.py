"""P3.1 allowed-new-locations guard: the P2 guard also allows processing/, docs/processing/, tests/sbprocessing/.

Only the standard library is used. The constants are imported from the P2 guard module; its TestCase classes
are deliberately not imported here, so nothing is discovered twice.
"""

import unittest

from lifecycle.test_packaging_lifecycle_doc import ALLOWED_NEW_PREFIXES, NEW_WORK_PREFIXES, P3_PROCESSING_PREFIXES

EXPECTED_P3_PREFIXES = ("./processing/", "./docs/processing/", "./tests/sbprocessing/")
EXPECTED_PV_PREFIXES = ("./provenance/", "./docs/provenance/", "./tests/sbprovenance/")
EXPECTED_NEW_WORK_PREFIXES = ("./docs/lifecycle/", "./installer/", "./tests/lifecycle/")
PREVIOUSLY_ALLOWED = ("./docs/lifecycle/", "./installer/", "./tests/lifecycle/", "./scripts/")

MUST_BE_REJECTED = (
    "./src/hermes_second_brain/x.py",
    "./src/processing/x.py",
    "./processingx/a.py",
    "./processing",
    "./docs/other/x.md",
    "./tests/other/x.py",
    "./tests/sbprocessingx/x.py",
    "./README.md",
)

MUST_BE_ACCEPTED = (
    "./processing/sb_processing/domain/state.py",
    "./docs/processing/PENDING_STATE_CONTRACT.md",
    "./tests/sbprocessing/test_contract_doc.py",
)


class P3PrefixConstantTest(unittest.TestCase):
    def test_p3_prefixes_are_exactly_the_three_decided_locations(self):
        self.assertEqual(P3_PROCESSING_PREFIXES, EXPECTED_P3_PREFIXES)

    def test_each_p3_prefix_is_allowed(self):
        for prefix in EXPECTED_P3_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertIn(prefix, ALLOWED_NEW_PREFIXES)

    def test_every_previously_allowed_prefix_is_still_allowed(self):
        for prefix in PREVIOUSLY_ALLOWED:
            with self.subTest(prefix=prefix):
                self.assertIn(prefix, ALLOWED_NEW_PREFIXES)

    def test_allowed_prefixes_are_exactly_the_previous_ones_plus_the_p3_and_pv_ones(self):
        self.assertEqual(
            sorted(ALLOWED_NEW_PREFIXES),
            sorted(PREVIOUSLY_ALLOWED + EXPECTED_P3_PREFIXES + EXPECTED_PV_PREFIXES),
        )
        self.assertEqual(len(ALLOWED_NEW_PREFIXES), len(set(ALLOWED_NEW_PREFIXES)))

    def test_new_work_prefixes_are_unchanged(self):
        self.assertEqual(NEW_WORK_PREFIXES, EXPECTED_NEW_WORK_PREFIXES)

    def test_new_work_prefixes_contain_no_p3_prefix(self):
        for prefix in EXPECTED_P3_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertNotIn(prefix, NEW_WORK_PREFIXES)
        for prefix in P3_PROCESSING_PREFIXES:
            with self.subTest(constant_prefix=prefix):
                self.assertNotIn(prefix, NEW_WORK_PREFIXES)

    def test_scripts_prefix_is_not_part_of_new_work_or_p3_prefixes(self):
        self.assertNotIn("./scripts/", NEW_WORK_PREFIXES)
        self.assertNotIn("./scripts/", P3_PROCESSING_PREFIXES)


class P3PathClassificationTest(unittest.TestCase):
    def test_paths_that_must_stay_rejected(self):
        for path in MUST_BE_REJECTED:
            with self.subTest(path=path):
                self.assertFalse(path.startswith(ALLOWED_NEW_PREFIXES))

    def test_paths_that_must_be_accepted(self):
        for path in MUST_BE_ACCEPTED:
            with self.subTest(path=path):
                self.assertTrue(path.startswith(ALLOWED_NEW_PREFIXES))

    def test_previously_allowed_locations_still_accept_files(self):
        for prefix in PREVIOUSLY_ALLOWED:
            with self.subTest(prefix=prefix):
                self.assertTrue((prefix + "x.py").startswith(ALLOWED_NEW_PREFIXES))

    def test_p3_prefixes_do_not_accept_new_files_via_the_p2_work_tuple(self):
        for path in MUST_BE_ACCEPTED:
            with self.subTest(path=path):
                self.assertFalse(path.startswith(NEW_WORK_PREFIXES))


class AllowedPrefixShapeTest(unittest.TestCase):
    def test_every_prefix_starts_with_dot_slash_and_ends_with_slash(self):
        for prefix in ALLOWED_NEW_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertTrue(prefix.startswith("./"))
                self.assertTrue(prefix.endswith("/"))
                self.assertGreater(len(prefix), len("./"))

    def test_no_prefix_is_src_or_a_parent_of_src(self):
        for prefix in ALLOWED_NEW_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertNotEqual(prefix, "./src/")
                self.assertFalse("./src/".startswith(prefix))
                self.assertFalse(prefix.startswith("./src/"))

    def test_allowed_prefixes_is_a_tuple_of_str_usable_by_startswith(self):
        self.assertIsInstance(ALLOWED_NEW_PREFIXES, tuple)
        for prefix in ALLOWED_NEW_PREFIXES:
            self.assertIsInstance(prefix, str)


if __name__ == "__main__":
    unittest.main()
