"""Static safety rules over provenance/ (contract 3.3): no network, no subprocess, no dynamic code, writes only in output.py.

The scanner is a function of source text so that the negative tests can prove every forbidden construct is caught.
Forbidden words are assembled from fragments so that this file does not hold a literal offence.
"""

import ast
import os
import unittest

from sbprovenance import PROVENANCE_DIR

FORBIDDEN_MODULES = (
    "socket ssl http urllib ftplib smtplib telnetlib xmlrpc subprocess multiprocessing ctypes pickle marshal shelve runpy"
).split()
FORBIDDEN_NAMES = ("ev" + "al", "ex" + "ec", "comp" + "ile", "__imp" + "ort__")
OS_FORBIDDEN_EXACT = ("sys" + "tem", "po" + "pen")
OS_FORBIDDEN_PREFIX = ("ex" + "ec", "spa" + "wn")
MUTATING_OS = (
    "remove unlink rmdir removedirs rename renames replace mkdir makedirs symlink link chmod chown utime trunc@@ate "
    "mkfifo mknod ftrunc@@ate write writev sendfile fchmod fchown lchown chflags putenv"
).replace("@@", "").split()
MUTATING_SHUTIL_OR_TEMP = ("shutil", "tempfile")
WRITE_FLAGS = ("WRONLY", "RDWR", "CREAT", "APPEND", "TRUNC", "EXCL")
WRITER_MODULE = "output.py"


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _mode_of_open(call):
    mode = None
    if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant):
        mode = call.args[1].value
    for keyword in call.keywords:
        if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
            mode = keyword.value.value
    return mode


def scan_source(source, filename="module.py"):
    """Return a sorted list of 'line: message' offences found in the source text."""
    tree = ast.parse(source)
    offences = []
    writer = os.path.basename(filename) == WRITER_MODULE

    def add(node, message):
        offences.append("%d: %s" % (node.lineno, message))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_MODULES:
                    add(node, "import of " + alias.name)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in FORBIDDEN_MODULES:
                add(node, "import from " + str(node.module))
            for alias in node.names:
                if root == "os" and (alias.name in OS_FORBIDDEN_EXACT or alias.name.startswith(OS_FORBIDDEN_PREFIX)):
                    add(node, "os." + alias.name + " imported")
                if root == "importlib" and alias.name == "import_module":
                    add(node, "import_module imported")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES:
                add(node, "name " + node.id)
        elif isinstance(node, ast.Call):
            dotted = _dotted(node.func)
            if isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                base = _dotted(node.func.value)
                if base == "os" and (attr in OS_FORBIDDEN_EXACT or attr.startswith(OS_FORBIDDEN_PREFIX)):
                    add(node, "call os." + attr)
                if attr in ("ev" + "al", "ex" + "ec", "__imp" + "ort__") or (base == "builtins" and attr in FORBIDDEN_NAMES):
                    add(node, "call ." + attr)
                if attr == "import_module":
                    add(node, "call import_module")
                if not writer:
                    if base == "os" and attr in MUTATING_OS:
                        add(node, "mutating call os." + attr + " outside " + WRITER_MODULE)
                    if base in MUTATING_SHUTIL_OR_TEMP:
                        add(node, "call " + str(dotted) + " outside " + WRITER_MODULE)
                    if base == "os" and attr == "open":
                        flags = {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
                        if any(any(w in f for w in WRITE_FLAGS) for f in flags):
                            add(node, "os.open with write flags outside " + WRITER_MODULE)
            elif isinstance(node.func, ast.Name) and node.func.id == "open" and not writer:
                mode = _mode_of_open(node)
                if isinstance(mode, str) and any(c in mode for c in "wax+"):
                    add(node, "open() for writing outside " + WRITER_MODULE)
    return sorted(set(offences))


def provenance_sources():
    found = {}
    for directory, directories, files in os.walk(PROVENANCE_DIR):
        directories.sort()
        for name in sorted(files):
            if name.endswith(".py"):
                path = os.path.join(directory, name)
                with open(path, encoding="utf-8") as handle:
                    found[os.path.relpath(path, PROVENANCE_DIR)] = handle.read()
    return found


class ProvenanceTreeIsCleanTests(unittest.TestCase):
    def test_scan_is_not_vacuous(self):
        sources = provenance_sources()
        names = {os.path.basename(p) for p in sources}
        for required in ("__init__.py", "__main__.py", "cli.py", "limits.py", "walk.py", "kinds.py", "output.py", "manifest.py"):
            self.assertIn(required, names)
        self.assertTrue(all(p.startswith("sb_provenance" + os.sep) for p in sources), sorted(sources))

    def test_no_forbidden_import_or_call_anywhere(self):
        problems = {}
        for path, source in provenance_sources().items():
            found = scan_source(source, path)
            if found:
                problems[path] = found
        self.assertEqual(problems, {})

    def test_only_the_output_module_mutates_the_file_system(self):
        for path, source in provenance_sources().items():
            if os.path.basename(path) != WRITER_MODULE:
                self.assertEqual([x for x in scan_source(source, path) if "outside" in x], [], path)
        self.assertTrue(any(os.path.basename(p) == WRITER_MODULE for p in provenance_sources()))


class ScannerCatchesEveryConstructTests(unittest.TestCase):
    def test_every_forbidden_module_is_caught_in_all_import_forms(self):
        for module in FORBIDDEN_MODULES:
            for source in ("import %s\n" % module, "import %s.sub\n" % module, "from %s import x\n" % module,
                           "from %s.sub import x\n" % module, "import os, %s\n" % module,
                           "def f():\n    import %s\n" % module):
                self.assertTrue(scan_source(source), source)

    def test_allowed_imports_are_not_flagged(self):
        for source in ("import os\nimport re\nimport json\nimport hashlib\nfrom importlib import metadata\n",
                       "import urlparse_like\nimport sockets_helper\n"):
            self.assertEqual(scan_source(source), [], source)

    def test_os_calls_are_caught(self):
        for name in OS_FORBIDDEN_EXACT + ("ex" + "ecv", "ex" + "eclp", "spa" + "wnl", "spa" + "wnvp", "ex" + "ecve"):
            self.assertTrue(scan_source("import os\nos.%s('x')\n" % name), name)
            self.assertTrue(scan_source("from os import %s\n" % name), name)

    def test_dynamic_code_is_caught(self):
        for name in FORBIDDEN_NAMES:
            self.assertTrue(scan_source("%s('x')\n" % name), name)
            self.assertTrue(scan_source("alias = %s\n" % name), name)
            self.assertTrue(scan_source("import builtins\nbuiltins.%s('x')\n" % name), name)

    def test_import_module_is_caught_but_re_compile_is_fine(self):
        self.assertTrue(scan_source("import importlib\nimportlib.import_module('x')\n"))
        self.assertTrue(scan_source("from importlib import import_module\n"))
        self.assertEqual(scan_source("import re\nPATTERN = re.comp" + "ile('x')\n"), [])

    def test_writes_outside_the_output_module_are_caught(self):
        for source in ("open('x', 'w')\n", "open('x', mode='wb')\n", "open('x', 'a')\n", "open('x', 'r+')\n",
                       "import os\nos.remove('x')\n", "import os\nos.mkdir('x')\n", "import os\nos.replace('a', 'b')\n",
                       "import os\nos.rename('a', 'b')\n", "import os\nos.chmod('x', 0)\n", "import os\nos.utime('x')\n",
                       "import shutil\nshutil.copy('a', 'b')\n", "import tempfile\ntempfile.mkstemp()\n",
                       "import os\nos.open('x', os.O_WRONLY)\n", "import os\nos.open('x', os.O_RDONLY | os.O_CREAT)\n"):
            self.assertTrue(scan_source(source, "walk.py"), source)
            self.assertEqual(scan_source(source, WRITER_MODULE), [], source)  # the one module that may write

    def test_reads_are_not_flagged(self):
        for source in ("open('x', 'rb')\n", "open('x')\n", "import os\nos.open('x', os.O_RDONLY)\n",
                       "import os\nos.scandir('.')\nos.lstat('x')\nos.readlink('x')\nos.path.realpath('x')\n"):
            self.assertEqual(scan_source(source, "walk.py"), [], source)

    def test_offence_inside_nested_function_and_class_is_caught(self):
        source = "class A:\n    def f(self):\n        def g():\n            return %s('1')\n        return g\n" % FORBIDDEN_NAMES[0]
        self.assertEqual(len(scan_source(source)), 1)

    def test_scanner_reports_line_numbers(self):
        source = "x = 1\n\nimport %s\n" % FORBIDDEN_MODULES[0]
        self.assertTrue(scan_source(source)[0].startswith("3:"))


if __name__ == "__main__":
    unittest.main()
