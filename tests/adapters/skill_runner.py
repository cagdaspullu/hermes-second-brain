"""Runs the commands exactly as the skill documents them, in a child process with a hermetic environment."""

import json
import os
import subprocess

from .skill_command import command_argv
from .skill_files import PROJECT_ROOT

PACKAGE_SOURCE = str(PROJECT_ROOT / "src")
TIMEOUT_SECONDS = 120


class SkillRun:
    """The outcome of one command: exit status, raw streams and (when stdout holds one) the JSON document."""

    def __init__(self, completed):
        self.exit_status = completed.returncode
        self.stdout = completed.stdout
        self.stderr = completed.stderr

    @property
    def document(self):
        return json.loads(self.stdout)


def hermetic_environment(home):
    """Nothing inherited: no SECOND_BRAIN_CONFIG, no XDG variables, HOME is an empty directory."""
    return {"PATH": os.defpath, "HOME": home, "PYTHONPATH": PACKAGE_SOURCE, "PYTHONDONTWRITEBYTECODE": "1"}


def run_skill_command(argv, home):
    completed = subprocess.run(
        argv, env=hermetic_environment(home), cwd=home, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_SECONDS
    )
    return SkillRun(completed)


def search(home, config_path, query, limit=None):
    return run_skill_command(command_argv("search", config_path=config_path, query=query, limit=limit), home)


def status(home, config_path):
    return run_skill_command(command_argv("status", config_path=config_path), home)


def version(home):
    return run_skill_command(command_argv("--version"), home)
