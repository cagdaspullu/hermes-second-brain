"""inventory through the command line: envelope (3.1), exit codes (3.2), refusals and read-only guarantees (3.3)."""

import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from sb_provenance import cli, inventory, limits, manifest
from sbprovenance import PROVENANCE_DIR
from sbprovenance import test_inventory_bundle as bundle_support
from sbprovenance.tree_support import build_synthetic_tree, listing, snapshot, write

LINE = re.compile(r"^(inventory\.json|inventory\.md) ([0-9a-f]{64}) (\d+)$")
ENVELOPE_KEYS = ["command", "content_digest", "environment", "inputs", "limits", "result", "schema", "tool_version"]
RESULT_KEYS = ["imports", "license_named_files", "manifest_summary", "pyproject"]
NOTICE_NAME = "NOT" + "ICE.txt"


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class World(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.root = os.path.join(self.base, "subject")
        os.makedirs(self.root)
        write(self.root, "pyproject.toml", b'[project]\nname = "demo"\ndependencies = []\n')
        write(self.root, "src/demo/__init__.py", b"import os\nfrom . import util\n")
        write(self.root, "src/demo/util.py", b"import json\n")
        write(self.root, "tests/unit/test_a.py", b"import unittest\nimport demo\n")
        write(self.root, NOTICE_NAME, b"a notice-named file\n")
        self.out = os.path.join(self.base, "out")

    def load(self, out=None):
        with open(os.path.join(out or self.out, "inventory.json"), encoding="ascii") as handle:
            return json.load(handle)

    def read(self, name, out=None):
        with open(os.path.join(out or self.out, name), "rb") as handle:
            return handle.read()


class RegistrationAndOutputTests(World):
    def test_the_command_is_registered_in_the_dispatch_table(self):
        self.assertIs(cli.HANDLERS["inventory"], inventory.run)
        self.assertEqual(cli.COMMAND_USAGE["inventory"], "inventory ROOT --out DIR [--bundle DIR]")

    def test_writes_exactly_the_two_files_and_prints_one_line_each(self):
        code, out, err = run_cli("inventory", self.root, "--out", self.out)
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(LINE.match(line) for line in lines), lines)
        self.assertEqual(sorted(os.listdir(self.out)), ["inventory.json", "inventory.md"])
        for line in lines:
            name, digest, size = line.split(" ")
            data = self.read(name)
            self.assertEqual((hashlib.sha256(data).hexdigest(), str(len(data))), (digest, size))

    def test_envelope_keys_limits_and_json_text_form(self):
        run_cli("inventory", self.root, "--out", self.out)
        envelope = self.load()
        self.assertEqual(sorted(envelope), ENVELOPE_KEYS)
        self.assertEqual((envelope["schema"], envelope["command"], envelope["tool_version"]), ("sb-provenance/1", "inventory", "1"))
        self.assertEqual(envelope["limits"], [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR])
        text = self.read("inventory.json").decode("ascii")
        self.assertEqual(text, json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=True) + "\n")

    def test_result_keys_without_a_bundle(self):
        run_cli("inventory", self.root, "--out", self.out)
        self.assertEqual(sorted(self.load()["result"]), RESULT_KEYS)

    def test_result_keys_with_a_bundle(self):
        bundle = bundle_support.build_bundle(self.base)
        run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)
        self.assertEqual(sorted(self.load()["result"]), sorted(RESULT_KEYS + ["bundle"]))

    def test_inputs_hold_labels_only(self):
        bundle = bundle_support.build_bundle(self.base)
        run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)
        self.assertEqual(self.load()["inputs"], {"root": "subject", "bundle": "bundle"})
        other = os.path.join(self.base, "out2")
        run_cli("inventory", self.root, "--out", other)
        self.assertEqual(self.load(other)["inputs"], {"root": "subject", "bundle": None})

    def test_no_absolute_path_leaks_into_any_output_file(self):
        bundle = bundle_support.build_bundle(self.base)
        run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)
        for name in ("inventory.json", "inventory.md"):
            text = self.read(name).decode("ascii")
            self.assertNotIn(self.base, text, name)
            self.assertNotIn(os.path.dirname(self.base) + os.sep + os.path.basename(self.base), text, name)
        result_text = json.dumps(self.load()["result"])
        self.assertNotIn(self.base, result_text)
        self.assertIsNone(re.search(r'"/(?:tmp|home|srv|workspace)', result_text))

    def test_markdown_shows_digest_and_limits_first_and_is_rendered_from_the_json(self):
        run_cli("inventory", self.root, "--out", self.out)
        envelope = self.load()
        text = self.read("inventory.md").decode("ascii")
        self.assertIn(envelope["content_digest"], text.splitlines()[2])
        for sentence in envelope["limits"]:
            self.assertIn(sentence, text)
        self.assertLess(text.index(envelope["limits"][0]), text.index("## Result"))
        from sb_provenance import output

        self.assertEqual(text, output.render_markdown(envelope))

    def test_repeated_runs_are_byte_identical(self):
        bundle = bundle_support.build_bundle(self.base)
        other = os.path.join(self.base, "out2")
        first = run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)
        second = run_cli("inventory", self.root, "--out", other, "--bundle", bundle)
        self.assertEqual(first, second)
        for name in ("inventory.json", "inventory.md"):
            self.assertEqual(self.read(name), self.read(name, other))

    def test_module_run_under_error_warnings_exits_0_with_empty_stderr(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=PROVENANCE_DIR)
        done = subprocess.run([sys.executable, "-B", "-W", "error", "-m", "sb_provenance", "inventory", self.root, "--out", self.out],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=self.base)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(len(done.stdout.decode("ascii").splitlines()), 2)


class ContentDigestTests(World):
    def digest_of(self, envelope):
        subset = {k: v for k, v in envelope.items() if k not in ("environment", "content_digest")}
        return hashlib.sha256(json.dumps(subset, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()

    def test_content_digest_follows_rule_3_1(self):
        run_cli("inventory", self.root, "--out", self.out)
        envelope = self.load()
        self.assertEqual(envelope["content_digest"], self.digest_of(envelope))

    def test_environment_is_excluded_from_the_digest(self):
        run_cli("inventory", self.root, "--out", self.out)
        first = self.load()
        other = os.path.join(self.base, "out2")
        fake = [{"name": "zz", "version": "1", "license": None, "license_expression": None, "license_classifiers": []}]
        with mock.patch.object(inventory, "read_distributions", return_value=fake):
            run_cli("inventory", self.root, "--out", other)
        second = self.load(other)
        self.assertNotEqual(first["environment"], second["environment"])
        self.assertEqual(second["environment"]["distributions"], fake)
        self.assertEqual(first["result"], second["result"])
        self.assertEqual(first["content_digest"], second["content_digest"])

    def test_digest_changes_when_the_tree_changes(self):
        run_cli("inventory", self.root, "--out", self.out)
        write(self.root, "src/demo/new.py", b"import re\n")
        other = os.path.join(self.base, "out2")
        run_cli("inventory", self.root, "--out", other)
        self.assertNotEqual(self.load()["content_digest"], self.load(other)["content_digest"])

    def test_digest_changes_when_the_bundle_changes(self):
        bundle = bundle_support.build_bundle(self.base)
        run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)
        write(bundle, "SKILL.md", b"different\n")
        other = os.path.join(self.base, "out2")
        run_cli("inventory", self.root, "--out", other, "--bundle", bundle)
        self.assertNotEqual(self.load()["content_digest"], self.load(other)["content_digest"])


class ResultContentTests(World):
    def test_manifest_summary_equals_the_manifest_command_on_a_rich_tree(self):
        root = build_synthetic_tree(self.base)
        run_cli("inventory", root, "--out", self.out)
        summary = self.load()["result"]["manifest_summary"]
        expected = manifest.build_result(root)
        self.assertEqual(sorted(summary), ["file_count", "kinds", "tree_digest"])
        self.assertEqual(summary, {k: expected[k] for k in ("tree_digest", "file_count", "kinds")})

    def test_license_named_files_equal_the_manifest_list_including_symlinks(self):
        os.symlink(NOTICE_NAME, os.path.join(self.root, "COPY" + "ING"))
        write(self.root, "docs/AUTH" + "ORS", b"names\n")
        run_cli("inventory", self.root, "--out", self.out)
        listed = self.load()["result"]["license_named_files"]
        self.assertEqual(listed, manifest.build_result(self.root)["license_named_files"])
        self.assertEqual(listed, ["COPY" + "ING", NOTICE_NAME, "docs/AUTH" + "ORS"])

    def test_import_counts_live_in_result_and_the_classes_in_environment(self):
        run_cli("inventory", self.root, "--out", self.out)
        envelope = self.load()
        self.assertEqual(envelope["result"]["imports"]["by_area"]["src"], {".": 1, "json": 1, "os": 1})
        self.assertEqual(envelope["environment"]["import_classification"]["tests/unit"],
                         {"stdlib": ["unittest"], "first_party": ["demo"], "third_party": []})
        self.assertNotIn("import_classification", envelope["result"])

    def test_missing_pyproject_is_in_the_output_not_an_error(self):
        os.remove(os.path.join(self.root, "pyproject.toml"))
        code, out, err = run_cli("inventory", self.root, "--out", self.out)
        self.assertEqual(code, 0)
        result = self.load()["result"]
        self.assertIsNone(result["pyproject"])
        self.assertEqual(result["pyproject_problem"], "missing")

    def test_unparsable_python_file_does_not_stop_the_run(self):
        write(self.root, "src/bad.py", b"def (:\n")
        code, _, _ = run_cli("inventory", self.root, "--out", self.out)
        self.assertEqual(code, 0)
        self.assertEqual(self.load()["result"]["imports"]["parse_failures"], [{"path": "src/bad.py", "exception": "SyntaxError"}])


    def test_a_bundle_file_with_a_name_that_is_not_utf8_is_reported_not_a_crash(self):
        bundle = bundle_support.build_bundle(self.base)
        try:
            with open(os.fsencode(bundle) + b"/bad\xffname", "wb") as handle:
                handle.write(b"odd\n")
        except OSError:
            self.skipTest("file system refuses a non-UTF-8 name")
        code, _, err = run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)
        self.assertEqual((code, err), (0, ""))
        found = self.load()["result"]["bundle"]
        self.assertEqual(found["extra_files"], ["bad\\xffname"])
        self.assertEqual(found["sha256sums_check"]["unlisted_files"], ["bad\\xffname"])
        again = os.path.join(self.base, "out2")
        self.assertEqual(run_cli("inventory", self.root, "--out", again, "--bundle", bundle)[0], 0)
        self.assertEqual(self.read("inventory.json"), self.read("inventory.json", again))


class SafetyTests(World):
    def check_refused(self, argv, message=None):
        before = snapshot(self.base)
        code, out, err = run_cli(*argv)
        self.assertEqual((code, out), (3, ""), argv)
        self.assertTrue(err.strip(), argv)
        if message:
            self.assertIn(message, err)
        self.assertEqual(snapshot(self.base), before, argv)

    def test_root_missing_file_or_symlink(self):
        self.check_refused(["inventory", os.path.join(self.base, "missing"), "--out", self.out])
        self.check_refused(["inventory", os.path.join(self.root, "pyproject.toml"), "--out", self.out])
        link = os.path.join(self.base, "rootlink")
        os.symlink(self.root, link)
        self.check_refused(["inventory", link, "--out", self.out])

    def test_out_exists_and_is_not_empty_or_is_a_file(self):
        write(self.out, "keep.txt", b"keep\n")
        self.check_refused(["inventory", self.root, "--out", self.out])
        other = os.path.join(self.base, "out_file")
        write(self.base, "out_file", b"file")
        self.check_refused(["inventory", self.root, "--out", other])

    def test_an_existing_empty_out_directory_is_accepted(self):
        os.makedirs(self.out)
        self.assertEqual(run_cli("inventory", self.root, "--out", self.out)[0], 0)
        self.assertEqual(sorted(os.listdir(self.out)), ["inventory.json", "inventory.md"])

    def test_out_inside_the_root_is_refused(self):
        self.check_refused(["inventory", self.root, "--out", os.path.join(self.root, "out")], "inside")
        self.check_refused(["inventory", self.root, "--out", os.path.join(self.root, "src")])

    def test_out_inside_the_bundle_is_refused(self):
        bundle = bundle_support.build_bundle(self.base)
        self.check_refused(["inventory", self.root, "--out", os.path.join(bundle, "out"), "--bundle", bundle], "inside")

    def test_out_inside_a_bundle_that_lies_inside_the_root_is_refused(self):
        bundle = bundle_support.build_bundle(self.root, name="bundle_in_root")
        self.check_refused(["inventory", self.root, "--out", os.path.join(bundle, "out"), "--bundle", bundle])

    def test_out_that_contains_the_root_or_the_bundle_is_refused(self):
        bundle = bundle_support.build_bundle(self.base)
        empty_parent = os.path.join(self.base, "holder")
        os.makedirs(empty_parent)
        inner_root = os.path.join(empty_parent, "r")
        os.makedirs(inner_root)
        self.check_refused(["inventory", inner_root, "--out", empty_parent], "contains")
        inner_bundle = bundle_support.build_bundle(empty_parent, name="b")
        self.check_refused(["inventory", self.root, "--out", empty_parent, "--bundle", inner_bundle])

    def test_out_that_is_a_symlink_into_the_root_is_refused(self):
        link = os.path.join(self.base, "outlink")
        os.symlink(os.path.join(self.root, "src"), link)
        self.check_refused(["inventory", self.root, "--out", link])

    def test_bundle_missing_not_a_directory_or_a_symlink(self):
        self.check_refused(["inventory", self.root, "--out", self.out, "--bundle", os.path.join(self.base, "nobundle")])
        write(self.base, "afile", b"x")
        self.check_refused(["inventory", self.root, "--out", self.out, "--bundle", os.path.join(self.base, "afile")])
        real = bundle_support.build_bundle(self.base)
        link = os.path.join(self.base, "bundlelink")
        os.symlink(real, link)
        self.check_refused(["inventory", self.root, "--out", self.out, "--bundle", link])

    def test_a_bundle_inside_the_root_may_be_read(self):
        bundle = bundle_support.build_bundle(self.root, name="bundle_in_root")
        before = snapshot(self.root)
        code, _, err = run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(snapshot(self.root), before)
        found = self.load()["result"]["bundle"]
        self.assertEqual(found["wheel"]["name"], "demo_pkg-1.0-py3-none-any.whl")
        self.assertEqual(self.load()["inputs"]["bundle"], "bundle_in_root")

    def test_subject_and_bundle_are_not_modified_and_nothing_appears_in_the_working_directory(self):
        bundle = bundle_support.build_bundle(self.base)
        before = snapshot(self.root), snapshot(bundle)
        cwd_before = listing(os.getcwd())
        self.assertEqual(run_cli("inventory", self.root, "--out", self.out, "--bundle", bundle)[0], 0)
        self.assertEqual((snapshot(self.root), snapshot(bundle)), before)
        self.assertEqual(listing(os.getcwd()), cwd_before)
        self.assertEqual(sorted(os.listdir(self.out)), ["inventory.json", "inventory.md"])
        self.assertEqual([n for n in os.listdir(self.out) if n.startswith(".")], [])

    def test_a_failure_while_writing_leaves_no_output_directory(self):
        with mock.patch.object(inventory.output, "write_outputs", side_effect=OSError("disk")):
            code, out, err = run_cli("inventory", self.root, "--out", self.out)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("unexpected internal error", err)
        self.assertFalse(os.path.exists(self.out))

    def test_usage_errors_exit_2(self):
        for argv in (["inventory"], ["inventory", self.root], ["inventory", self.root, "--out"],
                     ["inventory", self.root, "--out", self.out, "--bundle"], ["inventory", self.root, "--out", self.out, "extra"]):
            code, out, err = run_cli(*argv)
            self.assertEqual((code, out), (2, ""), argv)
            self.assertTrue(err.strip())
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
