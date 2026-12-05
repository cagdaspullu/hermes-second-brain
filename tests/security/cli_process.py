"""Run the real entry point (python -m hermes_second_brain) in a child process with a decoy environment."""

import os
import subprocess
import sys

from .world import BOGUS_AGENT_SOCKET_NAME, ENVIRONMENT_SECRET

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACKAGE_SOURCE_DIRECTORY = os.path.join(PROJECT_ROOT, "src")
TIMEOUT_SECONDS = 120


def decoy_environment(world):
    """A small, fully specified environment: decoys only, nothing inherited from the real one."""
    return {
        "PATH": os.defpath,
        "HOME": world.home,
        "XDG_CONFIG_HOME": os.path.join(world.base, "xdg-config"),
        "XDG_STATE_HOME": os.path.join(world.base, "xdg-state"),
        "SSH_AUTH_SOCK": os.path.join(world.home, BOGUS_AGENT_SOCKET_NAME),
        "FAKE_API_TOKEN": ENVIRONMENT_SECRET,
        "PYTHONPATH": PACKAGE_SOURCE_DIRECTORY,
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def run_cli(world, command, *arguments, json_mode=True, config=None):
    """Return (exit code, stdout, stderr) of the command run against the world."""
    argv = [command, *(["--json"] if json_mode else []), "--config", config or world.config, *arguments]
    completed = subprocess.run(
        [sys.executable, "-B", "-W", "error", "-m", "hermes_second_brain", *argv],
        env=decoy_environment(world),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="backslashreplace",
        timeout=TIMEOUT_SECONDS,
        cwd=world.base,
    )
    return completed.returncode, completed.stdout, completed.stderr
