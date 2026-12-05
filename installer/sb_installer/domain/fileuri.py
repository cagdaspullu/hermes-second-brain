"""The `file://` URI of an absolute POSIX path, without pathlib (PurePath.as_uri is deprecated from CPython 3.14)."""

import string

_UNRESERVED = frozenset(ord(char) for char in string.ascii_letters + string.digits + "/_.-~")


def file_uri(path):
    """`file://` plus `path` as UTF-8 bytes (undecodable bytes restored from their surrogate escapes), every byte
    outside ASCII letters, digits and `/ _ . - ~` written as an upper-case `%XX`. The path is not normalised.

    Raises ValueError for anything but a `str` that starts with "/" and holds no NUL.
    """
    if not isinstance(path, str) or not path.startswith("/") or "\x00" in path:
        raise ValueError("a file URI needs an absolute path given as a str without NUL")
    return "file://" + "".join(chr(byte) if byte in _UNRESERVED else f"%{byte:02X}" for byte in path.encode("utf-8", "surrogateescape"))
