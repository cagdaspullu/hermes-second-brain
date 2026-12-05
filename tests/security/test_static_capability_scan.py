"""Static capability scan of src/: what the package could do, independent of what a test run exercised.

Banned everywhere (never allow-listable): socket, urllib, http, ftplib, smtplib, subprocess, ctypes,
xmlrpc, shutil and dynamic imports. Every write-capable construct (os change functions as calls OR bare
references, tempfile creators, Path change methods, write-mode open, writable database connections,
SQL write statements) must appear in ALLOWED below, per module and function, with the reason it only
targets the state dir, the one skill file of adapters/skill_directory.py, or an in-memory database. Findings missing from the list fail the test, and so
do list entries that no longer match anything (a stale entry would silently widen the allowance).
"""

import ast
import os
import unittest
from dataclasses import dataclass

from .capability_scan import OS_WRITE_FLAGS, scan_capabilities, scan_package_capabilities

PACKAGE_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src", "hermes_second_brain")
ADAPTERS = "hermes_second_brain.adapters."
ROOT = "hermes_second_brain."
NEVER_ALLOWED_RULE_PREFIXES = ("import:", "dynamic-import")
MINIMUM_REASON_LENGTH = 30


@dataclass(frozen=True)
class Allowed:
    module: str
    function: str
    rule: str
    reason: str

    @property
    def site(self):
        return (self.module, self.function, self.rule)


_BUILDER = ADAPTERS + "sqlite_index_builder"
_SKILL_DIRECTORY = ADAPTERS + "skill_directory"
_SKILL_CLASS = "FilesystemSkillDirectory"
_TEMP_DATABASE = "writes only the unique temporary database created inside <state dir>/index by _new_temporary_path"
ALLOWED = (
    Allowed(_BUILDER, "_prepare_index_directory", "os.makedirs", "creates the configured state dir (never inside the source root: check_config rejects overlap first)"),
    Allowed(_BUILDER, "_prepare_index_directory", "os.mkdir", "creates <state dir>/index with mode 0700"),
    Allowed(_BUILDER, "_prepare_index_directory", "os.chmod", "re-applies 0700 to <state dir>/index after the umask"),
    Allowed(_BUILDER, "_new_temporary_path", "tempfile.mkstemp", "creates the temporary database inside <state dir>/index (dir=directory)"),
    Allowed(_BUILDER, "_remove_quietly", "os.remove", "removes the temporary database and its -journal inside <state dir>/index"),
    Allowed(_BUILDER, "SqliteIndexBuilder.__init__", "os.replace", "default of replace_file: swaps the temporary database onto <state dir>/index/index.sqlite3"),
    Allowed(_BUILDER, "_write_database", "writable-database", "opens the temporary database path produced by _new_temporary_path"),
    Allowed(_BUILDER, "_write_database", "sql-write", "journal mode and schema creation on the temporary database"),
    Allowed(_BUILDER, "_insert_rows", "sql-write", "row inserts into the temporary database"),
    Allowed(_BUILDER, "_verify_index", "sql-write", "FTS5 integrity-check (a write) on the temporary database only"),
    Allowed(ADAPTERS + "sqlite_index_schema", "<module>", "sql-write", "schema statements; executed only by the index builder on the temporary database"),
    Allowed(ROOT + "sqlite_fts5", "check_fts5", "sql-write", "doctor probe; every connection of this module targets ':memory:' (asserted below)"),
    Allowed(ADAPTERS + "filesystem_source_tree", "_flags", "dynamic-os-attribute", "resolves os.O_* flag constants by name; the names are the read-only literals of this module (no write flag appears in the read-only modules; the only write flags live in adapters/skill_directory.py, proven by test_the_only_module_with_a_write_flag_is_the_skill_directory_adapter)"),
    Allowed(_SKILL_DIRECTORY, _SKILL_CLASS + ".make_dir", "os.mkdir", "creates only <DIR>/second-brain (mode 0755), and the use case calls it only when that directory is absent"),
    Allowed(_SKILL_DIRECTORY, _SKILL_CLASS + ".create_temp", "os.open-write-flag", "opens only the new temp file <DIR>/second-brain/.SKILL.md.tmp.<pid>.<8 hex> with O_CREAT|O_EXCL|O_NOFOLLOW; an existing path is never opened for writing"),
    Allowed(_SKILL_DIRECTORY, "_write_all", "os.write", "writes the packaged bytes to the descriptor of that one temp file and to nothing else"),
    Allowed(_SKILL_DIRECTORY, _SKILL_CLASS + ".__init__", "os.link", "default of the link function: hard-links the temp file to <DIR>/second-brain/SKILL.md and fails (no replace) when the target exists"),
    Allowed(_SKILL_DIRECTORY, _SKILL_CLASS + ".remove_file", "os.unlink", "removes only the temp file this adapter created (<DIR>/second-brain/.SKILL.md.tmp.<pid>.<8 hex>); any other path is refused"),
    Allowed(_SKILL_DIRECTORY, _SKILL_CLASS + ".remove_empty_dir", "os.rmdir", "removes only <DIR>/second-brain, and the use case asks for it only when this run created it; rmdir fails unless it is empty"),
)


def found_sites(findings):
    return {(finding.module, finding.function, finding.rule) for finding in findings}


def unexpected_findings(findings, allowed):
    permitted = {entry.site for entry in allowed}
    return sorted(site for site in found_sites(findings) if site not in permitted)


def stale_allowances(findings, allowed):
    present = found_sites(findings)
    return sorted(entry.site for entry in allowed if entry.site not in present)


class CapabilityScanOfSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules, cls.findings = scan_package_capabilities(PACKAGE_ROOT)

    def test_the_scan_really_covered_the_package(self):
        self.assertGreaterEqual(len(self.modules), 30)
        for module in (ROOT + "cli", ROOT + "composition", _BUILDER, ADAPTERS + "filesystem_source_tree", ROOT + "domain.scan"):
            self.assertIn(module, self.modules)

    def test_no_forbidden_import_or_dynamic_import_exists_anywhere(self):
        banned = [f for f in self.findings if f.rule.startswith(NEVER_ALLOWED_RULE_PREFIXES)]

        self.assertEqual(banned, [])

    def test_every_write_capable_site_is_allow_listed(self):
        self.assertEqual(unexpected_findings(self.findings, ALLOWED), [])

    def test_no_allow_list_entry_is_stale(self):
        self.assertEqual(stale_allowances(self.findings, ALLOWED), [])

    def test_every_allow_list_entry_states_a_reason_and_none_covers_a_banned_rule(self):
        for entry in ALLOWED:
            with self.subTest(entry=entry.site):
                self.assertGreaterEqual(len(entry.reason), MINIMUM_REASON_LENGTH)
                self.assertFalse(entry.rule.startswith(NEVER_ALLOWED_RULE_PREFIXES))

    def test_only_the_index_builder_and_schema_hold_sql_writes_and_writable_connections(self):
        sql_modules = {f.module for f in self.findings if f.rule in ("sql-write", "writable-database")}

        self.assertEqual(sql_modules, {_BUILDER, ADAPTERS + "sqlite_index_schema", ROOT + "sqlite_fts5"})
        self.assertEqual({f.module for f in self.findings if f.rule == "writable-database"}, {_BUILDER})

    def test_the_only_module_with_a_filesystem_write_finding_besides_the_index_builder_is_the_skill_directory_adapter(self):
        write_rule_prefixes = ("os.", "tempfile.", "path-method:")
        modules = {f.module for f in self.findings if f.rule.startswith(write_rule_prefixes) or f.rule == "open-write"}

        self.assertEqual(modules, {_BUILDER, _SKILL_DIRECTORY})

    def test_the_skill_directory_adapter_is_the_only_write_capable_module_besides_the_index_builder_and_the_schema_text(self):
        write_rules = ("sql-write", "writable-database", "open-write", "os.", "tempfile.", "path-method:")
        modules = {f.module for f in self.findings if f.rule.startswith(write_rules)}
        in_memory_probe = ROOT + "sqlite_fts5"  # asserted above to connect only to ':memory:'

        self.assertEqual(modules - {_BUILDER, ADAPTERS + "sqlite_index_schema", in_memory_probe}, {_SKILL_DIRECTORY})

    def test_the_only_module_with_a_write_flag_is_the_skill_directory_adapter(self):
        flag_modules = {f.module for f in self.findings if f.rule == "os.open-write-flag"}

        self.assertEqual(flag_modules, {_SKILL_DIRECTORY})

    def test_the_flag_names_the_read_only_source_tree_resolves_by_name_contain_no_write_flag(self):
        with open(os.path.join(PACKAGE_ROOT, "adapters", "filesystem_source_tree.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        resolved = {
            argument.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_flags"
            for argument in node.args
            if isinstance(argument, ast.Constant)
        }

        self.assertTrue(resolved, "the helper is called with literal flag names")
        self.assertEqual(resolved & OS_WRITE_FLAGS, set())

    def test_the_legacy_probe_connects_only_to_a_memory_database(self):
        with open(os.path.join(PACKAGE_ROOT, "sqlite_fts5.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        targets = [
            node.args[0].value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "connect"
        ]

        self.assertEqual(targets, [":memory:"])


class AllowListIsNotVacuousTest(unittest.TestCase):
    """An offending module that is not on the list must be reported, a listed one must not."""

    OFFENDER = "import os\nimport socket\n\ndef leak(path):\n    os.remove(path)\n    open(path, 'w')\n"

    def test_an_offending_module_is_reported_as_unexpected(self):
        findings = scan_capabilities(self.OFFENDER, ADAPTERS + "evil")

        self.assertEqual(
            unexpected_findings(findings, ALLOWED),
            [(ADAPTERS + "evil", "<module>", "import:socket"), (ADAPTERS + "evil", "leak", "open-write"), (ADAPTERS + "evil", "leak", "os.remove")],
        )

    def test_a_listed_site_moved_to_a_new_function_is_reported_as_unexpected_and_stale(self):
        moved = scan_capabilities("import os\n\ndef somewhere_else(p):\n    os.remove(p)\n", _BUILDER)

        self.assertEqual(unexpected_findings(moved, ALLOWED), [(_BUILDER, "somewhere_else", "os.remove")])
        self.assertIn((_BUILDER, "_remove_quietly", "os.remove"), stale_allowances(moved, ALLOWED))


if __name__ == "__main__":
    unittest.main()
