"""The sdist inside the real sandbox bundle: it passes `verify`, and every forged sdist fails it (WV2-7).

Each forged bundle keeps SHA256SUMS and PROVENANCE.json consistent with the changed file (the tamper helpers refresh
them), so a failure can only come from the sdist rule under test. Evidence: CPython 3.11.18 sandbox only.
"""

import gzip
import io
import json
import os
import struct
import tarfile
import unittest

from lifecycle.release_bundle_support import EPOCH, REPO_ROOT, copy_of_real_bundle, load_script, real_bundle, scratch_dir
from lifecycle.toolchain_support import require_toolchain
from lifecycle.release_bundle_tamper import (
    dist_info, find, forged_provenance_bundle, forged_raw_sdist_bundle, forged_sdist_bundle, forged_wheel_bundle,
    load_members, load_sdist_files, read_bytes, refresh, rewrite_sums, sdist_name, snapshot, wheel_name, write_bytes)
from lifecycle.test_release_bundle_verify import VerifyCase

rb = load_script()


def sdist_bytes(bundle):
    return read_bytes(os.path.join(bundle, sdist_name(bundle)))


def reread(files, extra=None, drop=()):
    """Raw tar bytes of `files` plus members given as TarInfo/bytes pairs, written with the standard library."""
    buffer = io.BytesIO()
    top = "hermes_second_brain-%s/" % "0.1.0"
    with tarfile.open(fileobj=buffer, mode="w", format=rb.SDIST_TAR_FORMAT) as archive:
        for name in sorted(files, key=lambda n: n.encode("utf-8")):
            if name in drop:
                continue
            info = tarfile.TarInfo(top + name)
            info.size, info.mtime, info.mode = len(files[name]), EPOCH, 0o644
            archive.addfile(info, io.BytesIO(files[name]))
        for info, data in extra or ():
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class RealSdistTest(VerifyCase):
    def test_the_bundle_holds_exactly_the_documented_sdist_members(self):
        bundle = real_bundle()
        files = load_sdist_files(bundle)
        source = rb.collect_sdist_sources(REPO_ROOT)

        self.assertEqual(sdist_name(bundle), "hermes_second_brain-0.1.0.tar.gz")
        self.assertEqual(sorted(files), sorted(list(source) + ["PKG-INFO"]))
        self.assertTrue(all(rb.sdist_member_allowed(name) for name in files))
        self.assertIn("src/hermes_second_brain/skill_data/SKILL.md", files)
        self.assertEqual(files["LICENSE"], read_bytes(os.path.join(REPO_ROOT, "LICENSE")))
        self.assertFalse([n for n in files if rb.sdist_forbidden_reason(n)])

    def test_pkg_info_is_the_wheel_metadata_byte_for_byte(self):
        bundle = real_bundle()
        members = load_members(os.path.join(bundle, wheel_name(bundle)))

        self.assertEqual(load_sdist_files(bundle)["PKG-INFO"], find(members, dist_info(members, "METADATA")).data)

    def test_the_container_is_a_ustar_tar_in_a_stored_block_gzip_with_the_epoch(self):
        data = sdist_bytes(real_bundle())
        raw = gzip.decompress(data)

        self.assertEqual(data[:4], b"\x1f\x8b\x08\x00")
        self.assertEqual(struct.unpack("<I", data[4:8])[0], EPOCH)
        self.assertEqual(raw[257:265], rb.SDIST_TAR_MAGIC)
        self.assertEqual(rb.build_sdist("0.1.0", load_sdist_files(real_bundle()), EPOCH), data)

    def test_the_real_bundle_passes_with_and_without_the_source_root(self):
        self.assert_passes(real_bundle())
        self.assert_passes(real_bundle(), source_root=REPO_ROOT)

    def test_verify_changes_nothing_and_does_not_extract_anything(self):
        bundle = copy_of_real_bundle()
        before = snapshot(bundle)

        self.assert_passes(bundle, source_root=REPO_ROOT)

        self.assertEqual(snapshot(bundle), before)


class FlippedByteTest(VerifyCase):
    def test_flipping_one_byte_of_the_sdist_fails_and_names_the_sdist(self):
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, sdist_name(bundle))
        data = bytearray(read_bytes(path))
        data[len(data) // 2] ^= 0x01
        write_bytes(path, bytes(data))

        self.assert_fails(bundle, sdist_name(bundle), "SHA256SUMS")

    def test_a_flipped_byte_with_refreshed_sums_still_fails_through_the_sdist_rules(self):
        def flip(data, position):
            changed = bytearray(data)
            changed[position] ^= 0x01
            return bytes(changed)

        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for label, position in {"tar header": 300, "gzip header mtime": 5, "gzip trailer": -4, "member data": 5000}.items():
            with self.subTest(position=label):
                bundle = forged_raw_sdist_bundle(lambda data, p=position: flip(data, p % len(data)))
                self.assert_fails(bundle, sdist_name(bundle))


class ForgedSdistTest(VerifyCase):
    def test_a_tests_member_is_rejected(self):
        raw = reread(load_sdist_files(real_bundle()), extra=[self.member("tests/x.py", b"x = 1\n")])
        forged = forged_raw_sdist_bundle(lambda data: rb.gzip_stored(raw, EPOCH))

        self.assert_fails(forged, sdist_name(forged), "tests/x.py", "forbidden member")

    def member(self, name, data):
        info = tarfile.TarInfo("hermes_second_brain-0.1.0/" + name)
        info.size, info.mtime, info.mode = len(data), EPOCH, 0o644
        return info, data

    def test_a_changed_member_mtime_is_rejected(self):
        raw = gzip.decompress(sdist_bytes(real_bundle()))
        position = 136  # the mtime field of the first header
        changed = raw[:position] + ("%011o" % (EPOCH + 2)).encode("ascii") + raw[position + 11:]
        self.assertNotEqual(changed, raw)
        changed = self.refreshed_checksum(changed)

        forged = forged_raw_sdist_bundle(lambda data: rb.gzip_stored(changed, EPOCH))

        self.assert_fails(forged, sdist_name(forged), "mtime")

    def refreshed_checksum(self, raw):
        """The first header with a correct checksum again, so only the mtime is wrong."""
        block = bytearray(raw[:512])
        block[148:156] = b" " * 8
        block[148:156] = ("%06o\0 " % sum(block)).encode("ascii")
        return bytes(block) + raw[512:]

    def test_a_gzip_header_with_a_file_name_is_rejected(self):
        raw = gzip.decompress(sdist_bytes(real_bundle()))

        def named(data):
            out = io.BytesIO()
            with gzip.GzipFile(filename="hermes_second_brain-0.1.0.tar", mode="wb", fileobj=out, compresslevel=0, mtime=EPOCH) as stream:
                stream.write(raw)
            return out.getvalue()

        forged = forged_raw_sdist_bundle(named)

        self.assert_fails(forged, sdist_name(forged), "file name")

    def test_a_gzip_header_mtime_other_than_the_recorded_epoch_is_rejected(self):
        raw = gzip.decompress(sdist_bytes(real_bundle()))

        forged = forged_raw_sdist_bundle(lambda data: rb.gzip_stored(raw, EPOCH + 2))

        self.assert_fails(forged, sdist_name(forged), "gzip header mtime")

    def test_a_pkg_info_that_differs_from_the_wheel_metadata_is_rejected(self):
        forged = forged_sdist_bundle(lambda files: files.update({"PKG-INFO": files["PKG-INFO"] + b"\nextra\n"}))

        self.assert_fails(forged, sdist_name(forged), "PKG-INFO differs from the wheel METADATA")

    def test_a_licence_member_that_differs_from_the_wheel_is_rejected(self):
        forged = forged_sdist_bundle(lambda files: files.update({"LICENSE": files["LICENSE"] + b"\n"}))

        self.assert_fails(forged, sdist_name(forged), "LICENSE")

    def test_a_forged_wheel_metadata_is_also_a_pkg_info_mismatch_when_the_sdist_is_not_followed(self):
        def mutate(members):
            metadata = find(members, dist_info(members, "METADATA"))
            metadata.data = metadata.data.replace(b"\n\n", b"\nRequires-Dist: requests\n\n", 1)

        forged = forged_wheel_bundle(mutate, sync_sdist=False)

        self.assert_fails(forged, "Requires-Dist", "PKG-INFO differs from the wheel METADATA")

    def test_the_metadata_validator_also_runs_on_pkg_info(self):
        def change(files):
            files["PKG-INFO"] = files["PKG-INFO"].replace(b"Requires-Python: >=3.12", b"Requires-Python: >=3.9")

        forged = forged_sdist_bundle(change)

        self.assert_fails(forged, "PKG-INFO: Requires-Python")

    def test_a_source_member_that_differs_from_the_source_is_caught_with_the_source_root_only(self):
        forged = forged_sdist_bundle(lambda files: files.update({"README.md": files["README.md"] + b"\nchanged\n"}))

        self.assert_passes(forged)
        self.assert_fails(forged, "README.md", "differs from the source root", source_root=REPO_ROOT)

    def test_a_member_set_that_differs_from_the_source_allow_list_is_caught_with_the_source_root_only(self):
        extra = forged_sdist_bundle(lambda files: files.update({"src/hermes_second_brain/leak.py": b"x = 1\n"}))
        missing = forged_sdist_bundle(lambda files: files.pop("src/hermes_second_brain/cli.py"))

        self.assert_passes(extra)
        self.assert_fails(extra, "src/hermes_second_brain/leak.py", "not in the source root", source_root=REPO_ROOT)
        self.assert_fails(missing, "src/hermes_second_brain/cli.py", "missing from the sdist", source_root=REPO_ROOT)

    def test_a_host_path_or_email_in_a_member_is_rejected(self):
        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for text in (b"# /home/hermes/x\n", b"# someone@example.org\n"):
            with self.subTest(text=text):
                forged = forged_sdist_bundle(lambda files: files.update({"src/hermes_second_brain/__init__.py": files["src/hermes_second_brain/__init__.py"] + text}))
                self.assert_fails(forged, "host path or e-mail")


class ProvenanceSchemaTwoTest(VerifyCase):
    def forged(self, change):
        return forged_provenance_bundle(change)

    def test_schema_version_1_is_rejected_and_2_is_required(self):
        self.assert_fails(self.forged(lambda r: r.update(schema_version=1)), "FAIL PROVENANCE.json:", "schema_version must be the integer 2")

    def test_artifacts_must_be_wheel_sdist_zipapp_skill_in_that_order(self):
        def swap(record):
            record["artifacts"][0], record["artifacts"][1] = record["artifacts"][1], record["artifacts"][0]

        def drop_sdist(record):
            del record["artifacts"][1]

        self.assert_fails(self.forged(swap), "FAIL PROVENANCE.json:", "role")
        self.assert_fails(self.forged(drop_sdist), "FAIL PROVENANCE.json:", "wheel, sdist, zipapp, skill")

    def test_the_sdist_artifact_hash_size_and_name_must_match_the_file(self):
        def wrong_hash(record):
            record["artifacts"][1]["sha256"] = "0" * 64

        def wrong_size(record):
            record["artifacts"][1]["size_bytes"] += 1

        def wrong_name(record):
            record["artifacts"][1]["name"] = "hermes_second_brain-9.9.9.tar.gz"

        require_toolchain()  # before any subTest: the gate cannot list a skip that a subTest raises
        for change in (wrong_hash, wrong_size, wrong_name):
            with self.subTest(change=change.__name__):
                self.assert_fails(self.forged(change), "FAIL PROVENANCE.json:")

    def test_reproducibility_has_the_six_keys_and_the_sdist_flag_counts(self):
        def drop_key(record):
            del record["reproducibility"]["sdist_sha256_identical"]

        def sdist_differs_but_checked(record):
            record["reproducibility"]["sdist_sha256_identical"] = False

        def sdist_differs_and_described(record):
            record["reproducibility"]["sdist_sha256_identical"] = False
            record["reproducible_build_checked"] = False
            record["reproducibility"]["difference"] = "sdist: sha256 aaaaaaaaaaaa vs bbbbbbbbbbbb"

        def not_a_boolean(record):
            record["reproducibility"]["sdist_sha256_identical"] = "yes"

        self.assert_fails(self.forged(drop_key), "FAIL PROVENANCE.json:", "sdist_sha256_identical")
        self.assert_fails(self.forged(sdist_differs_but_checked), "reproducible_build_checked", "sdist_sha256_identical=false")
        self.assert_passes(self.forged(sdist_differs_and_described))
        self.assert_fails(self.forged(not_a_boolean), "FAIL PROVENANCE.json:", "booleans")

    def test_source_digest_covers_every_staged_input_including_licence_and_the_skill_data_file(self):
        staged = rb.stage_sources(REPO_ROOT, os.path.join(scratch_dir(), "stage"))
        record = json.loads(read_bytes(os.path.join(real_bundle(), "PROVENANCE.json")).decode("utf-8"))

        self.assertIn("LICENSE", staged.digests)
        self.assertIn("src/hermes_second_brain/skill_data/SKILL.md", staged.digests)
        self.assertEqual(record["source"]["tree_sha256"], rb.tree_digest(staged.digests))
        self.assertEqual(record["source"]["file_count"], len(staged.digests))


class BundleShapeTest(VerifyCase):
    def test_the_sdist_is_required_and_a_second_one_is_rejected(self):
        missing = copy_of_real_bundle()
        os.unlink(os.path.join(missing, sdist_name(missing)))
        rewrite_sums(missing)
        second = copy_of_real_bundle()
        write_bytes(os.path.join(second, "hermes_second_brain-9.9.9.tar.gz"), b"x")

        self.assert_fails(missing, "sdist", "missing")
        self.assert_fails(second, "hermes_second_brain-9.9.9.tar.gz")

    def test_an_sdist_whose_version_differs_from_the_wheel_is_rejected(self):
        bundle = copy_of_real_bundle()
        os.rename(os.path.join(bundle, sdist_name(bundle)), os.path.join(bundle, "hermes_second_brain-0.2.0.tar.gz"))
        rewrite_sums(bundle)

        self.assert_fails(bundle, "0.2.0", "version")

    def test_sha256sums_must_cover_the_sdist(self):
        bundle = copy_of_real_bundle()
        path = os.path.join(bundle, "SHA256SUMS")
        text = read_bytes(path).decode("utf-8")
        write_bytes(path, "".join(l for l in text.splitlines(keepends=True) if ".tar.gz" not in l).encode("utf-8"))

        self.assert_fails(bundle, "FAIL %s: not covered by SHA256SUMS" % sdist_name(bundle))

    def test_a_directory_or_a_link_in_place_of_the_sdist_is_rejected(self):
        bundle = copy_of_real_bundle()
        name = sdist_name(bundle)
        os.unlink(os.path.join(bundle, name))
        os.symlink(os.path.join(real_bundle(), name), os.path.join(bundle, name))

        self.assert_fails(bundle, name, "not a regular file")


if __name__ == "__main__":
    unittest.main()
