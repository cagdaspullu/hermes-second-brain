"""Command line (contract 2 and 3.2): the fixed dispatch table and exit codes.

Later cards fill in the commands that are not built yet by writing their module and replacing the entry of
HANDLERS for their command (and importing the module). The parser, the exit codes and this module's structure
do not change. A handler receives the parsed arguments, returns the exit code and may raise walk.Refusal.
"""

import argparse
import sys
import traceback

from . import inventory, manifest, sample, similarity, textscan, walk

EXIT_OK = 0
EXIT_INTERNAL = 1
EXIT_USAGE = 2
EXIT_REFUSAL = 3
EXIT_CLASSIFY = 4

COMMANDS = ("manifest", "inventory", "textscan", "classify-check", "similarity", "sample")

COMMAND_USAGE = {
    "manifest": "manifest ROOT --out DIR",
    "inventory": "inventory ROOT --out DIR [--bundle DIR]",
    "textscan": "textscan ROOT --out DIR [--terms-file FILE]",
    "classify-check": "classify-check --scan FILE --classification FILE",
    "similarity": "similarity --subject ROOT --reference NAME=DIR [--reference NAME=DIR ...] --out DIR",
    "sample": "sample ROOT --out DIR",
}

NOT_IMPLEMENTED_MESSAGE = "not implemented in this build"


def not_implemented(args):
    """Recognised command without an implementation yet: usage-class exit, nothing written."""
    sys.stderr.write("sb_provenance: %s: %s\n" % (args.command, NOT_IMPLEMENTED_MESSAGE))
    return EXIT_USAGE


HANDLERS = {name: not_implemented for name in COMMANDS}
HANDLERS["manifest"] = manifest.run
HANDLERS["inventory"] = inventory.run
HANDLERS["textscan"] = textscan.run
HANDLERS["classify-check"] = textscan.run_classify_check
HANDLERS["similarity"] = similarity.run
HANDLERS["sample"] = sample.run


def build_parser():
    parser = argparse.ArgumentParser(prog="sb_provenance", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(name):
        return commands.add_parser(name, usage="sb_provenance " + COMMAND_USAGE[name], allow_abbrev=False)

    for name in ("manifest", "sample"):
        sub = add(name)
        sub.add_argument("root")
        sub.add_argument("--out", required=True)
    sub = add("inventory")
    sub.add_argument("root")
    sub.add_argument("--out", required=True)
    sub.add_argument("--bundle")
    sub = add("textscan")
    sub.add_argument("root")
    sub.add_argument("--out", required=True)
    sub.add_argument("--terms-file")
    sub = add("classify-check")
    sub.add_argument("--scan", required=True)
    sub.add_argument("--classification", required=True)
    sub = add("similarity")
    sub.add_argument("--subject", required=True)
    sub.add_argument("--reference", action="append", required=True)
    sub.add_argument("--out", required=True)
    return parser


def main(argv=None):
    """Run one command. Returns the exit code; never exits the interpreter itself."""
    parser = build_parser()
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else EXIT_USAGE
    try:
        return HANDLERS[args.command](args)
    except walk.Refusal as refusal:
        sys.stderr.write("sb_provenance: refused: %s\n" % refusal)
        return EXIT_REFUSAL
    except Exception:
        traceback.print_exc()
        sys.stderr.write("sb_provenance: unexpected internal error; no output was left behind\n")
        return EXIT_INTERNAL
