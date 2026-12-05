"""Root-relative note identity (AD-5).

A `SourcePath` is the identity of a file below the source root: a tuple of components, each
NFC-normalised, joined with `/` for display and storage. It is never absolute and has no empty,
`.` or `..` component. A backslash is an ordinary name character on POSIX, never a separator; the
string form is split on `/` only. Names that are not valid UTF-8 never become a `SourcePath`.
"""

import unicodedata
from dataclasses import dataclass

SEPARATOR = "/"
_FORBIDDEN_NAMES = ("", ".", "..")
_FIRST_UNDECODABLE_BYTE_SURROGATE = 0xDC80
_LAST_UNDECODABLE_BYTE_SURROGATE = 0xDCFF
_SURROGATE_RANGE = range(0xD800, 0xE000)


class InvalidSourcePath(ValueError):
    pass


def normalize_component(name):
    """NFC form of one name. Does not validate; surrogates pass through unchanged."""
    return unicodedata.normalize("NFC", name)


def _has_surrogate(text):
    return any(ord(character) in _SURROGATE_RANGE for character in text)


def _checked_component(name):
    if type(name) is not str:
        raise InvalidSourcePath("a path component must be a string")
    if name in _FORBIDDEN_NAMES:
        raise InvalidSourcePath("a path component must not be empty, '.' or '..'")
    if SEPARATOR in name or "\x00" in name:
        raise InvalidSourcePath("a path component must not contain '/' or NUL")
    if _has_surrogate(name):
        raise InvalidSourcePath("a path component must be valid UTF-8")
    return normalize_component(name)


@dataclass(frozen=True)
class SourcePath:
    components: tuple

    @classmethod
    def root(cls):
        return cls(())

    @classmethod
    def parse(cls, text):
        if type(text) is not str:
            raise InvalidSourcePath("a source path must be a string")
        if text.startswith(SEPARATOR):
            raise InvalidSourcePath("a source path must be relative to the source root")
        return cls(tuple(_checked_component(part) for part in text.split(SEPARATOR)))

    def child(self, name):
        return SourcePath(self.components + (_checked_component(name),))

    @property
    def parent(self):
        if not self.components:
            raise ValueError("the source root has no parent")
        return SourcePath(self.components[:-1])

    @property
    def text(self):
        return SEPARATOR.join(self.components)

    @property
    def sort_key(self):
        """Ordering key: UTF-8 bytes of the normalised path (the order of SQLite's BINARY collation)."""
        return self.text.encode("utf-8")


def _escape_character(character):
    code_point = ord(character)
    if code_point not in _SURROGATE_RANGE:
        return character
    if _FIRST_UNDECODABLE_BYTE_SURROGATE <= code_point <= _LAST_UNDECODABLE_BYTE_SURROGATE:
        return "%%%02X" % (code_point - 0xDC00)
    return "%%u%04X" % code_point


def escaped_display_path(parent, raw_name):
    """Display form of `parent/raw_name` for a name that may not be valid UTF-8.

    Undecodable bytes (surrogate-escaped by the OS decoding) show as `%XX`, any other lone
    surrogate as `%uXXXX`; the result is always encodable as UTF-8.
    """
    name = "".join(_escape_character(character) for character in normalize_component(raw_name))
    return SEPARATOR.join(parent.components + (name,))
