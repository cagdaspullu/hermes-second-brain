"""AST scanner enforcing the layer rules of AD-1 (docs/ARCHITECTURE_DECISIONS.md)."""

import ast
import os
import sys

PACKAGE = "hermes_second_brain"
DOMAIN_PACKAGE = f"{PACKAGE}.domain"
USECASES_PACKAGE = f"{PACKAGE}.usecases"
ADAPTERS_PACKAGE = f"{PACKAGE}.adapters"
CLI_MODULE = f"{PACKAGE}.cli"
COMPOSITION_MODULE = f"{PACKAGE}.composition"

PURE_STDLIB_MODULES = (
    "__future__",
    "collections",
    "collections.abc",
    "dataclasses",
    "enum",
    "functools",
    "hashlib",
    "itertools",
    "math",
    "re",
    "typing",
    "unicodedata",
    "pathlib.PurePosixPath",
)

# Stdlib modules the P1.6 capability scan forbids everywhere, adapters included.
CAPABILITY_FORBIDDEN_STDLIB = ("socket", "urllib", "http", "ftplib", "smtplib", "subprocess", "ctypes", "xmlrpc")

CLI_ALLOWED_MODULES = ("argparse", "sys", COMPOSITION_MODULE, DOMAIN_PACKAGE, USECASES_PACKAGE)

INNER_LAYERS = ("domain", "usecases")
BANNED_BUILTIN_CALLS = ("open", "print", "input", "exec", "eval", "compile", "__import__")

# AD-1: only the single adapter connection helper (module name chosen by P1.1b, used by P1.4b)
# and the legacy in-memory probe may call sqlite3.connect.
SQLITE_CONNECT_ALLOWED_MODULES = (f"{ADAPTERS_PACKAGE}.sqlite_connection", f"{PACKAGE}.sqlite_fts5")

# `from <module> import name` is judged per imported name for these modules.
MODULES_JUDGED_PER_NAME = (PACKAGE, "pathlib")


class _RelativeImportOutsidePackage(Exception):
    pass


def _is_within(module, package):
    return module == package or module.startswith(package + ".")


def _is_within_any(module, packages):
    return any(_is_within(module, package) for package in packages)


def _is_ordinary_stdlib(module):
    return module.split(".")[0] in sys.stdlib_module_names and not _is_within_any(module, CAPABILITY_FORBIDDEN_STDLIB)


def _allowed_in_domain(module):
    return _is_within(module, DOMAIN_PACKAGE) or _is_within_any(module, PURE_STDLIB_MODULES)


def _allowed_in_usecases(module):
    return _allowed_in_domain(module) or _is_within(module, USECASES_PACKAGE)


def _allowed_in_adapters(module):
    own_or_inner = _is_within_any(module, (DOMAIN_PACKAGE, USECASES_PACKAGE, ADAPTERS_PACKAGE))
    return own_or_inner or _is_ordinary_stdlib(module)


def _allowed_in_outer_module(module):
    return not _is_within(module, ADAPTERS_PACKAGE)


def _allowed_in_cli(module):
    return _is_within_any(module, CLI_ALLOWED_MODULES)


IMPORT_RULES_BY_LAYER = {
    "domain": _allowed_in_domain,
    "usecases": _allowed_in_usecases,
    "adapters": _allowed_in_adapters,
    "cli": _allowed_in_cli,
    "outer": _allowed_in_outer_module,
}


def _layer_of(module_name):
    if _is_within(module_name, DOMAIN_PACKAGE):
        return "domain"
    if _is_within(module_name, USECASES_PACKAGE):
        return "usecases"
    if _is_within(module_name, ADAPTERS_PACKAGE):
        return "adapters"
    if module_name == CLI_MODULE:
        return "cli"
    if module_name == COMPOSITION_MODULE or not _is_within(module_name, PACKAGE):
        return None
    return "outer"


def _containing_package(module_name, is_package):
    return module_name if is_package else module_name.rpartition(".")[0]


def _resolve_from_module(node, module_name, is_package):
    if node.level == 0:
        return node.module
    parts = _containing_package(module_name, is_package).split(".")
    kept = len(parts) - (node.level - 1)
    if kept < 1:
        raise _RelativeImportOutsidePackage
    return ".".join(parts[:kept] + ([node.module] if node.module else []))


def _imported_targets(node, module_name, is_package):
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    base = _resolve_from_module(node, module_name, is_package)
    if base in MODULES_JUDGED_PER_NAME:
        return [f"{base}.{alias.name}" for alias in node.names]
    return [base]


def _import_violations(tree, module_name, is_package, layer):
    is_allowed = IMPORT_RULES_BY_LAYER[layer]
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        try:
            targets = _imported_targets(node, module_name, is_package)
        except _RelativeImportOutsidePackage:
            violations.append(f"{module_name}:{node.lineno}: relative import reaches outside the package")
            continue
        for target in targets:
            if not is_allowed(target):
                violations.append(f"{module_name}:{node.lineno}: import of '{target}' is not allowed in {layer}")
    return violations


def _banned_call_violations(tree, module_name):
    return [
        f"{module_name}:{node.lineno}: call to '{node.func.id}' is not allowed in the inner layers"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in BANNED_BUILTIN_CALLS
    ]


def _names_bound_by_sqlite3_imports(tree):
    module_names, connect_names = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            module_names.update(alias.asname or alias.name for alias in node.names if alias.name == "sqlite3")
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "sqlite3":
            connect_names.update(alias.asname or alias.name for alias in node.names if alias.name == "connect")
    return module_names, connect_names


def _is_sqlite3_connect_call(node, module_names, connect_names):
    if not isinstance(node, ast.Call):
        return False
    function = node.func
    if isinstance(function, ast.Name):
        return function.id in connect_names
    return (
        isinstance(function, ast.Attribute)
        and function.attr == "connect"
        and isinstance(function.value, ast.Name)
        and function.value.id in module_names
    )


def _sqlite_connect_violations(tree, module_name):
    if module_name in SQLITE_CONNECT_ALLOWED_MODULES:
        return []
    module_names, connect_names = _names_bound_by_sqlite3_imports(tree)
    return [
        f"{module_name}:{node.lineno}: call to sqlite3.connect is only allowed in the connection helper"
        for node in ast.walk(tree)
        if _is_sqlite3_connect_call(node, module_names, connect_names)
    ]


def scan_module(source, module_name, is_package=False):
    """Return one message per rule violation found in `source`, an empty list if it is clean."""
    tree = ast.parse(source)
    layer = _layer_of(module_name)
    violations = []
    if layer is not None:
        violations += _import_violations(tree, module_name, is_package, layer)
    if layer in INNER_LAYERS:
        violations += _banned_call_violations(tree, module_name)
    return violations + _sqlite_connect_violations(tree, module_name)


def _module_files(package_root):
    for directory, subdirectories, files in os.walk(package_root):
        subdirectories[:] = sorted(name for name in subdirectories if name != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(directory, name)


def _module_name_of(path, package_root):
    relative = os.path.relpath(path, package_root)[: -len(".py")]
    parts = [os.path.basename(os.path.normpath(package_root))] + relative.split(os.sep)
    is_package = parts[-1] == "__init__"
    return ".".join(parts[:-1] if is_package else parts), is_package


def scan_source_tree(package_root):
    """Scan every module below `package_root` (the directory of the top-level package)."""
    violations = []
    for path in _module_files(package_root):
        module_name, is_package = _module_name_of(path, package_root)
        with open(path, encoding="utf-8") as module_file:
            source = module_file.read()
        violations += scan_module(source, module_name, is_package)
    return violations
