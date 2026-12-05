"""REL-1: README.md is the PyPI long description and the only user-facing document; this module pins what it must satisfy.

The text is owned by `default` and is re-issued by hand, so no hash of the file is pinned. What is pinned are properties:
form (English, UTF-8, LF), hygiene (no relative link, no e-mail address, no personal path, no claim words), a mermaid block
that passes a small stdlib check, and every factual statement that a program can check: the commands and flags against the real
argparse parser, the exit codes against the enum and docs/CLI_CONTRACT_V1.md, the config example against the real loader, the
numbers against the code constants, the evidence sentences against the recorded receipts, and the printed examples against the
real CLI run in a temp dir. Standard library only.

What the mermaid check does NOT validate: the real mermaid renderer is never run. The check accepts the flowchart subset the README
uses (direction line, `id["label"]` style nodes in a few bracket shapes, `-->` style edges with an optional `|text|`), so it cannot
see renderer-specific problems (reserved words such as `end`, label width, version-dependent shapes, HTML in labels). It proves the
block is balanced, every line is a node or an edge, and every edge endpoint is a defined node.
"""

import contextlib
import io
import json
import os
import re
import sqlite3
import tempfile
import tomllib
import unicodedata
import unittest
from unittest import mock

from hermes_second_brain import __version__
from hermes_second_brain.adapters.toml_config_source import CONFIG_ENV_VAR, TomlConfigSource
from hermes_second_brain.cli import build_parser, main
from hermes_second_brain.domain import chunking, scan
from hermes_second_brain.domain.config import MODES, SCHEMA_VERSION, validate_config
from hermes_second_brain.domain.errors import ErrorCode, exit_code_for
from hermes_second_brain.domain.exclusion import ExclusionPolicy
from hermes_second_brain.domain.query import DEFAULT_LIMIT, EXCERPT_CODE_POINTS, MAX_LIMIT, MIN_LIMIT
from hermes_second_brain.sqlite_fts5 import SqliteFts5Probe
from lifecycle import path_b_check as pbc
from lifecycle.release_bundle_support import load_script

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
README = os.path.join(REPO_ROOT, "README.md")
PYPROJECT = os.path.join(REPO_ROOT, "pyproject.toml")
LICENSE_FILE = os.path.join(REPO_ROOT, "LICENSE")
CLI_CONTRACT = os.path.join(REPO_ROOT, "docs", "CLI_CONTRACT_V1.md")
DOCS_LIFECYCLE = os.path.join(REPO_ROOT, "docs", "lifecycle")

# --------------------------------------------------------------------------------------------------------------------------
# Reading the README
# --------------------------------------------------------------------------------------------------------------------------


def raw():
    with open(README, "rb") as stream:
        return stream.read()


def text():
    return raw().decode("utf-8")


def squeeze(value):
    return " ".join(value.split())


def fenced_blocks(body):
    """[(info string, block text, first line number)] for every ``` fence; the fences must pair up."""
    blocks, inside = [], None
    for number, line in enumerate(body.split("\n"), 1):
        if line.startswith("```"):
            if inside is None:
                inside = (line[3:].strip(), [], number)
            else:
                blocks.append((inside[0], "\n".join(inside[1]) + "\n", inside[2]))
                inside = None
        elif inside is not None:
            inside[1].append(line)
    if inside is not None:
        raise AssertionError("a code fence opened at line %d is never closed" % inside[2])
    return blocks


def prose(body):
    """The text with every fenced block taken out (inline code spans stay)."""
    kept, inside = [], False
    for line in body.split("\n"):
        if line.startswith("```"):
            inside = not inside
        elif not inside:
            kept.append(line)
    return "\n".join(kept)


def section(body, heading):
    start = body.index("\n## %s\n" % heading) + 1
    following = re.search(r"^## ", body[start + 3:], re.MULTILINE)
    return body[start:start + 3 + following.start()] if following else body[start:]


def sentences(value):
    return [part for part in re.split(r"(?<=[.!?])\s+", squeeze(value)) if part]


def pyproject():
    with open(PYPROJECT, "rb") as stream:
        return tomllib.load(stream)


# --------------------------------------------------------------------------------------------------------------------------
# The mermaid check (stdlib; the real renderer is not run)
# --------------------------------------------------------------------------------------------------------------------------

DIRECTIONS = ("TB", "TD", "BT", "RL", "LR")
SHAPES = (("[(", ")]"), ("([", "])"), ("[[", "]]"), ("((", "))"), ("[", "]"), ("(", ")"), ("{", "}"))
EDGE_OPERATORS = ("-.->", "-->", "==>", "---", "--o", "--x")
NODE_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _node(line, position):
    """(id, has a label, position after the node); ValueError when the node text is malformed."""
    found = NODE_ID.match(line, position)
    if not found:
        raise ValueError("a node id was expected at column %d" % (position + 1))
    identifier, position = found.group(), found.end()
    for opener, closer in SHAPES:
        if not line.startswith(opener, position):
            continue
        position += len(opener)
        if line.startswith('"', position):
            end = line.find('"', position + 1)
            if end < 0:
                raise ValueError("a quote is never closed")
            position = end + 1
        else:
            end = position
            while end < len(line) and not line.startswith(closer, end):
                if line[end] in "\"[](){}":
                    raise ValueError("an unquoted label holds a quote or a bracket")
                end += 1
            position = end
        if not line.startswith(closer, position):
            raise ValueError("%r is expected to close the label of %s" % (closer, identifier))
        return identifier, True, position + len(closer)
    return identifier, False, position


def _edge(line, position):
    while position < len(line) and line[position] == " ":
        position += 1
    for operator in EDGE_OPERATORS:
        if line.startswith(operator, position):
            position += len(operator)
            if line.startswith("|", position):
                end = line.find("|", position + 1)
                if end < 0:
                    raise ValueError("an edge label is never closed")
                position = end + 1
            while position < len(line) and line[position] == " ":
                position += 1
            return position
    raise ValueError("an edge operator was expected at column %d" % (position + 1))


def check_flowchart(source):
    """The problems of a mermaid flowchart block (an empty list means the small grammar accepts it)."""
    problems = []
    lines = [line.rstrip() for line in source.split("\n")]
    meaningful = [(number, line) for number, line in enumerate(lines, 1) if line.strip() and not line.strip().startswith("%%")]
    if not meaningful:
        return ["the block is empty"]
    head = re.fullmatch(r"flowchart\s+(\w+)", meaningful[0][1].strip())
    if not head:
        return ["the first line must be `flowchart` and a direction"]
    if head.group(1) not in DIRECTIONS:
        problems.append("the direction %r is not one of %s" % (head.group(1), "/".join(DIRECTIONS)))
    defined, endpoints, edges = set(), [], 0
    for number, line in meaningful[1:]:
        body = line.strip()
        if body.count('"') % 2:
            problems.append("line %d: unbalanced quotes" % number)
            continue
        try:
            position = 0
            while True:
                identifier, labelled, position = _node(body, position)
                endpoints.append((number, identifier))
                if labelled:
                    defined.add(identifier)
                while position < len(body) and body[position] == " ":
                    position += 1
                if position >= len(body):
                    break
                position = _edge(body, position)
                edges += 1
        except ValueError as error:
            problems.append("line %d: %s" % (number, error))
    for number, identifier in endpoints:
        if identifier not in defined:
            problems.append("line %d: %s is used but never defined with a label" % (number, identifier))
    if not edges:
        problems.append("the flowchart has no edge")
    return problems


GOOD_DIAGRAM = 'flowchart LR\n    a["One"] --> b["Two<br/>lines"]\n    b --> c[("Store")]\n    d["Other"] -->|text| c\n'


# --------------------------------------------------------------------------------------------------------------------------
# Form and hygiene
# --------------------------------------------------------------------------------------------------------------------------

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
CLAIM_WORDS = re.compile(r"(?i)\b(supported|certified|production[- ]ready|approved)\b")
STOP_WORDS = frozenset(
    "the a an and or of to in is it you your for on with that this are be as at by from not can if so but no has have".split()
)
# the seven byte strings that scripts/release_bundle.py (HOST_PATH_IN_MEMBER) refuses in every sdist member, README.md included
HOST_PATH_PARTS = ("/home/", "/Users/", "/srv/", "/root/", "/workspace", ".worktrees", "/agent-output")


def fold(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)).casefold()


class FormTest(unittest.TestCase):
    def test_the_file_is_utf_8_with_lf_line_ends_and_exactly_one_trailing_newline(self):
        data = raw()

        data.decode("utf-8")
        self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", data)
        self.assertNotIn(b"\x00", data)
        self.assertTrue(data.endswith(b"\n"))
        self.assertFalse(data.endswith(b"\n\n"))

    def test_the_text_is_english(self):
        body = text()
        words = re.findall(r"[A-Za-z']+", prose(body))
        stop = sum(1 for word in words if word.lower() in STOP_WORDS)

        self.assertGreater(len(words), 400)
        self.assertGreater(stop / len(words), 0.2)
        self.assertEqual(sorted({c for c in body if ord(c) > 127}), ["\u00e9"], "only the accented e of the folding example")

    def test_the_title_and_the_sections_are_there_in_order(self):
        headings = re.findall(r"^#{1,2} (.+)$", prose(text()), re.MULTILINE)

        self.assertEqual(headings[0], "hermes-second-brain")
        self.assertEqual(
            headings[1:],
            ["Status", "How it works", "Install", "Quick start", "How search behaves", "What counts as a note",
             "Using it with Hermes", "Safety", "Exit codes", "Removing it", "License"],
        )

    def test_the_license_section_is_the_last_one(self):
        self.assertTrue(squeeze(text()).endswith("MIT. See the `LICENSE` file."))


class HygieneTest(unittest.TestCase):
    def test_no_e_mail_address(self):
        self.assertEqual(EMAIL.findall(text()), [])
        self.assertNotIn("@", text())

    def test_no_personal_path_and_no_personal_name(self):
        body, folded = text(), fold(text())

        for part in HOST_PATH_PARTS:
            with self.subTest(part=part):
                self.assertNotIn(part, body)
        project = pyproject()["project"]
        names = [word for author in project["authors"] for word in author["name"].split()]
        accounts = [part for url in project["urls"].values() for part in url.split("/")[3:4]]
        for personal in names + accounts + ["cagdas", "pullu"]:
            with self.subTest(personal=personal):
                self.assertNotIn(fold(personal), folded)

    def test_the_readme_passes_the_member_scan_of_the_sdist_verifier(self):
        # `release_bundle.py verify` refuses an sdist member that holds a host path or an e-mail address; README.md is a member.
        script = load_script()

        self.assertIsNone(script.HOST_PATH_IN_MEMBER.search(raw()), "a host path such as /home/you is refused by verify; use /path/to/... placeholders")
        self.assertIsNone(script.EMAIL_IN_MEMBER.search(raw()))

    def test_none_of_the_claim_words(self):
        self.assertIsNone(CLAIM_WORDS.search(text()))
        self.assertIsNone(re.search(r"(?i)\b(is|are|now|fully|officially)\s+(supported|released|production-ready)\b", text()))
        self.assertNotIn("P1 (first retrieval slice) is in progress", text())

    def test_the_old_undecided_and_pre_release_statements_are_gone(self):
        flat = squeeze(text())

        for stale in ("the license is undecided", "undecided", "unlicensed", "private project", "Commands that exist today",
                      "pre-release preparation", "Search is not implemented yet"):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, flat)

    def test_no_other_licence_claim(self):
        self.assertNotRegex(squeeze(text()), r"(?i)\b(apache|gpl|bsd|dual[- ]licen[sc]ed)\b")

    def test_the_readme_does_not_say_that_contributions_are_not_accepted(self):
        flat = squeeze(text()).lower()

        self.assertNotIn("contributions are not accepted", flat)
        self.assertNotIn("not accepting contributions", flat)
        self.assertNotRegex(flat, r"not\s+accept\w*\s+contribut|contribut\w*\s+(are|is)\s+not\s+accept")

    def test_the_readme_is_the_only_user_facing_document_so_it_names_no_file_the_package_does_not_carry(self):
        body = text()
        top_level = [name for name in os.listdir(REPO_ROOT) if name not in (".git", "LICENSE", "README.md")]

        self.assertNotIn("docs/", body)
        for name in top_level:
            with self.subTest(top_level=name):
                pattern = re.escape(name) + ("/" if os.path.isdir(os.path.join(REPO_ROOT, name)) else r"(?![\w-])")
                self.assertIsNone(re.search(r"(?<![\w.-])" + pattern, body), name)
        for directory, _, names in os.walk(os.path.join(REPO_ROOT, "docs")):
            for name in names:
                with self.subTest(document=name):
                    self.assertNotIn(name, body)
        named = set(re.findall(r"(?<![\w.-])([\w-]+\.(?:md|toml|py|json|sha256|txt|cfg|ini|yaml|yml|whl|gz))\b", body))
        self.assertEqual(sorted(named - {"SKILL.md", "reading.md", "config.toml"}), [])
        self.assertNotIn("README.md", body)


class MermaidTest(unittest.TestCase):
    def test_exactly_one_fenced_mermaid_block_and_it_is_a_flowchart_that_passes_the_check(self):
        blocks = [block for block in fenced_blocks(text()) if block[0] == "mermaid"]

        self.assertEqual(len(blocks), 1)
        self.assertEqual(check_flowchart(blocks[0][1]), [])
        self.assertTrue(blocks[0][1].startswith("flowchart "))

    def test_every_fence_has_a_known_language_or_none(self):
        self.assertEqual(sorted({info for info, _, _ in fenced_blocks(text())}), ["", "mermaid", "toml"])

    def test_the_check_accepts_a_good_diagram_and_rejects_these_broken_ones(self):
        self.assertEqual(check_flowchart(GOOD_DIAGRAM), [])
        broken = {
            "no direction": GOOD_DIAGRAM.replace("flowchart LR", "flowchart"),
            "not a flowchart": GOOD_DIAGRAM.replace("flowchart LR", "graph LR"),
            "unknown direction": GOOD_DIAGRAM.replace("flowchart LR", "flowchart XX"),
            "unclosed bracket": GOOD_DIAGRAM.replace('"One"]', '"One"'),
            "unbalanced quote": GOOD_DIAGRAM.replace('"Two<br/>lines"', '"Two<br/>lines'),
            "wrong closer": GOOD_DIAGRAM.replace('("Store")]', '("Store")'),
            "undefined endpoint": GOOD_DIAGRAM + "    c --> zzz\n",
            "a line that is no node and no edge": GOOD_DIAGRAM + "    this is prose\n",
            "an edge with no target": GOOD_DIAGRAM + "    c -->\n",
            "no edge at all": 'flowchart LR\n    a["One"]\n',
            "empty": "",
        }
        for name, source in broken.items():
            with self.subTest(case=name):
                self.assertNotEqual(check_flowchart(source), [])


class LinkTest(unittest.TestCase):
    def test_every_link_image_and_reference_target_is_an_absolute_https_url_and_no_html_anchor_or_image(self):
        body = prose(text())
        targets = re.findall(r"!?\[[^\]]*\]\(\s*<?([^)\s>]*)", body)
        targets += re.findall(r"^\s{0,3}\[[^\]]+\]:\s*<?(\S+)", body, re.MULTILINE)

        self.assertGreaterEqual(len(targets), 1)
        for target in targets:
            with self.subTest(target=target):
                self.assertRegex(target, r"^https://[A-Za-z0-9.-]+/")
        self.assertEqual(len(re.findall(r"\]\(", body)), len(re.findall(r"!?\[[^\]]*\]\(", body)))
        self.assertIsNone(re.search(r"(?i)<\s*(a|img)\b", text()))
        self.assertIsNone(re.search(r"(?i)\bhttp://", text()))

    def test_the_only_link_is_the_hermes_agent_repository(self):
        self.assertEqual(re.findall(r"\]\((https://[^)]*)\)", prose(text())), ["https://github.com/NousResearch/hermes-agent"])


class LicenseTest(unittest.TestCase):
    def test_the_license_section_names_mit_and_the_license_file_and_the_files_agree(self):
        body = squeeze(section(text(), "License"))
        project = pyproject()["project"]

        self.assertIn("MIT", body)
        self.assertIn("`LICENSE`", body)
        self.assertEqual(project["license"], "MIT")
        self.assertEqual(project["license-files"], ["LICENSE"])
        with open(LICENSE_FILE, encoding="utf-8") as stream:
            self.assertEqual(stream.readline().rstrip("\n"), "MIT License")

    def test_the_content_type_of_the_long_description_stays_markdown(self):
        self.assertEqual(pyproject()["project"]["readme"], {"file": "README.md", "content-type": "text/markdown"})


class VersionTest(unittest.TestCase):
    def test_the_python_requirement_equals_requires_python_of_pyproject(self):
        requires = pyproject()["project"]["requires-python"]
        match = re.fullmatch(r">=(\d+\.\d+)", requires)

        self.assertIsNotNone(match, requires)
        self.assertIn("Python %s or newer" % match.group(1), text())
        self.assertEqual(re.findall(r"Python (\d+\.\d+) or newer", text()), [match.group(1)])

    def test_the_version_and_the_alpha_status_equal_the_package(self):
        status = squeeze(section(text(), "Status"))
        project = pyproject()

        self.assertIn("Version %s," % __version__, status)
        self.assertIn("early alpha", status)
        self.assertIn("Development Status :: 3 - Alpha", project["project"]["classifiers"])


# --------------------------------------------------------------------------------------------------------------------------
# Evidence statements: what the README says was run is backed by pass receipts
# --------------------------------------------------------------------------------------------------------------------------


def receipts():
    _, document = pbc.load_documents(DOCS_LIFECYCLE)
    return document["receipts"]


def passing(tool, operating_system, architecture, python=None, method=None, conda=False):
    """Path B receipts of a run in which install, version and doctor passed, for exactly this tool, host and interpreter."""
    found = []
    for item in receipts():
        if item["kind"] != "path-b-run" or item["tool"] != tool:
            continue
        if (item["os"], item["arch"]) != (operating_system, architecture):
            continue
        if any(item["checks"].get(name) != "pass" for name in pbc.REQUIRED_CHECKS):
            continue
        if python is not None and not item["cpython"].startswith(python + "."):
            continue
        if method is not None and not any(method in command for command in item["commands"]):
            continue
        if conda and "conda" not in item["interpreter_path"] + item["tool_location_class"]:
            continue
        found.append(item["id"])
    return found


class EvidenceTest(unittest.TestCase):
    def status(self):
        return squeeze(section(text(), "Status"))

    def test_the_pip_install_on_linux_and_the_mac_is_backed_by_pass_receipts_for_every_interpreter_named(self):
        match = re.search(r"Linux x86_64 \(Python (\d+\.\d+) and (\d+\.\d+)\) and on macOS arm64 \(Python (\d+\.\d+) from conda\)", self.status())

        self.assertIsNotNone(match)
        self.assertIn("installed it with pip", self.status())
        for version in match.group(1, 2):
            with self.subTest(host="Linux", python=version):
                self.assertGreaterEqual(len(passing("pip", "Linux", "x86_64", version)), 1)
        with self.subTest(host="macOS", python=match.group(3)):
            self.assertGreaterEqual(len(passing("pip", "macOS", "arm64", match.group(3), conda=True)), 1)

    def test_the_status_sentence_about_the_isolated_tools_names_both_commands_linux_and_the_wheel_file(self):
        tools = [item for item in sentences(self.status()) if "uv" in item or "pipx" in item]

        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0], "On Linux I also installed it with `uv tool install` and with `pipx install`, both from the wheel file.")
        self.assertNotIn("macOS", tools[0])
        self.assertNotRegex(text(), r"(?i)\buv\s+pip\b")

    def test_uv_tool_install_on_linux_has_pass_receipts_that_ran_that_exact_command_and_none_exists_for_the_mac(self):
        for version in ("3.12", "3.14"):
            with self.subTest(python=version):
                self.assertGreaterEqual(len(passing("uv", "Linux", "x86_64", version, method="uv tool install")), 1)
        self.assertEqual(passing("uv", "macOS", "arm64"), [])
        self.assertFalse([item for item in receipts() if item["tool"] == "uv" and any("uv pip" in c for c in item["commands"])])

    def test_the_install_sentence_names_pipx_install_and_uv_tool_install_linux_and_the_wheel_file_not_pypi(self):
        paragraph = next(item for item in section(text(), "Install").split("\n\n") if "isolated command-line tool" in item)
        install = sentences(paragraph)

        self.assertEqual(len(install), 2)
        self.assertTrue(install[0].startswith("If you prefer an isolated command-line tool, use "))
        self.assertIn("`pipx install hermes-second-brain`", install[0])
        self.assertIn("`uv tool install hermes-second-brain`", install[0])
        self.assertEqual(install[1], "I tried both on Linux, installing from the wheel file rather than from PyPI, and both worked.")
        self.assertNotIn("macOS", " ".join(install))
        self.assertNotRegex(text(), r"(?i)\buv\s+pip\b")

    def test_the_only_thing_the_readme_says_it_has_not_tried_is_windows(self):
        tried = [item for item in sentences(text()) if "have not tried" in item]

        self.assertEqual(tried, ["I have not tried Windows."])

    def test_pipx_install_on_linux_has_pass_receipts_for_every_interpreter_the_readme_names(self):
        for version in ("3.12", "3.14"):
            with self.subTest(python=version):
                self.assertGreaterEqual(len(passing("pipx", "Linux", "x86_64", version, method="pipx install")), 1)
        self.assertEqual(passing("pipx", "macOS", "arm64"), [])

    def test_no_windows_receipt_exists_and_the_readme_says_windows_was_not_tried_exactly_once(self):
        mentions = [item for item in sentences(text()) if "windows" in item.lower()]

        self.assertEqual(mentions, ["I have not tried Windows."])
        for item in receipts():
            self.assertNotIn("windows", item["os"].lower(), item["id"])
        with open(os.path.join(DOCS_LIFECYCLE, "RECORDED_HOST_RESULTS.md"), encoding="utf-8") as stream:
            self.assertNotRegex(stream.read(), r'"os": "[^"]*[Ww]indows')

    def test_the_status_is_short_and_a_record_not_a_promise(self):
        status = self.status()

        for fragment in ("early alpha", "That is a record of what I tried, not a promise that it works elsewhere"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, status)
        self.assertLess(len(status.split()), 90)

    def test_the_removal_command_is_backed_by_a_pass_receipt_of_the_pip_uninstall(self):
        command = "pip " + "un" + "install hermes-second-brain"

        self.assertIn("`%s` removes the program" % command, squeeze(section(text(), "Removing it")))
        for item in receipts():
            if item["tool"] == "pip" and item["kind"] == "path-b-run" and item["os"] == "Linux":
                with self.subTest(receipt=item["id"]):
                    self.assertEqual(item["checks"]["uninstall"], "pass")


# --------------------------------------------------------------------------------------------------------------------------
# Commands, flags and exit codes against the real parser, the enum and the CLI contract
# --------------------------------------------------------------------------------------------------------------------------


def parser_facts():
    import argparse

    parser = build_parser("0")
    commands = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction)).choices
    per_command = {name: {option for action in sub._actions for option in action.option_strings} for name, sub in commands.items()}
    everywhere = set().union(*per_command.values()) | {option for action in parser._actions for option in action.option_strings}
    return set(commands), per_command, everywhere


class CommandTest(unittest.TestCase):
    COMMAND = re.compile(r"(?<![\w/.~-])second-brain\s+([a-z][a-z-]*)")
    FLAG = re.compile(r"(?<![\w-])(--[a-z][a-z-]*)")

    @staticmethod
    def without_config_example():
        """The text with the toml block taken out: its comments are prose about a file, not a shell command (\"second-brain under ...\")."""
        return re.sub(r"```toml\n.*?\n```\n", "", text(), flags=re.DOTALL)

    def test_the_config_example_holds_no_command_and_no_flag(self):
        commands, _, everywhere = parser_facts()
        example = [block for info, block, _ in fenced_blocks(text()) if info == "toml"]

        self.assertEqual(len(example), 1)
        self.assertNotIn(example[0], self.without_config_example())
        self.assertEqual(self.FLAG.findall(example[0]), [])
        self.assertEqual(set(self.COMMAND.findall(example[0])) & commands, set())
        self.assertEqual(self.COMMAND.findall(example[0]), ["under"], "the only match is the plain word in the state.dir comment")

    def test_every_command_the_readme_names_exists_and_it_names_all_five(self):
        commands, _, _ = parser_facts()
        named = set(self.COMMAND.findall(self.without_config_example()))

        self.assertEqual(commands, {"doctor", "status", "index", "search", "install-skill"})
        self.assertEqual(named - commands, set())
        self.assertEqual(commands - named, set())

    def test_every_flag_the_readme_names_exists_in_the_parser(self):
        _, _, everywhere = parser_facts()
        named = set(self.FLAG.findall(text()))

        self.assertEqual(named - everywhere, set())
        self.assertEqual(named, {"--config", "--json", "--limit", "--skill-dir", "--dry-run"})

    def test_a_flag_written_after_a_command_on_the_same_line_belongs_to_that_command(self):
        _, per_command, _ = parser_facts()
        checked = 0
        for line in self.without_config_example().split("\n"):
            found = self.COMMAND.search(line)
            if found:
                for flag in self.FLAG.findall(line[found.end():]):
                    checked += 1
                    with self.subTest(line=line, flag=flag):
                        self.assertIn(flag, per_command[found.group(1)])
        self.assertGreaterEqual(checked, 2)

    def test_install_skill_takes_no_config_and_the_readme_never_pairs_them(self):
        _, per_command, _ = parser_facts()

        self.assertNotIn("--config", per_command["install-skill"])
        self.assertTrue({"--skill-dir", "--dry-run", "--json"} <= per_command["install-skill"])
        self.assertIsNone(re.search(r"install-skill[^\n]*--config", text()))

    def test_search_has_json_and_limit_and_the_old_search_usage_line_is_not_needed(self):
        _, per_command, _ = parser_facts()

        self.assertTrue({"--json", "--limit", "--config"} <= per_command["search"])
        self.assertIn("second-brain search sqlite keyword", text())
        self.assertIn("`--limit N` (1 to 50, default 10)", text())


class ExitCodeTest(unittest.TestCase):
    # README number -> (ErrorCode name, words of the README that say what it means, a word the contract row must hold)
    LISTED = {
        3: ("CONFIG_INVALID", "a bad or missing config", "config"),
        4: ("FTS5_UNAVAILABLE", "SQLite has no FTS5", "fts5"),
        5: ("INDEX_MISSING", "you have not built an index yet", "no index"),
        6: ("INDEX_CORRUPT", "the index is damaged or belongs to another notes folder", "different source root"),
        7: ("QUERY_INVALID", "the search query is not valid", "query"),
        8: ("IO_ERROR", "an I/O error", "cannot"),
        9: ("SOURCE_NOT_READ_ONLY", "the notes folder is not read only while `mode = \"agent\"` is set", "read-only"),
        10: ("INDEX_INCOMPLETE", "the index was built but some files could not be indexed", "some files could not be indexed"),
        11: ("SKILL_DIR_INVALID", "an unusable target folder", "install-skill"),
        12: ("SKILL_TARGET_FOREIGN", "an existing file that is different", "other bytes"),
        13: ("SKILL_INTEGRITY", "a failed integrity check on the packaged skill", "recorded sha-256"),
    }

    def contract_rows(self):
        with open(CLI_CONTRACT, encoding="utf-8") as stream:
            rows = re.findall(r"^\| (\d+) \| (`[A-Z0-9_]+`|-) \| (.*) \|$", stream.read(), re.MULTILINE)
        return {int(number): (name.strip("`"), meaning) for number, name, meaning in rows}

    def segments(self):
        """[(list of listed numbers, text after the last number of the run)] for the codes written as `n` in the section."""
        body = squeeze(section(text(), "Exit codes"))
        # the closing sentence about --json names the usage error `2` again; it is not a listed code (pinned by the JSON test)
        body, separator, closing = body.partition(" With `--json`")
        self.assertEqual((separator, re.findall(r"`(\d+)`", closing)), (" With `--json`", ["2"]))
        tokens = list(re.finditer(r"`(\d+)`", body))
        runs, index = [], 0
        while index < len(tokens):
            run = [tokens[index]]
            while index + 1 < len(tokens) and re.fullmatch(r"(, | and )", body[tokens[index].end():tokens[index + 1].start()]):
                index += 1
                run.append(tokens[index])
            end = tokens[index + 1].start() if index + 1 < len(tokens) else len(body)
            runs.append(([int(token.group(1)) for token in run], body[run[-1].end():end]))
            index += 1
        return runs

    def test_every_listed_code_equals_the_enum_exit_mapping_and_the_contract_table_three_ways(self):
        rows = self.contract_rows()
        listed = [number for numbers, _ in self.segments() for number in numbers]

        self.assertEqual(listed, [0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13])
        for number in listed:
            with self.subTest(code=number):
                if number in (0, 2):
                    self.assertIn(number, rows)
                    continue
                name, words, keyword = self.LISTED[number]
                self.assertEqual(exit_code_for(ErrorCode[name]), number)
                self.assertEqual(rows[number][0], name)
                self.assertIn(keyword, rows[number][1].lower())

    def test_every_listed_code_is_followed_by_its_meaning_in_the_readme(self):
        for numbers, following in self.segments():
            for number in numbers:
                if number in self.LISTED:
                    with self.subTest(code=number):
                        self.assertIn(self.LISTED[number][1], following)
        self.assertIn("`0` means success. `2` is a usage error.", squeeze(section(text(), "Exit codes")))
        self.assertEqual(self.contract_rows()[0][1], "Success.")
        self.assertEqual(self.contract_rows()[2][1], "Usage error (argparse).")

    def test_the_readme_lists_no_code_the_contract_does_not_have(self):
        self.assertEqual(set(number for numbers, _ in self.segments() for number in numbers) - set(self.contract_rows()), set())


# --------------------------------------------------------------------------------------------------------------------------
# Config facts and numbers against the real loader and the code constants
# --------------------------------------------------------------------------------------------------------------------------


def toml_example():
    blocks = [block for info, block, _ in fenced_blocks(text()) if info == "toml"]
    assert len(blocks) == 1
    return blocks[0]


class ConfigTest(unittest.TestCase):
    def test_the_config_example_parses_and_loads_through_the_real_validator(self):
        raw_config = tomllib.loads(toml_example())
        config = validate_config(raw_config, "/default/state")

        self.assertEqual(raw_config["schema_version"], SCHEMA_VERSION)
        self.assertTrue(os.path.isabs(config.source_root))
        self.assertTrue(os.path.isabs(config.state_dir))
        self.assertEqual(config.scan.exclude, ("drafts",))
        self.assertEqual(config.mode, "standalone")
        self.assertEqual(set(raw_config), {"schema_version", "source", "state", "scan"})

    def test_the_example_paths_are_absolute_placeholders_that_the_sdist_verifier_accepts(self):
        raw_config = tomllib.loads(toml_example())

        for key, value in (("source.root", raw_config["source"]["root"]), ("state.dir", raw_config["state"]["dir"])):
            with self.subTest(key=key):
                self.assertTrue(value.startswith("/path/to/"), value)
                self.assertTrue(os.path.isabs(value))
        self.assertNotEqual(raw_config["source"]["root"], raw_config["state"]["dir"])

    def test_the_state_dir_comment_of_the_example_states_the_default_the_loader_really_has(self):
        comment = re.search(r"^dir = .*?# (.*)$", toml_example(), re.MULTILINE).group(1)

        self.assertEqual(comment, "optional; default: second-brain under $XDG_STATE_HOME, else ~/.local/state")
        with tempfile.TemporaryDirectory() as home:
            xdg = os.path.join(home, "xdg")
            expanduser = lambda path: path.replace("~", home, 1)
            self.assertEqual(TomlConfigSource({"XDG_STATE_HOME": xdg}, expanduser=expanduser).default_state_dir(), os.path.join(xdg, "second-brain"))
            self.assertEqual(TomlConfigSource({}, expanduser=expanduser).default_state_dir(), os.path.join(home, ".local", "state", "second-brain"))
            self.assertEqual(TomlConfigSource({"XDG_STATE_HOME": "relative"}, expanduser=expanduser).default_state_dir(),
                             os.path.join(home, ".local", "state", "second-brain"))

    def test_the_default_config_path_the_environment_variable_and_the_keys_the_text_names_exist(self):
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, ".config", "second-brain"))
            expected = os.path.join(home, ".config", "second-brain", "config.toml")
            with open(expected, "w", encoding="utf-8") as stream:
                stream.write("schema_version = 1\n")
            located = TomlConfigSource({}, expanduser=lambda path: path.replace("~", home, 1)).locate(None)
        agent = validate_config(
            {"schema_version": 1, "source": {"root": "/n"}, "scan": {"use_default_excludes": False}, "security": {"mode": "agent"}}, "/s"
        )

        self.assertIn("Create `~/.config/second-brain/config.toml`", text())
        self.assertEqual(located.path, expected)
        self.assertEqual(CONFIG_ENV_VAR, "SECOND_BRAIN_CONFIG")
        self.assertIn("`SECOND_BRAIN_CONFIG` environment variable", text())
        self.assertFalse(agent.scan.use_default_excludes)
        self.assertEqual(agent.mode, "agent")
        self.assertIn("agent", MODES)
        for fragment in ("`use_default_excludes = false`", "`mode = \"agent\"` under `[security]`", "`scan.exclude`"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text())

    def test_the_environment_variable_is_read_and_the_config_flag_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            source = TomlConfigSource({CONFIG_ENV_VAR: os.path.join(folder, "from-env.toml")})

            self.assertEqual(source.locate(None).path, os.path.join(folder, "from-env.toml"))
            self.assertEqual(source.locate(os.path.join(folder, "flag.toml")).path, os.path.join(folder, "flag.toml"))


class NumberTest(unittest.TestCase):
    def test_the_passage_size_is_the_chunking_constant_everywhere_the_readme_states_it(self):
        stated = [int(number.replace(",", "")) for number in re.findall(r"([\d,]+) characters", text())]

        # two statements of the passage size (diagram label, search section) and one of the excerpt length (introduction)
        self.assertEqual(sorted(stated), sorted([chunking.MAX_CHUNK_CODE_POINTS] * 2 + [EXCERPT_CODE_POINTS]))
        self.assertEqual(chunking.MAX_CHUNK_CODE_POINTS, 1100)
        self.assertEqual(EXCERPT_CODE_POINTS, 600)

    def test_the_note_size_limit_is_the_scan_constant(self):
        self.assertEqual(re.findall(r"(\d+) MiB", text()), ["8"])
        self.assertEqual(scan.MAX_NOTE_BYTES, 8 * 1024 * 1024)

    def test_the_limit_range_and_default_are_the_query_constants(self):
        found = re.search(r"`--limit N` \((\d+) to (\d+), default (\d+)\)", text())

        self.assertEqual(tuple(int(part) for part in found.groups()), (MIN_LIMIT, MAX_LIMIT, DEFAULT_LIMIT))

    def test_the_archive_names_and_the_dot_rule_are_what_the_exclusion_policy_does(self):
        named = re.search(r"folders called `(\w+)`, `(\w+)` or `(\w+)`", text()).groups()
        policy, open_policy = ExclusionPolicy(), ExclusionPolicy(use_default_excludes=False)

        self.assertEqual(sorted(named), ["_archive", "archive", "archives"])
        for name in named:
            with self.subTest(folder=name):
                self.assertTrue(policy.excludes((name,), True))
                self.assertTrue(policy.excludes((name, "x.md"), False))
                self.assertFalse(policy.excludes((name,), False), "a file with that name is a note, the rule is for folders")
                self.assertFalse(open_policy.excludes((name,), True))
        for name in (".git", ".obsidian", ".DS_Store"):
            with self.subTest(dot=name):
                self.assertIn("`%s`" % name, text())
                self.assertTrue(policy.excludes((name,), True) and policy.excludes((name,), False))
                self.assertFalse(open_policy.excludes((name,), False))

    def test_the_note_suffixes_and_letter_case(self):
        self.assertIn("ending in `.md` or `.markdown`, in any letter case", text())
        self.assertTrue(all(scan.is_note_name(name) for name in ("a.md", "A.MD", "a.markdown", "a.Markdown")))
        self.assertFalse(any(scan.is_note_name(name) for name in ("a.txt", ".md", "a.mdx", "a")))

    def test_the_glob_rules_the_readme_states(self):
        self.assertTrue(ExclusionPolicy(["drafts"]).excludes(("a", "b", "drafts", "x.md"), False), "a name without a slash matches at any depth")
        self.assertTrue(ExclusionPolicy(["a/**/x.md"]).excludes(("a", "b", "c", "x.md"), False))
        self.assertTrue(ExclusionPolicy(["a/**/x.md"]).excludes(("a", "x.md"), False), "`**` matches any number of folders, also none")
        self.assertFalse(ExclusionPolicy(["drafts"], use_default_excludes=True).excludes(("keep.md",), False), "a glob only removes what it matches")


# --------------------------------------------------------------------------------------------------------------------------
# What the README says the program does, run through the real CLI in a temp dir
# --------------------------------------------------------------------------------------------------------------------------


def run(argv, environment):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = main(argv, environment=environment)
        except SystemExit as stop:
            code = stop.code
    return code, stdout.getvalue(), stderr.getvalue()


def example():
    """(note text, printed hit line, printed excerpt lines) of the README's `A result looks like this` block."""
    for info, block, _ in fenced_blocks(text()):
        lines = block.rstrip("\n").split("\n")
        if info == "" and re.fullmatch(r"1\. \S+:\d+-\d+  \S+", lines[0]):
            return "\n".join(line[4:] for line in lines[1:]) + "\n", lines[0], [line.rstrip() for line in lines[1:]]
    raise AssertionError("the printed example is not in the README")


class Workspace(unittest.TestCase):
    NOTES = {}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = os.path.realpath(temporary.name)
        self.notes = os.path.join(self.root, "notes")
        self.state = os.path.join(self.root, "state")
        os.makedirs(self.notes)
        self.environment = {"XDG_CONFIG_HOME": os.path.join(self.root, "xdg-config"), "XDG_STATE_HOME": os.path.join(self.root, "xdg-state")}
        self.config = os.path.join(self.root, "config.toml")
        config = toml_example()
        config = re.sub(r'^root = "[^"]*"', "root = " + json.dumps(self.notes), config, flags=re.MULTILINE)
        config = re.sub(r'^dir = "[^"]*"', "dir = " + json.dumps(self.state), config, flags=re.MULTILINE)
        with open(self.config, "w", encoding="utf-8") as stream:
            stream.write(config)
        for relative, content in self.NOTES.items():
            self.put(relative, content)

    def put(self, relative, content):
        path = os.path.join(self.notes, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as stream:
            stream.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def cli(self, *argv, config=True):
        arguments = list(argv)
        if config:
            arguments[1:1] = ["--config", self.config]
        return run(arguments, self.environment)

    def hits(self, *words):
        code, out, err = self.cli("search", "--json", *words)
        self.assertEqual((code, err), (0, ""), out)
        return [item["source_path"] for item in json.loads(out)["results"]]


class PrintedExampleTest(Workspace):
    def setUp(self):
        self.NOTES = {"reading.md": example()[0]}
        super().setUp()

    def test_the_example_note_the_config_and_the_printed_hit_run_through_index_search_and_doctor(self):
        _, readme_hit, readme_excerpt = example()

        self.assertEqual(self.cli("index")[0], 0)
        code, out, err = self.cli("search", "sqlite", "keyword")
        lines = out.rstrip("\n").split("\n")

        self.assertEqual((code, err), (0, ""))
        shape = re.compile(r"1\. reading\.md:1-7  (\d(?:\.\d+)?e-\d\d)")
        self.assertRegex(lines[0], shape)
        self.assertRegex(readme_hit, shape)
        self.assertEqual([line.rstrip() for line in lines[1:]], readme_excerpt)
        real, printed = float(shape.fullmatch(lines[0]).group(1)), float(shape.fullmatch(readme_hit).group(1))
        self.assertTrue(0 < real < 1e-3 and 0 < printed < 1e-3, "a small positive number, around 1e-6 for common words")
        if real != printed:
            self.assertIn("(the score will differ with your notes)", text(), "the printed score is not the real one, so the README must say so")

    def test_doctor_prints_the_ok_fts5_line_the_readme_shows_and_the_failure_wording_matches_the_code(self):
        code, out, _ = self.cli("doctor")
        shown = re.search(r"`(ok {4}fts5)` followed by your SQLite and Python versions", text())

        self.assertEqual(code, 0)
        self.assertIsNotNone(shown)
        self.assertRegex(out.split("\n")[0], r"^" + shown.group(1) + r": SQLite \d+(\.\d+)+; Python \d+\.\d+")
        self.assertNotIn("the other commands will too", text())

    def test_the_example_scores_are_plain_keyword_matches_every_word_must_be_in_the_same_note(self):
        self.put("only-sqlite.md", "sqlite alone\n")
        self.put("only-keyword.md", "keyword alone\n")
        self.cli("index")

        self.assertEqual(self.hits("sqlite", "keyword"), ["reading.md"])
        self.assertEqual(sorted(self.hits("sqlite")), ["only-sqlite.md", "reading.md"])


class BehaviourTest(Workspace):
    NOTES = {
        "cafe.md": "Caf\u00e9 au lait with tomatoes\n",
        "turkish.md": "\u0130stanbul ve \u0131s\u0131 ile Istanbul\n",
        "sub/deep.md": "zzdeep\n",
        "upper.MD": "zzupper\n",
        "ext.markdown": "zzmarkdown\n",
        "plain.txt": "zztext\n",
        ".hidden/h.md": "zzhidden\n",
        ".dot.md": "zzdotfile\n",
        "archive/a.md": "zzarchive\n",
        "Archives/b.md": "zzarchives\n",
        "_archive/c.md": "zzunderscore\n",
        "drafts/d.md": "zzdrafts\n",
    }

    def setUp(self):
        super().setUp()
        outside = os.path.join(self.root, "outside.md")
        with open(outside, "w", encoding="utf-8") as stream:
            stream.write("zzsymlink\n")
        self.symlinks = True
        try:
            os.symlink(outside, os.path.join(self.notes, "link.md"))
        except (OSError, NotImplementedError):
            self.symlinks = False
        self.assertEqual(self.cli("index")[0], 0)

    def test_the_scan_skips_what_the_readme_says_it_skips_and_reads_what_it_says_it_reads(self):
        for word in ("zzdeep", "zzupper", "zzmarkdown"):
            with self.subTest(read=word):
                self.assertEqual(len(self.hits(word)), 1)
        skipped = ["zztext", "zzhidden", "zzdotfile", "zzarchive", "zzarchives", "zzunderscore", "zzdrafts"]
        if self.symlinks:
            skipped.append("zzsymlink")
        for word in skipped:
            with self.subTest(skipped=word):
                self.assertEqual(self.hits(word), [])

    def test_case_accents_and_the_two_turkish_i_are_folded_and_stemming_is_not_done(self):
        accent = re.search(r'"(\w+)" finds "(\w+)"', text()).groups()
        stem = re.search(r'search for "(\w+)" you will not find "(\w+)"', text()).groups()

        self.assertEqual(accent, ("cafe", "Caf\u00e9"))
        self.assertEqual(self.hits(accent[0]), ["cafe.md"])
        self.assertEqual(self.hits(accent[1].upper()), ["cafe.md"])
        self.assertEqual(self.hits(stem[0]), [])
        self.assertEqual(self.hits(stem[1]), ["cafe.md"])
        self.assertEqual(self.hits("istanbul"), ["turkish.md"])
        self.assertEqual(self.hits("isi"), ["turkish.md"])

    def test_limit_and_json_do_what_the_readme_says(self):
        for number in range(12):
            self.put("many/n%02d.md" % number, "zzmany word\n")
        self.cli("index")

        self.assertEqual(len(self.hits("zzmany")), 10)
        code, out, _ = self.cli("search", "--json", "--limit", "3", "zzmany")
        self.assertEqual((code, len(json.loads(out)["results"])), (0, 3))
        self.assertEqual(self.cli("search", "--limit", str(MAX_LIMIT + 1), "zzmany")[0], 7)

    def test_status_says_fresh_or_stale_and_how_many_notes_were_added_changed_or_deleted(self):
        code, out, _ = self.cli("status", "--json")
        fresh = json.loads(out)["index"]
        self.put("new.md", "zznew\n")
        self.put("cafe.md", "Caf\u00e9 changed\n")
        os.remove(os.path.join(self.notes, "sub", "deep.md"))
        stale = json.loads(self.cli("status", "--json")[1])["index"]

        self.assertEqual((code, fresh["state"]), (0, "fresh"))
        self.assertEqual((stale["state"], stale["added"], stale["updated"], stale["deleted"]), ("stale", 1, 1, 1))
        self.assertIn("`fresh` or `stale`", text())
        self.cli("index")
        self.assertEqual(json.loads(self.cli("status", "--json")[1])["index"]["state"], "fresh")

    def test_a_note_that_is_not_utf_8_is_a_scan_error_that_status_counts_and_index_exits_10(self):
        self.put("bad.md", b"\xff\xfe broken\n")
        code, out, _ = self.cli("index")
        status = self.cli("status")[1]

        self.assertEqual(code, 10)
        self.assertIn("source scan errors: 1", status)
        self.assertIn("could not be indexed", out + self.cli("index", "--json")[1])


class ExitCodeBehaviourTest(Workspace):
    def test_the_codes_the_readme_lists_are_what_the_program_returns_where_a_temp_dir_can_provoke_them(self):
        self.put("a.md", "zza\n")
        before = self.cli("search", "zza")[0]
        self.assertEqual(before, 5, "no index built yet")
        self.assertEqual(self.cli("index")[0], 0)
        self.assertEqual(self.cli("search", "zza")[0], 0)
        self.assertEqual(self.cli("search", "   ")[0], 7)
        self.assertEqual(self.cli("search", config=False)[0], 2, "no query is a usage error")
        self.assertEqual(self.cli("doctor", "--bogus")[0], 2)
        missing = run(["status", "--config", os.path.join(self.root, "missing.toml")], self.environment)
        self.assertEqual(missing[0], 3)

    def test_with_json_the_errors_of_the_other_codes_are_json_on_stdout_and_a_usage_error_is_plain_text(self):
        sentence = "With `--json` the errors of the other codes are printed as JSON on stdout; a usage error (`2`) is still plain text from the argument parser."
        self.assertIn(sentence, squeeze(section(text(), "Exit codes")))
        self.assertNotIn("the error is printed as JSON", text())
        self.put("a.md", "zza\n")
        missing = os.path.join(self.root, "missing.toml")

        code, out, err = run(["search", "--json", "--config", missing, "x"], self.environment)
        self.assertEqual((code, err), (3, ""))
        self.assertEqual(json.loads(out)["error"]["code"], "CONFIG_INVALID")
        code, out, err = self.cli("search", "--json", "zza")
        self.assertEqual((code, err), (5, ""))
        self.assertEqual(json.loads(out)["error"]["code"], "INDEX_MISSING")
        self.cli("index")
        code, out, err = self.cli("search", "--json", "   ")
        self.assertEqual((code, err), (7, ""))
        self.assertEqual(json.loads(out)["error"]["code"], "QUERY_INVALID")
        for usage in (("search", "--json"), ("doctor", "--json", "--bogus"), ("search", "--json", "--limit", "x", "zza")):
            with self.subTest(usage=usage):
                code, out, err = self.cli(*usage)
                self.assertEqual((code, out), (2, ""), "a usage error prints nothing on stdout, with or without --json")
                self.assertIn("usage:", err)
                with self.assertRaises(ValueError):
                    json.loads(err)


class Fts5MissingTest(Workspace):
    NOTES = {"a.md": "zza\n"}

    def cli(self, *argv, config=True):
        # SQLite refuses FTS5 for the probe the composition root builds; nothing else is replaced
        def no_fts5():
            raise sqlite3.OperationalError("no such module: fts5")

        with mock.patch("hermes_second_brain.composition.SqliteFts5Probe", lambda: SqliteFts5Probe(no_fts5)):
            return super().cli(*argv, config=config)

    def test_the_readme_says_doctor_fails_index_and_search_exit_with_the_fts5_code_and_status_and_install_skill_do_not_need_it(self):
        code = exit_code_for(ErrorCode.FTS5_UNAVAILABLE)
        install = squeeze(section(text(), "Install"))

        self.assertEqual(code, 4)
        self.assertIn("If FTS5 is missing, `doctor` fails, and `index` and `search` exit with code %d." % code, install)
        self.assertIn("`status` and `install-skill` do not need it.", install)
        self.assertNotIn("the other commands will too", text())
        self.assertIn("`%d` means SQLite has no FTS5" % code, squeeze(section(text(), "Exit codes")))

    def test_without_fts5_doctor_fails_index_and_search_exit_4_and_status_and_install_skill_still_work(self):
        self.assertTrue(SqliteFts5Probe().probe().available, "this interpreter has FTS5; only the probe of the run below is replaced")

        doctor_code, doctor_out, _ = self.cli("doctor")
        self.assertEqual(doctor_code, 1)
        self.assertRegex(doctor_out, r"^FAIL {2}fts5: ")
        self.assertEqual(self.cli("index")[0], exit_code_for(ErrorCode.FTS5_UNAVAILABLE))
        self.assertEqual(self.cli("search", "zza")[0], exit_code_for(ErrorCode.FTS5_UNAVAILABLE))
        code, out, _ = self.cli("status", "--json")
        self.assertEqual(code, 0, out)
        self.assertIn("index", json.loads(out))
        skills = os.path.join(self.root, "skills")
        os.makedirs(skills)
        self.assertEqual(self.cli("install-skill", "--skill-dir", skills, config=False)[0], 0)


class ExcerptTest(Workspace):
    @staticmethod
    def paragraph(letter):
        return " ".join([letter * 9] * 50)  # 499 characters

    def test_the_introduction_says_a_hit_carries_an_excerpt_of_at_most_the_code_constant_and_never_the_passage_itself(self):
        introduction = squeeze(text().split("\n## ")[0])
        hit = [part for part in sentences(introduction) if part.startswith("Every hit comes back with")]

        self.assertEqual(len(hit), 1)
        self.assertIn("an excerpt: the beginning of the passage, at most its first %d characters." % EXCERPT_CODE_POINTS, hit[0])
        self.assertIn("The line range covers the whole passage, so a long passage is shown only in part.", introduction)
        for wrong in ("the passage itself", "and the passage", "the full passage", "the entire passage", "the whole text"):
            with self.subTest(wrong=wrong):
                self.assertNotIn(wrong, squeeze(text()))
        self.assertIn('hits["Cited passages<br/>path, lines, SHA-256, excerpt"]', text())

    def test_a_long_passage_is_one_hit_whose_line_range_is_the_whole_passage_and_whose_excerpt_is_cut_at_the_constant(self):
        first, second = self.paragraph("a"), self.paragraph("b")
        self.assertLessEqual(len(first) + len(second) + 2, chunking.MAX_CHUNK_CODE_POINTS)
        self.assertGreater(len(first) + len(second) + 2, EXCERPT_CODE_POINTS)
        self.put("long.md", "%s\n\n%s\n" % (first, second))
        self.assertEqual(self.cli("index")[0], 0)

        code, out, err = self.cli("search", "--json", "aaaaaaaaa", "bbbbbbbbb")
        results = json.loads(out)["results"]

        self.assertEqual((code, err, len(results)), (0, "", 1))
        hit = results[0]
        self.assertEqual((hit["line_start"], hit["line_end"]), (1, 3), "the line range covers the whole passage")
        self.assertEqual(len(hit["excerpt"]), EXCERPT_CODE_POINTS)
        self.assertTrue(hit["excerpt"].startswith(first), "the excerpt is the beginning of the passage")
        self.assertNotIn(second, hit["excerpt"])

    def test_a_short_passage_is_shown_whole(self):
        self.put("short.md", "# Title\n\nzzshort text\n")
        self.cli("index")

        hit = json.loads(self.cli("search", "--json", "zzshort")[1])["results"][0]

        self.assertEqual(hit["excerpt"].strip(), "# Title\n\nzzshort text")
        self.assertLess(len(hit["excerpt"]), EXCERPT_CODE_POINTS)


class InstallSkillBehaviourTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.skills = os.path.join(os.path.realpath(temporary.name), "skills")
        os.makedirs(self.skills)
        self.environment = {"XDG_CONFIG_HOME": os.path.join(temporary.name, "c"), "XDG_STATE_HOME": os.path.join(temporary.name, "s")}

    def install(self, *extra, directory=None):
        return run(["install-skill", "--skill-dir", directory or self.skills, *extra], self.environment)

    def test_dry_run_writes_nothing_a_real_run_writes_exactly_one_file_and_a_different_file_is_never_replaced(self):
        self.assertEqual(self.install("--dry-run")[0], 0)
        self.assertEqual(os.listdir(self.skills), [])
        self.assertEqual(self.install()[0], 0)
        self.assertEqual(os.listdir(self.skills), ["second-brain"])
        self.assertEqual(os.listdir(os.path.join(self.skills, "second-brain")), ["SKILL.md"])
        target = os.path.join(self.skills, "second-brain", "SKILL.md")
        with open(target, "wb") as stream:
            stream.write(b"mine\n")

        self.assertEqual(self.install()[0], 12)
        with open(target, "rb") as stream:
            self.assertEqual(stream.read(), b"mine\n")

    def test_an_identical_file_is_left_as_it_is_with_exit_0_and_a_different_one_is_refused_with_exit_12(self):
        sentence = ("It never overwrites a file that is already there (an identical file is left as it is and a different one is refused "
                    "with an error), and `--dry-run` shows what it would do without writing anything.")
        self.assertIn(sentence, squeeze(text()))
        self.assertNotIn("(it exits with an error instead)", text())
        self.assertEqual(self.install()[0], 0)
        target = os.path.join(self.skills, "second-brain", "SKILL.md")
        with open(target, "rb") as stream:
            first = stream.read()
        before = os.stat(target).st_mtime_ns

        code, out, err = self.install()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("unchanged", out)
        self.assertEqual(os.stat(target).st_mtime_ns, before)
        with open(target, "rb") as stream:
            self.assertEqual(stream.read(), first)
        with open(target, "wb") as stream:
            stream.write(first + b"x")
        self.assertEqual(self.install()[0], exit_code_for(ErrorCode.SKILL_TARGET_FOREIGN))
        with open(target, "rb") as stream:
            self.assertEqual(stream.read(), first + b"x")

    def test_the_folder_must_exist_and_be_absolute_and_install_skill_reads_no_config(self):
        self.assertEqual(self.install(directory=os.path.join(self.skills, "absent"))[0], 11)
        self.assertEqual(self.install(directory="relative/dir")[0], 11)
        self.assertEqual(run(["install-skill", "--skill-dir", self.skills, "--config", "x"], self.environment)[0], 2)
        for fragment in ("The folder must already exist and be an absolute path", "never overwrites a file that is already there",
                         "Copying the file does not prove that your Hermes loads it"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, squeeze(text()))


if __name__ == "__main__":
    unittest.main()
