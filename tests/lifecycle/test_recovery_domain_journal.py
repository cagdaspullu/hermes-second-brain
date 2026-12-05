"""The journal record (schema 1): construction, validation and the fixed key set. Pure unit tests."""

import json
import unittest

from sb_installer.domain.errors import InstallerError
from sb_installer.domain.journal import MAX_JOURNAL_BYTES, STEPS_BY_OPERATION, journal_from_bytes, journal_to_bytes, new_journal

ROOT = "/data/second-brain"
TXN = "20261125T120000Z-00000001"
V1 = "0.1.0-" + "a" * 12
V2 = "0.1.1-" + "b" * 12


def make(**changes):
    values = dict(txn=TXN, operation="upgrade", from_id=V1, to_id=V2, bin_link=None, skill_dir=None, skill_sha256=None,
                  skill_dir_created=False, bin_link_created=False, version_ids=())
    values.update(changes)
    return new_journal(ROOT, **values)


def document(journal=None):
    return json.loads(journal_to_bytes(journal or make()).decode("utf-8"))


def encode(doc):
    return json.dumps(doc).encode("utf-8")


class RoundTripTest(unittest.TestCase):
    def test_a_journal_survives_bytes_and_back(self):
        journal = make(bin_link="/bin/second-brain", skill_dir="/skills", skill_sha256="c" * 64, skill_dir_created=True, bin_link_created=True)

        self.assertEqual(journal_from_bytes(journal_to_bytes(journal), ROOT), journal)

    def test_the_key_set_is_exactly_the_documented_one(self):
        self.assertEqual(set(document()), {"schema_version", "txn", "operation", "from_id", "to_id", "steps", "temp_paths", "bin_link",
                                           "skill_dir", "skill_sha256", "skill_dir_created", "bin_link_created", "version_ids", "deleting"})
        self.assertEqual(document()["schema_version"], 1)

    def test_bytes_are_deterministic_and_end_with_a_newline(self):
        self.assertEqual(journal_to_bytes(make()), journal_to_bytes(make()))
        self.assertTrue(journal_to_bytes(make()).endswith(b"\n"))


class StepsTest(unittest.TestCase):
    def test_every_operation_has_its_step_list_with_nothing_done_yet(self):
        for operation, names in STEPS_BY_OPERATION.items():
            with self.subTest(operation=operation):
                journal = make(operation=operation)
                self.assertEqual([s.name for s in journal.steps], list(names))
                self.assertFalse(any(s.done for s in journal.steps))

    def test_the_four_operations_are_install_upgrade_rollback_uninstall(self):
        self.assertEqual(set(STEPS_BY_OPERATION), {"install", "upgrade", "rollback", "uninstall"})

    def test_marking_a_step_done_returns_a_new_journal_and_keeps_the_others(self):
        journal = make()
        marked = journal.with_step_done("write_manifest")

        self.assertTrue([s.done for s in marked.steps if s.name == "write_manifest"][0])
        self.assertEqual(sum(s.done for s in marked.steps), 1)
        self.assertFalse(any(s.done for s in journal.steps))

    def test_an_unknown_step_cannot_be_marked(self):
        with self.assertRaises(ValueError):
            make().with_step_done("format_disk")

    def test_the_deleting_mark_of_an_uninstall_is_a_new_journal(self):
        journal = make(operation="uninstall", to_id=None)

        self.assertFalse(journal.deleting)
        self.assertTrue(journal.with_deleting().deleting)


class TempPathsTest(unittest.TestCase):
    def test_the_temp_paths_are_derived_from_the_txn_and_the_skill_dir(self):
        journal = make(skill_dir="/skills")

        self.assertIn(f"{ROOT}/.current.tmp.{TXN}", journal.temp_paths)
        self.assertIn(f"{ROOT}/.manifest.json.tmp.{TXN}", journal.temp_paths)
        self.assertIn(f"/skills/second-brain/.SKILL.md.tmp.{TXN}", journal.temp_paths)

    def test_a_temp_path_outside_the_derived_names_is_rejected(self):
        for bad in ("/etc/passwd", f"{ROOT}/manifest.json", f"{ROOT}/versions/{V1}", f"{ROOT}/../x", "relative"):
            with self.subTest(path=bad):
                doc = document()
                doc["temp_paths"] = doc["temp_paths"] + [bad]
                self.assert_invalid(encode(doc))

    def assert_invalid(self, data):
        with self.assertRaises(InstallerError) as caught:
            journal_from_bytes(data, ROOT)
        self.assertEqual((caught.exception.code, caught.exception.exit_code), ("journal_invalid", 5))


class ValidationTest(unittest.TestCase):
    def assert_invalid(self, data):
        with self.assertRaises(InstallerError) as caught:
            journal_from_bytes(data, ROOT)
        self.assertEqual((caught.exception.code, caught.exception.exit_code), ("journal_invalid", 5))

    def test_garbage_and_non_objects_are_rejected(self):
        for data in (b"", b"{}", b"not json", b"[]", b"null", b"\xff\xfe", b'{"schema_version": 1}'):
            with self.subTest(data=data):
                self.assert_invalid(data)

    def test_oversized_input_is_rejected_before_parsing(self):
        self.assert_invalid(b" " * (MAX_JOURNAL_BYTES + 1))

    def test_unknown_key_and_wrong_schema_version_are_rejected(self):
        doc = document()
        doc["extra"] = 1
        self.assert_invalid(encode(doc))
        doc = document()
        doc["schema_version"] = 2
        self.assert_invalid(encode(doc))

    def test_bad_field_values_are_rejected(self):
        mutations = {
            "txn": ["", "x", TXN + "x", 5, None],
            "operation": ["format", None, 3],
            "from_id": ["../x", "", 5, "UPPER-aaaaaaaaaaaa"],
            "to_id": ["a/b", 5],
            "deleting": ["yes", 1, None],
            "skill_dir_created": ["no", 0],
            "bin_link_created": [None, "x"],
            "bin_link": ["relative", "/a/../b", 5],
            "skill_dir": ["relative", "/a/./b", 5],
            "skill_sha256": ["zz", "A" * 64, 5],
            "version_ids": ["x", [5], ["../x"], [V1] * 9],
            "steps": ["x", [{"name": "write_skill"}], [{"name": "nope", "done": False}], [{"name": "write_skill", "done": 1}], [5]],
            "temp_paths": ["x", [5], [None]],
        }
        for key, values in mutations.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    doc = document()
                    doc[key] = value
                    self.assert_invalid(encode(doc))

    def test_a_step_list_that_does_not_belong_to_the_operation_is_rejected(self):
        doc = document()
        doc["steps"] = [{"name": "delete", "done": False}]
        self.assert_invalid(encode(doc))

    def test_an_uninstall_has_no_target_and_the_others_need_one(self):
        self.assert_invalid(encode(dict(document(make(operation="uninstall", to_id=None)), to_id=V2)))
        self.assert_invalid(encode(dict(document(), to_id=None)))

    def test_only_an_uninstall_can_be_deleting(self):
        self.assert_invalid(encode(dict(document(), deleting=True)))

    def test_a_first_install_has_no_from_id_and_an_upgrade_needs_one(self):
        self.assertEqual(journal_from_bytes(journal_to_bytes(make(operation="install", from_id=None)), ROOT).from_id, None)
        self.assert_invalid(encode(dict(document(), from_id=None)))
        self.assert_invalid(encode(dict(document(make(operation="install", from_id=None)), from_id=V1)))


if __name__ == "__main__":
    unittest.main()
