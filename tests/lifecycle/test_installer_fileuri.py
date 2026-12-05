"""The requirements-file URI is built by a pure domain function, not by pathlib (D-URI, CPython 3.14 deprecates PurePath.as_uri)."""

import ast
import os
import sys
import unittest
import warnings
from pathlib import PurePosixPath
from urllib.parse import quote_from_bytes, unquote_to_bytes

from sb_installer.domain.fileuri import file_uri
from sb_installer.domain.layout import Layout
from sb_installer.domain.wheel import make_version_id
from sb_installer.usecases.debris import find_debris

from lifecycle.installer_fakes import Harness, Workspace

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCANNED_TREES = ("installer", "src", "scripts")
FILEURI_MODULE = os.path.join(REPO_ROOT, "installer", "sb_installer", "domain", "fileuri.py")
LONG_DIR = "/".join(["d" * 50] * 20)
TXN = "20261125T110000Z-deadbeef"

# (path, expected URI): every expectation is written out by hand, not computed.
GOLDEN = (
    ("/tmp/a/b.whl", "file:///tmp/a/b.whl"),
    ("/tmp/a b/c%d.whl", "file:///tmp/a%20b/c%25d.whl"),
    ("/tmp/x#y?z+w.whl", "file:///tmp/x%23y%3Fz%2Bw.whl"),
    ("/tmp/~u/it's.whl", "file:///tmp/~u/it%27s.whl"),
    ("/tmp/A-z_0.9~/x.whl", "file:///tmp/A-z_0.9~/x.whl"),
    ("/tmp/caf\u00e9/x.whl", "file:///tmp/caf%C3%A9/x.whl"),
    ("/tmp/\u65e5\u672c/x.whl", "file:///tmp/%E6%97%A5%E6%9C%AC/x.whl"),
    ("/tmp/\udcff/x.whl", "file:///tmp/%FF/x.whl"),
    ("/tmp/a\tb\nc\x7f.whl", "file:///tmp/a%09b%0Ac%7F.whl"),
    ("/tmp/:@=,;!$&()*[]\"<>\\|{}^`.whl", "file:///tmp/%3A%40%3D%2C%3B%21%24%26%28%29%2A%5B%5D%22%3C%3E%5C%7C%7B%7D%5E%60.whl"),
    ("/", "file:///"),
    ("/" + LONG_DIR + "/w.whl", "file:///" + LONG_DIR + "/w.whl"),
)


def oracle(path):
    return "file://" + quote_from_bytes(path.encode("utf-8", "surrogateescape"), safe="/")


class FileUriGoldenTest(unittest.TestCase):
    def test_each_golden_path_gives_the_hand_written_uri(self):
        for path, expected in GOLDEN:
            with self.subTest(path=path):
                self.assertEqual(file_uri(path), expected)

    def test_each_golden_path_agrees_with_an_independent_oracle(self):
        for path, _ in GOLDEN:
            with self.subTest(path=path):
                self.assertEqual(file_uri(path), oracle(path))

    def test_every_one_of_the_256_bytes_is_encoded_like_the_oracle(self):
        for value in range(1, 256):
            char = chr(value) if value < 0x80 else chr(0xDC00 + value)
            path = "/p" + char + "q"
            with self.subTest(byte=value):
                self.assertEqual(file_uri(path), oracle(path))
                self.assertEqual(unquote_to_bytes(file_uri(path)[len("file://"):]), path.encode("utf-8", "surrogateescape"))

    def test_the_hex_digits_of_an_escape_are_upper_case(self):
        self.assertEqual(file_uri("/\u00ff"), "file:///%C3%BF")
        self.assertEqual(file_uri("/\xfa"), "file:///%C3%BA")

    @unittest.skipUnless(sys.version_info < (3, 14), "PurePath.as_uri is deprecated from CPython 3.14")
    def test_before_cpython_3_14_it_equals_what_pathlib_returned(self):
        for path, _ in GOLDEN:
            with self.subTest(path=path):
                self.assertEqual(file_uri(path), PurePosixPath(path).as_uri())


class FileUriRefusalTest(unittest.TestCase):
    def test_a_path_that_is_not_an_absolute_nul_free_str_is_a_value_error(self):
        for bad in ("a/b.whl", "", "./x", "/tmp/a\x00b", b"/tmp/x.whl", None, 5, PurePosixPath("/tmp/x"), "\ud800"):
            with self.subTest(path=bad):
                with self.assertRaises(ValueError):
                    file_uri(bad)

    def test_a_str_subclass_instance_is_accepted_as_a_str(self):
        class Name(str):
            pass

        self.assertEqual(file_uri(Name("/tmp/x")), "file:///tmp/x")


def uses_as_uri(source):
    """Every place a source text mentions the name `as_uri`: attribute, name, import alias, definition, argument, keyword."""
    hits = []
    for node in ast.walk(ast.parse(source)):
        names = []
        if isinstance(node, ast.Attribute):
            names.append(node.attr)
        elif isinstance(node, ast.Name):
            names.append(node.id)
        elif isinstance(node, ast.alias):
            names.extend((node.name, node.asname))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(node.name)
        elif isinstance(node, ast.arg):
            names.append(node.arg)
        elif isinstance(node, ast.keyword):
            names.append(node.arg)
        hits.extend(name for name in names if name == "as_uri")
    return hits


def imported_roots(source):
    roots = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def python_sources():
    for tree in SCANNED_TREES:
        for dirpath, _, names in os.walk(os.path.join(REPO_ROOT, tree)):
            for name in sorted(names):
                if name.endswith(".py"):
                    yield os.path.join(dirpath, name)


class NoAsUriScanTest(unittest.TestCase):
    def test_the_scan_sees_each_way_of_naming_as_uri(self):
        for source in ("p.as_uri()", "as_uri(p)", "from x import as_uri", "import y as as_uri", "def as_uri(): pass",
                       "def f(as_uri): pass", "f(as_uri=1)", "class as_uri: pass"):
            with self.subTest(source=source):
                self.assertEqual(uses_as_uri(source), ["as_uri"])
        self.assertEqual(uses_as_uri("p.as_posix()\nuri = 1"), [])

    def test_the_scanned_trees_are_not_empty(self):
        self.assertGreater(len(list(python_sources())), 50)

    def test_no_file_under_installer_src_or_scripts_names_as_uri(self):
        for path in python_sources():
            with open(path, encoding="utf-8") as stream:
                hits = uses_as_uri(stream.read())
            with self.subTest(file=os.path.relpath(path, REPO_ROOT)):
                self.assertEqual(hits, [])

    def test_the_new_domain_module_imports_no_pathlib_os_urllib_or_sys(self):
        with open(FILEURI_MODULE, encoding="utf-8") as stream:
            roots = imported_roots(stream.read())

        self.assertEqual(roots & {"pathlib", "os", "urllib", "sys", "posixpath"}, set())


class StagedRequirementTest(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)

    def install(self):
        wheel, sha = self.ws.wheel("0.1.0")
        self.sha = sha
        self.wheel_name = os.path.basename(wheel)
        report = self.harness.install(self.ws.install_request(wheel, sha))
        self.assertEqual(report.result, "installed", report)
        return self.harness.runner.staging_seen["requirements"][0]

    def test_staging_the_wheel_raises_no_warning_of_any_category(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")

            line = self.install()

        self.assertIn(" @ file://", line)

    def test_the_line_keeps_its_pre_card_bytes(self):
        line = self.install()

        staged = line.split(" @ ", 1)[1].split(" --hash=", 1)[0]
        self.assertEqual(line, f"hermes-second-brain @ {staged} --hash=sha256:{self.sha}\n")
        self.assertTrue(staged.startswith("file://" + self.ws.root + "/tmp/"))
        self.assertTrue(staged.endswith("/wheel/" + self.wheel_name))
        self.assertEqual(staged, oracle(unquote_to_bytes(staged[len("file://"):]).decode("utf-8", "surrogateescape")))

    @unittest.skipUnless(sys.version_info < (3, 14), "PurePath.as_uri is deprecated from CPython 3.14")
    def test_before_cpython_3_14_the_line_is_exactly_what_the_pathlib_version_wrote(self):
        line = self.install()

        path = unquote_to_bytes(line.split(" @ file://", 1)[1].split(" --hash=", 1)[0]).decode("utf-8")
        self.assertEqual(line, f"hermes-second-brain @ {PurePosixPath(path).as_uri()} --hash=sha256:{self.sha}\n")

    def test_the_debris_reader_still_links_a_staging_directory_written_by_the_stage_path_to_its_version(self):
        line = self.install()

        self.assertEqual(self.linked_versions(line), (make_version_id("0.1.0", self.sha),))

    def test_the_debris_reader_links_a_line_whose_directories_need_percent_escapes(self):
        line = self.install()
        staged = file_uri(f"/r/odd dir/%/tmp/{TXN}/wheel/{self.wheel_name}")
        escaped = f"hermes-second-brain @ {staged} --hash=sha256:{self.sha}\n"

        self.assertIn("%20", escaped)
        self.assertEqual(self.linked_versions(escaped), (make_version_id("0.1.0", self.sha),))

    def linked_versions(self, requirement_line):
        staging = os.path.join(self.ws.root, "tmp", TXN)
        os.makedirs(staging)
        with open(os.path.join(staging, "requirements.txt"), "w", encoding="utf-8") as stream:
            stream.write(requirement_line)
        os.makedirs(os.path.join(self.ws.root, "versions", make_version_id("0.1.0", self.sha)), exist_ok=True)
        return find_debris(self.harness.fs, Layout(self.ws.root), None).version_dirs


if __name__ == "__main__":
    unittest.main()
