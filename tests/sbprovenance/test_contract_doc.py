"""docs/provenance/TOOL_CONTRACT.md is the verbatim contract; code constants must agree with it."""

import hashlib
import os
import re
import unittest

from sb_provenance import cli, limits
from sbprovenance import REPO_ROOT

DOC_PATH = os.path.join(REPO_ROOT, "docs", "provenance", "TOOL_CONTRACT.md")
# Pinned once when the file was created from the contract comment. Any edit to the contract text must be a
# deliberate, reviewed change of this constant.
DOC_SHA256 = "5eb9f2e98cfb09076346b4ee0ed9a6d95ae6b1f5c4c9a3ad75bcaf3fd1841dfa"
DOC_BYTES = 21789


def read_doc_bytes():
    with open(DOC_PATH, "rb") as handle:
        return handle.read()


class ContractDocTests(unittest.TestCase):
    def setUp(self):
        self.data = read_doc_bytes()
        self.text = self.data.decode("utf-8")

    def test_file_exists_and_hash_is_pinned(self):
        self.assertTrue(os.path.isfile(DOC_PATH))
        self.assertEqual(hashlib.sha256(self.data).hexdigest(), DOC_SHA256)
        self.assertEqual(len(self.data), DOC_BYTES)

    def test_one_final_newline_and_no_trailing_whitespace(self):
        self.assertTrue(self.data.endswith(b"\n"))
        self.assertFalse(self.data.endswith(b"\n\n"))
        self.assertEqual(self.text.rstrip() + "\n", self.text)
        self.assertNotIn("\r", self.text)

    def test_title_and_required_headings_in_order(self):
        self.assertTrue(self.text.startswith("# PV TOOL CONTRACT v1 FULL TEXT"))
        headings = re.findall(r"^## (\d+)\. ", self.text, flags=re.MULTILINE)
        self.assertEqual(headings, [str(n) for n in range(1, 11)])
        for n in range(1, 11):
            self.assertIn("\n## %d. " % n, self.text)

    def test_limit_sentences_equal_the_code_constants(self):
        found = dict(re.findall(r"^\s*- (LIM_[A-Z_]+)[^:\n]*: `([^`\n]+)`$", self.text, flags=re.MULTILINE))
        self.assertEqual(
            found,
            {
                "LIM_NO_PROOF": limits.LIM_NO_PROOF,
                "LIM_NOT_LEGAL": limits.LIM_NOT_LEGAL,
                "LIM_INDICATOR": limits.LIM_INDICATOR,
                "LIM_SIMILARITY": limits.LIM_SIMILARITY,
            },
        )
        self.assertIn("`limits` additionally says: `%s`" % limits.LIM_SAMPLE, self.text)

    def test_limit_order_in_the_doc_is_the_order_of_the_code(self):
        positions = [self.text.index(s) for s in (limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR)]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(list(limits.BASE_LIMITS), [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR])

    def test_exit_code_line_matches_cli(self):
        start = self.text.index("### 3.2 Exit codes\n") + len("### 3.2 Exit codes\n")
        line = self.text[start:self.text.index("\n", start)]
        parts = {int(m.group(1)): m.group(2) for m in re.finditer(r"(?:^|; )(\d) ([^;]*)", line)}
        self.assertEqual(sorted(parts), [cli.EXIT_OK, cli.EXIT_INTERNAL, cli.EXIT_USAGE, cli.EXIT_REFUSAL, cli.EXIT_CLASSIFY])
        self.assertTrue(parts[cli.EXIT_OK].startswith("done"))
        self.assertTrue(parts[cli.EXIT_INTERNAL].startswith("unexpected internal error"))
        self.assertTrue(parts[cli.EXIT_USAGE].startswith("usage error"))
        self.assertTrue(parts[cli.EXIT_REFUSAL].startswith("refusal"))
        self.assertTrue(parts[cli.EXIT_CLASSIFY].startswith("`classify-check`"))

    def test_command_list_matches_cli(self):
        start = self.text.index("- Commands:\n") + len("- Commands:\n")
        block = self.text[start:self.text.index("- Python subset AD-2", start)]
        usages = re.findall(r"^  - `([^`]+)`", block, flags=re.MULTILINE)
        self.assertEqual([u.split(" ")[0] for u in usages], list(cli.COMMANDS))
        self.assertEqual(usages, [cli.COMMAND_USAGE[name] for name in cli.COMMANDS])

    def test_module_list_matches_the_files_this_build_provides(self):
        match = re.search(r"Modules: ([^\n]+)", self.text)
        modules = re.findall(r"`([^`]+\.py)`", match.group(1))
        self.assertEqual(
            modules,
            ["__init__.py", "__main__.py", "cli.py", "limits.py", "walk.py", "kinds.py", "output.py", "manifest.py",
             "inventory.py", "textscan.py", "similarity.py", "sample.py"],
        )
        package = os.path.join(REPO_ROOT, "provenance", "sb_provenance")
        for name in modules[:8]:
            self.assertTrue(os.path.isfile(os.path.join(package, name)), name)

    def test_envelope_constants_agree_with_the_doc(self):
        from sb_provenance import output

        self.assertIn('`schema` (`"%s"`)' % output.SCHEMA, self.text)
        self.assertIn('`tool_version` (`"%s"`)' % output.TOOL_VERSION, self.text)

    def test_doc_contains_no_secret_shaped_literal(self):
        # The contract only talks about patterns; it must not carry a literal that looks like a credential.
        marker = "BEGIN " + "PRIVATE"
        self.assertNotIn(marker, self.text)
        self.assertIsNone(re.search(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", self.text))
        self.assertIsNone(re.search(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b", self.text))


if __name__ == "__main__":
    unittest.main()
