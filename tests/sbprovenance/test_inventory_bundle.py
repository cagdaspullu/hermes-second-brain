"""inventory: the `bundle` block of the result (contract 5) on synthetic bundles, wheels and zipapps.

Every archive is a zip built here with zipfile from invented members; nothing real and nothing licence-shaped is
stored. The bundle builders at the top are also used by test_inventory_cli (import the module, not the cases).
"""

import base64
import csv
import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from unittest import mock

from sb_provenance import inventory
from sbprovenance.tree_support import listing, snapshot, write

FIRST_PARTY = {"sbfirst", "demo"}
BUNDLE_KEYS = [
    "expected_missing", "extra_files", "files", "other_entries", "provenance_json", "pyz", "sha256sums_check", "wheel",
]


# ---- builders (shared with test_inventory_cli) ----

def b64_hash(data):
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def record_text(members, skip=(), overrides=None):
    """RECORD text for {name: bytes}: a row per member, the RECORD row itself without hash and size."""
    overrides = overrides or {}
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    for name in sorted(members):
        if name in skip or name.endswith(".dist-info/RECORD"):
            continue
        data = members[name]
        writer.writerow(overrides.get(name, (name, b64_hash(data), str(len(data)))))
    for name in sorted(n for n in members if n.endswith(".dist-info/RECORD")):
        writer.writerow((name, "", ""))
    return buffer.getvalue()


def metadata_text(extra=()):
    lines = ["Metadata-Version: 2.1", "Name: demo-pkg", "Version: 1.0", "Requires-Python: >=3.12"]
    lines.extend(extra)
    return "\n".join(lines) + "\n\nbody text is not a header\n"


def wheel_members(extra_metadata=(), extra_files=None, entry_points="[console_scripts]\ndemo = demo.cli:main\n"):
    """{member name: bytes} of a synthetic wheel with a consistent RECORD."""
    members = {
        "demo/__init__.py": b"VALUE = 1\n",
        "demo/cli.py": b"def main():\n    return 0\n",
        "demo_pkg-1.0.dist-info/METADATA": metadata_text(extra_metadata).encode("utf-8"),
        "demo_pkg-1.0.dist-info/WHEEL": b"Wheel-Version: 1.0\nTag: py3-none-any\n",
        "demo_pkg-1.0.dist-info/entry_points.txt": entry_points.encode("utf-8"),
        "demo_pkg-1.0.dist-info/top_level.txt": b"demo\n",
    }
    members.update(extra_files or {})
    members["demo_pkg-1.0.dist-info/RECORD"] = b""
    members["demo_pkg-1.0.dist-info/RECORD"] = record_text(members).encode("utf-8")
    return members


def write_zip(path, members, order=None, prefix=b""):
    """Write a zip of {name: bytes}; `prefix` (a shebang line) goes in front like a zipapp has."""
    buffer = io.BytesIO()
    buffer.write(prefix)
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for name in order or sorted(members):
            archive.writestr(zipfile.ZipInfo(name, date_time=(2023, 11, 14, 22, 13, 20)), members[name])
    with open(path, "wb") as handle:
        handle.write(buffer.getvalue())


def sums_text(directory, names):
    lines = []
    for name in sorted(names):
        with open(os.path.join(directory, name), "rb") as handle:
            lines.append("%s  %s\n" % (hashlib.sha256(handle.read()).hexdigest(), name))
    return "".join(lines)


def build_bundle(base, name="bundle", wheel=None, pyz=None, with_sums=True, with_provenance=True, extra=None):
    """A synthetic bundle directory: wheel, zipapp, SKILL.md, PROVENANCE.json and SHA256SUMS (over all but itself)."""
    bundle = os.path.join(base, name)
    os.makedirs(bundle)
    write_zip(os.path.join(bundle, "demo_pkg-1.0-py3-none-any.whl"), wheel if wheel is not None else wheel_members())
    pyz_members = pyz if pyz is not None else {"__main__.py": b"import sbfirst\n", "sbfirst/__init__.py": b"X = 1\n"}
    write_zip(os.path.join(bundle, "installer.pyz"), pyz_members, prefix=b"#!/usr/bin/env python3\n")
    write(bundle, "SKILL.md", b"skill text\n")
    if with_provenance:
        write(bundle, "PROVENANCE.json", b'{"schema_version": 1, "release_status": "x", "files": []}\n')
    for rel, data in (extra or {}).items():
        write(bundle, rel, data)
    if with_sums:
        listed = [n for n in os.listdir(bundle) if os.path.isfile(os.path.join(bundle, n)) and n not in (extra or {})]
        write(bundle, "SHA256SUMS", sums_text(bundle, listed).encode("ascii"))
    return bundle


def sha(data):
    return hashlib.sha256(data).hexdigest()


class BundleBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)

    def inspect(self, bundle):
        return inventory.inspect_bundle(bundle, FIRST_PARTY)


class BundleFilesAndSumsTests(BundleBase):
    def test_keys_and_file_entries(self):
        bundle = build_bundle(self.base)
        found = self.inspect(bundle)
        self.assertEqual(sorted(found), BUNDLE_KEYS)
        names = [entry["name"] for entry in found["files"]]
        self.assertEqual(names, ["PROVENANCE.json", "SHA256SUMS", "SKILL.md", "demo_pkg-1.0-py3-none-any.whl", "installer.pyz"])
        skill = [entry for entry in found["files"] if entry["name"] == "SKILL.md"][0]
        self.assertEqual(skill, {"name": "SKILL.md", "size": 11, "sha256": sha(b"skill text\n")})
        self.assertEqual(found["expected_missing"], [])
        self.assertEqual(found["extra_files"], [])
        self.assertEqual(found["other_entries"], [])
        self.assertEqual(json.loads(json.dumps(found)), found)

    def test_consistent_sums_are_all_ok(self):
        found = self.inspect(build_bundle(self.base))["sha256sums_check"]
        self.assertTrue(found["present"])
        self.assertEqual([line["status"] for line in found["lines"]], ["ok"] * 4)
        self.assertEqual([line["name"] for line in found["lines"]], ["PROVENANCE.json", "SKILL.md", "demo_pkg-1.0-py3-none-any.whl", "installer.pyz"])
        self.assertEqual(found["unlisted_files"], [])

    def test_tampered_line_is_a_mismatch_with_both_digests(self):
        bundle = build_bundle(self.base)
        path = os.path.join(bundle, "SHA256SUMS")
        with open(path, encoding="ascii") as handle:
            text = handle.read()
        old = sha(b"skill text\n")
        new = "0" * 64
        with open(path, "w", encoding="ascii") as handle:
            handle.write(text.replace(old, new))
        lines = {line["name"]: line for line in self.inspect(bundle)["sha256sums_check"]["lines"]}
        self.assertEqual(lines["SKILL.md"]["status"], "mismatch")
        self.assertEqual((lines["SKILL.md"]["expected"], lines["SKILL.md"]["actual"]), (new, old))
        self.assertEqual(lines["installer.pyz"]["status"], "ok")

    def test_file_changed_after_the_sums_were_written_is_a_mismatch(self):
        bundle = build_bundle(self.base)
        write(bundle, "SKILL.md", b"changed\n")
        lines = {line["name"]: line["status"] for line in self.inspect(bundle)["sha256sums_check"]["lines"]}
        self.assertEqual(lines["SKILL.md"], "mismatch")

    def test_listed_but_absent_file_is_missing(self):
        bundle = build_bundle(self.base)
        with open(os.path.join(bundle, "SHA256SUMS"), "a", encoding="ascii") as handle:
            handle.write("%s  gone.bin\n%s  ../outside.txt\n" % ("1" * 64, "2" * 64))
        lines = {line["name"]: line for line in self.inspect(bundle)["sha256sums_check"]["lines"]}
        self.assertEqual(lines["gone.bin"]["status"], "missing")
        self.assertIsNone(lines["gone.bin"]["actual"])
        self.assertEqual(lines["../outside.txt"]["status"], "missing")

    def test_extra_file_is_reported_and_is_unlisted(self):
        bundle = build_bundle(self.base)
        write(bundle, "stray.txt", b"stray\n")
        found = self.inspect(bundle)
        self.assertEqual(found["extra_files"], ["stray.txt"])
        self.assertEqual(found["sha256sums_check"]["unlisted_files"], ["stray.txt"])
        self.assertIn("stray.txt", [entry["name"] for entry in found["files"]])

    def test_a_file_name_that_is_not_utf8_is_an_extra_file_with_an_escaped_name_not_a_crash(self):
        bundle = build_bundle(self.base)
        raw = os.fsencode(bundle) + b"/bad\xffname"
        try:
            with open(raw, "wb") as handle:
                handle.write(b"odd\n")
        except OSError:
            self.skipTest("file system refuses a non-UTF-8 name")
        found = self.inspect(bundle)
        self.assertEqual(found["extra_files"], ["bad\\xffname"])
        self.assertEqual(found["sha256sums_check"]["unlisted_files"], ["bad\\xffname"])
        entry = [item for item in found["files"] if item["name"] == "bad\\xffname"]
        self.assertEqual(entry, [{"name": "bad\\xffname", "size": 4, "sha256": sha(b"odd\n")}])
        self.assertEqual(json.loads(json.dumps(found)), found)

    def test_non_utf8_names_sort_the_same_way_on_every_run(self):
        bundle = build_bundle(self.base)
        for tail in (b"\xfe", b"\xff", b"a"):
            with open(os.fsencode(bundle) + b"/z" + tail, "wb") as handle:
                handle.write(b"x")
        found = self.inspect(bundle)
        self.assertEqual(found["extra_files"], ["za", "z\\xfe", "z\\xff"])  # raw byte order

    def test_names_sort_by_their_raw_bytes_a_stray_byte_before_the_valid_sequence_it_prefixes(self):
        bundle = build_bundle(self.base)
        for tail in (b"\xc3\xa9", b"\xc3"):
            with open(os.fsencode(bundle) + b"/z" + tail, "wb") as handle:
                handle.write(b"x")
        found = self.inspect(bundle)
        self.assertEqual(found["extra_files"], ["z\\xc3", "z\\xc3\\xa9"])

    def test_the_sort_key_of_a_lone_surrogate_that_is_not_a_stray_byte_does_not_crash(self):
        self.assertEqual(inventory._utf8_key("a\udcff"), b"a\xff")
        self.assertEqual(inventory._utf8_key("a\ud800"), b"a\xed\xa0\x80")

    def test_missing_expected_files_are_named(self):
        bundle = build_bundle(self.base, with_sums=False, with_provenance=False)
        os.remove(os.path.join(bundle, "SKILL.md"))
        os.remove(os.path.join(bundle, "installer.pyz"))
        found = self.inspect(bundle)
        self.assertEqual(found["expected_missing"], ["*.pyz", "PROVENANCE.json", "SHA256SUMS", "SKILL.md"])
        self.assertEqual(found["sha256sums_check"], {"present": False, "lines": [], "unlisted_files": []})
        self.assertEqual(found["provenance_json"], {"present": False, "sha256": None, "top_level_keys": None})
        self.assertIsNone(found["pyz"])
        self.assertIsNotNone(found["wheel"])

    def test_malformed_sums_lines_are_reported_with_their_number(self):
        bundle = build_bundle(self.base)
        with open(os.path.join(bundle, "SHA256SUMS"), "a", encoding="ascii") as handle:
            handle.write("not a checksum line\n\n" + "A" * 64 + "  upper.txt\n")
        found = self.inspect(bundle)["sha256sums_check"]["lines"]
        bad = [line for line in found if line["status"] == "malformed"]
        self.assertEqual([line["line"] for line in bad], [5, 7])
        self.assertTrue(all("name" not in line for line in bad))

    def test_sums_file_that_is_not_utf8_is_a_problem_not_a_crash(self):
        bundle = build_bundle(self.base)
        write(bundle, "SHA256SUMS", b"\xff\xfe\xfd\n")
        found = self.inspect(bundle)["sha256sums_check"]
        self.assertEqual(found["lines"], [])
        self.assertEqual(found["problem"], "not UTF-8")

    def test_directories_and_symlinks_inside_the_bundle_are_listed_not_followed(self):
        bundle = build_bundle(self.base)
        os.makedirs(os.path.join(bundle, "nested"))
        write(bundle, "nested/inner.txt", b"inner\n")
        os.symlink("SKILL.md", os.path.join(bundle, "link.md"))
        found = self.inspect(bundle)
        self.assertEqual(found["other_entries"], [{"name": "link.md", "kind": "symlink"}, {"name": "nested", "kind": "directory"}])
        self.assertNotIn("inner.txt", json.dumps(found))
        self.assertNotIn("link.md", [entry["name"] for entry in found["files"]])

    def test_provenance_json_sha_and_sorted_top_level_keys_without_interpretation(self):
        bundle = build_bundle(self.base)
        write(bundle, "PROVENANCE.json", b'{"zeta": 1, "alpha": {"inner": 2}, "mid": []}')
        found = self.inspect(bundle)["provenance_json"]
        self.assertEqual(found, {"present": True, "sha256": sha(b'{"zeta": 1, "alpha": {"inner": 2}, "mid": []}'),
                                 "top_level_keys": ["alpha", "mid", "zeta"]})

    def test_provenance_json_invalid_or_not_an_object(self):
        bundle = build_bundle(self.base)
        write(bundle, "PROVENANCE.json", b"{broken")
        self.assertEqual(self.inspect(bundle)["provenance_json"]["problem"], "JSONDecodeError")
        self.assertIsNone(self.inspect(bundle)["provenance_json"]["top_level_keys"])
        write(bundle, "PROVENANCE.json", b"[1, 2]")
        self.assertEqual(self.inspect(bundle)["provenance_json"]["problem"], "not an object")


class WheelTests(BundleBase):
    def wheel(self, **kwargs):
        return self.inspect(build_bundle(self.base, wheel=wheel_members(**kwargs)))["wheel"]

    def test_members_dist_info_and_consistent_record(self):
        members = wheel_members()
        found = self.inspect(build_bundle(self.base, wheel=members))["wheel"]
        self.assertEqual(found["name"], "demo_pkg-1.0-py3-none-any.whl")
        self.assertEqual(found["member_count"], len(members))
        self.assertEqual([m["name"] for m in found["members"]], sorted(members))
        first = found["members"][0]
        self.assertEqual(first, {"name": "demo/__init__.py", "size": 10, "sha256": sha(b"VALUE = 1\n")})
        self.assertEqual(
            found["dist_info_members"],
            ["demo_pkg-1.0.dist-info/METADATA", "demo_pkg-1.0.dist-info/RECORD", "demo_pkg-1.0.dist-info/WHEEL",
             "demo_pkg-1.0.dist-info/entry_points.txt", "demo_pkg-1.0.dist-info/top_level.txt"],
        )
        self.assertEqual(found["record_check"], {"present": True, "ok": True, "checked": len(members) - 1, "failures": []})

    def test_metadata_headers(self):
        found = self.wheel(extra_metadata=("License: Other", "License-Expression: LicenseRef-X", "Requires-Dist: alpha>=1",
                                           "Requires-Dist: beta; extra == 'x'", "Classifier: Topic :: Utilities",
                                           "Classifier: License :: Other/Proprietary License"))["metadata"]
        self.assertEqual(found["Name"], "demo-pkg")
        self.assertEqual(found["Version"], "1.0")
        self.assertEqual(found["Requires-Python"], ">=3.12")
        self.assertEqual(found["License"], "Other")
        self.assertEqual(found["License-Expression"], "LicenseRef-X")
        self.assertEqual(found["Requires-Dist"], ["alpha>=1", "beta; extra == 'x'"])
        self.assertEqual(found["License-Classifiers"], ["License :: Other/Proprietary License"])

    def test_absent_headers_are_null_or_empty_lists_never_guessed(self):
        found = self.wheel()["metadata"]
        self.assertIsNone(found["License"])
        self.assertIsNone(found["License-Expression"])
        self.assertEqual(found["Requires-Dist"], [])
        self.assertEqual(found["License-Classifiers"], [])

    def test_body_text_is_not_read_as_headers(self):
        members = wheel_members()
        members["demo_pkg-1.0.dist-info/METADATA"] = b"Name: demo-pkg\nVersion: 1.0\n\nLicense: from the body\nRequires-Dist: body\n"
        members["demo_pkg-1.0.dist-info/RECORD"] = record_text(members).encode("utf-8")
        found = self.inspect(build_bundle(self.base, wheel=members))["wheel"]["metadata"]
        self.assertIsNone(found["License"])
        self.assertEqual(found["Requires-Dist"], [])

    def test_a_long_licence_header_is_cut_with_its_length(self):
        long_value = "word " * 100
        found = self.wheel(extra_metadata=("License: " + long_value,))["metadata"]["License"]
        self.assertTrue(found.endswith("...[len=%d]" % len(long_value.strip())))
        self.assertLess(len(found), 230)

    def test_entry_points_and_top_level_lines(self):
        found = self.wheel(entry_points="[console_scripts]\n\ndemo = demo.cli:main\n")
        self.assertEqual(found["entry_points"], ["[console_scripts]", "demo = demo.cli:main"])
        self.assertEqual(found["top_level"], ["demo"])

    def test_member_changed_after_record_fails_the_check_and_names_the_member(self):
        members = wheel_members()
        changed = dict(members)
        changed["demo/cli.py"] = b"def main():\n    return 9\n"  # same size, different bytes
        found = self.inspect(build_bundle(self.base, wheel=changed))["wheel"]["record_check"]
        self.assertFalse(found["ok"])
        self.assertEqual(found["failures"], [{"name": "demo/cli.py", "reason": "hash mismatch"}])

    def test_size_change_is_named_too(self):
        changed = wheel_members()
        changed["demo/cli.py"] = changed["demo/cli.py"] + b"# more\n"
        found = self.inspect(build_bundle(self.base, wheel=changed))["wheel"]["record_check"]
        self.assertEqual(sorted((f["name"], f["reason"]) for f in found["failures"]),
                         [("demo/cli.py", "hash mismatch"), ("demo/cli.py", "size mismatch")])

    def test_member_not_in_record_and_record_row_without_member(self):
        members = wheel_members()
        members["demo/extra.py"] = b"Y = 2\n"
        members["demo_pkg-1.0.dist-info/RECORD"] = record_text(members, skip=("demo/extra.py",)).encode("utf-8")
        text = members["demo_pkg-1.0.dist-info/RECORD"].decode("utf-8") + "demo/ghost.py,sha256=AAAA,3\n"
        members["demo_pkg-1.0.dist-info/RECORD"] = text.encode("utf-8")
        found = self.inspect(build_bundle(self.base, wheel=members))["wheel"]["record_check"]
        self.assertEqual(sorted((f["name"], f["reason"]) for f in found["failures"]),
                         [("demo/extra.py", "not in RECORD"), ("demo/ghost.py", "missing member")])

    def test_padded_base64_hash_in_record_is_accepted(self):
        members = wheel_members()
        padded = b64_hash(members["demo/cli.py"]) + "="
        rows = record_text(members, overrides={"demo/cli.py": ("demo/cli.py", padded, str(len(members["demo/cli.py"])))})
        members["demo_pkg-1.0.dist-info/RECORD"] = rows.encode("utf-8")
        found = self.inspect(build_bundle(self.base, wheel=members))["wheel"]["record_check"]
        self.assertEqual(found["failures"], [])

    def test_unsupported_hash_algorithm_and_bad_rows(self):
        members = wheel_members()
        rows = record_text(members, overrides={"demo/cli.py": ("demo/cli.py", "md5=abc", "27")}) + "just-one-field\n"
        members["demo_pkg-1.0.dist-info/RECORD"] = rows.encode("utf-8")
        failures = self.inspect(build_bundle(self.base, wheel=members))["wheel"]["record_check"]["failures"]
        reasons = sorted((f.get("name"), f["reason"]) for f in failures)
        self.assertIn(("demo/cli.py", "unsupported hash algorithm"), reasons)
        self.assertTrue(any(reason == "bad row" for _, reason in reasons))

    def test_record_row_without_hash_for_a_member_other_than_record_fails(self):
        members = wheel_members()
        rows = record_text(members, overrides={"demo/cli.py": ("demo/cli.py", "", "")})
        members["demo_pkg-1.0.dist-info/RECORD"] = rows.encode("utf-8")
        failures = self.inspect(build_bundle(self.base, wheel=members))["wheel"]["record_check"]["failures"]
        self.assertEqual(failures, [{"name": "demo/cli.py", "reason": "no hash"}])

    def test_record_itself_is_excluded_from_the_check(self):
        found = self.wheel()["record_check"]
        self.assertTrue(found["ok"])
        self.assertNotIn("RECORD", " ".join(f["name"] for f in found["failures"]))

    def test_wheel_without_record(self):
        members = wheel_members()
        del members["demo_pkg-1.0.dist-info/RECORD"]
        found = self.inspect(build_bundle(self.base, wheel=members))["wheel"]["record_check"]
        self.assertEqual(found, {"present": False, "ok": False, "checked": 0, "failures": []})

    def test_extra_dist_info_member_is_listed(self):
        found = self.wheel(extra_files={"demo_pkg-1.0.dist-info/EXTRA.txt": b"x\n"})
        self.assertIn("demo_pkg-1.0.dist-info/EXTRA.txt", found["dist_info_members"])
        self.assertEqual(len(found["dist_info_members"]), 6)

    def test_directory_entries_are_members_but_not_dist_info_files_and_not_checked(self):
        found = self.wheel(extra_files={"demo_pkg-1.0.dist-info/": b"", "demo/": b""})
        self.assertIn("demo_pkg-1.0.dist-info/", [m["name"] for m in found["members"]])
        self.assertNotIn("demo_pkg-1.0.dist-info/", found["dist_info_members"])
        self.assertEqual(len(found["dist_info_members"]), 5)
        self.assertEqual(found["record_check"]["failures"], [])

    def test_directory_entries_absent_from_record_do_not_fail_and_are_not_counted_as_checked(self):
        members = wheel_members()
        record = members["demo_pkg-1.0.dist-info/RECORD"].decode("utf-8")
        with_dirs = dict(members, **{"demo/": b"", "demo_pkg-1.0.dist-info/": b""})
        with_dirs["demo_pkg-1.0.dist-info/RECORD"] = record.encode("utf-8")
        found = self.inspect(build_bundle(self.base, wheel=with_dirs))["wheel"]
        self.assertEqual(found["member_count"], len(members) + 2)
        self.assertEqual(found["record_check"], {"present": True, "ok": True, "checked": len(members) - 1, "failures": []})

    def test_wheel_without_metadata_member(self):
        members = wheel_members()
        del members["demo_pkg-1.0.dist-info/METADATA"]
        members["demo_pkg-1.0.dist-info/RECORD"] = record_text(members).encode("utf-8")
        found = self.inspect(build_bundle(self.base, wheel=members))["wheel"]
        self.assertIsNone(found["metadata"])

    def test_not_a_zip_is_a_problem_not_a_crash(self):
        bundle = build_bundle(self.base)
        write(bundle, "demo_pkg-1.0-py3-none-any.whl", b"this is not a zip file")
        found = self.inspect(bundle)["wheel"]
        self.assertEqual(found, {"name": "demo_pkg-1.0-py3-none-any.whl", "problem": "BadZipFile"})

    def test_corrupt_member_is_reported_with_a_null_hash(self):
        bundle = build_bundle(self.base)
        path = os.path.join(bundle, "demo_pkg-1.0-py3-none-any.whl")
        with open(path, "rb") as handle:
            data = bytearray(handle.read())
        offset = data.index(b"VALUE = 1")
        data[offset] ^= 0x01  # stored member: the CRC no longer matches
        with open(path, "wb") as handle:
            handle.write(bytes(data))
        found = self.inspect(bundle)["wheel"]
        entry = [m for m in found["members"] if m["name"] == "demo/__init__.py"][0]
        self.assertIsNone(entry["sha256"])
        self.assertEqual(entry["problem"], "BadZipFile")
        self.assertEqual(found["record_check"]["failures"], [{"name": "demo/__init__.py", "reason": "unreadable"}])

    def test_two_wheels_first_is_read_other_is_extra(self):
        bundle = build_bundle(self.base)
        write_zip(os.path.join(bundle, "zzz-2.0-py3-none-any.whl"), wheel_members())
        found = self.inspect(bundle)
        self.assertEqual(found["wheel"]["name"], "demo_pkg-1.0-py3-none-any.whl")
        self.assertEqual(found["extra_files"], ["zzz-2.0-py3-none-any.whl"])


class ZipappTests(BundleBase):
    def pyz(self, members):
        return self.inspect(build_bundle(self.base, pyz=members))["pyz"]

    def test_members_main_and_top_level_names_all_first_party(self):
        found = self.pyz({"__main__.py": b"import sbfirst\n", "sbfirst/__init__.py": b"X = 1\n", "sbfirst/sub/a.py": b"Y = 2\n"})
        self.assertEqual(found["name"], "installer.pyz")
        self.assertEqual(found["member_count"], 3)
        self.assertEqual([m["name"] for m in found["members"]], ["__main__.py", "sbfirst/__init__.py", "sbfirst/sub/a.py"])
        self.assertEqual(found["members"][0], {"name": "__main__.py", "size": 15, "sha256": sha(b"import sbfirst\n")})
        self.assertTrue(found["has_main"])
        self.assertEqual(found["top_level_names"], ["__main__.py", "sbfirst"])
        self.assertEqual(found["non_first_party_members"], [])

    def test_the_entry_point_module_is_exempt_even_if_the_tree_does_not_define_it(self):
        bundle = build_bundle(self.base, pyz={"__main__.py": b"x\n"})
        found = inventory.inspect_bundle(bundle, set())["pyz"]
        self.assertEqual(found["non_first_party_members"], [])
        found = inventory.inspect_bundle(build_bundle(self.base, name="b2", pyz={"sub/__main__.py": b"x\n"}), set())["pyz"]
        self.assertEqual(found["non_first_party_members"], ["sub/__main__.py"])

    def test_without_main(self):
        found = self.pyz({"sbfirst/__init__.py": b"X = 1\n"})
        self.assertFalse(found["has_main"])
        self.assertEqual(found["top_level_names"], ["sbfirst"])

    def test_non_first_party_top_level_name_lists_every_member_under_it(self):
        found = self.pyz({"__main__.py": b"x\n", "sbfirst/a.py": b"x\n", "outsider/b.py": b"x\n", "outsider/deep/c.py": b"x\n", "data.txt": b"x\n"})
        self.assertEqual(found["top_level_names"], ["__main__.py", "data.txt", "outsider", "sbfirst"])
        self.assertEqual(found["non_first_party_members"], ["data.txt", "outsider/b.py", "outsider/deep/c.py"])

    def test_top_level_module_file_of_a_first_party_name_is_first_party(self):
        found = self.pyz({"demo.py": b"x\n", "__main__.py": b"x\n"})
        self.assertEqual(found["non_first_party_members"], [])

    def test_zipapp_shebang_prefix_is_handled(self):
        self.assertEqual(self.pyz({"__main__.py": b"x\n"})["member_count"], 1)

    def test_not_a_zip_is_a_problem_not_a_crash(self):
        bundle = build_bundle(self.base)
        write(bundle, "installer.pyz", b"#!/bin/sh\nnot a zip\n")
        self.assertEqual(self.inspect(bundle)["pyz"], {"name": "installer.pyz", "problem": "BadZipFile"})


class NothingIsExtractedTests(BundleBase):
    def test_no_new_file_in_the_temp_tree_or_the_working_directory(self):
        evil = {"__main__.py": b"x\n", "../escape.txt": b"escape\n", "/abs_member.txt": b"abs\n", "sbfirst/a.py": b"x\n"}
        wheel = wheel_members(extra_files={"../escape_wheel.txt": b"escape\n"})
        bundle = build_bundle(self.base, wheel=wheel, pyz=evil)
        before = snapshot(self.base)
        cwd_before = listing(os.getcwd())
        with mock.patch.object(zipfile.ZipFile, "extract", side_effect=AssertionError("extract")), \
                mock.patch.object(zipfile.ZipFile, "extractall", side_effect=AssertionError("extractall")):
            found = self.inspect(bundle)
        self.assertEqual(snapshot(self.base), before)
        self.assertEqual(listing(os.getcwd()), cwd_before)
        self.assertIn("../escape.txt", [m["name"] for m in found["pyz"]["members"]])
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.base), "escape.txt")))
        self.assertFalse(os.path.exists("/abs_member.txt"))

    def test_the_bundle_directory_is_left_untouched(self):
        bundle = build_bundle(self.base)
        before = snapshot(bundle)
        self.inspect(bundle)
        self.assertEqual(snapshot(bundle), before)


class BundleInPartsTests(BundleBase):
    def test_bundle_block_only_with_a_bundle_and_first_party_from_the_tree(self):
        root = os.path.join(self.base, "subject")
        write(root, "installer/sbfirst/__init__.py", b"X = 1\n")
        bundle = build_bundle(self.base)
        without = inventory.build_parts(root, None, search_path=[])[0]
        with_bundle = inventory.build_parts(root, bundle, search_path=[])[0]
        self.assertNotIn("bundle", without)
        self.assertEqual(sorted(with_bundle["bundle"]), BUNDLE_KEYS)
        self.assertEqual(with_bundle["bundle"]["pyz"]["non_first_party_members"], [])
        self.assertEqual({k: v for k, v in with_bundle.items() if k != "bundle"}, without)

    def test_a_pyz_name_that_the_tree_does_not_define_is_flagged(self):
        root = os.path.join(self.base, "subject")
        write(root, "installer/other/__init__.py", b"X = 1\n")
        bundle = build_bundle(self.base)
        found = inventory.build_parts(root, bundle, search_path=[])[0]["bundle"]["pyz"]
        self.assertEqual(found["non_first_party_members"], ["sbfirst/__init__.py"])


if __name__ == "__main__":
    unittest.main()
