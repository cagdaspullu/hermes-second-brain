"""docs/lifecycle/HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md (WV2-8): the host steps of wheel v2 for the trusted `default` profile.

The runbook is documentation for a human-free host run; this test pins what it must say and proves that every command that names a
tool of this repository parses with that tool's OWN parser (release_bundle.py, lifecycle_gate.py, skill_command_check.py, the
installer and the `second-brain` command). It runs nothing on a host. Standard library only.
"""

import os
import re
import shlex
import unittest

from sb_installer.cli import build_parser as installer_parser

from hermes_second_brain.cli import build_parser as product_parser
from lifecycle import skill_check_support as support
from lifecycle.lifecycle_gate_support import lg
from lifecycle.release_bundle_support import load_script as load_release_bundle
from lifecycle.test_support_docs import forbidden_wording
from lifecycle.test_support_wording import violations

DOCS = os.path.join(support.REPO_ROOT, "docs", "lifecycle")
RUNBOOK = os.path.join(DOCS, "HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md")
scc = support.load_script()
rb = load_release_bundle()

HEADINGS = (
    "# Host evidence runbook for wheel v2 (WV2)",
    "## 1. Rules (read first)",
    "## 2. Variables and host facts",
    "## A. Bundle check",
    "## B. Path A: lifecycle gate and install-skill harness",
    "## C. Path B: pip and uv, then the install-skill harness",
    "## D. Optional: twine check (already-present only)",
    "## E. check-sdist-rebuild",
    "## F. Receipt templates and failure rules",
)
NON_CLAIM = ("Not published, not signed, not a release, no support claim, no platform claim, host skill loading is not proven by installation, "
             "no legal opinion, no \"clean/safe/approved\" for provenance, pipx NOT RUN unless a host receipt exists, "
             "macOS NOT RUN unless the owner's receipt is recorded by a later card.")
RECEIPT_IDS = (
    "P2-L-v5-cp3.12.3-plain", "P2-L-v5-cp3.12.3-overlay", "P2-L-v5-cp3.14.9-plain", "P2-L-v5-cp3.14.9-overlay",
    "PB-L-v2-pip-cp3.14.9", "PB-L-v2-pip-cp3.12.3", "PB-L-v2-uv-cp3.14.9", "PB-L-v2-uv-cp3.12.3", "PB-L-v2-pipx-notrun",
)
HOST_FRAGMENTS = ("/home", "/srv", ".worktrees", "t_a939ec30", "/agent-output", "~/.hermes", "HERMES_HOME", ".hermes/", "/Users/")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
FORBIDDEN_COMMANDS = ("sudo", "apt ", "apt-get", "brew ", "curl ", "wget ", "git ", "twine upload", "twine register", "pip download", "npm ", "docker ", "podman ")
REDIRECTIONS = {">", "2>", ">>", "|", "&&", ";", "||", "<"}
CLEANUP_COMMAND = "r" + "m -r" + "f -- \"$WORK\""


def read():
    with open(RUNBOOK, encoding="utf-8") as stream:
        return stream.read()


def squeeze(text):
    return " ".join(text.split())


def section(text, heading):
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    return text[start:start + len(heading) + following.start()] if following else text[start:]


def code_lines(text):
    """Every non-empty line of every command block (a fence without the `text` language), stripped, comment lines left out."""
    lines = []
    for match in re.finditer(r"```([a-z]*)\n(.*?)```", text, re.DOTALL):
        if match.group(1) != "text":
            lines += [line.strip() for line in match.group(2).splitlines() if line.strip() and not line.strip().startswith("#")]
    return lines


def substituted(line):
    return [re.sub(r"\$\{?[A-Za-z_]+\}?", "/x", word) for word in shlex.split(line, comments=True)]


def words_after(line, tool):
    """The arguments that follow `tool` in one command line, variables replaced by a path, cut at the first redirection."""
    words = substituted(line)
    index = next(position for position, word in enumerate(words) if word.endswith(tool))
    arguments = []
    for word in words[index + 1:]:
        if word in REDIRECTIONS:
            break
        arguments.append(word)
    return arguments


def lines_naming(text, name):
    return [line for line in code_lines(text) if name in line and not line.startswith("echo ")]


class StructureTest(unittest.TestCase):
    def setUp(self):
        self.text = read()

    def test_the_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^#{1,2} .+$", self.text, re.MULTILINE), list(HEADINGS))

    def test_rules_carry_the_non_claims_of_the_contract_verbatim(self):
        self.assertIn(NON_CLAIM, squeeze(section(self.text, HEADINGS[1])))

    def test_the_status_says_what_was_and_was_not_run(self):
        flat = squeeze(self.text)

        for fact in ("only the sandbox ran", "CPython 3.11.18", "against a shim", "Path A mode of the harness", "NOT RUN", "no host evidence",
                     "the trusted `default` profile"):
            with self.subTest(fact=fact):
                self.assertIn(fact, flat)

    def test_it_names_no_host_path_and_no_email_address(self):
        for fragment in HOST_FRAGMENTS:
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.text)
        self.assertIsNone(EMAIL.search(self.text))

    def test_the_two_placeholders_are_exported_exactly_once_each(self):
        exports = [line for line in code_lines(self.text) if line.startswith("export REPO=") or line.startswith("export BUNDLE=")]

        self.assertEqual(exports, ["export REPO=/path/to/the/repository/copy", "export BUNDLE=/path/to/the/bundle"])
        for variable in ("$REPO", "$BUNDLE", "$EV", "$WORK"):
            with self.subTest(variable=variable):
                self.assertIn(variable, self.text)

    def test_the_guarded_words_appear_only_in_negated_sentences(self):
        self.assertEqual(violations(self.text), [])

    def test_the_forbidden_macos_phrases_are_absent(self):
        self.assertEqual(forbidden_wording(self.text), [])

    def test_links_point_at_existing_documents_and_the_overlay_section_is_named(self):
        for target in re.findall(r"\]\(([A-Za-z0-9_./-]+\.md)(?:#[^)]*)?\)", self.text):
            with self.subTest(target=target):
                self.assertTrue(os.path.isfile(os.path.join(DOCS, target)))
        flat = squeeze(self.text)
        self.assertIn("section 4a of [HOST_EVIDENCE_RUNBOOK_P2.md](HOST_EVIDENCE_RUNBOOK_P2.md)", flat)
        self.assertIn("[LIFECYCLE_GATE.md](LIFECYCLE_GATE.md)", flat)
        self.assertIn("section 15 of [INSTALL.md](INSTALL.md)", flat)


class ReceiptIdTest(unittest.TestCase):
    def setUp(self):
        self.text = read()

    def test_every_new_receipt_id_is_named(self):
        for receipt in RECEIPT_IDS:
            with self.subTest(receipt=receipt):
                self.assertIn(receipt, self.text)

    def test_no_other_receipt_id_of_the_two_families_appears(self):
        found = {item.rstrip(".-") for item in re.findall(r"\b(?:P2-L|PB-L)-v[0-9][A-Za-z0-9.-]*", self.text)}

        self.assertEqual(found, set(RECEIPT_IDS))

    def test_pipx_is_not_run_unless_it_is_already_on_the_host(self):
        flat = squeeze(self.text)

        self.assertIn("PB-L-v2-pipx-notrun", flat)
        self.assertIn("unless pipx is already on the host", flat)

    def test_the_harness_label_of_every_run_is_the_receipt_id(self):
        for line in lines_naming(self.text, "skill_command_check.py"):
            with self.subTest(line=line[:80]):
                self.assertIn('--label "$RID"', line)


class CommandParsingTest(unittest.TestCase):
    def setUp(self):
        self.text = read()

    def test_release_bundle_commands_parse_with_its_own_parser(self):
        lines = lines_naming(self.text, "release_bundle.py")
        commands = set()
        for line in lines:
            with self.subTest(line=line[:80]):
                parsed = rb.build_parser().parse_args(words_after(line, "release_bundle.py"))
                commands.add(parsed.command)
        self.assertEqual(commands, {"verify", "check-sdist-rebuild"})
        self.assertTrue(any("--source-root" in line for line in lines))

    def test_the_lifecycle_gate_invocation_parses_with_its_own_parser_and_copies_the_p2_form(self):
        lines = lines_naming(self.text, "lifecycle_gate.py")

        self.assertGreaterEqual(len(lines), 2)
        for line in lines:
            with self.subTest(line=line[:80]):
                arguments = lg._parse_arguments(words_after(line, "lifecycle_gate.py"), "/x")
                self.assertTrue(arguments.out)
        plain = [line for line in lines if "--interpreter" not in line and "--bundle" not in line]
        self.assertTrue(plain)
        for line in plain:
            self.assertIn('PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PY" -B scripts/lifecycle_gate.py --out "$OUT"', line)
        overlay = [line for line in lines if "--interpreter" in line]
        self.assertTrue(overlay)
        for line in overlay:
            self.assertIn('--interpreter "$OVERLAY/bin/python"', line)

    def test_the_harness_commands_parse_with_its_own_parser_and_choose_exactly_one_mode(self):
        lines = lines_naming(self.text, "skill_command_check.py")
        modes = []
        for line in lines:
            with self.subTest(line=line[:80]):
                arguments = scc.build_parser().parse_args(words_after(line, "skill_command_check.py"))
                self.assertTrue(bool(arguments.cli) != bool(arguments.pyz))
                self.assertTrue(arguments.bundle)
                self.assertTrue(arguments.json_out)
                self.assertTrue(arguments.label)
                self.assertEqual(bool(arguments.pyz), bool(arguments.python))
                modes.append("pyz" if arguments.pyz else "cli")
        self.assertGreaterEqual(modes.count("pyz"), 2)
        self.assertGreaterEqual(modes.count("cli"), 2)

    def test_second_brain_commands_parse_with_the_product_parser(self):
        parsed = 0
        for line in code_lines(self.text):
            words = substituted(line)
            if words and (words[0].endswith("/second-brain") or words[0] == "second-brain"):
                if words[1:] == ["--version"]:
                    parsed += 1
                    continue
                arguments = product_parser("0.1.0").parse_args(words[1:])
                self.assertEqual(arguments.command, "doctor")
                parsed += 1
        self.assertGreaterEqual(parsed, 4)

    def test_the_version_flag_of_the_product_parser_exists(self):
        with self.assertRaises(SystemExit) as stop:
            product_parser("0.1.0").parse_args(["--version"])

        self.assertEqual(stop.exception.code, 0)
        self.assertIn('"$VENV/bin/second-brain" --version', self.text)

    def test_installer_commands_parse_with_the_installers_own_parser(self):
        for line in code_lines(self.text):
            words = substituted(line)
            if len(words) > 2 and words[1].endswith("second-brain-installer.pyz"):
                with self.subTest(line=line[:80]):
                    installer_parser().parse_args(words[2:])


class NoNetworkNoInstallTest(unittest.TestCase):
    def setUp(self):
        self.text = read()

    def test_no_command_installs_software_uses_the_network_or_writes_to_git(self):
        for line in code_lines(self.text):
            for fragment in FORBIDDEN_COMMANDS:
                with self.subTest(line=line[:60], fragment=fragment):
                    self.assertNotIn(fragment, line + " ")

    def test_every_pip_install_is_offline_and_without_dependencies(self):
        installs = [line for line in code_lines(self.text) if " -m pip install" in line]

        self.assertGreaterEqual(len(installs), 3)
        for line in installs:
            with self.subTest(line=line[:80]):
                self.assertIn("--no-index", line)
                self.assertIn("--no-deps", line)

    def test_uv_runs_offline_without_config_and_without_interpreter_downloads(self):
        flat = squeeze(self.text)

        for fact in ("uv tool install --offline --no-config", "UV_PYTHON_DOWNLOADS=never", "UV_NO_CONFIG=1"):
            with self.subTest(fact=fact):
                self.assertIn(fact, flat)

    def test_the_runbook_says_that_no_step_uses_the_network(self):
        self.assertIn("No step of this runbook uses the network", squeeze(self.text))

    def test_twine_is_only_probed_and_checked_never_used_to_send_anything(self):
        text = squeeze(section(self.text, HEADINGS[6]))

        self.assertIn("python3 -m twine --version", text)
        self.assertIn("twine check", text)
        self.assertIn("already-present", text)
        self.assertIn("NOT RUN", text)
        self.assertNotIn("twine upload", self.text)

    def test_no_step_writes_into_the_repository_copy_or_the_bundle(self):
        self.assertIn("never into `$REPO` and never into `$BUNDLE`", squeeze(self.text))


class ContentTest(unittest.TestCase):
    def setUp(self):
        self.text = read()
        self.flat = squeeze(self.text)

    def test_section_a_has_the_checksum_verify_and_the_six_hashes(self):
        text = squeeze(section(self.text, HEADINGS[3]))

        for fact in ('cd "$BUNDLE" && sha256sum -c SHA256SUMS', 'release_bundle.py" verify "$BUNDLE" --source-root "$REPO"',
                     "six files", "PROVENANCE.json", "second-brain-installer.pyz", "sha256sum"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_section_b_has_the_overlay_rule_the_setuptools_rule_and_the_plain_and_overlay_rows(self):
        text = squeeze(section(self.text, HEADINGS[4]))

        for fact in ("setuptools>=77", "INCOMPLETE", "environment fact", "the probe output", "-overlay", "-plain", "section 4a", "pip show setuptools",
                     "3.12.3", "3.14.9", "install-skill harness", "--pyz", "never FAIL"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_section_c_has_the_pip_forms_of_the_earlier_receipts_and_the_uv_forms(self):
        text = squeeze(section(self.text, HEADINGS[5]))

        for fact in ("--require-hashes", "THESE PACKAGES DO NOT MATCH THE HASHES", "pip uninstall -y hermes-second-brain", "uv tool uninstall hermes-second-brain",
                     "uv tool list", "--cli", "doctor --json", "pipx"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_section_e_warns_that_the_rebuild_runs_package_build_code(self):
        text = squeeze(section(self.text, HEADINGS[7]))

        self.assertIn("can execute code from the package sources", text)
        self.assertIn("only on a bundle you built or trust", text)
        self.assertIn("IDENTICAL", text)

    def test_section_f_has_the_receipt_templates_and_the_failure_rules(self):
        text = squeeze(section(self.text, HEADINGS[8]))

        for fact in ("never fabricate a pass", "a failed or ambiguous step is recorded as such", "[RECOVERY]", "sbarchitect", "harness report digest",
                     "RECEIPT <receipt id> (lifecycle gate row)", "RECEIPT <receipt id> (Path B row)", "sqlite", "fts5", "pip", "uv", "verdict", "support_claim", "no support claim"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text)

    def test_the_harness_limits_are_stated(self):
        for fact in ("INCOMPLETE", "S09", "a read that leaves no trace is not observable", "host skill loading is not proven by installation",
                     "exit 0 PASS, 1 FAIL, 3 INCOMPLETE, 2 refused"):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.flat)

    def test_cleanup_removes_the_work_directory_only(self):
        self.assertEqual([line for line in code_lines(self.text) if line.startswith("r" + "m ")], [CLEANUP_COMMAND])


class IndexRowTest(unittest.TestCase):
    def test_the_lifecycle_index_lists_the_runbook_with_the_owning_card_wv2(self):
        with open(os.path.join(DOCS, "README.md"), encoding="utf-8") as stream:
            text = stream.read()

        self.assertIn("| `HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md` | WV2 | exists |", text)


if __name__ == "__main__":
    unittest.main()
