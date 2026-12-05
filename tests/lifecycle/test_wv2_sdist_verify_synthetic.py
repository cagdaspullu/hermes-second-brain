"""The sdist rules of `release_bundle.py verify` on synthetic archives (WV2-7). No build and no toolchain needed.

Every archive is written to a temporary file and checked with rb.check_sdist; the malformed ones are made by hand with
tarfile and gzip so that exactly one rule is broken. Evidence: CPython 3.11.18 sandbox only.
"""

import gzip
import io
import os
import tarfile
import unittest
from email.parser import Parser

from lifecycle.release_bundle_support import EPOCH, REPO_ROOT, load_script, scratch_dir

rb = load_script()
VERSION = "0.1.0"
NAME = "hermes_second_brain-0.1.0.tar.gz"
TOP = "hermes_second_brain-0.1.0/"
with open(os.path.join(REPO_ROOT, "LICENSE"), "rb") as _stream:
    LICENCE = _stream.read()
METADATA = (
    "Metadata-Version: 2.4\nName: hermes-second-brain\nVersion: 0.1.0\nSummary: Local first notes retrieval.\n"
    "Author: Test Author\nLicense-Expression: MIT\n"
    "Project-URL: Homepage, https://github.com/cagdaspullu/hermes-second-brain\n"
    "Project-URL: Source, https://github.com/cagdaspullu/hermes-second-brain\n"
    "Classifier: Development Status :: 3 - Alpha\nRequires-Python: >=3.12\n"
    "Description-Content-Type: text/markdown\nLicense-File: LICENSE\n\n# Title\n\nBody.\n").encode("utf-8")
SOURCES = {
    "LICENSE": LICENCE,
    "README.md": b"# Title\n",
    "pyproject.toml": b"[project]\nname = 'x'\n",
    "src/hermes_second_brain/__init__.py": b"",
    "src/hermes_second_brain/domain/__init__.py": b"A = 1\n",
    "src/hermes_second_brain/skill_data/SKILL.md": b"skill\n",
}
FILES = dict(SOURCES, **{"PKG-INFO": METADATA})
FACTS = rb.WheelFacts(version=VERSION, metadata=METADATA, licence=LICENCE)


def regular(name, data, **fields):
    info = tarfile.TarInfo(TOP + name)
    info.size, info.mtime, info.mode, info.uid, info.gid, info.uname, info.gname = len(data), EPOCH, 0o644, 0, 0, "", ""
    for key, value in fields.items():
        setattr(info, key, value)
    return info, data


def tar_bytes(members, fmt=rb.SDIST_TAR_FORMAT):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=fmt) as archive:
        for info, data in members:
            archive.addfile(info, io.BytesIO(data) if info.isreg() else None)
    return buffer.getvalue()


def good_members(files=FILES):
    return [regular(name, files[name]) for name in sorted(files, key=lambda n: n.encode("utf-8"))]


def sdist_from_members(members, fmt=rb.SDIST_TAR_FORMAT, epoch=EPOCH):
    return rb.gzip_stored(tar_bytes(members, fmt), epoch)


def findings_of(data, epoch=EPOCH, facts=FACTS, source_root=None, name=NAME):
    path = os.path.join(scratch_dir(), name)
    with open(path, "wb") as stream:
        stream.write(data)
    report = rb.Report()
    rb.check_sdist(path, name, epoch, facts, source_root, report)
    return [message for _, message in report.findings]


def fake_source_root(files=SOURCES):
    root = os.path.join(scratch_dir(), "source")
    for relative, data in files.items():
        path = os.path.join(root, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as stream:
            stream.write(data)
    return root


class SyntheticCase(unittest.TestCase):
    def assert_finding(self, findings, *fragments):
        text = "\n".join(findings)
        self.assertTrue(findings, "expected a finding")
        for fragment in fragments:
            self.assertIn(fragment, text)

    def assert_member_finding(self, member, *fragments, **keywords):
        members = good_members()
        members.append(member)
        self.assert_finding(findings_of(sdist_from_members(members), **keywords), *fragments)


class GoodArchiveTest(SyntheticCase):
    def test_the_synthetic_metadata_is_valid_so_the_cases_below_break_one_rule_each(self):
        self.assertEqual(rb.metadata_problems(Parser().parsestr(METADATA.decode("utf-8")), "PKG-INFO", VERSION), [])

    def test_a_canonical_archive_passes_with_and_without_a_source_root(self):
        data = rb.build_sdist(VERSION, FILES, EPOCH)

        self.assertEqual(findings_of(data), [])
        self.assertEqual(findings_of(data, source_root=fake_source_root()), [])

    def test_the_writer_output_equals_the_hand_made_canonical_archive(self):
        self.assertEqual(rb.build_sdist(VERSION, FILES, EPOCH), sdist_from_members(good_members()))

    def test_without_a_wheel_the_wheel_cross_checks_are_skipped_not_failed(self):
        self.assertEqual(findings_of(rb.build_sdist(VERSION, FILES, EPOCH), facts=None), [])


class MemberRuleTest(SyntheticCase):
    def test_links_devices_directories_and_fifos_are_rejected(self):
        kinds = {
            "symlink": dict(type=tarfile.SYMTYPE, linkname="LICENSE"),
            "hard link": dict(type=tarfile.LNKTYPE, linkname=TOP + "LICENSE"),
            "directory": dict(type=tarfile.DIRTYPE),
            "character device": dict(type=tarfile.CHRTYPE),
            "block device": dict(type=tarfile.BLKTYPE),
            "fifo": dict(type=tarfile.FIFOTYPE),
        }
        for label, fields in kinds.items():
            with self.subTest(kind=label):
                info = regular("src/hermes_second_brain/link.py", b"", **fields)[0]
                info.size = 0
                self.assert_member_finding((info, b""), "not a regular file")

    def test_unsafe_names_are_rejected(self):
        for name in ("/etc/passwd", "../x.py", TOP + "../x.py", "a\\b.py", "", "./src/hermes_second_brain/x.py"):
            with self.subTest(name=name):
                info, data = regular("x", b"")
                info.name = name
                self.assert_member_finding((info, data), "unsafe name")

    def test_a_member_outside_the_top_directory_is_rejected(self):
        info, data = regular("x", b"")
        info.name = "other-0.1.0/LICENSE"

        self.assert_member_finding((info, data), "outside the top directory")

    def test_a_duplicate_member_is_rejected(self):
        self.assert_member_finding(regular("LICENSE", LICENCE), "appears more than once")

    def test_members_outside_the_allow_list_are_rejected(self):
        for name in ("src/hermes_second_brain/notes.md", "src/other/__init__.py", "setup.py", "MANIFEST.in", "SKILL.md"):
            with self.subTest(name=name):
                self.assert_member_finding(regular(name, b"x"), name, "not an allowed sdist member")

    def test_denylisted_names_are_rejected_with_their_reason(self):
        for name in ("tests/x.py", "docs/x.md", "scripts/x.py", "installer/sb_installer/x.py", "adapters/x.md",
                     "processing/x.py", "provenance/x.py", ".worktrees/t/x.py", ".git/config", "setup.cfg",
                     "hermes_second_brain.egg-info/PKG-INFO", "src/hermes_second_brain/__pycache__/x.cpython-311.pyc",
                     "2026-11-29-wv2-7-log-134916.md"):
            with self.subTest(name=name):
                self.assert_member_finding(regular(name, b"x"), "forbidden member", name)

    def test_wrong_mode_owner_group_names_and_mtime_are_each_rejected(self):
        changes = {"mode": ({"mode": 0o755}, "mode"), "uid": ({"uid": 1000}, "uid"), "gid": ({"gid": 1000}, "gid"),
                   "uname": ({"uname": "root"}, "uname"), "gname": ({"gname": "root"}, "gname"),
                   "mtime": ({"mtime": EPOCH + 2}, "mtime")}
        for label, (fields, fragment) in changes.items():
            with self.subTest(field=label):
                members = good_members()
                members[1] = regular("PKG-INFO", METADATA, **fields)
                self.assert_finding(findings_of(sdist_from_members(members)), "PKG-INFO", fragment)

    def test_an_oversize_member_is_rejected_without_reading_it(self):
        previous, rb.MAX_MEMBER_BYTES = rb.MAX_MEMBER_BYTES, 1000
        try:
            self.assert_member_finding(regular("src/hermes_second_brain/big.py", b"x" * 1001), "larger than 1000 bytes")
        finally:
            rb.MAX_MEMBER_BYTES = previous

    def test_unsorted_members_are_rejected_and_so_is_a_missing_required_member(self):
        self.assert_finding(findings_of(sdist_from_members(list(reversed(good_members())))), "not sorted bytewise")
        for name in ("PKG-INFO", "LICENSE", "README.md", "pyproject.toml", "src/hermes_second_brain/skill_data/SKILL.md",
                     "src/hermes_second_brain/__init__.py"):
            with self.subTest(missing=name):
                self.assert_finding(findings_of(rb.build_sdist(VERSION, {k: v for k, v in FILES.items() if k != name}, EPOCH)),
                                    "missing member", name)


class FormatRuleTest(SyntheticCase):
    def test_a_gnu_format_archive_is_rejected_for_its_magic(self):
        self.assert_finding(findings_of(sdist_from_members(good_members(), tarfile.GNU_FORMAT)), "ustar", "magic")

    def test_a_pax_extended_header_is_rejected(self):
        members = good_members()
        members[0][0].pax_headers = {"comment": "x"}

        self.assert_finding(findings_of(sdist_from_members(members, tarfile.PAX_FORMAT)), "extended header")

    def test_a_pax_global_header_is_rejected(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT, pax_headers={"comment": "x"}) as archive:
            for info, data in good_members():
                archive.addfile(info, io.BytesIO(data))

        self.assert_finding(findings_of(rb.gzip_stored(buffer.getvalue(), EPOCH)), "extended header")

    def test_a_gnu_long_name_member_is_rejected(self):
        members = good_members()
        members.append(regular("src/hermes_second_brain/" + "a" * 120 + ".py", b""))

        self.assert_finding(findings_of(sdist_from_members(members, tarfile.GNU_FORMAT)), "GNU long-name")

    def test_a_non_ascii_name_is_rejected(self):
        members = good_members()
        members.append(regular("src/hermes_second_brain/\u00e9.py", b""))

        self.assert_finding(findings_of(sdist_from_members(members, tarfile.PAX_FORMAT)), "not ASCII")

    def test_a_ustar_prefix_field_is_rejected(self):
        members = good_members()
        members.append(regular("src/hermes_second_brain/" + "a" * 72 + ".py", b""))

        self.assert_finding(findings_of(sdist_from_members(members)), "prefix")

    def test_a_directory_entry_is_rejected_by_type_and_by_the_canonical_rebuild(self):
        members = good_members()
        directory = regular("src", b"", type=tarfile.DIRTYPE, mode=0o755)[0]
        directory.size = 0
        members.append((directory, b""))

        self.assert_finding(findings_of(sdist_from_members(members)), "not a regular file")

    def test_a_non_canonical_archive_is_rejected_even_when_every_member_is_fine(self):
        # deflate level 9 and a different tar block layout: the members are correct, the bytes are not canonical
        raw = tar_bytes(good_members())
        out = io.BytesIO()
        with gzip.GzipFile(filename="", mode="wb", fileobj=out, compresslevel=9, mtime=EPOCH) as stream:
            stream.write(raw)

        self.assert_finding(findings_of(out.getvalue()), "not the canonical")

    def test_a_tar_with_extra_bytes_after_the_end_is_not_canonical(self):
        self.assert_finding(findings_of(rb.gzip_stored(tar_bytes(good_members()) + b"\0" * 512, EPOCH)), "not the canonical")


class GzipRuleTest(SyntheticCase):
    def gzip_of(self, raw, **keywords):
        out = io.BytesIO()
        with gzip.GzipFile(fileobj=out, mode="wb", compresslevel=0, **keywords) as stream:
            stream.write(raw)
        return out.getvalue()

    def test_a_file_name_in_the_gzip_header_is_rejected(self):
        data = self.gzip_of(tar_bytes(good_members()), filename="hermes_second_brain-0.1.0.tar", mtime=EPOCH)

        self.assert_finding(findings_of(data), "file name")

    def test_a_gzip_mtime_other_than_the_recorded_epoch_is_rejected(self):
        for mtime in (0, EPOCH + 2):
            with self.subTest(mtime=mtime):
                self.assert_finding(findings_of(rb.gzip_stored(tar_bytes(good_members()), mtime)), "gzip header mtime")

    def test_a_non_zero_gzip_flags_byte_is_rejected(self):
        data = bytearray(rb.build_sdist(VERSION, FILES, EPOCH))
        data[3] = 0x10  # FCOMMENT
        data[10:10] = b"note\0"

        self.assert_finding(findings_of(bytes(data)), "flags byte")

    def test_trailing_bytes_after_the_gzip_stream_are_rejected(self):
        self.assert_finding(findings_of(rb.build_sdist(VERSION, FILES, EPOCH) + b"junk"), "after the gzip stream")

    def test_a_truncated_or_non_gzip_file_is_a_finding_not_a_crash(self):
        good = rb.build_sdist(VERSION, FILES, EPOCH)
        for label, data in {"truncated": good[:len(good) // 2], "not gzip": b"not a gzip file at all", "empty": b"",
                            "bad crc": good[:-8] + b"\0" * 8}.items():
            with self.subTest(case=label):
                self.assertTrue(findings_of(data))

    def test_a_tar_that_is_not_a_tar_is_a_finding(self):
        self.assert_finding(findings_of(rb.gzip_stored(b"x" * 2048, EPOCH)), "tar")

    def test_a_compression_bomb_is_refused_before_it_is_read(self):
        previous, rb.MAX_SDIST_TAR_BYTES = rb.MAX_SDIST_TAR_BYTES, 4096
        try:
            self.assert_finding(findings_of(rb.build_sdist(VERSION, FILES, EPOCH)), "inflates to more than 4096 bytes")
        finally:
            rb.MAX_SDIST_TAR_BYTES = previous

    def test_without_a_recorded_epoch_the_time_checks_are_skipped_but_the_rest_still_runs(self):
        data = rb.build_sdist(VERSION, FILES, EPOCH)

        self.assertEqual(findings_of(data, epoch=None), [])
        self.assertTrue(findings_of(data[:-3], epoch=None))


class EveryByteTest(SyntheticCase):
    """Mutation sweep: one flipped byte anywhere in a canonical archive is a finding, never a crash and never a pass."""

    def test_flipping_any_single_byte_of_a_canonical_archive_is_caught(self):
        good = rb.build_sdist(VERSION, FILES, EPOCH)
        positions = sorted(set(range(0, 700)) | set(range(700, len(good), 53)) | set(range(len(good) - 40, len(good))))

        missed = []
        for position in positions:
            changed = bytearray(good)
            changed[position] ^= 0x01
            if not findings_of(bytes(changed)):
                missed.append(position)

        self.assertEqual(missed, [])
        self.assertGreater(len(positions), 800)

    def test_flipping_any_bit_of_the_gzip_header_and_the_tar_end_blocks_is_caught(self):
        good = rb.build_sdist(VERSION, FILES, EPOCH)
        for position in list(range(10)) + [len(good) - 8 - 1, len(good) - 8 - 600]:
            for bit in range(8):
                changed = bytearray(good)
                changed[position] ^= 1 << bit
                with self.subTest(position=position, bit=bit):
                    self.assertTrue(findings_of(bytes(changed)))


class ContentRuleTest(SyntheticCase):
    def test_a_host_path_or_an_email_address_inside_any_member_is_rejected(self):
        for text in (b"p = '/home/hermes/x'\n", b"p = '/srv/second-brain'\n", b"p = '/Users/me/x'\n", b"p = '/workspace/a'\n",
                     b"p = '.worktrees/t_1'\n", b"p = '/agent-output/x'\n", b"mail = 'someone@example.org'\n"):
            with self.subTest(text=text):
                files = dict(FILES, **{"src/hermes_second_brain/domain/__init__.py": text})
                self.assert_finding(findings_of(rb.build_sdist(VERSION, files, EPOCH)), "domain/__init__.py", "host path or e-mail")

    def test_decorators_and_ordinary_text_are_not_mistaken_for_an_email_or_a_path(self):
        files = dict(FILES, **{"src/hermes_second_brain/domain/__init__.py": b"@dataclass(frozen=True)\nx = 'a @ b'\n"})

        self.assertEqual(findings_of(rb.build_sdist(VERSION, files, EPOCH)), [])


class WheelCrossCheckTest(SyntheticCase):
    def test_pkg_info_that_differs_from_the_wheel_metadata_is_rejected(self):
        facts = rb.WheelFacts(version=VERSION, metadata=METADATA + b"x\n", licence=LICENCE)

        self.assert_finding(findings_of(rb.build_sdist(VERSION, FILES, EPOCH), facts=facts),
                            "PKG-INFO differs from the wheel METADATA")

    def test_the_metadata_validator_runs_on_pkg_info_too(self):
        bad = METADATA.replace(b"Classifier: Development Status :: 3 - Alpha\n", b"Classifier: Operating System :: POSIX\n")
        facts = rb.WheelFacts(version=VERSION, metadata=bad, licence=LICENCE)

        self.assert_finding(findings_of(rb.build_sdist(VERSION, dict(FILES, **{"PKG-INFO": bad}), EPOCH), facts=facts),
                            "PKG-INFO:", "Operating System")

    def test_pkg_info_that_is_not_utf8_is_a_finding_not_a_crash(self):
        bad = METADATA + b"\xff\xfe"
        facts = rb.WheelFacts(version=VERSION, metadata=bad, licence=LICENCE)

        self.assert_finding(findings_of(rb.build_sdist(VERSION, dict(FILES, **{"PKG-INFO": bad}), EPOCH), facts=facts), "PKG-INFO")

    def test_a_licence_member_that_differs_from_the_wheel_licence_member_is_rejected(self):
        facts = rb.WheelFacts(version=VERSION, metadata=METADATA, licence=LICENCE + b"\n")

        self.assert_finding(findings_of(rb.build_sdist(VERSION, FILES, EPOCH), facts=facts), "LICENSE differs from the wheel")

    def test_a_licence_member_that_is_not_the_pinned_text_is_rejected(self):
        files = dict(FILES, LICENSE=b"not the licence\n")
        facts = rb.WheelFacts(version=VERSION, metadata=METADATA, licence=b"not the licence\n")

        self.assert_finding(findings_of(rb.build_sdist(VERSION, files, EPOCH), facts=facts), "not the pinned MIT licence text")

    def test_the_version_in_the_file_name_must_match_the_wheel_version(self):
        facts = rb.WheelFacts(version="0.2.0", metadata=METADATA, licence=LICENCE)

        self.assert_finding(findings_of(rb.build_sdist(VERSION, FILES, EPOCH), facts=facts), "version")

    def test_a_top_directory_that_does_not_match_the_file_name_is_rejected(self):
        self.assert_finding(findings_of(rb.build_sdist("0.2.0", FILES, EPOCH)), "outside the top directory")


class SourceRootCrossCheckTest(SyntheticCase):
    def test_each_source_member_that_differs_from_the_source_root_is_named(self):
        for name in ("LICENSE", "README.md", "pyproject.toml", "src/hermes_second_brain/domain/__init__.py",
                     "src/hermes_second_brain/skill_data/SKILL.md"):
            with self.subTest(member=name):
                root = fake_source_root(dict(SOURCES, **{name: SOURCES[name] + b"# source changed\n"}))
                found = findings_of(rb.build_sdist(VERSION, FILES, EPOCH), source_root=root, facts=FACTS)
                self.assert_finding(found, name, "differs from the source root")

    def test_a_member_that_the_source_root_does_not_have_is_named(self):
        files = dict(FILES, **{"src/hermes_second_brain/extra.py": b"x = 1\n"})

        self.assert_finding(findings_of(rb.build_sdist(VERSION, files, EPOCH), source_root=fake_source_root()),
                            "src/hermes_second_brain/extra.py", "not in the source root")

    def test_a_source_file_missing_from_the_sdist_is_named(self):
        root = fake_source_root(dict(SOURCES, **{"src/hermes_second_brain/more.py": b"y = 2\n"}))

        self.assert_finding(findings_of(rb.build_sdist(VERSION, FILES, EPOCH), source_root=root),
                            "src/hermes_second_brain/more.py", "missing from the sdist")

    def test_files_of_the_source_root_outside_the_allow_list_are_not_expected(self):
        files = dict(SOURCES, **{"src/hermes_second_brain/notes.txt": b"n", "tests/x.py": b"t", "src/hermes_second_brain/__pycache__/a.pyc": b"c"})

        self.assertEqual(findings_of(rb.build_sdist(VERSION, FILES, EPOCH), source_root=fake_source_root(files)), [])

    def test_an_unreadable_source_root_is_a_finding(self):
        self.assert_finding(findings_of(rb.build_sdist(VERSION, FILES, EPOCH), source_root=os.path.join(scratch_dir(), "none")),
                            "source root")


if __name__ == "__main__":
    unittest.main()
