"""XdgProtectedLocations (WV2-4): the protected locations of the contract, derived from the environment mapping it is given."""

import contextlib
import io
import os
import sys
import tempfile
import unittest

from hermes_second_brain.adapters.skill_directory import XdgProtectedLocations
from hermes_second_brain.domain import skill_install as rules

APP = "second-brain"


def labels(result):
    return [label for label, _ in result]


def as_dict(result):
    return dict(result)


class DefaultLocationsTest(unittest.TestCase):
    def test_a_known_home_gives_the_three_xdg_defaults_and_the_python_environment_in_a_fixed_order(self):
        result = XdgProtectedLocations({"HOME": "/home/u"}, python_prefix="/opt/venv").protected_locations()

        self.assertEqual(
            list(result),
            [
                (rules.LABEL_INSTALL_ROOT, "/home/u/.local/share/second-brain"),
                (rules.LABEL_CONFIG_DIR, "/home/u/.config/second-brain"),
                (rules.LABEL_STATE_DIR, "/home/u/.local/state/second-brain"),
                (rules.LABEL_PYTHON_ENVIRONMENT, "/opt/venv"),
            ],
        )

    def test_absolute_xdg_variables_win_over_the_home_defaults(self):
        environment = {"HOME": "/home/u", "XDG_DATA_HOME": "/x/data", "XDG_CONFIG_HOME": "/x/config", "XDG_STATE_HOME": "/x/state"}

        result = as_dict(XdgProtectedLocations(environment, python_prefix="/opt/venv").protected_locations())

        self.assertEqual(result[rules.LABEL_INSTALL_ROOT], "/x/data/second-brain")
        self.assertEqual(result[rules.LABEL_CONFIG_DIR], "/x/config/second-brain")
        self.assertEqual(result[rules.LABEL_STATE_DIR], "/x/state/second-brain")

    def test_an_unset_empty_relative_or_nul_variable_is_ignored_like_the_installer_does(self):
        for value in ("", "relative/dir", "~/data", ".", "/x/\x00data"):
            with self.subTest(value=value):
                environment = {"HOME": "/home/u", "XDG_DATA_HOME": value, "XDG_CONFIG_HOME": value, "XDG_STATE_HOME": value}

                result = as_dict(XdgProtectedLocations(environment, python_prefix="/opt/venv").protected_locations())

                self.assertEqual(result[rules.LABEL_INSTALL_ROOT], "/home/u/.local/share/second-brain")
                self.assertEqual(result[rules.LABEL_CONFIG_DIR], "/home/u/.config/second-brain")
                self.assertEqual(result[rules.LABEL_STATE_DIR], "/home/u/.local/state/second-brain")

    def test_without_a_known_home_only_the_variables_that_are_absolute_give_an_entry(self):
        for environment in ({}, {"HOME": ""}, {"HOME": "relative"}, {"HOME": "/h\x00"}):
            with self.subTest(environment=environment):
                result = XdgProtectedLocations(environment, python_prefix="/opt/venv").protected_locations()

                self.assertEqual(labels(result), [rules.LABEL_PYTHON_ENVIRONMENT])
        mixed = {"XDG_STATE_HOME": "/x/state", "XDG_DATA_HOME": "relative"}

        result = XdgProtectedLocations(mixed, python_prefix="/opt/venv").protected_locations()

        self.assertEqual(list(result), [(rules.LABEL_STATE_DIR, "/x/state/second-brain"), (rules.LABEL_PYTHON_ENVIRONMENT, "/opt/venv")])

    def test_only_the_mapping_it_is_given_is_read_never_the_process_environment(self):
        previous = os.environ.get("HOME")
        os.environ["HOME"] = "/process/home"
        try:
            result = XdgProtectedLocations({}, python_prefix="/opt/venv").protected_locations()
        finally:
            if previous is None:
                del os.environ["HOME"]
            else:
                os.environ["HOME"] = previous

        self.assertEqual(labels(result), [rules.LABEL_PYTHON_ENVIRONMENT])

    def test_the_default_python_environment_is_the_resolved_sys_prefix(self):
        result = as_dict(XdgProtectedLocations({}).protected_locations())

        self.assertEqual(result[rules.LABEL_PYTHON_ENVIRONMENT], os.path.realpath(sys.prefix))

    def test_the_mapping_is_not_modified(self):
        environment = {"HOME": "/home/u", "XDG_DATA_HOME": "/x"}
        before = dict(environment)

        XdgProtectedLocations(environment, python_prefix="/opt/venv").protected_locations()

        self.assertEqual(environment, before)

    def test_a_value_is_never_printed(self):
        environment = {"HOME": "/home/secret-name", "XDG_DATA_HOME": "/secret-data"}
        out, err = io.StringIO(), io.StringIO()

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            XdgProtectedLocations(environment, python_prefix="/opt/venv").protected_locations()

        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))


class ResolutionTest(unittest.TestCase):
    def test_every_location_is_resolved_through_links(self):
        with tempfile.TemporaryDirectory() as holder:
            real = os.path.join(holder, "real")
            os.makedirs(os.path.join(real, "second-brain"))
            link = os.path.join(holder, "link")
            os.symlink(real, link)
            prefix_link = os.path.join(holder, "prefix-link")
            os.symlink(real, prefix_link)

            result = as_dict(XdgProtectedLocations({"XDG_DATA_HOME": link}, python_prefix=prefix_link).protected_locations())

            self.assertEqual(result[rules.LABEL_INSTALL_ROOT], os.path.join(os.path.realpath(real), "second-brain"))
            self.assertEqual(result[rules.LABEL_PYTHON_ENVIRONMENT], os.path.realpath(real))

    def test_an_entry_that_cannot_be_resolved_is_skipped_and_the_others_stay(self):
        def realpath(path):
            if path.startswith("/bad"):
                raise ValueError("embedded null byte")
            return path

        environment = {"HOME": "/home/u", "XDG_CONFIG_HOME": "/bad/config"}

        result = XdgProtectedLocations(environment, python_prefix="/opt/venv", realpath=realpath).protected_locations()

        self.assertEqual(
            labels(result), [rules.LABEL_INSTALL_ROOT, rules.LABEL_STATE_DIR, rules.LABEL_PYTHON_ENVIRONMENT]
        )

    def test_an_unexpected_error_from_the_resolver_is_not_hidden(self):
        def realpath(path):
            raise RuntimeError("a bug, not a missing home")

        with self.assertRaises(RuntimeError):
            XdgProtectedLocations({"HOME": "/home/u"}, python_prefix="/opt/venv", realpath=realpath).protected_locations()

    def test_an_os_error_while_resolving_skips_the_entry_too(self):
        def realpath(path):
            raise OSError("boom")

        result = XdgProtectedLocations({"HOME": "/home/u"}, python_prefix="/opt/venv", realpath=realpath).protected_locations()

        self.assertEqual(list(result), [])

    def test_an_empty_or_non_text_prefix_is_skipped_instead_of_resolving_to_the_working_directory(self):
        for prefix in ("", 5, b"/opt", "/opt/\x00venv"):
            with self.subTest(prefix=prefix):
                result = XdgProtectedLocations({}, python_prefix=prefix).protected_locations()

                self.assertEqual(list(result), [])


if __name__ == "__main__":
    unittest.main()
