"""CLI: rollback, uninstall and recover with --json and --dry-run; usage errors; exit codes."""

import io
import json
import unittest

from sb_installer.cli import main

from lifecycle.installer_fakes import Workspace, composition_for
from lifecycle.recovery_support import Harness, crash_run, exists, skill_file


class CliCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def run_cli(self, *argv, harness=None):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), composition=composition_for(harness or self.harness), stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def install(self, version, skill=True):
        wheel, sha = self.ws.wheel(version)
        report = self.harness.install(self.ws.install_request(wheel, sha, skill=skill))
        self.assertIn(report.result, ("installed", "upgraded"), report.error)

    def two_versions(self):
        self.install("0.1.0")
        self.install("0.1.1")

    def prefix(self):
        return ["--prefix", self.ws.root]


class RollbackCommandTest(CliCase):
    def test_json_rollback_prints_one_document_with_the_documented_keys(self):
        self.two_versions()

        code, out, err = self.run_cli("rollback", *self.prefix(), "--json")

        document = json.loads(out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(set(document), {"schema_version", "command", "result", "dry_run", "actions", "preserved", "warnings", "error", "entry_path"})
        self.assertEqual((document["command"], document["result"], document["dry_run"], document["error"]), ("rollback", "rolled_back", False, None))

    def test_dry_run_flag_writes_nothing_and_says_so(self):
        self.two_versions()
        before = self.ws.snapshot()

        code, out, _ = self.run_cli("rollback", *self.prefix(), "--dry-run")

        self.assertEqual(code, 0)
        self.assertIn("rollback: dry_run (dry run, nothing was written)", out)
        self.assertEqual(self.ws.snapshot(), before)

    def test_without_a_target_the_exit_code_is_3_and_the_error_goes_to_stderr(self):
        self.install("0.1.0")

        code, out, err = self.run_cli("rollback", *self.prefix())

        self.assertEqual((code, out), (3, ""))
        self.assertIn("no_rollback_target", err)
        self.assertIn("nothing was changed", err)


class UninstallCommandTest(CliCase):
    def test_json_uninstall_reports_uninstalled_and_the_second_run_unchanged(self):
        self.two_versions()

        first = self.run_cli("uninstall", *self.prefix(), "--json")
        second = self.run_cli("uninstall", *self.prefix(), "--json")

        self.assertEqual((first[0], json.loads(first[1])["result"]), (0, "uninstalled"))
        self.assertEqual((second[0], json.loads(second[1])["result"], json.loads(second[1])["actions"]), (0, "unchanged", []))

    def test_preserved_paths_are_listed_in_json_and_text(self):
        self.install("0.1.0")
        with open(skill_file(self.ws), "ab") as stream:
            stream.write(b"edit")

        code, out, _ = self.run_cli("uninstall", *self.prefix(), "--json")
        document = json.loads(out)

        self.assertEqual(code, 0)
        self.assertEqual([p["path"] for p in document["preserved"]], [skill_file(self.ws)])
        self.assertTrue(document["preserved"][0]["reason"])

    def test_text_output_lists_the_removals(self):
        self.install("0.1.0")

        code, out, _ = self.run_cli("uninstall", *self.prefix())

        self.assertEqual(code, 0)
        self.assertIn("uninstall: uninstalled", out)
        self.assertIn("remove_manifest", out)


class RecoverCommandTest(CliCase):
    def test_recover_has_no_dry_run_flag(self):
        code, _, err = self.run_cli("recover", *self.prefix(), "--dry-run")

        self.assertEqual(code, 2)
        self.assertIn("usage_error", err)

    def test_recover_repairs_a_crashed_upgrade_and_reports_it(self):
        self.install("0.1.0")
        wheel, sha = self.ws.wheel("0.1.1")
        crash_run(self.ws, "after_current", self.ws.install_request(wheel, sha, skill=True))
        self.assertTrue(exists(self.ws, "journal.json"))

        code, out, _ = self.run_cli("recover", *self.prefix(), "--json")

        document = json.loads(out)
        self.assertEqual((code, document["command"], document["result"]), (0, "recover", "recovered"))
        self.assertIn("swap_current", [a["op"] for a in document["actions"]])
        self.assertFalse(exists(self.ws, "journal.json"))

    def test_recover_on_a_clean_install_is_unchanged(self):
        self.install("0.1.0")

        code, out, _ = self.run_cli("recover", *self.prefix(), "--json")

        self.assertEqual((code, json.loads(out)["result"], json.loads(out)["actions"]), (0, "unchanged", []))

    def test_status_reports_exit_5_for_an_interrupted_install_and_recover_clears_it(self):
        self.install("0.1.0")
        wheel, sha = self.ws.wheel("0.1.1")
        crash_run(self.ws, "after_bin", self.ws.install_request(wheel, sha, skill=True))

        status = self.run_cli("status", *self.prefix(), "--json")

        self.assertEqual((status[0], json.loads(status[1])["error"]["code"]), (5, "journal_present"))
        self.assertIn("recover", json.loads(status[1])["error"]["message"])
        self.assertEqual(self.run_cli("recover", *self.prefix())[0], 0)
        self.assertEqual(self.run_cli("status", *self.prefix())[0], 0)


class UsageTest(CliCase):
    def test_the_new_commands_need_no_bin_dir_and_reject_one(self):
        code, _, err = self.run_cli("rollback", *self.prefix(), "--bin-dir", self.ws.bin_dir)

        self.assertEqual(code, 2)
        self.assertIn("usage_error", err)

    def test_a_usage_error_names_the_command(self):
        code, out, _ = self.run_cli("uninstall", "--bogus", "--json")

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["command"], "uninstall")


if __name__ == "__main__":
    unittest.main()
