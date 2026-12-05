"""inventory: the `pyproject` block of the result (contract 5) on synthetic trees."""

import json
import os
import tempfile
import unittest

from sb_provenance import inventory
from sbprovenance.tree_support import write

FULL = (
    "[build-system]\n"
    'requires = ["setuptools>=61", "wheel"]\n'
    'build-backend = "setuptools.build_meta"\n'
    "\n"
    "[project]\n"
    'name = "demo-pkg"\n'
    'version = "1.2.3"\n'
    'requires-python = ">=3.11"\n'
    "dependencies = []\n"
    "\n"
    "[project.optional-dependencies]\n"
    'test = ["alpha"]\n'
    'docs = ["beta"]\n'
    "\n"
    "[tool.setuptools.packages.find]\n"
    'where = ["src"]\n'
)


class PyprojectBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = os.path.join(os.path.realpath(self._tmp.name), "subject")
        os.makedirs(self.root)

    def result(self):
        return inventory.build_parts(self.root, None, search_path=[])[0]

    def with_pyproject(self, text):
        write(self.root, "pyproject.toml", text.encode("utf-8"))
        return self.result()


class PyprojectValuesTests(PyprojectBase):
    def test_values_are_read(self):
        found = self.with_pyproject(FULL)["pyproject"]
        self.assertEqual(found["project"]["name"], "demo-pkg")
        self.assertEqual(found["project"]["version"], "1.2.3")
        self.assertEqual(found["project"]["requires-python"], ">=3.11")
        self.assertEqual(found["build-system"]["requires"], ["setuptools>=61", "wheel"])
        self.assertEqual(found["build-system"]["build-backend"], "setuptools.build_meta")
        self.assertEqual(found["tool.setuptools.packages.find.where"], ["src"])

    def test_empty_dependencies_are_an_empty_list(self):
        found = self.with_pyproject(FULL)["pyproject"]
        self.assertEqual(found["project"]["dependencies"], [])

    def test_non_empty_dependencies_are_listed_in_file_order(self):
        text = FULL.replace("dependencies = []", 'dependencies = ["zeta>=1", "alpha"]')
        found = self.with_pyproject(text)["pyproject"]
        self.assertEqual(found["project"]["dependencies"], ["zeta>=1", "alpha"])

    def test_absent_dependencies_are_null_not_empty(self):
        found = self.with_pyproject('[project]\nname = "x"\n')["pyproject"]
        self.assertIsNone(found["project"]["dependencies"])
        self.assertIsNone(found["project"]["version"])
        self.assertIsNone(found["project"]["requires-python"])

    def test_optional_dependency_names_only_sorted(self):
        found = self.with_pyproject(FULL)["pyproject"]
        self.assertEqual(found["project"]["optional-dependencies"], ["docs", "test"])
        self.assertNotIn("alpha", json.dumps(found))
        self.assertNotIn("beta", json.dumps(found))

    def test_absent_optional_dependencies_are_null(self):
        found = self.with_pyproject('[project]\nname = "x"\n')["pyproject"]
        self.assertIsNone(found["project"]["optional-dependencies"])

    def test_dynamic_fields_are_listed_sorted(self):
        found = self.with_pyproject('[project]\nname = "x"\ndynamic = ["version", "readme"]\n')["pyproject"]
        self.assertEqual(found["project"]["dynamic"], ["readme", "version"])
        self.assertIsNone(found["project"]["version"])

    def test_missing_tables_give_nulls(self):
        found = self.with_pyproject("")["pyproject"]
        self.assertEqual(found["project"]["name"], None)
        self.assertEqual(found["build-system"], {"requires": None, "build-backend": None})
        self.assertIsNone(found["tool.setuptools.packages.find.where"])

    def test_result_is_plain_json_even_for_odd_toml_values(self):
        text = '[project]\nname = "x"\nversion = 2024-01-01\nrequires-python = 3\ndependencies = "no"\n'
        found = self.with_pyproject(text)["pyproject"]
        self.assertEqual(json.loads(json.dumps(found)), found)
        self.assertIsNone(found["project"]["version"])
        self.assertIsNone(found["project"]["requires-python"])
        self.assertIsNone(found["project"]["dependencies"])
        self.assertEqual(found["type_problems"], ["project.dependencies", "project.requires-python", "project.version"])

    def test_no_type_problems_for_a_clean_file(self):
        self.assertEqual(self.with_pyproject(FULL)["pyproject"]["type_problems"], [])


class LicenceFlagTests(PyprojectBase):
    def flags(self, text):
        return self.with_pyproject(text)["pyproject"]["license_fields"]

    def test_none_present(self):
        self.assertEqual(self.flags(FULL), {"license": False, "license-files": False, "classifiers-mentioning-license": False})

    def test_license_field_string_and_table(self):
        self.assertTrue(self.flags('[project]\nname = "x"\nlicense = "Other"\n')["license"])
        self.assertTrue(self.flags('[project]\nname = "x"\nlicense = { text = "Other" }\n')["license"])
        self.assertTrue(self.flags('[project]\nname = "x"\nlicense = {}\n')["license"])

    def test_license_files_flag(self):
        flags = self.flags('[project]\nname = "x"\nlicense-files = ["A*"]\n')
        self.assertEqual((flags["license"], flags["license-files"]), (False, True))

    def test_classifier_mentioning_license(self):
        text = '[project]\nname = "x"\nclassifiers = ["Topic :: Utilities", "License :: Other/Proprietary License"]\n'
        self.assertTrue(self.flags(text)["classifiers-mentioning-license"])
        self.assertFalse(self.flags('[project]\nname = "x"\nclassifiers = ["Topic :: Utilities"]\n')["classifiers-mentioning-license"])

    def test_the_licence_value_itself_is_never_copied(self):
        marker = "Marker" + "Value"
        found = self.with_pyproject('[project]\nname = "x"\nlicense = "%s"\n' % marker)["pyproject"]
        self.assertNotIn(marker, json.dumps(found))


class PyprojectProblemTests(PyprojectBase):
    def test_missing_pyproject_is_reported_not_a_crash(self):
        result = self.result()
        self.assertIsNone(result["pyproject"])
        self.assertEqual(result["pyproject_problem"], "missing")

    def test_invalid_toml_is_reported_with_the_class_name_only(self):
        result = self.with_pyproject('[project\nname = "secret-looking-text"\n')
        self.assertIsNone(result["pyproject"])
        self.assertEqual(result["pyproject_problem"], "TOMLDecodeError")
        self.assertNotIn("secret-looking-text", json.dumps(result))

    def test_not_utf8_is_reported(self):
        write(self.root, "pyproject.toml", b'[project]\nname = "\xff\xfe"\n')
        result = self.result()
        self.assertIsNone(result["pyproject"])
        self.assertEqual(result["pyproject_problem"], "not UTF-8")

    def test_symlink_pyproject_is_not_followed(self):
        write(self.root, "real.toml", FULL.encode("utf-8"))
        os.symlink("real.toml", os.path.join(self.root, "pyproject.toml"))
        result = self.result()
        self.assertIsNone(result["pyproject"])
        self.assertEqual(result["pyproject_problem"], "symlink")

    def test_directory_named_pyproject_is_missing(self):
        os.makedirs(os.path.join(self.root, "pyproject.toml"))
        self.assertEqual(self.result()["pyproject_problem"], "missing")

    def test_too_large_pyproject_is_reported(self):
        write(self.root, "pyproject.toml", b"#" * (2 * 1024 * 1024 + 1))
        result = self.result()
        self.assertIsNone(result["pyproject"])
        self.assertEqual(result["pyproject_problem"], "too large")

    def test_problem_key_only_when_the_block_is_null(self):
        self.assertNotIn("pyproject_problem", self.with_pyproject(FULL))

    def test_pyproject_elsewhere_than_the_root_is_ignored(self):
        write(self.root, "sub/pyproject.toml", FULL.encode("utf-8"))
        self.assertEqual(self.result()["pyproject_problem"], "missing")


if __name__ == "__main__":
    unittest.main()
