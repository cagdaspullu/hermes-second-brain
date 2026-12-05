import hashlib
import unittest
from dataclasses import FrozenInstanceError

from hermes_second_brain.domain.scan import ScanEntry
from sb_processing.domain.fingerprint import Fingerprint

SHA = hashlib.sha256(b"note").hexdigest()


class FingerprintValueTest(unittest.TestCase):
    def test_holds_path_and_hash(self):
        fingerprint = Fingerprint("a/b.md", SHA)

        self.assertEqual("a/b.md", fingerprint.source_path)
        self.assertEqual(SHA, fingerprint.sha256)

    def test_is_frozen_and_compares_by_value(self):
        fingerprint = Fingerprint("a.md", SHA)

        with self.assertRaises(FrozenInstanceError):
            fingerprint.sha256 = "0" * 64
        self.assertEqual(Fingerprint("a.md", SHA), fingerprint)
        self.assertNotEqual(Fingerprint("b.md", SHA), fingerprint)

    def test_equal_content_at_two_paths_stays_two_fingerprints(self):
        self.assertNotEqual(Fingerprint("a.md", SHA), Fingerprint("b.md", SHA))

    def test_accepts_non_ascii_nfc_and_non_bmp_names(self):
        for path in ("k\u0131z/\u0130stanbul.md", "\u00e9.md", "x/\U0001f600.md", "back\\slash.md", "50%.md"):
            with self.subTest(path=path):
                self.assertEqual(path, Fingerprint(path, SHA).source_path)


class FingerprintSourcePathTest(unittest.TestCase):
    """The path rules are the P1 ones (SourcePath), not a copy."""

    def test_rejects_every_path_p1_refuses(self):
        bad_paths = (
            "",
            "/abs.md",
            "a//b.md",
            "a/",
            ".",
            "..",
            "a/../b.md",
            "./a.md",
            "a/./b.md",
            "e\u0301.md",  # not NFC
            "a\x00b.md",
            "\udc80.md",  # lone surrogate
            "a/\ud800.md",
        )
        for path in bad_paths:
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    Fingerprint(path, SHA)

    def test_rejects_a_path_that_is_not_a_string(self):
        for path in (None, 5, b"a.md", ("a.md",)):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    Fingerprint(path, SHA)


class FingerprintHashTest(unittest.TestCase):
    def test_rejects_anything_but_64_lowercase_hex(self):
        bad_hashes = (
            "",
            SHA[:-1],
            SHA + "0",
            SHA.upper(),
            SHA[:-1] + "g",
            SHA[:-1] + "G",
            " " + SHA[1:],
            SHA + "\n",
            "\uff10" * 64,  # full-width digits
            None,
            5,
            SHA.encode("ascii"),
        )
        for value in bad_hashes:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Fingerprint("a.md", value)


class FingerprintOfScanEntryTest(unittest.TestCase):
    def test_equals_the_path_and_hash_of_the_p1_scan_entry(self):
        entry = ScanEntry("notes/k\u0131z.md", SHA, 4)

        fingerprint = Fingerprint.of_scan_entry(entry)

        self.assertEqual(entry.source_path, fingerprint.source_path)
        self.assertEqual(entry.sha256, fingerprint.sha256)
        self.assertEqual(Fingerprint(entry.source_path, entry.sha256), fingerprint)

    def test_ignores_size_and_text(self):
        small = ScanEntry("a.md", SHA, 4, text="note")
        large = ScanEntry("a.md", SHA, 99)

        self.assertEqual(Fingerprint.of_scan_entry(small), Fingerprint.of_scan_entry(large))

    def test_an_invalid_scan_entry_is_refused(self):
        with self.assertRaises(ValueError):
            Fingerprint.of_scan_entry(ScanEntry("../a.md", SHA, 4))


if __name__ == "__main__":
    unittest.main()
