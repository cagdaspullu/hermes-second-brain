"""Helpers for the WV2-4 filesystem tests (real temp directories, real adapters). Standard library only.

No TestCase lives here, so nothing is collected twice. Every world is a fresh directory below `tempfile`.
"""

import hashlib
import os
import signal
import stat
import tempfile

from hermes_second_brain.adapters.skill_directory import FilesystemSkillDirectory, XdgProtectedLocations
from hermes_second_brain.adapters.skill_package import PackagedSkill
from hermes_second_brain.domain.errors import SecondBrainError
from hermes_second_brain.usecases.install_skill import InstallSkill, InstallSkillRequest

CANARY_TEXT = b"synthetic canary: never read, written, listed or removed\n"
OTHER_BYTES = b"---\nname: second-brain\n---\nsome other text that is not the packaged skill\n"
FIXED_IDENTITY = (4242, "0badc0de")
HANG_SECONDS = 20


class World:
    """A temp tree: `home` (HOME of the environment mapping), `dir` (the skill DIR to give) and `outside` (decoys)."""

    def __init__(self, testcase, make_dir=True):
        holder = tempfile.TemporaryDirectory(prefix="wv2fs-")
        testcase.addCleanup(self._cleanup, holder)
        self.root = os.path.realpath(holder.name)
        self.home = os.path.join(self.root, "home")
        self.dir = os.path.join(self.root, "skills")
        self.outside = os.path.join(self.root, "outside")
        for path in (self.home, self.outside) + ((self.dir,) if make_dir else ()):
            os.mkdir(path)
        self.environment = {"HOME": self.home}

    @staticmethod
    def _cleanup(holder):
        for directory, subdirectories, _ in os.walk(holder.name):
            for name in subdirectories:
                path = os.path.join(directory, name)
                if not os.path.islink(path):
                    os.chmod(path, 0o755)
        holder.cleanup()

    @property
    def subdir(self):
        return os.path.join(self.dir, "second-brain")

    @property
    def target(self):
        return os.path.join(self.subdir, "SKILL.md")

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def use_case(self, directory=None, package=None, locations=None):
        return InstallSkill(
            PackagedSkill() if package is None else package,
            XdgProtectedLocations(self.environment) if locations is None else locations,
            FilesystemSkillDirectory() if directory is None else directory,
        )

    def run(self, directory=None, dry_run=False, skill_dir=None, **kwargs):
        request = InstallSkillRequest(self.dir if skill_dir is None else skill_dir, dry_run)
        return self.use_case(directory, **kwargs).execute(request)

    def error_of(self, testcase, directory=None, dry_run=False, skill_dir=None, **kwargs):
        with testcase.assertRaises(SecondBrainError) as caught:
            self.run(directory, dry_run, skill_dir, **kwargs)
        return caught.exception


def write_file(path, data=CANARY_TEXT, mode=None):
    with open(path, "wb") as handle:
        handle.write(data)
    if mode is not None:
        os.chmod(path, mode)
    return path


def read_file(path):
    with open(path, "rb") as handle:
        return handle.read()


def snapshot(path):
    """name -> (kind, mode, mtime_ns, bytes or link text) for `path` and everything below it (lstat, never following)."""
    result = {}

    def visit(current, relative):
        info = os.lstat(current)
        if stat.S_ISLNK(info.st_mode):
            result[relative] = ("link", stat.S_IMODE(info.st_mode), info.st_mtime_ns, os.readlink(current))
        elif stat.S_ISDIR(info.st_mode):
            result[relative] = ("dir", stat.S_IMODE(info.st_mode), info.st_mtime_ns, None)
            for name in sorted(os.listdir(current)):
                visit(os.path.join(current, name), os.path.join(relative, name))
        elif stat.S_ISREG(info.st_mode):
            result[relative] = ("file", stat.S_IMODE(info.st_mode), info.st_mtime_ns, read_file(current))
        else:
            result[relative] = ("other", stat.S_IMODE(info.st_mode), info.st_mtime_ns, None)

    visit(path, ".")
    return result


def names(path):
    return sorted(os.listdir(path))


def temp_names(directory):
    return [name for name in os.listdir(directory) if name.startswith(".SKILL.md.tmp.")]


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def hermes_shaped_home(root):
    """A Hermes-like home with synthetic canary files; returns (home, [every canary file path], [every canary directory path])."""
    home = os.path.join(root, "hermes-home")
    skills = os.path.join(home, "skills")
    hub = os.path.join(skills, ".hub")
    other = os.path.join(skills, "other-skill")
    directories = [home, skills, hub, other]
    for directory in directories:
        os.mkdir(directory)
    files = [
        write_file(os.path.join(home, "config.yaml"), b"model: synthetic\n", 0o600),
        write_file(os.path.join(home, ".env"), b"SYNTHETIC_KEY=not-a-real-secret\n", 0o600),
        write_file(os.path.join(home, "auth.json"), b'{"synthetic": true}\n', 0o600),
        write_file(os.path.join(hub, "index.json"), b"{}\n", 0o644),
        write_file(os.path.join(other, "SKILL.md"), b"---\nname: other\n---\nanother skill\n", 0o644),
    ]
    return home, files, directories


class Deadline:
    """Fail instead of hanging: a FIFO read that blocks would otherwise stop the whole suite."""

    def __init__(self, seconds=HANG_SECONDS):
        self.seconds = seconds

    def __enter__(self):
        self._previous = signal.signal(signal.SIGALRM, self._expired)
        signal.alarm(self.seconds)
        return self

    def __exit__(self, *exc):
        signal.alarm(0)
        signal.signal(signal.SIGALRM, self._previous)

    @staticmethod
    def _expired(signum, frame):
        raise AssertionError("the call did not return in time (it blocked)")
