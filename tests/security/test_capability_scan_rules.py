"""The capability scanner is TDD'd with synthetic offending sources (so it cannot pass vacuously)."""

import unittest

from .capability_scan import scan_capabilities


def rules_in(source, module="hermes_second_brain.adapters.sample"):
    return sorted(finding.rule for finding in scan_capabilities(source, module))


class ForbiddenImportsTest(unittest.TestCase):
    def test_every_forbidden_stdlib_module_is_found_in_all_import_forms(self):
        for name in ("socket", "urllib", "http", "ftplib", "smtplib", "subprocess", "ctypes", "xmlrpc"):
            for source in (f"import {name}", f"import {name}.sub", f"from {name} import thing", f"from {name}.sub import thing"):
                with self.subTest(source=source):
                    self.assertEqual(rules_in(source), [f"import:{name}"])

    def test_shutil_imports_are_write_capable(self):
        self.assertEqual(rules_in("import shutil"), ["import:shutil"])
        self.assertEqual(rules_in("from shutil import rmtree"), ["import:shutil"])

    def test_dynamic_imports_are_found(self):
        self.assertEqual(rules_in("__import__('socket')"), ["dynamic-import"])
        self.assertEqual(rules_in("import importlib\nimportlib.import_module(name)"), ["dynamic-import"])

    def test_harmless_imports_are_clean(self):
        self.assertEqual(rules_in("import os\nimport sqlite3\nimport json\nfrom pathlib import PurePosixPath"), [])


class FilesystemChangeTest(unittest.TestCase):
    def test_calls_of_os_change_functions_are_found(self):
        names = ("replace", "remove", "unlink", "rename", "rmdir", "mkdir", "makedirs", "truncate", "chmod", "chown", "link", "symlink", "utime", "mkfifo")
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(rules_in(f"import os\nos.{name}(path)"), [f"os.{name}"])

    def test_a_bare_reference_is_found_not_only_a_call(self):
        source = "import os\nclass B:\n    def __init__(self, replace_file=os.replace):\n        self.f = replace_file"

        self.assertEqual(rules_in(source), ["os.replace"])

    def test_aliases_and_from_imports_are_resolved(self):
        self.assertEqual(rules_in("import os as o\no.remove(p)"), ["os.remove"])
        self.assertEqual(rules_in("from os import remove as rm\nrm(p)"), ["os.remove"])
        self.assertEqual(rules_in("from os import remove\nx = remove"), ["os.remove"])

    def test_reading_functions_of_os_are_clean(self):
        source = "import os\nos.scandir(p)\nos.lstat(p)\nos.fstat(1)\nos.read(1, 2)\nos.close(1)\nos.access(p, 4)\nos.statvfs(p)"

        self.assertEqual(rules_in(source), [])

    def test_getattr_on_os_is_found_when_dynamic_or_a_change_function(self):
        self.assertEqual(rules_in("import os\ngetattr(os, name)"), ["dynamic-os-attribute"])
        self.assertEqual(rules_in("import os\ngetattr(os, 'remove')"), ["os.remove"])
        self.assertEqual(rules_in("import os\ngetattr(os, 'O_RDONLY')"), [])

    def test_path_object_change_methods_are_found(self):
        methods = ("write_text", "write_bytes", "unlink", "mkdir", "touch", "rmdir", "rename", "symlink_to", "hardlink_to", "chmod")
        for method in methods:
            with self.subTest(method=method):
                self.assertEqual(rules_in(f"def f(p):\n    p.{method}()"), [f"path-method:{method}"])

    def test_string_replace_is_not_a_filesystem_change(self):
        self.assertEqual(rules_in("def f(s):\n    return s.replace('a', 'b')"), [])

    def test_tempfile_creators_are_found(self):
        self.assertEqual(rules_in("import tempfile\ntempfile.mkstemp()"), ["tempfile.mkstemp"])
        self.assertEqual(rules_in("import tempfile\ntempfile.TemporaryDirectory()"), ["tempfile.TemporaryDirectory"])


class OpenModeTest(unittest.TestCase):
    def test_write_modes_are_found_for_every_opener(self):
        calls = ("open(p, 'w')", "open(p, 'a')", "open(p, 'x')", "open(p, 'r+')", "open(p, mode='wb')", "io.open(p, 'w')", "os.fdopen(fd, 'wb')", "codecs.open(p, 'w')")
        for call in calls:
            with self.subTest(call=call):
                self.assertEqual(rules_in(f"import io, os, codecs\n{call}"), ["open-write"])

    def test_a_mode_that_is_not_a_constant_cannot_be_proven_read_only(self):
        self.assertEqual(rules_in("open(p, mode)"), ["open-write"])

    def test_read_modes_and_default_mode_are_clean(self):
        self.assertEqual(rules_in("import os\nopen(p)\nopen(p, 'rb')\nopen(p, mode='r')\nos.fdopen(fd, 'rb')"), [])

    def test_write_flags_for_os_open_are_found(self):
        for name in ("O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"):
            with self.subTest(flag=name):
                self.assertEqual(rules_in(f"import os\nos.open(p, os.{name})"), ["os.open-write-flag"])
                self.assertEqual(rules_in(f"names = ['{name}']"), ["os.open-write-flag"])

    def test_read_only_os_open_flags_are_clean(self):
        self.assertEqual(rules_in("import os\nos.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)"), [])


# SQL verbs are assembled from two halves only to keep this file free of literal destructive statements.
_WRITE_STATEMENTS = (
    "INSERT INTO t VALUES (1)", "  create table t(a)", "DR" + "OP TABLE t", "dele" + "te from t", "UPDATE t SET a=1",
    "AL" + "TER TABLE t ADD b", "REPLACE INTO t VALUES (1)", "VACUUM", "ATTACH DATABASE 'x' AS y", "PRAGMA journal_mode=WAL",
)


class SqliteTest(unittest.TestCase):
    def test_a_writable_connection_helper_call_is_found(self):
        self.assertEqual(rules_in("with open_database(path) as c:\n    pass"), ["writable-database"])
        self.assertEqual(rules_in("with open_database(path, read_only=False) as c:\n    pass"), ["writable-database"])
        self.assertEqual(rules_in("with open_database(path, read_only=flag) as c:\n    pass"), ["writable-database"])

    def test_a_read_only_connection_helper_call_is_clean(self):
        self.assertEqual(rules_in("with open_database(path, read_only=True) as c:\n    pass"), [])

    def test_write_statements_are_found(self):
        for statement in _WRITE_STATEMENTS:
            with self.subTest(statement=statement):
                self.assertEqual(rules_in(f"c.execute({statement!r})"), ["sql-write"])

    def test_read_statements_and_pragmas_are_clean(self):
        self.assertEqual(rules_in("c.execute('SELECT 1')\nc.execute('PRAGMA query_only=ON')\nc.execute('PRAGMA integrity_check')"), [])


class FindingsCarryTheirLocationTest(unittest.TestCase):
    def test_a_finding_names_module_function_and_line(self):
        found = scan_capabilities("import os\n\nclass A:\n    def run(self):\n        os.remove(p)\n", "m")

        self.assertEqual([(f.module, f.function, f.rule, f.line) for f in found], [("m", "A.run", "os.remove", 5)])

    def test_module_level_findings_have_the_module_as_function(self):
        self.assertEqual([f.function for f in scan_capabilities("import socket", "m")], ["<module>"])


if __name__ == "__main__":
    unittest.main()
