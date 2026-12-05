"""CLI dispatch, exit codes (3.2), refusals and read-only guarantees (3.3), stdout shape (3.1)."""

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

from sb_provenance import cli, manifest, output
from sbprovenance import PROVENANCE_DIR
from sbprovenance.tree_support import build_synthetic_tree, listing, snapshot, td_digest_gnu, write

LINE = re.compile(r"^(manifest\.json|manifest\.md) ([0-9a-f]{64}) (\d+)$")
NOT_IMPLEMENTED = "not implemented in this build"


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
        self.root = build_synthetic_tree(self.base)
        self.out = os.path.join(self.base, "out")


class DispatchTests(unittest.TestCase):
    def test_commands_and_exit_codes_are_fixed(self):
        self.assertEqual(cli.COMMANDS, ("manifest", "inventory", "textscan", "classify-check", "similarity", "sample"))
        self.assertEqual((cli.EXIT_OK, cli.EXIT_INTERNAL, cli.EXIT_USAGE, cli.EXIT_REFUSAL, cli.EXIT_CLASSIFY), (0, 1, 2, 3, 4))
        self.assertEqual(set(cli.HANDLERS), set(cli.COMMANDS))
        self.assertIs(cli.HANDLERS["manifest"], manifest.run)
        # Later cards register their own handler by replacing one entry; every entry must stay callable and
        # whatever is not built yet must be the shared stub.
        for name in cli.COMMANDS:
            self.assertTrue(callable(cli.HANDLERS[name]), name)

    def test_every_command_has_the_documented_usage(self):
        self.assertEqual(sorted(cli.COMMAND_USAGE), sorted(cli.COMMANDS))
        self.assertEqual(cli.COMMAND_USAGE["manifest"], "manifest ROOT --out DIR")

    def test_main_returns_int_and_does_not_exit_the_interpreter(self):
        code, out, err = run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err)


class UsageAndStubTests(World):
    def test_usage_errors_exit_2_and_write_nothing(self):
        bad = [
            [],
            ["bogus"],
            ["manifest"],
            ["manifest", self.root],
            ["manifest", self.root, "--out"],
            ["manifest", self.root, "--out", self.out, "--bogus"],
            ["manifest", self.root, "extra", "--out", self.out],
            ["manifest", "--out", self.out],
            ["inventory", self.root, "--out", self.out, "--bundle"],
            ["textscan", self.root, "--out", self.out, "--terms-file"],
            ["similarity", "--subject", self.root, "--out", self.out],
            ["classify-check"],
            ["classify-check", "--scan", "x"],
            ["sample", self.root],
        ]
        before = snapshot(self.base)
        for argv in bad:
            code, out, err = run_cli(*argv)
            self.assertEqual((code, out), (2, ""), argv)
            self.assertTrue(err.strip(), argv)
            self.assertNotIn(NOT_IMPLEMENTED, err, argv)  # a usage error is reported as such, before any dispatch
        self.assertEqual(snapshot(self.base), before)

    def test_recognised_but_unbuilt_commands_exit_2_with_message_and_write_nothing(self):
        ref = os.path.join(self.base, "ref")
        write(ref, "r.txt", b"r\n")
        valid = [
            ["inventory", self.root, "--out", self.out],
            ["inventory", self.root, "--out", self.out, "--bundle", ref],
            ["textscan", self.root, "--out", self.out],
            ["textscan", self.root, "--out", self.out, "--terms-file", os.path.join(ref, "r.txt")],
            ["classify-check", "--scan", os.path.join(ref, "r.txt"), "--classification", os.path.join(ref, "r.txt")],
            ["similarity", "--subject", self.root, "--reference", "r=" + ref, "--out", self.out],
            ["similarity", "--subject", self.root, "--reference", "r=" + ref, "--reference", "s=" + ref, "--out", self.out],
            ["sample", self.root, "--out", self.out],
        ]
        before = snapshot(self.base)
        for argv in valid:
            if cli.HANDLERS[argv[0]] is not cli.not_implemented:
                continue  # a later card has registered this command; its own tests cover it
            code, out, err = run_cli(*argv)
            self.assertEqual((code, out), (2, ""), argv)
            self.assertIn(NOT_IMPLEMENTED, err, argv)
            self.assertFalse(os.path.exists(self.out), argv)
        self.assertEqual(snapshot(self.base), before)


class RefusalTests(World):
    def check_refused(self, argv, expect_in_message=None):
        before = snapshot(self.base)
        code, out, err = run_cli(*argv)
        self.assertEqual((code, out), (3, ""), argv)
        self.assertTrue(err.strip(), argv)
        if expect_in_message:
            self.assertIn(expect_in_message, err)
        self.assertEqual(snapshot(self.base), before, argv)  # nothing written, nothing created, nothing touched

    def test_root_missing(self):
        self.check_refused(["manifest", os.path.join(self.base, "missing"), "--out", self.out])

    def test_root_is_a_file(self):
        self.check_refused(["manifest", os.path.join(self.root, "a.txt"), "--out", self.out])

    def test_root_is_a_symlink(self):
        link = os.path.join(self.base, "rootlink")
        os.symlink(self.root, link)
        self.check_refused(["manifest", link, "--out", self.out])
        self.check_refused(["manifest", link + os.sep, "--out", self.out])

    def test_out_exists_and_is_not_empty(self):
        write(self.out, "keep.txt", b"keep\n")
        self.check_refused(["manifest", self.root, "--out", self.out])

    def test_out_is_a_file(self):
        write(self.base, "out", b"i am a file")
        self.check_refused(["manifest", self.root, "--out", self.out])

    def test_out_inside_root_even_when_it_does_not_exist_yet(self):
        self.check_refused(["manifest", self.root, "--out", os.path.join(self.root, "newdir")])
        self.check_refused(["manifest", self.root, "--out", os.path.join(self.root, "sub", "..", "other")])

    def test_out_inside_root_when_it_is_an_existing_empty_directory(self):
        os.mkdir(os.path.join(self.root, "emptyout"))
        self.check_refused(["manifest", self.root, "--out", os.path.join(self.root, "emptyout")])

    def test_out_is_the_root(self):
        self.check_refused(["manifest", self.root, "--out", self.root])

    def test_out_reaches_into_root_through_a_symlink(self):
        os.mkdir(os.path.join(self.root, "inner_empty"))
        link = os.path.join(self.base, "sneaky")
        os.symlink(os.path.join(self.root, "inner_empty"), link)
        self.check_refused(["manifest", self.root, "--out", link])

    def test_out_contains_the_root(self):
        self.check_refused(["manifest", self.root, "--out", self.base], "contains")

    def test_out_parent_missing(self):
        self.check_refused(["manifest", self.root, "--out", os.path.join(self.base, "no", "such", "out")])

    def test_refusal_checks_are_done_before_any_walk(self):
        with mock.patch.object(manifest, "build_result", side_effect=AssertionError("walked")):
            code, out, err = run_cli("manifest", os.path.join(self.base, "missing"), "--out", self.out)
        self.assertEqual(code, 3)
        self.assertNotIn("AssertionError", err)


class SuccessTests(World):
    def test_two_files_stdout_lines_and_numbers(self):
        code, out, err = run_cli("manifest", self.root, "--out", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(sorted(os.listdir(self.out)), ["manifest.json", "manifest.md"])
        lines = out.split("\n")
        self.assertEqual(lines[-1], "")
        lines = lines[:-1]
        self.assertEqual(len(lines), 2)
        for line in lines:
            match = LINE.match(line)
            self.assertTrue(match, line)
            name, sha, size = match.group(1), match.group(2), int(match.group(3))
            with open(os.path.join(self.out, name), "rb") as handle:
                data = handle.read()
            self.assertEqual((hashlib.sha256(data).hexdigest(), len(data)), (sha, size))
        self.assertEqual([LINE.match(x).group(1) for x in lines], ["manifest.json", "manifest.md"])

    def test_existing_empty_out_is_accepted(self):
        os.mkdir(self.out)
        code, out, err = run_cli("manifest", self.root, "--out", self.out)
        self.assertEqual(code, 0)
        self.assertEqual(len(os.listdir(self.out)), 2)

    def test_json_content_is_the_documented_envelope(self):
        run_cli("manifest", self.root, "--out", self.out)
        with open(os.path.join(self.out, "manifest.json"), encoding="ascii") as handle:
            text = handle.read()
        envelope = json.loads(text)
        self.assertEqual(text, output.canonical_json(envelope))
        self.assertEqual(envelope["content_digest"], output.compute_content_digest(envelope))
        self.assertEqual(envelope["result"], manifest.build_result(self.root))
        with open(os.path.join(self.out, "manifest.md"), encoding="ascii") as handle:
            self.assertEqual(handle.read(), output.render_markdown(envelope))

    def test_two_runs_give_byte_identical_files(self):
        second = os.path.join(self.base, "out2")
        run_cli("manifest", self.root, "--out", self.out)
        run_cli("manifest", self.root, "--out", second)
        for name in ("manifest.json", "manifest.md"):
            with open(os.path.join(self.out, name), "rb") as one, open(os.path.join(second, name), "rb") as two:
                self.assertEqual(one.read(), two.read(), name)

    def test_a_run_changes_no_byte_of_the_scanned_tree(self):
        before_snapshot = snapshot(self.root)
        before_td = td_digest_gnu(self.root)
        run_cli("manifest", self.root, "--out", self.out)
        self.assertEqual(snapshot(self.root), before_snapshot)
        self.assertEqual(td_digest_gnu(self.root), before_td)
        self.assertEqual(listing(self.base), ["out", "tree"])

    def test_tree_digest_in_output_equals_gnu_recipe(self):
        run_cli("manifest", self.root, "--out", self.out)
        with open(os.path.join(self.out, "manifest.json"), encoding="ascii") as handle:
            digest = json.load(handle)["result"]["tree_digest"]
        gnu = td_digest_gnu(self.root)
        if gnu is None:
            self.skipTest("GNU tools not available")
        self.assertEqual(digest, gnu)

    def test_output_does_not_depend_on_where_the_tree_lives(self):
        with tempfile.TemporaryDirectory() as other:
            other_root = build_synthetic_tree(other)
            second = os.path.join(other, "out")
            run_cli("manifest", self.root, "--out", self.out)
            run_cli("manifest", other_root, "--out", second)
            for name in ("manifest.json", "manifest.md"):
                with open(os.path.join(self.out, name), "rb") as one, open(os.path.join(second, name), "rb") as two:
                    self.assertEqual(one.read(), two.read(), name)


class InternalErrorTests(World):
    def test_unexpected_error_exits_1_with_traceback_and_leaves_nothing(self):
        before = snapshot(self.base)
        with mock.patch.object(manifest, "build_result", side_effect=RuntimeError("boom")):
            code, out, err = run_cli("manifest", self.root, "--out", self.out)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Traceback", err)
        self.assertIn("RuntimeError: boom", err)
        self.assertEqual(snapshot(self.base), before)
        self.assertFalse(os.path.exists(self.out))

    def test_failed_rename_leaves_an_empty_pre_existing_out_and_prints_nothing(self):
        os.mkdir(self.out)
        real = os.replace
        counter = []

        def flaky(src, dst):
            counter.append(dst)
            if len(counter) == 2:
                raise OSError("injected")
            return real(src, dst)

        with mock.patch.object(output.os, "replace", side_effect=flaky):
            code, out, err = run_cli("manifest", self.root, "--out", self.out)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Traceback", err)
        self.assertEqual(os.listdir(self.out), [])

    def test_failed_rename_removes_the_out_directory_it_created(self):
        with mock.patch.object(output.os, "replace", side_effect=OSError("injected")):
            code, out, err = run_cli("manifest", self.root, "--out", self.out)
        self.assertEqual((code, out), (1, ""))
        self.assertFalse(os.path.exists(self.out))
        self.assertEqual(listing(self.base), ["tree"])

    def test_failed_write_removes_the_out_directory_it_created(self):
        with mock.patch.object(output, "render_markdown", side_effect=ValueError("bad render")):
            code, out, err = run_cli("manifest", self.root, "--out", self.out)
        self.assertEqual((code, out), (1, ""))
        self.assertFalse(os.path.exists(self.out))


class SubprocessTests(World):
    def run_module(self, *argv):
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = PROVENANCE_DIR
        return subprocess.run(
            [sys.executable, "-B", "-W", "error", "-m", "sb_provenance"] + list(argv),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=self.base, check=False,
        )

    def test_module_invocation_under_warnings_as_errors(self):
        done = self.run_module("manifest", self.root, "--out", self.out)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        lines = done.stdout.decode("ascii").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(LINE.match(line) for line in lines))
        for line in lines:
            name, sha, size = line.split(" ")
            with open(os.path.join(self.out, name), "rb") as handle:
                data = handle.read()
            self.assertEqual((hashlib.sha256(data).hexdigest(), str(len(data))), (sha, size))

    def test_module_exit_codes(self):
        self.assertEqual(self.run_module().returncode, 2)
        self.assertEqual(self.run_module("manifest", os.path.join(self.base, "missing"), "--out", self.out).returncode, 3)
        unbuilt = [name for name in ("inventory", "textscan", "sample") if cli.HANDLERS[name] is cli.not_implemented]
        if unbuilt:  # shrinks to nothing once every command has been registered by its card
            done = self.run_module(unbuilt[0], self.root, "--out", self.out)
            self.assertEqual(done.returncode, 2)
            self.assertEqual(done.stdout, b"")
            self.assertIn(NOT_IMPLEMENTED.encode("ascii"), done.stderr)
            self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
