"""The manifest command result (contract 4) on synthetic trees."""

import getpass
import hashlib
import json
import os
import re
import socket
import tempfile
import unittest

from sb_provenance import manifest, output, walk
from sbprovenance.tree_support import build_synthetic_tree, td_digest_gnu, write

RESULT_KEYS = [
    "assets", "by_area", "byte_count", "excluded", "file_count", "files", "kinds", "license_named_files",
    "odd_names", "symlinks", "tree_digest", "unreadable",
]
ASSET_KEYS = ["archive", "data", "database", "document", "font", "image", "model", "other_binary"]


def digest_of(files):
    text = "".join("%s  ./%s\n" % (sha, path) for path, sha in files)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ManifestResultTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = build_synthetic_tree(self._tmp.name)
        self.result = manifest.build_result(self.root)
        self.files = {entry["path"]: entry for entry in self.result["files"]}

    def test_result_keys_exactly(self):
        self.assertEqual(sorted(self.result), RESULT_KEYS)
        self.assertEqual(sorted(manifest.RESULT_KEYS), RESULT_KEYS)

    def test_result_is_plain_json_data(self):
        self.assertEqual(json.loads(json.dumps(self.result)), self.result)

    def test_file_entries(self):
        entry = self.files["a.txt"]
        self.assertEqual(entry, {"path": "a.txt", "sha256": hashlib.sha256(b"lower\n").hexdigest(), "size": 6,
                                 "kind": "text", "lines": 1})
        self.assertEqual(self.files["bin/data.dat"], {"path": "bin/data.dat", "sha256": hashlib.sha256(b"\x00\x01\x02").hexdigest(),
                                                      "size": 3, "kind": "binary"})
        self.assertNotIn("lines", self.files["bin/data.dat"])
        self.assertNotIn("lines", self.files["empty.txt"])
        self.assertEqual(self.files["empty.txt"]["kind"], "empty")
        self.assertEqual(self.files["empty.txt"]["sha256"], hashlib.sha256(b"").hexdigest())

    def test_files_sorted_by_utf8_bytes(self):
        listed = [entry["path"] for entry in self.result["files"]]
        self.assertEqual(listed, sorted(listed, key=lambda p: p.encode("utf-8")))
        self.assertEqual(
            [p for p in listed if p.endswith(".txt") and "/" not in p],
            ["B.txt", "a b.txt", "a.txt", "empty.txt", "\u00e9.txt"],
        )
        self.assertLess(listed.index("a b.txt"), listed.index("a.txt"))
        self.assertLess(listed.index("a.txt"), listed.index("a/x.txt"))
        self.assertLess(listed.index("B.txt"), listed.index("a b.txt"))
        self.assertEqual(listed[-1], "\u00e9.txt")

    def test_counts_and_kinds(self):
        self.assertEqual(self.result["file_count"], len(self.result["files"]))
        self.assertEqual(self.result["byte_count"], sum(entry["size"] for entry in self.result["files"]))
        self.assertEqual(self.result["kinds"], {"text": 6, "empty": 2, "binary": 2, "symlink": 3})
        self.assertEqual(self.result["file_count"], 10)

    def test_tree_digest_matches_its_definition(self):
        pairs = [(entry["path"], entry["sha256"]) for entry in self.result["files"]]
        self.assertEqual(self.result["tree_digest"], digest_of(pairs))
        self.assertEqual(manifest.compute_tree_digest(self.result["files"]), self.result["tree_digest"])

    def test_tree_digest_equals_gnu_recipe_td(self):
        gnu = td_digest_gnu(self.root)
        if gnu is None:
            self.skipTest("GNU find/sort/xargs/sha256sum not available on this platform")
        self.assertEqual(self.result["tree_digest"], gnu)

    def test_odd_names_do_not_enter_the_digest(self):
        before = self.result["tree_digest"]
        write(self.root, "new\nline.txt", b"x")
        write(self.root, "back\\slash.txt", b"x")
        write(self.root, "car\rriage.txt", b"x")
        again = manifest.build_result(self.root)
        self.assertEqual(again["tree_digest"], before)
        self.assertEqual(again["file_count"], self.result["file_count"])
        self.assertEqual(again["odd_names"], ["back\\x5cslash.txt", "car\\x0driage.txt", "new\\x0aline.txt"])
        gnu = td_digest_gnu(self.root)
        if gnu is not None:
            # GNU escapes these names, so the plain recipe differs; that is exactly why they are set aside.
            self.assertNotEqual(gnu, before)

    def test_digest_changes_with_content_and_with_path(self):
        before = self.result["tree_digest"]
        write(self.root, "a.txt", b"changed\n")
        self.assertNotEqual(manifest.build_result(self.root)["tree_digest"], before)
        write(self.root, "a.txt", b"lower\n")
        self.assertEqual(manifest.build_result(self.root)["tree_digest"], before)
        os.rename(os.path.join(self.root, "a.txt"), os.path.join(self.root, "c.txt"))
        self.assertNotEqual(manifest.build_result(self.root)["tree_digest"], before)

    def test_non_bytecode_file_inside_pycache_is_not_listed(self):
        self.assertNotIn("sub/__pycache__/notes.txt", self.files)
        self.assertEqual(self.result["excluded"]["pycache_dirs"], 2)

    def test_excluded_counts(self):
        self.assertEqual(self.result["excluded"], {"git_dirs": 1, "pycache_dirs": 2, "bytecode_files": 3})

    def test_symlinks_recorded_not_followed(self):
        self.assertEqual(
            self.result["symlinks"],
            [{"path": "dangling", "target": "nowhere/at/all"}, {"path": "link_dir", "target": "sub"},
             {"path": "link_file", "target": "a.txt"}],
        )
        self.assertFalse([p for p in self.files if p.startswith("link_")])

    def test_by_area(self):
        areas = self.result["by_area"]
        self.assertEqual(sorted(areas), ["(root)", "a", "bin", "sub"])
        self.assertEqual(sorted(areas["(root)"]), ["bytes", "files", "python_files", "python_lines", "text_lines"])
        self.assertEqual(areas["(root)"]["files"], 5)  # B.txt a.txt a b.txt empty.txt \u00e9.txt
        self.assertEqual(areas["sub"], {"files": 2, "bytes": 19, "python_files": 2, "python_lines": 2, "text_lines": 2})
        self.assertEqual(areas["bin"], {"files": 2, "bytes": 5, "python_files": 0, "python_lines": 0, "text_lines": 0})
        self.assertEqual(areas["a"], {"files": 1, "bytes": 7, "python_files": 0, "python_lines": 0, "text_lines": 1})
        self.assertEqual(areas["(root)"]["text_lines"], 4)  # text lines count for every text file, not only .py
        self.assertEqual((areas["(root)"]["python_files"], areas["(root)"]["python_lines"]), (0, 0))
        total_files = sum(area["files"] for area in areas.values())
        total_bytes = sum(area["bytes"] for area in areas.values())
        self.assertEqual((total_files, total_bytes), (self.result["file_count"], self.result["byte_count"]))
        self.assertEqual(list(areas), sorted(areas, key=lambda name: name.encode("utf-8")))

    def test_assets_follow_the_extension_table(self):
        write(self.root, "pics/logo.PNG", b"\x89PNG")
        write(self.root, "pics/icon.svg", b"<svg/>\n")
        write(self.root, "m/w.onnx", b"\x00")
        write(self.root, "m/state.pkl", b"\x80")
        write(self.root, "z/pack.zip", b"PK\x03\x04")
        write(self.root, "z/lib.whl", b"PK")
        write(self.root, "d/x.sqlite3", b"SQLite")
        write(self.root, "f/a.woff2", b"wOF2")
        write(self.root, "t/rows.csv", b"a,b\n")
        write(self.root, "doc/r.pdf", b"%PDF")
        write(self.root, "misc/unknown.xyz", b"\xff\xfe")
        write(self.root, "misc/text.xyz", b"fine\n")
        assets = manifest.build_result(self.root)["assets"]
        self.assertEqual(sorted(assets), ASSET_KEYS)
        self.assertEqual(assets["image"], ["pics/icon.svg", "pics/logo.PNG"])
        self.assertEqual(assets["model"], ["bin/blob.bin", "m/state.pkl", "m/w.onnx"])
        self.assertEqual(assets["archive"], ["z/lib.whl", "z/pack.zip"])
        self.assertEqual(assets["database"], ["d/x.sqlite3"])
        self.assertEqual(assets["font"], ["f/a.woff2"])
        self.assertEqual(assets["data"], ["t/rows.csv"])
        self.assertEqual(assets["document"], ["doc/r.pdf"])
        self.assertEqual(assets["other_binary"], ["bin/data.dat", "misc/unknown.xyz"])

    def test_assets_for_this_synthetic_tree(self):
        # bin/blob.bin is a "model" extension; bin/data.dat is other_binary; everything else is empty.
        self.assertEqual(
            self.result["assets"],
            {"image": [], "model": ["bin/blob.bin"], "archive": [], "database": [], "font": [], "data": [],
             "document": [], "other_binary": ["bin/data.dat"]},
        )

    def test_license_named_files(self):
        self.assertEqual(self.result["license_named_files"], [])
        for rel in ("LICENSE", "sub/Copying.txt", "docs/notice.md", "AUTHORS", "x/COPYRIGHT", "LICENSE-APACHE", "sub/my_license"):
            write(self.root, rel, b"x\n")
        os.symlink("LICENSE", os.path.join(self.root, "licence.link"))
        found = manifest.build_result(self.root)["license_named_files"]
        self.assertEqual(
            found, ["AUTHORS", "LICENSE", "docs/notice.md", "licence.link", "sub/Copying.txt", "x/COPYRIGHT"]
        )

    def test_unreadable_is_reported_and_leaves_the_digest_of_the_rest(self):
        from unittest import mock

        real_open = walk.open_file

        def fake(path):
            if os.path.basename(os.fsdecode(path)) == "a.txt":
                raise PermissionError(13, "denied")
            return real_open(path)

        with mock.patch.object(walk, "open_file", side_effect=fake):
            result = manifest.build_result(self.root)
        self.assertEqual(result["unreadable"], [{"path": "a.txt", "errno": "EACCES"}])
        self.assertNotIn("a.txt", [entry["path"] for entry in result["files"]])
        self.assertEqual(result["file_count"], self.result["file_count"] - 1)
        self.assertNotEqual(result["tree_digest"], self.result["tree_digest"])
        self.assertEqual(self.result["unreadable"], [])

    def test_empty_tree(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "e")
            os.mkdir(root)
            result = manifest.build_result(root)
            self.assertEqual(result["file_count"], 0)
            self.assertEqual(result["files"], [])
            self.assertEqual(result["tree_digest"], hashlib.sha256(b"").hexdigest())
            self.assertEqual(result["by_area"], {})
            self.assertEqual(result["kinds"], {"text": 0, "empty": 0, "binary": 0, "symlink": 0})

    def test_big_file_is_hashed_in_chunks(self):
        data = (b"0123456789abcdef" * 1024 + b"\n") * 200  # about 3.3 MB, more than the 2 MiB content-scan limit
        write(self.root, "big.txt", data)
        entry = {e["path"]: e for e in manifest.build_result(self.root)["files"]}["big.txt"]
        self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual((entry["size"], entry["kind"], entry["lines"]), (len(data), "text", 200))


class ManifestEnvelopeTests(unittest.TestCase):
    def test_envelope_inputs_and_no_environment_leak(self):
        with tempfile.TemporaryDirectory() as base:
            root = build_synthetic_tree(base)
            os.symlink(base, os.path.join(root, "abs_link"))
            envelope = manifest.build_envelope(root)
            self.assertEqual(envelope["command"], "manifest")
            self.assertEqual(envelope["inputs"], {"root": "tree"})
            text = output.canonical_json(envelope) + output.render_markdown(envelope)
            forbidden = [base, os.path.realpath(base), socket.gethostname(), os.getcwd()]
            try:
                forbidden.append(getpass.getuser())
            except Exception:
                pass
            for needle in forbidden:
                if len(needle) > 3:
                    self.assertNotIn(needle, text, needle)
            self.assertFalse(re.search(r"\b\d{4}-\d\d-\d\d[T ]\d\d:\d\d", text))
            self.assertFalse(re.search(r'"/[A-Za-z]', text))
            self.assertEqual(envelope["result"], manifest.build_result(root))

    def test_result_is_identical_for_the_same_content_at_another_place(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            first = manifest.build_envelope(build_synthetic_tree(one))
            second = manifest.build_envelope(build_synthetic_tree(two))
            self.assertEqual(first, second)
            self.assertEqual(output.canonical_json(first), output.canonical_json(second))

    def test_root_label_is_the_real_basename_even_for_dot(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, "labelled")
            write(root, "a.txt", b"x")
            old = os.getcwd()
            os.chdir(root)
            try:
                envelope = manifest.build_envelope(".")
            finally:
                os.chdir(old)
            self.assertEqual(envelope["inputs"], {"root": "labelled"})


if __name__ == "__main__":
    unittest.main()
