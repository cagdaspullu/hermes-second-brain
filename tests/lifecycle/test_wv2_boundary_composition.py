"""WV2-5 boundary (b): the write-capable skill directory adapter is reachable only from InstallSkill (and composition).

Three views of the same fact: an import scan over src/ (only composition imports the adapter module), an AST view of
composition.py (exactly one adapter object, handed straight to InstallSkill) and an attribute walk over the built
Application (the one instance sits only below `install_skill`). A mutation that gives it to another use case (for
example ReportStatus) fails the AST and the attribute-walk tests.
"""

import ast
import os
import unittest

from hermes_second_brain import composition
from hermes_second_brain.adapters.skill_directory import FilesystemSkillDirectory
from hermes_second_brain.usecases.install_skill import InstallSkill

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO_ROOT, "src", "hermes_second_brain")
COMPOSITION = os.path.join(SRC, "composition.py")
ADAPTER_MODULE = "hermes_second_brain.adapters.skill_directory"
ADAPTER_FILE = os.path.join(SRC, "adapters", "skill_directory.py")
ADAPTER_CLASS = "FilesystemSkillDirectory"
# Files of src/ that may name the adapter module or class: the adapter itself and the composition root, nothing else.
MAY_NAME_THE_ADAPTER = (ADAPTER_FILE, COMPOSITION)


def python_files(root):
    for folder, _, files in os.walk(root):
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(folder, name)


def parse(path):
    with open(path, encoding="utf-8") as stream:
        return ast.parse(stream.read(), filename=path)


def names_the_adapter(tree):
    """True when the tree imports the adapter module, the class, or mentions either name."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            if node.module == ADAPTER_MODULE or any(alias.name in (ADAPTER_CLASS, "skill_directory") for alias in node.names) \
                    and node.module.startswith("hermes_second_brain.adapters"):
                return True
        if isinstance(node, ast.Import) and any(alias.name == ADAPTER_MODULE for alias in node.names):
            return True
        if isinstance(node, ast.Name) and node.id == ADAPTER_CLASS:
            return True
        if isinstance(node, ast.Attribute) and node.attr in (ADAPTER_CLASS, "skill_directory"):
            return True
    return False


def parents_of(tree):
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def call_name(node):
    if isinstance(node, ast.Call):
        function = node.func
        return function.id if isinstance(function, ast.Name) else getattr(function, "attr", None)
    return None


class ImportScanTest(unittest.TestCase):
    def test_only_the_adapter_and_the_composition_root_name_the_write_capable_adapter(self):
        offenders = [path for path in python_files(SRC) if path not in MAY_NAME_THE_ADAPTER and names_the_adapter(parse(path))]

        self.assertEqual(offenders, [])

    def test_the_scan_sees_the_composition_root(self):
        self.assertTrue(names_the_adapter(parse(COMPOSITION)))

    def test_the_scan_is_not_vacuous(self):
        for text in (
            f"from {ADAPTER_MODULE} import {ADAPTER_CLASS}",
            f"import {ADAPTER_MODULE}",
            "from hermes_second_brain.adapters import skill_directory",
            f"x = {ADAPTER_CLASS}()",
            f"x = module.{ADAPTER_CLASS}()",
        ):
            with self.subTest(text=text):
                self.assertTrue(names_the_adapter(ast.parse(text)))
        self.assertFalse(names_the_adapter(ast.parse("from hermes_second_brain.adapters.skill_package import PackagedSkill")))

    def test_no_use_case_or_domain_module_imports_an_adapter(self):
        for layer in ("usecases", "domain"):
            for path in python_files(os.path.join(SRC, layer)):
                with self.subTest(path=os.path.relpath(path, SRC)):
                    imports = [node for node in ast.walk(parse(path)) if isinstance(node, (ast.Import, ast.ImportFrom))]
                    modules = [getattr(node, "module", None) or "" for node in imports] + [
                        alias.name for node in imports if isinstance(node, ast.Import) for alias in node.names]
                    self.assertEqual([module for module in modules if ".adapters" in module], [])


class CompositionSourceTest(unittest.TestCase):
    def setUp(self):
        self.tree = parse(COMPOSITION)
        self.parents = parents_of(self.tree)

    def adapter_calls(self):
        return [node for node in ast.walk(self.tree) if call_name(node) == ADAPTER_CLASS]

    def test_exactly_one_adapter_object_is_created_and_inside_build_application(self):
        calls = self.adapter_calls()

        self.assertEqual(len(calls), 1)
        node = calls[0]
        while node in self.parents and not isinstance(node, ast.FunctionDef):
            node = self.parents[node]
        self.assertEqual(getattr(node, "name", None), "build_application")

    def test_the_adapter_object_is_handed_only_to_install_skill(self):
        call = self.adapter_calls()[0]
        parent = self.parents[call]

        if isinstance(parent, ast.Assign):  # assigned to a name first: that name may be used exactly once, in InstallSkill(...)
            name = parent.targets[0].id
            uses = [node for node in ast.walk(self.tree) if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)]
            self.assertEqual(len(uses), 1, "the adapter object may be used exactly once")
            parent = self.parents[uses[0]]
        self.assertEqual(call_name(parent), "InstallSkill")

    def test_install_skill_is_the_only_call_that_receives_any_name_or_call_of_the_adapter(self):
        receivers = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and call_name(node) != ADAPTER_CLASS:
                for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
                    if call_name(argument) == ADAPTER_CLASS:
                        receivers.add(call_name(node))
        self.assertTrue(receivers <= {"InstallSkill"}, receivers)


def walk_attributes(root, label, found, seen=None, depth=0):
    """Record the dotted path of every FilesystemSkillDirectory reachable from `root` through instance attributes."""
    seen = set() if seen is None else seen
    if id(root) in seen or depth > 8:
        return
    seen.add(id(root))
    if isinstance(root, FilesystemSkillDirectory):
        found.append(label)
        return
    values = []
    if isinstance(root, (tuple, list, set, frozenset)):
        values = [(f"{label}[{index}]", item) for index, item in enumerate(root)]
    elif isinstance(root, dict):
        values = [(f"{label}[{key!r}]", item) for key, item in root.items()]
    elif hasattr(root, "__dict__") and not isinstance(root, type):
        values = [(f"{label}.{name}", item) for name, item in vars(root).items()]
    for child_label, child in values:
        walk_attributes(child, child_label, found, seen, depth + 1)


class BuiltApplicationTest(unittest.TestCase):
    def test_the_adapter_instance_sits_only_below_install_skill(self):
        application = composition.build_application({})
        found = []

        walk_attributes(application, "application", found)

        self.assertEqual(found, ["application.install_skill._directory"])

    def test_install_skill_holds_the_adapter_and_no_other_use_case_does(self):
        application = composition.build_application({})

        self.assertIsInstance(application.install_skill, InstallSkill)
        for name in ("check_config", "report_status", "build_index", "search_notes"):
            with self.subTest(use_case=name):
                found = []
                walk_attributes(getattr(application, name), name, found)
                self.assertEqual(found, [])

    def test_the_attribute_walk_is_not_vacuous(self):
        class Holder:
            def __init__(self, inner):
                self.inner = inner

        found = []
        walk_attributes(Holder([Holder(FilesystemSkillDirectory())]), "h", found)

        self.assertEqual(found, ["h.inner[0].inner"])

    def test_every_build_makes_its_own_adapter_object(self):
        first, second = composition.build_application({}), composition.build_application({})

        self.assertIsNot(first.install_skill._directory, second.install_skill._directory)


if __name__ == "__main__":
    unittest.main()
