"""TEST-ONLY entry point of the P3.1 processing state, for crash and lock tests. Not shipped; nothing under `processing/` imports it.

Usage (tests only):
    PYTHONPATH=<repo>/src:<repo>/tests python3 -B -m sbprocessing.state_runner \
        [--crash-at POINT --exit-code N] [--hold-lock-seconds S] [--start-at EPOCH] <command> --config PATH

Commands: `refresh`, `recover`, `rebuild`, `show`, `mark-done PATH SHA256`. One JSON object on stdout. Exit codes: 0 ok, 2 usage
error, 3 a P1 error (its code, never its message: P1 messages may name the source root), 20 a `ProcessingError` (`error.code` and
its message, which never holds note content or the source root), 70 any other exception (the class name only, no traceback).

Test-only hooks, all attached to the six crash points of the state store (the store itself reads none of this):
  --crash-at POINT --exit-code N   `os._exit(N)` when POINT is reached: a hard kill, no `finally`, no cleanup, no flush.
  --hold-lock-seconds S            at `after_lock` write the ready marker (env SB_RUNNER_READY_FILE), sleep S seconds, go on.
  env SB_RUNNER_PAUSE_AT=POINT     at POINT write the ready marker, then sleep up to 30 s (a test sends SIGKILL meanwhile);
                                   past that the process ends itself with status 99, so no child is left behind.
  --start-at EPOCH                 wait until that wall-clock time before running the command (aligns racing children).
"""

import argparse
import json
import os
import sys
import time

from hermes_second_brain.adapters.filesystem_inspector import FilesystemPathInspector
from hermes_second_brain.adapters.filesystem_source_tree import FilesystemSourceTrees
from hermes_second_brain.adapters.toml_config_source import TomlConfigSource
from hermes_second_brain.domain.errors import SecondBrainError
from hermes_second_brain.usecases.check_config import CheckConfig
from hermes_second_brain.usecases.scan_source import ScanSource
from sb_processing.adapters.state_store import CRASH_POINTS, FileStateStore
from sb_processing.composition import Processing
from sb_processing.domain.errors import ProcessingError
from sb_processing.usecases.mark_done import MarkDone
from sb_processing.usecases.rebuild_state import RebuildState
from sb_processing.usecases.recover_state import RecoverState
from sb_processing.usecases.refresh_state import RefreshState
from sb_processing.usecases.show_state import ShowState

EXIT_OK, EXIT_USAGE, EXIT_P1_ERROR, EXIT_PROCESSING_ERROR, EXIT_INTERNAL, EXIT_PAUSE_TIMEOUT = 0, 2, 3, 20, 70, 99
RESERVED_EXIT_CODES = frozenset({EXIT_OK, EXIT_USAGE, EXIT_P1_ERROR, EXIT_PROCESSING_ERROR, EXIT_INTERNAL, EXIT_PAUSE_TIMEOUT})
PAUSE_ENV, READY_ENV = "SB_RUNNER_PAUSE_AT", "SB_RUNNER_READY_FILE"
PAUSE_LIMIT_SECONDS = 30.0
MAX_HOLD_SECONDS = 120.0
MAX_START_WAIT_SECONDS = 30.0
BUSY_WAIT_SECONDS = 0.002


# ---- crash hooks -------------------------------------------------------------------------------------------------

def exit_at(point, code):
    def hook(name):
        if name == point:
            os._exit(code)

    return hook


def _mark_ready(path):
    if path:
        with open(path, "w", encoding="utf-8"):
            pass


def pause_at(point, seconds, ready_path, timeout_exit_code=None):
    """At `point`: create the ready marker, sleep `seconds`; then end with `timeout_exit_code`, or go on when it is None."""

    def hook(name):
        if name != point:
            return
        _mark_ready(ready_path)
        time.sleep(seconds)
        if timeout_exit_code is not None:
            os._exit(timeout_exit_code)

    return hook


def chain(hooks):
    def hook(name):
        for each in hooks:
            each(name)

    return hook


def build_hook(options, environ):
    ready = environ.get(READY_ENV)
    hooks = []
    if options.crash_at is not None:
        hooks.append(exit_at(options.crash_at, options.exit_code))
    if options.hold_lock_seconds is not None:
        hooks.append(pause_at("after_lock", options.hold_lock_seconds, ready))
    if environ.get(PAUSE_ENV):
        hooks.append(pause_at(environ[PAUSE_ENV], PAUSE_LIMIT_SECONDS, ready, EXIT_PAUSE_TIMEOUT))
    return chain(hooks)


# ---- composition with the hook bound to the store --------------------------------------------------------------------

class _HookedStores:
    """The `StateStores` port bound to a file store that reports every crash point to `hook`."""

    def __init__(self, hook):
        self._hook = hook

    def open(self, state_dir, forbidden_roots):
        return FileStateStore(state_dir, forbidden_roots, crash_point=self._hook)


def build_hooked_processing(hook, environment):
    """The wiring of `sb_processing.composition.build_processing`, with the crash hook on the store."""
    check_config = CheckConfig(TomlConfigSource(environment), FilesystemPathInspector())
    scan_source = ScanSource(FilesystemSourceTrees())
    stores = _HookedStores(hook)
    return Processing(
        refresh_state=RefreshState(check_config, scan_source, stores),
        recover_state=RecoverState(check_config, stores),
        rebuild_state=RebuildState(check_config, scan_source, stores),
        show_state=ShowState(check_config, stores),
        mark_done_state=MarkDone(check_config, stores),
    )


# ---- results -------------------------------------------------------------------------------------------------------

def _counts(counts):
    return {"pending": counts.pending, "done": counts.done, "blocked": counts.blocked, "missing": counts.missing}


def _refresh_result(result):
    return {
        "changed": result.changed,
        "generation": result.generation,
        "counts": _counts(result.counts),
        "directory_synced": result.directory_synced,
        "transitions": len(result.transitions),
    }


def _recover_result(report):
    return {"action": report.action.value, "quarantined": list(report.quarantined), "removed_temporaries": list(report.removed_temporaries)}


def _show_result(summary):
    return {
        "present": summary.present,
        "generation": summary.generation,
        "counts": _counts(summary.counts),
        "root_matches": summary.root_matches,
        "previous_present": summary.previous_present,
    }


def _mark_done_result(result):
    return {"generation": result.generation, "directory_synced": result.directory_synced}


_COMMANDS = {
    "refresh": lambda processing, args: _refresh_result(processing.refresh(args.config)),
    "rebuild": lambda processing, args: _refresh_result(processing.rebuild(args.config)),
    "recover": lambda processing, args: _recover_result(processing.recover(args.config)),
    "show": lambda processing, args: _show_result(processing.show(args.config)),
    "mark-done": lambda processing, args: _mark_done_result(processing.mark_done(args.config, args.path, args.sha256)),
}


def execute(processing, args):
    """(exit code, payload) of one command; every failure becomes a payload, never a traceback."""
    try:
        return EXIT_OK, {"ok": True, "command": args.command, "result": _COMMANDS[args.command](processing, args)}
    except SecondBrainError as error:
        return EXIT_P1_ERROR, _failure(args, {"code": error.code.value})
    except ProcessingError as error:
        return EXIT_PROCESSING_ERROR, _failure(args, {"code": error.code.value, "message": error.message})
    except Exception as error:  # the runner's contract: the class name only
        return EXIT_INTERNAL, _failure(args, {"code": "INTERNAL_ERROR", "type": type(error).__name__})


def _failure(args, error):
    return {"ok": False, "command": args.command, "error": error}


# ---- arguments -----------------------------------------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(prog="state_runner", allow_abbrev=False, description="TEST-ONLY driver of the P3.1 processing state.")
    parser.add_argument("--crash-at", choices=CRASH_POINTS, default=None)
    parser.add_argument("--exit-code", type=int, default=None)
    parser.add_argument("--hold-lock-seconds", type=float, default=None)
    parser.add_argument("--start-at", type=float, default=None)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in _COMMANDS:
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--config", required=True)
        if name == "mark-done":
            command.add_argument("path")
            command.add_argument("sha256")
    return parser


def parse_arguments(argv, environ):
    """Parse and validate; any problem is a usage error (SystemExit 2), so a typo can never pass as \"unreachable\"."""
    parser = build_parser()
    options = parser.parse_args(argv)
    if (options.crash_at is None) != (options.exit_code is None):
        parser.error("--crash-at and --exit-code go together")
    if options.exit_code is not None and (not 1 <= options.exit_code <= 255 or options.exit_code in RESERVED_EXIT_CODES):
        parser.error(f"--exit-code must be 1..255 and not one of {sorted(RESERVED_EXIT_CODES)}")
    if options.hold_lock_seconds is not None and not 0 < options.hold_lock_seconds <= MAX_HOLD_SECONDS:
        parser.error(f"--hold-lock-seconds must be in (0, {MAX_HOLD_SECONDS}]")
    if options.start_at is not None and options.start_at - time.time() > MAX_START_WAIT_SECONDS:
        parser.error(f"--start-at is more than {MAX_START_WAIT_SECONDS} s ahead")
    if environ.get(PAUSE_ENV) and environ[PAUSE_ENV] not in CRASH_POINTS:
        parser.error(f"{PAUSE_ENV} must name one of the crash points")
    return options


def wait_until(epoch):
    while True:
        remaining = epoch - time.time()
        if remaining <= 0:
            return
        time.sleep(remaining / 2 if remaining > BUSY_WAIT_SECONDS else 0)


def main(argv=None, environ=None, build=None, stdout=None):
    """`build(hook, environment)` returns the processing object; tests inject a failing one."""
    environ = dict(os.environ) if environ is None else environ
    stdout = sys.stdout if stdout is None else stdout
    options = parse_arguments(sys.argv[1:] if argv is None else argv, environ)
    processing = (build or build_hooked_processing)(build_hook(options, environ), environ)
    if options.start_at is not None:
        wait_until(options.start_at)
    exit_code, payload = execute(processing, options)
    stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    stdout.flush()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
