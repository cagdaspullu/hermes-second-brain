"""Builds the argument vector the skill tells the model to run, reading the command line from the skill text.

The sandbox has no installed console script, so the program name `second-brain` is mapped to the module
entry point; every other argument is exactly what the skill documents.
"""

import re
import shlex
import sys

from .skill_files import read_skill

CLI_PREFIX = [sys.executable, "-B", "-W", "error", "-m", "hermes_second_brain"]
PROGRAM = "second-brain"
CONFIG_PLACEHOLDER = "<CONFIG_PATH>"
QUERY_PLACEHOLDER = "<query>"
LIMIT_OPTION = "--limit"
_CODE_SPAN = re.compile(r"`([^`\n]+)`")


def read_template(command):
    """The command line the skill documents for `command` ('search', 'status' or '--version')."""
    prefix = f"{PROGRAM} {command}"
    for span in _CODE_SPAN.findall(read_skill()):
        if span == prefix or span.startswith(prefix + " "):
            return span
    raise LookupError(f"the skill documents no command line for {command!r}")


def _optional_limit(tokens, limit):
    """Resolve the documented '[--limit N]' group: present with the value when a limit is given, else dropped."""
    resolved = []
    iterator = iter(tokens)
    for token in iterator:
        if not token.startswith("["):
            resolved.append(token)
            continue
        group = [token.lstrip("[")]
        while not group[-1].endswith("]"):
            group.append(next(iterator))
        group[-1] = group[-1].rstrip("]")
        if limit is not None:
            resolved += [LIMIT_OPTION, str(limit)]
    return resolved


def command_argv(command, config_path=None, query=None, limit=None):
    program, *arguments = _optional_limit(shlex.split(read_template(command)), limit)
    if program != PROGRAM:
        raise LookupError(f"the documented command starts with {program!r}, not {PROGRAM!r}")
    substitutions = {CONFIG_PLACEHOLDER: config_path, QUERY_PLACEHOLDER: query}
    return CLI_PREFIX + [substitutions.get(argument, argument) for argument in arguments]
