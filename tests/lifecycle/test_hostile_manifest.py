"""S2 (manifest part): a tampered manifest.json is refused by every command that reads it; nothing is deleted or written.

Evidence: CPython 3.11.18 sandbox only. The installer treats manifest.json as untrusted: a path named by it is only touched
when it lies in the validated root, bin or skill location AND still matches by hash or link target.
"""

import os
import unittest

from lifecycle.hostile_support import (ALL_COMMANDS, command_table, install_versions, manifest_document, manifest_mutations, plant_victims,
                                       raw_manifest_mutations, read, write, write_manifest_document)
from lifecycle.installer_fakes import Harness, Workspace


class TamperedManifestCase(unittest.TestCase):
    def build(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)
        install_versions(self, self.ws, harness=self.harness)
        self.victim_link, self.config_skill = plant_victims(self.ws)
        self.table = command_table(self.ws, self.harness)  # builds the wheels before the snapshot is taken
        return self.ws

    def assert_refused_without_a_trace(self, name, label):
        before = self.ws.snapshot(self.ws.top)
        report = self.table[name]()

        self.assertEqual((report.result, report.exit_code, report.error and report.error.code), ("refused", 3, "manifest_invalid"), (label, name))
        self.assertEqual(self.ws.snapshot(self.ws.top), before, f"{label} / {name}: a refusal must not write, delete or touch anything")
        self.assertTrue(os.path.islink(self.victim_link), "the foreign symlink named by the manifest is still there")
        self.assertEqual(read(self.config_skill), b"a user file that happens to be named SKILL.md")


class TamperedManifestDocumentTest(TamperedManifestCase):
    def test_every_tampered_manifest_is_refused_by_every_command_with_manifest_invalid_and_no_change(self):
        ws = self.build()
        names = [name for name, _ in manifest_mutations(ws, manifest_document(ws))]
        self.assertGreaterEqual(len(names), 25)
        for index, name in enumerate(names):
            for command in ALL_COMMANDS:
                with self.subTest(mutation=name, command=command):
                    ws = self.build()
                    label, document = manifest_mutations(ws, manifest_document(ws))[index]
                    write_manifest_document(ws, document)
                    self.assert_refused_without_a_trace(command, label)


class RawManifestBytesTest(TamperedManifestCase):
    def test_a_manifest_that_is_not_a_json_object_is_refused_by_every_command(self):
        for label, data in raw_manifest_mutations():
            for command in ALL_COMMANDS:
                with self.subTest(manifest=label, command=command):
                    ws = self.build()
                    write(os.path.join(ws.root, "manifest.json"), data)
                    self.assert_refused_without_a_trace(command, label)


class ManifestIsOnlyTrustedWhereItMatchesTest(TamperedManifestCase):
    def test_a_foreign_symlink_named_by_the_manifest_is_never_removed_by_uninstall(self):
        ws = self.build()
        label, document = next(m for m in manifest_mutations(ws, manifest_document(ws)) if m[0] == "bin_link_names_a_foreign_symlink")
        write_manifest_document(ws, document)

        report = self.harness.uninstall()

        self.assertEqual(report.exit_code, 3)
        self.assertEqual(os.readlink(self.victim_link), "/nonexistent/victim-target")

    def test_a_user_file_in_the_config_dir_named_by_a_tampered_skill_dir_is_never_removed(self):
        ws = self.build()
        label, document = next(m for m in manifest_mutations(ws, manifest_document(ws)) if m[0] == "skill_dir_is_the_config_dir")
        write_manifest_document(ws, document)

        for command in ("uninstall", "rollback", "status", "install_new"):
            self.assertEqual(self.table[command]().exit_code, 3, command)

        self.assertEqual(read(self.config_skill), b"a user file that happens to be named SKILL.md")

    def test_a_genuine_manifest_still_installs_upgrades_rolls_back_and_uninstalls(self):
        ws = self.build()

        self.assertEqual(self.table["status"]().exit_code, 0)
        self.assertEqual(self.table["rollback"]().result, "rolled_back")
        self.assertEqual(self.table["uninstall"]().result, "uninstalled")


if __name__ == "__main__":
    unittest.main()
