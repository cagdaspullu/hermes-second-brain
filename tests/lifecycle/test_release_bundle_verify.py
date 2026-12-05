"""`release_bundle.py verify`: the real bundle passes; every forged or damaged bundle exits 1 and names the artifact.

Evidence: CPython 3.11.18 sandbox only. Forged bundles are made from a copy of the real sandbox build.
"""

import copy
import json
import os
import unittest
import zipfile

from lifecycle.release_bundle_support import REPO_ROOT, copy_of_real_bundle, load_script, real_bundle, run_main, scratch_dir
from lifecycle.toolchain_support import require_toolchain
from lifecycle.release_bundle_tamper import (
    Member, dist_info, find, forged_provenance_bundle, forged_pyz_bundle, forged_wheel_bundle, read_bytes, refresh,
    rewrite_sums, snapshot, wheel_name, write_bytes)

rb = load_script()


class VerifyCase(unittest.TestCase):
    def assert_fails(self, bundle, *fragments, source_root=None):
        arguments = ["verify", bundle] + (["--source-root", source_root] if source_root else [])
        status, stdout, stderr = run_main(*arguments)
        self.assertEqual(status, 1, stdout + stderr)
        self.assertIn("verify: FAIL", stdout)
        for fragment in fragments:
            self.assertIn(fragment, stdout)
        return stdout

    def assert_passes(self, bundle, source_root=None):
        arguments = ["verify", bundle] + (["--source-root", source_root] if source_root else [])
        status, stdout, stderr = run_main(*arguments)
        self.assertEqual(status, 0, stdout + stderr)
        self.assertIn("verify: PASS", stdout)
        return stdout


class GoodBundleTest(VerifyCase):
    def test_the_real_bundle_passes(self):
        out = self.assert_passes(real_bundle())

        self.assertIn("not signed", out)
        self.assertIn("self-consistency", out)
        self.assertIn("source cross-check: not performed (no --source-root)", out)

    def test_the_real_bundle_passes_the_source_cross_check_against_this_checkout(self):
        out = self.assert_passes(real_bundle(), source_root=REPO_ROOT)

        self.assertIn("source cross-check: performed against the given --source-root", out)
        self.assertNotIn("not performed", out)

    def test_verify_changes_nothing_in_the_bundle(self):
        bundle = copy_of_real_bundle()
        before = snapshot(bundle)

        self.assert_passes(bundle)

        self.assertEqual(snapshot(bundle), before)
        self.assertEqual(sorted(os.listdir(bundle)), sorted(before))


class RefusalTest(VerifyCase):
    def test_missing_directory_and_plain_file_are_refused_with_status_2(self):
        for target in (os.path.join(scratch_dir(), "nope"), os.path.join(real_bundle(), "SKILL.md")):
            with self.subTest(target=os.path.basename(target)):
                status, stdout, stderr = run_main("verify", target)
                self.assertEqual(status, 2)
                self.assertIn("refused", stderr)
                self.assertEqual(stdout, "")

    def test_source_root_that_is_not_a_directory_is_refused(self):
        status, _, stderr = run_main("verify", real_bundle(), "--source-root", os.path.join(scratch_dir(), "nope"))

        self.assertEqual(status, 2)
        self.assertIn("--source-root", stderr)


class BundleLayoutTest(VerifyCase):
    def test_flipping_one_byte_of_the_wheel_fails_and_names_the_wheel(self):
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, wheel_name(bundle))
        data = bytearray(read_bytes(path))
        data[len(data) // 2] ^= 0x01
        write_bytes(path, bytes(data))

        self.assert_fails(bundle, wheel_name(bundle), "SHA256SUMS")

    def test_editing_a_digest_in_sha256sums_names_the_file(self):
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, "SHA256SUMS")
        text = read_bytes(path).decode("utf-8")
        write_bytes(path, ("0" + text[1:] if text[0] != "0" else "1" + text[1:]).encode("utf-8"))

        self.assert_fails(bundle, "FAIL ", "does not match")

    def test_an_extra_file_is_named(self):
        bundle = copy_of_real_bundle()
        write_bytes(os.path.join(bundle, "notes.txt"), b"extra")

        self.assert_fails(bundle, "notes.txt", "unexpected")

    def test_an_extra_directory_is_named(self):
        bundle = copy_of_real_bundle()
        os.mkdir(os.path.join(bundle, "sub"))

        self.assert_fails(bundle, "sub", "unexpected")

    def test_a_second_wheel_is_rejected(self):
        bundle = copy_of_real_bundle()
        write_bytes(os.path.join(bundle, "hermes_second_brain-9.9.9-py3-none-any.whl"), b"x")

        self.assert_fails(bundle, "hermes_second_brain-9.9.9-py3-none-any.whl")

    def test_a_removed_skill_file_is_named_missing(self):
        bundle = copy_of_real_bundle()
        os.unlink(os.path.join(bundle, "SKILL.md"))

        self.assert_fails(bundle, "FAIL SKILL.md: missing")

    def test_a_removed_wheel_is_reported(self):
        bundle = copy_of_real_bundle()
        os.unlink(os.path.join(bundle, wheel_name(bundle)))

        self.assert_fails(bundle, "wheel", "missing")

    def test_a_removed_sha256sums_is_named_missing(self):
        bundle = copy_of_real_bundle()
        os.unlink(os.path.join(bundle, "SHA256SUMS"))

        self.assert_fails(bundle, "FAIL SHA256SUMS: missing")

    def test_a_symlink_in_place_of_a_file_is_rejected(self):
        bundle = copy_of_real_bundle()
        os.unlink(os.path.join(bundle, "SKILL.md"))
        os.symlink(os.path.join(real_bundle(), "SKILL.md"), os.path.join(bundle, "SKILL.md"))

        self.assert_fails(bundle, "SKILL.md", "not a regular file")

    def test_a_changed_skill_file_with_matching_sums_fails_verify_also_without_a_source_root(self):
        # WV2-6: the wheel's skill_data member must equal the bundle's SKILL.md, so a changed SKILL.md fails on its own.
        bundle = copy_of_real_bundle()
        write_bytes(os.path.join(bundle, "SKILL.md"), b"forged skill\n")
        refresh(bundle)

        self.assert_fails(bundle, "skill_data/SKILL.md", "differs from SKILL.md of the bundle")
        self.assert_fails(bundle, "SKILL.md", "differs", source_root=REPO_ROOT)


class ChecksumFileShapeTest(VerifyCase):
    def forged(self, transform):
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, "SHA256SUMS")
        write_bytes(path, transform(read_bytes(path).decode("utf-8")).encode("utf-8"))
        return bundle

    def test_crlf_missing_final_newline_dot_slash_and_star_markers_are_rejected(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        shapes = {
            "crlf": lambda t: t.replace("\n", "\r\n"),
            "no final newline": lambda t: t[:-1],
            "dot slash": lambda t: t.replace("  SKILL.md", "  ./SKILL.md"),
            "star marker": lambda t: t.replace("  SKILL.md", " *SKILL.md"),
            "single space": lambda t: t.replace("  SKILL.md", " SKILL.md"),
            "upper hex": lambda t: t.upper().replace("SKILL.MD", "SKILL.md"),
            "reversed order": lambda t: "".join(reversed(t.splitlines(keepends=True))),
            "duplicate line": lambda t: t + t.splitlines(keepends=True)[0],
        }
        for label, transform in shapes.items():
            with self.subTest(shape=label):
                self.assert_fails(self.forged(transform), "FAIL SHA256SUMS:")

    def test_a_missing_line_names_the_uncovered_file(self):
        bundle = self.forged(lambda t: "".join(l for l in t.splitlines(keepends=True) if "SKILL.md" not in l))

        self.assert_fails(bundle, "FAIL SKILL.md: not covered by SHA256SUMS")

    def test_a_line_for_an_unknown_name_is_rejected(self):
        bundle = self.forged(lambda t: t + "0" * 64 + "  zzz.txt\n")

        self.assert_fails(bundle, "FAIL zzz.txt: listed in SHA256SUMS")


class WheelTamperTest(VerifyCase):
    def test_a_requires_dist_line_is_rejected(self):
        def mutate(members):
            metadata = find(members, dist_info(members, "METADATA"))
            metadata.data = metadata.data.replace(b"\n\n", b"\nRequires-Dist: requests\n\n", 1)

        bundle = forged_wheel_bundle(mutate)

        self.assert_fails(bundle, "Requires-Dist")

    def test_wrong_requires_python_is_rejected(self):
        def mutate(members):
            metadata = find(members, dist_info(members, "METADATA"))
            metadata.data = metadata.data.replace(b"Requires-Python: >=3.12", b"Requires-Python: >=3.9")

        self.assert_fails(forged_wheel_bundle(mutate), "Requires-Python")

    def test_wrong_wheel_tag_is_rejected(self):
        def mutate(members):
            wheel = find(members, dist_info(members, "WHEEL"))
            wheel.data = wheel.data.replace(b"py3-none-any", b"cp312-cp312-linux_x86_64")

        self.assert_fails(forged_wheel_bundle(mutate), "Tag")

    def test_missing_console_script_is_rejected(self):
        def mutate(members):
            find(members, dist_info(members, "entry_points.txt")).data = b"[console_scripts]\nother = x:y\n"

        self.assert_fails(forged_wheel_bundle(mutate), "console script")

    def test_extra_console_script_is_rejected(self):
        def mutate(members):
            entry = find(members, dist_info(members, "entry_points.txt"))
            entry.data = entry.data + b"extra = x:y\n"

        self.assert_fails(forged_wheel_bundle(mutate), "console script")

    def test_forbidden_members_are_rejected_by_name(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        forbidden = ["tests/test_x.py", "installer/sb_installer/cli.py", "adapters/hermes/skills/second-brain/SKILL.md",
                     "hermes_second_brain/__pycache__/x.cpython-311.pyc", "hermes_second_brain/stale.pyc",
                     "hermes_second_brain/.env", "hermes_second_brain/key.pem", "hermes_second_brain/id_rsa",
                     "hermes_second_brain/tests/test_y.py"]
        for name in forbidden:
            with self.subTest(member=name):
                def mutate(members, name=name):
                    members.append(Member(name, b"x = 1\n", members[0].date_time, 0o100644 << 16))

                self.assert_fails(forged_wheel_bundle(mutate), name)

    def test_a_member_outside_the_package_pattern_is_rejected(self):
        def mutate(members):
            members.append(Member("stray.py", b"x = 1\n", members[0].date_time, 0o100644 << 16))

        self.assert_fails(forged_wheel_bundle(mutate), "stray.py", "not a package source")

    def test_an_extra_dist_info_file_next_to_the_one_licence_member_is_rejected(self):
        # Exactly one licence member is allowed: licenses/LICENSE (WV2-6). A second one at another place is not.
        def mutate(members):
            members.append(Member(dist_info(members, "LICENSE"), b"text", members[0].date_time, 0o100644 << 16))

        self.assert_fails(forged_wheel_bundle(mutate), "LICENSE")

    def test_a_missing_dist_info_file_is_rejected(self):
        def mutate(members):
            members.remove(find(members, dist_info(members, "top_level.txt")))

        self.assert_fails(forged_wheel_bundle(mutate), "top_level.txt")

    def test_record_hash_mismatch_is_rejected(self):
        def mutate(members):
            target = [m for m in members if m.name.endswith("__init__.py")][0]
            target.data = target.data + b"# changed\n"

        self.assert_fails(forged_wheel_bundle(mutate, fix=False), "RECORD", "__init__.py")

    def test_record_listing_a_member_that_is_absent_is_rejected(self):
        def mutate(members):
            record = find(members, dist_info(members, "RECORD"))
            record.data = record.data + b"hermes_second_brain/ghost.py,sha256=AAAA,1\n"

        self.assert_fails(forged_wheel_bundle(mutate, fix=False), "RECORD", "ghost.py")

    def test_executable_or_world_writable_members_are_rejected(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for mode in (0o100755, 0o100666, 0o100600):
            with self.subTest(mode=oct(mode)):
                def mutate(members, mode=mode):
                    members[0].external_attr = mode << 16

                self.assert_fails(forged_wheel_bundle(mutate), "mode")

    def test_a_member_date_that_is_not_the_epoch_is_rejected(self):
        def mutate(members):
            members[0].date_time = (2001, 1, 2, 3, 4, 6)

        self.assert_fails(forged_wheel_bundle(mutate), "date")

    def test_a_wheel_member_with_an_unexpected_compression_method_is_rejected(self):
        def mutate(members):
            members[0].compress_type = zipfile.ZIP_BZIP2

        self.assert_fails(forged_wheel_bundle(mutate), "compression")

    def test_a_non_zip_wheel_is_rejected(self):
        bundle = copy_of_real_bundle()
        write_bytes(os.path.join(bundle, wheel_name(bundle)), b"not a zip")
        refresh(bundle)

        self.assert_fails(bundle, wheel_name(bundle), "not a readable zip")

    def test_a_namespace_leak_is_caught_by_the_source_cross_check(self):
        def mutate(members):
            members.append(Member("hermes_second_brain/leak/helper.py", b"x = 1\n", members[0].date_time, 0o100644 << 16))

        bundle = forged_wheel_bundle(mutate)

        self.assert_passes(bundle)
        self.assert_fails(bundle, "hermes_second_brain/leak/helper.py", "does not exist under src", source_root=REPO_ROOT)

    def test_a_source_file_missing_from_the_wheel_is_caught_by_the_source_cross_check(self):
        def mutate(members):
            members.remove([m for m in members if m.name == "hermes_second_brain/cli.py"][0])

        self.assert_fails(forged_wheel_bundle(mutate), "hermes_second_brain/cli.py", source_root=REPO_ROOT)


class PyzTamperTest(VerifyCase):
    def test_extra_or_forbidden_members_are_rejected(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for name in ("tests/test_x.py", "sb_installer/__pycache__/cli.cpython-311.pyc", "sb_installer/data.txt",
                     "sb_installer/.env", "other/x.py"):
            with self.subTest(member=name):
                def mutate(members, name=name):
                    members.append(Member(name, b"x = 1\n", members[0].date_time, 0o100644 << 16, 0))

                self.assert_fails(forged_pyz_bundle(mutate), rb.PYZ_NAME, name)

    def test_a_missing_core_module_is_rejected(self):
        def mutate(members):
            members.remove([m for m in members if m.name == "sb_installer/cli.py"][0])

        self.assert_fails(forged_pyz_bundle(mutate), "sb_installer/cli.py", "missing")

    def test_a_changed_main_is_rejected(self):
        def mutate(members):
            members[0].data = b"import sb_installer\n"

        self.assert_fails(forged_pyz_bundle(mutate), "__main__.py")

    def test_unsorted_members_are_rejected(self):
        def mutate(members):
            members.reverse()

        self.assert_fails(forged_pyz_bundle(mutate), "not sorted")

    def test_wrong_member_date_or_compression_is_rejected(self):
        def change_date(members):
            members[1].date_time = (2001, 1, 2, 3, 4, 6)

        def compress(members):
            members[1].compress_type = 8

        self.assert_fails(forged_pyz_bundle(change_date), "date")
        self.assert_fails(forged_pyz_bundle(compress), "not stored")

    def test_a_missing_shebang_or_a_non_zip_is_rejected(self):
        bundle = copy_of_real_bundle()
        write_bytes(os.path.join(bundle, rb.PYZ_NAME), b"nothing")
        refresh(bundle)

        self.assert_fails(bundle, rb.PYZ_NAME, "shebang")

    def test_a_changed_module_is_caught_by_the_source_cross_check(self):
        def mutate(members):
            target = [m for m in members if m.name == "sb_installer/cli.py"][0]
            target.data = target.data + b"# forged\n"

        bundle = forged_pyz_bundle(mutate)

        self.assert_passes(bundle)
        self.assert_fails(bundle, "sb_installer/cli.py", "differs from the source", source_root=REPO_ROOT)

    def test_a_module_missing_from_the_zipapp_is_caught_by_the_source_cross_check(self):
        def mutate(members):
            members.remove([m for m in members if m.name == "sb_installer/usecases/status.py"][0])

        self.assert_fails(forged_pyz_bundle(mutate), "sb_installer/usecases/status.py", source_root=REPO_ROOT)


class ProvenanceTamperTest(VerifyCase):
    def forged(self, change):
        return forged_provenance_bundle(change)

    def test_a_forged_release_status_is_rejected_even_when_the_sums_are_refreshed(self):
        bundle = self.forged(lambda record: record.update(release_status="public"))

        self.assert_fails(bundle, "FAIL PROVENANCE.json:", "release_status")

    def test_a_forged_release_status_reason_is_rejected(self):
        self.assert_fails(self.forged(lambda record: record.update(release_status_reason="reviewed")), "release_status_reason")

    def test_a_forged_release_status_without_refreshing_the_sums_is_rejected_too(self):
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, "PROVENANCE.json")
        write_bytes(path, read_bytes(path).replace(b"private-blocked", b"public-released-"))

        self.assert_fails(bundle, "PROVENANCE.json")

    def test_an_artifact_hash_that_differs_from_the_file_is_rejected(self):
        def change(record):
            record["artifacts"][0]["sha256"] = "0" * 64

        self.assert_fails(self.forged(change), "FAIL PROVENANCE.json:", "sha256", "wheel")

    def test_reproducible_claim_contradicting_its_own_fields_is_rejected(self):
        def change(record):
            record["reproducibility"]["wheel_sha256_identical"] = False
            record["reproducible_build_checked"] = True

        self.assert_fails(self.forged(change), "reproducible_build_checked")

    def test_a_not_reproducible_record_without_an_observed_difference_is_rejected(self):
        def change(record):
            record["reproducible_build_checked"] = False
            record["reproducibility"]["wheel_sha256_identical"] = False
            record["reproducibility"]["difference"] = None

        self.assert_fails(self.forged(change), "difference")

    def test_a_reproducible_claim_from_a_single_build_is_rejected(self):
        def change(record):
            record["reproducibility"]["builds_compared"] = 1

        self.assert_fails(self.forged(change), "builds_compared")

    def test_unknown_missing_and_mistyped_keys_are_rejected(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        changes = {
            "unknown top key": lambda r: r.update(hostname="x"),
            "missing key": lambda r: r.pop("source"),
            "string schema": lambda r: r.update(schema_version="1"),
            "bool as int": lambda r: r["source"].update(file_count=True),
            "unknown build key": lambda r: r["build"].update(user="x"),
            "bad epoch": lambda r: r["build"].update(source_date_epoch=5),
            "bad umask": lambda r: r["build"].update(umask="077"),
            "vcs revision set": lambda r: r["source"].update(vcs_revision="abc"),
            "absolute path value": lambda r: r["build"]["toolchain"].update(python="/usr/bin/python3"),
            "non-claims dropped": lambda r: r.update(non_claims=[]),
            "bad tree digest": lambda r: r["source"].update(tree_sha256="xyz"),
            "artifact role renamed": lambda r: r["artifacts"][0].update(role="other"),
            "artifact missing": lambda r: r["artifacts"].pop(),
        }
        for label, change in changes.items():
            with self.subTest(change=label):
                self.assert_fails(self.forged(change), "FAIL PROVENANCE.json:")

    def test_invalid_json_is_rejected(self):
        bundle = copy_of_real_bundle()
        write_bytes(os.path.join(bundle, "PROVENANCE.json"), b"{not json")
        rewrite_sums(bundle)

        self.assert_fails(bundle, "FAIL PROVENANCE.json:", "not valid JSON")

    def test_a_source_tree_digest_that_differs_from_the_checkout_is_caught_with_source_root(self):
        bundle = self.forged(lambda r: r["source"].update(tree_sha256="0" * 64))

        self.assert_passes(bundle)
        self.assert_fails(bundle, "tree_sha256", source_root=REPO_ROOT)

    def test_package_name_that_differs_from_the_wheel_is_rejected(self):
        self.assert_fails(self.forged(lambda r: r["package"].update(name="other")), "package")


class HostileProvenanceTest(VerifyCase):
    """PROVENANCE.json is untrusted input: wrong-typed values must be findings that name it, never a traceback."""

    def forged_raw(self, change):
        """Edit PROVENANCE.json as plain data (no artifact refresh) and re-sum, so only the edit differs."""
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, "PROVENANCE.json")
        record = json.loads(read_bytes(path).decode("utf-8"))
        change(record)
        write_bytes(path, rb.provenance_bytes(record))
        rewrite_sums(bundle)
        return bundle

    def assert_named_failure(self, bundle):
        status, stdout, stderr = run_main("verify", bundle)
        self.assertEqual(status, 1, stdout + stderr)
        self.assertIn("FAIL PROVENANCE.json:", stdout)
        self.assertNotIn("Traceback", stdout + stderr)
        self.assertNotIn("could not be checked", stdout, "the specific type check must fire, not only the safety net")

    def test_a_list_as_artifact_role_is_a_finding(self):
        self.assert_named_failure(self.forged_raw(lambda r: r["artifacts"][0].update(role=["x"])))

    def test_null_as_artifact_role_is_a_finding(self):
        self.assert_named_failure(self.forged_raw(lambda r: r["artifacts"][0].update(role=None)))

    def test_a_list_as_artifact_name_is_a_finding(self):
        self.assert_named_failure(self.forged_raw(lambda r: r["artifacts"][1].update(name=["x"])))

    def test_unhashable_non_claims_items_are_a_finding(self):
        self.assert_named_failure(self.forged_raw(lambda r: r.update(non_claims=[["a"]])))

    def test_an_epoch_beyond_what_a_zip_date_can_hold_is_a_finding(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for epoch in (10 ** 30, rb.MAX_EPOCH + 1):
            with self.subTest(epoch=epoch):
                self.assert_named_failure(self.forged_raw(lambda r: r["build"].update(source_date_epoch=epoch)))

    def test_a_record_that_is_the_json_literal_null_fails_instead_of_passing(self):
        bundle = copy_of_real_bundle()
        write_bytes(os.path.join(bundle, "PROVENANCE.json"), b"null")
        rewrite_sums(bundle)

        status, stdout, stderr = run_main("verify", bundle)

        self.assertEqual(status, 1, stdout + stderr)
        self.assertIn("FAIL PROVENANCE.json: the record must be an object", stdout)
        self.assertNotIn("PASS", stdout)
        self.assertNotIn("Traceback", stdout + stderr)

    def test_a_whole_record_replaced_by_a_hostile_value_always_fails_and_names_the_record(self):
        hostile = ([], {}, None, 0, "", True, -1, 10 ** 30, [["a"]], [{}], {"a": 1}, "x")
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, "PROVENANCE.json")
        for value in hostile:
            write_bytes(path, rb.provenance_bytes(value))
            rewrite_sums(bundle)
            with self.subTest(value=repr(value)[:20]):
                findings = rb.verify_bundle(bundle)
                self.assertTrue(any(artifact == "PROVENANCE.json" for artifact, _ in findings), findings)

    def test_an_unexpected_error_inside_the_provenance_check_is_a_finding_that_names_the_record(self):
        def explode(*arguments):
            raise TypeError("boom")

        original = rb.check_provenance
        rb.check_provenance = explode
        try:
            findings = rb.verify_bundle(real_bundle())
        finally:
            rb.check_provenance = original

        self.assertIn(("PROVENANCE.json", "could not be checked (TypeError)"), findings)

    def test_every_value_of_the_record_replaced_by_a_hostile_one_never_crashes_verify(self):
        hostile = ([], {}, None, 0, "", True, -1, 10 ** 30, [["a"]], [{}], {"a": 1}, "x")
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, "PROVENANCE.json")
        original = json.loads(read_bytes(path).decode("utf-8"))
        for location in _locations(original):
            for value in hostile:
                record = copy.deepcopy(original)
                _replace(record, location, value)
                write_bytes(path, rb.provenance_bytes(record))
                rewrite_sums(bundle)
                with self.subTest(location=location, value=repr(value)[:20]):
                    findings = rb.verify_bundle(bundle)
                    self.assertTrue(all(isinstance(a, str) and isinstance(m, str) for a, m in findings))


def _locations(value, prefix=()):
    """Every key/index path in a JSON value, containers before their children."""
    if isinstance(value, dict):
        children = list(value.items())
    elif isinstance(value, list):
        children = list(enumerate(value))
    else:
        return
    for key, child in children:
        yield prefix + (key,)
        yield from _locations(child, prefix + (key,))


def _replace(record, location, value):
    target = record
    for key in location[:-1]:
        target = target[key]
    target[location[-1]] = value


if __name__ == "__main__":
    unittest.main()
