"""Path B skill copy (PB-5): the commands of the INSTALL.md subsection "The skill file: manual copy", run for real.

The commands are read out of the document, so this test breaks when the document and the tested commands diverge. They run
with `/bin/sh -e` (stop at the first failing command, as the document tells the reader to) in a temporary directory,
against a synthetic bundle: a copy of the repository's SKILL.md and a SHA256SUMS line made here. Evidence label: sandbox,
CPython 3.11.18, Linux; synthetic data. It shows what the commands do to files in a temp dir; it is not host evidence and
says nothing about a Hermes host loading the skill. Standard library only.
"""

import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INSTALL_PATH = os.path.join(REPO_ROOT, "docs", "lifecycle", "INSTALL.md")
SKILL_SOURCE = os.path.join(REPO_ROOT, "adapters", "hermes", "skills", "second-brain", "SKILL.md")
THIS_FILE = os.path.abspath(__file__)

HEADING = "### The skill file: manual copy"
COPY_LINES = (
    'mkdir "$SKILL_DIR/second-brain"',
    'cp "$BUNDLE/SKILL.md" "$SKILL_DIR/second-brain/SKILL.md"',
    'sha256sum "$SKILL_DIR/second-brain/SKILL.md"',
)
REMOVE_LINE = 'rm "$SKILL_DIR/second-brain/SKILL.md" && rmdir "$SKILL_DIR/second-brain"'
HOST_RECEIPTS = ("PB-L-v1-pip-cp3.14.9", "PB-L-v1-pip-cp3.12.3")
DECOY_MTIME = 1767225600


def read(path):
    with open(path, "rb") as stream:
        return stream.read().decode("utf-8")


def flat(text):
    return " ".join(text.split())


def subsection():
    text = read(INSTALL_PATH)
    start = text.index("\n" + HEADING + "\n") + 1
    end = text.index("\n### ", start + len(HEADING))
    return text[start:end]


def blocks():
    """(command lines, Evidence line or None) for every fenced block of the subsection."""
    found = []
    for match in re.finditer(r"```[a-z]*\n(.*?)```\n+(Evidence: [^\n]*)?", subsection(), re.DOTALL):
        found.append((match.group(1).splitlines(), match.group(2)))
    return found


def sha256_of(path):
    with open(path, "rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def snapshot(root):
    """Every path below root: type, mode, mtime_ns and (for files) the sha256 or (for links) the target."""
    state = {}
    for directory, names, files in os.walk(root):
        for name in names + files:
            path = os.path.join(directory, name)
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode):
                detail = os.readlink(path)
            elif stat.S_ISREG(info.st_mode):
                detail = sha256_of(path)
            else:
                detail = None
            state[os.path.relpath(path, root)] = (stat.S_IFMT(info.st_mode), stat.S_IMODE(info.st_mode), info.st_mtime_ns, detail)
    return state


class Sandbox:
    """A temp tree: bundle/ (SKILL.md and SHA256SUMS), skills/ (the SKILL_DIR, with a decoy skill), work/ (the cwd)."""

    def __init__(self, case):
        self.root = tempfile.mkdtemp(prefix="pb5-")
        case.addCleanup(shutil.rmtree, self.root, True)
        self.bundle = os.path.join(self.root, "bundle")
        self.skill_dir = os.path.join(self.root, "skills")
        self.work = os.path.join(self.root, "work")
        for path in (self.bundle, self.skill_dir, self.work):
            os.mkdir(path)
        shutil.copyfile(SKILL_SOURCE, os.path.join(self.bundle, "SKILL.md"))
        self.skill_sha = sha256_of(SKILL_SOURCE)
        with open(os.path.join(self.bundle, "SHA256SUMS"), "w", encoding="utf-8") as stream:
            stream.write("%s  SKILL.md\n" % self.skill_sha)
        self.decoy = os.path.join(self.skill_dir, "other-skill")
        os.mkdir(self.decoy)
        with open(os.path.join(self.decoy, "CANARY"), "wb") as stream:
            stream.write(b"canary bytes that must never change\n")
        os.chmod(os.path.join(self.decoy, "CANARY"), 0o640)
        os.utime(os.path.join(self.decoy, "CANARY"), (DECOY_MTIME, DECOY_MTIME))
        os.utime(self.decoy, (DECOY_MTIME, DECOY_MTIME))
        self.target = os.path.join(self.skill_dir, "second-brain")

    def run(self, script, stop_on_error=True):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "BUNDLE": self.bundle, "SKILL_DIR": self.skill_dir,
               "LC_ALL": "C"}
        flags = ["-e", "-c"] if stop_on_error else ["-c"]
        return subprocess.run(["/bin/sh"] + flags + [script], cwd=self.work, env=env, capture_output=True, text=True, timeout=60)

    def run_block(self, index):
        lines, _ = blocks()[index]
        return self.run("\n".join(lines))

    def skill_tree(self):
        """Everything under SKILL_DIR except the mtime of SKILL_DIR itself."""
        return snapshot(self.skill_dir)


class DocumentCommandsTest(unittest.TestCase):
    """The commands that the tests run are the commands that the document shows."""

    def test_the_subsection_sits_inside_path_b_between_uv_and_upgrade(self):
        text = read(INSTALL_PATH)
        order = [text.index(marker) for marker in ("\n### uv\n", "\n" + HEADING + "\n", "\n### Upgrade and rollback\n")]

        self.assertEqual(order, sorted(order))
        self.assertGreater(order[0], text.index("\n## 15. Path B"))
        self.assertEqual(text.count("\n" + HEADING + "\n"), 1)

    def test_the_subsection_has_the_copy_block_then_the_removal_block_with_an_evidence_line_each(self):
        found = blocks()

        self.assertEqual(len(found), 2)
        self.assertEqual(tuple(found[0][0]), COPY_LINES)
        self.assertEqual(found[1][0], [REMOVE_LINE])
        for lines, evidence in found:
            with self.subTest(block=lines[0]):
                self.assertIsNotNone(evidence)
                for receipt in HOST_RECEIPTS:
                    self.assertIn("skill_manual_copy@" + receipt, evidence)

    def test_the_evidence_lines_name_only_sandbox_tests_that_exist_in_this_file(self):
        source = read(THIS_FILE)
        for lines, evidence in blocks():
            names = re.findall(r"test:(test_[a-z0-9_]+) \(sandbox CPython 3\.11\.18\)", evidence)
            with self.subTest(block=lines[0]):
                self.assertGreaterEqual(len(names), 1)
                for name in names:
                    self.assertIn("def %s(" % name, source)
        self.assertIn("test_a_copy_lands_at_the_one_path_with_the_hash_of_the_sha256sums_line", blocks()[0][1])
        self.assertIn("test_removal_takes_exactly_the_file_and_the_directory", blocks()[1][1])


class CopyTest(unittest.TestCase):
    def test_a_copy_lands_at_the_one_path_with_the_hash_of_the_sha256sums_line(self):
        box = Sandbox(self)

        result = box.run_block(0)

        self.assertEqual(result.returncode, 0, result.stderr)
        placed = os.path.join(box.target, "SKILL.md")
        self.assertTrue(os.path.isfile(placed))
        self.assertFalse(os.path.islink(placed))
        self.assertEqual(sha256_of(placed), box.skill_sha)
        with open(placed, "rb") as stream, open(SKILL_SOURCE, "rb") as source:
            self.assertEqual(stream.read(), source.read())
        listed = {line.split()[1]: line.split()[0] for line in read(os.path.join(box.bundle, "SHA256SUMS")).splitlines()}
        printed = result.stdout.split()
        self.assertEqual(printed[0], listed["SKILL.md"])
        self.assertEqual(printed[1], placed)

    def test_the_copy_creates_nothing_but_the_directory_and_the_file(self):
        box = Sandbox(self)
        before = {name: snapshot(path) for name, path in (("bundle", box.bundle), ("skills", box.skill_dir), ("work", box.work))}

        result = box.run_block(0)

        self.assertEqual(result.returncode, 0, result.stderr)
        after = {name: snapshot(path) for name, path in (("bundle", box.bundle), ("skills", box.skill_dir), ("work", box.work))}
        self.assertEqual(after["bundle"], before["bundle"])
        self.assertEqual(after["work"], {})
        created = set(after["skills"]) - set(before["skills"])
        self.assertEqual(created, {"second-brain", os.path.join("second-brain", "SKILL.md")})
        for name, old in before["skills"].items():
            self.assertEqual(after["skills"][name], old, name)
        self.assertEqual(os.listdir(box.target), ["SKILL.md"])

    def test_a_decoy_sibling_is_identical_in_bytes_mode_and_mtime_after_the_copy(self):
        box = Sandbox(self)
        before = snapshot(box.decoy)

        self.assertEqual(box.run_block(0).returncode, 0)

        self.assertEqual(snapshot(box.decoy), before)
        canary = os.path.join(box.decoy, "CANARY")
        self.assertEqual(stat.S_IMODE(os.lstat(canary).st_mode), 0o640)
        self.assertEqual(int(os.lstat(canary).st_mtime), DECOY_MTIME)
        self.assertEqual(int(os.lstat(box.decoy).st_mtime), DECOY_MTIME)


class RefusalTest(unittest.TestCase):
    """`mkdir` has no -p: an entry named second-brain that is already there stops the block and nothing is merged into it."""

    def prepared(self, kind):
        box = Sandbox(self)
        outside = os.path.join(box.root, "outside")
        if kind == "directory":
            os.mkdir(box.target)
            with open(os.path.join(box.target, "OLD-SKILL.md"), "wb") as stream:
                stream.write(b"someone else's skill file\n")
            with open(os.path.join(box.target, "SKILL.md"), "wb") as stream:
                stream.write(b"foreign SKILL.md that must not be overwritten\n")
            os.chmod(os.path.join(box.target, "SKILL.md"), 0o600)
            os.utime(os.path.join(box.target, "SKILL.md"), (DECOY_MTIME, DECOY_MTIME))
        elif kind == "file":
            with open(box.target, "wb") as stream:
                stream.write(b"a plain file named second-brain\n")
        else:
            os.mkdir(outside)
            with open(os.path.join(outside, "KEEP"), "wb") as stream:
                stream.write(b"outside the skill directory\n")
            os.symlink(outside, box.target)
        return box, outside

    def test_an_existing_entry_makes_mkdir_fail_and_the_block_changes_nothing(self):
        for kind in ("directory", "file", "symlink"):
            with self.subTest(existing=kind):
                box, outside = self.prepared(kind)
                before = {"skills": snapshot(box.skill_dir), "outside": snapshot(outside) if os.path.isdir(outside) else None,
                          "work": snapshot(box.work)}

                result = box.run_block(0)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("exists", result.stderr.lower())
                self.assertEqual(result.stdout, "")
                self.assertEqual(snapshot(box.skill_dir), before["skills"])
                self.assertEqual(snapshot(outside) if os.path.isdir(outside) else None, before["outside"])
                self.assertEqual(snapshot(box.work), before["work"])

    def test_the_first_command_alone_fails_on_an_existing_entry_and_the_old_bytes_stay(self):
        box, _ = self.prepared("directory")
        old = read(os.path.join(box.target, "SKILL.md"))

        result = box.run(blocks()[0][0][0], stop_on_error=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(read(os.path.join(box.target, "SKILL.md")), old)
        self.assertEqual(sorted(os.listdir(box.target)), ["OLD-SKILL.md", "SKILL.md"])

    def test_the_decoy_sibling_is_identical_after_a_refused_copy(self):
        box, _ = self.prepared("directory")
        before = snapshot(box.decoy)

        box.run_block(0)

        self.assertEqual(snapshot(box.decoy), before)

    def test_a_missing_skill_dir_is_not_created(self):
        box = Sandbox(self)
        shutil.rmtree(box.skill_dir)

        result = box.run_block(0)

        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(box.skill_dir))
        self.assertEqual(snapshot(box.work), {})

    def test_a_missing_bundle_file_stops_after_mkdir_and_leaves_an_empty_directory_only(self):
        box = Sandbox(self)
        os.unlink(os.path.join(box.bundle, "SKILL.md"))

        result = box.run_block(0)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(os.listdir(box.target), [])
        self.assertEqual(result.stdout, "")


class RemovalTest(unittest.TestCase):
    def test_removal_takes_exactly_the_file_and_the_directory(self):
        box = Sandbox(self)
        before = snapshot(box.skill_dir)
        self.assertEqual(box.run_block(0).returncode, 0)
        self.assertTrue(os.path.isdir(box.target))

        result = box.run_block(1)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.lexists(box.target))
        self.assertEqual(snapshot(box.skill_dir), before)
        self.assertEqual(sha256_of(os.path.join(box.bundle, "SKILL.md")), box.skill_sha)
        self.assertEqual(snapshot(box.work), {})

    def test_removal_leaves_a_file_that_someone_added_next_to_the_skill_file(self):
        box = Sandbox(self)
        self.assertEqual(box.run_block(0).returncode, 0)
        extra = os.path.join(box.target, "NOTES.txt")
        with open(extra, "wb") as stream:
            stream.write(b"added later by the user\n")

        result = box.run_block(1)

        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(box.target, "SKILL.md")))
        self.assertEqual(read(extra), "added later by the user\n")

    def test_removal_without_a_copy_removes_nothing_and_fails(self):
        box = Sandbox(self)
        before = snapshot(box.skill_dir)

        result = box.run_block(1)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(snapshot(box.skill_dir), before)

    def test_a_decoy_sibling_is_identical_after_the_whole_cycle(self):
        box = Sandbox(self)
        before = snapshot(box.decoy)

        box.run_block(0)
        box.run_block(1)

        self.assertEqual(snapshot(box.decoy), before)


class WordingTest(unittest.TestCase):
    def setUp(self):
        self.text = flat(subsection())

    def test_the_install_skill_command_is_provided_by_the_wheel_v2_and_the_manual_copy_stays_the_alternative(self):
        # WV2-14: the first ruling ("Not provided: the package has no install-skill command ... not scheduled") described the old wheel
        # and is superseded by the wheel v2, which has the command (section 16 of INSTALL.md).
        for phrase in ("The old wheel does not carry `SKILL.md`", "`second-brain install-skill`", "section 16", "the alternative",
                       "only way to place the file next to an old wheel", "Use one of the two ways", "NOT RUN in every wheel v2 receipt"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)
        for phrase in ("Not provided: the package has no install-skill command", "not scheduled"):
            with self.subTest(gone=phrase):
                self.assertNotIn(phrase, self.text)

    def test_the_rules_of_the_copy_are_stated(self):
        for phrase in ("section 12", "must already exist", "absolute", "not a symbolic link", "not `/`",
                       "install root", "configuration directory", "state directory", "no `-p`", "on purpose",
                       "File exists", "stop", "do not run the `cp` line", "`SKILL.md` line of the `SHA256SUMS`",
                       "[section 3](#3-verify-the-bundle)", "shasum -a 256", "not exercised",
                       "only that one directory and that one file", "no manifest", "removal is manual", "no drift detection",
                       "`rmdir` removes an empty directory only"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)

    def test_installing_the_file_is_not_proof_that_a_host_loads_it(self):
        self.assertIn("not proof that a Hermes host loads it", self.text)
        self.assertIn("[SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) sections 5 and 6", self.text)
        self.assertIn("P1-B-linux-x86_64-cp3.14.9-20261124", self.text)
        self.assertIn("P1 wheel", self.text)

    def test_a_later_path_a_install_into_the_same_directory_is_refused_as_foreign_and_labelled_not_exercised(self):
        self.assertIn("`skill_target_foreign`", self.text)
        self.assertRegex(self.text, r"`skill_target_foreign`[^.]*\.[^.]*contract[^.]*not exercised for Path B")

    def test_the_host_evidence_is_one_run_on_the_pip_receipts_and_not_reproduced(self):
        for phrase in ("one run", "scratch directory", "decoy", "pip receipts", "tool independent", "not reproduced by another agent"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)

    def test_no_word_implies_support_a_recommendation_or_a_release(self):
        lowered = self.text.lower()
        for word in ("recommend", "production-ready", "officially", "guarantee", "safe to", "certified"):
            with self.subTest(word=word):
                self.assertNotIn(word, lowered)
        self.assertIsNone(re.search(r"\b(is|are|was|were|now|fully)\s+(supported|released)\b", self.text, re.IGNORECASE))


# The only files of src/ that may spell the command name. Exact paths, no prefixes, no globs. The use case is named
# InstallSkill and the presenter method install_skill, so neither spells the hyphenated name; composition.py does not
# need it either, and the domain, the use cases and the two skill adapters must never carry it.
SRC_FILES_MAY_NAME_THE_COMMAND = (
    "src/hermes_second_brain/cli.py",
    "src/hermes_second_brain/adapters/json_presenter.py",
    "src/hermes_second_brain/adapters/text_presenter.py",
)
COMMAND_NAME = "install-skill"


def python_files(directory):
    for folder, _, files in os.walk(os.path.join(REPO_ROOT, directory)):
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(folder, name)


class NoInstallSkillCommandTest(unittest.TestCase):
    """Ruling D-PB-2, as superseded for src/ by the owner decision of 2026-11-29 (wheel v2, WHEEL_V2_CONTRACT).

    D-PB-2 said option (b), an install-skill command, is not provided, so no package code mentions it. That stays true for
    installer/ (the Path A installer never gets this command, unchanged strictness). For src/ it is superseded: the wheel
    v2 contract adds `second-brain install-skill` to the package. What remains of the old rule is a literal allow-list
    of the three files that spell the name (parser, JSON presenter, text presenter); the domain, the use cases and the two
    skill adapters must not spell it, and no file of src/ may spell the Hermes skills path (frozen test, unchanged).
    """

    def test_there_is_no_code_for_an_install_skill_command_in_the_installer(self):
        for path in python_files("installer"):
            with self.subTest(file=os.path.relpath(path, REPO_ROOT)):
                self.assertNotIn(COMMAND_NAME, read(path))

    def test_only_the_named_files_of_src_spell_the_command(self):
        spelling = {os.path.relpath(path, REPO_ROOT) for path in python_files("src") if COMMAND_NAME in read(path)}

        self.assertTrue(spelling <= set(SRC_FILES_MAY_NAME_THE_COMMAND), sorted(spelling - set(SRC_FILES_MAY_NAME_THE_COMMAND)))

    def test_the_allow_list_is_exact_paths_that_exist(self):
        for path in SRC_FILES_MAY_NAME_THE_COMMAND:
            with self.subTest(path=path):
                self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, path)))
                self.assertFalse(path.endswith("/") or "*" in path)

    def test_the_domain_the_use_cases_and_the_two_skill_adapters_never_spell_the_command(self):
        files = [path for layer in ("domain", "usecases") for path in python_files(os.path.join("src", "hermes_second_brain", layer))]
        files += [os.path.join(REPO_ROOT, "src", "hermes_second_brain", "adapters", name) for name in ("skill_package.py", "skill_directory.py")]
        self.assertGreaterEqual(len(files), 10)
        for path in files:
            with self.subTest(file=os.path.relpath(path, REPO_ROOT)):
                self.assertNotIn(COMMAND_NAME, read(path))


if __name__ == "__main__":
    unittest.main()
