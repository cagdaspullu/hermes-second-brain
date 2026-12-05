"""AST and text scans over installer/ (A10): safety rules, layer rules and the dual-Python subset."""

import ast
import os
import re
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACKAGE_DIR = os.path.join(REPO_ROOT, "installer", "sb_installer")
INSTALLER_DIR = os.path.join(REPO_ROOT, "installer")

NETWORK_MODULES = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "nntplib", "xmlrpc",
                   "socketserver", "requests", "httpx", "aiohttp", "asyncio", "wsgiref", "webbrowser", "email.mime"}
PROCESS_CALLS = {"os.system", "os.popen", "os.fork", "os.posix_spawn", "os.posix_spawnp", "os.execv", "os.execve", "os.execvp",
                 "os.execl", "os.execle", "os.execlp", "os.spawnl", "os.spawnv"}
FORBIDDEN_LITERALS = ("HERMES_HOME", ".hermes", "config.yaml", ".env", "auth")
FORBIDDEN_ATTRIBUTES = {"batched", "rglob", "glob", "utcnow", "walk_up"}
DOMAIN_FORBIDDEN_IMPORTS = {"os", "subprocess", "shutil", "sqlite3", "fcntl", "sys", "tempfile", "pathlib", "importlib"}
USECASE_FORBIDDEN_IMPORTS = {"os", "subprocess", "shutil", "sqlite3", "fcntl", "sys", "tempfile"}
PROCESS_ADAPTER = os.path.join("adapters", "process.py")


def python_files(base=PACKAGE_DIR):
    for dirpath, _, filenames in os.walk(base):
        for name in sorted(filenames):
            yield os.path.join(dirpath, name)


def parse(path):
    with open(path, encoding="utf-8") as stream:
        return ast.parse(stream.read(), filename=path)


def imported_modules(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def relative(path):
    return os.path.relpath(path, PACKAGE_DIR)


class TreeShapeTest(unittest.TestCase):
    def test_the_installer_tree_holds_only_python_sources_and_no_bytecode(self):
        files = list(python_files(INSTALLER_DIR))

        self.assertTrue(files)
        self.assertEqual([f for f in files if not f.endswith(".py")], [])
        self.assertFalse([f for f in files if "__pycache__" in f])

    def test_every_import_is_standard_library_or_the_installer_itself(self):
        stdlib = sys.stdlib_module_names
        for path in python_files():
            for module in imported_modules(parse(path)):
                with self.subTest(file=relative(path), module=module):
                    self.assertTrue(module.split(".")[0] in stdlib or module.split(".")[0] == "sb_installer")


class SafetyScanTest(unittest.TestCase):
    def test_no_network_module_is_imported(self):
        for path in python_files():
            for module in imported_modules(parse(path)):
                with self.subTest(file=relative(path), module=module):
                    self.assertNotIn(module.split(".")[0], NETWORK_MODULES)
                    self.assertNotIn(module, NETWORK_MODULES)

    def test_no_shell_true_and_no_shell_style_calls(self):
        for path in python_files():
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.keyword) and node.arg == "shell":
                    self.assertTrue(isinstance(node.value, ast.Constant) and node.value.value is False,
                                    f"{relative(path)} passes shell=<anything but the literal False>")
                if isinstance(node, ast.Call) and dotted(node.func) in PROCESS_CALLS:
                    self.fail(f"{relative(path)} calls {dotted(node.func)}")

    def test_subprocess_is_imported_and_used_only_by_the_process_adapter(self):
        for path in python_files():
            tree = parse(path)
            uses = "subprocess" in imported_modules(tree) or any(
                isinstance(n, ast.Attribute) and dotted(n).startswith("subprocess.") for n in ast.walk(tree))
            with self.subTest(file=relative(path)):
                self.assertEqual(uses, relative(path) == PROCESS_ADAPTER)

    def test_no_string_literal_names_a_hermes_home_env_or_auth_file(self):
        pattern = re.compile("|".join(re.escape(word) for word in FORBIDDEN_LITERALS), re.IGNORECASE)
        for path in python_files():
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    with self.subTest(file=relative(path), literal=node.value[:40]):
                        self.assertIsNone(pattern.search(node.value))

    def test_only_except_exception_is_used_never_a_bare_except_or_base_exception(self):
        for path in python_files():
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.ExceptHandler):
                    with self.subTest(file=relative(path), line=node.lineno):
                        self.assertIsNotNone(node.type, "bare except")
                        names = {dotted(n) for n in ast.walk(node.type) if isinstance(n, (ast.Name, ast.Attribute))}
                        self.assertNotIn("BaseException", names)
                        self.assertNotIn("KeyboardInterrupt", names)
                        self.assertNotIn("SystemExit", names)

    def test_no_file_attribute_and_no_on_disk_resource_reads(self):
        for path in python_files():
            tree = parse(path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    self.assertNotEqual(node.id, "__file__", relative(path))
            for module in imported_modules(tree):
                self.assertFalse(module.startswith("importlib.resources") or module == "pkg_resources" or module == "pkgutil", relative(path))

    def test_the_dual_python_subset_is_respected(self):
        for path in python_files():
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.Attribute):
                    with self.subTest(file=relative(path), attribute=node.attr):
                        self.assertNotIn(node.attr, FORBIDDEN_ATTRIBUTES)


class LayerRuleTest(unittest.TestCase):
    def layer_files(self, layer):
        return [p for p in python_files(os.path.join(PACKAGE_DIR, layer))]

    def test_domain_imports_no_io_module_and_nothing_from_outer_layers(self):
        for path in self.layer_files("domain"):
            for module in imported_modules(parse(path)):
                with self.subTest(file=relative(path), module=module):
                    self.assertNotIn(module.split(".")[0], DOMAIN_FORBIDDEN_IMPORTS)
                    self.assertFalse(module.startswith(("sb_installer.adapters", "sb_installer.usecases", "sb_installer.cli",
                                                        "sb_installer.composition", "sb_installer.ports")))

    def test_usecases_import_no_adapter_no_io_module_and_not_the_cli_or_composition(self):
        for path in self.layer_files("usecases"):
            for module in imported_modules(parse(path)):
                with self.subTest(file=relative(path), module=module):
                    self.assertNotIn(module.split(".")[0], USECASE_FORBIDDEN_IMPORTS)
                    self.assertFalse(module.startswith(("sb_installer.adapters", "sb_installer.cli", "sb_installer.composition")))

    def test_adapters_import_only_domain_and_ports(self):
        for path in self.layer_files("adapters"):
            for module in imported_modules(parse(path)):
                with self.subTest(file=relative(path), module=module):
                    if module.startswith("sb_installer"):
                        self.assertTrue(module.startswith(("sb_installer.domain", "sb_installer.ports")), module)

    def test_the_cli_reaches_adapters_only_through_the_composition_root(self):
        cli = parse(os.path.join(PACKAGE_DIR, "cli.py"))
        modules = imported_modules(cli)

        self.assertFalse([m for m in modules if m.startswith("sb_installer.adapters")])
        self.assertTrue(any(isinstance(n, ast.ImportFrom) and n.module == "sb_installer.composition" for n in ast.walk(cli)))

    def test_only_the_composition_root_imports_concrete_adapters(self):
        for path in python_files():
            modules = imported_modules(parse(path))
            imports_adapters = any(m.startswith("sb_installer.adapters") for m in modules)
            with self.subTest(file=relative(path)):
                self.assertEqual(imports_adapters, relative(path) == "composition.py")


if __name__ == "__main__":
    unittest.main()
