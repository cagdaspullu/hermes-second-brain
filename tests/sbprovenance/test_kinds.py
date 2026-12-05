"""File kinds, line counting, asset classes and licence-named files (contract 3.4 and 4)."""

import os
import re
import unittest

from sbprovenance import REPO_ROOT
from sb_provenance import kinds


def doc_text():
    with open(os.path.join(REPO_ROOT, "docs", "provenance", "TOOL_CONTRACT.md"), encoding="utf-8") as handle:
        return handle.read()


class KindOfBytesTests(unittest.TestCase):
    def test_empty_text_binary(self):
        self.assertEqual(kinds.analyze_bytes(b""), ("empty", None))
        self.assertEqual(kinds.analyze_bytes(b"abc\n"), ("text", 1))
        self.assertEqual(kinds.analyze_bytes(b"\x00\x01"), ("binary", None))

    def test_nul_byte_makes_valid_utf8_binary(self):
        self.assertEqual(kinds.analyze_bytes(b"ok\x00ok")[0], "binary")

    def test_invalid_utf8_is_binary(self):
        self.assertEqual(kinds.analyze_bytes(b"caf\xe9")[0], "binary")
        self.assertEqual(kinds.analyze_bytes(b"\xc3")[0], "binary")  # truncated multibyte sequence at the end
        self.assertEqual(kinds.analyze_bytes(b"\xed\xa0\x80")[0], "binary")  # encoded surrogate: not strict UTF-8

    def test_valid_multibyte_is_text(self):
        self.assertEqual(kinds.analyze_bytes("caf\u00e9 \u20ac \U0001f600\n".encode("utf-8")), ("text", 1))

    def test_lines_count_newlines_plus_unterminated_tail(self):
        cases = {b"a": 1, b"a\n": 1, b"a\nb": 2, b"a\nb\n": 2, b"\n": 1, b"\n\n": 2, b"a\r\nb\r\n": 2, b"a\n\n": 2}
        for data, lines in cases.items():
            self.assertEqual(kinds.analyze_bytes(data), ("text", lines), repr(data))

    def test_streaming_equals_one_shot_even_split_inside_a_multibyte_character(self):
        data = ("l\u00e4ne one\n" * 5 + "\u20ac\U0001f600 tail").encode("utf-8")
        for step in (1, 2, 3, 7):
            analyzer = kinds.StreamAnalyzer()
            for start in range(0, len(data), step):
                analyzer.update(data[start:start + step])
            self.assertEqual(analyzer.finish(), kinds.analyze_bytes(data), step)
        bad = data + b"\xe2\x82"
        analyzer = kinds.StreamAnalyzer()
        for start in range(0, len(bad), 3):
            analyzer.update(bad[start:start + 3])
        self.assertEqual(analyzer.finish()[0], "binary")

    def test_nul_after_text_in_a_later_chunk_is_binary(self):
        analyzer = kinds.StreamAnalyzer()
        analyzer.update(b"plain text\n")
        analyzer.update(b"more\x00")
        self.assertEqual(analyzer.finish(), ("binary", None))

    def test_kind_names(self):
        self.assertEqual(
            (kinds.KIND_EMPTY, kinds.KIND_TEXT, kinds.KIND_BINARY, kinds.KIND_SYMLINK),
            ("empty", "text", "binary", "symlink"),
        )


class AssetTests(unittest.TestCase):
    def test_table_equals_the_contract_text(self):
        text = doc_text()
        start = text.index("- `assets`:")
        line = text[start:text.index("\n", start)]
        parsed = {}
        for name, extensions in re.findall(r"(image|model|archive|database|font|data|document) `([^`]+)`", line):
            parsed[name] = tuple(extensions.split())
        self.assertEqual(parsed, {k: tuple(v) for k, v in kinds.ASSET_EXTENSIONS.items()})
        self.assertEqual(list(kinds.ASSET_EXTENSIONS), ["image", "model", "archive", "database", "font", "data", "document"])
        self.assertEqual(kinds.ASSET_CLASSES, tuple(kinds.ASSET_EXTENSIONS) + ("other_binary",))

    def test_every_extension_maps_to_exactly_its_class(self):
        seen = set()
        for name, extensions in kinds.ASSET_EXTENSIONS.items():
            for ext in extensions:
                self.assertNotIn(ext, seen, ext)
                seen.add(ext)
                self.assertEqual(kinds.asset_class("dir/file." + ext, "text"), name, ext)
                self.assertEqual(kinds.asset_class("dir/file." + ext.upper(), "binary"), name, ext)

    def test_extension_is_the_last_suffix_lower_cased(self):
        self.assertEqual(kinds.extension("a/b/archive.TAR.GZ"), "gz")
        self.assertEqual(kinds.extension("noext"), "")
        self.assertEqual(kinds.extension(".png"), "")
        self.assertEqual(kinds.extension("a.b/c"), "")
        self.assertEqual(kinds.asset_class("a/archive.tar.gz", "binary"), "archive")

    def test_other_binary_only_for_binary_without_a_known_extension(self):
        self.assertEqual(kinds.asset_class("x.dat", "binary"), "other_binary")
        self.assertEqual(kinds.asset_class("noext", "binary"), "other_binary")
        self.assertIsNone(kinds.asset_class("x.dat", "text"))
        self.assertIsNone(kinds.asset_class("x.dat", "empty"))
        self.assertEqual(kinds.asset_class("x.py", "binary"), "other_binary")

    def test_known_extension_wins_for_text_and_empty_files_too(self):
        self.assertEqual(kinds.asset_class("logo.svg", "text"), "image")
        self.assertEqual(kinds.asset_class("rows.csv", "text"), "data")
        self.assertEqual(kinds.asset_class("empty.png", "empty"), "image")


class LicenseNameTests(unittest.TestCase):
    def test_matching_names(self):
        for name in ("LICENSE", "license", "License.txt", "LICENCE", "licence.md", "COPYING", "copying.lib", "NOTICE",
                     "Notice.md", "COPYRIGHT", "AUTHORS", "PATENTS", "LICENSE.", "LICENSE.a.b"):
            self.assertTrue(kinds.is_license_named("sub/dir/" + name), name)
            self.assertTrue(kinds.is_license_named(name), name)

    def test_non_matching_names(self):
        for name in ("LICENSE-APACHE", "my_license", "licensed.txt", "licenses", "NOTICES", "COPYING_NOTES",
                     "authors_list", "xLICENSE", "LICENSE/inner.txt", "README.md", ""):
            self.assertFalse(kinds.is_license_named(name), name)

    def test_only_the_basename_counts(self):
        self.assertFalse(kinds.is_license_named("LICENSE/readme.txt"))
        self.assertTrue(kinds.is_license_named("a/LICENSE"))


class PythonPathTests(unittest.TestCase):
    def test_py_suffix(self):
        self.assertTrue(kinds.is_python_path("a/b.py"))
        self.assertFalse(kinds.is_python_path("a/b.pyc"))
        self.assertFalse(kinds.is_python_path("a/b.pyi"))
        self.assertFalse(kinds.is_python_path("a/py"))


if __name__ == "__main__":
    unittest.main()
