"""inventory: the `imports` block of the result and `import_classification` of the environment (contract 5)."""

import os
import sys
import tempfile
import unittest
import warnings
from unittest import mock

from sb_provenance import inventory
from sbprovenance.tree_support import write

FAKE_THIRD_PARTY = "zzfakethird"


def src(*lines):
    return ("\n".join(lines) + "\n").encode("utf-8")


class ImportsBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = os.path.join(os.path.realpath(self._tmp.name), "subject")
        os.makedirs(self.root)

    def parts(self):
        return inventory.build_parts(self.root, None, search_path=[])

    def imports(self):
        return self.parts()[0]["imports"]

    def names(self, area="src"):
        return self.imports()["by_area"].get(area)


class ImportFormTests(ImportsBase):
    def test_plain_import_dotted_and_aliased_count_the_top_level_name(self):
        write(self.root, "src/a.py", src("import os.path", "import json as j", "import re, sys"))
        self.assertEqual(self.names(), {"os": 1, "json": 1, "re": 1, "sys": 1})

    def test_from_import_counts_the_module_not_the_imported_name(self):
        write(self.root, "src/a.py", src("from collections import OrderedDict", "from os.path import join as j"))
        self.assertEqual(self.names(), {"collections": 1, "os": 1})

    def test_relative_imports_count_as_dot(self):
        write(self.root, "src/a.py", src("from . import x", "from .. import y", "from .sub import z", "from ...pkg.mod import w"))
        self.assertEqual(self.names(), {".": 1})

    def test_imports_inside_functions_classes_and_try_blocks(self):
        write(self.root, "src/a.py", src(
            "def f():", "    import json", "class C:", "    def m(self):", "        from re import sub",
            "try:", "    import tomllib", "except ImportError:", "    import tomli as tomllib",
            "if True:", "    import hashlib",
        ))
        self.assertEqual(self.names(), {"json": 1, "re": 1, "tomllib": 1, "tomli": 1, "hashlib": 1})

    def test_number_of_files_importing_not_number_of_statements(self):
        write(self.root, "src/a.py", src("import os", "import os", "from os import path", "def f():", "    import os"))
        write(self.root, "src/b.py", src("import os"))
        write(self.root, "src/c.py", src("import re"))
        self.assertEqual(self.names(), {"os": 2, "re": 1})

    def test_future_import_is_an_import(self):
        write(self.root, "src/a.py", src("from __future__ import annotations"))
        self.assertEqual(self.names(), {"__future__": 1})

    def test_file_without_imports_is_parsed_and_adds_nothing(self):
        write(self.root, "src/a.py", src("X = 1"))
        found = self.imports()
        self.assertEqual(found["files_parsed"], 1)
        self.assertEqual(found["by_area"], {"src": {}})

    def test_only_python_text_files_are_read(self):
        write(self.root, "src/a.txt", src("import os"))
        write(self.root, "src/b.pyi", src("import os"))
        write(self.root, "src/empty.py", b"")
        write(self.root, "src/binary.py", b"\x00\x01import os\n")
        found = self.imports()
        self.assertEqual(found["files_parsed"], 0)
        self.assertEqual(found["by_area"], {})
        self.assertEqual(found["parse_failures"], [])


class DynamicImportTests(ImportsBase):
    def test_literal_dunder_import_and_import_module(self):
        write(self.root, "src/a.py", src(
            "import importlib", "__import__('xml.dom')", "importlib.import_module('json')", "importlib.import_module('.rel', 'pkg')",
        ))
        found = self.imports()
        self.assertEqual(self.names(), {"importlib": 1, "xml": 1, "json": 1, ".": 1})
        self.assertEqual(
            found["dynamic_literal"],
            [
                {"path": "src/a.py", "line": 2, "name": "xml.dom"},
                {"path": "src/a.py", "line": 3, "name": "json"},
                {"path": "src/a.py", "line": 4, "name": ".rel"},
            ],
        )
        self.assertEqual(found["dynamic_nonliteral"], [])

    def test_aliased_importlib_and_from_import_of_import_module(self):
        write(self.root, "src/a.py", src(
            "import importlib as il", "from importlib import import_module as im", "il.import_module('one')", "im('two')",
        ))
        found = self.imports()
        self.assertEqual([item["name"] for item in found["dynamic_literal"]], ["one", "two"])
        self.assertEqual(self.names(), {"importlib": 1, "one": 1, "two": 1})

    def test_builtins_dunder_import_is_a_dynamic_import_through_plain_and_aliased_module(self):
        write(self.root, "src/a.py", src(
            "import builtins", "import builtins as bi", "builtins.__import__('one')", "bi.__import__('two')", "builtins.__import__(name)",
        ))
        found = self.imports()
        self.assertEqual([item["name"] for item in found["dynamic_literal"]], ["one", "two"])
        self.assertEqual(found["dynamic_nonliteral"], ["src/a.py:5"])
        self.assertEqual(self.names(), {"builtins": 1, "one": 1, "two": 1})

    def test_a_module_that_is_not_builtins_or_importlib_has_no_dunder_import(self):
        write(self.root, "src/a.py", src("import os", "os.__import__('one')", "other.__import__('two')"))
        self.assertEqual(self.imports()["dynamic_literal"], [])
        self.assertEqual(self.imports()["dynamic_nonliteral"], [])

    def test_keyword_argument_name_is_read(self):
        write(self.root, "src/a.py", src("import importlib", "importlib.import_module(name='kw')"))
        self.assertEqual([item["name"] for item in self.imports()["dynamic_literal"]], ["kw"])

    def test_non_literal_dynamic_imports_are_listed_as_path_and_line(self):
        write(self.root, "src/a.py", src(
            "import importlib", "name = 'x'", "importlib.import_module(name)", "__import__(name)", "__import__()",
            "importlib.import_module('a' + 'b')", "__import__('')",
        ))
        found = self.imports()
        self.assertEqual(found["dynamic_nonliteral"], ["src/a.py:3", "src/a.py:4", "src/a.py:5", "src/a.py:6", "src/a.py:7"])
        self.assertEqual(found["dynamic_literal"], [])
        self.assertEqual(self.names(), {"importlib": 1})

    def test_other_objects_with_a_similar_method_name_are_not_dynamic_imports(self):
        write(self.root, "src/a.py", src("loader.import_module('x')", "self.__import__('y')", "import_module('z')"))
        found = self.imports()
        self.assertEqual((found["dynamic_literal"], found["dynamic_nonliteral"]), ([], []))
        self.assertEqual(self.names(), {})

    def test_non_literal_lines_are_ordered_numerically_not_as_text(self):
        write(self.root, "src/a.py", src(*(["x = 1"] * 8 + ["__import__(n)", "__import__(m)"])))
        self.assertEqual(self.imports()["dynamic_nonliteral"], ["src/a.py:9", "src/a.py:10"])

    def test_dynamic_import_lists_are_sorted_by_path_then_line(self):
        write(self.root, "src/b.py", src("__import__('q')"))
        write(self.root, "src/a.py", src("x = 1", "__import__('p')", "__import__(n)"))
        found = self.imports()
        self.assertEqual([(i["path"], i["line"]) for i in found["dynamic_literal"]], [("src/a.py", 2), ("src/b.py", 1)])
        self.assertEqual(found["dynamic_nonliteral"], ["src/a.py:3"])


class FailureAndLimitTests(ImportsBase):
    def test_syntax_error_goes_to_parse_failures_with_the_class_name_only(self):
        marker = "Marker" + "Word"
        write(self.root, "src/bad.py", src("import json", "def broken(:", "    " + marker))
        write(self.root, "src/good.py", src("import re"))
        found = self.imports()
        self.assertEqual(found["parse_failures"], [{"path": "src/bad.py", "exception": "SyntaxError"}])
        self.assertEqual(self.names(), {"re": 1})
        self.assertEqual(found["files_parsed"], 1)
        self.assertNotIn(marker, repr(self.parts()))

    def test_warnings_in_source_do_not_become_failures_under_error_filters(self):
        write(self.root, "src/esc.py", src("import json", "PATTERN = '\\d+'"))
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            found = self.imports()
        self.assertEqual(found["parse_failures"], [])
        self.assertEqual(self.names(), {"json": 1})

    def test_a_utf8_byte_order_mark_is_accepted_like_cpython_does(self):
        write(self.root, "src/bom.py", b"\xef\xbb\xbf" + src("import json", "from . import x"))
        found = self.imports()
        self.assertEqual(found["parse_failures"], [])
        self.assertEqual(found["files_parsed"], 1)
        self.assertEqual(self.names(), {"json": 1, ".": 1})

    def test_only_one_leading_mark_is_dropped_a_second_one_is_a_syntax_error(self):
        write(self.root, "src/bom2.py", b"\xef\xbb\xbf\xef\xbb\xbf" + src("import json"))
        found = self.imports()
        self.assertEqual(found["parse_failures"], [{"path": "src/bom2.py", "exception": "SyntaxError"}])
        self.assertEqual(found["by_area"], {})

    def test_a_mark_in_the_middle_of_a_file_is_not_stripped(self):
        write(self.root, "src/mid.py", b"import json\n\xef\xbb\xbfimport re\n")
        self.assertEqual([item["path"] for item in self.imports()["parse_failures"]], ["src/mid.py"])

    def test_deeply_nested_source_is_a_failure_not_a_crash(self):
        write(self.root, "src/deep.py", ("x = " + "(" * 400 + "1" + ")" * 400 + "\n").encode("ascii"))
        failures = self.imports()["parse_failures"]
        self.assertEqual([item["path"] for item in failures], ["src/deep.py"])
        self.assertTrue(failures[0]["exception"].isidentifier())

    def test_large_python_file_is_skipped_and_reported_with_size(self):
        big = b"import json\n" + b"#" * (2 * 1024 * 1024)
        write(self.root, "src/big.py", big)
        found = self.imports()
        self.assertEqual(found["skipped_large"], [{"path": "src/big.py", "size": len(big)}])
        self.assertEqual(found["by_area"], {})
        self.assertEqual(found["files_parsed"], 0)

    def flaky_open(self, fail_from):
        """An open_file seam that raises on the fail_from-th open of any path ending in b.py."""
        real = inventory.walk.open_file
        counts = {}

        def flaky(path):
            if os.fsdecode(path).endswith("b.py"):
                counts["n"] = counts.get("n", 0) + 1
                if counts["n"] >= fail_from:
                    raise PermissionError(13, "denied")
            return real(path)

        return flaky

    def test_file_unreadable_for_the_walk_is_reported_and_the_run_goes_on(self):
        write(self.root, "src/a.py", src("import json"))
        write(self.root, "src/b.py", src("import re"))
        write(self.root, "src/c.txt", src("not python"))
        with mock.patch.object(inventory.walk, "open_file", self.flaky_open(1)):
            found = self.imports()
        self.assertEqual(found["unreadable"], [{"path": "src/b.py", "errno": "EACCES"}])
        self.assertEqual(found["by_area"], {"src": {"json": 1}})

    def test_file_that_becomes_unreadable_after_the_walk_is_reported_and_the_run_goes_on(self):
        write(self.root, "src/a.py", src("import json"))
        write(self.root, "src/b.py", src("import re"))
        with mock.patch.object(inventory.walk, "open_file", self.flaky_open(2)):
            found = self.imports()
        self.assertEqual(found["unreadable"], [{"path": "src/b.py", "errno": "EACCES"}])
        self.assertEqual(found["by_area"], {"src": {"json": 1}})
        self.assertEqual(found["files_parsed"], 1)

    def test_a_python_file_of_exactly_the_limit_is_parsed_one_byte_more_is_skipped(self):
        from sb_provenance import limits

        head = b"import json\n"
        write(self.root, "src/exact.py", head + b"#" * (limits.MAX_CONTENT_BYTES - len(head)))
        found = self.imports()
        self.assertEqual(found["skipped_large"], [])
        self.assertEqual(found["by_area"], {"src": {"json": 1}})
        write(self.root, "src/over.py", head + b"#" * (limits.MAX_CONTENT_BYTES - len(head) + 1))
        self.assertEqual([item["path"] for item in self.imports()["skipped_large"]], ["src/over.py"])

    def test_files_in_excluded_directories_are_ignored(self):
        write(self.root, "src/a.py", src("import json"))
        write(self.root, ".git/hooks/x.py", src("import socket"))
        write(self.root, "src/__pycache__/y.py", src("import socket"))
        write(self.root, "src/__pycache__/z.pyc", b"\x00bytecode")
        self.assertEqual(self.names(), {"json": 1})
        self.assertEqual(self.imports()["files_parsed"], 1)

    def test_symlinked_python_file_is_not_read(self):
        write(self.root, "real/a.py", src("import json"))
        os.symlink(os.path.join(self.root, "real", "a.py"), os.path.join(self.root, "src_link.py"))
        self.assertEqual(self.imports()["files_parsed"], 1)
        self.assertNotIn("(root)", self.imports()["by_area"])


class AreaGroupingTests(ImportsBase):
    def test_area_is_first_path_component_and_root_files_are_root(self):
        write(self.root, "setup_like.py", src("import os"))
        write(self.root, "src/pkg/mod.py", src("import re"))
        write(self.root, "scripts/tool.py", src("import json"))
        self.assertEqual(self.imports()["by_area"], {"(root)": {"os": 1}, "scripts": {"json": 1}, "src": {"re": 1}})

    def test_tests_are_split_one_level_further(self):
        write(self.root, "tests/lifecycle/test_a.py", src("import os"))
        write(self.root, "tests/lifecycle/deep/test_b.py", src("import re"))
        write(self.root, "tests/sbprocessing/test_c.py", src("import json"))
        write(self.root, "tests/test_top.py", src("import sys"))
        self.assertEqual(
            self.imports()["by_area"],
            {
                "tests": {"sys": 1},
                "tests/lifecycle": {"os": 1, "re": 1},
                "tests/sbprocessing": {"json": 1},
            },
        )

    def test_a_directory_that_merely_starts_with_tests_is_a_normal_area(self):
        write(self.root, "tests_extra/x.py", src("import os"))
        self.assertEqual(list(self.imports()["by_area"]), ["tests_extra"])

    def test_area_keys_are_sorted_by_utf8_bytes(self):
        write(self.root, "b/x.py", src("import os"))
        write(self.root, "B/x.py", src("import os"))
        write(self.root, "tests/z/x.py", src("import os"))
        write(self.root, "tests/a/x.py", src("import os"))
        self.assertEqual(list(self.imports()["by_area"]), ["B", "b", "tests/a", "tests/z"])


class ClassificationTests(ImportsBase):
    def classification(self):
        return self.parts()[1]["import_classification"]

    def build(self):
        write(self.root, "src/mypkg/__init__.py", src("import os", "from . import sibling", "import " + FAKE_THIRD_PARTY))
        write(self.root, "src/mymod.py", src("X = 1"))
        write(self.root, "installer/instpkg/__init__.py", src("import mypkg", "import json"))
        write(self.root, "processing/procpkg/a.py", src("import instpkg"))
        write(self.root, "provenance/provpkg/a.py", src("import procpkg"))
        write(self.root, "scripts/tool.py", src("import provpkg", "import mymod"))
        write(self.root, "tests/helperpkg/__init__.py", src("import mypkg"))
        write(self.root, "tests/helper_mod.py", src("X = 2"))
        write(self.root, "tests/lifecycle/test_a.py", src("import helperpkg", "import helper_mod", "import unittest", "import lifecycle"))

    def test_three_sorted_lists_per_area(self):
        self.build()
        found = self.classification()
        self.assertEqual(found["src"], {"stdlib": ["os"], "first_party": ["."], "third_party": [FAKE_THIRD_PARTY]})
        for area, lists in found.items():
            self.assertEqual(sorted(lists), ["first_party", "stdlib", "third_party"], area)
            for name in ("stdlib", "first_party", "third_party"):
                self.assertEqual(lists[name], sorted(lists[name], key=lambda item: item.encode("utf-8")), area)

    def test_first_party_names_come_from_the_listed_source_directories(self):
        self.build()
        found = self.classification()
        self.assertEqual(found["installer"], {"stdlib": ["json"], "first_party": ["mypkg"], "third_party": []})
        self.assertEqual(found["processing"]["first_party"], ["instpkg"])
        self.assertEqual(found["provenance"]["first_party"], ["procpkg"])
        self.assertEqual(found["scripts"], {"stdlib": [], "first_party": ["mymod", "provpkg"], "third_party": []})

    def test_tests_may_import_top_level_names_under_tests_and_tests_packages(self):
        self.build()
        found = self.classification()["tests/lifecycle"]
        self.assertEqual(found["first_party"], ["helper_mod", "helperpkg", "lifecycle"])
        self.assertEqual(found["stdlib"], ["unittest"])
        self.assertEqual(found["third_party"], [])

    def test_a_name_that_is_not_defined_anywhere_is_third_party(self):
        write(self.root, "src/a.py", src("import " + FAKE_THIRD_PARTY, "from " + FAKE_THIRD_PARTY + ".sub import x", "import os"))
        self.assertEqual(self.classification()["src"]["third_party"], [FAKE_THIRD_PARTY])

    def test_directories_outside_the_listed_roots_do_not_define_first_party_names(self):
        write(self.root, "docs/helperx/__init__.py", src("X = 1"))
        write(self.root, "src/a.py", src("import helperx"))
        self.assertEqual(self.classification()["src"]["third_party"], ["helperx"])

    def test_decision_uses_the_stdlib_names_of_the_running_interpreter(self):
        write(self.root, "src/a.py", src("import os", "import " + FAKE_THIRD_PARTY))
        original = sys.stdlib_module_names
        try:
            sys.stdlib_module_names = frozenset(set(original) | {FAKE_THIRD_PARTY})
            self.assertEqual(self.classification()["src"], {"stdlib": ["os", FAKE_THIRD_PARTY], "first_party": [], "third_party": []})
        finally:
            sys.stdlib_module_names = original

    def test_only_stdlib_name_counts_are_in_result_and_classes_only_in_environment(self):
        self.build()
        result, environment = self.parts()
        self.assertNotIn("import_classification", result)
        self.assertNotIn("stdlib", repr(result["imports"]))
        self.assertIn("import_classification", environment)
        self.assertEqual(set(result["imports"]["by_area"]), set(environment["import_classification"]))

    def test_result_is_identical_when_the_stdlib_set_changes(self):
        self.build()
        before = self.parts()[0]
        original = sys.stdlib_module_names
        try:
            sys.stdlib_module_names = frozenset(set(original) | {FAKE_THIRD_PARTY})
            after = self.parts()[0]
        finally:
            sys.stdlib_module_names = original
        self.assertEqual(before, after)

    def test_first_party_names_helper(self):
        paths = [
            "src/pkg/a.py", "src/mod.py", "src/data.txt", "src/not-ident/x.py", "installer/ipkg/__init__.py",
            "tests/tpkg/x.py", "tests/tmod.py", "tests/lifecycle/sub/y.py", "docs/other/z.py", "top.py", "scripts/s.py",
            "src/dataonly/table.json", "src/notes", "tests/fixtures/sample.txt",
        ]
        self.assertEqual(
            inventory.first_party_names(paths),
            {"pkg", "mod", "ipkg", "tpkg", "tmod", "lifecycle", "s"},
        )

    def test_classify_helper_priority_dot_stdlib_first_party_third_party(self):
        found = inventory.classify_names(["os", ".", "mine", "other"], {"mine", "os"}, frozenset({"os"}))
        self.assertEqual(found, {"stdlib": ["os"], "first_party": [".", "mine"], "third_party": ["other"]})


if __name__ == "__main__":
    unittest.main()
