"""Thin command line: parse arguments, resolve locations, call a use case, print its report."""

import argparse
import contextlib
import os
import sys

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.locations import resolve_locations
from sb_installer.domain.report import Report, render_json, render_text
from sb_installer.usecases.requests import InstallRequest, RecoverRequest, RollbackRequest, SkillRequest, StatusRequest, UninstallRequest

COMMANDS = ("install", "status", "rollback", "uninstall", "recover")
PROGRAM = "second-brain-installer"
LIVE_UMASK = 0o022


class _UsageError(Exception):
    pass


class _ParserExit(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


class _Parser(argparse.ArgumentParser):
    """argparse that raises instead of exiting, so the CLI never has to catch SystemExit."""

    def error(self, message):
        raise _UsageError(message)

    def exit(self, status=0, message=None):
        if message:
            self._print_message(message, sys.stderr)
        raise _ParserExit(status)


def build_parser():
    parser = _Parser(prog=PROGRAM, description="Install, upgrade, roll back, uninstall and inspect the Second Brain package (offline, stdlib only).")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    install = commands.add_parser("install", help="install or upgrade from a checksum-verified wheel")
    install.add_argument("--wheel", required=True, metavar="FILE", help="the wheel to install")
    install.add_argument("--sha256", metavar="HEX", help="expected sha256 of the wheel")
    install.add_argument("--checksums", metavar="SHA256SUMS", help="checksums file naming the wheel (and SKILL.md)")
    install.add_argument("--skill-source", metavar="FILE", help="SKILL.md to install (needs --skill-dir)")
    install.add_argument("--skill-dir", metavar="DIR", help="existing directory that receives second-brain/SKILL.md")
    install.add_argument("--skill-sha256", metavar="HEX", help="expected sha256 of the skill file")
    install.add_argument("--no-bin-link", action="store_true", help="do not create the bin symlink")
    install.add_argument("--dry-run", action="store_true", help="print the plan and write nothing")
    _add_shared(install)
    status = commands.add_parser("status", help="report the installation and any drift (read-only)")
    _add_shared(status)
    rollback = commands.add_parser("rollback", help="go back to the retained previous version")
    rollback.add_argument("--dry-run", action="store_true", help="print the plan and write nothing")
    _add_root_options(rollback)
    uninstall = commands.add_parser("uninstall", help="remove what the installer installed and nothing else (user data is never touched)")
    uninstall.add_argument("--dry-run", action="store_true", help="print the plan and write nothing")
    _add_root_options(uninstall)
    recover = commands.add_parser("recover", help="repair an interrupted install, upgrade, rollback or uninstall")
    _add_root_options(recover)
    return parser


def _add_root_options(parser):
    parser.add_argument("--prefix", metavar="DIR", help="install root (default: $XDG_DATA_HOME/second-brain or ~/.local/share/second-brain)")
    parser.add_argument("--json", action="store_true", help="print one JSON document on stdout")


def _add_shared(parser):
    _add_root_options(parser)
    parser.add_argument("--bin-dir", metavar="DIR", help="directory for the second-brain symlink (default: ~/.local/bin)")


def main(argv, composition=None, stdout=None, stderr=None):
    """Run one command and return its exit code. `composition` defaults to the strict production composition."""
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    previous_umask = os.umask(LIVE_UMASK)
    try:
        return _run(list(argv), composition, stdout, stderr)
    finally:
        os.umask(previous_umask)


def _run(argv, composition, stdout, stderr):
    json_mode = "--json" in argv
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            args = build_parser().parse_args(argv)
    except _UsageError as error:
        return _emit(Report.from_error(_command_hint(argv), InstallerError("usage_error", str(error)), False), json_mode, stdout, stderr)
    except _ParserExit as stop:
        return stop.status
    if composition is None:
        from sb_installer.composition import production_composition
        composition = production_composition()
    try:
        report = _execute(args, composition)
    except InstallerError as error:
        report = Report.from_error(args.command, error, getattr(args, "dry_run", False))
    return _emit(report, args.json, stdout, stderr)


def _execute(args, composition):
    if args.command == "install" and args.sha256 and args.checksums:
        raise InstallerError("usage_error", "give --sha256 or --checksums, not both")
    locations = resolve_locations(composition.environ, composition.home, _target(args.prefix), _target(getattr(args, "bin_dir", None)))
    if args.command == "status":
        return composition.status_use_case().execute(StatusRequest(locations))
    if args.command == "rollback":
        return composition.rollback_use_case().execute(RollbackRequest(locations, args.dry_run))
    if args.command == "uninstall":
        return composition.uninstall_use_case().execute(UninstallRequest(locations, args.dry_run))
    if args.command == "recover":
        return composition.recover_use_case().execute(RecoverRequest(locations))
    request = InstallRequest(
        wheel_path=_abs(args.wheel), sha256=args.sha256, checksums_path=_abs(args.checksums), locations=locations,
        bin_link=not args.no_bin_link, skill=_skill_request(args), dry_run=args.dry_run,
        search_path=tuple(p for p in composition.environ.get("PATH", "").split(os.pathsep) if p))
    return composition.install_use_case().execute(request)


def _skill_request(args):
    given = (args.skill_source, args.skill_dir)
    if any(given) != all(given) or (args.skill_sha256 and not all(given)):
        raise InstallerError("skill_args_incomplete", "--skill-source and --skill-dir must be given together (--skill-sha256 needs both)")
    if not all(given):
        return None
    return SkillRequest(_abs(args.skill_source), _target(args.skill_dir), args.skill_sha256)


def _abs(path):
    """An input file may be given relative to the working directory."""
    return None if path is None else os.path.abspath(_plain_text(path))


def _plain_text(path):
    """Paths are recorded as JSON text: refuse NUL bytes and names that are not valid UTF-8 up front."""
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        raise InstallerError("path_invalid", "paths must be valid UTF-8 text") from None
    if "\0" in path:
        raise InstallerError("path_invalid", "paths must not contain NUL bytes")
    return path


def _target(path):
    """A directory the installer writes into must be an absolute path: a relative path, `~/x` or an empty value is refused, never guessed."""
    if path is None:
        return None
    if not os.path.isabs(_plain_text(path)):
        raise InstallerError("path_invalid", "directory options must be absolute paths (relative paths, `~` and empty values are not resolved)")
    return os.path.normpath(path)


def _command_hint(argv):
    return next((word for word in argv if word in COMMANDS), "install")


def _emit(report, json_mode, stdout, stderr):
    if json_mode:
        stdout.write(render_json(report))
    else:
        (stderr if report.error is not None else stdout).write(render_text(report))
    return report.exit_code
