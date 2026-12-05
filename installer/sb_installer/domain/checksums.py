"""SHA-256 values given on the command line and the SHA256SUMS file shape."""

import re

from sb_installer.domain.errors import InstallerError

_HEX = re.compile(r"[0-9a-f]{64}")
_HEX_ANY_CASE = re.compile(r"[0-9a-fA-F]{64}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")
_LINE = re.compile(r"([0-9a-f]{64})  (.+)")


def normalize_sha256(text):
    """Lower-case a 64-digit hex value given by the operator; anything else is refused."""
    if not isinstance(text, str) or _HEX_ANY_CASE.fullmatch(text) is None:
        raise InstallerError("checksum_invalid", "a sha256 value must be exactly 64 hexadecimal digits")
    return text.lower()


def parse_sha256sums(data):
    """Parse the SHA256SUMS shape only: `<64 lowercase hex><two spaces><bare name>` per LF-ended line."""
    text = _decode(data)
    if not text.endswith("\n"):
        raise _malformed("the file is empty or has no final newline")
    table = {}
    for number, line in enumerate(text[:-1].split("\n"), start=1):
        match = _LINE.fullmatch(line)
        if match is None or _NAME.fullmatch(match.group(2)) is None:
            raise _malformed(f"line {number} does not have the shape '<64 lowercase hex><two spaces><bare name>'")
        digest, name = match.groups()
        if name in table:
            raise _malformed(f"line {number} repeats the name {name}")
        table[name] = digest
    return table


def checksum_for(table, name):
    if name not in table:
        raise InstallerError("checksum_entry_missing", f"the checksums file has no line for {name}")
    return table[name]


def _decode(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise _malformed("the file is not UTF-8") from None


def _malformed(reason):
    return InstallerError("checksums_malformed", f"checksums file rejected: {reason}")
