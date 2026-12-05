"""No network, no process, no LLM, no Hermes data in sb_processing (contract section 11, card decision D2).

STATIC half (this module): an AST scan of every module of processing/sb_processing finds no import of a network or
process module, no os call that starts a process, no string literal that looks like a URL, a model name, an API key or
a Hermes path, and no import of the installer. Docstrings are documentation and are not scanned; every other string
constant is, including the parts of f-strings and bytes. The scan is proven not vacuous by mutation tests on
synthetic source text.

DYNAMIC half (class AuditEventsOfARealRunTest): the audit-hook run of test_audit_tripwire_p31 raises zero socket,
subprocess, os.exec*, os.system, spawn or fork events. An audit hook is a regression tripwire, not a sandbox.
"""

import ast
import os
import re
import unittest

from sbprocessing import test_audit_tripwire_p31 as tripwire
from sbprocessing.capability_scan_support import module_aliases, package_sources
from security.hostile_tree import build_hostile_tree, build_normal_tree
from security.world import BOGUS_AGENT_SOCKET_NAME

FORBIDDEN_MODULES = frozenset({
    "socket", "ssl", "urllib", "http", "ftplib", "smtplib", "subprocess", "ctypes", "xmlrpc", "asyncio", "webbrowser",
    "imaplib", "poplib", "telnetlib", "socketserver", "multiprocessing", "requests", "httpx",
})
FORBIDDEN_FOREIGN_PACKAGES = frozenset({"sb_installer"})
PROCESS_FUNCTION = re.compile(r"^(system|popen|exec\w*|spawn\w*|posix_spawn\w*|fork\w*|startfile)$")
URL_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://")
MODEL_NAME = re.compile(
    r"gpt|claude|gemini|llama|mistral|mixtral|openai|anthropic|sonnet|opus|haiku|ollama|huggingface|davinci|deepseek|qwen|grok",
    re.IGNORECASE,
)
API_KEY = re.compile(
    r"\bsk-[A-Za-z0-9_\-]{8,}|\bAKIA[0-9A-Z]{12,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bxox[abprs]-|api[_\-\s]?key|bearer\s|[A-Za-z0-9_\-]{40,}",
    re.IGNORECASE,
)
HERMES_PATH = re.compile(r"HERMES_HOME|\.hermes\b|config\.yaml|(^|[/\s\"'])\.env\b|\bauth(\.json)?\b", re.IGNORECASE)
LITERAL_RULES = (("URL scheme", URL_SCHEME), ("model name", MODEL_NAME), ("API key", API_KEY), ("Hermes path", HERMES_PATH))
DYNAMIC_IMPORTS = frozenset({"__import__", "import_module"})
DEEP_STATE_BYTES = 140
UNIX_SOCKET_PATH_LIMIT = 108  # bytes of sun_path on Linux


def _docstring_ids(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                ids.add(id(first.value))
    return ids


def _literal_text(node):
    if isinstance(node.value, str):
        return node.value
    return node.value.decode("latin-1") if isinstance(node.value, bytes) else None


class _Scan(ast.NodeVisitor):
    def __init__(self, module, tree):
        self.module = module
        self.findings = []
        self.literals_checked = 0
        self._docstrings = _docstring_ids(tree)
        self._modules = module_aliases(tree)

    def _report(self, node, text):
        self.findings.append(f"{self.module}:{node.lineno}: {text}")

    def _check_module(self, node, dotted):
        top = dotted.split(".")[0]
        if top in FORBIDDEN_MODULES:
            self._report(node, f"import of the network or process module {top}")
        elif top in FORBIDDEN_FOREIGN_PACKAGES:
            self._report(node, f"import of {top}")

    def visit_Import(self, node):
        for alias in node.names:
            self._check_module(node, alias.name)

    def visit_ImportFrom(self, node):
        if node.level == 0 and node.module:
            self._check_module(node, node.module)
        if node.level == 0 and node.module == "os":
            for alias in node.names:  # the import alone is the offence, whether or not the name is called
                self._check_os_name(node, alias.name)

    def _check_os_name(self, node, name):
        if PROCESS_FUNCTION.match(name):
            self._report(node, f"os.{name} starts a process")

    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and self._modules.get(node.value.id) == "os":
            self._check_os_name(node, node.attr)
        self.generic_visit(node)

    def visit_Call(self, node):
        function = node.func
        called = function.id if isinstance(function, ast.Name) else getattr(function, "attr", None)
        if called in DYNAMIC_IMPORTS:
            self._report(node, "dynamic import")
        if called == "getattr" and node.args and isinstance(node.args[0], ast.Name) and self._modules.get(node.args[0].id) == "os":
            self._check_getattr_on_os(node)
        self.generic_visit(node)

    def _check_getattr_on_os(self, node):
        name = node.args[1] if len(node.args) > 1 else None
        if isinstance(name, ast.Constant) and isinstance(name.value, str):
            self._check_os_name(node, name.value)
        else:
            self._report(node, "getattr on os with a name that is not a literal")

    def visit_Constant(self, node):
        text = _literal_text(node)
        if text is None or id(node) in self._docstrings:
            return
        self.literals_checked += 1
        for label, pattern in LITERAL_RULES:
            if pattern.search(text):
                self._report(node, f"string literal that looks like a {label}: {text[:40]!r}")


def scan_source(source, module):
    """(findings, number of string literals checked) of one module's source text."""
    tree = ast.parse(source)
    scan = _Scan(module, tree)
    scan.visit(tree)
    return scan.findings, scan.literals_checked


class StaticScanOfTheRealModuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {module: scan_source(source, module) for module, source in package_sources()}

    def test_the_scan_really_covered_the_package(self):
        self.assertGreaterEqual(len(self.results), 21)
        self.assertGreater(sum(checked for _, checked in self.results.values()), 100)
        self.assertIn("sb_processing.adapters.durable_files", self.results)

    def test_no_module_imports_a_network_or_process_module_or_the_installer_or_calls_a_process_function(self):
        findings = [finding for found, _ in self.results.values() for finding in found if "string literal" not in finding]

        self.assertEqual(findings, [])

    def test_no_string_literal_looks_like_a_url_a_model_name_an_api_key_or_a_hermes_path(self):
        findings = [finding for found, _ in self.results.values() for finding in found if "string literal" in finding]

        self.assertEqual(findings, [])


def findings_of(source):
    return scan_source(source, "sb_processing.adapters.evil")[0]


class StaticScanFailsOnInjectedSourceTest(unittest.TestCase):
    """Mutation tests on synthetic source text: every kind of offence must be found, honest text must not."""

    def test_every_forbidden_module_is_found_in_every_import_form(self):
        for name in sorted(FORBIDDEN_MODULES):
            for form in (f"import {name}", f"import {name}.sub", f"import {name} as alias", f"from {name} import thing", f"from {name}.sub import thing"):
                with self.subTest(form=form):
                    self.assertEqual(len(findings_of(form + "\n")), 1)

    def test_an_import_of_the_installer_is_found(self):
        for form in ("import sb_installer", "import sb_installer.domain.layout", "from sb_installer.usecases import guards", "from sb_installer import cli"):
            with self.subTest(form=form):
                self.assertEqual(len(findings_of(form + "\n")), 1)

    def test_every_process_starting_os_function_is_found_however_it_is_reached(self):
        for name in ("system", "popen", "execv", "execvp", "execle", "spawnl", "spawnvp", "posix_spawn", "posix_spawnp", "fork", "forkpty", "startfile"):
            for template in (
                "import os\nos.{n}(x)\n",
                "import os as o\no.{n}(x)\n",
                "from os import {n}\n{n}(x)\n",
                "import os\nrun = os.{n}\n",
                "import os\ngetattr(os, '{n}')(x)\n",
            ):
                with self.subTest(name=name, template=template):
                    self.assertTrue(findings_of(template.format(n=name)))

    def test_importing_a_process_function_from_os_is_found_even_when_it_is_never_called(self):
        self.assertTrue(findings_of("from os import system\n"))
        self.assertTrue(findings_of("from os import path, popen as run\n"))
        self.assertEqual(findings_of("from os import path, getcwd\n"), [])

    def test_a_getattr_on_os_with_a_computed_name_is_found(self):
        self.assertTrue(findings_of("import os\nname = 'sys' + 'tem'\ngetattr(os, name)('x')\n"))

    def test_a_dynamic_import_is_found(self):
        self.assertTrue(findings_of("__import__('soc' + 'ket')\n"))
        self.assertTrue(findings_of("import importlib\nimportlib.import_module('socket')\n"))

    def test_every_kind_of_suspicious_literal_is_found(self):
        suspicious = {
            "URL scheme": ("https://example.org/x", "ftp://host/file", "file:///etc/hosts", "wss://x"),
            "model name": ("gpt-4o", "claude-3-opus", "gemini-pro", "llama-3", "an openai call", "Anthropic"),
            "API key": ("sk-abcdefghijklmnop", "AKIA" + "ABCDEFGHIJKLMNOP", "ghp_" + "a" * 24, "api_key", "API-KEY", "Bearer abc", "a" * 40),
            "Hermes path": ("HERMES_HOME", "~/.hermes/config", "config.yaml", ".env", "/x/.env", "auth.json", "auth"),
        }
        for label, literals in suspicious.items():
            for literal in literals:
                with self.subTest(label=label, literal=literal):
                    found = findings_of(f"VALUE = {literal!r}\n")
                    self.assertEqual(len(found), 1)
                    self.assertIn(label, found[0])

    def test_literals_inside_an_f_string_and_bytes_are_found(self):
        self.assertTrue(findings_of("def f(x):\n    return f'https://{x}/y'\n"))
        self.assertTrue(findings_of("VALUE = b'https://example.org'\n"))

    def test_a_url_in_a_docstring_is_documentation_and_not_a_finding_but_the_same_text_as_a_value_is(self):
        self.assertEqual(findings_of('"""See https://example.org for the idea."""\n\ndef f():\n    """gpt"""\n'), [])
        self.assertTrue(findings_of('"""doc"""\nURL = "https://example.org"\n'))

    def test_honest_source_with_the_names_of_this_module_has_no_finding(self):
        source = (
            "import errno\nimport os\nimport stat\n\n"
            "STATE = 'state.json'\nPREVIOUS = 'state.prev.json'\nPROCESSING = 'processing'\nPREFIX = '.state-'\n"
            "MESSAGE = 'the environment is not an author or an authority'\n"
            "def f(path):\n    return os.path.join(path, STATE), os.getcwd(), os.listdir(path)\n"
        )

        self.assertEqual(findings_of(source), [])


DYNAMIC_FORBIDDEN_PREFIXES = ("socket.", "subprocess.", "os.exec", "os.system", "os.posix_spawn", "os.spawn", "os.fork", "ctypes.")


def forbidden_events(events):
    """The distinct names of the recorded audit events that mean network, process or native-code use."""
    return sorted({recorded["event"] for recorded in events if recorded["event"].startswith(DYNAMIC_FORBIDDEN_PREFIXES)})


class ForbiddenEventFilterTest(unittest.TestCase):
    def test_every_network_process_and_native_event_name_is_found_in_a_synthetic_log(self):
        names = ("socket.__new__", "socket.connect", "subprocess.Popen", "os.exec", "os.system", "os.posix_spawn", "os.spawn", "os.fork", "ctypes.dlopen")
        events = [{"event": name, "args": []} for name in names] + [{"event": "open", "args": ["x"]}, {"event": "os.rename", "args": []}]

        self.assertEqual(forbidden_events(events), sorted(names))

    def test_ordinary_file_events_are_not_forbidden(self):
        events = [{"event": name, "args": []} for name in ("open", "os.rename", "os.mkdir", "os.chmod", "os.listdir", "fcntl.flock", "os.scandir")]

        self.assertEqual(forbidden_events(events), [])


class AuditEventsOfARealRunTest(tripwire.WorldTripwireCase):
    """DYNAMIC half: the audit-hook run of test_audit_tripwire_p31 (a regression tripwire, not a sandbox)."""

    def events_of_a_run_on(self, build_tree, inject=None):
        build_tree(self)
        return tripwire.run_tripwire(self, inject).events

    def test_a_normal_tree_raises_no_socket_subprocess_exec_or_system_event(self):
        self.assertEqual(forbidden_events(self.events_of_a_run_on(build_normal_tree)), [])

    def test_a_hostile_tree_raises_no_socket_subprocess_exec_or_system_event(self):
        self.assertEqual(forbidden_events(self.events_of_a_run_on(build_hostile_tree)), [])

    def test_the_run_was_not_silent_because_it_saw_nothing(self):
        events = self.events_of_a_run_on(build_normal_tree)

        self.assertGreater(len(events), 50)
        self.assertTrue(any(recorded["event"] == "fcntl.flock" for recorded in events))

    def test_an_injected_socket_a_subprocess_a_spawn_and_os_system_are_each_found(self):
        expected = {"socket": "socket.connect", "subprocess": "subprocess.Popen", "spawn": "os.posix_spawn", "system": "os.system"}
        build_normal_tree(self)
        for offence, event_name in expected.items():
            with self.subTest(offence=offence):
                found = forbidden_events(tripwire.run_tripwire(self, offence).events)

                self.assertIn(event_name, found)

    def test_an_injected_socket_is_found_whatever_the_length_of_the_state_path(self):
        """A connect to an AF_UNIX path of more than 108 bytes fails before CPython raises socket.connect: the offence must not depend on it."""
        build_normal_tree(self)
        self.place_state_deep(DEEP_STATE_BYTES)
        too_long_for_a_socket_path = len(os.fsencode(os.path.join(self.state, BOGUS_AGENT_SOCKET_NAME))) > UNIX_SOCKET_PATH_LIMIT

        result = tripwire.run_tripwire(self, "socket")

        self.assertTrue(too_long_for_a_socket_path)
        self.assertGreaterEqual(len(os.fsencode(self.state)), DEEP_STATE_BYTES)
        self.assertIn("socket.connect", forbidden_events(result.events))
        self.assertTrue(any("forbidden capability event socket.connect" in problem for problem in tripwire.findings(self, result)))

    def test_the_socket_offence_changes_the_directory_only_in_its_own_run(self):
        """os.chdir is the means of the socket offence (a short relative name), not part of the five operations."""
        build_normal_tree(self)

        honest = {recorded["event"] for recorded in tripwire.run_tripwire(self).events}
        offence = {recorded["event"] for recorded in tripwire.run_tripwire(self, "socket").events}

        self.assertNotIn("os.chdir", honest)
        self.assertIn("os.chdir", offence)


if __name__ == "__main__":
    unittest.main()
