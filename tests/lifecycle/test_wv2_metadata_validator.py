"""WV2-6: the stdlib metadata validator of scripts/release_bundle.py (contract section 5), rule by rule.

Every rule is tested with a mutated METADATA text. The validator is NOT `twine check`: it does not render the README
(readme_renderer), does not know the PyPI classifier registry, does not apply PyPI server-side rules and uploads nothing.
Standard library only.
"""

import os
import tomllib
import unittest
from email.parser import Parser

from lifecycle.release_bundle_support import REPO_ROOT, load_script

rb = load_script()

OWNER_URL = "https://github.com/cagdaspullu/hermes-second-brain"
SUMMARY = "Local-first retrieval over Markdown notes with cited evidence (SQLite FTS5, standard library only)."
GOOD_HEADERS = (
    ("Metadata-Version", "2.4"),
    ("Name", "hermes-second-brain"),
    ("Version", "0.1.0"),
    ("Summary", SUMMARY),
    ("Author", "\u00c7a\u011fda\u015f Pullu"),
    ("License-Expression", "MIT"),
    ("Project-URL", "Homepage, " + OWNER_URL),
    ("Project-URL", "Source, " + OWNER_URL),
    ("Keywords", "notes,markdown,retrieval,sqlite,fts5,second-brain"),
    ("Classifier", "Development Status :: 3 - Alpha"),
    ("Classifier", "Environment :: Console"),
    ("Classifier", "Natural Language :: English"),
    ("Classifier", "Programming Language :: Python :: 3"),
    ("Classifier", "Topic :: Text Processing :: Indexing"),
    ("Requires-Python", ">=3.12"),
    ("Description-Content-Type", "text/markdown"),
    ("License-File", "LICENSE"),
    ("Dynamic", "license-file"),
)
GOOD_BODY = "# hermes-second-brain\n\nA description.\n"


def render(headers, body=GOOD_BODY):
    return "".join("%s: %s\n" % pair for pair in headers) + "\n" + body


def parse(headers, body=GOOD_BODY):
    return Parser().parsestr(render(headers, body))


def problems(headers=GOOD_HEADERS, body=GOOD_BODY, version="0.1.0", label="METADATA"):
    return rb.metadata_problems(parse(headers, body), label, version)


def without(name, headers=GOOD_HEADERS):
    return tuple(pair for pair in headers if pair[0] != name)


def replaced(name, value, headers=GOOD_HEADERS):
    return tuple((key, value if key == name else current) for key, current in headers)


def added(*pairs, headers=GOOD_HEADERS):
    return tuple(headers) + tuple(pairs)


def mentions(found, *fragments):
    return any(all(fragment in line for fragment in fragments) for line in found)


class GoodMetadataTest(unittest.TestCase):
    def test_the_reference_metadata_has_no_problem(self):
        self.assertEqual(problems(), [])

    def test_the_label_prefixes_every_problem(self):
        found = problems(without("Name"), label="PKG-INFO")

        self.assertTrue(found)
        self.assertTrue(all(line.startswith("PKG-INFO") for line in found), found)

    def test_the_function_takes_a_parsed_header_object_and_a_label_and_returns_a_list_of_text(self):
        found = rb.metadata_problems(parse(without("Name")), "METADATA", "0.1.0")

        self.assertIsInstance(found, list)
        self.assertTrue(all(isinstance(line, str) for line in found))


class RequiredFieldTest(unittest.TestCase):
    def test_every_required_field_is_reported_when_missing(self):
        for name in ("Metadata-Version", "Name", "Version", "Summary", "Description-Content-Type", "Requires-Python",
                     "License-Expression", "License-File"):
            with self.subTest(field=name):
                self.assertTrue(mentions(problems(without(name)), name), name)

    def test_a_repeated_single_value_field_is_reported(self):
        for name in ("Metadata-Version", "Name", "Version", "Summary", "Description-Content-Type", "Requires-Python",
                     "License-Expression"):
            value = dict(GOOD_HEADERS)[name]
            with self.subTest(field=name):
                self.assertTrue(mentions(problems(added((name, value))), name, "more than once"), name)

    def test_metadata_versions_2_1_to_2_4_are_accepted(self):
        for version in ("2.1", "2.2", "2.3", "2.4"):
            with self.subTest(version=version):
                self.assertEqual(problems(replaced("Metadata-Version", version)), [])

    def test_other_metadata_versions_are_rejected(self):
        for version in ("1.2", "2.0", "2.5", "2.10", "2.4.1", "3.0", "abc", ""):
            with self.subTest(version=version):
                self.assertTrue(mentions(problems(replaced("Metadata-Version", version)), "Metadata-Version"), version)


class IdentityTest(unittest.TestCase):
    def test_the_name_may_be_written_in_any_normalising_form(self):
        for name in ("hermes-second-brain", "Hermes_Second_Brain", "hermes.second.brain", "HERMES--SECOND__BRAIN"):
            with self.subTest(name=name):
                self.assertEqual(problems(replaced("Name", name)), [])

    def test_another_name_is_rejected(self):
        for name in ("hermes-second-brain2", "second-brain", "hermes-second", "hermes second brain"):
            with self.subTest(name=name):
                self.assertTrue(mentions(problems(replaced("Name", name)), "Name"), name)

    def test_the_version_must_equal_the_file_name_version(self):
        self.assertTrue(mentions(problems(replaced("Version", "0.1.1")), "Version", "0.1.0"))
        self.assertTrue(mentions(problems(version="0.2.0"), "Version"))
        self.assertEqual(problems(replaced("Version", "0.2.0"), version="0.2.0"), [])

    def test_the_summary_must_be_one_non_empty_line(self):
        for summary in ("", "   ", "first line\n second line"):
            with self.subTest(summary=summary):
                found = problems(replaced("Summary", summary))
                self.assertTrue(mentions(found, "Summary"), (summary, found))

    def test_a_missing_requires_python_or_a_different_one_is_rejected(self):
        for value in (">=3.9", ">=3.12,<4", ">3.12", "==3.12", ">=3.13", ""):
            with self.subTest(value=value):
                self.assertTrue(mentions(problems(replaced("Requires-Python", value)), "Requires-Python"), value)


class MalformedHeaderTest(unittest.TestCase):
    def test_a_header_line_without_a_colon_is_a_malformed_block(self):
        text = "Metadata-Version: 2.4\nName hermes-second-brain\n\nbody\n"

        found = rb.metadata_problems(Parser().parsestr(text), "METADATA", "0.1.0")

        self.assertTrue(mentions(found, "malformed"), found)


class DescriptionTest(unittest.TestCase):
    def test_the_content_type_must_be_markdown(self):
        for value in ("text/x-rst", "text/plain", "text/html", "markdown", "text/markdown; charset=ASCII",
                      "text/markdown; variant=Pandoc", "text/markdown; foo=bar", ""):
            with self.subTest(value=value):
                self.assertTrue(mentions(problems(replaced("Description-Content-Type", value)), "Description-Content-Type"), value)

    def test_markdown_with_the_usual_parameters_is_accepted(self):
        for value in ("text/markdown", "text/markdown; charset=UTF-8", "text/markdown; variant=GFM",
                      "text/markdown; charset=UTF-8; variant=CommonMark"):
            with self.subTest(value=value):
                self.assertEqual(problems(replaced("Description-Content-Type", value)), [])

    def test_an_empty_or_placeholder_description_body_is_rejected(self):
        for body in ("", "\n", "   \n\n", "UNKNOWN", "UNKNOWN\n"):
            with self.subTest(body=body):
                self.assertTrue(mentions(problems(body=body), "description"), repr(body))


class LicenceFieldTest(unittest.TestCase):
    def test_the_licence_expression_must_be_exactly_mit(self):
        for value in ("Apache-2.0", "MIT OR Apache-2.0", "mit", "MIT License", "", "GPL-3.0-only"):
            with self.subTest(value=value):
                self.assertTrue(mentions(problems(replaced("License-Expression", value)), "License-Expression"), value)

    def test_the_licence_file_header_must_name_exactly_the_licence_file(self):
        for headers in (replaced("License-File", "COPYING"), replaced("License-File", "licenses/LICENSE"),
                        added(("License-File", "NOTICE")), added(("License-File", "LICENSE"))):
            with self.subTest(headers=headers[-2:]):
                self.assertTrue(mentions(problems(headers), "License-File"))

    def test_the_old_style_license_header_is_rejected_next_to_the_expression(self):
        self.assertTrue(mentions(problems(added(("License", "MIT"))), "License header"))


class DependencyAndPersonalDataTest(unittest.TestCase):
    def test_no_requires_dist_at_all(self):
        for value in ("requests", "x; extra == 'y'"):
            with self.subTest(value=value):
                self.assertTrue(mentions(problems(added(("Requires-Dist", value))), "Requires-Dist"))

    def test_no_author_or_maintainer_e_mail_field(self):
        for name in ("Author-email", "Maintainer-email"):
            with self.subTest(field=name):
                self.assertTrue(mentions(problems(added((name, "Name Only"))), name), name)

    def test_the_author_name_may_be_there_without_an_address(self):
        self.assertEqual(problems(replaced("Author", "Another Name")), [])

    def test_an_at_sign_in_any_header_value_is_rejected(self):
        for name in ("Author", "Summary", "Keywords", "Project-URL", "Classifier", "Name"):
            with self.subTest(field=name):
                headers = added((name, "someone@example.test"))
                self.assertTrue(mentions(problems(headers), "@"), name)

    def test_the_at_sign_rule_names_the_field(self):
        self.assertTrue(mentions(problems(replaced("Author", "x@y.test")), "@", "Author"))


class ClassifierTest(unittest.TestCase):
    def classifier(self, value):
        return problems(added(("Classifier", value)))

    def test_the_allowed_set_is_the_five_validated_strings_in_order(self):
        self.assertEqual(rb.ALLOWED_CLASSIFIERS, (
            "Development Status :: 3 - Alpha", "Environment :: Console", "Natural Language :: English",
            "Programming Language :: Python :: 3", "Topic :: Text Processing :: Indexing"))
        self.assertIsInstance(rb.ALLOWED_CLASSIFIERS, tuple)

    def test_the_allowed_set_equals_the_classifiers_of_pyproject(self):
        with open(os.path.join(REPO_ROOT, "pyproject.toml"), "rb") as stream:
            declared = tomllib.load(stream)["project"]["classifiers"]

        self.assertEqual(list(rb.ALLOWED_CLASSIFIERS), declared)

    def test_every_forbidden_prefix_is_rejected_with_the_prefix_named(self):
        for value in ("Operating System :: OS Independent", "Operating System :: POSIX :: Linux",
                      "Operating System :: Totally Made Up", "License :: OSI Approved :: MIT License",
                      "Programming Language :: Python :: 3.12", "Programming Language :: Python :: 3.11",
                      "Programming Language :: Python :: 3 :: Only", "Programming Language :: Python :: 2",
                      "Programming Language :: Python :: Implementation :: CPython",
                      "Programming Language :: Python :: Free Threading", "Private :: Do Not Upload"):
            with self.subTest(value=value):
                found = self.classifier(value)
                self.assertTrue(mentions(found, value, "forbidden"), found)

    def test_any_other_classifier_is_outside_the_allowed_set(self):
        for value in ("Environment :: MacOS X", "Topic :: Software Development", "Intended Audience :: Developers",
                      "Natural Language :: Turkish", "Development Status :: 2 - Pre-Alpha", "invented"):
            with self.subTest(value=value):
                self.assertTrue(mentions(self.classifier(value), value, "allowed set"), value)

    def test_a_status_above_alpha_is_named_as_such(self):
        for value in ("Development Status :: 4 - Beta", "Development Status :: 5 - Production/Stable",
                      "Development Status :: 6 - Mature", "Development Status :: 7 - Inactive", "Development Status :: X"):
            with self.subTest(value=value):
                self.assertTrue(mentions(self.classifier(value), "Development Status", "Alpha"), value)

    def test_a_lower_status_is_not_named_as_above_alpha(self):
        for value in ("Development Status :: 1 - Planning", "Development Status :: 2 - Pre-Alpha"):
            with self.subTest(value=value):
                self.assertFalse(mentions(self.classifier(value), "above Alpha"), value)


class UrlTest(unittest.TestCase):
    def test_a_project_url_must_be_the_owner_repository(self):
        for value in ("Homepage, https://example.test/x", "Source, " + OWNER_URL + "/", "Source, " + OWNER_URL + "x",
                      "Issues, " + OWNER_URL + "/issues", "Homepage", "Docs, https://docs.example.test"):
            with self.subTest(value=value):
                self.assertTrue(mentions(problems(added(("Project-URL", value))), "Project-URL"), value)

    def test_the_label_may_only_be_homepage_or_source(self):
        self.assertTrue(mentions(problems(added(("Project-URL", "Issues, " + OWNER_URL))), "Project-URL", "label"))

    def test_other_url_headers_are_rejected(self):
        for headers in (added(("Home-page", "https://example.test")), added(("Download-URL", OWNER_URL)),
                        added(("Platform", "Linux")), added(("Supported-Platform", "linux-x86_64"))):
            with self.subTest(header=headers[-1][0]):
                self.assertTrue(mentions(problems(headers), headers[-1][0]))

    def test_home_page_equal_to_the_owner_url_is_accepted(self):
        self.assertEqual(problems(added(("Home-page", OWNER_URL))), [])

    def test_the_constant_is_the_owner_repository_of_pyproject(self):
        with open(os.path.join(REPO_ROOT, "pyproject.toml"), "rb") as stream:
            urls = tomllib.load(stream)["project"]["urls"]

        self.assertEqual(set(urls.values()), {rb.OWNER_REPOSITORY_URL})


class ScopeStatementTest(unittest.TestCase):
    def test_the_docstring_states_what_the_validator_does_not_cover(self):
        text = " ".join((rb.metadata_problems.__doc__ or "").split())

        for fragment in ("readme_renderer", "classifier registry", "server-side", "upload", "not `twine check`"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)


if __name__ == "__main__":
    unittest.main()
