"""Scan support for processing/sb_processing: the P1 capability scan plus the rules P1 does not need.

The P1 scan (tests/security/capability_scan.py) is reused unchanged: its rule set and its package walk work for any
package root. It does not look at fcntl locking or at sqlite3.connect, which decision D1 of P3.1-4b counts as
write-capable, so a small AST pass adds them with the same Finding shape (module, function, rule, line).
Standard library only; nothing here imports or runs the code it scans.
"""

import ast
import os

from security.capability_scan import MODULE_LEVEL, Finding, scan_capabilities

PROCESSING_DIRECTORY = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "processing")
PACKAGE_NAME = "sb_processing"
PACKAGE_ROOT = os.path.join(PROCESSING_DIRECTORY, PACKAGE_NAME)
# module -> attributes that lock, sync-control or open a database: write-capable although they are not os calls
EXTRA_CAPABILITIES = {
    "fcntl": frozenset({"flock", "lockf", "fcntl", "ioctl"}),
    "sqlite3": frozenset({"connect"}),
}


def _top_level(dotted):
    return dotted.split(".")[0]


def module_aliases(tree):
    """Local name -> imported top-level module, for 'import x' and 'import x as y'."""
    return {
        (alias.asname or _top_level(alias.name)): _top_level(alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }


class _ExtraCapabilityScanner(ast.NodeVisitor):
    def __init__(self, module_name, tree):
        self._module = module_name
        self._scopes = []
        self._aliases = module_aliases(tree)
        self.findings = []

    def _report(self, node, rule):
        self.findings.append(Finding(self._module, ".".join(self._scopes) or MODULE_LEVEL, rule, node.lineno))

    def _enter_scope(self, node):
        self._scopes.append(node.name)
        self.generic_visit(node)
        self._scopes.pop()

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = _enter_scope

    def _module_of(self, node):
        return self._aliases.get(node.id) if isinstance(node, ast.Name) else None

    def _check_attribute(self, node, module, attribute):
        if attribute in EXTRA_CAPABILITIES[module]:
            self._report(node, f"{module}.{attribute}")

    def visit_Attribute(self, node):
        module = self._module_of(node.value)
        if module in EXTRA_CAPABILITIES:
            self._check_attribute(node, module, node.attr)
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        if node.level == 0 and node.module in EXTRA_CAPABILITIES:
            for alias in node.names:  # the import alone is reported, whether or not the name is called
                self._check_attribute(node, node.module, alias.name)

    def visit_Call(self, node):
        function = node.func
        if isinstance(function, ast.Name) and function.id == "getattr" and node.args and self._module_of(node.args[0]) in EXTRA_CAPABILITIES:
            self._report_getattr(node, self._module_of(node.args[0]))
        self.generic_visit(node)

    def _report_getattr(self, node, module):
        name = node.args[1] if len(node.args) > 1 else None
        if isinstance(name, ast.Constant) and isinstance(name.value, str):
            self._check_attribute(node, module, name.value)
        else:
            self._report(node, f"dynamic-{module}-attribute")


def scan_source_text(source, module_name):
    """Every capability finding of the source text (P1 rules plus fcntl and sqlite3.connect), in source order."""
    tree = ast.parse(source)
    extra = _ExtraCapabilityScanner(module_name, tree)
    extra.visit(tree)
    return sorted(scan_capabilities(source, module_name) + extra.findings, key=lambda finding: finding.line)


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


def package_sources(package_root=PACKAGE_ROOT):
    """(module name, source text) of every module below the package root, sorted by path."""
    sources = []
    for path in _python_files(package_root):
        with open(path, encoding="utf-8") as handle:
            sources.append((_module_name(path, package_root), handle.read()))
    return sources


def scan_package(package_root=PACKAGE_ROOT):
    """(module names scanned, findings): a caller can tell a clean tree from an empty scan."""
    sources = package_sources(package_root)
    findings = [finding for module, source in sources for finding in scan_source_text(source, module)]
    return [module for module, _ in sources], findings
