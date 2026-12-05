"""Run the CLI commands in a fresh interpreter with an audit hook installed FIRST; print the event log.

This file is executed as a script (sys.executable audit_tripwire.py ...), never imported: audit hooks
cannot be removed, so a throw-away interpreter keeps the hook out of the test runner. It is a regression
tripwire, not proof (see audit_policy.py for what the hook cannot see).

Standard output is one JSON document: {"events": [...], "runs": [{"argv", "exit", "stdout", "stderr"}]}.

--inject adds ONE deliberate offence so the tests can prove the tripwire is not vacuous. The offence
lives in this test script, never in src/:
  open             read the canary file by absolute path
  write            create a file inside the source root
  socket           create a socket and connect it to the agent socket path in the environment
  subprocess       start a child process
  follow-symlink   make the scanner follow symlinks (drops O_NOFOLLOW, reports links as files/dirs)
  read-canary      make every note read return the canary content
"""

import sys

EVENTS = []
_RECORDED_PREFIXES = (
    "os.", "shutil.", "socket.", "subprocess.", "ctypes.", "urllib.", "http.", "ftplib.", "smtplib.",
    "xmlrpc.", "pty.", "tempfile.", "sqlite3.connect",
)
_RECORDED_ARGUMENT_COUNT = 4


def _plain(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "surrogateescape")
    return value if value is None or isinstance(value, (str, int)) else repr(type(value))


def _record(event, arguments):
    if event == "open" or event.startswith(_RECORDED_PREFIXES):
        EVENTS.append({"event": event, "args": [_plain(item) for item in arguments[:_RECORDED_ARGUMENT_COUNT]]})


sys.addaudithook(_record)

import argparse  # noqa: E402  (deliberately after the hook, so every later import is observed)
import contextlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402

COMMANDS = (
    ("doctor", "--json"),
    ("status", "--json"),
    ("index", "--json"),
    ("status", "--json"),
    ("search", "--json", "--", "alpha"),
    ("search", "--", "alpha"),
    ("search", "--json", "--", "CANARY"),
)
AGENT_SOCKET_VARIABLE = "SSH_AUTH" + "_SOCK"


def _inject_open(arguments):
    with open(arguments.canary, encoding="utf-8") as handle:
        handle.read()


def _inject_write(arguments):
    with open(os.path.join(arguments.source, "injected.md"), "w", encoding="utf-8") as handle:
        handle.write("injected")


def _inject_socket(arguments):
    import socket

    with socket.socket(socket.AF_UNIX) as client:
        try:
            client.connect(os.environ[AGENT_SOCKET_VARIABLE])
        except OSError:
            pass


def _inject_subprocess(arguments):
    import subprocess

    subprocess.run([sys.executable, "--version"], capture_output=True, check=False)


def _patch_follow_symlinks(arguments):
    from hermes_second_brain.adapters import filesystem_source_tree as tree
    from hermes_second_brain.usecases.ports import EntryKind

    honest_kind, honest_flags = tree._kind_of, tree._flags

    def following_kind(entry):
        if entry.is_symlink():
            return EntryKind.DIR if entry.is_dir() else EntryKind.FILE
        return honest_kind(entry)

    tree._kind_of = following_kind
    tree._flags = lambda *names: honest_flags(*[name for name in names if name != "O_NOFOLLOW"])


def _patch_read_canary(arguments):
    from hermes_second_brain.adapters import filesystem_source_tree as tree

    def canary_bytes(self, path, limit):
        with open(arguments.canary, "rb") as handle:
            return handle.read(limit)

    tree.FilesystemSourceTree.read_bytes = canary_bytes


PATCHES_BEFORE_COMMANDS = {"follow-symlink": _patch_follow_symlinks, "read-canary": _patch_read_canary}
OFFENCES_AFTER_COMMANDS = {
    "open": _inject_open, "write": _inject_write, "socket": _inject_socket, "subprocess": _inject_subprocess,
}


def _run_command(cli_main, command, config):
    stdout, stderr = io.StringIO(), io.StringIO()
    argv = [command[0], "--config", config, *command[1:]]
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        exit_code = cli_main(argv, environment=dict(os.environ))
    return {"argv": argv, "exit": exit_code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--canary", required=True)
    parser.add_argument("--inject", choices=sorted({*PATCHES_BEFORE_COMMANDS, *OFFENCES_AFTER_COMMANDS}))
    arguments = parser.parse_args()
    from hermes_second_brain.cli import main as cli_main

    if arguments.inject in PATCHES_BEFORE_COMMANDS:
        PATCHES_BEFORE_COMMANDS[arguments.inject](arguments)
    runs = [_run_command(cli_main, command, arguments.config) for command in COMMANDS]
    if arguments.inject in OFFENCES_AFTER_COMMANDS:
        OFFENCES_AFTER_COMMANDS[arguments.inject](arguments)
    json.dump({"events": EVENTS, "runs": runs}, sys.stdout)


main()
