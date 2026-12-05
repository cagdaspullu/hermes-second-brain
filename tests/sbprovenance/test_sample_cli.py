"""sample through the command line: envelope (3.1), exit codes (3.2), refusals and read-only guarantees (3.3)."""

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from sb_provenance import cli, limits, manifest, output, sample, walk
from sbprovenance import PROVENANCE_DIR
from sbprovenance import test_py_subset as subset
from sbprovenance import test_static_rules as static
from sbprovenance.test_sample_candidates import SampleWorld, assign, filler, sized
from sbprovenance.test_textscan_rules import j, run_cli
from sbprovenance.tree_support import listing, snapshot

LINE = re.compile(r"^(sample\.json|sample\.md) ([0-9a-f]{64}) (\d+)$")
ENVELOPE_KEYS = ["command", "content_digest", "environment", "inputs", "limits", "result", "schema", "tool_version"]
RESULT_KEYS = ["candidates_found", "candidates_kept", "dropped", "dropped_by_kind", "duplicates_removed", "parse_failures",
               "quotas", "sample", "scanned_files", "scope", "skipped_large", "tree_digest", "unreadable"]
SAMPLE_SENTENCE = "Sample lines are chosen by a hash, not by importance."


class MixedWorld(SampleWorld):
    def setUp(self):
        super().setUp()
        for index in range(20):
            self.put("src/mod%02d.py" % index, assign("TEXT", sized(70 + index, 7, "ghijklmnopqrstuvwxyz"[index]))
                     + "def function_number_%02d_of_the_set():\n    return 1\n" % index)
        self.put("docs/guide.md", "# Guide\n\n%s.\n\n| a | b |\n|---|---|\n" % sized(95, 10, "g"))
        self.put("tests/test_x.py", assign("T", sized(90, 9, "t")))
        self.put("README.md", "top level file\n")


class RegistrationTests(unittest.TestCase):
    def test_the_command_is_registered_in_the_dispatch_table(self):
        self.assertIs(cli.HANDLERS["sample"], sample.run)
        self.assertEqual(cli.COMMAND_USAGE["sample"], "sample ROOT --out DIR")

    def test_the_other_commands_are_still_registered(self):
        for name in ("manifest", "inventory", "textscan", "classify-check", "similarity"):
            self.assertNotEqual(cli.HANDLERS[name].__name__, "not_implemented", name)

    def test_the_module_obeys_the_static_safety_rules_and_the_python_subset(self):
        path = os.path.join(PROVENANCE_DIR, "sb_provenance", "sample.py")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        self.assertEqual(static.scan_source(source, "sample.py"), [])
        self.assertEqual(subset.offences(source), [])
        self.assertIn(os.path.join("sb_provenance", "sample.py"), static.provenance_sources())

    def test_the_limit_sentence_of_section_8_is_the_code_constant_and_the_contract_text(self):
        self.assertEqual(limits.LIM_SAMPLE, SAMPLE_SENTENCE)
        self.assertEqual(limits.limits_for("sample"), [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR,
                                                       SAMPLE_SENTENCE])


class OutputTests(MixedWorld):
    def test_stdout_lists_the_two_files_with_their_hash_and_size_and_stderr_is_empty(self):
        code, stdout, stderr = self.sample()
        self.assertEqual((code, stderr), (0, ""))
        lines = stdout.splitlines()
        self.assertEqual([line.split(" ")[0] for line in lines], ["sample.json", "sample.md"])
        self.assertTrue(all(LINE.match(line) for line in lines), lines)
        self.assertEqual(listing(self.out), ["sample.json", "sample.md"])
        for line in lines:
            name, sha, size = line.split(" ")
            data = self.read(name)
            self.assertEqual((hashlib.sha256(data).hexdigest(), str(len(data))), (sha, size))

    def test_envelope_shape_and_digest_rule(self):
        self.sample_ok()
        text = self.read("sample.json").decode("ascii")
        envelope = json.loads(text)
        self.assertEqual(text, json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=True) + "\n")
        self.assertEqual(sorted(envelope), ENVELOPE_KEYS)
        self.assertEqual((envelope["schema"], envelope["command"], envelope["tool_version"]), ("sb-provenance/1", "sample", "1"))
        self.assertEqual(envelope["inputs"], {"root": "subject"})
        self.assertEqual(envelope["environment"], output.current_environment())
        subset_ = {key: value for key, value in envelope.items() if key not in ("environment", "content_digest")}
        compact = json.dumps(subset_, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self.assertEqual(envelope["content_digest"], hashlib.sha256(compact.encode("utf-8")).hexdigest())
        self.assertEqual(sorted(envelope["result"]), RESULT_KEYS)

    def test_the_limits_list_has_the_three_fixed_sentences_then_the_sample_sentence(self):
        envelope = self.sample_ok()
        self.assertEqual(envelope["limits"], [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR, SAMPLE_SENTENCE])
        md = self.read("sample.md").decode("ascii")
        for sentence in envelope["limits"]:
            self.assertIn(sentence, md.split("## Inputs")[0])
        self.assertIn(envelope["content_digest"], md.split("## Limits")[0])

    def test_the_markdown_is_rendered_from_the_json_only(self):
        envelope = self.sample_ok()
        self.assertEqual(self.read("sample.md"), output.render_markdown(envelope).encode("ascii"))

    def test_the_result_reports_scope_counts_quotas_and_the_tree_digest(self):
        result = self.sample_ok()["result"]
        self.assertEqual(result["tree_digest"], manifest.build_result(self.root)["tree_digest"])
        self.assertEqual(result["scanned_files"], {"python": 20, "markdown": 1})
        self.assertEqual(result["quotas"], {"string": 15, "identifier": 15, "doc_sentence": 10})
        self.assertEqual(result["scope"], {"python_prefixes": ["src/", "installer/", "processing/", "scripts/"],
                                           "markdown_prefix": "docs/", "markdown_excluded_prefix": "docs/provenance/"})
        self.assertEqual((result["skipped_large"], result["unreadable"], result["parse_failures"]), ([], [], []))
        self.assertEqual(result["candidates_found"], {"string": 20, "identifier": 20, "doc_sentence": 1})
        self.assertEqual(len(result["sample"]), 15 + 15 + 1)
        self.assertEqual(sorted(result["dropped"]), sorted(sample.DROP_REASONS))

    def test_inputs_hold_labels_only_and_no_output_holds_a_path(self):
        self.sample_ok()
        for name in ("sample.json", "sample.md"):
            self.assertNotIn(self.base.encode(), self.read(name))

    def test_everything_written_is_ascii_even_for_non_ascii_text(self):
        self.put("src/uni.py", assign("U", "caf\u00e9 \u4e2d\u6587 " + sized(70, 8, "u")))
        self.sample_ok()
        for name in ("sample.json", "sample.md"):
            self.read(name).decode("ascii")

    def test_two_runs_are_byte_identical(self):
        other = os.path.join(self.base, "out2")
        self.sample_ok()
        self.sample_ok(other)
        for name in ("sample.json", "sample.md"):
            self.assertEqual(self.read(name), self.read(name, other))

    def test_the_run_changes_no_byte_of_the_tree(self):
        before = snapshot(self.root)
        names = listing(self.root)
        self.sample_ok()
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(listing(self.root), names)

    def test_a_file_that_cannot_be_read_the_second_time_is_reported_and_the_run_goes_on(self):
        real = walk.open_file
        seen = {}

        def flaky(path):
            name = os.fsdecode(path)
            if name.endswith("mod03.py"):
                seen[name] = seen.get(name, 0) + 1
                if seen[name] > 1:
                    raise PermissionError(13, "denied")
            return real(path)

        with mock.patch.object(walk, "open_file", flaky):
            result = sample.build_result(self.root)
        self.assertEqual(result["unreadable"], [{"path": "src/mod03.py", "errno": "EACCES"}])
        self.assertEqual(result["scanned_files"]["python"], 19)

    def test_a_file_that_changed_between_the_walk_and_the_read_is_reported(self):
        real = walk.open_file
        calls = {}

        def changing(path):
            name = os.fsdecode(path)
            if name.endswith("mod04.py"):
                calls[name] = calls.get(name, 0) + 1
                if calls[name] > 1:
                    import io
                    return io.BytesIO(b"changed")
            return real(path)

        with mock.patch.object(walk, "open_file", changing):
            result = sample.build_result(self.root)
        self.assertEqual(result["unreadable"], [{"path": "src/mod04.py", "errno": "CHANGED"}])

    def test_python_dash_m_entry_point(self):
        env = dict(os.environ, PYTHONPATH=PROVENANCE_DIR, PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, "-B", "-W", "error", "-m", "sb_provenance", "sample", self.root,
                               "--out", self.out], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=self.base)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(len(done.stdout.decode("ascii").splitlines()), 2)
        done = subprocess.run([sys.executable, "-B", "-m", "sb_provenance", "sample", os.path.join(self.base, "no"),
                               "--out", os.path.join(self.base, "o2")], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=env, cwd=self.base)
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
        self.assert_refused("sample", os.path.join(self.base, "missing"), "--out", self.out)
        self.assert_refused("sample", os.path.join(self.root, "README.md"), "--out", self.out)
        self.assert_refused("sample", link, "--out", self.out)
        self.assert_refused("sample", self.root, "--out", os.path.join(self.root, "inside"))
        self.assert_refused("sample", self.root, "--out", self.root)
        self.assert_refused("sample", self.root, "--out", self.base)
        os.makedirs(self.out)
        with open(os.path.join(self.out, "keep"), "w") as handle:
            handle.write("x")
        self.assert_refused("sample", self.root, "--out", self.out)

    def test_usage_errors_exit_2(self):
        for argv in (["sample"], ["sample", self.root], ["sample", self.root, "--out"],
                     ["sample", self.root, "--out", self.out, "--bogus"], ["sample", self.root, self.root, "--out", self.out]):
            code, stdout, stderr = run_cli(*argv)
            self.assertEqual((code, stdout), (2, ""), argv)
        self.assertFalse(os.path.exists(self.out))

    def test_an_internal_error_exits_1_with_a_traceback_and_leaves_nothing_behind(self):
        with mock.patch.object(sample, "build_envelope", side_effect=RuntimeError("boom")):
            code, stdout, stderr = run_cli("sample", self.root, "--out", self.out)
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("boom", stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_a_failure_while_writing_leaves_no_partial_file(self):
        os.makedirs(self.out)
        with mock.patch.object(output.os, "replace", side_effect=OSError("disk")):
            code, stdout, stderr = run_cli("sample", self.root, "--out", self.out)
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(listing(self.out), [])

    def test_the_output_may_be_an_existing_empty_directory(self):
        os.makedirs(self.out)
        self.assertEqual(self.sample()[0], 0)


class NoSecretLeakTests(SampleWorld):
    def test_a_masked_or_dropped_vector_never_reaches_an_output_even_inside_a_long_string(self):
        vector = j("gh", "p_", "a" * 36)
        self.put("src/a.py", assign("A", filler("one") + " " + vector + " " + filler("two")))
        self.put("src/b.py", assign("B", sized(100, 10, "b")))
        self.sample_ok()
        for name in ("sample.json", "sample.md"):
            self.assertNotIn(vector, self.read(name).decode("ascii"))


if __name__ == "__main__":
    unittest.main()
