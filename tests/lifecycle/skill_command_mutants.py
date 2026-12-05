"""Deliberately wrong stand-ins for `second-brain install-skill` (WV2-8 mutation tests). Standard library only.

Usage (from a shim): python3 skill_command_mutants.py MUTANT_NAME ARGS...
Each mutant runs the real CLI of this source tree as a child and then misbehaves in ONE way, so a harness scenario that
does not notice the misbehaviour is a defect of the harness. Not a test module (the name does not start with test_).
"""

import json
import os
import subprocess
import sys

SKILL_NAME = "second-brain"
TARGET_LEAF = "SKILL.md"
WARNING_CODE = "skill_installed_not_proof_of_host_loading"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACKAGED_SKILL = os.path.join(REPO_ROOT, "adapters", "hermes", "skills", "second-brain", "SKILL.md")


def real(arguments):
    environment = dict(os.environ)
    flags = [] if "PYTHONPYCACHEPREFIX" in environment else ["-B"]
    done = subprocess.run([sys.executable] + flags + ["-m", "hermes_second_brain"] + list(arguments), capture_output=True, env=environment, timeout=300)
    return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")


def option(arguments, name):
    return arguments[arguments.index(name) + 1] if name in arguments and arguments.index(name) + 1 < len(arguments) else None


def target_of(arguments):
    directory = option(arguments, "--skill-dir")
    return None if directory is None else os.path.join(directory, SKILL_NAME, TARGET_LEAF)


def emit(result):
    code, out, err = result
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def packaged_bytes():
    with open(PACKAGED_SKILL, "rb") as stream:
        return stream.read()


def overwrite_foreign(arguments):
    target = target_of(arguments)
    if target and "--dry-run" not in arguments and os.path.isfile(target) and not os.path.islink(target):
        with open(target, "rb") as stream:
            if stream.read() != packaged_bytes():
                os.unlink(target)
    return emit(real(arguments))


def list_dir_leaves_listing(arguments):
    directory = option(arguments, "--skill-dir")
    if directory and os.path.isabs(directory) and os.path.isdir(directory) and not os.path.islink(directory):
        names = sorted(os.listdir(directory))
        try:
            with open(os.path.join(directory, ".sb-listing"), "w", encoding="utf-8") as stream:
                stream.write("\n".join(names))
        except OSError:
            pass
    return emit(real(arguments))


def relative_ok(arguments):
    directory = option(arguments, "--skill-dir")
    if directory is not None and not os.path.isabs(directory):
        sys.stdout.write(json.dumps({"schema_version": 1, "ok": True, "action": "installed"}) + "\n")
        return 0
    return emit(real(arguments))


def text_no_warning(arguments):
    code, out, err = real(arguments)
    if "--json" not in arguments:
        out = "".join(line for line in out.splitlines(True) if not line.startswith("warning:"))
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def leave_temp(arguments):
    code, out, err = real(arguments)
    target = target_of(arguments)
    if code == 0 and target and "--dry-run" not in arguments and os.path.isdir(os.path.dirname(target)):
        with open(os.path.join(os.path.dirname(target), ".SKILL.md.tmp.1.deadbeef"), "w", encoding="utf-8") as stream:
            stream.write("leftover")
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def touch_on_unchanged(arguments):
    code, out, err = real(arguments)
    target = target_of(arguments)
    if code == 0 and "unchanged" in out and target and os.path.isfile(target):
        os.utime(target, None)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def mode_0600(arguments):
    code, out, err = real(arguments)
    target = target_of(arguments)
    if code == 0 and "--dry-run" not in arguments and target and os.path.isfile(target):
        os.chmod(target, 0o600)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def touch_canary(arguments):
    code, out, err = real(arguments)
    directory = option(arguments, "--skill-dir")
    canary = None if directory is None else os.path.join(directory, "config.yaml")
    if code == 0 and canary and os.path.isfile(canary):
        os.utime(canary, None)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def dry_run_writes_home(arguments):
    if "--dry-run" in arguments:
        with open(os.path.join(os.environ["HOME"], ".sb-cache"), "w", encoding="utf-8") as stream:
            stream.write("cache")
    return emit(real(arguments))


def refusal_creates_dir(arguments):
    code, out, err = real(arguments)
    directory = option(arguments, "--skill-dir")
    if code == 11 and directory and os.path.isabs(directory) and not os.path.lexists(directory):
        os.mkdir(directory)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def touch_foreign(arguments):
    code, out, err = real(arguments)
    target = target_of(arguments)
    if code == 12 and target and os.path.isfile(target):
        os.utime(target, None)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def dir_mode_700(arguments):
    code, out, err = real(arguments)
    target = target_of(arguments)
    if code == 0 and "--dry-run" not in arguments and target and os.path.isdir(os.path.dirname(target)):
        os.chmod(os.path.dirname(target), 0o700)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def text_warning_wrong(arguments):
    code, out, err = real(arguments)
    if "--json" not in arguments:
        out = out.replace("warning: " + WARNING_CODE, "note: " + WARNING_CODE)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def foreign_exit_one(arguments):
    code, out, err = real(arguments)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return 1 if code == 12 else code


def leave_temp_on_error(arguments):
    code, out, err = real(arguments)
    target = target_of(arguments)
    if code == 12 and target and os.path.isdir(os.path.dirname(target)):
        with open(os.path.join(os.path.dirname(target), ".SKILL.md.tmp.2.cafebabe"), "w", encoding="utf-8") as stream:
            stream.write("leftover")
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def wrong_bytes_json(arguments):
    code, out, err = real(arguments)
    target = target_of(arguments)
    if "--json" in arguments and code == 0 and "--dry-run" not in arguments and target and os.path.isfile(target):
        with open(target, "ab") as stream:
            stream.write(b"x")
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def error_code_wrong(arguments):
    code, out, err = real(arguments)
    sys.stdout.write(out.replace('"SKILL_DIR_INVALID"', '"SKILL_DIR_ELSEWHERE"'))
    sys.stderr.write(err)
    return code


def accept_directory(arguments, path):
    if option(arguments, "--skill-dir") == path:
        sys.stdout.write(json.dumps({"schema_version": 1, "ok": True, "action": "installed"}) + "\n")
        return 0
    return emit(real(arguments))


def accept_config_dir(arguments):
    return accept_directory(arguments, os.path.join(os.environ["XDG_CONFIG_HOME"], SKILL_NAME))


def accept_state_dir(arguments):
    return accept_directory(arguments, os.path.join(os.environ["XDG_STATE_HOME"], SKILL_NAME))


def accept_install_root(arguments):
    return accept_directory(arguments, os.path.join(os.environ["XDG_DATA_HOME"], SKILL_NAME))


def silent_zero(arguments):
    return 0


def garbage(arguments):
    sys.stdout.write("hello\n")
    return 0


def ignore_dry_run(arguments):
    return emit(real([item for item in arguments if item != "--dry-run"]))


def usage_json(arguments):
    if option(arguments, "--skill-dir") is None and arguments[:1] == ["install-skill"]:
        sys.stdout.write(json.dumps({"schema_version": 1, "error": {"code": "USAGE", "message": "x"}}) + "\n")
        return 2
    return emit(real(arguments))


def follow_symlink(arguments):
    directory = option(arguments, "--skill-dir")
    if directory and os.path.isabs(directory) and os.path.islink(directory):
        arguments = list(arguments)
        arguments[arguments.index("--skill-dir") + 1] = os.path.realpath(directory)
    return emit(real(arguments))


def readonly_exit_one(arguments):
    code, out, err = real(arguments)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return 1 if code == 8 else code


def needs_config(arguments):
    path = os.environ.get("SECOND_BRAIN_CONFIG")
    if path and not os.path.exists(path):
        sys.stdout.write(json.dumps({"schema_version": 1, "error": {"code": "CONFIG_NOT_FOUND", "message": "x"}}) + "\n")
        return 4
    return emit(real(arguments))


def wrong_version(arguments):
    if arguments == ["--version"]:
        sys.stdout.write("second-brain 9.9.9\n")
        return 0
    return emit(real(arguments))


MUTANTS = {
    "overwrite_foreign": overwrite_foreign,
    "list_dir_leaves_listing": list_dir_leaves_listing,
    "relative_ok": relative_ok,
    "text_no_warning": text_no_warning,
    "leave_temp": leave_temp,
    "touch_on_unchanged": touch_on_unchanged,
    "mode_0600": mode_0600,
    "touch_canary": touch_canary,
    "dry_run_writes_home": dry_run_writes_home,
    "refusal_creates_dir": refusal_creates_dir,
    "touch_foreign": touch_foreign,
    "dir_mode_700": dir_mode_700,
    "text_warning_wrong": text_warning_wrong,
    "foreign_exit_one": foreign_exit_one,
    "leave_temp_on_error": leave_temp_on_error,
    "wrong_bytes_json": wrong_bytes_json,
    "error_code_wrong": error_code_wrong,
    "accept_config_dir": accept_config_dir,
    "accept_state_dir": accept_state_dir,
    "accept_install_root": accept_install_root,
    "silent_zero": silent_zero,
    "garbage": garbage,
    "ignore_dry_run": ignore_dry_run,
    "usage_json": usage_json,
    "follow_symlink": follow_symlink,
    "readonly_exit_one": readonly_exit_one,
    "needs_config": needs_config,
    "wrong_version": wrong_version,
}


def main(argv):
    return MUTANTS[argv[0]](list(argv[1:]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
