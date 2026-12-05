"""Text presenter: human-readable output; control characters are shown as visible escapes."""

import json
import re

from hermes_second_brain.adapters.presentation import Presentation

NOT_CONFIGURED_NOTE = "config: not configured (optional for doctor)"

# C0 (except \n and \t), DEL, C1, line/paragraph separators and bidi controls.
_UNSAFE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def _visible(match):
    code_point = ord(match.group())
    return "\\x%02x" % code_point if code_point <= 0xFF else "\\u%04x" % code_point


def _sanitised(text):
    return _UNSAFE.sub(_visible, text)


def _yes_no(value):
    return {True: "yes", False: "no", None: "unknown"}[value]


def _check_line(result):
    status = "ok   " if result.ok else "FAIL "
    return f"{status} {result.name}: {result.detail}"


def _config_lines(report):
    consulted = "yes" if report.environment_consulted else "no"
    lines = [f"config file: {report.config_file}", f"SECOND_BRAIN_CONFIG consulted: {consulted}"]
    config = report.config
    if config is None:
        return lines
    origin = dict(config.provenance)
    lines += [
        f"source root: {config.source_root} ({origin['source.root']})",
        f"state dir: {config.state_dir} ({origin['state.dir']})",
        f"scan.exclude: {json.dumps(list(config.scan.exclude), ensure_ascii=False)} ({origin['scan.exclude']})",
        f"scan.use_default_excludes: {_yes_no(config.scan.use_default_excludes)} ({origin['scan.use_default_excludes']})",
        f"security.mode: {config.mode} ({origin['security.mode']})",
    ]
    facts = report.source
    return lines + [
        f"source exists: {_yes_no(facts.exists)}",
        f"source is a directory: {_yes_no(facts.is_directory)}",
        f"source readable: {_yes_no(facts.readable)}",
        f"source writable by this process: {_yes_no(facts.writable_by_process)}",
        f"source on read-only mount: {_yes_no(facts.mount_read_only)}",
    ]


def _index_status_lines(index):
    lines = [f"index present: {_yes_no(index.present)}", f"index state: {index.state}"]
    if not index.present:
        return lines
    return lines + [
        f"index schema version: {index.schema_version}",
        f"index built by: {index.built_by_version}",
        f"index notes: {index.notes}",
        f"index chunks: {index.chunks}",
        f"index complete: {_yes_no(index.complete)}",
        f"index changes since build: {index.added} added, {index.updated} updated, {index.deleted} deleted",
    ]


def _single_line(text):
    """A field value shown on one line: a newline inside it must not start a line that looks structural."""
    return _sanitised(text.replace("\n", "\\n"))


def _lines_to_text(lines):
    return "".join(_single_line(line) + "\n" for line in lines)


EXCERPT_INDENT = "    "
NO_RESULTS_LINE = "no results"


def _hit_lines(hit):
    header = f"{hit.rank}. {hit.source_path}:{hit.line_start}-{hit.line_end}  {hit.score}"
    return [header] + [EXCERPT_INDENT + line for line in hit.excerpt.split("\n")]


class TextPresenter:
    def doctor(self, outcome):
        lines = [_check_line(result) for result in outcome.report.results]
        configuration = outcome.configuration
        if not configuration.configured:
            return Presentation(_lines_to_text(lines), _lines_to_text([NOT_CONFIGURED_NOTE]))
        return Presentation(_lines_to_text(lines + _config_lines(configuration)))

    def status(self, response):
        lines = _config_lines(response.config) + [
            f"source notes: {response.scan.notes}",
            f"source scan errors: {response.scan.errors}",
        ] + _index_status_lines(response.index)
        return Presentation(_lines_to_text(lines))

    def index(self, report):
        lines = [
            f"index built: {report.notes} notes, {report.chunks} chunks",
            f"index complete: {_yes_no(report.complete)}",
        ] + [f"not indexed: {e.source_path} ({e.reason.value})" for e in report.errors]
        stderr = _lines_to_text([f"error: INDEX_INCOMPLETE: {report.error.message}"]) if report.error else ""
        return Presentation(_lines_to_text(lines), stderr)

    def error(self, error):
        return Presentation(stderr=_lines_to_text([f"error: {error.code.value}: {error.message}"]))

    def search(self, response):
        lines = [line for hit in response.hits for line in _hit_lines(hit)] or [NO_RESULTS_LINE]
        return Presentation(_lines_to_text(lines))

    def install_skill(self, response):
        lines = [f"install-skill: {response.action} {response.skill_file}", f"sha256: {response.sha256}"]
        lines += [f"warning: {warning.code}: {warning.message}" for warning in response.warnings]
        return Presentation(_lines_to_text(lines))
