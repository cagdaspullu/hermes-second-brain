"""backup.json (schema 1): the hashed index of a transaction's backup. Pure unit tests."""

import json
import unittest

from sb_installer.domain.backup_record import MAX_RECORD_BYTES, BackupItem, BackupRecord, record_from_bytes, record_to_bytes
from sb_installer.domain.errors import InstallerError

TXN = "20261125T120000Z-00000001"
V1 = "0.1.0-" + "a" * 12
V2 = "0.1.1-" + "b" * 12
HEX = "c" * 64


def items():
    return (BackupItem("manifest.json", "file", sha256=HEX, mode="0600", size=10),
            BackupItem("current", "symlink", target="versions/" + V1),
            BackupItem("SKILL.md", "file", sha256="d" * 64, mode="0644", size=5))


def make(**changes):
    values = dict(txn=TXN, operation="upgrade", from_id=V1, to_id=V2, skill_owned_before=True, skill_dir_created=False,
                  bin_link_created=False, items=items())
    values.update(changes)
    return BackupRecord(**values)


def doc(record=None):
    return json.loads(record_to_bytes(record or make()).decode("utf-8"))


def encode(document):
    return json.dumps(document).encode("utf-8")


class RoundTripTest(unittest.TestCase):
    def test_a_record_survives_bytes_and_back(self):
        self.assertEqual(record_from_bytes(record_to_bytes(make())), make())

    def test_the_key_set_is_exactly_the_documented_one(self):
        self.assertEqual(set(doc()), {"schema_version", "txn", "operation", "from_id", "to_id", "skill_owned_before", "skill_dir_created",
                                      "bin_link_created", "items"})
        self.assertEqual(set(doc()["items"][0]), {"name", "kind", "sha256", "mode", "size"})
        self.assertEqual(set(doc()["items"][1]), {"name", "kind", "target"})

    def test_a_first_install_has_no_from_id_and_no_items_is_allowed(self):
        record = make(operation="install", from_id=None, items=())

        self.assertEqual(record_from_bytes(record_to_bytes(record)), record)

    def test_an_uninstall_has_no_to_id(self):
        record = make(operation="uninstall", to_id=None, items=items()[:1])

        self.assertEqual(record_from_bytes(record_to_bytes(record)), record)

    def test_lookup_by_name(self):
        self.assertEqual(make().item("current").target, "versions/" + V1)
        self.assertIsNone(make().item("nothing"))


class ValidationTest(unittest.TestCase):
    def assert_invalid(self, data):
        with self.assertRaises(InstallerError) as caught:
            record_from_bytes(data)
        self.assertEqual((caught.exception.code, caught.exception.exit_code), ("backup_invalid", 3))

    def test_garbage_is_rejected(self):
        for data in (b"", b"{}", b"x", b"[]", b"\xff", b'{"schema_version": 1}'):
            with self.subTest(data=data):
                self.assert_invalid(data)

    def test_oversized_input_is_rejected(self):
        self.assert_invalid(b" " * (MAX_RECORD_BYTES + 1))

    def test_unknown_keys_and_schema_versions_are_rejected(self):
        self.assert_invalid(encode(dict(doc(), extra=1)))
        self.assert_invalid(encode(dict(doc(), schema_version=2)))

    def test_bad_values_are_rejected(self):
        mutations = {
            "txn": ["x", 5, None], "operation": ["format", None], "from_id": ["../x", 5], "to_id": ["a/b", 5],
            "skill_owned_before": ["x", 0, None], "skill_dir_created": [1], "bin_link_created": ["no"],
            "items": ["x", [5], [{"name": "manifest.json"}], [{"name": "other", "kind": "file", "sha256": HEX, "mode": "0600", "size": 1}],
                      [{"name": "manifest.json", "kind": "dir", "sha256": HEX, "mode": "0600", "size": 1}],
                      [{"name": "manifest.json", "kind": "file", "sha256": "zz", "mode": "0600", "size": 1}],
                      [{"name": "manifest.json", "kind": "file", "sha256": HEX, "mode": "rw", "size": 1}],
                      [{"name": "manifest.json", "kind": "file", "sha256": HEX, "mode": "0600", "size": -1}],
                      [{"name": "manifest.json", "kind": "file", "sha256": HEX, "mode": "0600", "size": 6 * 1024 * 1024}],
                      [{"name": "SKILL.md", "kind": "file", "sha256": HEX, "mode": "0644", "size": 2 * 1024 * 1024}],
                      [{"name": "current", "kind": "symlink", "target": ""}],
                      [{"name": "current", "kind": "file", "sha256": HEX, "mode": "0600", "size": 1}]],
        }
        for key, values in mutations.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.assert_invalid(encode(dict(doc(), **{key: value})))

    def test_duplicate_item_names_are_rejected(self):
        document = doc()
        document["items"] = document["items"] + [document["items"][0]]
        self.assert_invalid(encode(document))

    def test_a_first_install_cannot_name_a_source_and_the_others_must(self):
        self.assert_invalid(encode(dict(doc(), operation="install")))
        self.assert_invalid(encode(dict(doc(), from_id=None)))

    def test_only_an_uninstall_may_lack_a_target(self):
        self.assert_invalid(encode(dict(doc(), to_id=None)))
        self.assert_invalid(encode(dict(doc(make(operation="uninstall", to_id=None)), to_id=V2)))


if __name__ == "__main__":
    unittest.main()
