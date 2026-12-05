"""Contract tests for docs/lifecycle/LIFECYCLE_GATE.md and docs/lifecycle/HOST_EVIDENCE_RUNBOOK_P2.md, and source scans of the harness."""

import ast
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

from lifecycle.lifecycle_gate_support import GOOD_ENVIRONMENT, REPO_ROOT, SCRIPT, all_checks, lg, new_dir

DOCS = REPO_ROOT / "docs" / "lifecycle"
GATE_DOC = (DOCS / "LIFECYCLE_GATE.md").read_text(encoding="utf-8")
RUNBOOK = (DOCS / "HOST_EVIDENCE_RUNBOOK_P2.md").read_text(encoding="utf-8")
FENCE = re.compile(r"```[a-z]*\n(.*?)```", re.S)
GATE_TEXT = " ".join(GATE_DOC.split())


def table_rows(text, first_cell_pattern):
    rows = []
    for line in text.splitlines():
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if re.fullmatch(first_cell_pattern, cells[0]):
                rows.append(cells)
    return rows


def code_blocks(text):
    return FENCE.findall(text)


class GateDocTest(unittest.TestCase):
    def test_every_check_has_a_row_with_what_it_checks_and_what_it_does_not_prove(self):
        rows = {cells[0].strip("`"): cells for cells in table_rows(GATE_DOC, r"`LG-[A-Z0-9]+`")}

        self.assertEqual(set(rows), set(lg.CHECK_IDS))
        for check_id, cells in rows.items():
            with self.subTest(check=check_id):
                self.assertEqual(len(cells), 3)
                self.assertGreater(len(cells[1]), 40, "what it checks")
                self.assertGreater(len(cells[2]), 15, "what it does NOT prove")

    def test_the_unit_check_cross_checks_the_listed_skips_against_the_footer_count(self):
        self.assertIn("skipped_count", GATE_DOC)
        self.assertIn("skip list incomplete", GATE_TEXT)
        self.assertNotIn("and the skip is listed in the `LG-UNIT` evidence", GATE_TEXT)

    def test_a_fault_of_the_harness_outside_every_check_is_documented_as_exit_2_without_a_verdict(self):
        self.assertIn("lifecycle_gate: error:", GATE_DOC)
        self.assertIn("no report and no verdict", GATE_TEXT)

    def test_every_status_and_every_exit_code_is_documented(self):
        for status in lg.STATUSES:
            self.assertIn(f"`{status}`", GATE_DOC)
        verdict_rows = {cells[0]: cells[1] for cells in table_rows(GATE_DOC, r"(PASS|FAIL|INCOMPLETE)")}
        self.assertEqual(set(verdict_rows), {"PASS", "FAIL", "INCOMPLETE"})
        self.assertIn("`0` PASS, `1` FAIL, `3` INCOMPLETE, `2` refused", GATE_DOC)

    def test_the_verdict_rules_match_compute_verdict(self):
        self.assertIn("none skipped, none `sandbox_relaxed`", GATE_DOC)
        self.assertIn("`not CPython >=3.12 evidence`", GATE_DOC)
        self.assertIn("INCOMPLETE by construction", GATE_DOC)
        self.assertEqual(lg.NOT_EVIDENCE_REASON, "not CPython >=3.12 evidence")

    def test_every_command_line_option_is_documented(self):
        for option in ("--out", "--bundle", "--source-fixture", "--interpreter", "--keep-temp"):
            self.assertIn(f"`{option}", GATE_DOC)

    def test_the_support_claim_rule_is_stated_and_the_report_field_is_constant(self):
        text = " ".join(GATE_DOC.lower().split())

        self.assertIn("a pass is evidence for one interpreter x os x arch row; it is not a support claim; claims need both os rows plus human acceptance", text)
        self.assertIn('`support_claim` is the constant string `"none"`', GATE_DOC)
        self.assertEqual(lg.SUPPORT_CLAIM, "none")

    def test_the_documented_report_keys_are_the_keys_of_a_real_report(self):
        verdict = lg.compute_verdict(all_checks(), GOOD_ENVIRONMENT)
        report = lg.build_report(GOOD_ENVIRONMENT, all_checks(), verdict, "2026-11-26T00:00:00Z", {"run_label": "x"})

        for key in list(report) + list(report["checks"][0]) + list(GOOD_ENVIRONMENT):
            self.assertIn(f"`{key}`", GATE_DOC, key)

    def test_the_guard_variable_the_isolation_and_the_not_proven_statements_are_documented(self):
        for phrase in ("SECOND_BRAIN_LG_ACTIVE", "host skill loading is NOT proven", "allow-listed environment", "Power loss",
                       "installer_test_runner.py", "production_entry_observed", "never relaxes the shipped installer", "TEST-ONLY"):
            self.assertTrue(phrase in GATE_TEXT, phrase)

    def test_it_makes_no_claim_of_release_acceptance_or_support(self):
        self.assertTrue("not a release" in GATE_TEXT)
        self.assertTrue("not a claim of P1 human acceptance" in GATE_TEXT)
        self.assertNotRegex(GATE_DOC.lower(), r"\b(is|are) supported\b")

    def test_relative_links_of_both_documents_resolve(self):
        for name, text in (("LIFECYCLE_GATE.md", GATE_DOC), ("HOST_EVIDENCE_RUNBOOK_P2.md", RUNBOOK)):
            for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
                if "://" in target:
                    continue
                with self.subTest(document=name, link=target):
                    self.assertTrue((DOCS / target).resolve().exists(), target)


class RunbookTest(unittest.TestCase):
    def test_the_long_harness_run_is_started_in_the_background_and_heartbeats_go_out_while_polling(self):
        text = " ".join(RUNBOOK.split())

        self.assertIn("in the background", text)
        self.assertIn("kanban_heartbeat", text)
        self.assertIn("while polling", text)
        self.assertNotIn("Give it a generous timeout and send a Kanban heartbeat every few minutes", text)

    def test_it_records_host_facts_runs_the_harness_in_a_copy_and_keeps_both_reports(self):
        for command in ("uname -srm", '"$PY" --version', '"$PY" -m pip --version', '"$PY" -m sqlite3 --version', "tar -C",
                        "scripts/lifecycle_gate.py --out", "lifecycle_gate_report.json", "lifecycle_gate_report.md", "kanban_attach"):
            self.assertIn(command, RUNBOOK)
        self.assertIn('--out "$OUT"', RUNBOOK)
        self.assertIn('OUT="$WORK/out-$LABEL"', RUNBOOK)

    def test_the_receipt_template_has_every_required_field(self):
        (template,) = [block for block in code_blocks(RUNBOOK) if block.startswith("RECEIPT <L|M>")]

        for field in ("date (UTC):", "operator: default", "OS/arch:", "interpreters run:", "pip:", "sqlite:", "bundle sha256",
                      "harness verdict per interpreter:", "per-check status table", "skip list", "NOT RUN:", "deviations:",
                      "cleanup done:", "no support claim"):
            self.assertIn(field, template)
        self.assertIn("`RECEIPT L`", RUNBOOK)
        self.assertIn("`RECEIPT M`", RUNBOOK)

    def test_it_states_that_it_never_touches_a_hermes_home_or_gateway(self):
        self.assertIn("never touches a Hermes home, a Hermes profile, a Gateway", RUNBOOK)
        self.assertIn("no Gateway restart", RUNBOOK)

    def test_it_says_what_to_do_with_fail_and_incomplete_and_never_to_mark_pass_by_hand(self):
        for phrase in ("[RECOVERY]", "sbarchitect", "Never mark a verdict PASS by hand", "Do not edit product code", "INCOMPLETE is never reported as PASS"):
            self.assertIn(phrase, RUNBOOK)

    def test_macos_is_run_if_and_only_if_a_real_runner_is_reachable_and_never_emulated(self):
        self.assertIn("if and only if a real macOS arm64 runner is reachable", RUNBOOK)
        self.assertIn("never emulate macOS", RUNBOOK)

    def test_every_run_has_its_own_row_and_the_no_support_claim_statement_closes_the_receipt(self):
        self.assertIn("ONE interpreter x OS x arch row", RUNBOOK)
        self.assertIn("one report pair per interpreter", RUNBOOK)
        self.assertIn("no support claim", RUNBOOK)

    def test_the_commands_in_the_code_blocks_never_touch_a_hermes_home_the_network_or_git_history(self):
        commands = "\n".join(code_blocks(RUNBOOK))

        for forbidden in ("~/.hermes", ".hermes", "hermes ", "gateway", "curl ", "wget ", "pip install", "git commit", "git push", "git merge",
                          "sudo", "chmod", "ssh ", "~/.config", "~/.local"):
            self.assertNotIn(forbidden, commands, forbidden)

    def test_the_working_copy_is_a_temporary_directory_and_nothing_is_written_into_the_worktree(self):
        commands = "\n".join(code_blocks(RUNBOOK))

        self.assertIn('WORK=$(mktemp -d "${TMPDIR:-/tmp}/p2-host-evidence.XXXXXX")', commands)
        for line in commands.splitlines():
            if re.search(r">\s*\"?\$WORKTREE|\bcp\b.*\$WORKTREE\s*$|\bmv\b.*\$WORKTREE", line):
                self.fail(f"a command writes into the worktree: {line}")
        self.assertIn('--exclude=.git', commands)

    def test_the_receipt_helper_runs_on_a_real_report_and_prints_the_receipt_lines(self):
        (helper,) = [block for block in code_blocks(RUNBOOK) if block.startswith("import json")]
        base = new_dir(self)
        results = all_checks("sandbox_relaxed")
        results[1] = lg.CheckResult("LG-BUNDLE", "pass", "ok", evidence={"bundle_sha256": {"SKILL.md": "ab" * 32}})
        results[10] = lg.CheckResult("LG-UNIT", "pass", "ok", evidence={"skipped": [{"test": "t.A.test_x", "reason": "no mount"}]})
        verdict = lg.compute_verdict(results, GOOD_ENVIRONMENT)
        report = lg.build_report(GOOD_ENVIRONMENT, results, verdict, "2026-11-26T00:00:00Z", {"run_label": "cpython-3.12.3-linux-x86_64"})
        (base / "report.json").write_text(json.dumps(report), encoding="utf-8")
        (base / "receipt_lines.py").write_text(helper, encoding="utf-8")

        done = subprocess.run([sys.executable, "-B", str(base / "receipt_lines.py"), str(base / "report.json")], capture_output=True, text=True, timeout=60,
                              env={"PATH": os.environ.get("PATH", "")})

        self.assertEqual(done.returncode, 0, done.stderr)
        for expected in ("verdict: INCOMPLETE", "support_claim: none", "run_label: cpython-3.12.3-linux-x86_64", "SKILL.md: " + "ab" * 32,
                         "| LG-FRESH | sandbox_relaxed |", "t.A.test_x: no mount", "LG-FRESH: sandbox-relaxed", "host skill loading"):
            self.assertIn(expected, done.stdout)


README = (DOCS / "README.md").read_text(encoding="utf-8")
RUNBOOK_TEXT = " ".join(RUNBOOK.split())


class MacosRunbookSectionTest(unittest.TestCase):
    def test_section_8_says_what_to_record_on_a_mac_with_a_conda_interpreter(self):
        start = RUNBOOK_TEXT.index("## 8. macOS arm64 (receipt M)")
        section = RUNBOOK_TEXT[start:RUNBOOK_TEXT.index("## 9. Cleanup", start)]

        for fragment in ("macOS interpreters may be conda builds", "`sys.version`", "`platform.platform()`", "`platform.machine()`",
                         "whether the interpreter is a conda build (`conda`) or not", "`socket.AF_INET6` is 30 on macOS and 10 on Linux",
                         "never compare a socket family"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, section)


class ToolchainGateDocTest(unittest.TestCase):
    def test_the_report_schema_is_documented_as_version_2(self):
        self.assertEqual(lg.REPORT_SCHEMA_VERSION, 2)
        self.assertIn("`schema_version` 2", GATE_TEXT)
        self.assertNotIn("`schema_version` 1", GATE_TEXT)
        self.assertNotIn("`schema_version` (1)", GATE_TEXT)

    def test_a_missing_toolchain_is_an_environment_fact_that_is_not_run_and_never_fail(self):
        for phrase in ("A missing build toolchain is an environment fact", "never `fail`", "before any build starts",
                       "`fail` only when the recorded facts say the toolchain is complete", "host with an older setuptools is therefore INCOMPLETE"):
            self.assertIn(phrase, GATE_TEXT, phrase)

    def test_both_toolchain_reasons_are_quoted_verbatim(self):
        self.assertIn(lg.PIP_MISSING_REASON, GATE_TEXT)
        self.assertIn(lg.TOOLCHAIN_MISSING_REASON, GATE_TEXT)

    def test_the_unit_check_skips_tests_that_need_the_toolchain_from_installed_versions_only(self):
        for phrase in ("tests/lifecycle/toolchain_support.py", "`require_toolchain`", "from installed versions only", "never by running a build"):
            self.assertIn(phrase, GATE_TEXT, phrase)

    def test_the_status_table_names_the_toolchain_as_a_reason_for_not_run(self):
        self.assertIn("a prerequisite is missing (no bundle, no forged wheel, no test runner, no build toolchain)", GATE_TEXT)

    def test_the_documented_environment_ok_rule_names_setuptools_77(self):
        self.assertIn("pip 22.3 or later, setuptools 77 or later and FTS5", GATE_TEXT)
        self.assertIn("`setuptools >=77 not available for this interpreter`", GATE_TEXT)
        for stale in ("setuptools 61", "setuptools >=61", "70.1", "when setuptools <70"):
            self.assertNotIn(stale, GATE_TEXT)
        self.assertIn("never a FAIL", GATE_TEXT)

    def test_the_documented_bundle_has_six_files_and_names_the_sdist(self):
        self.assertIn("this six-file bundle", GATE_TEXT)
        self.assertIn("`bundle_sha256` (the six bundle files, from `LG-BUNDLE`; the sdist is one of them)", GATE_TEXT)
        self.assertIn("verify fails on a copy with one flipped byte of the wheel", GATE_TEXT)
        self.assertIn("exactly one sdist", GATE_TEXT)
        for stale in ("five-file", "five bundle files"):
            self.assertNotIn(stale, GATE_TEXT)


class ToolchainRunbookTest(unittest.TestCase):
    def section(self, heading):
        start = RUNBOOK.index(heading)
        following = re.search(r"^## ", RUNBOOK[start + len(heading):], re.M)
        return RUNBOOK[start: start + len(heading) + (following.start() if following else len(RUNBOOK))]

    def test_rule_4_says_a_missing_toolchain_is_a_finding_that_makes_the_gate_incomplete_never_fail(self):
        rule = " ".join(RUNBOOK[RUNBOOK.index("4. No network"): RUNBOOK.index("5. A PASS")].split())

        self.assertIn("`LG-BUNDLE` is `not_run` and the gate is INCOMPLETE (exit 3), never FAIL", rule)
        self.assertIn("toolchain overlay (section 4a)", rule)

    def test_the_overlay_section_states_all_five_rules(self):
        text = " ".join(self.section("## 4a. Toolchain overlay").split())

        for phrase in (
            "only after the plain run showed the toolchain missing and the card names a local source",
            "never the network, never `sudo`, never a host interpreter's site-packages, never a persistent location",
            "deleted at cleanup",
            "verified against the `RECORD` hashes of that source",
            "evidence for that interpreter plus that overlay, and the receipt says so",
            "cross-toolchain equality of bundle hashes is not claimed",
            "the HOST card COMPLETES",
            "it is not blocked and creates no recovery card",
            "NOT RUN",
        ):
            self.assertIn(phrase, text, phrase)

    def test_the_overlay_section_copies_the_scouts_facts_and_marks_what_no_host_has_run(self):
        text = " ".join(self.section("## 4a. Toolchain overlay").split())

        for fact in ("docker.io/library/python:3.11-slim", "pip 24.0", "setuptools 79.0.1", "wheel 0.46.3", "678901740b48", "1502c7cf2990",
                     "e8c35b1733479253ed2a493083cbf3f9983221c28323422fea62aa17ccaf6623", "46020", "install_layout", "bdist_wheel"):
            self.assertIn(fact, text, fact)
        self.assertIn("not exercised on a host", text)

    def test_the_p2_runbook_keeps_the_old_wheel_hash_as_history_and_points_to_the_wheel_v2_runbook(self):
        # The hash e8c35b17... in the overlay section describes the old wheel only; the v5 runs follow the wheel v2 runbook.
        text = " ".join(RUNBOOK.split())
        self.assertIn("This is the v4 runbook of the old wheel and is kept as history.", text)
        self.assertIn("the v5 runs on the wheel v2 follow [HOST_EVIDENCE_RUNBOOK_WHEEL_V2.md]".lower(), text.lower())
        self.assertIn("are not the current wheel", text)

    def test_the_overlay_commands_live_under_the_work_directory_and_use_the_interpreter_option(self):
        blocks = "\n".join(code_blocks(self.section("## 4a. Toolchain overlay")))

        for command in ('OVERLAY="$WORK/overlay-$LABEL"', '"$PY" -m venv --without-pip "$OVERLAY"', '"$OVERLAY/bin/python" -m pip --version',
                        "toolchain_overlay.py", '--interpreter "$OVERLAY/bin/python"', 'LABEL="$LABEL-overlay"'):
            self.assertIn(command, blocks, command)

    def test_the_receipt_template_has_the_toolchain_line(self):
        (template,) = [block for block in code_blocks(RUNBOOK) if block.startswith("RECEIPT <L|M>")]

        self.assertIn('toolchain: <setuptools/wheel/pip versions and source, or "host native">', template)

    def test_section_6_never_turns_a_missing_toolchain_into_a_recovery_card(self):
        text = " ".join(self.section("## 6. FAIL, INCOMPLETE and refusals").split())

        self.assertIn("A missing `pip`, `setuptools` or `wheel` is never a reason for a `[RECOVERY]` card", text)
        self.assertIn("A `FAIL` of `LG-BUNDLE` with a complete toolchain is a real finding", text)

    def test_the_receipt_helper_prints_the_two_new_environment_keys(self):
        (helper,) = [block for block in code_blocks(RUNBOOK) if block.startswith("import json")]

        self.assertIn('"setuptools_version"', helper)
        self.assertIn('"wheel_version"', helper)

    def test_the_readme_index_points_at_the_toolchain_overlay(self):
        self.assertIn("toolchain overlay", " ".join(README.split()))
        self.assertIn("HOST_EVIDENCE_RUNBOOK_P2.md", README)


class OverlayHelperTest(unittest.TestCase):
    """The helper of the runbook, run on a synthetic source (a made-up distribution), never on a real package."""

    def setUp(self):
        (self.helper_source,) = [block for block in code_blocks(RUNBOOK) if block.startswith("import base64")]
        base = new_dir(self)
        self.base, self.source = base, base / "source-site-packages"
        self.source.mkdir()
        self.venv = base / "venv"
        self.target = self.venv / "lib" / "python3.12" / "site-packages"
        self.target.mkdir(parents=True)
        (base / "toolchain_overlay.py").write_text(self.helper_source, encoding="utf-8")

    def make_distribution(self, hash_for=None, extra_rows=()):
        files = {"toolpkg/__init__.py": b"VALUE = 1\n", "toolpkg-1.0.dist-info/METADATA": b"Name: toolpkg\n"}
        for relative, data in files.items():
            (self.source / relative).parent.mkdir(parents=True, exist_ok=True)
            (self.source / relative).write_bytes(data)
        rows = [f"{relative},{hash_for(relative, data) if hash_for else self.digest(data)},{len(data)}" for relative, data in files.items()]
        rows += ["toolpkg/__pycache__/__init__.cpython-312.pyc,,", "../../../bin/toolpkg,sha256=ignored,1", "toolpkg-1.0.dist-info/RECORD,,", *extra_rows]
        (self.source / "toolpkg-1.0.dist-info" / "RECORD").write_text("\n".join(rows) + "\n", encoding="utf-8")

    @staticmethod
    def digest(data):
        return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")

    def run_helper(self):
        return subprocess.run([sys.executable, "-B", str(self.base / "toolchain_overlay.py"), str(self.source), str(self.venv), "toolpkg"],
                              capture_output=True, text=True, timeout=60, env={"PATH": os.environ.get("PATH", "")})

    def test_the_listed_files_are_copied_verified_and_the_record_digest_is_printed(self):
        self.make_distribution(extra_rows=("toolpkg/tests/test_x.py,sha256=gone,3",))

        done = self.run_helper()

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((self.target / "toolpkg" / "__init__.py").read_bytes(), b"VALUE = 1\n")
        self.assertTrue((self.target / "toolpkg-1.0.dist-info" / "RECORD").is_file())
        self.assertFalse((self.target / "toolpkg" / "__pycache__").exists())
        self.assertFalse((self.venv / "bin").exists(), "rows outside site-packages are never copied")
        record = (self.source / "toolpkg-1.0.dist-info" / "RECORD").read_bytes()
        self.assertIn(f"toolpkg 1.0 RECORD sha256 {hashlib.sha256(record).hexdigest()}", done.stdout)
        self.assertIn("files copied: 3; test files absent from the source: 1; problems: 0", done.stdout)

    def test_a_file_whose_hash_differs_from_the_record_fails_the_overlay(self):
        self.make_distribution(hash_for=lambda relative, data: self.digest(b"something else"))

        done = self.run_helper()

        self.assertEqual(done.returncode, 1)
        self.assertIn("hash differs from RECORD: toolpkg/__init__.py", done.stdout)

    def test_a_listed_file_that_is_absent_outside_a_test_directory_fails_the_overlay(self):
        self.make_distribution(extra_rows=("toolpkg/missing.py,sha256=gone,3",))

        done = self.run_helper()

        self.assertEqual(done.returncode, 1)
        self.assertIn("missing in the source: toolpkg/missing.py", done.stdout)


class HarnessSourceScanTest(unittest.TestCase):
    SOURCE = SCRIPT.read_text(encoding="utf-8")
    TREE = ast.parse(SOURCE)

    def test_no_shell_no_network_module_and_no_home_lookup(self):
        for forbidden in ("shell=True", "os.system", "os.popen", "import socket", "urllib", "http.client", "requests", "expanduser", "Path.home", "getpass"):
            self.assertNotIn(forbidden, self.SOURCE, forbidden)

    def test_every_command_the_harness_starts_has_an_explicit_timeout(self):
        calls = [node for node in ast.walk(self.TREE) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("run", "execute")]

        self.assertGreater(len(calls), 10)
        for call in calls:
            with self.subTest(line=call.lineno):
                self.assertIn("timeout", {keyword.arg for keyword in call.keywords})

    def test_the_timeouts_are_finite_positive_integers(self):
        for name in ("PROBE_TIMEOUT_SECONDS", "CLI_TIMEOUT_SECONDS", "INSTALL_TIMEOUT_SECONDS", "BUILD_TIMEOUT_SECONDS", "UNIT_TIMEOUT_SECONDS"):
            with self.subTest(name=name):
                value = getattr(lg, name)
                self.assertIsInstance(value, int)
                self.assertTrue(0 < value <= 7200)

    def test_the_harness_does_not_ship_the_test_only_runner_and_never_changes_the_installer(self):
        installer_sources = "\n".join(path.read_text(encoding="utf-8") for path in (REPO_ROOT / "installer").rglob("*.py"))
        self.assertNotIn("installer_test_runner", installer_sources)
        self.assertNotIn("lifecycle_gate", installer_sources)

    def test_the_only_names_of_the_guard_and_the_report_files_are_the_documented_ones(self):
        self.assertEqual(lg.ACTIVE_VARIABLE, "SECOND_BRAIN_LG_ACTIVE")
        self.assertEqual((lg.REPORT_JSON_NAME, lg.REPORT_MARKDOWN_NAME), ("lifecycle_gate_report.json", "lifecycle_gate_report.md"))


if __name__ == "__main__":
    unittest.main()
