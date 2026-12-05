"""Helpers that drive the real CLI in-process against synthetic temp trees."""

import contextlib
import io
import os
import tempfile
import unittest

from hermes_second_brain.cli import main


def run_cli(argv, environment, checks=None):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        exit_code = main(argv, checks=checks, environment=environment)
    return exit_code, stdout.getvalue(), stderr.getvalue()


class CliWorkspace(unittest.TestCase):
    """A temp directory holding a synthetic source tree, a state location and config files."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = os.path.realpath(temporary.name)
        self.source = self.make_dir("notes")
        self.write(os.path.join("notes", "a.md"), "# alpha\n\nfirst note\n")
        self.write(os.path.join("notes", "sub", "b.md"), "# beta\n")
        self.state = os.path.join(self.root, "state", "second-brain")
        self.xdg_config = self.make_dir("xdg-config")
        self.environment = {
            "XDG_CONFIG_HOME": self.xdg_config,
            "XDG_STATE_HOME": os.path.join(self.root, "xdg-state"),
        }

    def make_dir(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def write(self, relative, content):
        path = os.path.join(self.root, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def config_text(self, source=None, state=None, extra=""):
        source = self.source if source is None else source
        state = self.state if state is None else state
        return f'schema_version = 1\n[source]\nroot = "{source}"\n[state]\ndir = "{state}"\n{extra}'

    def write_config(self, text=None, name="config.toml"):
        return self.write(name, self.config_text() if text is None else text)
