"""Output envelope, canonical JSON, markdown rendering and atomic writing (contract 3.1).

This is the only module that writes to the file system. Everything written is ASCII.
"""

import hashlib
import json
import os
import re
import sys
import tempfile
from collections import namedtuple

from . import limits

SCHEMA = "sb-provenance/1"
TOOL_VERSION = "1"
ENVELOPE_KEYS = ("schema", "command", "tool_version", "limits", "inputs", "result", "environment", "content_digest")
MD_LIST_LIMIT = 25
FILE_MODE = 0o644
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")

OutputLine = namedtuple("OutputLine", ["name", "sha256", "size"])


def current_environment():
    """What depends on the interpreter: implementation and version triple as text."""
    triple = "%d.%d.%d" % tuple(sys.version_info[:3])
    return {"interpreter": {"implementation": sys.implementation.name, "version": triple}}


def _check_label(value):
    if isinstance(value, str):
        if value.startswith("/") or "\\" in value or _WINDOWS_DRIVE.match(value):
            raise ValueError("inputs hold labels only, not paths: %r" % value)
    elif isinstance(value, dict):
        for key, item in value.items():
            _check_label(key)
            _check_label(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _check_label(item)


def compute_content_digest(envelope):
    """sha256 of the envelope without `environment` and `content_digest`, as compact sorted ASCII JSON."""
    subset = {key: value for key, value in envelope.items() if key not in ("environment", "content_digest")}
    text = json.dumps(subset, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_envelope(command, inputs, result, environment=None):
    _check_label(inputs)
    merged = current_environment()
    if environment:
        merged.update(environment)
    envelope = {
        "schema": SCHEMA,
        "command": command,
        "tool_version": TOOL_VERSION,
        "limits": limits.limits_for(command),
        "inputs": inputs,
        "result": result,
        "environment": merged,
    }
    envelope["content_digest"] = compute_content_digest(envelope)
    return envelope


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def _cut(value):
    """A copy of value in which every list longer than MD_LIST_LIMIT is cut and ends with a count of the rest."""
    if isinstance(value, list):
        shown = [_cut(item) for item in value[:MD_LIST_LIMIT]]
        if len(value) > MD_LIST_LIMIT:
            shown.append("... %d more items in the JSON file" % (len(value) - MD_LIST_LIMIT))
        return shown
    if isinstance(value, dict):
        return {key: _cut(item) for key, item in value.items()}
    return value


def _block(value):
    return ["```json", json.dumps(_cut(value), sort_keys=True, indent=2, ensure_ascii=True), "```", ""]


def render_markdown(envelope):
    """Markdown rendered from the JSON object only: content_digest and limits first, then inputs, result, environment."""
    lines = [
        "# sb-provenance %s" % envelope["command"],
        "",
        "- content_digest: `%s`" % envelope["content_digest"],
        "- schema: `%s`" % envelope["schema"],
        "- tool_version: `%s`" % envelope["tool_version"],
        "",
        "## Limits",
        "",
    ]
    lines.extend("- %s" % sentence for sentence in envelope["limits"])
    lines.extend(["", "## Inputs", ""])
    lines.extend(_block(envelope["inputs"]))
    lines.extend(["## Result", ""])
    for key in sorted(envelope["result"]):
        lines.append("### %s" % key)
        lines.append("")
        lines.extend(_block(envelope["result"][key]))
    lines.extend(["## Environment", ""])
    lines.extend(_block(envelope["environment"]))
    text = "\n".join(lines).rstrip("\n") + "\n"
    return text.encode("ascii", "backslashreplace").decode("ascii")


def format_line(line):
    return "%s %s %d" % (line.name, line.sha256, line.size)


def print_lines(lines):
    for line in lines:
        sys.stdout.write(format_line(line) + "\n")
    sys.stdout.flush()


def _forget(paths):
    for path in paths:
        try:
            os.unlink(path)
        except OSError:
            pass


def write_outputs(out_dir, command, envelope):
    """Write <command>.json and <command>.md into out_dir atomically; return the OutputLine list.

    Each file is written under a temporary name inside out_dir, then renamed. On any failure every temporary and
    renamed file is removed, and an out_dir that this call created is removed too.
    """
    payloads = [
        (command + ".json", canonical_json(envelope).encode("ascii")),
        (command + ".md", render_markdown(envelope).encode("ascii")),
    ]
    created = False
    if not os.path.isdir(out_dir):
        os.mkdir(out_dir)
        created = True
    temporary, final = [], []
    try:
        for name, data in payloads:
            handle, path = tempfile.mkstemp(dir=out_dir, prefix=".sbprov-", suffix=".tmp")
            temporary.append(path)
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(path, FILE_MODE)
        for (name, _), path in zip(payloads, temporary):
            target = os.path.join(out_dir, name)
            os.replace(path, target)
            final.append(target)
    except BaseException:
        _forget(temporary + final)
        if created:
            try:
                os.rmdir(out_dir)
            except OSError:
                pass
        raise
    return [OutputLine(name, hashlib.sha256(data).hexdigest(), len(data)) for name, data in payloads]
