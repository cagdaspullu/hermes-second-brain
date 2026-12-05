"""Layer rules of the processing package (P3.1, AD-1 applied to `sb_processing`).

An AST scan over `processing/sb_processing`. The scanner is a pure function over source text, so it is proven
with synthetic offending sources (one per rule) before it is trusted on the real tree. The directories
`usecases/` and `adapters/` do not have to exist yet. Standard library only.
"""

import ast
import os
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACKAGE_ROOT = os.path.join(REPO_ROOT, "processing", "sb_processing")

PACKAGE = "sb_processing"
DOMAIN = f"{PACKAGE}.domain"
USECASES = f"{PACKAGE}.usecases"
ADAPTERS = f"{PACKAGE}.adapters"
COMPOSITION = f"{PACKAGE}.composition"
P1 = "hermes_second_brain"
P1_DOMAIN = f"{P1}.domain"
P1_USECASES = f"{P1}.usecases"
P1_ADAPTERS = f"{P1}.adapters"
P1_CLI = f"{P1}.cli"
P1_COMPOSITION = f"{P1}.composition"

PURE_STDLIB = (
    "__future__",
    "collections",
    "collections.abc",
    "dataclasses",
    "enum",
    "functools",
    "hashlib",
    "itertools",
    "re",
    "typing",
    "unicodedata",
)
JSON_MODULE = "json"
JSON_ALLOWED_IN = f"{DOMAIN}.codec"
INNER_FORBIDDEN_STDLIB = (
    "os", "sys", "pathlib", "tempfile", "shutil", "fcntl", "sqlite3", "time", "datetime", "random",
    "subprocess", "socket", "urllib", "http", "ctypes", "importlib",
)  # fmt: skip
# Imported nowhere in the package: network-capable modules, process/foreign-code modules, the installer.
NEVER_IMPORTED = (
    "socket", "ssl", "socketserver", "asyncio", "urllib", "http", "ftplib", "smtplib", "poplib", "imaplib",
    "nntplib", "telnetlib", "xmlrpc", "webbrowser", "subprocess", "ctypes", "sb_installer",
)  # fmt: skip
BANNED_BUILTIN_CALLS = ("open", "print", "input", "exec", "eval", "compile", "__import__")
MODULES_JUDGED_PER_NAME = (PACKAGE, P1)
INNER_LAYERS = ("domain", "usecases")


class RelativeImportOutsidePackage(Exception):
    pass


def is_within(module, package):
    return module == package or module.startswith(package + ".")


def is_within_any(module, packages):
    return any(is_within(module, package) for package in packages)


def layer_of(module_name):
    for layer, package in (("domain", DOMAIN), ("usecases", USECASES), ("adapters", ADAPTERS)):
        if is_within(module_name, package):
            return layer
    if module_name == COMPOSITION:
        return "composition"
    return "root" if is_within(module_name, PACKAGE) else None


def allowed_in_domain(importer, target):
    own_json = target == JSON_MODULE and importer == JSON_ALLOWED_IN
    return own_json or is_within_any(target, (DOMAIN, P1_DOMAIN) + PURE_STDLIB)


def allowed_in_usecases(importer, target):
    return is_within_any(target, (DOMAIN, P1_DOMAIN, USECASES, P1_USECASES) + PURE_STDLIB)


def allowed_in_adapters(importer, target):
    return not is_within_any(target, (COMPOSITION, P1_ADAPTERS, P1_CLI, P1_COMPOSITION))


def allowed_in_composition(importer, target):
    return True


def allowed_in_root_module(importer, target):
    return not is_within_any(target, (ADAPTERS, P1_ADAPTERS))


IMPORT_RULES = {
    "domain": allowed_in_domain,
    "usecases": allowed_in_usecases,
    "adapters": allowed_in_adapters,
    "composition": allowed_in_composition,
    "root": allowed_in_root_module,
}


def containing_package(module_name, is_package):
    return module_name if is_package else module_name.rpartition(".")[0]


def resolve_base(node, module_name, is_package):
    if node.level == 0:
        return node.module
    parts = containing_package(module_name, is_package).split(".")
    kept = len(parts) - (node.level - 1)
    if kept < 1:
        raise RelativeImportOutsidePackage
    return ".".join(parts[:kept] + ([node.module] if node.module else []))


def imported_targets(node, module_name, is_package):
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    base = resolve_base(node, module_name, is_package)
    if base in MODULES_JUDGED_PER_NAME:
        return [f"{base}.{alias.name}" for alias in node.names]
    return [base]


def target_problem(module_name, layer, target):
    if is_within_any(target, NEVER_IMPORTED):
        return f"import of '{target}' is forbidden in the whole package"
    if not IMPORT_RULES[layer](module_name, target):
        return f"import of '{target}' is not allowed in {layer}"
    return None


def import_violations(tree, module_name, is_package, layer):
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        try:
            targets = imported_targets(node, module_name, is_package)
        except RelativeImportOutsidePackage:
            violations.append(f"{module_name}:{node.lineno}: relative import reaches outside the package")
            continue
        problems = (target_problem(module_name, layer, target) for target in targets)
        violations += [f"{module_name}:{node.lineno}: {problem}" for problem in problems if problem]
    return violations


def banned_call_violations(tree, module_name, layer):
    return [
        f"{module_name}:{node.lineno}: call to '{node.func.id}' is not allowed in {layer}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in BANNED_BUILTIN_CALLS
    ]


def scan_module(source, module_name, is_package=False):
    """One message per rule violation in `source`; an empty list when it is clean."""
    layer = layer_of(module_name)
    if layer is None:
        return []
    tree = ast.parse(source)
    violations = import_violations(tree, module_name, is_package, layer)
    if layer in INNER_LAYERS:
        violations += banned_call_violations(tree, module_name, layer)
    return violations


def module_files(package_root):
    for directory, subdirectories, files in os.walk(package_root):
        subdirectories[:] = sorted(name for name in subdirectories if name != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(directory, name)


def module_name_of(path, package_root):
    relative = os.path.relpath(path, package_root)[: -len(".py")]
    parts = [os.path.basename(os.path.normpath(package_root))] + relative.split(os.sep)
    is_package = parts[-1] == "__init__"
    return ".".join(parts[:-1] if is_package else parts), is_package


def scanned_modules(package_root):
    return [module_name_of(path, package_root) for path in module_files(package_root)]


def scan_tree(package_root):
    violations = []
    for path in module_files(package_root):
        module_name, is_package = module_name_of(path, package_root)
        with open(path, encoding="utf-8") as module_file:
            violations += scan_module(module_file.read(), module_name, is_package)
    return violations


# ---- the scanner proven on synthetic sources ---------------------------------------------------------------------

DOMAIN_MODULE = f"{DOMAIN}.fake"
CODEC_MODULE = f"{DOMAIN}.codec"
USECASES_MODULE = f"{USECASES}.fake"
ADAPTERS_MODULE = f"{ADAPTERS}.fake"
ROOT_MODULE = f"{PACKAGE}.other"

CLEAN_DOMAIN_SOURCE = """
from __future__ import annotations

import collections
import hashlib
import re
import unicodedata
from collections import abc
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from itertools import chain
from typing import Protocol

from hermes_second_brain.domain import errors
from hermes_second_brain.domain.scan import ScanEntry
from sb_processing.domain import state
from sb_processing.domain.errors import ProcessingError
from . import errors as sibling
from .state import NoteRecord
"""


def violations_of(source, module_name, is_package=False):
    return scan_module(source, module_name, is_package)


class DomainImportRuleTest(unittest.TestCase):
    def test_a_clean_domain_module_passes(self):
        self.assertEqual([], violations_of(CLEAN_DOMAIN_SOURCE, DOMAIN_MODULE))

    def test_every_forbidden_stdlib_module_is_flagged_in_domain_and_usecases(self):
        for module_name in (DOMAIN_MODULE, USECASES_MODULE):
            for module in INNER_FORBIDDEN_STDLIB + ("os.path", "urllib.request", "http.client"):
                with self.subTest(module=module_name, forbidden=module):
                    for source in (f"import {module}\n", f"from {module} import name\n", f"import {module} as alias\n"):
                        self.assertEqual(1, len(violations_of(source, module_name)), source)

    def test_pathlib_is_flagged_even_for_purepath(self):
        self.assertEqual(1, len(violations_of("from pathlib import PurePosixPath\n", DOMAIN_MODULE)))

    def test_a_flagged_message_names_the_module_and_the_target(self):
        violations = violations_of("x = 1\nimport sqlite3\n", DOMAIN_MODULE)

        self.assertEqual(1, len(violations))
        self.assertIn(DOMAIN_MODULE, violations[0])
        self.assertIn(":2:", violations[0])
        self.assertIn("sqlite3", violations[0])

    def test_json_is_allowed_only_in_the_codec(self):
        self.assertEqual([], violations_of("import json\nfrom json import dumps\n", CODEC_MODULE))
        for module_name in (DOMAIN_MODULE, f"{DOMAIN}.state", f"{DOMAIN}.codec_helpers", USECASES_MODULE, f"{PACKAGE}.domain"):
            with self.subTest(module=module_name):
                self.assertEqual(1, len(violations_of("import json\n", module_name)))

    def test_the_domain_cannot_reach_the_outer_layers_of_either_package(self):
        for module in (
            f"{ADAPTERS}.state_store",
            f"{USECASES}.ports",
            COMPOSITION,
            P1_ADAPTERS,
            f"{P1_ADAPTERS}.filesystem_source_tree",
            f"{P1_USECASES}.scan_source",
            P1_CLI,
            P1_COMPOSITION,
            P1,
            "sb_installer",
        ):
            with self.subTest(module=module):
                self.assertEqual(1, len(violations_of(f"import {module}\n", DOMAIN_MODULE)))
                self.assertEqual(1, len(violations_of(f"from {module} import name\n", DOMAIN_MODULE)))

    def test_from_the_package_roots_each_imported_name_is_judged(self):
        for source in (
            "from sb_processing import adapters\n",
            "from sb_processing import composition\n",
            "from hermes_second_brain import adapters\n",
            "from hermes_second_brain import cli\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(1, len(violations_of(source, DOMAIN_MODULE)))
        self.assertEqual([], violations_of("from sb_processing import domain\n", DOMAIN_MODULE))

    def test_a_third_party_module_is_flagged(self):
        self.assertEqual(1, len(violations_of("import requests\n", DOMAIN_MODULE)))

    def test_other_standard_library_modules_are_not_on_the_allow_list(self):
        for module in ("math", "string", "bisect", "copy", "operator", "contextlib", "logging", "uuid", "secrets", "tomllib", "argparse"):
            with self.subTest(module=module):
                self.assertEqual(1, len(violations_of(f"import {module}\n", DOMAIN_MODULE)))


class RelativeImportRuleTest(unittest.TestCase):
    def test_a_sibling_import_is_allowed(self):
        self.assertEqual([], violations_of("from .errors import ProcessingError\nfrom . import state\n", DOMAIN_MODULE))

    def test_the_domain_package_init_may_import_its_modules(self):
        self.assertEqual([], violations_of("from . import errors\n", DOMAIN, is_package=True))

    def test_a_relative_import_that_reaches_another_layer_is_flagged(self):
        for source in (
            "from .. import adapters\n",
            "from .. import composition\n",
            "from ..adapters import state_store\n",
            "from ..adapters.state_store import FileStateStore\n",
            "from ..usecases import ports\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(1, len(violations_of(source, DOMAIN_MODULE)), source)

    def test_a_relative_import_that_leaves_the_package_is_flagged(self):
        violations = violations_of("from ... import anything\n", DOMAIN_MODULE)

        self.assertEqual(1, len(violations))
        self.assertIn("outside", violations[0])

    def test_the_package_init_resolves_relative_imports_against_itself(self):
        self.assertEqual([], violations_of("from . import domain\n", PACKAGE, is_package=True))
        self.assertEqual(1, len(violations_of("from . import adapters\n", PACKAGE, is_package=True)))


class UsecasesImportRuleTest(unittest.TestCase):
    def test_usecases_may_import_domain_usecases_and_pure_stdlib_of_both_packages(self):
        source = (
            "from dataclasses import dataclass\n"
            "from typing import Protocol\n"
            "from sb_processing.domain.state import NoteRecord\n"
            "from sb_processing.usecases import ports\n"
            "from hermes_second_brain.domain.scan import ScanResult\n"
            "from hermes_second_brain.usecases.scan_source import ScanSource\n"
            "from hermes_second_brain.usecases import ports as p1_ports\n"
            "from .ports import StateStore\n"
        )

        self.assertEqual([], violations_of(source, USECASES_MODULE))

    def test_usecases_cannot_import_adapters_composition_or_io(self):
        for module in (ADAPTERS, f"{ADAPTERS}.x", COMPOSITION, P1_ADAPTERS, P1_CLI, P1_COMPOSITION, "os", "json", "fcntl", "sb_installer"):
            with self.subTest(module=module):
                self.assertEqual(1, len(violations_of(f"import {module}\n", USECASES_MODULE)))

    def test_usecases_cannot_use_the_package_root_to_reach_the_adapters(self):
        self.assertEqual(1, len(violations_of("from sb_processing import adapters\n", USECASES_MODULE)))
        self.assertEqual(1, len(violations_of("from .. import adapters\n", USECASES_MODULE)))


class BannedCallRuleTest(unittest.TestCase):
    def test_each_banned_builtin_call_is_flagged_in_domain_and_usecases(self):
        for module_name in (DOMAIN_MODULE, USECASES_MODULE):
            for builtin in BANNED_BUILTIN_CALLS:
                with self.subTest(module=module_name, builtin=builtin):
                    violations = violations_of(f"value = {builtin}('x')\n", module_name)

                    self.assertEqual(1, len(violations), violations)
                    self.assertIn(f"call to '{builtin}'", violations[0])

    def test_the_ban_list_is_the_one_of_the_contract(self):
        self.assertEqual(("open", "print", "input", "exec", "eval", "compile", "__import__"), BANNED_BUILTIN_CALLS)

    def test_the_same_calls_are_allowed_in_adapters(self):
        for builtin in BANNED_BUILTIN_CALLS:
            with self.subTest(builtin=builtin):
                self.assertEqual([], violations_of(f"value = {builtin}('x')\n", ADAPTERS_MODULE))

    def test_methods_that_share_a_banned_name_are_not_flagged(self):
        self.assertEqual([], violations_of("reader.open('x')\nprinter.print('y')\npattern.compile('z')\n", DOMAIN_MODULE))

    def test_a_call_nested_in_a_function_is_found(self):
        self.assertEqual(1, len(violations_of("def f():\n    return eval('1')\n", DOMAIN_MODULE)))


class AdaptersImportRuleTest(unittest.TestCase):
    def test_adapters_may_use_io_modules_inner_layers_and_siblings(self):
        source = (
            "import json\nimport os\nimport fcntl\nimport tempfile\nimport sqlite3\nfrom pathlib import Path\n"
            "from sb_processing.domain.state import NoteRecord\n"
            "from sb_processing.usecases.ports import StateStore\n"
            "from sb_processing.adapters import other\n"
            "from hermes_second_brain.domain.errors import SecondBrainError\n"
            "from hermes_second_brain.usecases.ports import SourceTree\n"
            "from . import other\n"
            "from .other import Thing\n"
        )

        self.assertEqual([], violations_of(source, ADAPTERS_MODULE))

    def test_adapters_never_import_the_composition_root(self):
        for source in (
            "import sb_processing.composition\n",
            "from sb_processing import composition\n",
            "from sb_processing.composition import build_processing\n",
            "from .. import composition\n",
            "from ..composition import build_processing\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(1, len(violations_of(source, ADAPTERS_MODULE)), source)

    def test_adapters_do_not_import_the_adapters_of_the_first_package(self):
        self.assertEqual(1, len(violations_of("from hermes_second_brain.adapters import x\n", ADAPTERS_MODULE)))
        self.assertEqual(1, len(violations_of("from hermes_second_brain import adapters\n", ADAPTERS_MODULE)))

    def test_adapters_do_not_import_the_cli_or_composition_of_the_first_package(self):
        for module in (P1_CLI, P1_COMPOSITION):
            with self.subTest(module=module):
                self.assertEqual(1, len(violations_of(f"import {module}\n", ADAPTERS_MODULE)))


class CompositionAndRootModuleRuleTest(unittest.TestCase):
    def test_composition_may_import_every_layer_of_both_packages_and_ordinary_stdlib(self):
        source = (
            "import os\nimport sys\n"
            "from sb_processing.adapters.state_store import FileStateStore\n"
            "from sb_processing.usecases.ports import StateStore\n"
            "from sb_processing.domain.state import NoteRecord\n"
            "from hermes_second_brain.adapters.filesystem_source_tree import FilesystemSourceTree\n"
            "from hermes_second_brain import composition\n"
            "from . import adapters\n"
            "from .adapters import state_store\n"
        )

        self.assertEqual([], violations_of(source, COMPOSITION))

    def test_only_the_composition_root_imports_the_adapters(self):
        for module_name in (ROOT_MODULE, f"{PACKAGE}.__main__"):
            for source in (
                "from sb_processing.adapters import x\n",
                "import sb_processing.adapters.y\n",
                "from sb_processing import adapters\n",
                "from . import adapters\n",
                "from hermes_second_brain.adapters import x\n",
                "from hermes_second_brain import adapters\n",
            ):
                with self.subTest(module=module_name, source=source):
                    self.assertEqual(1, len(violations_of(source, module_name)), source)

    def test_other_root_modules_may_import_the_inner_layers(self):
        source = "import os\nfrom sb_processing.domain.state import NoteRecord\nfrom sb_processing.usecases import ports\nfrom sb_processing import composition\n"

        self.assertEqual([], violations_of(source, ROOT_MODULE))

    def test_modules_outside_the_package_are_not_judged(self):
        self.assertEqual([], violations_of("import socket\n", "somewhere.else"))


class WholePackageRuleTest(unittest.TestCase):
    MODULES = (
        "sb_processing",
        "sb_processing.domain.fake",
        "sb_processing.usecases.fake",
        "sb_processing.adapters.fake",
        "sb_processing.composition",
        "sb_processing.other",
    )

    def test_network_and_foreign_code_modules_are_flagged_in_every_layer(self):
        for module_name in self.MODULES:
            for module in NEVER_IMPORTED + ("urllib.request", "http.client", "xmlrpc.client", "sb_installer.cli", "sb_installer.manifest"):
                with self.subTest(importer=module_name, module=module):
                    for source in (f"import {module}\n", f"from {module} import name\n"):
                        violations = violations_of(source, module_name, is_package=module_name == "sb_processing")

                        self.assertEqual(1, len(violations), (source, violations))
                        self.assertIn("whole package", violations[0])

    def test_the_installer_is_never_imported_however_it_is_spelled(self):
        for module_name in self.MODULES:
            with self.subTest(importer=module_name):
                self.assertEqual(1, len(violations_of("import sb_installer\n", module_name)))
                self.assertEqual(1, len(violations_of("from sb_installer import zipapp\n", module_name)))

    def test_the_list_names_the_contract_forbidden_modules(self):
        for module in ("socket", "urllib", "http", "ftplib", "smtplib", "xmlrpc", "subprocess", "ctypes", "sb_installer"):
            self.assertIn(module, NEVER_IMPORTED)

    def test_a_module_whose_name_merely_starts_like_a_forbidden_one_is_not_flagged_by_that_rule(self):
        self.assertEqual([], violations_of("import sockets_helper\nimport httpx_like\n", ADAPTERS_MODULE))


def write_module(package_root, relative_path, source):
    path = os.path.join(package_root, *relative_path.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as module_file:
        module_file.write(source)


class TreeScanTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.package_root = os.path.join(self.temporary_directory.name, PACKAGE)

    def test_a_tree_with_only_the_domain_directory_is_accepted(self):
        write_module(self.package_root, "__init__.py", '"""x"""\n')
        write_module(self.package_root, "domain/__init__.py", "")
        write_module(self.package_root, "domain/codec.py", "import json\n")

        self.assertEqual([], scan_tree(self.package_root))
        self.assertFalse(os.path.exists(os.path.join(self.package_root, "usecases")))
        self.assertFalse(os.path.exists(os.path.join(self.package_root, "adapters")))

    def test_violations_in_every_layer_directory_are_reported(self):
        write_module(self.package_root, "domain/bad.py", "import os\n")
        write_module(self.package_root, "usecases/bad.py", "import json\n")
        write_module(self.package_root, "adapters/bad.py", "from sb_processing import composition\n")
        write_module(self.package_root, "composition.py", "import socket\n")
        write_module(self.package_root, "other.py", "from sb_processing import adapters\n")

        violations = scan_tree(self.package_root)

        self.assertEqual(5, len(violations), violations)
        for module in ("domain.bad", "usecases.bad", "adapters.bad", "composition", "other"):
            self.assertTrue(any(f"{PACKAGE}.{module}:" in violation for violation in violations), (module, violations))

    def test_init_modules_are_packages_when_relative_imports_are_resolved(self):
        write_module(self.package_root, "domain/__init__.py", "from . import errors\n")

        self.assertEqual([], scan_tree(self.package_root))

    def test_bytecode_directories_are_ignored(self):
        write_module(self.package_root, "domain/__pycache__/ignored.py", "import sqlite3\n")

        self.assertEqual([], scan_tree(self.package_root))

    def test_module_names_follow_the_directory_layout(self):
        write_module(self.package_root, "__init__.py", "")
        write_module(self.package_root, "domain/__init__.py", "")
        write_module(self.package_root, "domain/state.py", "")
        write_module(self.package_root, "composition.py", "")

        self.assertEqual(
            [("sb_processing", True), ("sb_processing.composition", False), ("sb_processing.domain", True), ("sb_processing.domain.state", False)],
            sorted(scanned_modules(self.package_root)),
        )


def imported_modules(node):
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.level == 0:
        return [node.module]
    return []


class RealTreeTest(unittest.TestCase):
    def test_the_package_respects_the_layer_rules(self):
        self.assertEqual([], scan_tree(PACKAGE_ROOT))

    def test_the_scan_is_not_vacuous(self):
        names = {name for name, _ in scanned_modules(PACKAGE_ROOT)}

        for expected in ("sb_processing", "sb_processing.domain", *(f"sb_processing.domain.{module}" for module in ("errors", "fingerprint", "state", "reconcile", "codec"))):
            with self.subTest(module=expected):
                self.assertIn(expected, names)

    def test_the_use_cases_and_the_composition_root_are_scanned_and_only_the_composition_imports_adapters(self):
        names = {name for name, _ in scanned_modules(PACKAGE_ROOT)}
        use_cases = {f"{USECASES}.{module}" for module in ("refresh_state", "recover_state", "rebuild_state", "show_state", "mark_done", "requests")}
        self.assertGreaterEqual(names, use_cases | {COMPOSITION})
        importers = set()
        for path in module_files(PACKAGE_ROOT):
            with open(path, encoding="utf-8") as module_file:
                tree = ast.parse(module_file.read())
            if any(is_within_any(target, (ADAPTERS, P1_ADAPTERS)) for node in ast.walk(tree) for target in imported_modules(node)):
                importers.add(module_name_of(path, PACKAGE_ROOT)[0])
        self.assertEqual({COMPOSITION}, {name for name in importers if not name.startswith(ADAPTERS)})

    def test_json_is_imported_by_the_codec_and_by_no_other_domain_module(self):
        importers = set()
        for path in module_files(os.path.join(PACKAGE_ROOT, "domain")):
            with open(path, encoding="utf-8") as module_file:
                tree = ast.parse(module_file.read())
            if any(JSON_MODULE in imported_modules(node) for node in ast.walk(tree)):
                importers.add(os.path.basename(path))

        self.assertEqual({"codec.py"}, importers)

    def test_the_package_has_no_entry_point(self):
        for name in ("__main__.py", "cli.py"):
            with self.subTest(name=name):
                self.assertFalse(os.path.exists(os.path.join(PACKAGE_ROOT, name)))


if __name__ == "__main__":
    unittest.main()
