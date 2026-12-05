"""Static write-capability scan of processing/sb_processing (contract sections 2 and 11, card decision D1).

Every write-capable construct of the module (the P1 rule set: os change functions and write flags as calls or bare
references, tempfile creators, Path change methods, write-mode open, writable database helpers, SQL write statements,
dynamic imports and attribute tricks, plus fcntl locking and sqlite3.connect) must appear in ALLOWED below, per module
and function, with its reason. Every allowed site lies in the state-store adapter group (sb_processing.adapters);
domain, usecases and composition hold none. A stale entry fails, so an entry cannot silently widen the allowance.
The scan itself is proven not vacuous by mutations on synthetic source text (every rule, every layer).
"""

import unittest
from collections import Counter
from dataclasses import dataclass

from sbprocessing.capability_scan_support import scan_package, scan_source_text

PACKAGE = "sb_processing."
ADAPTERS = PACKAGE + "adapters."
INNER_LAYERS = (PACKAGE + "domain", PACKAGE + "usecases", PACKAGE + "composition")
NEVER_ALLOWED_RULE_PREFIXES = ("import:", "dynamic-")
MINIMUM_REASON_LENGTH = 30
DURABLE = ADAPTERS + "durable_files"
LOCK_FUNCTION = "_flock_exclusive"


@dataclass(frozen=True)
class Allowed:
    module: str
    function: str
    rule: str
    reason: str
    count: int = 1  # how many times the rule fires in that function: a second call in an allowed function is a new site

    @property
    def site(self):
        return (self.module, self.function, self.rule)


ALLOWED = (
    Allowed(DURABLE, "make_private_directory", "os.mkdir", "creates a missing state directory or processing/ or quarantine/ with mode 0700"),
    Allowed(DURABLE, "make_private_directory", "os.chmod", "re-applies 0700 to the directory it just created, after the umask"),
    Allowed(DURABLE, "acquire_lock", "os.open-write-flag", "opens or creates the lock file inside processing/ (O_NOFOLLOW, mode 0600)", count=2),
    Allowed(DURABLE, "acquire_lock", "os.fchmod", "sets mode 0600 on the lock file descriptor it just opened"),
    Allowed(DURABLE, "_create_temp_file", "os.open-write-flag", "creates the .state-*.tmp file inside processing/ (O_EXCL, O_NOFOLLOW, mode 0600)", count=2),
    Allowed(DURABLE, "_create_temp_file", "os.fchmod", "sets mode 0600 on the temporary file descriptor it just created"),
    Allowed(DURABLE, "_write_all", "os.write", "writes the state bytes to the descriptor of the temporary file"),
    Allowed(DURABLE, "replace_file", "os.replace", "the atomic commit: a temporary file inside processing/ replaces state.json or state.prev.json"),
    Allowed(DURABLE, "rename_file", "os.rename", "moves an invalid state file into processing/quarantine/ (same tree, target checked absent)"),
    Allowed(DURABLE, "remove_file", "os.unlink", "removes an orphan .state-*.tmp file inside processing/ (recover)"),
    Allowed(DURABLE, "remove_quietly", "os.unlink", "removes the half-written temporary file of a failed write inside processing/"),
    Allowed(DURABLE, LOCK_FUNCTION, "fcntl.flock", "the advisory lock on processing/lock; it changes no file content and no name"),
    Allowed(DURABLE, "platform_fsync", "fcntl.fcntl", "F_FULLFSYNC on macOS: flushes a descriptor the store already wrote; nothing is created or changed"),
)


def found_sites(findings):
    return {(finding.module, finding.function, finding.rule) for finding in findings}


def occurrences(findings):
    return Counter((finding.module, finding.function, finding.rule) for finding in findings)


def verdict(findings, allowed):
    """Every reason the scan fails, one line each; empty when the findings are exactly the allow-list."""
    permitted = {entry.site for entry in allowed}
    present = found_sites(findings)
    seen = occurrences(findings)
    problems = [
        f"{entry.site} occurs {seen[entry.site]} times, the allow-list says {entry.count}"
        for entry in allowed
        if entry.site in present and seen[entry.site] != entry.count
    ]
    for module, function, rule in sorted(present):
        if rule.startswith(NEVER_ALLOWED_RULE_PREFIXES):
            problems.append(f"banned: {module} {function} {rule}")
        elif module.startswith(INNER_LAYERS) or not module.startswith(ADAPTERS):
            problems.append(f"write capability outside the adapters: {module} {function} {rule}")
        elif (module, function, rule) not in permitted:
            problems.append(f"not allow-listed: {module} {function} {rule}")
    problems += [f"stale allow-list entry: {entry.site}" for entry in allowed if entry.site not in present]
    return problems


class ScanOfTheRealModuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules, cls.findings = scan_package()

    def test_the_scan_really_covered_the_package(self):
        self.assertGreaterEqual(len(self.modules), 21)
        expected = ("composition", "adapters.durable_files", "adapters.state_store", "adapters.state_dir", "domain.codec", "usecases.refresh_state")
        for module in (PACKAGE + name for name in expected):
            self.assertIn(module, self.modules)

    def test_the_scan_sees_the_write_primitives_it_is_about(self):
        rules = {finding.rule for finding in self.findings}

        self.assertGreaterEqual(rules, {"os.replace", "os.rename", "os.unlink", "os.write", "os.mkdir", "os.open-write-flag", "fcntl.flock"})

    def test_findings_are_exactly_the_allow_list(self):
        self.assertEqual(verdict(self.findings, ALLOWED), [])

    def test_domain_usecases_and_composition_contain_no_write_capable_site(self):
        self.assertEqual([f for f in self.findings if f.module.startswith(INNER_LAYERS)], [])

    def test_no_forbidden_import_or_dynamic_import_exists_anywhere(self):
        self.assertEqual([f for f in self.findings if f.rule.startswith(NEVER_ALLOWED_RULE_PREFIXES)], [])

    def test_no_allow_list_entry_is_stale(self):
        present = found_sites(self.findings)

        self.assertEqual([entry.site for entry in ALLOWED if entry.site not in present], [])

    def test_every_allowed_site_is_in_the_adapter_group_and_states_a_reason(self):
        for entry in ALLOWED:
            with self.subTest(entry=entry.site):
                self.assertTrue(entry.module.startswith(ADAPTERS))
                self.assertGreaterEqual(len(entry.reason), MINIMUM_REASON_LENGTH)
                self.assertFalse(entry.rule.startswith(NEVER_ALLOWED_RULE_PREFIXES))

    def test_every_allowed_site_occurs_exactly_as_often_as_the_allow_list_says(self):
        seen = occurrences(self.findings)

        self.assertEqual({entry.site: entry.count for entry in ALLOWED}, dict(seen))

    def test_the_allow_list_has_no_duplicate_site(self):
        sites = [entry.site for entry in ALLOWED]

        self.assertEqual(len(sites), len(set(sites)))

    def test_flock_is_allowed_in_the_lock_function_and_nowhere_else(self):
        flock_sites = {site for site in found_sites(self.findings) if site[2] == "fcntl.flock"}
        allowed_flock = {entry.site for entry in ALLOWED if entry.rule == "fcntl.flock"}

        self.assertEqual(flock_sites, {(DURABLE, LOCK_FUNCTION, "fcntl.flock")})
        self.assertEqual(allowed_flock, flock_sites)


CLEAN_HEADER = "import os\nimport fcntl\nimport shutil\nimport sqlite3\nimport tempfile\n"
# rule that the scan must report for each injected statement; every kind of capability of decision D1
INJECTIONS = {
    "os.open-write-flag": "os.open(path, os.O_WRONLY)",
    "os.replace": "os.replace(path, path)",
    "os.rename": "os.rename(path, path)",
    "os.mkdir": "os.mkdir(path)",
    "os.makedirs": "os.makedirs(path)",
    "os.chmod": "os.chmod(path, 0)",
    "os.fchmod": "os.fchmod(3, 0)",
    "os.remove": "os.remove(path)",
    "os.unlink": "os.unlink(path)",
    "os.rmdir": "os.rmdir(path)",
    "os.write": "os.write(3, b'x')",
    "os.truncate": "os.truncate(path, 0)",
    "os.symlink": "os.symlink(path, path)",
    "os.link": "os.link(path, path)",
    "os.utime": "os.utime(path)",
    "tempfile.mkstemp": "tempfile.mkstemp()",
    "open-write": "open(path, 'w')",
    "import:shutil": "shutil.copy(path, path)",
    "sqlite3.connect": "sqlite3.connect(path)",
    "fcntl.flock": "fcntl.flock(3, 0)",
    "dynamic-import": "__import__('os')",
    "dynamic-os-attribute": "getattr(os, path)",
}


def module_text(body):
    return CLEAN_HEADER + "\n\ndef injected(path):\n    " + body + "\n"


class ScanFailsOnInjectedCapabilityTest(unittest.TestCase):
    """Mutation tests on synthetic source text: each injected capability must make the verdict non-empty."""

    def injected_verdict(self, module, body):
        findings = scan_source_text(module_text(body), module)
        return findings, verdict(findings, ALLOWED)

    def test_every_rule_is_reported_when_injected_into_a_domain_module(self):
        for rule, body in INJECTIONS.items():
            with self.subTest(rule=rule):
                findings, problems = self.injected_verdict(PACKAGE + "domain.state", body)

                self.assertIn(rule, {finding.rule for finding in findings})
                self.assertTrue(any(PACKAGE + "domain.state" in problem for problem in problems), problems)

    def test_a_write_in_usecases_or_composition_fails_the_verdict(self):
        for module in (PACKAGE + "usecases.refresh_state", PACKAGE + "composition", PACKAGE):
            with self.subTest(module=module):
                _, problems = self.injected_verdict(module, "os.replace(path, path)")

                self.assertTrue(any("outside the adapters" in problem for problem in problems), problems)

    def test_a_write_in_an_adapter_function_that_is_not_allow_listed_fails_the_verdict(self):
        for module in (ADAPTERS + "state_store", ADAPTERS + "state_dir", DURABLE):
            with self.subTest(module=module):
                _, problems = self.injected_verdict(module, "open(path, 'wb')")

                self.assertIn(f"not allow-listed: {module} injected open-write", problems)

    def test_every_rule_injected_into_an_unlisted_adapter_function_is_reported(self):
        for rule, body in INJECTIONS.items():
            with self.subTest(rule=rule):
                findings, problems = self.injected_verdict(ADAPTERS + "state_store", body)

                self.assertTrue(any(rule == f.rule for f in findings))
                self.assertTrue(problems)

    def test_a_from_import_of_a_locking_or_connecting_name_is_reported_even_when_unused(self):
        imports = (
            ("from fcntl import flock\n", "fcntl.flock"),
            ("from fcntl import lockf as lock\n", "fcntl.lockf"),
            ("from sqlite3 import connect\n", "sqlite3.connect"),
        )
        for source, rule in imports:
            with self.subTest(source=source):
                self.assertIn(rule, {finding.rule for finding in scan_source_text(source, DURABLE)})
        self.assertEqual(scan_source_text("from fcntl import LOCK_EX\nfrom sqlite3 import Row\n", DURABLE), [])

    def test_flock_outside_the_lock_function_fails_the_verdict(self):
        findings = scan_source_text(CLEAN_HEADER + "\n\ndef acquire_lock(d):\n    fcntl.flock(d, 1)\n", DURABLE)

        self.assertIn(f"not allow-listed: {DURABLE} acquire_lock fcntl.flock", verdict(findings, ALLOWED))

    def test_an_allowed_site_moved_to_another_function_is_unexpected_and_stale(self):
        moved = scan_source_text("import os\n\ndef somewhere_else(p):\n    os.unlink(p)\n", DURABLE)

        problems = verdict(moved, ALLOWED)

        self.assertIn(f"not allow-listed: {DURABLE} somewhere_else os.unlink", problems)
        self.assertIn(f"stale allow-list entry: {(DURABLE, 'remove_file', 'os.unlink')}", problems)

    def test_a_second_call_inside_an_allowed_function_fails_the_verdict(self):
        source = "import os\n\ndef make_private_directory(p):\n    os.mkdir(p)\n    os.mkdir(p + '/index')\n    os.chmod(p, 0)\n"

        problems = verdict(scan_source_text(source, DURABLE), ALLOWED)

        self.assertIn(f"{(DURABLE, 'make_private_directory', 'os.mkdir')} occurs 2 times, the allow-list says 1", problems)

    def test_a_stale_entry_alone_fails_the_verdict(self):
        extra = ALLOWED + (Allowed(DURABLE, "gone", "os.remove", "an entry whose code has been removed from the module"),)
        findings = scan_source_text("import os\n\ndef make_private_directory(p):\n    os.mkdir(p)\n    os.chmod(p, 0)\n", DURABLE)

        problems = verdict(findings, extra)

        self.assertIn(f"stale allow-list entry: {(DURABLE, 'gone', 'os.remove')}", problems)

    def test_banned_imports_are_never_allowable(self):
        for name in ("socket", "subprocess", "ctypes", "urllib.request", "http.client", "ftplib", "smtplib", "xmlrpc.client", "shutil"):
            with self.subTest(module=name):
                findings = scan_source_text(f"import {name}\n", ADAPTERS + "state_store")
                allowing_it = ALLOWED + (Allowed(ADAPTERS + "state_store", "<module>", f"import:{name.split('.')[0]}", "an attempt to allow a banned import"),)

                self.assertTrue(any(problem.startswith("banned:") for problem in verdict(findings, allowing_it)))

    def test_an_honest_module_with_only_listed_sites_has_no_problem(self):
        source = "import os\n\ndef replace_file(a, b):\n    os.replace(a, b)\n"
        findings = scan_source_text(source, DURABLE)

        problems = verdict(findings, ALLOWED)

        self.assertFalse([problem for problem in problems if "replace_file" in problem and not problem.startswith("stale")])
        self.assertIn(f"stale allow-list entry: {(DURABLE, 'make_private_directory', 'os.mkdir')}", problems)  # everything else is absent here


if __name__ == "__main__":
    unittest.main()
