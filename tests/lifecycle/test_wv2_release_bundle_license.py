"""WV2-6: wheel recipe and verify changed together (licence member, packaged skill data, metadata rules).

Evidence: CPython 3.11.18 sandbox only. The real bundle is built once per test process (release_bundle_support).
Forged bundles keep RECORD, PROVENANCE hashes and SHA256SUMS consistent, so a failure comes from the one thing changed.
"""

import hashlib
import io
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from email.parser import Parser

from lifecycle.release_bundle_support import REPO_ROOT, copy_of_real_bundle, load_script, real_bundle, run_main, scratch_dir
from lifecycle.release_bundle_tamper import (
    Member, dist_info, find, forged_wheel_bundle, load_members, read_bytes, refresh, wheel_name, write_bytes)
from lifecycle.toolchain_support import require_toolchain

rb = load_script()

ADAPTER_SKILL = os.path.join(REPO_ROOT, "adapters", "hermes", "skills", "second-brain", "SKILL.md")
LICENSE_FILE = os.path.join(REPO_ROOT, "LICENSE")
MEMBER_DATE = (2023, 11, 14, 22, 13, 20)
REGULAR = 0o100644 << 16


def sha(data):
    return hashlib.sha256(data).hexdigest()


def extra_member(name, data=b"text\n"):
    return Member(name, data, MEMBER_DATE, REGULAR)


def edit_metadata(function):
    def mutate(members):
        member = find(members, dist_info(members, "METADATA"))
        member.data = function(member.data)

    return mutate


def add_header(line):
    return edit_metadata(lambda data: data.replace(b"\n\n", b"\n" + line.encode("utf-8") + b"\n\n", 1))


def drop_header(prefix):
    def drop(data):
        head, separator, body = data.partition(b"\n\n")
        kept = [line for line in head.split(b"\n") if not line.startswith(prefix.encode("utf-8"))]
        return b"\n".join(kept) + separator + body

    return edit_metadata(drop)


class VerifyCase(unittest.TestCase):
    def verify(self, bundle, source_root=None):
        arguments = ["verify", bundle] + (["--source-root", source_root] if source_root else [])
        return run_main(*arguments)

    def assert_fails(self, bundle, *fragments, source_root=None):
        status, stdout, stderr = self.verify(bundle, source_root)
        self.assertEqual(status, 1, stdout + stderr)
        self.assertIn("verify: FAIL", stdout)
        for fragment in fragments:
            self.assertIn(fragment, stdout)
        return stdout

    def assert_passes(self, bundle, source_root=None):
        status, stdout, stderr = self.verify(bundle, source_root)
        self.assertEqual(status, 0, stdout + stderr)
        return stdout


def real_wheel_members():
    bundle = real_bundle()
    return load_members(os.path.join(bundle, wheel_name(bundle)))


class ConstantsTest(unittest.TestCase):
    def test_the_non_claims_and_the_status_reason_are_the_contract_text(self):
        self.assertEqual(rb.NON_CLAIMS, (
            "not signed",
            "no SLSA level",
            "licensed under the MIT licence by the owner's choice; no legal opinion; contributions are welcome; no contribution policy (DCO or CLA) is defined yet",
            "provenance and dependency review is an owner-accepted evidence review with named limits; "
            "no claim that the project is clean, safe or approved",
            "no independent rebuild",
            "no support claim",
        ))
        self.assertEqual(rb.RELEASE_STATUS, "private-blocked")
        self.assertEqual(rb.RELEASE_STATUS_REASON, "signing, builder policy, independent rebuild, publication channel and "
                         "release approval are not done; no public release is authorized")
        self.assertEqual(rb.SCHEMA_VERSION, 2)

    def test_the_pinned_licence_hash_is_the_hash_of_the_licence_file(self):
        self.assertEqual(rb.LICENSE_SHA256, sha(read_bytes(LICENSE_FILE)))

    def test_the_wheel_stages_the_licence_with_pyproject_and_readme(self):
        self.assertEqual(rb.WHEEL_SOURCE_FILES, ("pyproject.toml", "README.md", "LICENSE"))

    def test_the_dist_info_and_data_member_names_are_the_observed_ones(self):
        self.assertEqual(rb.DIST_INFO_LICENSE, "licenses/LICENSE")
        self.assertEqual(rb.DIST_INFO_FILES, ("METADATA", "RECORD", "WHEEL", "entry_points.txt", "top_level.txt"))
        self.assertEqual(rb.SKILL_DATA_MEMBER, "hermes_second_brain/skill_data/SKILL.md")
        self.assertEqual(rb.SKILL_MIRROR_SOURCE, "src/hermes_second_brain/skill_data/SKILL.md")

    def test_the_python_member_pattern_is_unchanged_and_does_not_admit_the_data_file(self):
        self.assertTrue(rb.WHEEL_MEMBER.fullmatch("hermes_second_brain/skill_data/__init__.py"))
        self.assertIsNone(rb.WHEEL_MEMBER.fullmatch(rb.SKILL_DATA_MEMBER))


class StagingTest(unittest.TestCase):
    def test_the_real_staging_copies_the_licence_next_to_pyproject_and_readme(self):
        with tempfile.TemporaryDirectory() as stage:
            staged = rb.stage_sources(REPO_ROOT, stage)
            copied = read_bytes(os.path.join(staged.wheel_dir, "LICENSE"))

        self.assertEqual(copied, read_bytes(LICENSE_FILE))
        self.assertEqual(staged.digests["LICENSE"], sha(copied))
        self.assertIn("src/hermes_second_brain/skill_data/SKILL.md", staged.digests)


class RealWheelTest(unittest.TestCase):
    def setUp(self):
        self.members = real_wheel_members()
        self.names = [m.name for m in self.members]

    def test_the_members_are_the_sources_one_data_file_and_the_six_dist_info_members(self):
        sources = set()
        root = os.path.join(REPO_ROOT, "src")
        for directory, _, files in os.walk(root):
            for name in files:
                if name.endswith(".py") and "__pycache__" not in directory:
                    sources.add(os.path.relpath(os.path.join(directory, name), root).replace(os.sep, "/"))
        info = dist_info(self.members)
        expected = sources | {rb.SKILL_DATA_MEMBER} | {info + "/" + leaf for leaf in rb.DIST_INFO_FILES + ("licenses/LICENSE",)}

        self.assertEqual(sorted(self.names), sorted(expected))

    def test_the_observed_licence_member_is_licenses_licence_and_equals_the_source_bytes(self):
        member = find(self.members, dist_info(self.members, "licenses/LICENSE"))

        self.assertEqual(member.name, "hermes_second_brain-0.1.0.dist-info/licenses/LICENSE")
        self.assertEqual(member.data, read_bytes(LICENSE_FILE))

    def test_the_skill_data_member_equals_the_bundle_skill_and_the_adapter_file(self):
        member = find(self.members, rb.SKILL_DATA_MEMBER)

        self.assertEqual(member.data, read_bytes(os.path.join(real_bundle(), "SKILL.md")))
        self.assertEqual(member.data, read_bytes(ADAPTER_SKILL))

    def test_the_literal_constant_in_the_wheel_equals_the_hash_of_the_skill_data_member(self):
        source = find(self.members, "hermes_second_brain/domain/skill_install.py").data.decode("utf-8")
        literals = re.findall(r'^SKILL_SHA256 = "([0-9a-f]{64})"$', source, re.MULTILINE)

        self.assertEqual(literals, [sha(find(self.members, rb.SKILL_DATA_MEMBER).data)])

    def test_the_metadata_header_block_carries_the_pypi_fields_and_no_forbidden_one(self):
        headers = Parser().parsestr(find(self.members, dist_info(self.members, "METADATA")).data.decode("utf-8"))

        self.assertEqual(headers["Metadata-Version"], "2.4")
        self.assertEqual(headers["Name"], "hermes-second-brain")
        self.assertEqual(headers["License-Expression"], "MIT")
        self.assertEqual(headers.get_all("License-File"), ["LICENSE"])
        self.assertEqual(headers["Requires-Python"], ">=3.12")
        self.assertEqual(headers["Description-Content-Type"], "text/markdown")
        self.assertEqual(headers.get_all("Classifier"), list(rb.ALLOWED_CLASSIFIERS))
        self.assertEqual(sorted(headers.get_all("Project-URL")),
                         ["Homepage, " + rb.OWNER_REPOSITORY_URL, "Source, " + rb.OWNER_REPOSITORY_URL])
        for absent in ("Author-email", "Maintainer-email", "Requires-Dist", "License", "Home-page"):
            with self.subTest(field=absent):
                self.assertIsNone(headers[absent])
        self.assertEqual(rb.metadata_problems(headers, "METADATA", "0.1.0"), [])
        self.assertFalse([name for name, value in headers.items() if "@" in value])

    def test_the_provenance_record_carries_the_new_non_claims_and_the_status_reason(self):
        import json
        with open(os.path.join(real_bundle(), "PROVENANCE.json"), encoding="utf-8") as stream:
            record = json.load(stream)

        self.assertEqual(record["non_claims"], list(rb.NON_CLAIMS))
        self.assertEqual(record["release_status_reason"], rb.RELEASE_STATUS_REASON)
        self.assertEqual(record["release_status"], "private-blocked")
        self.assertEqual(record["schema_version"], 2)


class GoodBundleTest(VerifyCase):
    def test_the_real_bundle_passes_without_and_with_a_source_root(self):
        self.assert_passes(real_bundle())
        self.assert_passes(real_bundle(), source_root=REPO_ROOT)


class LicenceMemberTest(VerifyCase):
    def test_an_extra_dist_info_member_is_rejected_whatever_its_name(self):
        require_toolchain()
        for leaf in ("licenses/NOTICE", "LICENSE", "licenses/LICENSE.txt", "AUTHORS", "licenses/sub/LICENSE", "COPYING"):
            with self.subTest(leaf=leaf):
                def mutate(members, leaf=leaf):
                    members.append(extra_member(dist_info(members, leaf)))

                self.assert_fails(forged_wheel_bundle(mutate), "unexpected dist-info member", leaf)

    def test_a_missing_licence_member_is_rejected(self):
        def mutate(members):
            members.remove(find(members, dist_info(members, "licenses/LICENSE")))

        self.assert_fails(forged_wheel_bundle(mutate), "missing dist-info member", "licenses/LICENSE")

    def test_a_licence_member_with_other_bytes_is_rejected_without_a_source_root(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for label, data in (("changed year", read_bytes(LICENSE_FILE).replace(b"2026", b"2027")),
                            ("crlf", read_bytes(LICENSE_FILE).replace(b"\n", b"\r\n")),
                            ("empty", b""), ("other text", b"Apache License\n")):
            with self.subTest(label=label):
                def mutate(members, data=data):
                    find(members, dist_info(members, "licenses/LICENSE")).data = data

                self.assert_fails(forged_wheel_bundle(mutate), "licenses/LICENSE", "pinned")

    def test_a_licence_member_that_differs_from_the_licence_of_the_source_root_is_rejected(self):
        root = copy_source_root()
        write_bytes(os.path.join(root, "LICENSE"), read_bytes(LICENSE_FILE) + b"\n")

        self.assert_fails(copy_of_real_bundle(), "differs from LICENSE of the source root", source_root=root)

    def test_a_metadata_without_the_licence_file_header_is_rejected(self):
        self.assert_fails(forged_wheel_bundle(drop_header("License-File:")), "License-File")

    def test_a_metadata_with_another_licence_expression_is_rejected(self):
        mutate = edit_metadata(lambda data: data.replace(b"License-Expression: MIT", b"License-Expression: Apache-2.0"))

        self.assert_fails(forged_wheel_bundle(mutate), "License-Expression")


class SkillDataTest(VerifyCase):
    def test_a_second_data_file_is_rejected(self):
        require_toolchain()
        for name in ("hermes_second_brain/skill_data/OTHER.md", "hermes_second_brain/data.txt",
                     "hermes_second_brain/adapters/SKILL.md", "hermes_second_brain/skill_data/SKILL.md.bak",
                     "hermes_second_brain/skill_data/sub/SKILL.md", "SKILL.md"):
            with self.subTest(member=name):
                def mutate(members, name=name):
                    members.append(extra_member(name))

                self.assert_fails(forged_wheel_bundle(mutate), name)

    def test_tests_and_adapter_directories_stay_forbidden(self):
        def mutate(members):
            members.append(extra_member("tests/test_x.py"))
            members.append(extra_member("adapters/hermes/skills/second-brain/SKILL.md"))

        self.assert_fails(forged_wheel_bundle(mutate), "tests/test_x.py", "adapters/hermes/skills/second-brain/SKILL.md")

    def test_a_skill_data_member_that_differs_from_the_bundle_skill_is_rejected(self):
        def mutate(members):
            find(members, rb.SKILL_DATA_MEMBER).data += b"extra\n"

        self.assert_fails(forged_wheel_bundle(mutate), "skill_data", "SKILL.md of the bundle")

    def test_a_missing_skill_data_member_is_rejected_also_without_a_source_root(self):
        def mutate(members):
            members.remove(find(members, rb.SKILL_DATA_MEMBER))

        self.assert_fails(forged_wheel_bundle(mutate), "missing", rb.SKILL_DATA_MEMBER)

    def test_a_wrong_hash_constant_is_rejected(self):
        def mutate(members):
            member = find(members, "hermes_second_brain/domain/skill_install.py")
            member.data = re.sub(rb'SKILL_SHA256 = "[0-9a-f]{64}"', b'SKILL_SHA256 = "' + b"0" * 64 + b'"', member.data)

        self.assert_fails(forged_wheel_bundle(mutate), "SKILL_SHA256")

    def test_a_constant_that_cannot_be_read_or_is_repeated_is_rejected(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for label, change in (("renamed", lambda data: data.replace(b"SKILL_SHA256 = ", b"SKILL_HASH = ", 1)),
                              ("repeated", lambda data: data + b'SKILL_SHA256 = "' + b"1" * 64 + b'"\n')):
            with self.subTest(label=label):
                def mutate(members, change=change):
                    member = find(members, "hermes_second_brain/domain/skill_install.py")
                    member.data = change(member.data)

                self.assert_fails(forged_wheel_bundle(mutate), "SKILL_SHA256")

    def test_a_new_skill_text_with_the_old_constant_is_rejected_even_when_the_bundle_skill_follows(self):
        bundle = forged_wheel_bundle(lambda members: setattr(find(members, rb.SKILL_DATA_MEMBER), "data", b"new skill\n"))
        write_bytes(os.path.join(bundle, "SKILL.md"), b"new skill\n")
        refresh(bundle)

        self.assert_fails(bundle, "SKILL_SHA256")


    def test_with_a_source_root_the_data_file_is_part_of_the_expected_member_set(self):
        def mutate(members):
            members.remove(find(members, rb.SKILL_DATA_MEMBER))

        stdout = self.assert_fails(forged_wheel_bundle(mutate), rb.SKILL_DATA_MEMBER, source_root=REPO_ROOT)

        self.assertIn("is missing from the wheel", stdout)


class MetadataThroughVerifyTest(VerifyCase):
    def test_each_forbidden_metadata_change_fails_verify(self):
        require_toolchain()
        cases = (
            ("e-mail field", add_header("Author-email: Name <name@example.test>"), "Author-email"),
            ("e-mail in author", edit_metadata(lambda d: d.replace(b"Author: ", b"Author: x@y.test ", 1)), "@"),
            ("maintainer e-mail", add_header("Maintainer-email: m@example.test"), "Maintainer-email"),
            ("OS classifier", add_header("Classifier: Operating System :: OS Independent"), "Operating System"),
            ("licence classifier", add_header("Classifier: License :: OSI Approved :: MIT License"), "License"),
            ("python 3.12 classifier", add_header("Classifier: Programming Language :: Python :: 3.12"), "Python :: 3.12"),
            ("status above alpha", add_header("Classifier: Development Status :: 5 - Production/Stable"), "above Alpha"),
            ("other project url", add_header("Project-URL: Issues, https://example.test/issues"), "Project-URL"),
            ("requires-dist", add_header("Requires-Dist: requests"), "Requires-Dist"),
            ("wrong content type", edit_metadata(lambda d: d.replace(b"Description-Content-Type: text/markdown", b"Description-Content-Type: text/x-rst")), "Description-Content-Type"),
            ("name", edit_metadata(lambda d: d.replace(b"Name: hermes-second-brain", b"Name: other", 1)), "Name"),
            ("summary dropped", drop_header("Summary:"), "Summary"),
        )
        for label, mutate, fragment in cases:
            with self.subTest(case=label):
                self.assert_fails(forged_wheel_bundle(mutate), "METADATA", fragment)

    def test_an_empty_description_body_fails_verify(self):
        mutate = edit_metadata(lambda data: data.partition(b"\n\n")[0] + b"\n\n")

        self.assert_fails(forged_wheel_bundle(mutate), "long description")

    def test_the_source_pyproject_and_the_allowed_set_agree(self):
        import tomllib
        with open(os.path.join(REPO_ROOT, "pyproject.toml"), "rb") as stream:
            self.assertEqual(list(rb.ALLOWED_CLASSIFIERS), tomllib.load(stream)["project"]["classifiers"])


def copy_source_root():
    """A scratch copy of the files verify reads from a source root (so a test can change one of them)."""
    root = os.path.join(scratch_dir(), "source-root")
    for relative in ("pyproject.toml", "README.md", "LICENSE"):
        os.makedirs(root, exist_ok=True)
        shutil.copyfile(os.path.join(REPO_ROOT, relative), os.path.join(root, relative))
    for relative in ("src", "installer/sb_installer", "adapters/hermes/skills"):
        shutil.copytree(os.path.join(REPO_ROOT, relative), os.path.join(root, relative),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
    return root


def fake_repo(mirror=b"skill\n", adapter=b"skill\n", licence=None):
    root = os.path.join(scratch_dir(), "fake-repo")
    files = {
        "pyproject.toml": b"[project]\nrequires-python = '>=3.12'\n",
        "README.md": b"readme\n",
        "LICENSE": read_bytes(LICENSE_FILE) if licence is None else licence,
        "src/pkg/__init__.py": b"A = 1\n",
        "installer/sb_installer/__init__.py": b"",
        "installer/sb_installer/cli.py": b"def main(argv):\n    return 0\n",
        "adapters/hermes/skills/second-brain/SKILL.md": adapter,
    }
    if mirror is not None:
        files["src/hermes_second_brain/skill_data/SKILL.md"] = mirror
    for relative, data in files.items():
        path = os.path.join(root, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_bytes(path, data)
    return root


class BuildGuardTest(unittest.TestCase):
    def never_run(self, *arguments):
        raise AssertionError("the build must refuse before it runs pip")

    def test_the_mirror_must_equal_the_adapter_skill(self):
        for label, repo in (("different", fake_repo(mirror=b"other\n")), ("missing", fake_repo(mirror=None))):
            with self.subTest(label=label):
                with self.assertRaises(rb.BuildFailure) as raised:
                    rb.check_skill_mirror(repo)
                self.assertIn("skill_data/SKILL.md", str(raised.exception))
                self.assertIn(rb.SKILL_SOURCE, str(raised.exception))

    def test_an_equal_mirror_is_accepted(self):
        rb.check_skill_mirror(fake_repo())

    def test_build_bundle_refuses_a_different_mirror_before_any_build(self):
        repo = fake_repo(mirror=b"other\n")

        with self.assertRaises(rb.BuildFailure):
            rb.build_bundle(repo, os.path.join(scratch_dir(), "out"), 1700000000, runner=self.never_run)

    def test_build_bundle_refuses_a_licence_that_is_not_the_pinned_text(self):
        repo = fake_repo(licence=b"Other licence\n")

        with self.assertRaises(rb.BuildFailure) as raised:
            rb.build_bundle(repo, os.path.join(scratch_dir(), "out"), 1700000000, runner=self.never_run)
        self.assertIn("LICENSE", str(raised.exception))

    def test_build_bundle_refuses_a_missing_licence(self):
        repo = fake_repo()
        os.unlink(os.path.join(repo, "LICENSE"))

        with self.assertRaises(rb.BuildFailure):
            rb.build_bundle(repo, os.path.join(scratch_dir(), "out"), 1700000000, runner=self.never_run)

    def fake_pip(self, extra_members):
        def runner(argv, env, timeout):
            target = os.path.join(argv[argv.index("-w") + 1], "x-1.0-py3-none-any.whl")
            with zipfile.ZipFile(target, "w") as archive:
                archive.writestr("x-1.0.dist-info/METADATA", "Name: x\nVersion: 1.0\n")
                for name, data in extra_members.items():
                    archive.writestr("x-1.0.dist-info/" + name, data)
            return type("Completed", (), {"returncode": 0, "stdout": "", "stderr": ""})()

        return runner

    def test_build_bundle_refuses_a_built_wheel_without_the_licence_member_and_writes_nothing(self):
        out = os.path.join(scratch_dir(), "out")

        with self.assertRaises(rb.BuildFailure) as raised:
            rb.build_bundle(fake_repo(), out, 1700000000, runner=self.fake_pip({}))

        self.assertIn("licenses/LICENSE", str(raised.exception))
        self.assertFalse(os.path.exists(out))

    def test_build_bundle_refuses_a_built_wheel_whose_licence_member_has_other_bytes(self):
        with self.assertRaises(rb.BuildFailure) as raised:
            rb.build_bundle(fake_repo(), os.path.join(scratch_dir(), "out"), 1700000000,
                            runner=self.fake_pip({"licenses/LICENSE": b"other\n"}))

        self.assertIn("differs from the staged LICENSE", str(raised.exception))

    def test_build_bundle_accepts_a_built_wheel_with_the_licence_member_equal_to_the_staged_file(self):
        out = os.path.join(scratch_dir(), "out")

        record = rb.build_bundle(fake_repo(), out, 1700000000, runner=self.fake_pip({"licenses/LICENSE": read_bytes(LICENSE_FILE)}))

        self.assertEqual(record["release_status"], "private-blocked")
        self.assertEqual(len(os.listdir(out)), 6)

    def test_a_built_wheel_without_the_licence_member_or_with_other_bytes_is_refused(self):
        def wheel(extra):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr("hermes_second_brain-0.1.0.dist-info/METADATA", "x")
                for name, data in extra.items():
                    archive.writestr("hermes_second_brain-0.1.0.dist-info/" + name, data)
            return buffer.getvalue()

        licence = read_bytes(LICENSE_FILE)
        rb.check_wheel_licence_member(wheel({"licenses/LICENSE": licence}), licence)
        for label, data in (("missing", wheel({})), ("other bytes", wheel({"licenses/LICENSE": b"x"})),
                            ("wrong place", wheel({"LICENSE": licence}))):
            with self.subTest(label=label):
                with self.assertRaises(rb.BuildFailure):
                    rb.check_wheel_licence_member(data, licence)


if __name__ == "__main__":
    unittest.main()
