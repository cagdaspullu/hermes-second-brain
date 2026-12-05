"""Turkish-aware text folding applied to indexed text and query terms (AD-6).

SQLite's unicode61 tokenizer folds case and removes most diacritics but leaves the Turkish
dotted/dotless I alone, so both are mapped to ASCII `i` here. Case folding and the remaining
diacritic removal stay with the tokenizer. The fold is deliberately lossy (kız and kiz match).
"""

import unicodedata

_TURKISH_I_TO_ASCII_I = {0x0131: "i", 0x0130: "i"}  # dotless ı and dotted İ


def fold_text(text):
    return unicodedata.normalize("NFC", text).translate(_TURKISH_I_TO_ASCII_I)
