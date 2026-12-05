"""scripts/lifecycle_gate.py refuses unsafe arguments before it starts any child process or writes any report."""

import io
import os
import shutil
import unittest
from unittest import mock

from lifecycle.lifecycle_gate_support import ACTIVE_VARIABLE, GOOD_ENVIRONMENT, FakeRun, REPO_ROOT, lg, new_dir

GOOD_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "golden"


class RefusalTest(unittest.TestCase):
    def setUp(self):
        self.base = new_dir(self)
        self.tmp = self.base / "tmp"
        self.tmp.mkdir()
        self.out = self.base / "out"
        self.run_ = FakeRun()

    def main(self, *argv, environ=None, environment=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        environ = {"PATH": os.environ.get("PATH", ""), "TMPDIR": str(self.tmp)} if environ is None else environ
        code = lg.main(list(argv), environ=environ, run=self.run_, checks=(), environment=environment, stdout=stdout, stderr=stderr)
        return code, stdout.getvalue(), stderr.getvalue()

    def assert_refused(self, code, stderr, *phrases):
        self.assertEqual(code, 2, stderr)
        for phrase in phrases:
            self.assertIn(phrase, stderr)
        self.assertEqual(self.run_.calls, [], "no child process was started")
        self.assertFalse(self.out.exists(), "no report directory was created")
        self.assertEqual(list(self.tmp.iterdir()), [], "no temporary tree is left behind")

    def test_an_out_directory_inside_the_repository_is_refused(self):
        code, _, stderr = self.main("--out", str(REPO_ROOT / "lifecycle-report"))

        self.assertEqual(code, 2)
        self.assertIn("inside the repository", stderr)
        self.assertFalse((REPO_ROOT / "lifecycle-report").exists())

    def test_the_repository_itself_is_not_an_out_directory(self):
        code, _, stderr = self.main("--out", str(REPO_ROOT))

        self.assertEqual(code, 2)
        self.assertIn("inside the repository", stderr)

    def test_an_out_path_that_goes_through_a_dot_dot_into_the_repository_is_refused(self):
        code, _, stderr = self.main("--out", str(self.base / ".." / REPO_ROOT.name))

        self.assertEqual(code, 2, stderr)

    def test_an_out_directory_inside_the_fixture_is_refused(self):
        code, _, stderr = self.main("--out", str(GOOD_FIXTURE / "notes" / "reports"))

        self.assertEqual(code, 2)
        self.assertIn("inside", stderr)

    def copy_of_the_fixture_outside_the_repository(self):
        fixture = self.base / "fixture"
        shutil.copytree(GOOD_FIXTURE, fixture)
        return fixture

    def test_an_out_directory_inside_a_fixture_that_lies_outside_the_repository_is_refused(self):
        fixture = self.copy_of_the_fixture_outside_the_repository()

        for out in (fixture / "reports", fixture / "notes" / "reports", fixture):
            with self.subTest(out=str(out.relative_to(self.base))):
                code, _, stderr = self.main("--out", str(out), "--source-fixture", str(fixture))

                self.assert_refused_without_out_check(code, stderr, "inside the source fixture")
                self.assertFalse((fixture / "reports").exists(), "nothing was written into the fixture")

    def test_a_sibling_of_the_fixture_outside_the_repository_is_a_good_out_directory(self):
        fixture = self.copy_of_the_fixture_outside_the_repository()

        code, _, stderr = self.main("--out", str(self.base / "fixture-reports"), "--source-fixture", str(fixture), environment=GOOD_ENVIRONMENT)

        self.assertEqual(code, 3, stderr)

    def test_an_error_that_is_not_a_refusal_is_reported_without_a_traceback_and_exits_2(self):
        def broken(path):
            raise OSError(28, "No space left on device")

        with mock.patch.object(lg, "snapshot_tree", broken):
            code, stdout, stderr = self.main("--out", str(self.out), environment=GOOD_ENVIRONMENT)

        self.assertEqual(code, 2, stderr)
        self.assertIn("lifecycle_gate: error: OSError", stderr)
        self.assertNotIn("Traceback", stderr)
        self.assertEqual(stdout, "")
        self.assertFalse(self.out.exists(), "no report was written")
        self.assertEqual(list(self.tmp.iterdir()), [], "the temporary work directory was removed again")

    def test_an_out_path_that_is_a_file_is_refused(self):
        (self.base / "a-file").write_text("x", encoding="utf-8")

        code, _, stderr = self.main("--out", str(self.base / "a-file"))

        self.assertEqual(code, 2)
        self.assertIn("not a directory", stderr)

    def test_an_out_directory_that_contains_the_temporary_base_is_refused(self):
        code, _, stderr = self.main("--out", str(self.base))

        self.assert_refused_without_out_check(code, stderr, "overlaps the harness")

    def assert_refused_without_out_check(self, code, stderr, phrase):
        self.assertEqual(code, 2, stderr)
        self.assertIn(phrase, stderr)
        self.assertEqual(self.run_.calls, [])
        self.assertEqual(list(self.tmp.iterdir()), [], "the temporary work directory was removed again")

    def test_an_out_directory_that_is_the_temporary_base_itself_is_refused(self):
        code, _, stderr = self.main("--out", str(self.tmp))

        self.assert_refused_without_out_check(code, stderr, "overlaps the harness")

    def test_a_fixture_without_the_synthetic_marker_is_refused(self):
        fixture = self.base / "fixture"
        (fixture / "notes").mkdir(parents=True)
        (fixture / "golden_queries.json").write_text("{}", encoding="utf-8")

        code, _, stderr = self.main("--out", str(self.out), "--source-fixture", str(fixture))

        self.assert_refused(code, stderr, "SYNTHETIC_FIXTURE")

    def test_a_marker_that_is_a_symlink_or_directory_is_not_a_marker(self):
        fixture = self.base / "fixture"
        (fixture / "notes").mkdir(parents=True)
        (fixture / "golden_queries.json").write_text("{}", encoding="utf-8")
        (fixture / "SYNTHETIC_FIXTURE").mkdir()

        code, _, stderr = self.main("--out", str(self.out), "--source-fixture", str(fixture))

        self.assert_refused(code, stderr, "SYNTHETIC_FIXTURE")

    def test_a_marked_fixture_without_notes_or_queries_is_refused(self):
        fixture = self.base / "fixture"
        fixture.mkdir()
        (fixture / "SYNTHETIC_FIXTURE").write_text("", encoding="utf-8")

        code, _, stderr = self.main("--out", str(self.out), "--source-fixture", str(fixture))

        self.assert_refused(code, stderr, "notes/")

    def test_a_missing_fixture_directory_is_refused(self):
        code, _, stderr = self.main("--out", str(self.out), "--source-fixture", str(self.base / "nope"))

        self.assert_refused(code, stderr, "not a directory")

    def test_the_recursion_guard_refuses_before_anything_else(self):
        code, _, stderr = self.main("--out", str(self.out), environ={ACTIVE_VARIABLE: "1", "TMPDIR": str(self.tmp)})

        self.assert_refused(code, stderr, ACTIVE_VARIABLE)

    def test_the_guard_refuses_even_with_an_empty_value(self):
        code, _, stderr = self.main("--out", str(self.out), environ={ACTIVE_VARIABLE: "", "TMPDIR": str(self.tmp)})

        self.assert_refused(code, stderr, ACTIVE_VARIABLE)

    def test_a_missing_out_argument_is_a_refusal_not_a_traceback(self):
        code, _, stderr = self.main()

        self.assertEqual(code, 2)
        self.assertIn("--out", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_an_unknown_argument_is_a_refusal(self):
        code, _, stderr = self.main("--out", str(self.out), "--wheel", "x.whl")

        self.assert_refused(code, stderr, "unrecognized")

    def test_a_bundle_that_is_not_a_directory_is_refused(self):
        code, _, stderr = self.main("--out", str(self.out), "--bundle", str(self.base / "nope"))

        self.assert_refused(code, stderr, "--bundle")

    def test_an_out_directory_that_overlaps_the_given_bundle_is_refused(self):
        bundle = self.base / "bundle"
        bundle.mkdir()

        for out in (bundle / "reports", bundle, self.base):
            with self.subTest(out=str(out)):
                code, _, stderr = self.main("--out", str(out), "--bundle", str(bundle))

                self.assertEqual(code, 2, stderr)
                self.assertIn("overlap", stderr)
                self.assertEqual(self.run_.calls, [])

    def test_an_interpreter_that_is_not_an_executable_file_is_refused(self):
        (self.base / "not-executable").write_text("", encoding="utf-8")
        for option in (str(self.base / "nope"), str(self.base / "not-executable"), "no-such-interpreter-xyz"):
            with self.subTest(option=option):
                code, _, stderr = self.main("--out", str(self.out), "--interpreter", option)

                self.assert_refused(code, stderr, "--interpreter")

    def test_a_temporary_directory_inside_the_repository_is_refused(self):
        code, _, stderr = self.main("--out", str(self.out), environ={"TMPDIR": str(REPO_ROOT / "tests")})

        self.assertEqual(code, 2)
        self.assertIn("inside the repository", stderr)
        self.assertEqual(self.run_.calls, [])


class RunsOfTheHarnessAreSeparateTest(unittest.TestCase):
    def test_the_guard_variable_is_the_documented_one(self):
        self.assertEqual(lg.ACTIVE_VARIABLE, "SECOND_BRAIN_LG_ACTIVE")


if __name__ == "__main__":
    unittest.main()
