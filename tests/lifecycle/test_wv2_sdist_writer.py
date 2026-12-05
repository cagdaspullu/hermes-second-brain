"""The deterministic sdist writer of scripts/release_bundle.py (WV2-7): USTAR tar, stored-block gzip, fixed metadata.

Pure tests: synthetic members only, no build and no toolchain. Evidence: CPython 3.11.18 sandbox only.
"""

import gzip
import io
import struct
import tarfile
import unittest
import unittest.mock
import zlib

from lifecycle.release_bundle_support import EPOCH, load_script

rb = load_script()
VERSION = "0.1.0"
TOP = "hermes_second_brain-0.1.0/"
FILES = {
    "PKG-INFO": b"Metadata-Version: 2.4\n",
    "LICENSE": b"licence\n",
    "README.md": b"readme\n",
    "pyproject.toml": b"[project]\n",
    "src/hermes_second_brain/__init__.py": b"",
    "src/hermes_second_brain/domain/__init__.py": b"A = 1\n",
    "src/hermes_second_brain/skill_data/SKILL.md": b"skill\n",
}


def untar(data):
    """(raw tar bytes, tarfile members) of a writer result, read with the standard library only."""
    raw = gzip.decompress(data)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        return raw, archive.getmembers()


def header_blocks(raw):
    """Every 512-byte member header of a tar stream (the data blocks are skipped)."""
    blocks, position = [], 0
    while position + 512 <= len(raw) and raw[position:position + 512] != bytes(512):
        block = raw[position:position + 512]
        blocks.append(block)
        size = int(block[124:135].rstrip(b"\0 ") or b"0", 8)
        position += 512 + (size + 511) // 512 * 512
    return blocks


def deflate_block_types(data):
    """BTYPE of every deflate block of a gzip member whose header has no optional fields."""
    position, types = 10, []
    while True:
        first = data[position]
        types.append((first >> 1) & 3)
        length, complement = struct.unpack("<HH", data[position + 1:position + 5])
        assert length == complement ^ 0xFFFF
        position += 5 + length
        if first & 1:
            return types, data[position:]


def stored_blocks(data):
    """(BFINAL, length) of every deflate block of a gzip member whose header has no optional fields, in stream order.

    Walks the stream up to the 8-byte trailer; BTYPE must be 0 (stored) in every block. Reads the bytes only, no zlib.
    """
    position, blocks = 10, []
    while position < len(data) - 8:
        first = data[position]
        assert (first >> 1) & 3 == 0, "block at %d is not a stored block" % position
        length, complement = struct.unpack("<HH", data[position + 1:position + 5])
        assert length == complement ^ 0xFFFF
        blocks.append((first & 1, length))
        position += 5 + length
    assert position == len(data) - 8, "the blocks do not end at the trailer"
    return blocks


class ConstantsTest(unittest.TestCase):
    def test_the_tar_format_is_ustar_with_the_ustar_magic(self):
        self.assertIs(rb.SDIST_TAR_FORMAT, tarfile.USTAR_FORMAT)
        self.assertEqual(rb.SDIST_TAR_MAGIC, b"ustar\x0000")

    def test_the_file_name_and_top_directory_follow_pep_625(self):
        self.assertEqual(rb.sdist_file_name(VERSION), "hermes_second_brain-0.1.0.tar.gz")
        self.assertEqual(rb.sdist_top(VERSION), "hermes_second_brain-0.1.0")
        self.assertRegex("hermes_second_brain-0.1.0.tar.gz", rb.SDIST_FILE_PATTERN)
        self.assertNotRegex("hermes_second_brain-0.1.0-py3-none-any.whl", rb.SDIST_FILE_PATTERN)


class TarContentTest(unittest.TestCase):
    def setUp(self):
        self.data = rb.build_sdist(VERSION, FILES, EPOCH)
        self.raw, self.members = untar(self.data)

    def test_members_are_sorted_bytewise_under_the_one_top_directory(self):
        names = [m.name for m in self.members]

        self.assertEqual(names, [TOP + n for n in sorted(FILES, key=lambda n: n.encode("utf-8"))])
        self.assertEqual(names[0], TOP + "LICENSE")  # 'L' sorts before 'P' and before lower case

    def test_every_member_is_a_regular_file_with_the_fixed_metadata(self):
        for member in self.members:
            with self.subTest(member=member.name):
                self.assertTrue(member.isreg())
                self.assertEqual((member.mode, member.uid, member.gid, member.uname, member.gname),
                                 (0o644, 0, 0, "", ""))
                self.assertEqual(member.mtime, EPOCH)

    def test_member_bytes_equal_the_inputs(self):
        with tarfile.open(fileobj=io.BytesIO(self.raw), mode="r:") as archive:
            for name, data in FILES.items():
                with self.subTest(name=name):
                    self.assertEqual(archive.extractfile(TOP + name).read(), data)

    def test_every_header_carries_the_ustar_magic_and_no_extended_header(self):
        blocks = header_blocks(self.raw)

        self.assertEqual(len(blocks), len(FILES))
        for block in blocks:
            self.assertEqual(block[257:265], b"ustar\x0000")
            self.assertEqual(block[156:157], b"0")
            self.assertEqual(block[345:500], bytes(155), "no ustar prefix field is used")

    def test_the_tar_ends_with_the_standard_zero_blocks_and_record_padding(self):
        self.assertEqual(len(self.raw) % tarfile.RECORDSIZE, 0)
        self.assertEqual(self.raw[-1024:], bytes(1024))


class GzipContainerTest(unittest.TestCase):
    def setUp(self):
        self.data = rb.build_sdist(VERSION, FILES, EPOCH)

    def test_header_has_no_flags_no_name_the_epoch_as_mtime(self):
        self.assertEqual(self.data[:4], b"\x1f\x8b\x08\x00")
        self.assertEqual(struct.unpack("<I", self.data[4:8])[0], EPOCH)
        self.assertEqual(self.data[8:10], b"\x00\xff")

    def test_the_deflate_stream_holds_stored_blocks_only_and_the_trailer_is_right(self):
        types, trailer = deflate_block_types(self.data)
        raw = gzip.decompress(self.data)

        self.assertEqual(set(types), {0})
        self.assertEqual(struct.unpack("<II", trailer), (zlib.crc32(raw), len(raw) % 2 ** 32))

    def test_the_standard_gzip_module_reads_the_stream_and_the_crc_holds(self):
        with gzip.GzipFile(fileobj=io.BytesIO(self.data)) as stream:
            self.assertEqual(stream.read(), gzip.decompress(self.data))

    def test_data_longer_than_one_stored_block_is_split_and_round_trips(self):
        raw = bytes(range(256)) * 700  # 179200 bytes: three stored blocks

        data = rb.gzip_stored(raw, EPOCH)

        types, _ = deflate_block_types(data)
        self.assertEqual(types, [0, 0, 0])
        self.assertEqual(gzip.decompress(data), raw)
        self.assertEqual(rb.gzip_stored(b"", EPOCH)[-8:], struct.pack("<II", 0, 0))
        self.assertEqual(gzip.decompress(rb.gzip_stored(b"", EPOCH)), b"")

    # The block layout is fixed by our own writer: stored blocks of at most 65535 bytes, BFINAL on the last one only.
    # No behaviour of the standard library or of zlib is asserted here. On CPython 3.14.9 / zlib 1.3.2
    # gzip.GzipFile(compresslevel=0) gave equal bytes for different write chunkings while 3.12 / zlib 1.3 did not,
    # which is why the former premise (library output differs by chunking) was dropped (card t_ef02c6c2).
    def test_the_bytes_do_not_depend_on_how_zlib_splits_stored_blocks(self):
        raw = bytes(range(256)) * 700  # 179200 bytes

        def expected_member(content, lengths):
            """The member of the spec, built from literals: 10-byte header, one stored block per length, trailer."""
            self.assertEqual(sum(lengths), len(content))
            parts, start = [b"\x1f\x8b\x08\x00" + struct.pack("<I", EPOCH) + b"\x00\xff"], 0
            for index, n in enumerate(lengths):
                final = 1 if index == len(lengths) - 1 else 0
                parts.append(struct.pack("<BHH", final, n, n ^ 0xFFFF) + content[start:start + n])
                start += n
            parts.append(struct.pack("<II", zlib.crc32(content), len(content)))
            return b"".join(parts)

        def library(chunk):
            out = io.BytesIO()
            with gzip.GzipFile(filename="", mode="wb", fileobj=out, compresslevel=0, mtime=EPOCH) as stream:
                for start in range(0, len(raw), chunk):
                    stream.write(raw[start:start + chunk])
            return out.getvalue()

        written = rb.gzip_stored(raw, EPOCH)

        self.assertEqual(stored_blocks(written), [(0, 65535), (0, 65535), (1, 48130)])
        self.assertEqual(written, expected_member(raw, [65535, 65535, 48130]))
        self.assertEqual(gzip.decompress(written), raw)
        # round trip semantics only: the library's own layout is not compared with ours
        self.assertEqual(gzip.decompress(library(1000)), gzip.decompress(written))
        self.assertEqual(rb.gzip_stored(raw, EPOCH), rb.gzip_stored(raw, EPOCH))

        for size, lengths in ((0, [0]), (65535, [65535]), (65536, [65535, 1]), (131070, [65535, 65535]),
                              (131071, [65535, 65535, 1])):
            with self.subTest(size=size):
                content = raw[:size]
                data = rb.gzip_stored(content, EPOCH)

                self.assertEqual(stored_blocks(data), [(int(i == len(lengths) - 1), n) for i, n in enumerate(lengths)])
                self.assertEqual(data, expected_member(content, lengths))
                self.assertEqual(gzip.decompress(data), content)

        with unittest.mock.patch.object(gzip, "GzipFile", side_effect=AssertionError("must not be used")), \
                unittest.mock.patch.object(gzip, "compress", side_effect=AssertionError("must not be used")), \
                unittest.mock.patch.object(zlib, "compressobj", side_effect=AssertionError("must not be used")), \
                unittest.mock.patch.object(zlib, "compress", side_effect=AssertionError("must not be used")):
            self.assertEqual(rb.gzip_stored(raw, EPOCH), written)


class DeterminismTest(unittest.TestCase):
    def test_same_inputs_same_bytes_whatever_the_insertion_order(self):
        forward = rb.build_sdist(VERSION, FILES, EPOCH)
        backward = rb.build_sdist(VERSION, dict(reversed(list(FILES.items()))), EPOCH)

        self.assertEqual(forward, backward)

    def test_another_epoch_or_content_changes_the_bytes(self):
        base = rb.build_sdist(VERSION, FILES, EPOCH)

        self.assertNotEqual(base, rb.build_sdist(VERSION, FILES, EPOCH + 2))
        self.assertNotEqual(base, rb.build_sdist(VERSION, dict(FILES, LICENSE=b"other\n"), EPOCH))
        self.assertNotEqual(base, rb.build_sdist("0.1.1", FILES, EPOCH))


class WriterRefusalTest(unittest.TestCase):
    def assert_refused(self, files, fragment):
        with self.assertRaises(rb.BuildFailure) as caught:
            rb.build_sdist(VERSION, files, EPOCH)
        self.assertIn(fragment, str(caught.exception))

    def test_a_non_ascii_name_raises_and_never_becomes_an_extended_header(self):
        self.assert_refused(dict(FILES, **{"src/hermes_second_brain/\u00e9.py": b""}), "ASCII")

    def test_a_name_over_the_ustar_name_field_raises(self):
        long_name = "src/hermes_second_brain/" + "a" * 80 + ".py"

        self.assertGreater(len(rb.sdist_top(VERSION)) + 1 + len(long_name), 100)
        self.assert_refused(dict(FILES, **{long_name: b""}), "too long")

    def test_a_name_outside_the_allow_list_raises(self):
        for name in ("tests/test_x.py", "docs/x.md", "src/hermes_second_brain/data.txt", "setup.cfg", "/abs.py",
                     "../x.py", "src/hermes_second_brain/__pycache__/x.pyc"):
            with self.subTest(name=name):
                self.assert_refused(dict(FILES, **{name: b""}), "not an allowed sdist member")

    def test_the_longest_real_member_name_fits_the_limit(self):
        for name in ("src/hermes_second_brain/adapters/sqlite_index_schema.py",):
            self.assertLessEqual(len(rb.sdist_top(VERSION)) + 1 + len(name), 100)


class AllowListTest(unittest.TestCase):
    def test_exactly_the_documented_members_are_allowed(self):
        for name in ("PKG-INFO", "LICENSE", "README.md", "pyproject.toml", "src/hermes_second_brain/__init__.py",
                     "src/hermes_second_brain/adapters/sqlite_index_schema.py", "src/hermes_second_brain/skill_data/SKILL.md"):
            with self.subTest(allowed=name):
                self.assertTrue(rb.sdist_member_allowed(name))
        for name in ("setup.py", "setup.cfg", "MANIFEST.in", "src/hermes_second_brain/notes.md",
                     "src/hermes_second_brain/skill_data/other.md", "src/other/__init__.py", "src/hermes_second_brain/A.py",
                     "tests/lifecycle/x.py", "SKILL.md", "src/hermes_second_brain.egg-info/PKG-INFO"):
            with self.subTest(refused=name):
                self.assertFalse(rb.sdist_member_allowed(name))

    def test_the_denylist_names_what_the_sdist_must_never_carry(self):
        for name in ("tests/x.py", "docs/x.md", "scripts/x.py", "installer/sb_installer/x.py", "adapters/x.md",
                     "processing/x.py", "provenance/x.py", ".worktrees/t/x.py", ".git/config", "setup.cfg",
                     "src/hermes_second_brain.egg-info/PKG-INFO", "src/hermes_second_brain/__pycache__/x.pyc",
                     "src/hermes_second_brain/x.pyc", "agent-output/x.md", "2026-11-29-wv2-7-log-134916.md",
                     "src/hermes_second_brain/tests/x.py", "x/.env", "x/key.pem"):
            with self.subTest(name=name):
                self.assertIsNotNone(rb.sdist_forbidden_reason(name))
        self.assertIsNone(rb.sdist_forbidden_reason("src/hermes_second_brain/adapters/json_document.py"))
        self.assertIsNone(rb.sdist_forbidden_reason("src/hermes_second_brain/domain/scan.py"))


if __name__ == "__main__":
    unittest.main()
