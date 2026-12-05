"""AD-2 Python subset over provenance/: nothing that differs between CPython 3.11 and 3.12+ under -W error."""

import ast
import os
import re
import unittest

from sbprovenance import PROVENANCE_DIR

# Assembled from fragments: this file must not contain the banned spellings itself.
BANNED = {
    "as_uri": "as" + "_uri",
    "glob": r"\." + "gl" + r"ob\(",
    "rglob": r"\." + "rgl" + r"ob\(",
    "utcnow": "utc" + "now",
    "batched": "bat" + "ched",
    "type alias statement": r"^\s*ty" + r"pe\s+[A-Za-z_]\w*\s*(?:\[[^\]]*\])?\s*=",
    "pathlib walk": r"(?<!os)\." + "wa" + r"lk\(",
    "datetime.UTC alias": r"\bdatetime\.U" + r"TC\b",
    "ast.Str": r"\bast\.(?:Str|Num|Bytes|NameConstant|Ellipsis)\b",
    "asyncio.get_event_loop": "get_event" + "_loop",
}


def sources():
    found = {}
    for directory, directories, files in os.walk(PROVENANCE_DIR):
        directories.sort()
        for name in sorted(files):
            if name.endswith(".py"):
                path = os.path.join(directory, name)
                with open(path, encoding="utf-8") as handle:
                    found[os.path.relpath(path, PROVENANCE_DIR)] = handle.read()
    return found


def offences(text):
    found = []
    for label, pattern in BANNED.items():
        for number, line in enumerate(text.splitlines(), 1):
            if re.search(pattern, line):
                found.append((label, number))
    return found


class PySubsetTests(unittest.TestCase):
    def test_sources_exist(self):
        self.assertGreaterEqual(len(sources()), 8)

    def test_no_banned_api_in_provenance(self):
        problems = {path: offences(text) for path, text in sources().items() if offences(text)}
        self.assertEqual(problems, {})

    def test_every_banned_pattern_is_caught_by_the_scanner(self):
        samples = {
            "as_uri": "p.as" + "_uri()",
            "glob": "p.gl" + "ob('*')",
            "rglob": "p.rgl" + "ob('*')",
            "utcnow": "datetime.utc" + "now()",
            "batched": "itertools.bat" + "ched(x, 2)",
            "type alias statement": "ty" + "pe Alias = int",
            "pathlib walk": "p.wa" + "lk()",
            "datetime.UTC alias": "datetime.U" + "TC",
            "ast.Str": "ast." + "Str",
            "asyncio.get_event_loop": "asyncio.get_event" + "_loop()",
        }
        self.assertEqual(sorted(samples), sorted(BANNED))
        for label, line in samples.items():
            self.assertIn(label, [name for name, _ in offences(line + "\n")], line)
        self.assertEqual(offences("type_name = 1\nos.wa" + "lk(x)\nresult = types.x\n"), [])

    def test_sources_parse_under_the_oldest_supported_grammar(self):
        for path, text in sources().items():
            ast.parse(text, filename=path, feature_version=(3, 11))


if __name__ == "__main__":
    unittest.main()
