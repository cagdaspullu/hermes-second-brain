import json
import os
import unittest

from cli_harness import CliWorkspace, run_cli
from fs_helpers import snapshot_tree
from source_fixture import CANARY_FILE_NAME, CANARY_TEXT, run_with_deadline

NFC_E = "\u00e9"
NFD_E = "e\u0301"


class StatusScanTest(CliWorkspace):
    def status_json(self, config=None):
        config = config or self.write_config()
        exit_code, stdout, stderr = run_cli(["status", "--json", "--config", config], self.environment)
        return exit_code, json.loads(stdout), stderr

    def test_json_status_reports_the_note_and_error_counts_in_the_source_section(self):
        exit_code, document, stderr = self.status_json()

        self.assertEqual((exit_code, stderr), (0, ""))
        source = document["config"]["source"]
        self.assertEqual(source["scan"], {"notes": 2, "errors": 0})
        self.assertEqual(list(source)[-1], "scan")

    def test_text_status_reports_the_counts(self):
        exit_code, stdout, _ = run_cli(["status", "--config", self.write_config()], self.environment)

        self.assertEqual(exit_code, 0)
        self.assertIn("source notes: 2\n", stdout)
        self.assertIn("source scan errors: 0\n", stdout)

    def test_doctor_does_not_scan_and_has_no_scan_key(self):
        config = self.write_config()

        _, stdout, _ = run_cli(["doctor", "--json", "--config", config], self.environment)

        self.assertNotIn("scan", json.loads(stdout)["config"]["source"])

    def test_excluded_unreadable_and_non_regular_entries_are_handled_by_the_scanner_rules(self):
        self.write(os.path.join("notes", ".git", "hidden.md"), "hidden")
        self.write(os.path.join("notes", "archive", "old.md"), "old")
        self.write(os.path.join("notes", "latin1.md"), "placeholder")
        with open(os.path.join(self.source, "latin1.md"), "wb") as handle:
            handle.write(b"caf\xe9")
        os.symlink("a.md", os.path.join(self.source, "link.md"))
        os.symlink(self.make_dir("outside"), os.path.join(self.source, "outside-dir"))
        if hasattr(os, "mkfifo"):
            os.mkfifo(os.path.join(self.source, "pipe.md"))

        exit_code, document, _ = run_with_deadline(self.status_json)

        self.assertEqual(exit_code, 0)
        self.assertEqual(document["config"]["source"]["scan"], {"notes": 2, "errors": 1})

    def test_the_configured_excludes_are_applied(self):
        config = self.write_config(self.config_text(extra='[scan]\nexclude = ["sub"]\n'))

        _, document, _ = self.status_json(config)

        self.assertEqual(document["config"]["source"]["scan"], {"notes": 1, "errors": 0})

    def test_disabling_the_default_excludes_counts_hidden_notes(self):
        self.write(os.path.join("notes", ".hidden.md"), "hidden")
        config = self.write_config(self.config_text(extra="[scan]\nuse_default_excludes = false\n"))

        _, document, _ = self.status_json(config)

        self.assertEqual(document["config"]["source"]["scan"], {"notes": 3, "errors": 0})

    def test_a_canary_behind_a_symlink_is_never_counted_or_read(self):
        outside = self.make_dir("outside")
        self.write(os.path.join("outside", CANARY_FILE_NAME), CANARY_TEXT)
        os.symlink(outside, os.path.join(self.source, "linked-outside"))

        _, document, _ = self.status_json()

        self.assertEqual(document["config"]["source"]["scan"], {"notes": 2, "errors": 0})

    def test_status_leaves_a_hostile_source_tree_byte_for_byte_unchanged(self):
        self.write(os.path.join("notes", ".git", "hidden.md"), "hidden")
        os.symlink("a.md", os.path.join(self.source, "link.md"))
        os.symlink("missing", os.path.join(self.source, "dangling.md"))
        with open(os.path.join(self.source, "bad.md"), "wb") as handle:
            handle.write(b"\xff\xfe")
        if hasattr(os, "mkfifo"):
            os.mkfifo(os.path.join(self.source, "pipe.md"))
        config = self.write_config()
        before = snapshot_tree(self.source)

        def run_all():
            for argv in (["status", "--config", config], ["status", "--json", "--config", config]):
                run_cli(argv, self.environment)

        run_with_deadline(run_all)

        self.assertEqual(snapshot_tree(self.source), before)
        self.assertFalse(os.path.lexists(os.path.join(self.root, "state")))

    def test_a_normalisation_collision_fails_closed_with_io_error(self):
        self.write(os.path.join("notes", NFC_E + ".md"), "composed")
        self.write(os.path.join("notes", NFD_E + ".md"), "decomposed")
        if len([name for name in os.listdir(self.source) if name.endswith(".md") and name != "a.md"]) != 2:
            self.skipTest("this filesystem normalises names, so both spellings cannot coexist")
        config = self.write_config()

        json_exit, json_out, _ = run_cli(["status", "--json", "--config", config], self.environment)
        text_exit, text_out, text_err = run_cli(["status", "--config", config], self.environment)

        self.assertEqual(json_exit, 8)
        self.assertEqual(json.loads(json_out)["error"]["code"], "IO_ERROR")
        self.assertEqual((text_exit, text_out), (8, ""))
        self.assertTrue(text_err.startswith("error: IO_ERROR: "), text_err)


if __name__ == "__main__":
    unittest.main()
