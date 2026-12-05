"""S10: INSTALLER_CONTRACT.md states the threat model of the installer: what is defended, what is not, and which test proves each defence."""

import glob
import os
import unittest

from lifecycle.test_installer_contract_doc import HEADINGS, read, section

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "### 11.1 Threat model and limits (P2.3b)"


def threat_model():
    known_limits = section(read(), HEADINGS[10])
    start = known_limits.index(TITLE)
    return " ".join(known_limits[start:].split())


class ThreatModelSectionTest(unittest.TestCase):
    def test_the_section_sits_inside_known_limits_and_is_the_last_part_of_it(self):
        self.assertIn(TITLE, section(read(), HEADINGS[10]))

    def test_it_names_every_defended_attack_class(self):
        text = threat_model()

        for needle in ("symlink", "tampered manifest", "tampered journal", "backup.json", "skill dir", "Hermes", "lock", "relative path",
                       "NUL", "non-UTF-8", "out of space", "read-only", "environment", "socket", "canary"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_it_states_what_is_not_defended(self):
        text = threat_model()

        for needle in ("same-user", "races", "outside the lock", "power loss", "NOT DEFENDED", "CAP_DAC_OVERRIDE", "NFS"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_it_labels_the_evidence_and_what_was_not_run(self):
        text = threat_model()

        for needle in ("CPython 3.11.18 sandbox", "NOT RUN", "CPython >=3.12", "macOS"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_every_hostile_test_module_is_named_as_the_proof_of_a_defence(self):
        text = threat_model()
        modules = sorted(os.path.basename(path)[:-3] for path in glob.glob(os.path.join(HERE, "test_hostile_*.py")))

        self.assertGreaterEqual(len(modules), 9)
        for module in modules:
            if module == "test_hostile_contract_doc":
                continue
            with self.subTest(module=module):
                self.assertIn(module, text)

    def test_section_13_no_longer_lists_the_hostile_suite_as_missing(self):
        text = " ".join(section(read(), HEADINGS[12]).split())

        self.assertIn("hostile-input and concurrency suite (P2.3b) is implemented", text)

    def test_path_invalid_documents_the_absolute_path_rule_and_the_text_rule(self):
        row = next(line for line in section(read(), HEADINGS[3]).splitlines() if line.startswith("| `path_invalid`"))

        for needle in ("relative", "empty", "NUL", "UTF-8"):
            with self.subTest(needle=needle):
                self.assertIn(needle, row)

    def test_bin_dir_invalid_documents_the_overlap_rule_and_the_test_that_proves_it(self):
        row = next(line for line in section(read(), HEADINGS[3]).splitlines() if line.startswith("| `bin_dir_invalid`"))

        for needle in ("does not exist", "install root", "config dir", "state dir"):
            with self.subTest(needle=needle):
                self.assertIn(needle, row)
        self.assertIn("BinDirOverlapTest", threat_model())
        self.assertIn("link path", row)
        self.assertIn("parent of an absent config dir", " ".join(threat_model().split()))


class StatusLockProbeDocTest(unittest.TestCase):
    def test_status_documents_the_read_only_lock_probe_and_its_warning(self):
        text = read()
        limits = " ".join(section(text, HEADINGS[10]).split())

        self.assertIn("warning `transaction_in_progress`", limits)
        self.assertNotIn("`status` does not probe the lock file", text)
        self.assertIn("LOCK_SH", limits)

    def test_the_short_status_probe_can_make_a_simultaneous_installer_see_lock_busy(self):
        text = " ".join(section(read(), HEADINGS[10]).split())

        self.assertIn("momentarily", text)
        self.assertIn("lock_busy", text)


if __name__ == "__main__":
    unittest.main()
