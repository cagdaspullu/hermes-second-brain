"""F11 guard: docs/HOST_EVIDENCE_RUNBOOK.md must not name a host path; Receipt A uses a placeholder for REPO.

Standard library only. The runbook is located relative to this file.
"""

import os
import unittest

from lifecycle.release_bundle_support import REPO_ROOT

RUNBOOK_PATH = os.path.join(REPO_ROOT, "docs", "HOST_EVIDENCE_RUNBOOK.md")
HOST_PATH_FRAGMENTS = ("/home/hermes", ".worktrees", "t_a939ec30")
PLACEHOLDER_LINE = "export REPO=/path/to/the/worktree"


def runbook_lines():
    with open(RUNBOOK_PATH, encoding="utf-8") as handle:
        return handle.read().splitlines()


class HostEvidenceRunbookPlaceholderTest(unittest.TestCase):
    def test_no_line_names_a_host_path_or_worktree_id(self):
        for number, line in enumerate(runbook_lines(), start=1):
            for fragment in HOST_PATH_FRAGMENTS:
                with self.subTest(line=number, fragment=fragment):
                    self.assertNotIn(fragment, line)

    def test_repo_is_exported_exactly_once_as_the_placeholder(self):
        exports = [line for line in runbook_lines() if line.startswith("export REPO=")]

        self.assertEqual(exports, [PLACEHOLDER_LINE])

    def test_the_commands_after_the_export_still_use_repo(self):
        text = "\n".join(runbook_lines())

        self.assertIn('cd "$REPO"', text)
        self.assertIn('"$REPO/tests/fixtures/golden/notes:/ro-fixture:ro"', text)


if __name__ == "__main__":
    unittest.main()
