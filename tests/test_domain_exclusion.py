import unittest

from hermes_second_brain.domain.config import ScanSettings
from hermes_second_brain.domain.exclusion import ExclusionPolicy, glob_matches


def components(path):
    return tuple(path.split("/"))


GLOB_TABLE = (
    # (pattern, path, expected) -- a pattern without "/" matches any one component name
    ("drafts", "drafts", True),
    ("drafts", "a/drafts/x.md", True),
    ("drafts", "drafts.md", False),
    ("drafts", "a/b.md", False),
    ("Drafts", "drafts", False),
    ("drafts/", "a/drafts", True),
    ("*.tmp.md", "x/a.tmp.md", True),
    ("*.tmp.md", "x/a.md", False),
    # "*" stays inside one component
    ("a*b", "axxb", True),
    ("a*b", "ab", True),
    ("a*b", "a", False),
    ("a*b", "ba", False),
    ("a*b", "a/b", False),
    ("a*b*c", "a1b2c", True),
    ("a*b*c", "ac", False),
    ("*", "x.md", True),
    ("a**b", "axb", True),
    ("***", "anything", True),
    # a pattern with "/" is anchored at the root and also matches below a matching directory
    ("a/b", "a/b", True),
    ("a/b", "a/b/c.md", True),
    ("a/b", "x/a/b", False),
    ("a/b", "a", False),
    ("a/*/c.md", "a/b/c.md", True),
    ("a/*/c.md", "a/b/d/c.md", False),
    # "**" as a whole component matches zero or more components
    ("**/b", "b", True),
    ("**/b", "a/b", True),
    ("**/b", "a/c", False),
    ("a/**", "a", True),
    ("a/**", "a/x/y.md", True),
    ("a/**", "b/a/x.md", False),
    ("a/**/z.md", "a/z.md", True),
    ("a/**/z.md", "a/b/c/z.md", True),
    ("a/**/z.md", "a/b/c/y.md", False),
    ("**", "a.md", True),
    ("**/**/x", "a/b/x", True),
    # "?" and "[...]" are literal characters
    ("a?", "ab", False),
    ("a?", "a?", True),
    ("[ab]", "a", False),
    ("[ab]", "[ab]", True),
    ("a[0-9]", "a1", False),
    # patterns are NFC-normalised like paths
    ("e\u0301", "\u00e9", True),
)


class GlobMatchesTest(unittest.TestCase):
    def test_table(self):
        for pattern, path, expected in GLOB_TABLE:
            with self.subTest(pattern=pattern, path=path):
                self.assertIs(glob_matches(pattern, components(path)), expected)

    def test_many_stars_do_not_blow_up(self):
        self.assertFalse(glob_matches("*a" * 30 + "b", ("a" * 60,)))
        self.assertFalse(glob_matches("**/" * 40 + "x", components("/".join(["d"] * 200))))

    def test_very_deep_paths_do_not_recurse(self):
        self.assertTrue(glob_matches("**/needle", components("/".join(["d"] * 20000 + ["needle"]))))


DEFAULT_EXCLUDED = (
    ("hidden file", ".hidden.md", False),
    ("hidden dir", ".hidden", True),
    ("syncthing versions", ".stversions", True),
    ("syncthing folder marker", ".stfolder", True),
    ("git dir", ".git", True),
    ("obsidian dir", ".obsidian", True),
    ("apple double file", "._x.md", False),
    ("ds store", ".DS_Store", False),
    ("file below hidden dir", "a/.git/x.md", False),
    ("archive dir", "archive", True),
    ("capitalised archive dir", "Archive", True),
    ("upper case archive dir", "ARCHIVE", True),
    ("archives dir", "archives", True),
    ("underscore archive dir", "_archive", True),
    ("mixed case underscore archive dir", "_Archive", True),
    ("nested archive dir", "a/archive", True),
    ("file below archive dir", "archive/x.md", False),
    ("file below nested capitalised archive dir", "a/Archive/b/x.md", False),
)

DEFAULT_INCLUDED = (
    ("plain file", "a.md", False),
    ("file named like an archive", "archive.md", False),
    ("extensionless file named archive", "archive", False),
    ("dir with archive as a prefix", "archived", True),
    ("dir with archive as a suffix", "my-archive", True),
    ("nested plain file", "a/b/c.md", False),
)


class DefaultExcludesTest(unittest.TestCase):
    def test_default_policy_excludes_exactly_the_documented_paths(self):
        policy = ExclusionPolicy()
        for label, path, is_directory in DEFAULT_EXCLUDED:
            with self.subTest(label):
                self.assertTrue(policy.excludes(components(path), is_directory))

    def test_default_policy_keeps_everything_else(self):
        policy = ExclusionPolicy()
        for label, path, is_directory in DEFAULT_INCLUDED:
            with self.subTest(label):
                self.assertFalse(policy.excludes(components(path), is_directory))

    def test_disabling_the_defaults_includes_every_default_excluded_path(self):
        policy = ExclusionPolicy(use_default_excludes=False)
        for label, path, is_directory in DEFAULT_EXCLUDED:
            with self.subTest(label):
                self.assertFalse(policy.excludes(components(path), is_directory))

    def test_disabling_the_defaults_does_not_disable_custom_globs(self):
        policy = ExclusionPolicy(globs=("drafts",), use_default_excludes=False)

        self.assertTrue(policy.excludes(components("drafts"), True))
        self.assertFalse(policy.excludes(components(".git"), True))


class CustomGlobsTest(unittest.TestCase):
    def test_a_glob_excludes_a_file_and_everything_below_a_matching_directory(self):
        policy = ExclusionPolicy(globs=("drafts",))

        self.assertTrue(policy.excludes(components("drafts"), True))
        self.assertTrue(policy.excludes(components("drafts/a.md"), False))
        self.assertTrue(policy.excludes(components("x/drafts/deep/a.md"), False))
        self.assertFalse(policy.excludes(components("x/a.md"), False))

    def test_any_matching_glob_excludes(self):
        policy = ExclusionPolicy(globs=("nothing", "*.tmp.md"))

        self.assertTrue(policy.excludes(components("a.tmp.md"), False))

    def test_no_globs_and_defaults_off_excludes_nothing(self):
        self.assertFalse(ExclusionPolicy(use_default_excludes=False).excludes(components(".git/x"), False))

    def test_is_built_from_scan_settings(self):
        policy = ExclusionPolicy.from_settings(ScanSettings(exclude=("private/**",), use_default_excludes=False))

        self.assertTrue(policy.excludes(components("private/a.md"), False))
        self.assertFalse(policy.excludes(components(".git"), True))


if __name__ == "__main__":
    unittest.main()
