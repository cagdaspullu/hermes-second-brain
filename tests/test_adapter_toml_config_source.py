import os
import tempfile
import tomllib
import unittest
from unittest import mock

from fs_helpers import PERMISSION_BYPASS_REASON, open_ignores_permission_bits
from hermes_second_brain.adapters.toml_config_source import TomlConfigSource
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError

FAKE_HOME = "/home/fake"


def fake_expanduser(path):
    return FAKE_HOME + path[1:] if path.startswith("~") else path


def homeless_expanduser(path):
    return path


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = os.path.realpath(temporary.name)

    def write(self, relative, content=b""):
        path = os.path.join(self.root, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path


def source(environment=None, expanduser=fake_expanduser):
    return TomlConfigSource(environment or {}, expanduser=expanduser)


class LocateExplicitPathTest(TempDirTestCase):
    def test_uses_the_explicit_path_and_does_not_consult_the_environment(self):
        path = self.write("c.toml")

        location = source({"SECOND_BRAIN_CONFIG": "/other.toml"}).locate(path)

        self.assertEqual(location.path, path)
        self.assertFalse(location.environment_consulted)

    def test_returns_an_explicit_path_even_when_the_file_is_missing(self):
        missing = os.path.join(self.root, "nope.toml")

        self.assertEqual(source().locate(missing).path, missing)

    def test_makes_a_relative_explicit_path_absolute_without_resolving_symlinks(self):
        target = self.write("real/c.toml")
        link = os.path.join(self.root, "link.toml")
        os.symlink(target, link)
        previous = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)

        self.assertEqual(source().locate("link.toml").path, link)

    def test_an_empty_explicit_path_is_still_explicit_and_ignores_the_environment(self):
        path = self.write("c.toml")

        location = source({"SECOND_BRAIN_CONFIG": path}).locate("")

        self.assertNotEqual(location.path, path)
        self.assertFalse(location.environment_consulted)


class LocateEnvironmentTest(TempDirTestCase):
    def test_uses_the_environment_variable_when_no_explicit_path_is_given(self):
        path = self.write("env.toml")

        location = source({"SECOND_BRAIN_CONFIG": path}).locate(None)

        self.assertEqual(location.path, path)
        self.assertTrue(location.environment_consulted)

    def test_an_empty_environment_variable_counts_as_unset(self):
        xdg = os.path.join(self.root, "xdg")
        default = self.write("xdg/second-brain/config.toml")

        location = source({"SECOND_BRAIN_CONFIG": "", "XDG_CONFIG_HOME": xdg}).locate(None)

        self.assertEqual(location.path, default)
        self.assertTrue(location.environment_consulted)

    def test_an_explicit_path_wins_over_the_environment_and_the_default(self):
        explicit = self.write("explicit.toml")
        env_path = self.write("env.toml")
        self.write("xdg/second-brain/config.toml")
        environment = {"SECOND_BRAIN_CONFIG": env_path, "XDG_CONFIG_HOME": os.path.join(self.root, "xdg")}

        self.assertEqual(source(environment).locate(explicit).path, explicit)

    def test_the_environment_variable_wins_over_the_default_file(self):
        env_path = self.write("env.toml")
        self.write("xdg/second-brain/config.toml")
        environment = {"SECOND_BRAIN_CONFIG": env_path, "XDG_CONFIG_HOME": os.path.join(self.root, "xdg")}

        self.assertEqual(source(environment).locate(None).path, env_path)


class LocateDefaultFileTest(TempDirTestCase):
    def test_finds_the_default_file_under_xdg_config_home(self):
        default = self.write("xdg/second-brain/config.toml")

        location = source({"XDG_CONFIG_HOME": os.path.join(self.root, "xdg")}).locate(None)

        self.assertEqual(location.path, default)

    def test_reports_nothing_discoverable_when_the_default_file_is_absent(self):
        location = source({"XDG_CONFIG_HOME": os.path.join(self.root, "xdg")}).locate(None)

        self.assertIsNone(location.path)
        self.assertTrue(location.environment_consulted)

    def test_falls_back_to_dot_config_under_the_home_directory(self):
        home = os.path.join(self.root, "home")
        self.write("home/.config/second-brain/config.toml")
        expand = lambda path: home + path[1:] if path.startswith("~") else path  # noqa: E731

        location = source({}, expanduser=expand).locate(None)

        self.assertEqual(location.path, os.path.join(home, ".config/second-brain/config.toml"))

    def test_ignores_a_relative_xdg_config_home(self):
        self.write("rel/second-brain/config.toml")
        previous = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)

        location = source({"XDG_CONFIG_HOME": "rel"}).locate(None)

        self.assertIsNone(location.path)

    def test_an_unresolvable_home_means_no_default_file_is_discoverable(self):
        location = source({}, expanduser=homeless_expanduser).locate(None)

        self.assertIsNone(location.path)

    def test_a_default_path_that_exists_but_is_not_a_file_is_still_located_so_reading_fails_closed(self):
        directory = os.path.join(self.root, "xdg", "second-brain", "config.toml")
        os.makedirs(directory)

        location = source({"XDG_CONFIG_HOME": os.path.join(self.root, "xdg")}).locate(None)

        self.assertEqual(location.path, directory)


class DefaultStateDirTest(TempDirTestCase):
    def test_uses_xdg_state_home_when_it_is_absolute(self):
        self.assertEqual(source({"XDG_STATE_HOME": "/xs"}).default_state_dir(), "/xs/second-brain")

    def test_falls_back_to_local_state_under_the_home_directory(self):
        self.assertEqual(source({}).default_state_dir(), "/home/fake/.local/state/second-brain")

    def test_ignores_a_relative_or_empty_xdg_state_home(self):
        for value in ("rel", ""):
            with self.subTest(value=value):
                self.assertEqual(
                    source({"XDG_STATE_HOME": value}).default_state_dir(), "/home/fake/.local/state/second-brain"
                )

    def test_is_none_when_the_home_directory_cannot_be_resolved(self):
        self.assertIsNone(source({}, expanduser=homeless_expanduser).default_state_dir())


class ReadTest(TempDirTestCase):
    def assert_invalid(self, path, fragment):
        with self.assertRaises(SecondBrainError) as caught:
            source().read(path)
        self.assertIs(caught.exception.code, ErrorCode.CONFIG_INVALID)
        self.assertIn(fragment, caught.exception.message)
        return caught.exception.message

    def test_returns_the_parsed_mapping(self):
        path = self.write("c.toml", 'schema_version = 1\n[source]\nroot = "/n"\n')

        self.assertEqual(source().read(path), {"schema_version": 1, "source": {"root": "/n"}})

    def test_a_missing_file_is_config_invalid(self):
        self.assert_invalid(os.path.join(self.root, "missing.toml"), "not found")

    def test_a_named_pipe_is_config_invalid_instead_of_blocking(self):
        pipe = os.path.join(self.root, "pipe.toml")
        os.mkfifo(pipe)

        self.assert_invalid(pipe, "not a regular file")

    def test_a_directory_is_config_invalid(self):
        self.assert_invalid(self.root, "could not be read")

    def test_invalid_toml_is_config_invalid_with_a_line_and_no_file_content(self):
        path = self.write("c.toml", 'schema_version = 1\nsecret = "SUPERSECRETVALUE" garbage\n')

        message = self.assert_invalid(path, "not valid TOML")

        self.assertIn("line 2", message)
        self.assertNotIn("SUPERSECRETVALUE", message)

    def test_takes_the_error_position_from_attributes_when_the_interpreter_provides_them(self):
        class PositionedError(tomllib.TOMLDecodeError):
            lineno = 7
            colno = 3

            def __init__(self, message):
                # Skip TOMLDecodeError.__init__: CPython 3.14 deprecates its free-form arguments.
                ValueError.__init__(self, message)

        path = self.write("c.toml", "schema_version = 1\n")

        with mock.patch("tomllib.load", side_effect=PositionedError("message without a position")):
            message = self.assert_invalid(path, "not valid TOML")

        self.assertIn("line 7, column 3", message)

    def test_non_utf8_content_is_config_invalid(self):
        path = self.write("c.toml", b'key = "\xff\xfe"\n')

        self.assert_invalid(path, "not valid UTF-8")

    @unittest.skipIf(open_ignores_permission_bits(), PERMISSION_BYPASS_REASON)
    def test_an_unreadable_file_is_config_invalid(self):
        path = self.write("c.toml", "schema_version = 1\n")
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o600)

        self.assert_invalid(path, "could not be read")


if __name__ == "__main__":
    unittest.main()
