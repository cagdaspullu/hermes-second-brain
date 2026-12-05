"""Manifest model (schema_version 1): round trip, strict validation, limits; drift rules."""

import json
import unittest

from sb_installer.domain.drift import Observation, find_drift
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.manifest import (Entry, Manifest, SkillOption, manifest_from_bytes, manifest_to_bytes,
                                           MAX_ENTRIES, MAX_MANIFEST_BYTES)
from sb_installer.domain.tree import TreeEntry

ROOT = "/r"
SHA = "a" * 64
SHA2 = "b" * 64
ID = "0.1.0-aaaaaaaaaaaa"
OLD = "0.0.9-bbbbbbbbbbbb"


def sample_entries(version_id=ID):
    base = f"versions/{version_id}"
    return tuple(sorted(_sample_entries(base), key=lambda e: e.path))


def _sample_entries(base):
    return (
        Entry("current", "symlink", None, target=base),
        Entry(base, "dir", "0755"),
        Entry(f"{base}/venv", "dir", "0755"),
        Entry(f"{base}/venv/pyvenv.cfg", "file", "0644", sha256=SHA),
        Entry(f"{base}/venv/bin", "dir", "0755"),
        Entry(f"{base}/venv/bin/python", "symlink", None, target="/usr/bin/python3"),
        Entry(f"{base}/venv/bin/second-brain", "file", "0755", sha256=SHA2),
    )


def sample_manifest(**overrides):
    values = dict(package_name="hermes-second-brain", package_version="0.1.0", wheel_file_name="hermes_second_brain-0.1.0-py3-none-any.whl",
                  wheel_sha256=SHA, version_id=ID, previous_id=None, pip_version="24.0", python_version="3.12.1",
                  root=ROOT, root_realpath_at_install=ROOT, bin_link="/b/second-brain", skill=None,
                  skill_dir_realpath_at_install=None, entries=sample_entries())
    values.update(overrides)
    return Manifest(**values)


def entry_of(document, path):
    return next(e for e in document["entries"] if e["path"] == path)


PYVENV = f"versions/{ID}/venv/pyvenv.cfg"
VERSION_DIR = f"versions/{ID}"


def tamper(mutate):
    document = json.loads(manifest_to_bytes(sample_manifest()))
    mutate(document)
    return json.dumps(document).encode()


class ManifestRoundTripTest(unittest.TestCase):
    def test_round_trip_preserves_every_field(self):
        skill = SkillOption(dir="/s", sha256=SHA2, created_dir=True)
        extra = (Entry("/b/second-brain", "symlink", None, target="/r/current/venv/bin/second-brain"),
                 Entry("/s/second-brain", "dir", "0755"), Entry("/s/second-brain/SKILL.md", "file", "0644", sha256=SHA2))
        entries = tuple(sorted(sample_entries() + extra, key=lambda e: e.path))
        manifest = sample_manifest(skill=skill, skill_dir_realpath_at_install="/s", entries=entries, previous_id=None)

        self.assertEqual(manifest_from_bytes(manifest_to_bytes(manifest)), manifest)

    def test_serialisation_has_the_documented_top_level_keys_and_is_deterministic(self):
        data = manifest_to_bytes(sample_manifest())

        self.assertEqual(data, manifest_to_bytes(sample_manifest()))
        self.assertEqual(set(json.loads(data)), {
            "schema_version", "package", "wheel", "version_id", "previous_id", "pip_version", "python_version", "root",
            "root_realpath_at_install", "options", "skill_dir_realpath_at_install", "entries"})

    def test_entries_are_written_sorted_by_path(self):
        shuffled = tuple(reversed(sample_entries()))

        paths = [e["path"] for e in json.loads(manifest_to_bytes(sample_manifest(entries=shuffled)))["entries"]]

        self.assertEqual(paths, sorted(paths))

    def test_entry_vocabulary_per_kind(self):
        by_kind = {e["kind"]: e for e in json.loads(manifest_to_bytes(sample_manifest()))["entries"]}

        self.assertEqual(set(by_kind["file"]), {"path", "kind", "mode", "sha256"})
        self.assertEqual(set(by_kind["symlink"]), {"path", "kind", "target"})
        self.assertEqual(set(by_kind["dir"]), {"path", "kind", "mode"})


class ManifestValidationTest(unittest.TestCase):
    def assert_rejected(self, data):
        with self.assertRaises(InstallerError) as caught:
            manifest_from_bytes(data)
        self.assertEqual(caught.exception.code, "manifest_invalid")

    def test_rejects_garbage_and_wrong_shapes(self):
        for data in (b"", b"not json", b"[]", b'{"schema_version": 1}', b"\xff"):
            with self.subTest(data=data):
                self.assert_rejected(data)

    def test_rejects_unknown_schema_version(self):
        self.assert_rejected(tamper(lambda d: d.update(schema_version=2)))

    def test_rejects_unknown_top_level_and_entry_keys(self):
        self.assert_rejected(tamper(lambda d: d.update(extra=1)))
        self.assert_rejected(tamper(lambda d: entry_of(d, "current").update(extra=1)))

    def test_rejects_bad_kinds_modes_hashes_and_missing_fields(self):
        mutations = {
            "kind": lambda d: entry_of(d, VERSION_DIR).update(kind="socket"),
            "mode": lambda d: entry_of(d, VERSION_DIR).update(mode="rwx"),
            "sha": lambda d: entry_of(d, PYVENV).update(sha256="xyz"),
            "file without sha": lambda d: entry_of(d, PYVENV).pop("sha256"),
            "symlink without target": lambda d: entry_of(d, "current").pop("target"),
            "wheel sha": lambda d: d["wheel"].update(sha256="zz"),
        }
        for label, mutate in mutations.items():
            with self.subTest(label):
                self.assert_rejected(tamper(mutate))

    def test_rejects_unsafe_paths(self):
        for path in ("versions/../etc", "../x", "", "versions//x", "versions/./x", "versions/" + ID + "/a\x00b",
                     "other/x", "versions/other-id/x", "/etc/passwd"):
            with self.subTest(path=path):
                self.assert_rejected(tamper(lambda d, p=path: entry_of(d, PYVENV).update(path=p)))

    def test_rejects_duplicate_paths(self):
        self.assert_rejected(tamper(lambda d: d["entries"].append(dict(entry_of(d, PYVENV)))))

    def test_rejects_a_version_id_that_is_not_a_plain_name(self):
        self.assert_rejected(tamper(lambda d: d.update(version_id="../x")))

    def test_limits_on_size_and_entry_count(self):
        self.assert_rejected(b" " * (MAX_MANIFEST_BYTES + 1))
        many = tuple(Entry(f"versions/{ID}/venv/f{n}", "file", "0644", sha256=SHA) for n in range(MAX_ENTRIES + 1))
        with self.assertRaises(InstallerError) as caught:
            manifest_to_bytes(sample_manifest(entries=many))
        self.assertEqual(caught.exception.code, "manifest_invalid")


def observed(entries, root=ROOT):
    """A faithful observation of `entries` as they exist on disk."""
    tree = {}
    for entry in entries:
        path = entry.path if entry.path.startswith("/") else f"{root}/{entry.path}"
        tree[path] = TreeEntry(path, entry.kind, entry.mode, entry.sha256, entry.target)
    listings = {}
    for path in tree:
        parent = path.rsplit("/", 1)[0]
        listings.setdefault(parent, set()).add(path.rsplit("/", 1)[1])
    return Observation(tree, {parent: frozenset(names) for parent, names in listings.items()}, {f"{ROOT}/versions/{ID}": True})


class DriftTest(unittest.TestCase):
    def drift(self, observation, manifest=None):
        return [(f.kind, f.path) for f in find_drift(manifest or sample_manifest(), observation)]

    def test_faithful_observation_has_no_drift(self):
        self.assertEqual(self.drift(observed(sample_entries())), [])

    def test_modified_file_content_and_mode_are_drift(self):
        observation = observed(sample_entries())
        path = f"{ROOT}/versions/{ID}/venv/pyvenv.cfg"
        observation.entries[path] = TreeEntry(path, "file", "0644", SHA2, None)
        mode_path = f"{ROOT}/versions/{ID}/venv/bin/second-brain"
        observation.entries[mode_path] = TreeEntry(mode_path, "file", "0644", SHA2, None)

        self.assertEqual(self.drift(observation), [("modified", mode_path), ("modified", path)])

    def test_missing_entry_is_drift(self):
        observation = observed(sample_entries())
        path = f"{ROOT}/versions/{ID}/venv/pyvenv.cfg"
        observation.entries[path] = None

        self.assertEqual(self.drift(observation), [("missing", path)])

    def test_kind_change_is_modified(self):
        observation = observed(sample_entries())
        path = f"{ROOT}/versions/{ID}/venv/pyvenv.cfg"
        observation.entries[path] = TreeEntry(path, "dir", "0755", None, None)

        self.assertEqual(self.drift(observation), [("modified", path)])

    def test_retargeted_symlink_is_drift(self):
        observation = observed(sample_entries())
        path = f"{ROOT}/current"
        observation.entries[path] = TreeEntry(path, "symlink", None, None, "versions/elsewhere")

        self.assertEqual(self.drift(observation), [("retargeted", path)])

    def test_unmanaged_file_in_a_managed_dir_is_drift_but_pycache_is_not(self):
        observation = observed(sample_entries())
        bin_dir = f"{ROOT}/versions/{ID}/venv/bin"
        observation.listings[bin_dir] = observation.listings[bin_dir] | {"stray", "__pycache__"}

        self.assertEqual(self.drift(observation), [("unmanaged", f"{bin_dir}/stray")])

    def test_unresolvable_base_interpreter_is_drift(self):
        observation = observed(sample_entries())
        observation.interpreter_ok[f"{ROOT}/versions/{ID}"] = False

        self.assertEqual(self.drift(observation), [("base_interpreter_missing", f"{ROOT}/versions/{ID}/venv/bin/python")])

    def test_findings_are_sorted_by_path_then_kind(self):
        observation = observed(sample_entries())
        observation.entries[f"{ROOT}/versions/{ID}/venv/pyvenv.cfg"] = None
        observation.entries[f"{ROOT}/current"] = None

        paths = [path for _, path in self.drift(observation)]

        self.assertEqual(paths, sorted(paths))


if __name__ == "__main__":
    unittest.main()
