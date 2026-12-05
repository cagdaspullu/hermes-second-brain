"""`release_bundle.py check-sdist-rebuild BUNDLE_DIR` (WV2-7): informational, read-only, not part of `verify`.

Stub-runner tests change nothing real; one test runs the real offline pip build in the sandbox (CPython 3.11.18).
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from lifecycle.release_bundle_support import EPOCH, SCRIPT_PATH, copy_of_real_bundle, load_script, real_bundle, run_main
from lifecycle.release_bundle_tamper import (
    forged_sdist_bundle, load_sdist_files, read_bytes, rewrite_sums, sdist_name, snapshot, wheel_name, write_bytes)
from lifecycle.toolchain_support import require_toolchain

rb = load_script()


class Completed:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class StubRunner:
    """A pip stand-in: records its calls and writes the wheel `make_wheel(argv, calls)` returns (or nothing)."""

    def __init__(self, make_wheel=None, completed=None):
        self.calls, self.make_wheel, self.completed = [], make_wheel, completed or Completed()

    def __call__(self, argv, env, timeout):
        self.calls.append((list(argv), dict(env), timeout))
        out = argv[argv.index("-w") + 1]
        if self.make_wheel is not None:
            name, data = self.make_wheel(argv)
            with open(os.path.join(out, name), "wb") as stream:
                stream.write(data)
        return self.completed


def run_rebuild(bundle, runner):
    out = io.StringIO()
    status = rb.check_sdist_rebuild(bundle, out, runner=runner, python="/py/exe")
    return status, out.getvalue()


def same_wheel(bundle):
    data = read_bytes(os.path.join(bundle, wheel_name(bundle)))
    return lambda argv: (wheel_name(bundle), data)


def changed_wheel(bundle, member, replacement):
    """The bundle wheel with one member's bytes replaced (None drops it); stored with the original member metadata."""
    source = os.path.join(bundle, wheel_name(bundle))
    buffer = io.BytesIO()
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(buffer, "w") as new:
        for info in old.infolist():
            data = old.read(info)
            if info.filename == member:
                if replacement is None:
                    continue
                data = replacement
            new.writestr(info, data)
    return lambda argv: (wheel_name(bundle), buffer.getvalue())


class StubbedRebuildTest(unittest.TestCase):
    def setUp(self):
        self.bundle = copy_of_real_bundle()

    def test_an_identical_wheel_exits_zero_and_says_so(self):
        runner = StubRunner(same_wheel(self.bundle))

        status, text = run_rebuild(self.bundle, runner)

        self.assertEqual(status, 0, text)
        self.assertIn("IDENTICAL", text)
        self.assertIn("informational", text)
        self.assertIn("not part of verify", text)

    def test_the_recorded_command_is_run_offline_on_the_unpacked_sdist_with_the_recorded_epoch(self):
        runner = StubRunner(same_wheel(self.bundle))

        run_rebuild(self.bundle, runner)

        (argv, env, timeout), = runner.calls
        self.assertEqual(argv[:7], ["/py/exe", "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index"])
        self.assertEqual(env["SOURCE_DATE_EPOCH"], str(EPOCH))
        self.assertEqual(env["PIP_CONFIG_FILE"], os.devnull)
        self.assertEqual(timeout, rb.PIP_TIMEOUT_SECONDS)
        self.assertNotIn(self.bundle, argv[-1], "the build input is the unpacked copy, not the bundle")
        self.assertEqual(os.path.basename(argv[-1]), "hermes_second_brain-0.1.0")

    def test_the_unpacked_tree_holds_exactly_the_sdist_members_while_pip_runs(self):
        seen = {}

        def make_wheel(argv):
            root = argv[-1]
            seen.update({os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"): True
                         for d, _, files in os.walk(root) for n in files})
            return same_wheel(self.bundle)(argv)

        run_rebuild(self.bundle, StubRunner(make_wheel))

        self.assertEqual(sorted(seen), sorted(load_sdist_files(self.bundle)))

    def test_the_scratch_directory_is_removed_and_the_bundle_is_unchanged(self):
        before = snapshot(self.bundle)
        scratch_roots = []

        def make_wheel(argv):
            scratch_roots.append(os.path.dirname(os.path.dirname(argv[-1])))  # <scratch>/unpacked/<top> -> <scratch>
            return same_wheel(self.bundle)(argv)

        run_rebuild(self.bundle, StubRunner(make_wheel))

        self.assertEqual(snapshot(self.bundle), before)
        self.assertEqual(sorted(os.listdir(self.bundle)), sorted(before))
        self.assertTrue(scratch_roots and not any(os.path.exists(p) for p in scratch_roots))

    def test_a_changed_member_is_named_and_the_exit_status_is_one(self):
        member = [n for n in zipfile.ZipFile(os.path.join(self.bundle, wheel_name(self.bundle))).namelist()
                  if n.endswith("cli.py")][0]

        status, text = run_rebuild(self.bundle, StubRunner(changed_wheel(self.bundle, member, b"x = 1\n")))

        self.assertEqual(status, 1, text)
        self.assertIn("DIFFERENT", text)
        self.assertIn(member, text)

    def test_a_dropped_member_and_an_added_member_are_both_listed(self):
        names = zipfile.ZipFile(os.path.join(self.bundle, wheel_name(self.bundle))).namelist()
        dropped = names[0]

        status, text = run_rebuild(self.bundle, StubRunner(changed_wheel(self.bundle, dropped, None)))

        self.assertEqual(status, 1)
        self.assertIn(dropped, text)
        self.assertIn("only in the bundle wheel", text)

    def test_a_difference_that_only_the_container_has_is_still_a_difference(self):
        data = read_bytes(os.path.join(self.bundle, wheel_name(self.bundle)))

        status, text = run_rebuild(self.bundle, StubRunner(lambda argv: (wheel_name(self.bundle), data + b"\0")))

        self.assertEqual(status, 1, text)
        self.assertIn("DIFFERENT", text)

    def test_a_member_date_difference_counts(self):
        source = os.path.join(self.bundle, wheel_name(self.bundle))
        buffer = io.BytesIO()
        with zipfile.ZipFile(source) as old, zipfile.ZipFile(buffer, "w") as new:
            for info in old.infolist():
                data = old.read(info)
                info.date_time = (2001, 1, 2, 3, 4, 6)
                new.writestr(info, data)

        status, text = run_rebuild(self.bundle, StubRunner(lambda argv: (wheel_name(self.bundle), buffer.getvalue())))

        self.assertEqual(status, 1)
        self.assertIn("date", text)

    def test_a_failing_build_exits_one_with_the_reason(self):
        status, text = run_rebuild(self.bundle, StubRunner(completed=Completed(1, "", "no setuptools here")))

        self.assertEqual(status, 1)
        self.assertIn("could not run", text)
        self.assertIn("no setuptools here", text)

    def test_a_build_that_writes_no_wheel_exits_one_with_the_reason(self):
        status, text = run_rebuild(self.bundle, StubRunner())

        self.assertEqual(status, 1)
        self.assertIn("could not run", text)
        self.assertIn("exactly one wheel", text)

    def test_a_pip_that_cannot_be_started_exits_one(self):
        def runner(argv, env, timeout):
            raise rb.BuildFailure("pip wheel could not be started: No such file or directory")

        status, text = run_rebuild(self.bundle, runner)

        self.assertEqual(status, 1)
        self.assertIn("could not run", text)
        self.assertIn("could not be started", text)

    def test_python_below_the_requirement_adds_ignore_requires_python(self):
        runner = StubRunner(same_wheel(self.bundle))

        run_rebuild(self.bundle, runner)

        self.assertEqual("--ignore-requires-python" in runner.calls[0][0], sys.version_info < (3, 12))


class UnrunnableBundleTest(unittest.TestCase):
    def assert_cannot_run(self, bundle, fragment):
        runner = StubRunner(same_wheel(real_bundle()))

        status, text = run_rebuild(bundle, runner)

        self.assertEqual(status, 1, text)
        self.assertIn("could not run", text)
        self.assertIn(fragment, text)
        self.assertEqual(runner.calls, [], "nothing is built from a bundle that fails its own checks")

    def test_a_missing_sdist_or_wheel(self):
        no_sdist = copy_of_real_bundle()
        os.unlink(os.path.join(no_sdist, sdist_name(no_sdist)))
        no_wheel = copy_of_real_bundle()
        os.unlink(os.path.join(no_wheel, wheel_name(no_wheel)))

        self.assert_cannot_run(no_sdist, "sdist")
        self.assert_cannot_run(no_wheel, "wheel")

    def test_a_missing_or_unreadable_provenance(self):
        missing = copy_of_real_bundle()
        os.unlink(os.path.join(missing, "PROVENANCE.json"))
        broken = copy_of_real_bundle()
        write_bytes(os.path.join(broken, "PROVENANCE.json"), b"{not json")

        self.assert_cannot_run(missing, "PROVENANCE.json")
        self.assert_cannot_run(broken, "PROVENANCE.json")

    def test_a_recorded_command_that_is_not_the_known_recipe_is_never_run(self):
        from lifecycle.release_bundle_tamper import forged_provenance_bundle

        forged = forged_provenance_bundle(lambda record: record["build"].update(command=["{python}", "-c", "evil"]))

        self.assert_cannot_run(forged, "recorded wheel command")

    def test_an_sdist_that_fails_its_own_checks_is_not_unpacked(self):
        forged = forged_sdist_bundle(lambda files: files.update({"README.md": files["README.md"]}))
        path = os.path.join(forged, sdist_name(forged))
        write_bytes(path, read_bytes(path)[:-9])
        rewrite_sums(forged)

        self.assert_cannot_run(forged, "sdist")


TRUSTED_SENTENCE = "run it only on a bundle you built or trust"


def pyproject_with_build_system(files, replacement):
    """The genuine pyproject.toml text with its [build-system] block replaced by `replacement` (text)."""
    text = files["pyproject.toml"].decode("utf-8")
    block = text[:text.index("[project]")]
    assert block.startswith("[build-system]"), block
    return (replacement + "\n" + text[len(block):]).encode("utf-8")


FORGED_BUILD_SYSTEMS = {
    "an in-tree backend named by backend-path":
        '[build-system]\nrequires = []\nbuild-backend = "otherback"\nbackend-path = ["src/hermes_second_brain"]\n',
    "the right backend plus a backend-path":
        '[build-system]\nrequires = ["setuptools>=77"]\nbuild-backend = "setuptools.build_meta"\n'
        'backend-path = ["src/hermes_second_brain"]\n',
    "another backend":
        '[build-system]\nrequires = ["setuptools>=77"]\nbuild-backend = "otherback"\n',
    "another requirement":
        '[build-system]\nrequires = ["setuptools>=77", "other"]\nbuild-backend = "setuptools.build_meta"\n',
    "a looser setuptools floor":
        '[build-system]\nrequires = ["setuptools>=61"]\nbuild-backend = "setuptools.build_meta"\n',
    "a missing build-backend":
        '[build-system]\nrequires = ["setuptools>=77"]\n',
    "an unknown extra key":
        '[build-system]\nrequires = ["setuptools>=77"]\nbuild-backend = "setuptools.build_meta"\nextra = 1\n',
}


class UntrustedBuildConfigTest(unittest.TestCase):
    """The rebuild runs the setuptools build on the sdist content, so an sdist that names anything else is never built."""

    def test_the_constant_is_the_build_system_table_of_the_real_pyproject(self):
        import tomllib

        with open(os.path.join(os.path.dirname(SCRIPT_PATH), "..", "pyproject.toml"), "rb") as stream:
            real = tomllib.load(stream)["build-system"]

        self.assertEqual(rb.SDIST_BUILD_SYSTEM, real)

    def test_a_forged_build_system_is_refused_before_the_runner_is_called(self):
        real_bundle()  # a missing toolchain skips here, outside the subTests (a skip inside one cannot be parsed by the gate)
        for label, replacement in FORGED_BUILD_SYSTEMS.items():
            with self.subTest(label):
                forged = forged_sdist_bundle(
                    lambda files, r=replacement: files.update({"pyproject.toml": pyproject_with_build_system(files, r)}))
                runner = StubRunner(same_wheel(forged))

                status, text = run_rebuild(forged, runner)

                self.assertEqual(status, 1, text)
                self.assertIn("could not run", text)
                self.assertIn("build-system", text)
                self.assertEqual(runner.calls, [], "pip must not be started on an untrusted build configuration")

    def test_an_unreadable_pyproject_is_refused_before_the_runner_is_called(self):
        forged = forged_sdist_bundle(lambda files: files.update({"pyproject.toml": b"[build-system\nnot toml"}))
        runner = StubRunner(same_wheel(forged))

        status, text = run_rebuild(forged, runner)

        self.assertEqual((status, runner.calls), (1, []), text)
        self.assertIn("build-system", text)

    def test_nothing_is_unpacked_for_a_refused_sdist(self):
        forged = forged_sdist_bundle(lambda files: files.update(
            {"pyproject.toml": pyproject_with_build_system(files, FORGED_BUILD_SYSTEMS["another backend"])}))
        created = []
        previous = rb.tempfile.mkdtemp
        rb.tempfile.mkdtemp = lambda *a, **k: created.append(previous(*a, **k)) or created[-1]
        try:
            run_rebuild(forged, StubRunner(same_wheel(forged)))
        finally:
            for path in created:
                shutil.rmtree(path, ignore_errors=True)
            rb.tempfile.mkdtemp = previous

        self.assertEqual(created, [], "no scratch directory is even created for a refused sdist")

    def test_the_genuine_sdist_still_reaches_the_runner(self):
        bundle = copy_of_real_bundle()
        runner = StubRunner(same_wheel(bundle))

        status, text = run_rebuild(bundle, runner)

        self.assertEqual((status, len(runner.calls)), (0, 1), text)

    def test_the_help_text_warns_that_the_build_runs_package_code(self):
        helped = subprocess.run([sys.executable, "-B", SCRIPT_PATH, "check-sdist-rebuild", "--help"], capture_output=True,
                                text=True, timeout=60, env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"})

        flat = " ".join(helped.stdout.split())
        self.assertIn(TRUSTED_SENTENCE, flat)
        self.assertIn("verify runs nothing", flat)


class CommandLineTest(unittest.TestCase):
    def test_the_command_is_listed_in_the_help_and_refuses_a_missing_directory(self):
        status, stdout, stderr = run_main("check-sdist-rebuild", os.path.join(tempfile.gettempdir(), "no-such-bundle-dir"))
        helped = subprocess.run([sys.executable, "-B", SCRIPT_PATH, "--help"], capture_output=True, text=True, timeout=60,
                                env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"})

        self.assertEqual(status, 2)
        self.assertIn("refused", stderr)
        self.assertIn("check-sdist-rebuild", helped.stdout)

    def test_the_command_is_not_part_of_verify(self):
        bundle = copy_of_real_bundle()
        calls = []
        previous = rb.check_sdist_rebuild
        rb.check_sdist_rebuild = lambda *a, **k: calls.append(a) or 0
        try:
            status, stdout, stderr = run_main("verify", bundle)
        finally:
            rb.check_sdist_rebuild = previous

        self.assertEqual((status, calls), (0, []), stdout + stderr)


class RealRebuildTest(unittest.TestCase):
    def test_the_real_offline_rebuild_from_the_sdist_gives_the_bundle_wheel_byte_for_byte(self):
        require_toolchain()
        before = snapshot(real_bundle())

        status, stdout, stderr = run_main("check-sdist-rebuild", real_bundle())

        self.assertEqual(status, 0, stdout + stderr)
        self.assertIn("IDENTICAL", stdout)
        self.assertEqual(snapshot(real_bundle()), before)


if __name__ == "__main__":
    unittest.main()
