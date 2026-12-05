"""AST scan of source text for capabilities a read-only retrieval tool must not have (AD-8).

It reports where code could touch the network, start processes, load native code, change the
filesystem or write a database. The tests compare the findings of src/ with an explicit allow-list.
Every rule looks at references as well as calls (a default argument such as replace_file=os.replace
is a capability), resolves import aliases, and treats anything it cannot prove read-only as a finding.
"""

import ast
import os
import re
from dataclasses import dataclass

from architecture_scan import CAPABILITY_FORBIDDEN_STDLIB

OS_CHANGE_FUNCTIONS = frozenset({
    "replace", "remove", "unlink", "rename", "renames", "rmdir", "removedirs", "mkdir", "makedirs", "truncate",
    "ftruncate", "chmod", "fchmod", "lchmod", "chown", "fchown", "lchown", "link", "symlink", "utime", "mkfifo",
    "mknod", "write", "pwrite", "writev", "sendfile", "popen", "system",
})
OS_WRITE_FLAGS = frozenset({"O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"})
PATH_CHANGE_METHODS = frozenset({
    "write_text", "write_bytes", "unlink", "mkdir", "touch", "rmdir", "rename", "symlink_to", "hardlink_to", "chmod",
})
TEMPFILE_CREATORS = frozenset({
    "mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile", "TemporaryDirectory",
})
WRITE_MODE_CHARACTERS = "wax+"
READ_ONLY_KEYWORD = "read_only"
CONNECTION_HELPER = "open_database"
MODULE_LEVEL = "<module>"
_SQL_WRITE = re.compile(
    r"^\s*(insert\s+(or\s+\w+\s+)?into\b|create\s+(virtual\s+|temp\w*\s+|unique\s+)*(table|index|trigger|view)\b"
    + "|dr" + r"op\s+(table|index|trigger|view)\b|dele" + r"te\s+from\b|update\s+\S+\s+set\b|al" + r"ter\s+table\b"
    + r"|replace\s+into\b|vacuum\b|attach\b)",
    re.IGNORECASE,
)
_JOURNAL_MODE = "journal_mode"


@dataclass(frozen=True)
class Finding:
    module: str
    function: str
    rule: str
    line: int


def _top_level_name(dotted):
    return dotted.split(".")[0]


def _docstring_nodes(tree):
    nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                nodes.add(id(first.value))
    return nodes


def _module_aliases(tree):
    """Local name -> imported top-level module, for 'import x' and 'import x as y'."""
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or _top_level_name(alias.name)] = _top_level_name(alias.name)
    return aliases


def _names_imported_from_os(tree):
    """Local name -> attribute of os, for 'from os import x as y'."""
    return {
        alias.asname or alias.name: alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "os"
        for alias in node.names
    }


def _is_write_mode(call, mode_position):
    mode = call.args[mode_position] if len(call.args) > mode_position else None
    for keyword in call.keywords:
        if keyword.arg == "mode":
            mode = keyword.value
    if mode is None:
        return False
    if isinstance(mode, ast.Constant) and isinstance(mode.value, str):
        return any(letter in mode.value for letter in WRITE_MODE_CHARACTERS)
    return True  # not provably read-only


def _is_read_only_true(call):
    return any(
        keyword.arg == READ_ONLY_KEYWORD and isinstance(keyword.value, ast.Constant) and keyword.value.value is True
        for keyword in call.keywords
    )


class _Scanner(ast.NodeVisitor):
    def __init__(self, module_name, tree):
        self._module = module_name
        self._scopes = []
        self._docstrings = _docstring_nodes(tree)
        self._modules = _module_aliases(tree)
        self._from_os = _names_imported_from_os(tree)
        self.findings = []

    def _report(self, node, rule):
        function = ".".join(self._scopes) or MODULE_LEVEL
        self.findings.append(Finding(self._module, function, rule, node.lineno))

    def _module_of(self, node):
        return self._modules.get(node.id) if isinstance(node, ast.Name) else None

    def _enter_scope(self, node):
        self._scopes.append(node.name)
        self.generic_visit(node)
        self._scopes.pop()

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = _enter_scope

    def visit_Import(self, node):
        for alias in node.names:
            self._check_imported_module(node, _top_level_name(alias.name))

    def visit_ImportFrom(self, node):
        if node.level == 0 and node.module:
            self._check_imported_module(node, _top_level_name(node.module))

    def _check_imported_module(self, node, top_level):
        if top_level in CAPABILITY_FORBIDDEN_STDLIB or top_level == "shutil":
            self._report(node, f"import:{top_level}")

    def visit_Name(self, node):
        origin = self._from_os.get(node.id)
        if isinstance(node.ctx, ast.Load) and origin is not None:
            self._report_os_attribute(node, origin)

    def visit_Attribute(self, node):
        module = self._module_of(node.value)
        if module == "os":
            self._report_os_attribute(node, node.attr)
        elif module == "tempfile" and node.attr in TEMPFILE_CREATORS:
            self._report(node, f"tempfile.{node.attr}")
        elif module is None and node.attr in PATH_CHANGE_METHODS:
            self._report(node, f"path-method:{node.attr}")
        self.generic_visit(node)

    def _report_os_attribute(self, node, attribute):
        if attribute in OS_CHANGE_FUNCTIONS:
            self._report(node, f"os.{attribute}")
        elif attribute in OS_WRITE_FLAGS:
            self._report(node, "os.open-write-flag")

    def visit_Constant(self, node):
        if not isinstance(node.value, str) or id(node) in self._docstrings:
            return
        if node.value in OS_WRITE_FLAGS:
            self._report(node, "os.open-write-flag")
        elif _SQL_WRITE.match(node.value) or _JOURNAL_MODE in node.value:
            self._report(node, "sql-write")

    def visit_Call(self, node):
        function = node.func
        if self._is_dynamic_import(function):
            self._report(node, "dynamic-import")
        elif self._is_getattr_on_os(node):
            self._report_getattr_on_os(node)
        elif self._opens_with_unproven_read_only_mode(function, node):
            self._report(node, "open-write")
        elif self._calls_writable_connection_helper(function, node):
            self._report(node, "writable-database")
        self.generic_visit(node)

    @staticmethod
    def _is_dynamic_import(function):
        named_import = isinstance(function, ast.Name) and function.id == "__import__"
        return named_import or (isinstance(function, ast.Attribute) and function.attr == "import_module")

    def _is_getattr_on_os(self, node):
        function = node.func
        return isinstance(function, ast.Name) and function.id == "getattr" and bool(node.args) and self._module_of(node.args[0]) == "os"

    def _report_getattr_on_os(self, node):
        name = node.args[1] if len(node.args) > 1 else None
        if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
            self._report(node, "dynamic-os-attribute")
        elif name.value in OS_CHANGE_FUNCTIONS:
            self._report(node, f"os.{name.value}")
        elif name.value in OS_WRITE_FLAGS:
            self._report(node, "os.open-write-flag")

    def _opens_with_unproven_read_only_mode(self, function, node):
        if isinstance(function, ast.Name) and function.id == "open":
            return _is_write_mode(node, 1)
        if isinstance(function, ast.Attribute):
            module = self._module_of(function.value)
            if (module, function.attr) in {("io", "open"), ("codecs", "open"), ("os", "fdopen")}:
                return _is_write_mode(node, 1)
        return False

    @staticmethod
    def _calls_writable_connection_helper(function, node):
        name = function.id if isinstance(function, ast.Name) else getattr(function, "attr", None)
        return name == CONNECTION_HELPER and not _is_read_only_true(node)


def scan_capabilities(source, module_name):
    """Every capability finding in the source text, in source order."""
    tree = ast.parse(source)
    scanner = _Scanner(module_name, tree)
    scanner.visit(tree)
    return sorted(scanner.findings, key=lambda finding: finding.line)


def _python_files(package_root):
    for directory, subdirectories, files in os.walk(package_root):
        subdirectories[:] = sorted(name for name in subdirectories if name != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(directory, name)


def _module_name(path, package_root):
    relative = os.path.relpath(path, package_root)[: -len(".py")].split(os.sep)
    parts = [os.path.basename(os.path.normpath(package_root))] + relative
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def scan_package_capabilities(package_root):
    """Scan every module below package_root (the directory of the top-level package).

    Returns (module names scanned, findings), so a caller can tell a clean tree from an empty scan.
    """
    modules, findings = [], []
    for path in _python_files(package_root):
        module = _module_name(path, package_root)
        with open(path, encoding="utf-8") as handle:
            findings += scan_capabilities(handle.read(), module)
        modules.append(module)
    return modules, findings
