"""`release_bundle.py build` against the real repository (a real sandbox build, CPython 3.11.18) and with a fake pip runner.

The real bundle is built once per test process by release_bundle_support.real_bundle(). The wheel is compiled twice per
build (reproducibility check), so these tests are slow by design.
"""

import getpass
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import unittest
import zipfile

from lifecycle.release_bundle_support import EPOCH, REPO_ROOT, load_script, real_bundle, run_main, scratch_dir
from lifecycle.release_bundle_tamper import sdist_name
from lifecycle.toolchain_support import installed_versions, require_toolchain

rb = load_script()
BUNDLE_FILES = {"SHA256SUMS", "PROVENANCE.json", "SKILL.md", "second-brain-installer.pyz"}
WHEEL_PATTERN = re.compile(r"hermes_second_brain-[0-9][0-9A-Za-z.]*-py3-none-any\.whl")


def read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def read_json(path):
    return json.loads(read_bytes(path).decode("utf-8"))


def wheel_name(bundle):
    names = [name for name in os.listdir(bundle) if name.endswith(".whl")]
    assert len(names) == 1, names
    return names[0]


class BundleContentTest(unittest.TestCase):
    def test_bundle_directory_holds_exactly_six_files(self):
        bundle = real_bundle()

        names = set(os.listdir(bundle))

        self.assertEqual(len(names), 6)
        self.assertEqual(names, BUNDLE_FILES | {wheel_name(bundle), sdist_name(bundle)})
        self.assertRegex(wheel_name(bundle), WHEEL_PATTERN)
        self.assertEqual(sdist_name(bundle), "hermes_second_brain-0.1.0.tar.gz")

    def test_skill_file_is_a_byte_copy_of_the_adapter_file(self):
        copied = read_bytes(os.path.join(real_bundle(), "SKILL.md"))

        self.assertEqual(copied, read_bytes(os.path.join(REPO_ROOT, rb.SKILL_SOURCE)))

    def test_sums_cover_five_files_not_themselves_and_match_the_bytes(self):
        bundle = real_bundle()

        digests = rb.parse_sums(read_bytes(os.path.join(bundle, "SHA256SUMS")).decode("utf-8"))

        self.assertEqual(len(digests), 5)
        self.assertEqual(set(digests), BUNDLE_FILES - {"SHA256SUMS"} | {wheel_name(bundle), sdist_name(bundle)})
        for name, digest in digests.items():
            with self.subTest(name=name):
                self.assertEqual(rb.sha256_file(os.path.join(bundle, name)), digest)

    @unittest.skipUnless(shutil.which("sha256sum"), "sha256sum is not installed")
    def test_gnu_sha256sum_accepts_the_checksum_file(self):
        finished = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=real_bundle(), capture_output=True, text=True,
                                  timeout=60)

        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(finished.stdout.count(": OK"), 5)

    def test_pyz_is_executable_and_wheel_has_no_installer_member(self):
        bundle = real_bundle()

        self.assertEqual(os.stat(os.path.join(bundle, rb.PYZ_NAME)).st_mode & 0o777, 0o755)
        with zipfile.ZipFile(os.path.join(bundle, wheel_name(bundle))) as archive:
            names = archive.namelist()
        self.assertEqual([n for n in names if n.startswith(("installer", "sb_installer", "tests", "adapters"))], [])

    def test_wheel_members_equal_the_package_sources_plus_the_skill_data_file_plus_six_dist_info_members(self):
        bundle = real_bundle()
        source_root = os.path.join(REPO_ROOT, "src")
        expected = sorted(
            os.path.relpath(os.path.join(d, n), source_root).replace(os.sep, "/")
            for d, subdirectories, files in os.walk(source_root) if "__pycache__" not in d for n in files
            if n.endswith(".py"))

        with zipfile.ZipFile(os.path.join(bundle, wheel_name(bundle))) as archive:
            names = archive.namelist()

        version = re.match(r"hermes_second_brain-(.+)-py3-none-any\.whl", wheel_name(bundle)).group(1)
        dist_info = ["hermes_second_brain-%s.dist-info/%s" % (version, n)
                     for n in ("METADATA", "RECORD", "WHEEL", "entry_points.txt", "top_level.txt", "licenses/LICENSE")]
        self.assertEqual(sorted(names), sorted(expected + [rb.SKILL_DATA_MEMBER] + dist_info))
        self.assertGreater(len(expected), 30)


class ProvenanceRecordTest(unittest.TestCase):
    def setUp(self):
        self.bundle = real_bundle()
        self.record = read_json(os.path.join(self.bundle, "PROVENANCE.json"))

    def test_top_level_keys_and_release_status_constants(self):
        self.assertEqual(sorted(self.record), sorted([
            "schema_version", "release_status", "release_status_reason", "package", "artifacts", "source", "build",
            "reproducibility", "reproducible_build_checked", "non_claims"]))
        self.assertEqual(self.record["schema_version"], 2)
        self.assertEqual(self.record["release_status"], "private-blocked")
        self.assertEqual(self.record["release_status_reason"], rb.RELEASE_STATUS_REASON)
        self.assertEqual(self.record["non_claims"], list(rb.NON_CLAIMS))

    def test_package_and_artifact_facts_equal_the_files(self):
        self.assertEqual(self.record["package"]["name"], "hermes-second-brain")
        self.assertEqual(self.record["package"]["version"], "0.1.0")
        artifacts = {a["role"]: a for a in self.record["artifacts"]}
        self.assertEqual([a["role"] for a in self.record["artifacts"]], ["wheel", "sdist", "zipapp", "skill"])
        self.assertEqual(artifacts["wheel"]["name"], wheel_name(self.bundle))
        self.assertEqual(artifacts["sdist"]["name"], sdist_name(self.bundle))
        self.assertEqual(artifacts["zipapp"]["name"], rb.PYZ_NAME)
        self.assertEqual(artifacts["skill"]["name"], "SKILL.md")
        for artifact in artifacts.values():
            with self.subTest(artifact=artifact["name"]):
                path = os.path.join(self.bundle, artifact["name"])
                self.assertEqual(artifact["sha256"], rb.sha256_file(path))
                self.assertEqual(artifact["size_bytes"], os.path.getsize(path))
                self.assertEqual(sorted(artifact), ["name", "role", "sha256", "size_bytes"])

    def test_source_digest_covers_the_staged_files(self):
        staged = rb.stage_sources(REPO_ROOT, os.path.join(scratch_dir(), "stage"))

        source = self.record["source"]

        self.assertEqual(source["tree_digest_algorithm"], "sha256 of sorted 'relpath NUL sha256 LF' lines")
        self.assertEqual(source["tree_sha256"], rb.tree_digest(staged.digests))
        self.assertEqual(source["file_count"], len(staged.digests))
        self.assertIsNone(source["vcs_revision"])

    def test_build_facts_are_observed_not_assumed(self):
        build = self.record["build"]

        self.assertEqual(build["source_date_epoch"], EPOCH)
        self.assertEqual(build["umask"], "022")
        self.assertEqual(build["build_python_meets_requires"], sys.version_info >= (3, 12))
        self.assertEqual("--ignore-requires-python" in build["command"], sys.version_info < (3, 12))
        self.assertEqual(build["toolchain"], {
            "implementation": platform.python_implementation(), "python": platform.python_version(), **installed_versions()})
        self.assertEqual(build["builder_platform"], {"system": platform.system(), "machine": platform.machine()})

    def test_record_holds_no_host_user_or_absolute_path(self):
        text = read_bytes(os.path.join(self.bundle, "PROVENANCE.json")).decode("utf-8")

        user = getpass.getuser()
        # the user name may be a substring of the package name, so it is only forbidden as a value or a path part
        for forbidden in (platform.node(), '"%s"' % user, "/%s" % user, os.path.expanduser("~"), REPO_ROOT, "/tmp", "/var"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, text)

    def test_reproducibility_fields_agree_with_each_other(self):
        reproducibility = self.record["reproducibility"]

        self.assertEqual(reproducibility["builds_compared"], 2)
        self.assertEqual(sorted(reproducibility), sorted(["builds_compared", "wheel_sha256_identical", "sdist_sha256_identical",
                                                          "pyz_sha256_identical", "scope", "difference"]))
        identical = (reproducibility["wheel_sha256_identical"] and reproducibility["sdist_sha256_identical"]
                     and reproducibility["pyz_sha256_identical"])
        self.assertEqual(self.record["reproducible_build_checked"], identical)
        self.assertEqual(reproducibility["difference"] is None, identical)
        self.assertIn("same toolchain", reproducibility["scope"])
        self.assertIn("not tested", reproducibility["scope"])


class IndependentRebuildTest(unittest.TestCase):
    """The claim 'reproducible_build_checked' is only worth something if a separate invocation really agrees."""

    def test_a_second_independent_build_reproduces_every_file_when_the_record_says_so(self):
        first = real_bundle()
        second = os.path.join(scratch_dir(), "second")

        status, _, stderr = run_main("build", "--out", second, "--source-date-epoch", str(EPOCH))

        self.assertEqual(status, 0, stderr)
        record = read_json(os.path.join(first, "PROVENANCE.json"))
        same = {name: read_bytes(os.path.join(first, name)) == read_bytes(os.path.join(second, name))
                for name in os.listdir(first)}
        if record["reproducible_build_checked"]:
            self.assertEqual(same, {name: True for name in os.listdir(first)})
        else:
            self.assertFalse(all(same.values()), "record says not reproducible but a second build is byte-identical")

    def test_a_different_epoch_changes_the_wheel_the_sdist_and_the_zipapp(self):
        first = real_bundle()
        other = os.path.join(scratch_dir(), "other-epoch")

        status, _, stderr = run_main("build", "--out", other, "--source-date-epoch", str(EPOCH + 4 * 86400))

        self.assertEqual(status, 0, stderr)
        for name in (wheel_name(first), sdist_name(first), rb.PYZ_NAME):
            with self.subTest(name=name):
                self.assertNotEqual(read_bytes(os.path.join(first, name)), read_bytes(os.path.join(other, name)))


def licence_text():
    with open(os.path.join(REPO_ROOT, "LICENSE"), encoding="utf-8") as stream:
        return stream.read()


class FakeCompleted:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class FakePipTest(unittest.TestCase):
    """Behaviour around the pip child process, with an injected runner (no real build)."""

    def out_dir(self):
        return os.path.join(scratch_dir(), "out")

    def test_pip_failure_fails_the_build_and_leaves_the_out_dir_empty(self):
        out = self.out_dir()
        calls = []

        def runner(argv, env, timeout):
            calls.append((argv, env, timeout))
            return FakeCompleted(returncode=1, stderr="boom")

        with self.assertRaises(rb.BuildFailure) as caught:
            rb.build_bundle(REPO_ROOT, out, EPOCH, runner=runner)

        self.assertIn("pip wheel failed", str(caught.exception))
        self.assertIn("boom", str(caught.exception))
        self.assertEqual(os.listdir(out) if os.path.isdir(out) else [], [])
        self.assertEqual(len(calls), 1)

    def test_pip_that_writes_no_wheel_fails_the_build(self):
        with self.assertRaises(rb.BuildFailure) as caught:
            rb.build_bundle(REPO_ROOT, self.out_dir(), EPOCH, runner=lambda argv, env, timeout: FakeCompleted())

        self.assertIn("exactly one wheel", str(caught.exception))

    def test_child_environment_and_argv_follow_the_recipe(self):
        calls = []

        def runner(argv, env, timeout):
            calls.append((argv, env, timeout))
            return FakeCompleted(returncode=1)

        for version_info, ignore in (((3, 11, 18), True), ((3, 12, 1), False)):
            with self.subTest(version_info=version_info):
                with self.assertRaises(rb.BuildFailure):
                    rb.build_bundle(REPO_ROOT, self.out_dir(), EPOCH, runner=runner, python="/py/exe",
                                    version_info=version_info)
                argv, env, timeout = calls[-1]
                self.assertEqual(argv[:7], ["/py/exe", "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index"])
                self.assertEqual("--ignore-requires-python" in argv, ignore)
                self.assertEqual(env["SOURCE_DATE_EPOCH"], str(EPOCH))
                self.assertEqual(env["PIP_CONFIG_FILE"], os.devnull)
                self.assertEqual(sorted(env), sorted(["PATH", "HOME", "TMPDIR", "SOURCE_DATE_EPOCH", "PIP_CONFIG_FILE",
                                                      "PIP_DISABLE_PIP_VERSION_CHECK", "PYTHONDONTWRITEBYTECODE"]))
                self.assertEqual(timeout, rb.PIP_TIMEOUT_SECONDS)

    def test_parent_environment_values_never_reach_the_child(self):
        calls = []
        canaries = {"SB_TEST_SECRET": "x", "PIP_INDEX_URL": "http://example.invalid", "PYTHONPATH": "/nope",
                    "PIP_FIND_LINKS": "/nope"}
        previous = {key: os.environ.get(key) for key in canaries}
        os.environ.update(canaries)
        try:
            with self.assertRaises(rb.BuildFailure):
                rb.build_bundle(REPO_ROOT, self.out_dir(), EPOCH,
                                runner=lambda argv, env, timeout: calls.append(env) or FakeCompleted(returncode=1))
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

        for key in canaries:
            self.assertNotIn(key, calls[0])

    def fake_repo(self):
        root = os.path.join(scratch_dir(), "repo")
        for relative, text in (("pyproject.toml", "[project]\nname = 'x'\nrequires-python = '>=3.12'\n"), ("README.md", "r\n"),
                               ("LICENSE", licence_text()),
                               ("src/pkg/__init__.py", ""), ("installer/sb_installer/__init__.py", ""),
                               ("src/hermes_second_brain/skill_data/SKILL.md", "original\n"),
                               ("adapters/hermes/skills/second-brain/SKILL.md", "original\n")):
            os.makedirs(os.path.dirname(os.path.join(root, relative)), exist_ok=True)
            with open(os.path.join(root, relative), "w", encoding="utf-8") as stream:
                stream.write(text)
        return root

    def runner_that_changes(self, root, relative):
        def runner(argv, env, timeout):
            with open(os.path.join(root, relative), "w", encoding="utf-8") as stream:
                stream.write("changed during the build\n")
            with zipfile.ZipFile(os.path.join(argv[argv.index("-w") + 1], "x-1.0-py3-none-any.whl"), "w") as archive:
                archive.writestr("x-1.0.dist-info/METADATA", "Name: x\nVersion: 1.0\n")
            return FakeCompleted()

        return runner

    def test_a_skill_file_that_changes_while_the_build_runs_fails_the_build(self):
        root = self.fake_repo()

        with self.assertRaises(rb.BuildFailure) as caught:
            rb.build_bundle(root, self.out_dir(), EPOCH,
                            runner=self.runner_that_changes(root, "adapters/hermes/skills/second-brain/SKILL.md"))

        self.assertIn("SKILL.md differs", str(caught.exception))

    def test_a_source_file_that_changes_between_the_two_builds_fails_the_build_and_writes_nothing(self):
        root = self.fake_repo()
        out = self.out_dir()

        with self.assertRaises(rb.BuildFailure) as caught:
            rb.build_bundle(root, out, EPOCH, runner=self.runner_that_changes(root, "README.md"))

        self.assertIn("sources changed during the build", str(caught.exception))
        self.assertFalse(os.path.exists(out))

    def test_the_second_build_uses_a_different_clean_directory_and_a_difference_is_recorded(self):
        require_toolchain()  # the runner below starts the real pip for both builds
        real_runner = rb.run_command
        seen = []

        def drifting_runner(argv, env, timeout):
            seen.append(argv[-1])
            if len(seen) == 2:
                env = dict(env, SOURCE_DATE_EPOCH=str(EPOCH + 4 * 86400))
            return real_runner(argv, env, timeout)

        out = self.out_dir()
        record = rb.build_bundle(REPO_ROOT, out, EPOCH, runner=drifting_runner)

        self.assertEqual(len(seen), 2)
        self.assertNotEqual(seen[0], seen[1])
        self.assertFalse(record["reproducible_build_checked"])
        self.assertFalse(record["reproducibility"]["wheel_sha256_identical"])
        self.assertTrue(record["reproducibility"]["sdist_sha256_identical"])
        self.assertTrue(record["reproducibility"]["pyz_sha256_identical"])
        self.assertRegex(record["reproducibility"]["difference"], r"wheel: sha256 [0-9a-f]{12} vs [0-9a-f]{12}")
        self.assertEqual(read_json(os.path.join(out, "PROVENANCE.json")), record)
        status, stdout, stderr = run_main("verify", out)
        self.assertEqual(status, 0, stdout + stderr)


if __name__ == "__main__":
    unittest.main()
