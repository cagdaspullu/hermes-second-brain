"""Doc contract for docs/lifecycle/INSTALLER_CONTRACT.md (A12). The expected vocabulary is read from the installer code."""

import json
import os
import re
import unittest

from sb_installer.cli import build_parser
from sb_installer.domain import plan as plan_module
from sb_installer.domain.crash_points import CRASH_POINTS
from sb_installer.domain.errors import ERROR_EXIT_CODES
from sb_installer.domain.manifest import Entry, Manifest, SkillOption, manifest_to_bytes
from sb_installer.domain.report import RESULTS

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOC_PATH = os.path.join(REPO_ROOT, "docs", "lifecycle", "INSTALLER_CONTRACT.md")

HEADINGS = (
    "## 1. Status, scope and non-claims",
    "## 2. Commands and flags",
    "## 3. Output and exit codes",
    "## 4. Error and warning codes",
    "## 5. Plan and action vocabulary",
    "## 6. Dry-run semantics",
    "## 7. Manifest schema v1",
    "## 8. Environment policy",
    "## 9. What is verified before the switch",
    "## 10. Idempotence, upgrade, drift and ownership",
    "## 11. Known limits",
    "## 12. Journal, backup, recovery, rollback and uninstall (P2.3)",
    "## 13. Not yet implemented",
)
WARNING_CODES = ("bin_dir_not_on_path", "skill_installed_not_proof_of_host_loading", "not_installed", "cleanup_incomplete",
                 "recovered_interrupted_transaction")
DRIFT_OPS = ("drift_modified", "drift_missing", "drift_unmanaged", "drift_retargeted", "drift_base_interpreter_missing")
EXIT_MEANINGS = {0: "success", 2: "usage", 3: "refused", 4: "failed", 5: "inconsistent", 6: "drift"}


def read():
    with open(DOC_PATH, encoding="utf-8") as stream:
        return stream.read()


def section(text, heading):
    start = text.index("\n" + heading + "\n") + 1
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    return text[start:start + len(heading) + following.start()] if following else text[start:]


def table_rows(markdown):
    return [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in markdown.splitlines() if line.startswith("|")]


def sample_manifest_document():
    entries = (Entry("current", "symlink", target="versions/x"), Entry("versions/x", "dir", "0755"),
               Entry("versions/x/f", "file", "0644", sha256="a" * 64))
    manifest = Manifest("hermes-second-brain", "0.1.0", "w.whl", "a" * 64, "x", None, "24.0", "3.12.1", "/r", "/r", "/b/second-brain",
                        SkillOption("/s", "b" * 64, True), "/s", entries)
    return json.loads(manifest_to_bytes(manifest))


class StructureTest(unittest.TestCase):
    def test_headings_exist_in_order(self):
        self.assertEqual(re.findall(r"^## .+$", read(), re.MULTILINE), list(HEADINGS))

    def test_scope_section_states_the_non_claims_and_the_evidence_labels(self):
        scope = " ".join(section(read(), HEADINGS[0]).split())

        for needle in ("This document makes no platform support claim.", "This is not a public release.", "CPython 3.11.18 sandbox",
                       "NOT RUN", "no power-loss claim", "tests/lifecycle/installer_test_runner.py"):
            with self.subTest(needle=needle):
                self.assertIn(needle, scope)

    def test_names_no_hermes_home_path_as_a_default(self):
        text = read()

        for forbidden in ("~/.hermes", ".hermes/", "HERMES_HOME", "/home/hermes"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, text)


class CommandsTest(unittest.TestCase):
    def option_strings(self):
        parser = build_parser()
        options = {}
        subparsers = next(a for a in parser._actions if a.dest == "command")
        for name, sub in subparsers.choices.items():
            options[name] = sorted(s for a in sub._actions for s in a.option_strings if s.startswith("--") and s != "--help")
        return options

    def test_every_command_and_flag_of_the_parser_is_documented(self):
        commands = section(read(), HEADINGS[1])

        for command, flags in self.option_strings().items():
            self.assertIn(f"`{command}`", commands)
            for flag in flags:
                with self.subTest(command=command, flag=flag):
                    self.assertIn(f"`{flag}", commands)

    def test_the_documented_command_set_is_install_status_rollback_uninstall_and_recover(self):
        self.assertEqual(sorted(self.option_strings()), ["install", "recover", "rollback", "status", "uninstall"])


class OutputTest(unittest.TestCase):
    def test_every_json_key_result_and_exit_code_is_documented(self):
        output = section(read(), HEADINGS[2])

        for key in ("schema_version", "command", "result", "dry_run", "actions", "preserved", "warnings", "error", "entry_path",
                    "op", "path", "reason", "code", "message"):
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", output)
        for result in RESULTS:
            with self.subTest(result=result):
                self.assertIn(f"`{result}`", output)
        rows = {row[0].strip("`"): row for row in table_rows(output)}
        for code, meaning in EXIT_MEANINGS.items():
            with self.subTest(exit=code):
                self.assertIn(meaning, rows[str(code)][1].lower())

    def test_status_drift_vocabulary_and_output_safety_rule_are_documented(self):
        output = section(read(), HEADINGS[2])

        for op in DRIFT_OPS:
            self.assertIn(f"`{op}`", output)
        self.assertIn("paths and counts only", " ".join(output.split()))


class CodesTest(unittest.TestCase):
    def test_every_error_code_is_listed_with_its_exit_code(self):
        rows = {row[0].strip("`"): row for row in table_rows(section(read(), HEADINGS[3]))}

        for code, exit_code in ERROR_EXIT_CODES.items():
            with self.subTest(code=code):
                self.assertIn(code, rows)
                self.assertEqual(rows[code][1], str(exit_code))

    def test_no_documented_error_code_is_unknown(self):
        documented = {row[0].strip("`") for row in table_rows(section(read(), HEADINGS[3])) if re.fullmatch(r"`[a-z_]+`", row[0])}

        self.assertLessEqual(documented - set(WARNING_CODES), set(ERROR_EXIT_CODES))

    def test_every_warning_code_is_listed(self):
        for code in WARNING_CODES:
            with self.subTest(code=code):
                self.assertIn(f"`{code}`", section(read(), HEADINGS[3]))


class PlanAndDryRunTest(unittest.TestCase):
    def test_every_plan_op_is_documented_in_order_of_the_protocol(self):
        ops = [getattr(plan_module, name) for name in ("CREATE_DIR", "ACQUIRE_LOCK", "STAGE_WHEEL", "BUILD_VENV", "PIP_INSTALL", "VERIFY_VERSION",
                                                        "WRITE_SKILL", "LINK_BIN", "SWAP_CURRENT", "WRITE_MANIFEST", "CLEANUP_STAGING", "PRUNE_VERSION")]
        text = section(read(), HEADINGS[4])

        positions = [text.index(f"`{op}`") for op in ops]
        self.assertEqual(positions, sorted(positions))

    def test_crash_points_are_named_in_protocol_order(self):
        text = read()

        positions = [text.index(f"`{point}`") for point in CRASH_POINTS]
        self.assertEqual(positions, sorted(positions))

    def test_dry_run_rules_are_stated(self):
        text = " ".join(section(read(), HEADINGS[5]).split())

        for needle in ("writes nothing", "no mkdir", "no venv", "no temp file", "no lock", "no subprocess"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


class ManifestTest(unittest.TestCase):
    def test_every_manifest_field_is_documented(self):
        document = sample_manifest_document()
        keys = set(document) | set(document["options"]) | set(document["options"]["skill"]) | {"path", "kind", "mode", "sha256", "target"}
        text = section(read(), HEADINGS[6])

        for key in sorted(keys | {"bin_link", "skill", "created_dir"}):
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", text)

    def test_limits_and_the_commit_point_are_stated(self):
        text = " ".join(section(read(), HEADINGS[6]).split())

        for needle in ("5 MiB", "20,000", "atomic replace", "0600", "fsync"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


class RulesAndLimitsTest(unittest.TestCase):
    def test_environment_policy_and_child_environment_are_documented(self):
        text = " ".join(section(read(), HEADINGS[7]).split())

        for needle in ("CPython 3.12", "POSIX", "pip>=22.3", "PYTHONDONTWRITEBYTECODE", "PIP_CONFIG_FILE", "allow-list", "HOME", "TMPDIR",
                       "never a command line flag"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_verification_steps_are_documented(self):
        text = " ".join(section(read(), HEADINGS[8]).split())

        for needle in ("sha256", "--version", "doctor --json", "--require-hashes", "private copy", "before any switch"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_the_requirements_line_is_documented_with_the_pure_domain_function_that_builds_its_uri(self):
        text = " ".join(section(read(), HEADINGS[8]).split())

        self.assertIn("`<dist-name> @ <file URI built by the pure domain function> --hash=sha256:<hex>`", text)

    def test_ownership_drift_and_idempotence_rules_are_documented(self):
        text = " ".join(section(read(), HEADINGS[9]).split())

        for needle in ("unchanged", "drift_present", "orphan_version_dir", "options_changed", "version_already_retained", "__pycache__",
                       "never replaces", "exactly the previous version"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_known_limits_are_stated(self):
        text = " ".join(section(read(), HEADINGS[10]).split())

        for needle in ("process death", "base interpreter", "root skeleton", "same-name shadowing", "NFS", "direct_url.json", "one user"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_races_before_the_lock_are_specified_for_install_and_upgrade_only(self):
        limits = " ".join(section(read(), HEADINGS[10]).split())
        start = limits.index("### 11.2 Races before the lock (install and upgrade)")
        text = limits[start:]

        for needle in ("R-PRELOCK", "advisory", "At most 2 attempts", "never waits", "no sleep", "FileExistsError", "read-only",
                       "Held: the answer is `lock_busy` (exit 3", "A dry run is excluded", "spurious `lock_busy`",
                       "never exit 4 and never exit 5", "`state_changed` (exit 3)", "the install root appeared while it was being prepared",
                       "`rollback`, `uninstall` and `recover` are not covered", "stays `step_failed` (exit 4)",
                       "NOT RUN: CPython >=3.12",
                       "What the first attempt already did is not lost", "reach the report whatever the second attempt ends in"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_every_race_sensitive_code_is_listed_in_the_race_subsection(self):
        from sb_installer.usecases.install import RACE_SENSITIVE

        limits = " ".join(section(read(), HEADINGS[10]).split())
        text = limits[limits.index("### 11.2 Races before the lock (install and upgrade)"):]

        for code in RACE_SENSITIVE:
            with self.subTest(code=code):
                self.assertIn(f"`{code}`", text)
        for code in ("checksum_mismatch", "wheel_not_found", "root_overlaps_user_data", "step_failed", "lock_busy"):
            self.assertNotIn(code, RACE_SENSITIVE)

    def test_the_lock_busy_and_state_changed_rows_and_the_limits_name_the_pre_lock_rule(self):
        rows = {row[0].strip("`"): " ".join(row[2:]) for row in table_rows(section(read(), HEADINGS[3]))}
        text = " ".join(read().split())

        self.assertIn("section 11.2", rows["lock_busy"])
        self.assertIn("section 11.2", rows["state_changed"])
        self.assertIn("except the pre-lock races of `install` and `upgrade` (section 11.2)", text)
        self.assertIn("`rollback`, `uninstall` and `recover` have no such re-check", text)

    def test_unimplemented_items_are_listed_explicitly(self):
        text = " ".join(section(read(), HEADINGS[12]).split())

        for needle in ("not yet implemented", "hostile-input", "P2.3b", "release bundle", "P2.4a", "P2.4b", "P2.4c"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn("rollback, uninstall, recover, journal", text)


class NoNetworkWordingTest(unittest.TestCase):
    """The no-network sentence names the one tolerated socket shape, no more and no less (macOS arm64 run 1 finding)."""

    def setUp(self):
        text = " ".join(read().split())
        start = text.index("- No network (`test_hostile_no_network`):")
        self.sentence = text[start:text.index("- Arguments (`test_hostile_arguments`)", start)]

    def test_the_tolerated_probe_is_named_exactly(self):
        for fragment in ("pip's IPv6 loopback probe", "a stream socket of the platform's own `AF_INET6`", "created and bound to `::1` port 0",
                         "nothing connected, resolved or sent", "every other `socket.*` event fails the test"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.sentence)

    def test_the_platform_constant_is_never_a_linux_literal(self):
        self.assertIn("(10 on Linux, 30 on macOS), never a Linux literal", self.sentence)

    def test_the_old_zero_events_wording_is_gone_and_the_other_limits_stay(self):
        self.assertNotIn("zero `socket.*`", self.sentence)
        self.assertIn("`--no-index --isolated --no-deps`", self.sentence)
        self.assertIn("The positive controls prove the hook can see a socket.", self.sentence)


if __name__ == "__main__":
    unittest.main()
