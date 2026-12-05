"""The one decision that skips tests needing real pip or an offline wheel build (P2 HOSTL-FIX2, D-TC-1.4).

It reads installed versions only (importlib.metadata); it never starts a build and never reads a build's failure.
"""

import io
import unittest
from importlib.metadata import PackageNotFoundError

from lifecycle import toolchain_support as toolchain

COMPLETE = {"pip": "24.0", "setuptools": "79.0.1", "wheel": "0.46.3"}


def versions(**changes):
    return {**COMPLETE, **changes}


class ToolchainGapsTest(unittest.TestCase):
    def test_a_complete_toolchain_has_no_gap(self):
        self.assertEqual(toolchain.toolchain_gaps(versions=COMPLETE), [])

    def test_a_missing_or_old_pip_is_a_gap_that_names_pip(self):
        for pip in (None, "22.2.2"):
            with self.subTest(pip=pip):
                (gap,) = toolchain.toolchain_gaps(versions=versions(pip=pip))

                self.assertIn("pip >=22.3", gap)

    def test_a_missing_or_old_setuptools_is_a_gap_that_names_setuptools(self):
        for setuptools in (None, "76.9.9"):
            with self.subTest(setuptools=setuptools):
                (gap,) = toolchain.toolchain_gaps(versions=versions(setuptools=setuptools))

                self.assertIn("setuptools >=77", gap)

    def test_setuptools_77_needs_no_wheel_and_an_older_setuptools_is_a_gap_even_with_one(self):
        self.assertEqual(toolchain.toolchain_gaps(versions=versions(setuptools="77.0", wheel=None)), [])
        self.assertEqual(len(toolchain.toolchain_gaps(versions=versions(setuptools="76.1", wheel="0.46.3"))), 1)
        self.assertEqual(len(toolchain.toolchain_gaps(versions=versions(setuptools="69.0", wheel="0.42.0"))), 1)

    def test_a_component_a_test_does_not_need_is_not_a_gap(self):
        self.assertEqual(toolchain.toolchain_gaps(setuptools=False, versions=versions(setuptools=None, wheel=None)), [])
        self.assertEqual(toolchain.toolchain_gaps(pip=False, versions=versions(pip=None)), [])

    def test_both_gaps_are_listed_together(self):
        self.assertEqual(len(toolchain.toolchain_gaps(versions=versions(pip=None, setuptools=None))), 2)

    def test_versions_come_from_the_metadata_lookup_and_an_absent_distribution_is_none(self):
        def lookup(name):
            if name == "pip":
                return "24.0"
            raise PackageNotFoundError(name)

        self.assertEqual(toolchain.installed_versions(lookup), {"pip": "24.0", "setuptools": None, "wheel": None})


class RequireToolchainTest(unittest.TestCase):
    def test_it_returns_quietly_when_the_toolchain_is_complete(self):
        self.assertIsNone(toolchain.require_toolchain(versions=COMPLETE))

    def test_it_skips_with_a_reason_that_names_every_missing_component(self):
        with self.assertRaises(unittest.SkipTest) as caught:
            toolchain.require_toolchain(versions=versions(pip=None, setuptools=None))

        reason = str(caught.exception)
        self.assertIn("pip >=22.3", reason)
        self.assertIn("setuptools >=77", reason)

    def test_the_skip_reason_has_no_quote_character_the_unittest_line_parser_could_not_read(self):
        with self.assertRaises(unittest.SkipTest) as caught:
            toolchain.require_toolchain(versions=versions(pip=None, setuptools=None))

        self.assertNotRegex(str(caught.exception), r"['\"]")

    def test_a_test_that_only_needs_pip_is_not_skipped_for_a_missing_setuptools(self):
        self.assertIsNone(toolchain.require_toolchain(setuptools=False, versions=versions(setuptools=None)))

    def test_with_a_complete_toolchain_a_failing_build_still_fails_the_test_and_is_never_a_skip(self):
        class BuildFails(unittest.TestCase):
            def test_build(self):
                toolchain.require_toolchain(versions=COMPLETE)
                raise AssertionError("offline wheel build failed")

        outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(BuildFails))

        self.assertEqual((len(outcome.failures), len(outcome.skipped)), (1, 0))

    def test_without_the_toolchain_the_same_test_is_a_skip_decided_before_any_build_starts(self):
        started = []

        class NoToolchain(unittest.TestCase):
            def test_build(self):
                toolchain.require_toolchain(versions=versions(setuptools=None))
                started.append("build")

        outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(NoToolchain))

        self.assertEqual((len(outcome.failures), len(outcome.skipped), started), (0, 1, []))


if __name__ == "__main__":
    unittest.main()
