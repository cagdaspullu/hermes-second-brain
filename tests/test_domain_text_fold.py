import unittest

from hermes_second_brain.domain.text_fold import fold_text

TURKISH_FOLDS = (
    ("İstanbul", "istanbul"),
    ("ısparta", "isparta"),
    ("ışık", "işik"),
    ("kız", "kiz"),
    ("İ", "i"),
    ("ı", "i"),
    ("I\u0307stanbul", "istanbul"),  # NFC composes I + U+0307 to U+0130 first
)

UNCHANGED = (
    "I",
    "ISPARTA",  # case is not folded here; SQLite unicode61 does that
    "istanbul",
    "The quick brown fox, 42 times.",
    "ß",  # not folded to "ss"
    "çay",
    "",
)


class FoldTextTest(unittest.TestCase):
    def test_turkish_dotted_and_dotless_i_fold_to_ascii_i(self):
        for source, expected in TURKISH_FOLDS:
            with self.subTest(source=source):
                self.assertEqual(fold_text(source), expected)

    def test_text_without_dotted_or_dotless_i_is_unchanged(self):
        for source in UNCHANGED:
            with self.subTest(source=source):
                self.assertEqual(fold_text(source), source)

    def test_other_diacritics_are_only_composed_never_removed(self):
        self.assertEqual(fold_text("c\u0327ay"), "çay")

    def test_folding_is_idempotent(self):
        for source, _ in TURKISH_FOLDS:
            with self.subTest(source=source):
                self.assertEqual(fold_text(fold_text(source)), fold_text(source))

    def test_folding_nfc_text_keeps_its_length(self):
        for source in ("İstanbul", "ısparta", "ışık", "kız", "çay"):
            with self.subTest(source=source):
                self.assertEqual(len(fold_text(source)), len(source))


if __name__ == "__main__":
    unittest.main()
