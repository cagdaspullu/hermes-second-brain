"""textscan through the command line: envelope (3.1), exit codes (3.2), refusals and read-only guarantees (3.3)."""

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from sb_provenance import cli, limits, manifest, output, textscan
from sbprovenance import PROVENANCE_DIR
from sbprovenance import test_py_subset as subset
from sbprovenance import test_static_rules as static
from sbprovenance import test_textscan_rules as support
from sbprovenance.test_textscan_rules import j, run_cli
from sbprovenance.tree_support import listing, snapshot, td_digest_gnu

LINE = re.compile(r"^(textscan\.json|textscan\.md) ([0-9a-f]{64}) (\d+)$")
ENVELOPE_KEYS = ["command", "content_digest", "environment", "inputs", "limits", "result", "schema", "tool_version"]
RESULT_KEYS = ["groups", "hits", "rule_counts", "rules", "scanned_files", "skipped_large", "terms_count", "tree_digest",
               "unreadable", "url_hosts"]
RULE_IDS = ["N1_copyright", "N2_all_rights", "N3_spdx", "N4_licence_grant", "L1_licence_name", "L2_mit_word",
            "L3_licence_word", "U1_url", "S1_private_key", "S2_aws_key_id", "S3_github_token", "S4_slack_token",
            "S5_jwt", "S6_assigned_secret", "S7_long_hex", "S8_sk_style_key", "E1_email", "P1_abs_path",
            "T1_user_term", "F1_fixture_file", "M1_non_text_file"]


class MixedWorld(support.World):
    def setUp(self):
        super().setUp()
        self.put("README.md", "# Demo\nSee http://docs.example/guide and MIT terms.\n")
        self.put("src/app.py", "import os\nPATH = '/home/someone/x'\nmail = 'bob@example.org'\n")
        self.put("tests/fixtures/sample.txt", "caf\u00e9\n")
        self.put("bin/blob.dat", b"\x00\x01")
        os.symlink("README.md", os.path.join(self.root, "link"))


class RegistrationTests(unittest.TestCase):
    def test_the_commands_are_registered_in_the_dispatch_table(self):
        self.assertIs(cli.HANDLERS["textscan"], textscan.run)
        self.assertIs(cli.HANDLERS["classify-check"], textscan.run_classify_check)
        self.assertEqual(cli.COMMAND_USAGE["textscan"], "textscan ROOT --out DIR [--terms-file FILE]")
        self.assertEqual(cli.COMMAND_USAGE["classify-check"], "classify-check --scan FILE --classification FILE")

    def test_exit_codes_used_by_the_module_are_the_cli_ones(self):
        self.assertEqual((textscan.EXIT_INCOMPLETE, textscan.EXIT_UNREADABLE), (cli.EXIT_CLASSIFY, cli.EXIT_USAGE))

    def test_the_new_module_obeys_the_static_safety_rules_and_the_python_subset(self):
        path = os.path.join(PROVENANCE_DIR, "sb_provenance", "textscan.py")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        self.assertEqual(static.scan_source(source, "textscan.py"), [])
        self.assertEqual(subset.offences(source), [])
        self.assertIn(os.path.join("sb_provenance", "textscan.py"), static.provenance_sources())


class OutputTests(MixedWorld):
    def test_stdout_lists_the_two_files_with_their_hash_and_size_and_stderr_is_empty(self):
        code, stdout, stderr = self.scan()
        self.assertEqual((code, stderr), (0, ""))
        lines = stdout.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(LINE.match(line) for line in lines), lines)
        self.assertEqual(sorted(listing(self.out)), ["textscan.json", "textscan.md"])
        for line in lines:
            name, sha, size = line.split(" ")
            data = self.read(name)
            self.assertEqual((hashlib.sha256(data).hexdigest(), str(len(data))), (sha, size))

    def test_envelope_shape_and_digest_rule(self):
        self.scan_ok()
        text = self.read("textscan.json").decode("ascii")
        envelope = json.loads(text)
        self.assertEqual(text, json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=True) + "\n")
        self.assertEqual(sorted(envelope), ENVELOPE_KEYS)
        self.assertEqual((envelope["schema"], envelope["command"], envelope["tool_version"]),
                         ("sb-provenance/1", "textscan", "1"))
        self.assertEqual(envelope["limits"], [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR])
        self.assertEqual(envelope["inputs"], {"root": "subject", "terms_file": False})
        self.assertEqual(envelope["environment"], output.current_environment())
        subset_ = {k: v for k, v in envelope.items() if k not in ("environment", "content_digest")}
        compact = json.dumps(subset_, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self.assertEqual(envelope["content_digest"], hashlib.sha256(compact.encode("utf-8")).hexdigest())
        self.assertEqual(sorted(envelope["result"]), RESULT_KEYS)

    def test_inputs_hold_labels_only_and_no_output_holds_a_path(self):
        self.scan_ok()
        for name in ("textscan.json", "textscan.md"):
            data = self.read(name)
            self.assertNotIn(self.base.encode(), data)
        self.assertEqual(self.load()["inputs"]["root"], "subject")

    def test_rules_table_and_rule_counts_cover_every_rule_including_zeros(self):
        result = self.scan_ok()["result"]
        self.assertEqual([r["id"] for r in result["rules"]], RULE_IDS)
        self.assertEqual(result["rules"], [{"id": r.id, "category": r.category, "pattern": r.pattern}
                                           for r in textscan.RULES])
        self.assertEqual(sorted(result["rule_counts"]), sorted(RULE_IDS))
        self.assertEqual(result["rule_counts"]["S1_private_key"], 0)
        self.assertEqual(result["rule_counts"]["L2_mit_word"], 1)
        self.assertEqual(result["rule_counts"]["U1_url"], 1)
        self.assertEqual(result["rule_counts"]["P1_abs_path"], 1)
        self.assertEqual(result["rule_counts"]["E1_email"], 1)
        self.assertEqual(result["rule_counts"]["F1_fixture_file"], 1)
        self.assertEqual(result["rule_counts"]["M1_non_text_file"], 2)
        self.assertEqual(result["url_hosts"], {"docs.example": 1})
        self.assertEqual(result["scanned_files"], 3)
        self.assertEqual((result["skipped_large"], result["unreadable"], result["terms_count"]), ([], [], 0))

    def test_tree_digest_equals_the_manifest_digest_and_the_gnu_recipe(self):
        digest = self.scan_ok()["result"]["tree_digest"]
        self.assertEqual(digest, manifest.build_result(self.root)["tree_digest"])
        gnu = td_digest_gnu(self.root)
        if gnu is None:
            self.skipTest("find, sort, xargs or sha256sum is not installed")
        self.assertEqual(digest, gnu)

    def test_two_runs_are_byte_identical(self):
        other = os.path.join(self.base, "out2")
        self.scan_ok()
        self.scan_ok(out=other)
        for name in ("textscan.json", "textscan.md"):
            self.assertEqual(self.read(name), self.read(name, other))

    def test_the_markdown_is_rendered_from_the_json_only(self):
        self.scan_ok()
        envelope = json.loads(self.read("textscan.json").decode("ascii"))
        self.assertEqual(self.read("textscan.md"), output.render_markdown(envelope).encode("ascii"))
        md = self.read("textscan.md").decode("ascii")
        self.assertIn(envelope["content_digest"], md.split("## Limits")[0])
        for sentence in envelope["limits"]:
            self.assertIn(sentence, md)

    def test_the_run_changes_no_byte_of_the_tree(self):
        before = snapshot(self.root)
        names = listing(self.root)
        self.scan_ok()
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(listing(self.root), names)

    def test_a_terms_file_inside_the_scanned_tree_does_not_leak_its_terms(self):
        self.put("notes/terms.txt", "# my terms\nzq7wvx.person@example.org\nQuxBlat\n")
        self.put("notes/other.txt", "talking about quxblat at http://h.example/QuxBlat\n")
        code, stdout, stderr = self.scan(["--terms-file", os.path.join(self.root, "notes", "terms.txt")])
        self.assertEqual((code, stderr), (0, ""))
        for text in (self.read("textscan.json"), self.read("textscan.md"), stdout.encode()):
            self.assertNotIn(b"zq7wvx", text.lower())
            self.assertNotIn(b"quxblat", text.lower())
        self.assertEqual(self.load()["result"]["terms_count"], 2)

    def test_python_dash_m_entry_point(self):
        env = dict(os.environ, PYTHONPATH=PROVENANCE_DIR, PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, "-B", "-W", "error", "-m", "sb_provenance", "textscan", self.root,
                               "--out", self.out], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                              cwd=self.base)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(len(done.stdout.decode("ascii").splitlines()), 2)
        done = subprocess.run([sys.executable, "-B", "-m", "sb_provenance", "textscan", os.path.join(self.base, "no"),
                               "--out", os.path.join(self.base, "o2")], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, cwd=self.base)
        self.assertEqual((done.returncode, done.stdout), (3, b""))


class RefusalAndErrorTests(MixedWorld):
    def assert_refused(self, *argv):
        before = snapshot(self.base)
        code, stdout, stderr = run_cli(*argv)
        self.assertEqual((code, stdout), (3, ""), argv)
        self.assertIn("refused", stderr)
        self.assertEqual(snapshot(self.base), before)

    def test_unsafe_paths_are_refused_and_nothing_is_written(self):
        link = os.path.join(self.base, "rootlink")
        os.symlink(self.root, link)
        self.assert_refused("textscan", os.path.join(self.base, "missing"), "--out", self.out)
        self.assert_refused("textscan", os.path.join(self.root, "README.md"), "--out", self.out)
        self.assert_refused("textscan", link, "--out", self.out)
        self.assert_refused("textscan", self.root, "--out", os.path.join(self.root, "inside"))
        self.assert_refused("textscan", self.root, "--out", self.root)
        self.assert_refused("textscan", self.root, "--out", self.base)
        os.makedirs(self.out)
        with open(os.path.join(self.out, "keep"), "w") as handle:
            handle.write("x")
        self.assert_refused("textscan", self.root, "--out", self.out)

    def test_usage_errors_exit_2(self):
        for argv in (["textscan"], ["textscan", self.root], ["textscan", self.root, "--out"],
                     ["textscan", self.root, "--out", self.out, "--terms-file"],
                     ["textscan", self.root, "--out", self.out, "--bogus"]):
            code, stdout, stderr = run_cli(*argv)
            self.assertEqual((code, stdout), (2, ""), argv)
        self.assertFalse(os.path.exists(self.out))

    def test_an_internal_error_exits_1_with_a_traceback_and_leaves_nothing_behind(self):
        with mock.patch.object(textscan, "build_envelope", side_effect=RuntimeError("boom")):
            code, stdout, stderr = run_cli("textscan", self.root, "--out", self.out)
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("Traceback", stderr)
        self.assertIn("boom", stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_a_failure_while_writing_leaves_no_partial_file(self):
        os.makedirs(self.out)
        with mock.patch.object(output.os, "replace", side_effect=OSError("disk")):
            code, stdout, stderr = run_cli("textscan", self.root, "--out", self.out)
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(listing(self.out), [])


if __name__ == "__main__":
    unittest.main()
