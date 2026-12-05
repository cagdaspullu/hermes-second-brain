"""Run the five processing operations in a fresh interpreter with an audit hook installed FIRST; print the event log.

This file is executed as a script (sys.executable tripwire_runner_p31.py ...), never imported by a test: audit hooks
cannot be removed, so a throw-away interpreter keeps the hook out of the test runner. It is a regression tripwire, not
proof: the hook cannot see SQLite's own opens, stat and lstat calls, os.write on a descriptor or ctypes use, it is
process-wide, and an open made relative to a directory descriptor carries only the relative name.

Standard output is one JSON document: {"events": [...], "operations": [{"name", "ok", "error", "generation"}]}.
The operations, in this order: show, recover, refresh, refresh, mark_done, show, recover, rebuild, rebuild, show.

--inject adds ONE deliberate offence after the operations so the tests can prove the tripwire is not vacuous.
The offence lives in this test script, never in processing/ or src/:
  write           create a file inside the source root
  remove          remove a note of the source root
  chmod           change the mode of a note of the source root
  socket          create a socket and connect it to a path that does not exist, by a short relative name so the path
                  length of the state dir cannot stop the connect event (CPython raises "AF_UNIX path too long" for
                  more than 108 bytes before it emits socket.connect); the directory is changed to the state dir for
                  it and restored afterwards (os.chdir is an event of this offence only, never of the five operations)
  subprocess      start a child process
  spawn           spawn a child process with os.posix_spawn
  system          call os.system
  open            read the canary file outside every allowed place
  state-sibling   create a file in <state dir>/index (inside the state dir, outside processing/)
"""

import sys

EVENTS = []
_RECORDED_PREFIXES = (
    "os.", "shutil.", "socket.", "subprocess.", "ctypes.", "urllib.", "http.", "ftplib.", "smtplib.",
    "xmlrpc.", "pty.", "tempfile.", "sqlite3.connect", "fcntl.",
)
_RECORDED_ARGUMENT_COUNT = 4


def _plain(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "surrogateescape")
    return value if value is None or isinstance(value, (str, int)) else repr(type(value))


def _record(event, arguments):
    if event == "open" or event.startswith(_RECORDED_PREFIXES):
        EVENTS.append({"event": event, "args": [_plain(item) for item in arguments[:_RECORDED_ARGUMENT_COUNT]]})


if __name__ == "__main__":
    sys.addaudithook(_record)  # FIRST: every import below is observed

import argparse  # noqa: E402  (deliberately after the hook)
import json  # noqa: E402
import os  # noqa: E402

NOTE = "a.md"


def _sha256_of_the_note(state_dir):
    from sb_processing.domain.codec import decode_state

    with open(os.path.join(state_dir, "processing", "state.json"), "rb") as handle:
        state = decode_state(handle.read())
    return next(record.sha256 for record in state.records if record.source_path == NOTE)


def _inject_write(arguments):
    with open(os.path.join(arguments.source, "injected.md"), "w", encoding="utf-8") as handle:
        handle.write("injected")


def _inject_remove(arguments):
    os.remove(os.path.join(arguments.source, NOTE))


def _inject_chmod(arguments):
    os.chmod(os.path.join(arguments.source, NOTE), 0o600)


def _inject_socket(arguments):
    import socket

    previous = os.getcwd()
    os.chdir(arguments.state)  # exists after the operations; creates nothing
    try:
        with socket.socket(socket.AF_UNIX) as client:
            try:
                client.connect("no-such-agent.sock")
            except OSError:
                pass
    finally:
        os.chdir(previous)


def _inject_subprocess(arguments):
    import subprocess

    subprocess.run([sys.executable, "--version"], capture_output=True, check=False)


def _inject_spawn(arguments):
    silence = [(os.POSIX_SPAWN_OPEN, 1, os.devnull, os.O_WRONLY, 0)]  # keep the child's output out of the JSON document
    child = os.posix_spawn(sys.executable, [sys.executable, "--version"], dict(os.environ), file_actions=silence)
    os.waitpid(child, 0)


def _inject_system(arguments):
    os.system(":")


def _inject_open(arguments):
    with open(arguments.canary, encoding="utf-8") as handle:
        handle.read()


def _inject_state_sibling(arguments):
    directory = os.path.join(arguments.state, "index")
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, "leak.tmp"), "w", encoding="utf-8") as handle:
        handle.write("leak")


OFFENCES = {
    "write": _inject_write, "remove": _inject_remove, "chmod": _inject_chmod, "socket": _inject_socket,
    "subprocess": _inject_subprocess, "spawn": _inject_spawn, "system": _inject_system, "open": _inject_open,
    "state-sibling": _inject_state_sibling,
}


def _operations(processing, arguments):
    config = arguments.config
    return (
        ("show", lambda: processing.show(config)),
        ("recover", lambda: processing.recover(config)),
        ("refresh", lambda: processing.refresh(config)),
        ("refresh", lambda: processing.refresh(config)),
        ("mark_done", lambda: processing.mark_done(config, NOTE, _sha256_of_the_note(arguments.state))),
        ("show", lambda: processing.show(config)),
        ("recover", lambda: processing.recover(config)),
        ("rebuild", lambda: processing.rebuild(config)),
        ("rebuild", lambda: processing.rebuild(config)),
        ("show", lambda: processing.show(config)),
    )


def _run(name, call):
    try:
        result = call()
    except Exception as error:  # the test judges the outcome; the class name only, never a message
        return {"name": name, "ok": False, "error": type(error).__name__, "generation": None}
    return {"name": name, "ok": True, "error": None, "generation": getattr(result, "generation", None)}


def main():
    parser = argparse.ArgumentParser()
    for option in ("--config", "--source", "--state", "--canary"):
        parser.add_argument(option, required=True)
    parser.add_argument("--inject", choices=sorted(OFFENCES))
    arguments = parser.parse_args()
    from sb_processing.composition import build_processing

    processing = build_processing(dict(os.environ))
    operations = [_run(name, call) for name, call in _operations(processing, arguments)]
    if arguments.inject:
        OFFENCES[arguments.inject](arguments)
    json.dump({"events": EVENTS, "operations": operations}, sys.stdout)


if __name__ == "__main__":
    main()
