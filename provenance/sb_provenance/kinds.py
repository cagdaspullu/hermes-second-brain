"""File kinds, line counting, asset classes and licence-named files (contract 3.4 and 4)."""

import codecs
import re

KIND_EMPTY = "empty"
KIND_TEXT = "text"
KIND_BINARY = "binary"
KIND_SYMLINK = "symlink"

ASSET_EXTENSIONS = {
    "image": ("png", "jpg", "jpeg", "gif", "bmp", "ico", "webp", "tif", "tiff", "svg", "heic"),
    "model": ("onnx", "gguf", "safetensors", "pt", "pth", "ckpt", "bin", "pkl", "pickle", "joblib", "npy", "npz", "h5",
              "pb", "tflite", "mlmodel"),
    "archive": ("zip", "whl", "pyz", "gz", "tgz", "tar", "bz2", "xz", "7z", "jar", "egg"),
    "database": ("db", "sqlite", "sqlite3", "sqlitedb", "mdb"),
    "font": ("ttf", "otf", "woff", "woff2"),
    "data": ("csv", "tsv", "jsonl", "parquet", "arrow", "feather"),
    "document": ("pdf", "docx", "xlsx", "pptx", "odt"),
}
ASSET_CLASSES = tuple(ASSET_EXTENSIONS) + ("other_binary",)
_CLASS_OF_EXTENSION = {ext: name for name, exts in ASSET_EXTENSIONS.items() for ext in exts}

LICENSE_NAME_PATTERN = r"^(licen[cs]e|copying|notice|copyright|authors|patents)(\..*)?$"
_LICENSE_NAME = re.compile(LICENSE_NAME_PATTERN, re.IGNORECASE | re.DOTALL)


def basename(path):
    return path.rsplit("/", 1)[-1]


def extension(path):
    """Lower-case last suffix without the dot; a leading dot alone (a dotfile) is not a suffix."""
    name = basename(path)
    dot = name.rfind(".")
    if dot <= 0:
        return ""
    return name[dot + 1:].lower()


def asset_class(path, kind):
    """The asset class of a file: by extension for any kind, else other_binary for a binary file, else None."""
    found = _CLASS_OF_EXTENSION.get(extension(path))
    if found is not None:
        return found
    if kind == KIND_BINARY:
        return "other_binary"
    return None


def is_license_named(path):
    return _LICENSE_NAME.fullmatch(basename(path)) is not None


def is_python_path(path):
    return path.endswith(".py")


class StreamAnalyzer:
    """Decides empty/text/binary and counts lines for data fed in chunks (no need to hold a file in memory)."""

    def __init__(self):
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="strict")
        self._valid = True
        self._nul = False
        self._newlines = 0
        self._last = None
        self.size = 0

    def update(self, chunk):
        if not chunk:
            return
        self.size += len(chunk)
        self._last = chunk[-1]
        self._newlines += chunk.count(b"\n")
        if b"\x00" in chunk:
            self._nul = True
        if self._valid:
            try:
                self._decoder.decode(chunk)
            except UnicodeDecodeError:
                self._valid = False

    def finish(self):
        """Return (kind, lines); lines is None unless the kind is text."""
        if self._valid:
            try:
                self._decoder.decode(b"", final=True)
            except UnicodeDecodeError:
                self._valid = False
        if self.size == 0:
            return KIND_EMPTY, None
        if self._valid and not self._nul:
            return KIND_TEXT, self._newlines + (0 if self._last == 0x0A else 1)
        return KIND_BINARY, None


def analyze_bytes(data):
    analyzer = StreamAnalyzer()
    analyzer.update(data)
    return analyzer.finish()
