"""CLI: argument parsing, composition, exit codes and output (A9, A11 in unit form)."""

import io
import json
import os
import unittest

from sb_installer.cli import main

from lifecycle.installer_fakes import Harness, Workspace, composition_for, sha256_bytes


class CliCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)
        self.wheel, self.sha = self.ws.wheel()

    def run_cli(self, *argv, environ=None, harness=None):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), composition=composition_for(harness or self.harness, environ), stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def install_args(self, *extra, prefix=True):
        args = ["install", "--wheel", self.wheel, "--sha256", self.sha, "--bin-dir", self.ws.bin_dir]
        if prefix:
            args += ["--prefix", self.ws.root]
        return args + list(extra)


class InstallCommandTest(CliCase):
    def test_json_install_prints_one_document_and_exits_0(self):
        code, out, err = self.run_cli(*self.install_args("--json"))

        document = json.loads(out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual((document["schema_version"], document["command"], document["result"], document["dry_run"]), (1, "install", "installed", False))
        self.assertEqual(document["entry_path"], os.path.join(self.ws.bin_dir, "second-brain"))

    def test_text_install_names_the_result_and_the_entry_path(self):
        code, out, _ = self.run_cli(*self.install_args())

        self.assertEqual(code, 0)
        self.assertIn("install: installed", out)
        self.assertIn(os.path.join(self.ws.bin_dir, "second-brain"), out)

    def test_dry_run_flag_writes_nothing(self):
        before = self.ws.snapshot()

        code, out, _ = self.run_cli(*self.install_args("--dry-run", "--json"))

        self.assertEqual((code, json.loads(out)["result"], json.loads(out)["dry_run"]), (0, "dry_run", True))
        self.assertEqual(self.ws.snapshot(), before)

    def test_no_bin_link_flag_skips_the_link(self):
        code, _, _ = self.run_cli(*self.install_args("--no-bin-link"))

        self.assertEqual(code, 0)
        self.assertFalse(os.path.lexists(os.path.join(self.ws.bin_dir, "second-brain")))

    def test_root_comes_from_xdg_data_home_when_no_prefix_is_given(self):
        data_home = self.ws.path("xdg-data")
        os.mkdir(data_home)

        code, _, _ = self.run_cli(*self.install_args(prefix=False), environ={"XDG_DATA_HOME": data_home})

        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(os.path.join(data_home, "second-brain", "manifest.json")))

    def test_root_defaults_below_home_when_nothing_else_is_given(self):
        code, _, _ = self.run_cli(*self.install_args(prefix=False))

        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.ws.home, ".local", "share", "second-brain", "manifest.json")))

    def test_checksums_file_option(self):
        sums = self.ws.path("bundle", "SHA256SUMS")
        with open(sums, "w", encoding="utf-8") as stream:
            stream.write(f"{self.sha}  {os.path.basename(self.wheel)}\n")

        code, _, _ = self.run_cli("install", "--wheel", self.wheel, "--checksums", sums, "--bin-dir", self.ws.bin_dir, "--prefix", self.ws.root)

        self.assertEqual(code, 0)

    def test_skill_options_install_the_skill(self):
        code, out, _ = self.run_cli(*self.install_args("--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir,
                                                        "--skill-sha256", sha256_bytes(self.ws.skill_bytes), "--json"))

        self.assertEqual(code, 0)
        self.assertIn("skill_installed_not_proof_of_host_loading", [w["code"] for w in json.loads(out)["warnings"]])
        self.assertTrue(os.path.isfile(os.path.join(self.ws.skill_dir, "second-brain", "SKILL.md")))


class UsageAndRefusalTest(CliCase):
    def assert_error(self, argv, code, exit_code):
        status, out, err = self.run_cli(*argv, "--json")
        document = json.loads(out)
        self.assertEqual((status, document["error"]["code"]), (exit_code, code), out)
        self.assertEqual(err, "")

    def test_usage_errors_exit_2(self):
        self.assert_error(["install", "--sha256", self.sha], "usage_error", 2)
        self.assert_error(["install", "--wheel", self.wheel, "--sha256", self.sha, "--checksums", "/x"], "usage_error", 2)
        self.assert_error(["frobnicate"], "usage_error", 2)
        self.assert_error(["install", "--wheel", self.wheel, "--bogus"], "usage_error", 2)

    def test_skill_args_must_come_together(self):
        self.assert_error(self.install_args("--skill-source", self.ws.skill_source), "skill_args_incomplete", 2)
        self.assert_error(self.install_args("--skill-dir", self.ws.skill_dir), "skill_args_incomplete", 2)
        self.assert_error(self.install_args("--skill-sha256", "a" * 64), "skill_args_incomplete", 2)

    def test_a_missing_checksum_is_a_refusal_with_exit_3(self):
        self.assert_error(["install", "--wheel", self.wheel, "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir], "checksum_missing", 3)

    def test_usage_error_in_text_mode_goes_to_stderr(self):
        status, out, err = self.run_cli("install")

        self.assertEqual((status, out), (2, ""))
        self.assertIn("usage_error", err)

    def test_refusal_in_text_mode_goes_to_stderr_with_the_nothing_changed_statement(self):
        status, out, err = self.run_cli("install", "--wheel", self.wheel, "--sha256", "0" * 64, "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir)

        self.assertEqual((status, out), (3, ""))
        self.assertIn("checksum_mismatch", err)
        self.assertIn("nothing was changed", err)

    def test_help_exits_0_and_prints_usage(self):
        status, out, _ = self.run_cli("--help")

        self.assertEqual(status, 0)
        self.assertIn("install", out)
        self.assertIn("status", out)

    def test_a_command_is_required(self):
        self.assert_error([], "usage_error", 2)


class StatusCommandTest(CliCase):
    def test_status_exit_codes_0_and_6(self):
        self.run_cli(*self.install_args())
        status_args = ["status", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"]

        clean = self.run_cli(*status_args)
        link = os.path.join(self.ws.bin_dir, "second-brain")
        os.unlink(link)
        os.symlink("/usr/bin/true", link)
        drift = self.run_cli(*status_args)

        self.assertEqual((clean[0], json.loads(clean[1])["result"]), (0, "unchanged"))
        self.assertEqual((drift[0], json.loads(drift[1])["result"]), (6, "drift"))
        self.assertEqual(json.loads(drift[1])["actions"][0]["op"], "drift_retargeted")


class ProcessStateTest(CliCase):
    def test_umask_is_restored_after_the_command(self):
        old = os.umask(0o027)
        self.addCleanup(os.umask, old)

        self.run_cli(*self.install_args())

        current = os.umask(0o027)
        self.assertEqual(current, 0o027)

    def test_installed_files_follow_the_forced_umask_022_not_the_callers(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)

        self.run_cli(*self.install_args())

        mode = os.stat(os.path.join(self.ws.root, "versions"))
        self.assertEqual(mode.st_mode & 0o777, 0o755)


class OutputSafetyTest(CliCase):
    def test_output_and_manifest_never_contain_environment_values_or_file_contents(self):
        canary = "CANARY-ENV-VALUE-83191"
        environ = {"SB_TEST_SECRET": canary, "PIP_INDEX_URL": "http://" + canary, "XDG_CONFIG_HOME": self.ws.path("home", ".config")}
        skill_args = ("--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir, "--skill-sha256", sha256_bytes(self.ws.skill_bytes))
        outputs = []
        for args in (self.install_args("--dry-run", "--json", *skill_args), self.install_args("--json", *skill_args), self.install_args("--json", *skill_args),
                     self.install_args("--dry-run", *skill_args), ["status", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"],
                     self.install_args("--sha256", "0" * 64)):
            code, out, err = self.run_cli(*args, environ=environ)
            outputs.append(out + err)
        with open(os.path.join(self.ws.root, "manifest.json"), encoding="utf-8") as stream:
            outputs.append(stream.read())

        forbidden = [canary, "canary-config", "canary-index", "canary-env", "canary-auth", "synthetic skill body"]
        for text in outputs:
            for needle in forbidden:
                self.assertNotIn(needle, text)


if __name__ == "__main__":
    unittest.main()
