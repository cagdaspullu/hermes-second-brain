"""Uninstall planning (D8, R10): which observed paths of a managed tree may be deleted. Pure unit tests."""

import unittest

from sb_installer.domain.manifest import Entry
from sb_installer.domain.removal import plan_tree_removal
from sb_installer.domain.tree import DIR, FILE, SYMLINK, TreeEntry

BASE = "/r/versions/v"
SHA = "a" * 64
OTHER = "b" * 64


def expected():
    entries = (Entry(BASE, DIR, "0755"), Entry(BASE + "/venv", DIR, "0755"), Entry(BASE + "/venv/cfg", FILE, "0644", sha256=SHA),
               Entry(BASE + "/venv/bin", DIR, "0755"), Entry(BASE + "/venv/bin/python", SYMLINK, target="/usr/bin/python3"),
               Entry(BASE + "/venv/bin/tool", FILE, "0755", sha256=SHA))
    return {e.path: e for e in entries}


def observed(**changes):
    entries = {
        BASE: TreeEntry(BASE, DIR, "0755"), BASE + "/venv": TreeEntry(BASE + "/venv", DIR, "0755"),
        BASE + "/venv/cfg": TreeEntry(BASE + "/venv/cfg", FILE, "0644", SHA), BASE + "/venv/bin": TreeEntry(BASE + "/venv/bin", DIR, "0755"),
        BASE + "/venv/bin/python": TreeEntry(BASE + "/venv/bin/python", SYMLINK, target="/usr/bin/python3"),
        BASE + "/venv/bin/tool": TreeEntry(BASE + "/venv/bin/tool", FILE, "0755", SHA),
    }
    for path, value in changes.items():
        full = BASE + "/" + path
        if value is None:
            entries.pop(full)
        else:
            entries[full] = value
    return list(entries.values())


class WholeTreeTest(unittest.TestCase):
    def test_a_tree_that_matches_the_manifest_is_removed_as_a_whole(self):
        result = plan_tree_removal(expected(), observed())

        self.assertTrue(result.whole)
        self.assertEqual(result.preserved, ())

    def test_a_missing_listed_path_does_not_stop_the_removal(self):
        result = plan_tree_removal(expected(), observed(**{"venv/bin/tool": None}))

        self.assertTrue(result.whole)


class PartialTreeTest(unittest.TestCase):
    def test_a_modified_file_is_preserved_and_its_ancestors_stay(self):
        result = plan_tree_removal(expected(), observed(**{"venv/bin/tool": TreeEntry(BASE + "/venv/bin/tool", FILE, "0755", OTHER)}))

        self.assertFalse(result.whole)
        self.assertEqual([p.path for p in result.preserved], [BASE + "/venv/bin/tool"])
        self.assertEqual(set(result.delete), {BASE + "/venv/cfg", BASE + "/venv/bin/python"})

    def test_an_unlisted_file_is_preserved_with_its_own_reason(self):
        extra = TreeEntry(BASE + "/venv/notes.txt", FILE, "0644", SHA)
        result = plan_tree_removal(expected(), observed() + [extra])

        self.assertEqual([(p.path, "not listed" in p.reason) for p in result.preserved], [(extra.path, True)])
        self.assertNotIn(BASE + "/venv", result.delete)
        self.assertIn(BASE + "/venv/bin", result.delete)
        self.assertIn(BASE + "/venv/bin/tool", result.delete)

    def test_a_mode_change_counts_as_modified(self):
        result = plan_tree_removal(expected(), observed(**{"venv/cfg": TreeEntry(BASE + "/venv/cfg", FILE, "0600", SHA)}))

        self.assertEqual([p.path for p in result.preserved], [BASE + "/venv/cfg"])

    def test_a_retargeted_link_is_preserved(self):
        result = plan_tree_removal(expected(), observed(**{"venv/bin/python": TreeEntry(BASE + "/venv/bin/python", SYMLINK, target="/x")}))

        self.assertEqual([p.path for p in result.preserved], [BASE + "/venv/bin/python"])

    def test_a_file_where_a_directory_was_listed_is_preserved(self):
        result = plan_tree_removal(expected(), observed(**{"venv/bin": TreeEntry(BASE + "/venv/bin", FILE, "0644", SHA)}))

        self.assertIn(BASE + "/venv/bin", [p.path for p in result.preserved])

    def test_deletions_come_deepest_first_so_a_directory_is_never_removed_before_its_children(self):
        extra = TreeEntry(BASE + "/keep.txt", FILE, "0644", SHA)
        result = plan_tree_removal(expected(), observed() + [extra])

        for path in result.delete:
            children = [other for other in result.delete if other.startswith(path + "/")]
            for child in children:
                self.assertLess(result.delete.index(child), result.delete.index(path))
        self.assertNotIn(BASE, result.delete)

    def test_an_everything_preserved_tree_deletes_nothing(self):
        obs = [TreeEntry(BASE, DIR, "0700")] + [e for e in observed() if e.path != BASE]
        result = plan_tree_removal(expected(), obs)

        self.assertNotIn(BASE, result.delete)
        self.assertFalse(result.whole)


if __name__ == "__main__":
    unittest.main()
