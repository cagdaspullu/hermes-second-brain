"""The adapter directory is data only: no code, no network or process capability, and not shipped in the wheel."""

import os
import stat
import tempfile
import tomllib
import unittest
from pathlib import Path

from .adapter_tree_scan import tree_findings
from .skill_files import ADAPTER_ROOT, PROJECT_ROOT


def make_tree(files):
    temporary = tempfile.TemporaryDirectory()
    root = Path(temporary.name)
    for relative, content in files.items():
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text(content, encoding="utf-8")
    return temporary, root


class TreeScanRulesTest(unittest.TestCase):
    def findings_for(self, files):
        temporary, root = make_tree(files)
        self.addCleanup(temporary.cleanup)
        return tree_findings(root)

    def test_a_tree_of_one_markdown_file_with_plain_text_has_no_findings(self):
        self.assertEqual(self.findings_for({"SKILL.md": "# Title\n\nRun the search command.\n"}), [])

    def test_a_python_script_is_a_finding(self):
        self.assertEqual(self.findings_for({"scripts/run.py": "print(1)\n"}), ["scripts/run.py: not a Markdown file"])

    def test_a_shell_script_and_a_file_without_suffix_are_findings(self):
        findings = self.findings_for({"run.sh": "echo hi\n", "helper": "x\n"})

        self.assertEqual(findings, ["helper: not a Markdown file", "run.sh: not a Markdown file"])

    def test_a_shebang_in_a_markdown_file_is_a_finding(self):
        self.assertEqual(self.findings_for({"SKILL.md": "#!/bin/sh\nls\n"}), ["SKILL.md: starts with a shebang"])

    def test_network_and_process_words_in_markdown_are_findings(self):
        samples = ("import socket", "from subprocess import run", "os.system(x)", "curl the page", "wget it", "http://host/x", "https://host/x", "eval(text)", "exec(text)", "ssh host")
        for sample in samples:
            with self.subTest(sample=sample):
                findings = self.findings_for({"SKILL.md": f"text\n{sample}\n"})

                self.assertEqual(len(findings), 1, findings)
                self.assertTrue(findings[0].startswith("SKILL.md:2: "), findings)

    def test_an_executable_file_is_a_finding(self):
        temporary, root = make_tree({"SKILL.md": "text\n"})
        self.addCleanup(temporary.cleanup)
        os.chmod(root / "SKILL.md", 0o755)

        self.assertEqual(tree_findings(root), ["SKILL.md: has an execute permission bit"])

    def test_a_symlink_is_a_finding(self):
        temporary, root = make_tree({"SKILL.md": "text\n"})
        self.addCleanup(temporary.cleanup)
        os.symlink("SKILL.md", root / "LINK.md")

        self.assertEqual(tree_findings(root), ["LINK.md: is a symbolic link"])


class AdapterTreeTest(unittest.TestCase):
    def test_the_adapter_directory_exists(self):
        self.assertTrue(ADAPTER_ROOT.is_dir())

    def test_the_adapter_directory_has_no_code_and_no_network_or_process_capability(self):
        self.assertEqual(tree_findings(ADAPTER_ROOT), [])

    def test_the_adapter_directory_has_no_python_package_marker(self):
        self.assertEqual([p for p in ADAPTER_ROOT.rglob("*") if p.name in ("__init__.py", "__pycache__")], [])

    def test_no_adapter_file_is_executable(self):
        for path in ADAPTER_ROOT.rglob("*"):
            with self.subTest(path=str(path)):
                self.assertFalse(path.stat().st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) and path.is_file())


class WheelDoesNotShipTheAdapterTest(unittest.TestCase):
    def packaging_config(self):
        return tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_packages_come_only_from_src(self):
        setuptools = self.packaging_config()["tool"]["setuptools"]

        self.assertEqual(setuptools["packages"]["find"]["where"], ["src"])
        # WHEEL_V2_CONTRACT section 4: exactly one package-data entry, the packaged skill mirror.
        self.assertEqual(setuptools["package-data"], {"hermes_second_brain.skill_data": ["SKILL.md"]})
        self.assertNotIn("include-package-data", setuptools)
        self.assertNotIn("data-files", setuptools)
        self.assertNotIn("py-modules", setuptools)

    def test_the_adapter_directory_is_not_below_src(self):
        # The only SKILL.md below src is the packaged byte mirror required by
        # WHEEL_V2_CONTRACT sections 1 and 2; the adapter directory itself is
        # still not copied below src.
        found = sorted(p.relative_to(PROJECT_ROOT).as_posix() for p in (PROJECT_ROOT / "src").rglob("SKILL.md"))
        self.assertEqual(found, ["src/hermes_second_brain/skill_data/SKILL.md"])

    def test_no_packaging_file_mentions_the_adapter_directory(self):
        for name in ("pyproject.toml", "MANIFEST.in", "setup.cfg", "setup.py"):
            path = PROJECT_ROOT / name
            if path.exists():
                with self.subTest(name=name):
                    self.assertNotIn("adapters/hermes", path.read_text(encoding="utf-8"))

    def test_the_package_source_does_not_read_the_skill_directory(self):
        for path in (PROJECT_ROOT / "src").rglob("*.py"):
            with self.subTest(path=str(path.relative_to(PROJECT_ROOT))):
                self.assertNotIn("hermes/skills", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
