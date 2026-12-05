"""WV2-6: pyproject.toml is exactly the PyPI-ready metadata of contract section 4 (parsed with tomllib)."""

import os
import tomllib
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PYPROJECT = os.path.join(REPO_ROOT, "pyproject.toml")
OWNER_URL = "https://github.com/cagdaspullu/hermes-second-brain"
CLASSIFIERS = [
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Natural Language :: English",
    "Programming Language :: Python :: 3",
    "Topic :: Text Processing :: Indexing",
]
EXPECTED = {
    "build-system": {"requires": ["setuptools>=77"], "build-backend": "setuptools.build_meta"},
    "project": {
        "name": "hermes-second-brain",
        "dynamic": ["version"],
        "description": "Local-first retrieval over Markdown notes with cited evidence (SQLite FTS5, standard library only).",
        "readme": {"file": "README.md", "content-type": "text/markdown"},
        "requires-python": ">=3.12",
        "license": "MIT",
        "license-files": ["LICENSE"],
        "authors": [{"name": "\u00c7a\u011fda\u015f Pullu"}],
        "keywords": ["notes", "markdown", "retrieval", "sqlite", "fts5", "second-brain"],
        "dependencies": [],
        "classifiers": CLASSIFIERS,
        "urls": {"Homepage": OWNER_URL, "Source": OWNER_URL},
        "scripts": {"second-brain": "hermes_second_brain.cli:main"},
    },
    "tool": {"setuptools": {
        "dynamic": {"version": {"attr": "hermes_second_brain.__version__"}},
        "packages": {"find": {"where": ["src"]}},
        "package-data": {"hermes_second_brain.skill_data": ["SKILL.md"]},
    }},
}
FORBIDDEN_CLASSIFIER_PREFIXES = ("Operating System", "License", "Programming Language :: Python :: 3.",
                                 "Programming Language :: Python :: 2", "Programming Language :: Python :: Implementation",
                                 "Programming Language :: Python :: 3 :: Only", "Private")


def load():
    with open(PYPROJECT, "rb") as stream:
        return tomllib.load(stream)


class PyprojectValuesTest(unittest.TestCase):
    def setUp(self):
        self.data = load()
        self.project = self.data["project"]

    def test_the_whole_document_equals_the_contract_values(self):
        self.assertEqual(self.data, EXPECTED)

    def test_every_project_key_and_value_is_pinned_one_by_one(self):
        self.assertEqual(sorted(self.project), sorted(EXPECTED["project"]))
        for key, value in EXPECTED["project"].items():
            with self.subTest(key=key):
                self.assertEqual(self.project[key], value)

    def test_build_requires_setuptools_77_or_newer_for_spdx_license_fields(self):
        self.assertEqual(self.data["build-system"]["requires"], ["setuptools>=77"])

    def test_no_runtime_dependency_and_python_312(self):
        self.assertEqual(self.project["dependencies"], [])
        self.assertEqual(self.project["requires-python"], ">=3.12")
        self.assertNotIn("optional-dependencies", self.project)

    def test_licence_is_the_spdx_string_with_the_licence_file_and_no_licence_classifier(self):
        self.assertEqual(self.project["license"], "MIT")
        self.assertEqual(self.project["license-files"], ["LICENSE"])

    def test_the_author_has_a_name_and_no_e_mail(self):
        self.assertEqual(self.project["authors"], [{"name": "\u00c7a\u011fda\u015f Pullu"}])
        self.assertNotIn("maintainers", self.project)

    def test_the_only_urls_are_the_owner_repository_and_there_is_no_issues_url(self):
        self.assertEqual(self.project["urls"], {"Homepage": OWNER_URL, "Source": OWNER_URL})
        self.assertFalse([k for k in self.project["urls"] if "issue" in k.lower() or "tracker" in k.lower()])

    def test_the_version_stays_dynamic_and_comes_from_the_package(self):
        self.assertEqual(self.project["dynamic"], ["version"])
        self.assertNotIn("version", self.project)


class PyprojectClassifierTest(unittest.TestCase):
    def setUp(self):
        self.classifiers = load()["project"]["classifiers"]

    def test_the_classifiers_are_exactly_the_five_validated_strings_in_order(self):
        self.assertEqual(self.classifiers, CLASSIFIERS)

    def test_no_classifier_has_a_forbidden_prefix(self):
        for classifier in self.classifiers:
            for prefix in FORBIDDEN_CLASSIFIER_PREFIXES:
                with self.subTest(classifier=classifier, prefix=prefix):
                    self.assertFalse(classifier.startswith(prefix))

    def test_the_status_is_at_most_alpha(self):
        status = [c for c in self.classifiers if c.startswith("Development Status")]

        self.assertEqual(status, ["Development Status :: 3 - Alpha"])

    def test_the_only_python_classifier_is_plain_python_3(self):
        self.assertEqual([c for c in self.classifiers if c.startswith("Programming Language")], ["Programming Language :: Python :: 3"])

    def test_no_classifier_is_repeated(self):
        self.assertEqual(len(set(self.classifiers)), len(self.classifiers))


class PyprojectTextTest(unittest.TestCase):
    def test_no_at_sign_anywhere_in_the_file(self):
        with open(PYPROJECT, "rb") as stream:
            self.assertNotIn(b"@", stream.read())

    def test_the_file_is_utf8_with_lf_line_ends_and_one_trailing_newline(self):
        with open(PYPROJECT, "rb") as stream:
            data = stream.read()
        data.decode("utf-8")

        self.assertNotIn(b"\r", data)
        self.assertTrue(data.endswith(b"\n") and not data.endswith(b"\n\n"))

    def test_the_skill_data_is_the_only_package_data_and_there_is_no_data_files_or_manifest_switch(self):
        setuptools = load()["tool"]["setuptools"]

        self.assertEqual(setuptools["package-data"], {"hermes_second_brain.skill_data": ["SKILL.md"]})
        for key in ("data-files", "include-package-data", "exclude-package-data"):
            with self.subTest(key=key):
                self.assertNotIn(key, setuptools)


if __name__ == "__main__":
    unittest.main()
