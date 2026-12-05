import unittest
import unicodedata

from hermes_second_brain.domain.source_path import (
    InvalidSourcePath,
    SourcePath,
    escaped_display_path,
    normalize_component,
)

NFC_E = "\u00e9"
NFD_E = "e\u0301"


class SourcePathParseTest(unittest.TestCase):
    def test_parses_a_root_relative_posix_path_into_components(self):
        path = SourcePath.parse("a/b/c.md")

        self.assertEqual(path.components, ("a", "b", "c.md"))
        self.assertEqual(path.text, "a/b/c.md")

    def test_normalises_every_component_to_nfc(self):
        path = SourcePath.parse(f"{NFD_E}/{NFD_E}.md")

        self.assertEqual(path.text, f"{NFC_E}/{NFC_E}.md")
        self.assertTrue(unicodedata.is_normalized("NFC", path.text))

    def test_nfc_and_nfd_spellings_are_the_same_identity(self):
        self.assertEqual(SourcePath.parse(f"{NFD_E}.md"), SourcePath.parse(f"{NFC_E}.md"))
        self.assertEqual(hash(SourcePath.parse(f"{NFD_E}.md")), hash(SourcePath.parse(f"{NFC_E}.md")))

    def test_rejects_every_unsafe_or_malformed_path(self):
        rejected = {
            "empty": "",
            "dot": ".",
            "dot component": "a/./b",
            "dot-dot": "..",
            "dot-dot component": "a/../b",
            "absolute": "/etc/passwd.md",
            "empty component": "a//b.md",
            "trailing slash": "a/b/",
            "nul": "a\x00b.md",
            "lone surrogate": "a\udcffb.md",
        }
        for label, text in rejected.items():
            with self.subTest(label):
                with self.assertRaises(InvalidSourcePath):
                    SourcePath.parse(text)

    def test_a_backslash_is_an_ordinary_name_character_never_a_separator(self):
        path = SourcePath.parse("a\\b.md")

        self.assertEqual(path.components, ("a\\b.md",))

    def test_rejects_non_string_input(self):
        with self.assertRaises(InvalidSourcePath):
            SourcePath.parse(b"a.md")


class SourcePathChildTest(unittest.TestCase):
    def test_root_has_no_components(self):
        self.assertEqual(SourcePath.root().components, ())

    def test_child_appends_one_normalised_component(self):
        self.assertEqual(SourcePath.root().child(NFD_E).child("n.md").text, f"{NFC_E}/n.md")

    def test_child_rejects_names_that_are_not_a_single_safe_component(self):
        for name in ("", ".", "..", "a/b", "a\x00b", "\udc80"):
            with self.subTest(name=name):
                with self.assertRaises(InvalidSourcePath):
                    SourcePath.root().child(name)

    def test_parent_of_a_top_level_path_is_the_root(self):
        self.assertEqual(SourcePath.parse("a/b.md").parent, SourcePath.parse("a"))
        self.assertEqual(SourcePath.parse("a").parent, SourcePath.root())

    def test_root_has_no_parent(self):
        with self.assertRaises(ValueError):
            SourcePath.root().parent


class SourcePathOrderTest(unittest.TestCase):
    def test_sort_key_is_the_utf8_bytes_of_the_normalised_path(self):
        path = SourcePath.parse(f"{NFD_E}/z.md")

        self.assertEqual(path.sort_key, f"{NFC_E}/z.md".encode("utf-8"))

    def test_sorting_by_key_orders_by_utf8_bytes_including_the_separator(self):
        texts = ["b.md", "a b.md", "a/b.md", "\U0001f600.md", "\uffff.md", "A.md"]

        ordered = sorted((SourcePath.parse(text) for text in texts), key=lambda p: p.sort_key)

        self.assertEqual([p.text for p in ordered], sorted(texts, key=lambda t: t.encode("utf-8")))
        self.assertEqual([p.text for p in ordered][:3], ["A.md", "a b.md", "a/b.md"])


class NormalizeComponentTest(unittest.TestCase):
    def test_normalises_without_validating(self):
        self.assertEqual(normalize_component(NFD_E), NFC_E)
        self.assertEqual(normalize_component("\udcff"), "\udcff")


class EscapedDisplayPathTest(unittest.TestCase):
    def test_shows_undecodable_bytes_as_percent_escapes(self):
        shown = escaped_display_path(SourcePath.parse("dir"), "\udcff\udc80x.md")

        self.assertEqual(shown, "dir/%FF%80x.md")

    def test_shows_other_lone_surrogates_as_percent_u(self):
        self.assertEqual(escaped_display_path(SourcePath.root(), "a\ud800.md"), "a%uD800.md")

    def test_leaves_valid_names_normalised(self):
        self.assertEqual(escaped_display_path(SourcePath.root(), f"{NFD_E}.md"), f"{NFC_E}.md")

    def test_result_is_always_encodable_as_utf8(self):
        escaped_display_path(SourcePath.parse("d"), "\udcff\ud800").encode("utf-8")


if __name__ == "__main__":
    unittest.main()
