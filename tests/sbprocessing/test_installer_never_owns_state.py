"""The installer never owns, reads, writes or removes <state.dir>/processing/ (contract section 10, card decision D5).

(a) STATIC, always runs: no string constant of installer/sb_installer equals "processing" or starts with "state." or
".state-", no module of the installer imports sb_processing, and the installer's own location guard refuses an install
root that is, lies inside or contains the state dir (and so the processing directory). The guard is the existing
public function sb_installer.usecases.guards.require_root_apart_from_user_data; its full table of cases is in
tests/lifecycle/test_installer_root_guard.py (RootOverlapsUserDataTest), only the processing/ cases are added here.

(b) REAL RUN, needs pip and setuptools in the interpreter (the same helper as every other real-installer test; without
them the class is skipped and the reason names what is missing): a real processing state (written by RefreshState, plus
a quarantine file and a foreign file) sits in the installer's state dir; the real installer CLI runs install, status,
a repeat install, a dry-run upgrade, an upgrade, a rollback, recover, uninstall and a second uninstall; after EACH step
the recursive snapshot of <state.dir>/processing (names, types, modes, sha256, mtimes, inodes) is identical and refresh
still works. CPython 3.11.18 sandbox evidence only (the installer runs through its test-only runner); nothing here is
evidence for CPython >= 3.12 or macOS.
"""

import ast
import json
import os
import tempfile
import unittest

from sb_installer.adapters.filesystem import RealFileSystem
from sb_installer.domain.errors import InstallerError
from sb_installer.domain.locations import Locations
from sb_installer.usecases.guards import require_root_apart_from_user_data

from lifecycle.installer_fakes import Workspace
from lifecycle.installer_integration import INSTALLER_DIR, build_wheel, run_installer
from lifecycle.toolchain_support import require_toolchain
from sb_processing.composition import build_processing
from security.tree_snapshot import exact_snapshot

INSTALLER_PACKAGE = os.path.join(INSTALLER_DIR, "sb_installer")
PROCESSING_NAME = "processing"
STATE_PREFIXES = ("state.", ".state-")
FORBIDDEN_IMPORT = "sb_processing"
PINNED_TIME = 1_600_000_000  # seconds: any rewrite or touch of a pinned file or directory changes its mtime


# ---- (a) static ------------------------------------------------------------------------------------------------------

def installer_sources():
    """(relative path, source text) of every module of the installer package."""
    found = []
    for directory, subdirectories, files in os.walk(INSTALLER_PACKAGE):
        subdirectories[:] = sorted(name for name in subdirectories if name != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                path = os.path.join(directory, name)
                with open(path, encoding="utf-8") as handle:
                    found.append((os.path.relpath(path, INSTALLER_DIR), handle.read()))
    return found


def ownership_findings(source, module):
    """Every place where the source names the processing state: a constant or an import. Docstrings are scanned too."""
    findings = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value == PROCESSING_NAME or node.value.startswith(STATE_PREFIXES):
                findings.append(f"{module}:{node.lineno}: string constant {node.value[:30]!r}")
        elif isinstance(node, ast.Import):
            findings += [f"{module}:{node.lineno}: import {alias.name}" for alias in node.names if alias.name.split(".")[0] == FORBIDDEN_IMPORT]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and (node.module or "").split(".")[0] == FORBIDDEN_IMPORT:
            findings.append(f"{module}:{node.lineno}: import from {node.module}")
    return findings


class InstallerSourceNamesNothingOfTheProcessingStateTest(unittest.TestCase):
    def test_the_scan_really_covered_the_installer(self):
        modules = [module for module, _ in installer_sources()]

        self.assertGreaterEqual(len(modules), 40)
        for expected in ("sb_installer/cli.py", "sb_installer/usecases/guards.py", "sb_installer/domain/layout.py", "sb_installer/adapters/filesystem.py"):
            self.assertIn(expected, modules)

    def test_no_constant_names_the_processing_directory_or_a_state_file_and_no_module_imports_sb_processing(self):
        findings = [finding for module, source in installer_sources() for finding in ownership_findings(source, module)]

        self.assertEqual(findings, [])


class OwnershipScanFailsOnInjectedSourceTest(unittest.TestCase):
    """Mutation tests on synthetic source text."""

    def test_each_offence_is_found(self):
        offences = (
            "NAME = 'processing'\n",
            "NAME = 'state.json'\n",
            "NAME = 'state.prev.json'\n",
            "NAME = '.state-abcd.tmp'\n",
            "import sb_processing\n",
            "import sb_processing.composition as c\n",
            "from sb_processing import composition\n",
            "from sb_processing.adapters.state_dir import PROCESSING_NAME\n",
            "def f(root):\n    return root + '/' + 'processing'\n",
        )
        for source in offences:
            with self.subTest(source=source):
                self.assertTrue(ownership_findings(source, "sb_installer/x.py"))

    def test_honest_source_is_not_flagged(self):
        source = (
            "import os\nSTATE_DIR_LABEL = 'state dir'\nJOURNAL = 'journal.json'\nPROCESSOR = 'preprocessing'\n"
            "def f(locations):\n    return locations.state_dir\n"
        )

        self.assertEqual(ownership_findings(source, "sb_installer/x.py"), [])


class InstallRootGuardRefusesTheStateDirTest(unittest.TestCase):
    """The existing guard (see tests/lifecycle/test_installer_root_guard.py) applied to a state dir that holds processing/."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        top = os.path.realpath(temporary.name)
        self.state_dir = os.path.join(top, "home", ".local", "state", "second-brain")
        os.makedirs(os.path.join(self.state_dir, PROCESSING_NAME))
        self.config_dir = os.path.join(top, "home", ".config", "second-brain")
        self.top = top

    def guard(self, root):
        locations = Locations(root=root, bin_dir=os.path.join(self.top, "bin"), config_dir=self.config_dir, state_dir=self.state_dir)
        require_root_apart_from_user_data(RealFileSystem(), locations)

    def assert_refused(self, root):
        with self.assertRaises(InstallerError) as raised:
            self.guard(root)
        self.assertEqual(raised.exception.code, "root_overlaps_user_data")

    def test_a_root_that_is_the_state_dir_is_refused(self):
        self.assert_refused(self.state_dir)

    def test_a_root_that_is_or_lies_inside_the_processing_directory_is_refused(self):
        self.assert_refused(os.path.join(self.state_dir, PROCESSING_NAME))
        self.assert_refused(os.path.join(self.state_dir, PROCESSING_NAME, "quarantine"))
        self.assert_refused(os.path.join(self.state_dir, PROCESSING_NAME, "never-created"))

    def test_a_root_that_contains_the_state_dir_is_refused(self):
        self.assert_refused(os.path.dirname(self.state_dir))
        self.assert_refused(self.top)

    def test_a_dedicated_root_elsewhere_is_accepted(self):
        self.guard(os.path.join(self.top, "prefix", "second-brain"))


# ---- (b) real run ----------------------------------------------------------------------------------------------------

def pin_times(root):
    """Give every file and directory below root (and root) an old fixed mtime, deepest first."""
    for directory, subdirectories, files in os.walk(root, topdown=False):
        for name in files + subdirectories:
            os.utime(os.path.join(directory, name), (PINNED_TIME, PINNED_TIME), follow_symlinks=False)
    os.utime(root, (PINNED_TIME, PINNED_TIME))


def write_file(path, data, mode):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    os.chmod(path, mode)


EXPECTED_STEPS = (
    "install", "status", "repeat install", "upgrade dry run", "upgrade", "status after upgrade", "rollback", "recover", "uninstall",
    "uninstall again",
)


class RealInstallerLeavesTheProcessingStateAloneTest(unittest.TestCase):
    def setUp(self):
        require_toolchain()  # skips with the reason (pip / setuptools missing) before anything is built
        self.ws = Workspace(self)
        self.processing_dir = os.path.join(self.ws.state_dir, PROCESSING_NAME)
        self.notes = self.ws.path("notes")
        self.config = self.ws.path("processing-config.toml")
        write_file(os.path.join(self.notes, "a.md"), b"# alpha\n\nalpha body\n", 0o644)
        write_file(os.path.join(self.notes, "sub", "b.md"), b"# beta\n\nbeta body\n", 0o644)
        write_file(self.config, f'schema_version = 1\n[source]\nroot = "{self.notes}"\n[state]\ndir = "{self.ws.state_dir}"\n'.encode(), 0o644)
        self.processing = build_processing({})
        self.steps = []
        self.baseline = self.populate_the_processing_state()

    def populate_the_processing_state(self):
        refreshed = self.processing.refresh(self.config)
        self.assertEqual((refreshed.changed, refreshed.generation, refreshed.counts.pending), (True, 1, 2))
        os.mkdir(os.path.join(self.processing_dir, "quarantine"), 0o700)
        write_file(os.path.join(self.processing_dir, "quarantine", "state-1.json"), b"a corrupt generation kept aside\n", 0o600)
        write_file(os.path.join(self.processing_dir, "notes.txt"), b"a foreign file that belongs to nobody here\n", 0o644)
        pin_times(self.processing_dir)
        snapshot = exact_snapshot(self.processing_dir)
        names = {row[0] for row in snapshot}
        self.assertGreaterEqual(names, {".", "state.json", "lock", "quarantine", "quarantine/state-1.json", "notes.txt"})
        return snapshot

    # ---- steps -------------------------------------------------------------------------------------------------------
    def wheel_args(self, wheel, *extra):
        return ["install", "--wheel", wheel.path, "--sha256", wheel.sha256, "--json", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, *extra]

    def root_args(self, command):
        return [command, "--prefix", self.ws.root, "--json"]

    def status_args(self):
        return ["status", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"]

    def run_step(self, label, argv, expected_result=None):
        code, out, err = run_installer(self.ws, argv)
        document = json.loads(out)
        self.assertEqual((code, err), (0, ""), f"{label}: {out[:400]}")
        if expected_result is not None:
            self.assertEqual(document["result"], expected_result, label)
        self.steps.append(label)
        self.assert_the_processing_state_is_untouched(label)

    def assert_the_processing_state_is_untouched(self, label):
        self.assertEqual(exact_snapshot(self.processing_dir), self.baseline, f"after {label}: names, types, modes, sha256, mtimes or inodes changed")
        for path, data in self.ws.sentinels.items():
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), data, f"after {label}: {path}")
        refreshed = self.processing.refresh(self.config)  # still works, and an unchanged source still writes nothing
        self.assertEqual((refreshed.changed, refreshed.generation, refreshed.counts.pending), (False, 1, 2), f"after {label}")
        self.assertEqual(exact_snapshot(self.processing_dir), self.baseline, f"after {label}: refresh of an unchanged source wrote something")

    def test_install_upgrade_rollback_and_uninstall_leave_the_processing_state_identical_and_refresh_works(self):
        first, second = build_wheel("0.1.0"), build_wheel("0.1.1")

        self.run_step("install", self.wheel_args(first), "installed")
        self.run_step("status", self.status_args(), "unchanged")
        self.run_step("repeat install", self.wheel_args(first), "unchanged")
        self.run_step("upgrade dry run", self.wheel_args(second, "--dry-run"), "dry_run")
        self.run_step("upgrade", self.wheel_args(second), "upgraded")
        self.run_step("status after upgrade", self.status_args(), "unchanged")
        self.run_step("rollback", self.root_args("rollback"), "rolled_back")
        self.run_step("recover", self.root_args("recover"))
        self.run_step("uninstall", self.root_args("uninstall"), "uninstalled")
        self.run_step("uninstall again", self.root_args("uninstall"), "unchanged")

        self.assertEqual(tuple(self.steps), EXPECTED_STEPS)
        self.assertFalse(os.path.exists(self.ws.root) and os.listdir(self.ws.root), "uninstall left the install root populated")
        self.assert_refresh_converges_on_a_changed_source_after_the_last_step()

    def assert_refresh_converges_on_a_changed_source_after_the_last_step(self):
        write_file(os.path.join(self.notes, "a.md"), b"# alpha\n\nalpha body, edited after the uninstall\n", 0o644)

        refreshed = self.processing.refresh(self.config)

        self.assertEqual((refreshed.changed, refreshed.generation, refreshed.counts.pending), (True, 2, 2))
        self.assertTrue(os.path.isfile(os.path.join(self.processing_dir, "state.prev.json")))
        self.assertEqual(os.listdir(os.path.join(self.processing_dir, "quarantine")), ["state-1.json"])


if __name__ == "__main__":
    unittest.main()
