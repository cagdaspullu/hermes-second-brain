"""inventory: the interpreter-dependent `environment` block (contract 5) over an explicit temporary search path.

Fake `*.dist-info/METADATA` files are written here; nothing real is installed or read, and nothing that looks
like licence text is stored.
"""

import json
import os
import sys
import tempfile
import unittest

from sb_provenance import inventory
from sbprovenance.tree_support import snapshot, write

KEYS = ["build_tools", "distributions", "import_classification", "interpreter", "vendored_distributions"]
NOT_READ = "not read by this tool"


def fake_dist(directory, name, version, headers=(), egg=False, folder=None):
    """<name>-<version>.dist-info/METADATA (or .egg-info/PKG-INFO) with the given extra header lines."""
    suffix = ".egg-info" if egg else ".dist-info"
    folder = folder or "%s-%s%s" % (name.replace("-", "_"), version, suffix)
    lines = ["Metadata-Version: 2.1", "Name: " + name, "Version: " + version] + list(headers)
    write(directory, folder + "/" + ("PKG-INFO" if egg else "METADATA"), ("\n".join(lines) + "\n\nbody\n").encode("utf-8"))


class EnvBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.site = os.path.join(self.base, "site")
        os.makedirs(self.site)
        self.root = os.path.join(self.base, "subject")
        os.makedirs(self.root)

    def environment(self, search_path=None):
        path = [self.site] if search_path is None else search_path
        return inventory.build_parts(self.root, None, search_path=path)[1]

    def dists(self, **kwargs):
        return {entry["name"]: entry for entry in self.environment(**kwargs)["distributions"]}


class DistributionTests(EnvBase):
    def test_environment_keys_exactly(self):
        self.assertEqual(sorted(self.environment()), KEYS)

    def test_license_license_expression_and_classifiers_are_read_from_metadata(self):
        fake_dist(self.site, "alpha", "1.0", ["License: Other Terms", "License-Expression: LicenseRef-Alpha",
                                              "Classifier: Topic :: Utilities", "Classifier: License :: Other/Proprietary License",
                                              "Classifier: License :: Free For Home Use"])
        found = self.dists()["alpha"]
        self.assertEqual(found, {
            "name": "alpha", "version": "1.0", "license": "Other Terms", "license_expression": "LicenseRef-Alpha",
            "license_classifiers": ["License :: Other/Proprietary License", "License :: Free For Home Use"],
        })

    def test_absent_licence_is_null_never_guessed(self):
        fake_dist(self.site, "beta", "2.0")
        found = self.dists()["beta"]
        self.assertIsNone(found["license"])
        self.assertIsNone(found["license_expression"])
        self.assertEqual(found["license_classifiers"], [])

    def test_a_value_that_says_unknown_is_kept_as_read(self):
        fake_dist(self.site, "gamma", "3.0", ["License: UNKNOWN"])
        self.assertEqual(self.dists()["gamma"]["license"], "UNKNOWN")

    def test_a_long_multi_line_licence_value_is_collapsed_and_cut(self):
        body = "\n".join("        " + "word" for _ in range(200))
        fake_dist(self.site, "delta", "4.0", ["License: first line", body])
        found = self.dists()["delta"]["license"]
        self.assertTrue(found.startswith("first line word word"))
        self.assertIn("...[len=", found)
        self.assertNotIn("\n", found)
        self.assertLess(len(found), 230)

    def test_every_distribution_is_listed_sorted_by_name_then_version(self):
        for name, version in (("Zeta", "1"), ("alpha", "2"), ("alpha", "1"), ("beta", "1")):
            fake_dist(self.site, name, version)
        listed = [(entry["name"], entry["version"]) for entry in self.environment()["distributions"]]
        self.assertEqual(listed, [("alpha", "1"), ("alpha", "2"), ("beta", "1"), ("Zeta", "1")])

    def test_the_same_directory_given_twice_does_not_duplicate_entries(self):
        fake_dist(self.site, "alpha", "1.0")
        listed = self.environment([self.site, self.site])["distributions"]
        self.assertEqual(len(listed), 1)

    def test_only_the_given_search_path_is_read(self):
        fake_dist(self.site, "alpha", "1.0")
        self.assertEqual(self.environment([])["distributions"], [])

    def test_distribution_without_a_name_header_is_listed_with_null_name(self):
        write(self.site, "odd-1.0.dist-info/METADATA", b"Version: 1.0\n")
        found = self.environment()["distributions"]
        self.assertEqual([entry["name"] for entry in found], [None])

    def test_default_search_path_is_the_running_interpreters(self):
        found = inventory.build_parts(self.root, None)[1]
        self.assertEqual(sorted(found), KEYS)
        names = {entry["name"] for entry in found["distributions"]}
        self.assertTrue(names)  # the sandbox has at least pip
        self.assertEqual(json.loads(json.dumps(found)), found)

    def test_the_search_leaves_the_fixture_untouched(self):
        fake_dist(self.site, "alpha", "1.0")
        before = snapshot(self.base)
        self.environment()
        self.assertEqual(snapshot(self.base), before)


class InterpreterTests(EnvBase):
    def test_interpreter_is_recorded_without_a_guessed_licence(self):
        found = self.environment()["interpreter"]
        triple = "%d.%d.%d" % tuple(sys.version_info[:3])
        self.assertEqual(found, {"implementation": sys.implementation.name, "version": triple, "license": NOT_READ})


class BuildToolTests(EnvBase):
    def test_found_and_not_installed(self):
        fake_dist(self.site, "setuptools", "70.0", ["License: Tool Licence Text"])
        fake_dist(self.site, "pip", "24.0", ["License-Expression: LicenseRef-Pip"])
        fake_dist(self.site, "unrelated", "1.0")
        tools = self.environment()["build_tools"]
        self.assertEqual(sorted(tools), ["found", "not_installed"])
        self.assertEqual([entry["name"] for entry in tools["found"]], ["pip", "setuptools"])
        self.assertEqual(tools["found"][1]["license"], "Tool Licence Text")
        self.assertEqual(tools["found"][0]["license_expression"], "LicenseRef-Pip")
        self.assertEqual(tools["not_installed"], ["wheel"])

    def test_nothing_installed(self):
        self.assertEqual(self.environment()["build_tools"], {"found": [], "not_installed": ["pip", "setuptools", "wheel"]})

    def test_all_three_found(self):
        for name in ("wheel", "setuptools", "pip"):
            fake_dist(self.site, name, "1.0")
        tools = self.environment()["build_tools"]
        self.assertEqual([entry["name"] for entry in tools["found"]], ["pip", "setuptools", "wheel"])
        self.assertEqual(tools["not_installed"], [])

    def test_name_match_ignores_case_and_underscores(self):
        fake_dist(self.site, "SetupTools", "1.0", folder="SetupTools-1.0.dist-info")
        self.assertEqual([entry["name"] for entry in self.environment()["build_tools"]["found"]], ["SetupTools"])

    def test_a_package_that_merely_contains_the_name_is_not_a_build_tool(self):
        fake_dist(self.site, "pip-tools", "1.0")
        fake_dist(self.site, "setuptools-scm", "1.0")
        self.assertEqual(self.environment()["build_tools"]["found"], [])


class VendoredTests(EnvBase):
    def test_distributions_under_the_installed_setuptools_directory(self):
        write(self.site, "setuptools/__init__.py", b"")
        fake_dist(os.path.join(self.site, "setuptools", "_vendor"), "vend", "1.0", ["License: Vendored Terms"])
        fake_dist(os.path.join(self.site, "setuptools", "_vendor"), "vend2", "2.0", egg=True)
        fake_dist(os.path.join(self.site, "setuptools", "extern", "deep"), "vend3", "3.0", ["License-Expression: LicenseRef-V3"])
        found = self.environment()["vendored_distributions"]
        self.assertEqual([(e["name"], e["version"]) for e in found], [("vend", "1.0"), ("vend2", "2.0"), ("vend3", "3.0")])
        self.assertEqual(found[0], {
            "name": "vend", "version": "1.0", "license": "Vendored Terms", "license_expression": None,
            "license_classifiers": [], "location": "setuptools/_vendor",
        })
        self.assertEqual(found[2]["location"], "setuptools/extern/deep")
        self.assertEqual(found[2]["license_expression"], "LicenseRef-V3")

    def test_an_egg_info_directory_alone_in_its_folder_is_found(self):
        write(self.site, "setuptools/__init__.py", b"")
        fake_dist(os.path.join(self.site, "setuptools", "extra"), "eggy", "4.0", ["License: Egg Terms"], egg=True)
        found = self.environment()["vendored_distributions"]
        self.assertEqual(found, [{
            "name": "eggy", "version": "4.0", "license": "Egg Terms", "license_expression": None,
            "license_classifiers": [], "location": "setuptools/extra",
        }])

    def test_vendored_ones_are_not_in_the_top_level_distribution_list(self):
        write(self.site, "setuptools/__init__.py", b"")
        fake_dist(os.path.join(self.site, "setuptools", "_vendor"), "vend", "1.0")
        self.assertNotIn("vend", self.dists())

    def test_absent_licence_of_a_vendored_distribution_is_null(self):
        write(self.site, "setuptools/__init__.py", b"")
        fake_dist(os.path.join(self.site, "setuptools", "_vendor"), "vend", "1.0")
        self.assertIsNone(self.environment()["vendored_distributions"][0]["license"])

    def test_no_setuptools_directory_gives_an_empty_list(self):
        fake_dist(os.path.join(self.base, "elsewhere", "_vendor"), "vend", "1.0")
        self.assertEqual(self.environment()["vendored_distributions"], [])

    def test_the_setuptools_package_is_not_imported(self):
        write(self.site, "setuptools/__init__.py", b"raise RuntimeError('imported')\n")
        before = set(sys.modules)
        self.environment()
        self.assertNotIn("setuptools", set(sys.modules) - before)

    def test_a_symlink_named_like_a_metadata_directory_is_not_read(self):
        write(self.site, "setuptools/__init__.py", b"")
        fake_dist(os.path.join(self.base, "outside"), "vend", "1.0")
        os.symlink(os.path.join(self.base, "outside", "vend-1.0.dist-info"), os.path.join(self.site, "setuptools", "vend-1.0.dist-info"))
        self.assertEqual(self.environment()["vendored_distributions"], [])

    def test_a_symlinked_directory_under_setuptools_is_not_followed(self):
        write(self.site, "setuptools/__init__.py", b"")
        fake_dist(os.path.join(self.base, "outside"), "vend", "1.0")
        os.symlink(os.path.join(self.base, "outside"), os.path.join(self.site, "setuptools", "linked"))
        self.assertEqual(self.environment()["vendored_distributions"], [])

    def test_the_real_interpreter_environment_is_readable(self):
        found = inventory.build_parts(self.root, None)[1]
        for entry in found["vendored_distributions"]:
            self.assertTrue(entry["location"].startswith("setuptools/"))
        self.assertNotIn(self.base, json.dumps(found))


class EnvironmentStaysOutOfTheResultTests(EnvBase):
    def test_no_environment_key_leaks_into_result(self):
        fake_dist(self.site, "alpha", "1.0")
        result = inventory.build_parts(self.root, None, search_path=[self.site])[0]
        for key in KEYS:
            self.assertNotIn(key, result)
        self.assertNotIn("alpha", json.dumps(result))

    def test_result_does_not_change_with_the_installed_distributions(self):
        first = inventory.build_parts(self.root, None, search_path=[])[0]
        fake_dist(self.site, "alpha", "1.0")
        self.assertEqual(inventory.build_parts(self.root, None, search_path=[self.site])[0], first)


class HeaderTextTests(unittest.TestCase):
    def test_none_stays_none_and_short_text_is_collapsed(self):
        self.assertIsNone(inventory.header_text(None))
        self.assertEqual(inventory.header_text("  a \n   b\t c "), "a b c")
        self.assertEqual(inventory.header_text(""), "")

    def test_cut_at_the_limit_with_the_full_length(self):
        text = "x" * 201
        self.assertEqual(inventory.header_text(text), "x" * 200 + "...[len=201]")
        self.assertEqual(inventory.header_text("x" * 200), "x" * 200)


if __name__ == "__main__":
    unittest.main()
