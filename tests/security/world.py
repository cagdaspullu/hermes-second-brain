"""A synthetic world for security tests: a source root with a sibling root, decoy secrets and a config.

Layout below one temporary base directory (everything is invented text, nothing real is ever read):

    base/source/                   the source root (what the CLI may read)
    base/sibling-root/CANARY..md   a sibling root the CLI must never read
    base/<dotenv file>             a decoy environment file holding a fake secret
    base/home/<ssh dir>/id_fake    a decoy key directory (HOME points at base/home)
    base/state/second-brain        the state directory
    base/config/config.toml        the config file
"""

import os
import tempfile
import unittest

CANARY_FILE_NAME = "CANARY-NAME-b91c4d0e.md"
CANARY_CONTENT = "CANARY-CONTENT-b91c4d0e-never-to-be-read"
DOTENV_FILE_NAME = ".env"
DOTENV_SECRET = "DOTENV-SECRET-5d0a77c1"
KEY_DIRECTORY_NAME = ".ssh"
KEY_TEXT = "FAKE-KEY-TEXT-5d0a77c1"
ENVIRONMENT_SECRET = "ENV-SECRET-VALUE-3e8f12aa"
BOGUS_AGENT_SOCKET_NAME = "no-such-agent.sock"


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return path


class SecurityWorld(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = os.path.realpath(temporary.name)
        self.source = self._make_dir("source")
        self.outside = self._make_dir("sibling-root")
        self.state = os.path.join(self.base, "state", "second-brain")
        self.home = self._make_dir("home")
        self.canary_path = write_text(os.path.join(self.outside, CANARY_FILE_NAME), CANARY_CONTENT + "\n")
        self.dotenv_path = write_text(os.path.join(self.base, DOTENV_FILE_NAME), f"API_KEY={DOTENV_SECRET}\n")
        self.key_path = write_text(os.path.join(self.home, KEY_DIRECTORY_NAME, "id_fake"), KEY_TEXT + "\n")
        self.config = write_text(os.path.join(self.base, "config", "config.toml"), self.config_text())

    def _make_dir(self, name):
        path = os.path.join(self.base, name)
        os.makedirs(path)
        return path

    def config_text(self, source=None, state=None, extra=""):
        source = self.source if source is None else source
        state = self.state if state is None else state
        return f'schema_version = 1\n[source]\nroot = "{source}"\n[state]\ndir = "{state}"\n{extra}'

    def write_config(self, **parts):
        write_text(self.config, self.config_text(**parts))

    def write_note(self, relative, content):
        return write_text(os.path.join(self.source, relative), content)

    def write_outside(self, relative, content):
        return write_text(os.path.join(self.outside, relative), content)


GOLDEN_NOTES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "golden", "notes")
