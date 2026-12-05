"""The result of one command: JSON and text renderings (D9). Paths and counts only; never file contents."""

import json
from dataclasses import dataclass


SCHEMA_VERSION = 1
RESULTS = ("installed", "upgraded", "unchanged", "rolled_back", "uninstalled", "recovered", "dry_run", "drift",
           "refused", "failed")
DRIFT_EXIT = 6


@dataclass(frozen=True)
class Action:
    op: str
    path: str
    reason: str


@dataclass(frozen=True)
class Preserved:
    path: str
    reason: str


@dataclass(frozen=True)
class Notice:
    code: str
    message: str


@dataclass(frozen=True)
class Report:
    command: str
    result: str
    dry_run: bool
    actions: tuple = ()
    preserved: tuple = ()
    warnings: tuple = ()
    error: object = None
    entry_path: object = None

    def __post_init__(self):
        if self.result not in RESULTS:
            raise ValueError(f"unknown result {self.result!r}")

    @classmethod
    def from_error(cls, command, error, dry_run, **details):
        """`refused` for usage and precondition errors (exit 2, 3); `failed` for exits 4 and 5."""
        result = "refused" if error.exit_code in (2, 3) else "failed"
        return cls(command=command, result=result, dry_run=dry_run, error=error, **details)

    @classmethod
    def refused(cls, command, error, dry_run, **details):
        return cls(command=command, result="refused", dry_run=dry_run, error=error, **details)

    @classmethod
    def failed(cls, command, error, dry_run, **details):
        return cls(command=command, result="failed", dry_run=dry_run, error=error, **details)

    @property
    def exit_code(self):
        if self.error is not None:
            return self.error.exit_code
        return DRIFT_EXIT if self.result == "drift" else 0


def render_json(report):
    document = {
        "schema_version": SCHEMA_VERSION,
        "command": report.command,
        "result": report.result,
        "dry_run": report.dry_run,
        "actions": [{"op": a.op, "path": a.path, "reason": a.reason} for a in report.actions],
        "preserved": [{"path": p.path, "reason": p.reason} for p in report.preserved],
        "warnings": [{"code": w.code, "message": w.message} for w in report.warnings],
        "error": None if report.error is None else {"code": report.error.code, "message": report.error.message},
        "entry_path": report.entry_path,
    }
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


def render_text(report):
    lines = [f"{report.command}: {report.result}" + (" (dry run, nothing was written)" if report.dry_run else "")]
    if report.error is not None:
        lines.append(f"error {report.error.code}: {report.error.message}")
        lines.append(_state_statement(report))
    lines.extend(f"  {a.op} {a.path}  ({a.reason})" for a in report.actions)
    lines.extend(f"  preserved {p.path}  ({p.reason})" for p in report.preserved)
    if report.entry_path:
        lines.append(f"entry: {report.entry_path}")
    lines.extend(f"warning {w.code}: {w.message}" for w in report.warnings)
    return "\n".join(_printable(line) for line in lines) + "\n"


def _printable(line):
    """A path from the command line may hold undecodable bytes or control characters: show them escaped so output can neither crash nor forge lines."""
    escaped = line.encode("utf-8", "backslashreplace").decode("utf-8")
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode("ascii") for char in escaped)


def _state_statement(report):
    if report.result == "refused":
        return "nothing was changed"
    if report.error.exit_code == 5:
        return "the installation is in an inconsistent state; run recover"
    return "the previous state was restored"
