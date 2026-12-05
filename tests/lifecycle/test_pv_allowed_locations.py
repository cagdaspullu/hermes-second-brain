"""PV-1 allowed-new-locations guard: the P2 guard also allows provenance/, docs/provenance/, tests/sbprovenance/.

Only the standard library is used. The constants are imported from the P2 guard module; its TestCase classes
are deliberately not imported here, so nothing is discovered twice.
"""

import unittest

from lifecycle.test_packaging_lifecycle_doc import (
    ALLOWED_NEW_PREFIXES,
    NEW_WORK_PREFIXES,
    P3_PROCESSING_PREFIXES,
    PV_PROVENANCE_PREFIXES,
)

EXPECTED_PV_PREFIXES = ("./provenance/", "./docs/provenance/", "./tests/sbprovenance/")
EXPECTED_NEW_WORK_PREFIXES = ("./docs/lifecycle/", "./installer/", "./tests/lifecycle/")
EXPECTED_P3_PREFIXES = ("./processing/", "./docs/processing/", "./tests/sbprocessing/")
PREVIOUSLY_ALLOWED = EXPECTED_NEW_WORK_PREFIXES + ("./scripts/",) + EXPECTED_P3_PREFIXES

MUST_BE_REJECTED = (
    "./src/provenance/x.py",
    "./src/hermes_second_brain/x.py",
    "./provenancex/a.py",
    "./provenance",
    "./docs/other/x.md",
    "./docs/provenancex/x.md",
    "./tests/other/x.py",
    "./tests/sbprovenancex/x.py",
    "./README.md",
    "./pyproject.toml",
)

MUST_BE_ACCEPTED = (
    "./provenance/sb_provenance/cli.py",
    "./docs/provenance/TOOL_CONTRACT.md",
    "./tests/sbprovenance/test_cli.py",
)


class PvPrefixConstantTest(unittest.TestCase):
    def test_pv_prefixes_are_exactly_the_three_decided_locations(self):
        self.assertEqual(PV_PROVENANCE_PREFIXES, EXPECTED_PV_PREFIXES)

    def test_each_pv_prefix_is_allowed(self):
        for prefix in EXPECTED_PV_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertIn(prefix, ALLOWED_NEW_PREFIXES)

    def test_every_previously_allowed_prefix_is_still_allowed(self):
        for prefix in PREVIOUSLY_ALLOWED:
            with self.subTest(prefix=prefix):
                self.assertIn(prefix, ALLOWED_NEW_PREFIXES)

    def test_allowed_prefixes_are_exactly_the_previous_ones_plus_the_pv_ones(self):
        self.assertEqual(sorted(ALLOWED_NEW_PREFIXES), sorted(PREVIOUSLY_ALLOWED + EXPECTED_PV_PREFIXES))

    def test_new_work_prefixes_are_unchanged_and_contain_no_pv_prefix(self):
        self.assertEqual(NEW_WORK_PREFIXES, EXPECTED_NEW_WORK_PREFIXES)
        for prefix in EXPECTED_PV_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertNotIn(prefix, NEW_WORK_PREFIXES)

    def test_p3_prefixes_are_unchanged_and_contain_no_pv_prefix(self):
        self.assertEqual(P3_PROCESSING_PREFIXES, EXPECTED_P3_PREFIXES)
        for prefix in EXPECTED_PV_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertNotIn(prefix, P3_PROCESSING_PREFIXES)

    def test_scripts_prefix_is_in_neither_new_work_nor_p3_nor_pv_constant(self):
        for constant in (NEW_WORK_PREFIXES, P3_PROCESSING_PREFIXES, PV_PROVENANCE_PREFIXES):
            self.assertNotIn("./scripts/", constant)


class PvPathClassificationTest(unittest.TestCase):
    def test_paths_that_must_stay_rejected(self):
        for path in MUST_BE_REJECTED:
            with self.subTest(path=path):
                self.assertFalse(path.startswith(ALLOWED_NEW_PREFIXES))

    def test_paths_that_must_be_accepted(self):
        for path in MUST_BE_ACCEPTED:
            with self.subTest(path=path):
                self.assertTrue(path.startswith(ALLOWED_NEW_PREFIXES))

    def test_each_pv_prefix_accepts_a_file_below_it(self):
        for prefix in EXPECTED_PV_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertTrue((prefix + "x.py").startswith(ALLOWED_NEW_PREFIXES))

    def test_pv_locations_are_not_accepted_by_the_p2_work_tuple_alone(self):
        for path in MUST_BE_ACCEPTED:
            with self.subTest(path=path):
                self.assertFalse(path.startswith(NEW_WORK_PREFIXES))
                self.assertFalse(path.startswith(P3_PROCESSING_PREFIXES))

    def test_repo_root_and_broad_parents_are_not_accepted(self):
        for path in ("./x.py", "./docs/x.md", "./tests/x.py", "./src/x.py", "./adapters/x.py"):
            with self.subTest(path=path):
                self.assertFalse(path.startswith(ALLOWED_NEW_PREFIXES))


class PvAllowedPrefixShapeTest(unittest.TestCase):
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

    def test_no_prefix_is_duplicated(self):
        self.assertEqual(len(ALLOWED_NEW_PREFIXES), len(set(ALLOWED_NEW_PREFIXES)))

    def test_allowed_prefixes_is_a_tuple_of_str_usable_by_startswith(self):
        self.assertIsInstance(ALLOWED_NEW_PREFIXES, tuple)
        for prefix in ALLOWED_NEW_PREFIXES:
            self.assertIsInstance(prefix, str)


if __name__ == "__main__":
    unittest.main()
