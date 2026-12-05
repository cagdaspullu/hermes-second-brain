import argparse
import sys

from hermes_second_brain import composition
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError, exit_code_for
from hermes_second_brain.domain.query import DEFAULT_LIMIT, MAX_LIMIT, MIN_LIMIT
from hermes_second_brain.usecases.build_index import BuildIndexRequest
from hermes_second_brain.usecases.install_skill import InstallSkillRequest
from hermes_second_brain.usecases.report_status import StatusRequest
from hermes_second_brain.usecases.search_notes import SearchRequest

PROGRAM_NAME = "second-brain"
DOCTOR_FAILED_EXIT_CODE = 1
JSON_HELP = "print one JSON document on stdout"
INSTALL_SKILL_HELP = (
    "install the packaged skill file only, as DIR/second-brain/SKILL.md; never replaces a file; "
    "installation is not proof that a host loaded it"
)
INSTALL_SKILL_DESCRIPTION = (
    "Install the packaged skill file only: it is written as DIR/second-brain/SKILL.md and nothing else is written. "
    "It never replaces a file, never lists DIR, never reads a config and never runs Hermes. "
    "A finished installation is not proof that a host loaded the skill."
)


def build_parser(version):
    parser = argparse.ArgumentParser(prog=PROGRAM_NAME)
    parser.add_argument("--version", action="version", version=f"%(prog)s {version}")
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--config", metavar="PATH", help="path of the TOML config file")
    shared.add_argument("--json", action="store_true", help=JSON_HELP)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", parents=[shared], help="verify the runtime can host the Second Brain index")
    commands.add_parser("status", parents=[shared], help="show the effective configuration and index state")
    commands.add_parser("index", parents=[shared], help="build the search index from the source notes")
    search = commands.add_parser("search", parents=[shared], help="search the index and print cited evidence")
    search.add_argument(
        "--limit", type=int, default=DEFAULT_LIMIT, metavar="N", help=f"most results to return ({MIN_LIMIT}-{MAX_LIMIT}, default {DEFAULT_LIMIT})"
    )
    search.add_argument("query", nargs="+", metavar="QUERY", help="words that must all occur (use -- before a query starting with -)")
    # No --config here: this command never reads a config file (and no parent parser that would add one).
    install = commands.add_parser("install-skill", help=INSTALL_SKILL_HELP, description=INSTALL_SKILL_DESCRIPTION)
    install.add_argument("--skill-dir", required=True, metavar="DIR", help="existing absolute directory that receives second-brain/SKILL.md")
    install.add_argument("--dry-run", action="store_true", help="run every check and refuse like a real run, but write nothing")
    install.add_argument("--json", action="store_true", help=JSON_HELP)
    return parser


def _reconfigure(stream, **options):
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(**options)


def _configure_streams(json_mode):
    """Never crash on unencodable output; JSON documents are always UTF-8."""
    stdout_options = {"encoding": "utf-8"} if json_mode else {}
    _reconfigure(sys.stdout, errors="backslashreplace", **stdout_options)
    _reconfigure(sys.stderr, errors="backslashreplace")


def _emit(presentation):
    sys.stdout.write(presentation.stdout)
    sys.stderr.write(presentation.stderr)


def _run_doctor(args, application, presenter, checks):
    outcome = application.run_doctor(application.default_checks if checks is None else checks, args.config)
    _emit(presenter.doctor(outcome))
    return 0 if outcome.ok else DOCTOR_FAILED_EXIT_CODE


def _run_status(args, application, presenter, checks):
    response = application.report_status.execute(StatusRequest(args.config))
    _emit(presenter.status(response))
    return 0


def _run_index(args, application, presenter, checks):
    report = application.build_index.execute(BuildIndexRequest(args.config))
    _emit(presenter.index(report))
    return 0 if report.error is None else exit_code_for(report.error.code)


def _run_search(args, application, presenter, checks):
    request = SearchRequest(" ".join(args.query), args.limit, args.config)
    _emit(presenter.search(application.search_notes.execute(request)))
    return 0


def _run_install_skill(args, application, presenter, checks):
    response = application.install_skill.execute(InstallSkillRequest(args.skill_dir, args.dry_run))
    _emit(presenter.install_skill(response))
    return 0


def _fail(presenter, error):
    _emit(presenter.error(error))
    return exit_code_for(error.code)


COMMANDS = {
    "doctor": _run_doctor,
    "status": _run_status,
    "index": _run_index,
    "search": _run_search,
    "install-skill": _run_install_skill,
}


def main(argv=None, checks=None, environment=None):
    args = build_parser(composition.VERSION).parse_args(argv)
    _configure_streams(args.json)
    presenter = composition.presenter_for(args.json)
    try:
        application = composition.build_application(environment)
        return COMMANDS[args.command](args, application, presenter, checks)
    except SecondBrainError as error:
        return _fail(presenter, error)
    except Exception as error:
        return _fail(presenter, SecondBrainError(ErrorCode.INTERNAL_ERROR, type(error).__name__))
