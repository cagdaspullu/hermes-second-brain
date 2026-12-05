"""Integration tests: real filesystem, real venv, real pip, installer run as a subprocess.

CPython 3.11.18 sandbox evidence only. The sandbox interpreter is older than the package's Requires-Python, so these
tests run the installer through the TEST-ONLY runner (relaxed environment policy, pip --ignore-requires-python).
Nothing here is evidence for CPython >= 3.12 or macOS.
"""

import hashlib
import json
import os
import re
import sys
import unittest

from sb_installer.domain.manifest import manifest_from_bytes

from lifecycle.installer_fakes import Workspace, content_snapshot, sha256_bytes
from lifecycle.installer_integration import build_wheel, run_installed_cli, run_installer

PY_OLD = sys.version_info < (3, 12)


def normalised(actions):
    return [(a["op"], re.sub(r"/tmp/[^/]+", "/tmp/<txn>", a["path"])) for a in actions]


def sha256_file(path):
    with open(path, "rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()


class IntegrationCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)

    def install_args(self, wheel, *extra, prefix=True, bin_link=True):
        args = ["install", "--wheel", wheel.path, "--sha256", wheel.sha256, "--json"]
        if prefix:
            args += ["--prefix", self.ws.root]
        if bin_link:
            args += ["--bin-dir", self.ws.bin_dir]
        return args + list(extra)

    def install(self, wheel, *extra, **kwargs):
        code, out, err = run_installer(self.ws, self.install_args(wheel, *extra, **kwargs))
        self.assertEqual(err, "", err)
        return code, json.loads(out)

    def status(self):
        code, out, err = run_installer(self.ws, ["status", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"])
        self.assertEqual(err, "", err)
        return code, json.loads(out)

    def manifest(self):
        with open(os.path.join(self.ws.root, "manifest.json"), "rb") as stream:
            return manifest_from_bytes(stream.read())

    def installed_cli(self, *args):
        return run_installed_cli(self.ws, os.path.join(self.ws.root, "current", "venv", "bin", "second-brain"), args)

    def assert_sentinels_intact(self, mtimes):
        for path, data in self.ws.sentinels.items():
            with open(path, "rb") as stream:
                self.assertEqual(stream.read(), data)
            self.assertEqual(os.lstat(path).st_mtime_ns, mtimes[path])

    def sentinel_mtimes(self):
        return {path: os.lstat(path).st_mtime_ns for path in self.ws.sentinels}


class FreshInstallIntegrationTest(IntegrationCase):
    """A1, A3: fresh install with a real venv and pip, then an identical repeat."""

    def test_fresh_install_then_identical_repeat_is_unchanged_without_touching_a_byte(self):
        wheel = build_wheel("0.1.0")
        mtimes = self.sentinel_mtimes()

        code, document = self.install(wheel)

        self.assertEqual((code, document["result"], document["error"]), (0, "installed", None), document)
        manifest = self.manifest()
        self.assertEqual(manifest.package_version, "0.1.0")
        version, out, _ = self.installed_cli("--version")
        self.assertEqual((version, out.strip()), (0, "second-brain 0.1.0"))
        self.assertEqual(self.installed_cli("doctor", "--json")[0], 0)
        self.assert_manifest_lists_every_file_with_its_hash(manifest)
        self.assertEqual(self.status(), (0, self.status()[1]))
        self.assertEqual(self.status()[1]["result"], "unchanged")
        self.assertEqual(os.listdir(os.path.join(self.ws.root, "tmp")), [])
        self.assert_sentinels_intact(mtimes)
        self.assert_repeat_install_is_a_no_op(wheel)

    def assert_manifest_lists_every_file_with_its_hash(self, manifest):
        version_dir = os.path.join(self.ws.root, "versions", manifest.version_id)
        on_disk = {}
        for dirpath, dirnames, filenames in os.walk(version_dir):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                path = os.path.join(dirpath, name)
                if not os.path.islink(path):
                    on_disk[os.path.relpath(path, self.ws.root)] = sha256_file(path)
        listed = {e.path: e.sha256 for e in manifest.entries if e.kind == "file" and e.path.startswith("versions/")}
        self.assertEqual(listed, on_disk)
        self.assertGreater(len(listed), 5)

    def assert_repeat_install_is_a_no_op(self, wheel):
        before = self.ws.snapshot()

        code, document = self.install(wheel)

        self.assertEqual((code, document["result"], document["actions"]), (0, "unchanged", []))
        self.assertEqual(self.ws.snapshot(), before, "mtime_ns, inode, mode and content of every path must be identical")


class DryRunIntegrationTest(IntegrationCase):
    """A2: a dry run (text and JSON) writes nothing anywhere in a seeded temp tree."""

    def seed_foreign_files(self):
        with open(os.path.join(self.ws.bin_dir, "unrelated-tool"), "w", encoding="utf-8") as stream:
            stream.write("foreign\n")
        with open(os.path.join(self.ws.home, ".bashrc"), "w", encoding="utf-8") as stream:
            stream.write("# user file\n")

    def test_dry_run_leaves_the_whole_tree_identical_and_prints_the_plan_the_real_run_executes(self):
        wheel = build_wheel("0.1.0")
        self.seed_foreign_files()
        skill = ["--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir, "--skill-sha256", sha256_bytes(self.ws.skill_bytes)]
        before = self.ws.snapshot()

        code_json, out_json, err_json = run_installer(self.ws, self.install_args(wheel, "--dry-run", *skill))
        code_text, out_text, err_text = run_installer(self.ws, [a for a in self.install_args(wheel, "--dry-run", *skill) if a != "--json"])

        self.assertEqual((code_json, err_json, code_text, err_text), (0, "", 0, ""))
        self.assertEqual(self.ws.snapshot(), before)
        planned = json.loads(out_json)
        self.assertEqual((planned["result"], planned["dry_run"]), ("dry_run", True))
        self.assertIn("dry run", out_text)
        code, real = self.install(wheel, *skill)
        self.assertEqual((code, real["result"]), (0, "installed"))
        self.assertEqual(normalised(planned["actions"]), normalised(real["actions"]))


class AuditRecorder:
    """sys.addaudithook cannot be removed, so one hook is installed and switched on and off."""

    INSTALLED = None

    def __init__(self):
        self.active = False
        self.events = []

    @classmethod
    def get(cls):
        if cls.INSTALLED is None:
            cls.INSTALLED = cls()
            sys.addaudithook(cls.INSTALLED._hook)
        return cls.INSTALLED

    def _hook(self, event, args):
        if self.active:
            self.events.append((event, args))

    def recording(self):
        recorder = self

        class _Context:
            def __enter__(self):
                recorder.events = []
                recorder.active = True
                return recorder

            def __exit__(self, *exc):
                recorder.active = False

        return _Context()


PATH_EVENTS = ("open", "os.listdir", "os.scandir", "os.chmod", "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.symlink",
               "os.truncate", "os.utime", "os.chown", "os.link")


def paths_touched(events):
    touched = []
    for event, args in events:
        if event in PATH_EVENTS:
            touched.extend(a for a in args[:2] if isinstance(a, str))
    return touched


def run_in_process(workspace, argv):
    """The installer CLI in this process (so an audit hook sees it), relaxed policy, real venv and pip."""
    import io
    from lifecycle.installer_test_runner import relaxed_composition
    from sb_installer.cli import main
    environ = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": workspace.home}
    out, err = io.StringIO(), io.StringIO()
    code = main(list(argv), composition=relaxed_composition(environ), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


class NoClobberIntegrationTest(IntegrationCase):
    """A4: foreign files are never replaced, and user-owned sentinels are never opened."""

    def forbidden_paths(self):
        lookalike = os.path.dirname(self.ws.skill_dir)
        return set(self.ws.sentinels) | {self.ws.config_dir, self.ws.state_dir, lookalike}

    def assert_no_forbidden_access(self, events):
        forbidden = self.forbidden_paths()
        for path in paths_touched(events):
            self.assertNotIn(path, forbidden)
            self.assertFalse(path.startswith(self.ws.config_dir + "/") or path.startswith(self.ws.state_dir + "/"), path)

    def test_foreign_bin_file_is_refused_then_no_bin_link_installs_around_it_with_a_fresh_skill_dir(self):
        wheel = build_wheel("0.1.0")
        foreign = os.path.join(self.ws.bin_dir, "second-brain")
        with open(foreign, "wb") as stream:
            stream.write(b"foreign program")
        os.chmod(foreign, 0o755)
        mtimes = self.sentinel_mtimes()
        fresh_skills = self.ws.path("fresh-skills")
        os.mkdir(fresh_skills)
        skill = ["--skill-source", self.ws.skill_source, "--skill-dir", fresh_skills, "--skill-sha256", sha256_bytes(self.ws.skill_bytes)]
        before_refusal = self.ws.snapshot()

        recorder = AuditRecorder.get()
        with recorder.recording():
            refused = run_in_process(self.ws, self.install_args(wheel))
        events = list(recorder.events)
        self.assertEqual(refused[0], 3)
        self.assertEqual(json.loads(refused[1])["error"]["code"], "bin_target_foreign")
        self.assertEqual(self.ws.snapshot(), before_refusal, "a refusal changes nothing")
        before_foreign = os.lstat(foreign)
        with recorder.recording():
            installed = run_in_process(self.ws, self.install_args(wheel, "--no-bin-link", *skill, bin_link=False))
        events += recorder.events
        self.assertEqual(installed[0], 0, installed)
        after_foreign = os.lstat(foreign)
        self.assertEqual((after_foreign.st_ino, after_foreign.st_mtime_ns, after_foreign.st_mode),
                         (before_foreign.st_ino, before_foreign.st_mtime_ns, before_foreign.st_mode))
        with open(foreign, "rb") as stream:
            self.assertEqual(stream.read(), b"foreign program")
        with open(os.path.join(fresh_skills, "second-brain", "SKILL.md"), "rb") as stream:
            self.assertEqual(stream.read(), self.ws.skill_bytes)
        self.assertEqual(os.listdir(fresh_skills), ["second-brain"])
        self.assert_sentinels_intact(mtimes)
        self.assert_no_forbidden_access(events)

    def test_foreign_skill_target_is_refused_with_zero_changes(self):
        wheel = build_wheel("0.1.0")
        target = os.path.join(self.ws.skill_dir, "second-brain")
        os.mkdir(target)
        with open(os.path.join(target, "SKILL.md"), "wb") as stream:
            stream.write(b"someone else's skill")
        skill = ["--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir, "--skill-sha256", sha256_bytes(self.ws.skill_bytes)]
        before = self.ws.snapshot()

        code, document = self.install(wheel, *skill)

        self.assertEqual((code, document["error"]["code"]), (3, "skill_target_foreign"))
        self.assertEqual(self.ws.snapshot(), before)


class ChecksumIntegrationTest(IntegrationCase):
    """A6: every checksum refusal is exit 3, carries an error code and writes nothing."""

    def assert_refused(self, args, code):
        before = self.ws.snapshot()
        status, out, err = run_installer(self.ws, args)
        document = json.loads(out)
        self.assertEqual((status, document["result"], document["error"]["code"]), (3, "refused", code), out + err)
        self.assertEqual(self.ws.snapshot(), before)

    def test_checksum_refusals_write_nothing(self):
        wheel = build_wheel("0.1.0")
        base = ["install", "--wheel", wheel.path, "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"]
        other_sums = self.ws.path("bundle", "OTHER_SUMS")
        with open(other_sums, "w", encoding="utf-8") as stream:
            stream.write(f"{wheel.sha256}  something-else.whl\n")
        skill = ["--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir]
        before = self.ws.snapshot()

        self.assert_refused(base + ["--sha256", "0" * 64], "checksum_mismatch")
        self.assert_refused(base, "checksum_missing")
        self.assert_refused(base + ["--checksums", other_sums], "checksum_entry_missing")
        self.assert_refused(base + ["--sha256", wheel.sha256] + skill + ["--skill-sha256", "0" * 64], "skill_checksum_mismatch")
        self.assert_refused(base + ["--sha256", wheel.sha256] + skill, "skill_checksum_missing")
        self.assertEqual(self.ws.snapshot(), before)


class UpgradeIntegrationTest(IntegrationCase):
    """A5: upgrade keeps exactly the previous version; the installed CLI reports the new version."""

    def test_upgrade_chain_keeps_current_and_previous_only(self):
        mtimes = self.sentinel_mtimes()
        first, second, third = build_wheel("0.1.0"), build_wheel("0.1.1"), build_wheel("0.1.2")

        self.assertEqual(self.install(first)[1]["result"], "installed")
        code, upgraded = self.install(second)

        self.assertEqual((code, upgraded["result"]), (0, "upgraded"))
        manifest = self.manifest()
        versions = sorted(os.listdir(os.path.join(self.ws.root, "versions")))
        self.assertEqual(len(versions), 2)
        self.assertEqual(os.readlink(os.path.join(self.ws.root, "current")), f"versions/{manifest.version_id}")
        self.assertTrue(manifest.version_id.startswith("0.1.1-") and manifest.previous_id.startswith("0.1.0-"))
        self.assertEqual(self.installed_cli("--version")[1].strip(), "second-brain 0.1.1")
        self.assertEqual(self.status()[0], 0)

        self.assertEqual(self.install(third)[1]["result"], "upgraded")
        manifest = self.manifest()
        self.assertEqual(sorted(os.listdir(os.path.join(self.ws.root, "versions"))), sorted([manifest.version_id, manifest.previous_id]))
        self.assertTrue(manifest.version_id.startswith("0.1.2-") and manifest.previous_id.startswith("0.1.1-"))
        self.assertEqual(self.installed_cli("--version")[1].strip(), "second-brain 0.1.2")
        self.assertEqual(self.status()[0], 0)
        self.assert_sentinels_intact(mtimes)


class VerificationGateIntegrationTest(IntegrationCase):
    """A7: a wheel whose installed CLI reports another version fails the install and changes nothing."""

    def state_without_bundle_and_lock_text(self):
        """Content of everything except the bundle dir; the lock file's diagnostic text is rewritten on every run."""
        lock = os.path.join(self.ws.root, "lock")
        state = {p: v for p, v in content_snapshot(self.ws.top).items() if not p.startswith(self.ws.bundle)}
        state[lock] = ("lock file", os.path.exists(lock))
        return state

    def test_tampered_wheel_fails_with_exit_4_and_the_previous_version_stays_current(self):
        good, bad = build_wheel("0.1.0"), build_wheel("0.1.3", tamper_version_output=True)
        self.install(good)
        manifest_path = os.path.join(self.ws.root, "manifest.json")
        with open(manifest_path, "rb") as stream:
            manifest_before = stream.read()
        before = self.state_without_bundle_and_lock_text()

        code, document = self.install(bad)

        self.assertEqual((code, document["result"], document["error"]["code"]), (4, "failed", "verify_failed"), document)
        self.assertEqual(self.state_without_bundle_and_lock_text(), before)
        with open(manifest_path, "rb") as stream:
            self.assertEqual(stream.read(), manifest_before)
        self.assertEqual(self.installed_cli("--version")[1].strip(), "second-brain 0.1.0")
        self.assertEqual(len(os.listdir(os.path.join(self.ws.root, "versions"))), 1)


WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
FORBIDDEN_EVENTS = ("os.mkdir", "os.rename", "os.remove", "os.rmdir", "os.symlink", "os.chmod", "os.chown", "os.truncate", "os.link",
                    "os.utime", "os.exec", "os.posix_spawn", "os.fork", "subprocess.Popen", "os.mkfifo", "os.mknod")


def write_or_process_events(events):
    """Events that write to the filesystem or start a process."""
    found = []
    for event, args in events:
        if event == "open" and len(args) >= 3 and isinstance(args[2], int) and args[2] & WRITE_FLAGS:
            found.append((event, args[0]))
        elif event in FORBIDDEN_EVENTS or event.startswith("shutil."):
            found.append((event, args[0] if args else None))
    return found


class ReadOnlyIntegrationTest(IntegrationCase):
    """A2 (audit hook) and A8: dry-run and status never write, never start a process; status lists every drift."""

    def test_dry_run_in_process_emits_no_write_or_process_audit_events(self):
        wheel = build_wheel("0.1.0")
        skill = ["--skill-source", self.ws.skill_source, "--skill-dir", self.ws.skill_dir, "--skill-sha256", sha256_bytes(self.ws.skill_bytes)]
        recorder = AuditRecorder.get()

        with recorder.recording():
            code, out, err = run_in_process(self.ws, self.install_args(wheel, "--dry-run", *skill))

        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["result"], "dry_run")
        self.assertEqual(write_or_process_events(recorder.events), [])
        self.assertTrue(recorder.events, "the hook must have seen the reads of the dry run")

    def test_status_is_read_only_and_lists_each_kind_of_drift(self):
        wheel = build_wheel("0.1.0")
        self.install(wheel)
        recorder = AuditRecorder.get()
        with recorder.recording():
            clean = run_in_process(self.ws, ["status", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"])
        self.assertEqual((clean[0], json.loads(clean[1])["result"]), (0, "unchanged"))
        self.assertEqual(write_or_process_events(recorder.events), [])
        venv = os.path.join(self.ws.root, "current", "venv")
        modified = os.path.join(os.path.realpath(venv), "pyvenv.cfg")
        with open(modified, "a", encoding="utf-8") as stream:
            stream.write("tampered\n")
        deleted = os.path.join(os.path.realpath(venv), "bin", "second-brain")
        os.unlink(deleted)
        stray = os.path.join(os.path.realpath(venv), "stray.txt")
        with open(stray, "w", encoding="utf-8") as stream:
            stream.write("x")
        link = os.path.join(self.ws.bin_dir, "second-brain")
        os.unlink(link)
        os.symlink("/usr/bin/true", link)
        before = self.ws.snapshot()

        with recorder.recording():
            code, out, err = run_in_process(self.ws, ["status", "--prefix", self.ws.root, "--bin-dir", self.ws.bin_dir, "--json"])

        self.assertEqual((code, err), (6, ""))
        self.assertEqual(self.ws.snapshot(), before)
        self.assertEqual(write_or_process_events(recorder.events), [])
        found = {(a["op"], a["path"]) for a in json.loads(out)["actions"]}
        self.assertEqual(found, {("drift_modified", modified), ("drift_missing", deleted), ("drift_unmanaged", stray), ("drift_retargeted", link)})


@unittest.skipUnless(PY_OLD, "the strict production entry only refuses on CPython < 3.12; on newer hosts it runs normally (host gate)")
class StrictProductionEntryTest(IntegrationCase):
    """A9: the production entry has no relaxing flag and refuses this 3.11 sandbox. This is sandbox evidence for the guard only."""

    def test_python_m_sb_installer_refuses_cpython_below_3_12_with_exit_3_and_an_explicit_message(self):
        wheel = build_wheel("0.1.0")
        before = self.ws.snapshot()

        code, out, err = run_installer(self.ws, self.install_args(wheel), strict=True)

        document = json.loads(out)
        self.assertEqual((code, err), (3, ""))
        self.assertEqual((document["result"], document["error"]["code"]), ("refused", "unsupported_python"))
        self.assertIn("requires CPython 3.12 or newer", document["error"]["message"])
        self.assertIn("{}.{}.{}".format(*sys.version_info[:3]), document["error"]["message"])
        self.assertEqual(self.ws.snapshot(), before)

    def test_no_command_line_flag_can_relax_the_policy(self):
        wheel = build_wheel("0.1.0")

        code, out, err = run_installer(self.ws, self.install_args(wheel, "--ignore-requires-python"), strict=True)

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["code"], "usage_error")


class WheelContentsTest(unittest.TestCase):
    """A13: installer/ and tests/ are not part of the wheel."""

    def test_a_wheel_built_from_the_whole_tree_contains_only_the_package_and_its_dist_info(self):
        from lifecycle.installer_integration import build_whole_tree_wheel, wheel_members
        wheel = build_whole_tree_wheel()

        members = wheel_members(wheel.path)

        top_level = {name.split("/")[0] for name in members}
        self.assertEqual(top_level, {"hermes_second_brain", "hermes_second_brain-0.1.0.dist-info"})
        self.assertFalse([m for m in members if "sb_installer" in m or m.startswith(("installer", "tests", "docs", "adapters"))])


if __name__ == "__main__":
    unittest.main()
