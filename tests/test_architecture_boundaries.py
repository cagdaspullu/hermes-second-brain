import os
import tempfile
import unittest

from architecture_scan import DOMAIN_PACKAGE, PACKAGE, scan_module, scan_source_tree

PACKAGE_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src", PACKAGE)

DOMAIN_MODULE = "hermes_second_brain.domain.fake"

CLEAN_DOMAIN_SOURCE = """
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import abc
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from hermes_second_brain.domain import errors
from hermes_second_brain.domain.errors import SecondBrainError
"""

MODULES_FORBIDDEN_IN_DOMAIN = (
    "os",
    "sys",
    "sqlite3",
    "json",
    "tomllib",
    "argparse",
    "pathlib",
    "time",
    "datetime",
    "random",
    "subprocess",
    "socket",
    "hermes_second_brain.adapters.sqlite",
    "hermes_second_brain.cli",
    "hermes_second_brain.composition",
    "hermes_second_brain.doctor",
    "hermes_second_brain.sqlite_fts5",
)


class DomainImportRuleTest(unittest.TestCase):
    def test_flags_sqlite3_import_in_a_domain_module(self):
        violations = scan_module("import sqlite3\n", DOMAIN_MODULE)

        self.assertEqual(len(violations), 1, violations)
        self.assertIn("sqlite3", violations[0])
        self.assertIn(DOMAIN_MODULE, violations[0])

    def test_passes_a_clean_domain_module(self):
        self.assertEqual(scan_module(CLEAN_DOMAIN_SOURCE, DOMAIN_MODULE), [])

    def test_flags_every_forbidden_module_in_domain(self):
        for module in MODULES_FORBIDDEN_IN_DOMAIN:
            with self.subTest(module=module):
                self.assertEqual(len(scan_module(f"import {module}\n", DOMAIN_MODULE)), 1)
                self.assertEqual(len(scan_module(f"from {module} import name\n", DOMAIN_MODULE)), 1)


class DomainPathlibRuleTest(unittest.TestCase):
    def test_allows_only_purepath_posix_from_pathlib(self):
        self.assertEqual(scan_module("from pathlib import PurePosixPath\n", DOMAIN_MODULE), [])

    def test_flags_concrete_path_from_pathlib(self):
        violations = scan_module("from pathlib import Path\n", DOMAIN_MODULE)

        self.assertEqual(len(violations), 1, violations)
        self.assertIn("pathlib.Path", violations[0])

    def test_flags_only_the_offending_name_of_a_mixed_pathlib_import(self):
        violations = scan_module("from pathlib import PurePosixPath, Path\n", DOMAIN_MODULE)

        self.assertEqual(len(violations), 1, violations)


class RelativeImportRuleTest(unittest.TestCase):
    def test_allows_relative_import_of_a_sibling_domain_module(self):
        self.assertEqual(scan_module("from .errors import SecondBrainError\n", DOMAIN_MODULE), [])

    def test_allows_relative_import_of_the_domain_package_from_its_init(self):
        source = "from . import errors\n"

        self.assertEqual(scan_module(source, DOMAIN_PACKAGE, is_package=True), [])

    def test_flags_relative_import_that_reaches_the_adapters_package(self):
        for source in ("from .. import adapters\n", "from ..adapters import sqlite\n", "from ..adapters.sqlite import x\n"):
            with self.subTest(source=source):
                self.assertEqual(len(scan_module(source, DOMAIN_MODULE)), 1)

    def test_flags_relative_import_that_leaves_the_package(self):
        violations = scan_module("from ... import anything\n", DOMAIN_MODULE)

        self.assertEqual(len(violations), 1, violations)
        self.assertIn("outside", violations[0])


class UsecasesImportRuleTest(unittest.TestCase):
    MODULE = "hermes_second_brain.usecases.fake"

    def test_allows_usecases_domain_and_pure_stdlib_imports(self):
        source = (
            "from dataclasses import dataclass\n"
            "from hermes_second_brain.domain.errors import SecondBrainError\n"
            "from hermes_second_brain.usecases import ports\n"
            "from .ports import ConfigSource\n"
        )

        self.assertEqual(scan_module(source, self.MODULE), [])

    def test_flags_adapters_and_io_modules(self):
        for module in ("hermes_second_brain.adapters.sqlite", "sqlite3", "os", "json", "tomllib"):
            with self.subTest(module=module):
                self.assertEqual(len(scan_module(f"import {module}\n", self.MODULE)), 1)

    def test_flags_the_adapters_package_imported_from_the_package_root(self):
        self.assertEqual(len(scan_module("from hermes_second_brain import adapters\n", self.MODULE)), 1)


class AdaptersImportRuleTest(unittest.TestCase):
    MODULE = "hermes_second_brain.adapters.fake"

    def test_allows_domain_usecases_sibling_adapters_and_ordinary_stdlib(self):
        source = (
            "import json\n"
            "import os\n"
            "import sqlite3\n"
            "import tomllib\n"
            "from pathlib import Path\n"
            "from hermes_second_brain.domain.errors import SecondBrainError\n"
            "from hermes_second_brain.usecases.ports import ConfigSource\n"
            "from hermes_second_brain.adapters import other\n"
            "from . import other\n"
        )

        self.assertEqual(scan_module(source, self.MODULE), [])

    def test_flags_modules_forbidden_by_the_capability_scan(self):
        for module in ("socket", "urllib.request", "http.client", "ftplib", "smtplib", "subprocess", "ctypes", "xmlrpc.client"):
            with self.subTest(module=module):
                self.assertEqual(len(scan_module(f"import {module}\n", self.MODULE)), 1)

    def test_flags_outer_layers_and_non_stdlib_modules(self):
        for module in (
            "hermes_second_brain.cli",
            "hermes_second_brain.composition",
            "hermes_second_brain.doctor",
            "hermes_second_brain.sqlite_fts5",
            "requests",
        ):
            with self.subTest(module=module):
                self.assertEqual(len(scan_module(f"import {module}\n", self.MODULE)), 1)

    def test_flags_cli_imported_from_the_package_root(self):
        self.assertEqual(len(scan_module("from hermes_second_brain import cli\n", self.MODULE)), 1)


class CliImportRuleTest(unittest.TestCase):
    MODULE = "hermes_second_brain.cli"

    def test_allows_argparse_sys_composition_domain_and_usecases(self):
        source = (
            "import argparse\n"
            "import sys\n"
            "from hermes_second_brain import composition\n"
            "from hermes_second_brain.composition import build_use_cases\n"
            "from hermes_second_brain.domain.errors import SecondBrainError\n"
            "from hermes_second_brain.usecases.search_notes import SearchRequest\n"
        )

        self.assertEqual(scan_module(source, self.MODULE), [])

    def test_flags_adapters_however_they_are_imported(self):
        for source in (
            "import hermes_second_brain.adapters.sqlite\n",
            "from hermes_second_brain.adapters import sqlite\n",
            "from hermes_second_brain import adapters\n",
            "from .adapters import sqlite\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(len(scan_module(source, self.MODULE)), 1)

    def test_flags_other_modules_outside_the_cli_allow_list(self):
        for module in ("sqlite3", "os", "json"):
            with self.subTest(module=module):
                self.assertEqual(len(scan_module(f"import {module}\n", self.MODULE)), 1)


class UnlayeredModuleTest(unittest.TestCase):
    def test_import_rules_do_not_apply_to_legacy_root_modules(self):
        source = "import sqlite3\nimport platform\n"

        self.assertEqual(scan_module(source, "hermes_second_brain.sqlite_fts5"), [])


class BannedBuiltinCallRuleTest(unittest.TestCase):
    BANNED = ("open", "print", "input", "exec", "eval", "compile", "__import__")

    def test_flags_each_banned_builtin_call_in_domain_and_usecases(self):
        for module_name in (DOMAIN_MODULE, "hermes_second_brain.usecases.fake"):
            for builtin in self.BANNED:
                with self.subTest(module=module_name, builtin=builtin):
                    violations = scan_module(f"value = {builtin}('x')\n", module_name)

                    self.assertEqual(len(violations), 1, violations)
                    self.assertIn(f"call to '{builtin}'", violations[0])

    def test_allows_the_same_calls_in_adapters(self):
        for builtin in self.BANNED:
            with self.subTest(builtin=builtin):
                self.assertEqual(scan_module(f"value = {builtin}('x')\n", "hermes_second_brain.adapters.fake"), [])

    def test_allows_methods_that_merely_share_a_banned_name(self):
        self.assertEqual(scan_module("value = reader.open('x')\nprinter.print('y')\n", DOMAIN_MODULE), [])


class SqliteConnectRuleTest(unittest.TestCase):
    ADAPTER = "hermes_second_brain.adapters.index"
    CONNECTION_HELPER = "hermes_second_brain.adapters.sqlite_connection"
    LEGACY_PROBE = "hermes_second_brain.sqlite_fts5"
    UNLAYERED = "hermes_second_brain.other"

    def test_flags_connect_outside_the_connection_helper_however_it_is_imported(self):
        for source in (
            "import sqlite3\nsqlite3.connect('x')\n",
            "import sqlite3 as db\ndb.connect('x')\n",
            "from sqlite3 import connect\nconnect('x')\n",
            "from sqlite3 import connect as open_database\nopen_database('x')\n",
        ):
            for module_name in (self.ADAPTER, self.UNLAYERED):
                with self.subTest(source=source, module=module_name):
                    violations = scan_module(source, module_name)

                    self.assertEqual(len(violations), 1, violations)
                    self.assertIn("sqlite3.connect", violations[0])

    def test_allows_connect_in_the_connection_helper_and_the_legacy_probe(self):
        source = "import sqlite3\nsqlite3.connect(':memory:')\n"

        for module_name in (self.CONNECTION_HELPER, self.LEGACY_PROBE):
            with self.subTest(module=module_name):
                self.assertEqual(scan_module(source, module_name), [])

    def test_ignores_connect_methods_of_other_objects(self):
        self.assertEqual(scan_module("import sqlite3\nsocketlike.connect('x')\n", self.ADAPTER), [])


def write_module(package_root, relative_path, source):
    path = os.path.join(package_root, *relative_path.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as module_file:
        module_file.write(source)


class SourceTreeScanTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.package_root = os.path.join(self.temporary_directory.name, "hermes_second_brain")

    def test_reports_violations_found_in_nested_modules_of_a_synthetic_tree(self):
        write_module(self.package_root, "__init__.py", "")
        write_module(self.package_root, "domain/__init__.py", "")
        write_module(self.package_root, "domain/bad.py", "import sqlite3\n")
        write_module(self.package_root, "usecases/__init__.py", "from . import good\n")
        write_module(self.package_root, "usecases/good.py", "import dataclasses\n")
        write_module(self.package_root, "usecases/bad.py", "import os\n")

        violations = scan_source_tree(self.package_root)

        self.assertEqual(len(violations), 2, violations)
        self.assertTrue(any("domain.bad" in violation and "sqlite3" in violation for violation in violations))
        self.assertTrue(any("usecases.bad" in violation and "'os'" in violation for violation in violations))

    def test_treats_init_modules_as_packages_when_resolving_relative_imports(self):
        write_module(self.package_root, "domain/__init__.py", "from . import errors\n")

        self.assertEqual(scan_source_tree(self.package_root), [])

    def test_ignores_bytecode_directories(self):
        write_module(self.package_root, "domain/__pycache__/ignored.py", "import sqlite3\n")

        self.assertEqual(scan_source_tree(self.package_root), [])


class CliTreeScanTest(unittest.TestCase):
    """cli.py is wired through composition.py, so the tree scan applies its import rule like any layer."""

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.package_root = os.path.join(self.temporary_directory.name, "hermes_second_brain")

    def test_tree_scan_applies_the_cli_import_rule(self):
        write_module(self.package_root, "cli.py", "from hermes_second_brain import adapters\n")

        violations = scan_source_tree(self.package_root)

        self.assertEqual(len(violations), 1, violations)
        self.assertIn("hermes_second_brain.cli", violations[0])

    def test_tree_scan_applies_the_sqlite_connect_rule_to_cli(self):
        write_module(self.package_root, "cli.py", "import sqlite3\nsqlite3.connect('x')\n")

        violations = scan_source_tree(self.package_root)

        self.assertTrue(any("sqlite3.connect" in violation for violation in violations), violations)

    def test_tree_scan_accepts_a_cli_that_only_uses_composition(self):
        write_module(self.package_root, "cli.py", "import argparse\nimport sys\nfrom hermes_second_brain import composition\n")

        self.assertEqual(scan_source_tree(self.package_root), [])


class OuterModuleAdapterRuleTest(unittest.TestCase):
    """Only composition.py may import concrete adapters (AD-1)."""

    def test_flags_adapter_imports_in_root_modules_other_than_composition(self):
        for module_name in ("hermes_second_brain.doctor", "hermes_second_brain.sqlite_fts5", "hermes_second_brain.__main__"):
            for source in (
                "from hermes_second_brain.adapters import x\n",
                "import hermes_second_brain.adapters.y\n",
                "from hermes_second_brain import adapters\n",
            ):
                with self.subTest(module=module_name, source=source):
                    self.assertEqual(len(scan_module(source, module_name)), 1)

    def test_composition_may_import_adapters_and_everything_else(self):
        source = "from hermes_second_brain.adapters.x import Y\nfrom hermes_second_brain import doctor\nimport os\n"

        self.assertEqual(scan_module(source, "hermes_second_brain.composition"), [])

    def test_root_modules_may_import_inner_layers_and_any_stdlib(self):
        source = "import sqlite3\nimport platform\nfrom hermes_second_brain.usecases.ports import Fts5Availability\n"

        self.assertEqual(scan_module(source, "hermes_second_brain.sqlite_fts5"), [])


class RealSourceTreeTest(unittest.TestCase):
    def test_the_package_respects_the_layer_rules(self):
        self.assertEqual(scan_source_tree(PACKAGE_ROOT), [])

    def test_the_composition_root_and_cli_exist_so_the_scan_covers_the_wiring(self):
        for module in ("composition.py", "cli.py"):
            with self.subTest(module=module):
                self.assertTrue(os.path.isfile(os.path.join(PACKAGE_ROOT, module)))

    def test_the_layer_packages_exist_so_the_scan_is_not_vacuous(self):
        for layer in ("domain", "usecases", "adapters"):
            with self.subTest(layer=layer):
                self.assertTrue(os.path.isfile(os.path.join(PACKAGE_ROOT, layer, "__init__.py")))


if __name__ == "__main__":
    unittest.main()
