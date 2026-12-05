"""S9: argument hostility through the real CLI entry (`sb_installer.cli.main`). Evidence: CPython 3.11.18 sandbox only.

Every case runs in a fresh workspace with a strict UTF-8 text stream (so a message that cannot be encoded would crash the way it
would on a terminal), and must: exit 2 or 3 with an explicit error code, print no traceback, and write nothing at all.
"""

import io
import json
import os
import shutil
import threading
import unittest

from sb_installer.cli import main
from sb_installer.domain.report import Action, Notice, Preserved, Report, render_text

from lifecycle.hostile_support import Decoy, read, write
from lifecycle.installer_fakes import Harness, Workspace, composition_for


def strict_stream():
    return io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="strict")


def drained(stream):
    stream.flush()
    return stream.buffer.getvalue().decode("utf-8")


class ArgumentCase(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.harness = Harness(self.ws)
        self.wheel, self.sha = self.ws.wheel("0.1.0")
        self.cwd = os.getcwd()
        os.chdir(self.ws.top)
        self.addCleanup(os.chdir, self.cwd)

    def install_argv(self, **overrides):
        values = {"--wheel": self.wheel, "--sha256": self.sha, "--prefix": self.ws.root, "--bin-dir": self.ws.bin_dir}
        values.update(overrides)
        return ["install"] + [word for key, value in values.items() if value is not None for word in (key, value)]

    def run_cli(self, argv, environ=None):
        out, err = strict_stream(), strict_stream()
        code = main(list(argv), composition=composition_for(self.harness, environ), stdout=out, stderr=err)
        return code, drained(out), drained(err)

    def assert_rejected(self, argv, codes=None, exit_codes=(2, 3), environ=None, label=""):
        before = self.ws.snapshot(self.ws.top)
        for mode in ([], ["--json"]):
            code, out, err = self.run_cli(list(argv) + mode, environ)
            self.assertIn(code, exit_codes, (label, mode, out, err))
            self.assertNotIn("Traceback", out + err, label)
            if mode:
                document = json.loads(out)
                self.assertIn(document["result"], ("refused", "failed"), label)
                if codes is not None:
                    self.assertIn(document["error"]["code"], codes, (label, document["error"]))
            self.assertEqual(self.ws.snapshot(self.ws.top), before, f"{label}: nothing may be written")


class OddValuesTest(ArgumentCase):
    def test_relative_empty_and_tilde_directories_are_refused_not_resolved_against_the_working_directory(self):
        for flag in ("--prefix", "--bin-dir"):
            for label, value in (("relative", "rel/dir"), ("dot", "."), ("dotdot", ".."), ("empty", ""), ("tilde", "~/sb"), ("tilde alone", "~")):
                with self.subTest(flag=flag, value=label):
                    self.setUp()
                    self.assert_rejected(self.install_argv(**{flag: value}), ("path_invalid",), label=f"{flag} {label}")

    def test_a_relative_or_empty_skill_dir_is_refused(self):
        for label, value in (("relative", "skills"), ("tilde", "~/skills")):
            with self.subTest(skill_dir=label):
                self.setUp()
                argv = self.install_argv() + ["--skill-source", self.ws.skill_source, "--skill-dir", value, "--skill-sha256", "a" * 64]
                self.assert_rejected(argv, ("path_invalid",), label=label)

    def test_every_command_refuses_a_relative_prefix(self):
        for command in ("status", "rollback", "uninstall", "recover"):
            with self.subTest(command=command):
                self.assert_rejected([command, "--prefix", "relative"], ("path_invalid",), label=command)

    def test_nul_bytes_non_utf8_names_and_oversized_paths_are_refused_without_a_traceback(self):
        cases = {
            "nul in prefix": {"--prefix": self.ws.root + "\0x"}, "nul in bin dir": {"--bin-dir": self.ws.bin_dir + "\0"},
            "nul in wheel": {"--wheel": self.wheel + "\0"}, "non-utf8 prefix": {"--prefix": self.ws.top + "/pre\udcff\udcfe"},
            "non-utf8 bin dir": {"--bin-dir": self.ws.top + "/bin\udcff"}, "non-utf8 wheel": {"--wheel": self.ws.top + "/w\udcff.whl"},
            "a megabyte of path": {"--prefix": "/" + "a" * 1_000_000}, "component longer than NAME_MAX": {"--prefix": self.ws.top + "/" + "a" * 300},
            "depth 5000": {"--prefix": self.ws.top + "/a" * 5000},
            "empty wheel": {"--wheel": ""}, "empty sha": {"--sha256": ""}, "short sha": {"--sha256": "abc"}, "sha with a newline": {"--sha256": self.sha + "\n"},
            "sha with unicode digits": {"--sha256": "\u0663" * 64}, "sha with 0x": {"--sha256": "0x" + self.sha[:62]}, "sha of the wrong length": {"--sha256": self.sha + "0"},
        }
        for label, overrides in cases.items():
            with self.subTest(case=label):
                self.setUp()
                self.assert_rejected(self.install_argv(**overrides), None, label=label)

    def test_a_wheel_that_is_a_directory_or_missing_is_refused(self):
        for label, wheel in (("directory", self.ws.bundle), ("missing", self.ws.path("bundle", "hermes_second_brain-9.9.9-py3-none-any.whl"))):
            with self.subTest(wheel=label):
                self.assert_rejected(self.install_argv(**{"--wheel": wheel}), ("wheel_name_invalid", "wheel_not_found", "checksum_mismatch"), label=label)

    def test_a_fifo_given_as_the_wheel_is_refused_without_blocking_on_it(self):
        fifo = os.path.join(self.ws.bundle, "hermes_second_brain-0.2.0-py3-none-any.whl")
        os.mkfifo(fifo)
        outcome = []

        def attempt():
            outcome.append(self.run_cli(self.install_argv(**{"--wheel": fifo}) + ["--json"]))

        worker = threading.Thread(target=attempt, daemon=True)
        worker.start()
        worker.join(10)
        if worker.is_alive():
            release = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK) if self._reader_waiting(fifo) else None
            if release is not None:
                os.close(release)
            worker.join(5)
            self.fail("the installer blocked on a FIFO given as the wheel")
        code, out, err = outcome[0]
        self.assertIn(code, (2, 3), (out, err))
        self.assertEqual(self.harness.runner.calls, [])
        self.assertEqual(sorted(os.listdir(self.ws.path("prefix"))), [])

    @staticmethod
    def _reader_waiting(fifo):
        try:
            os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
            return True
        except OSError:
            return False


    def test_control_characters_in_a_path_are_escaped_in_text_output_and_cannot_forge_a_line(self):
        prefix = self.ws.path("prefix", "x\nwarning forged_code: not a real warning")

        code, out, err = self.run_cli(self.install_argv(**{"--prefix": prefix}) + ["--dry-run"])

        self.assertEqual(code, 0, (out, err))
        self.assertFalse([line for line in out.splitlines() if line.startswith("warning forged_code")], out)
        self.assertIn("x\\nwarning forged_code", out)


class ReportTextIsAlwaysEncodableTest(unittest.TestCase):
    def test_a_path_with_undecodable_bytes_is_rendered_escaped_so_a_strict_stream_can_write_it(self):
        report = Report(command="status", result="drift", dry_run=False, actions=(Action("drift_modified", "/x/\udcff\udcfe", "differs"),),
                        preserved=(Preserved("/y/\udc80", "kept"),), warnings=(Notice("w", "tab\there"),))

        text = render_text(report)

        text.encode("utf-8")
        self.assertIn("/x/\\udcff\\udcfe", text)
        self.assertNotIn("\t", text)


class OptionInjectionTest(ArgumentCase):
    def test_a_value_that_looks_like_an_option_is_a_usage_error_or_a_refused_name_never_an_option_of_pip(self):
        injections = ["-evil.whl", "--index-url=http://evil.invalid/simple", "-r", "--find-links", "-e"]
        for value in injections:
            with self.subTest(value=value):
                self.setUp()
                self.assert_rejected(self.install_argv(**{"--wheel": value}), None, label=value)
                self.setUp()
                self.assert_rejected(["install", f"--wheel={value}", "--sha256", self.sha, "--prefix", self.ws.root], None, label="=" + value)
        self.assertEqual(self.harness.runner.calls, [])

    def test_wheel_file_names_that_would_break_out_of_the_requirements_line_or_a_path_are_refused_before_anything_is_written(self):
        names = ["hermes_second_brain-0.1.0 @ file:///evil-py3-none-any.whl", "hermes_second_brain-0.1.0\n--index-url http://evil.invalid-py3-none-any.whl",
                 "hermes_second_brain-0.1.0;rm -py3-none-any.whl", "hermes_second_brain-$(id)-py3-none-any.whl", "hermes_second_brain-`id`-py3-none-any.whl",
                 "hermes_second_brain-..-py3-none-any.whl", "hermes_second_brain-0.1.0-py3-none-any.whl.exe", "../hermes_second_brain-0.1.0-py3-none-any.whl",
                 "hermes_second_brain-0.1.0--hash=sha256:" + "0" * 64 + "-py3-none-any.whl", "HERMES_SECOND_BRAIN-0.1.0-py3-none-any.whl",
                 "other_package-0.1.0-py3-none-any.whl", "hermes_second_brain-0.1.0-cp311-cp311-linux_x86_64.whl", "hermes_second_brain-0.1.0-py3-none-any.whl\u202e"]
        for name in names:
            with self.subTest(name=name):
                self.setUp()
                path = os.path.join(self.ws.bundle, name.replace("/", "_"))
                data = b"synthetic wheel"
                write(path, data)
                import hashlib
                sha = hashlib.sha256(data).hexdigest()
                self.assert_rejected(self.install_argv(**{"--wheel": path, "--sha256": sha}), ("wheel_name_invalid", "bad_version_id"), label=name)
        self.assertEqual(self.harness.runner.calls, [])


class UsageTest(ArgumentCase):
    def test_unknown_commands_flags_and_a_huge_argument_list_are_usage_errors_with_exit_2(self):
        cases = {"no command": [], "unknown command": ["format"], "option as command": ["--install"], "double dash": ["--", "install"],
                 "unknown flag": ["status", "--purge-user-data"], "huge list": ["status"] + ["x"] * 50_000, "huge value": ["status", "--prefix"] + ["/" + "a" * 100_000 + "\0"],
                 "install without wheel": ["install"], "both sha and checksums": self.install_argv(**{"--checksums": self.ws.path("bundle", "x")})}
        for label, argv in cases.items():
            with self.subTest(case=label):
                self.assert_rejected(argv, None, exit_codes=(2, 3), label=label)

    def test_there_is_no_flag_that_purges_user_data_or_relaxes_the_environment_policy(self):
        for flag in ("--purge", "--purge-user-data", "--force", "--allow-old-python", "--relax", "--ignore-requires-python", "--no-verify", "--insecure"):
            with self.subTest(flag=flag):
                code, out, err = self.run_cli(["install", flag, "--wheel", self.wheel, "--sha256", self.sha])
                self.assertEqual(code, 2, (out, err))


class OverlapVariantsTest(ArgumentCase):
    """`--prefix` that reaches the config or state dir by other spellings is still refused, and the user data is untouched."""

    def test_trailing_slash_dotdot_and_symlink_spellings_of_the_config_and_state_dirs_are_refused(self):
        decoy = Decoy(self.ws)
        os.symlink(self.ws.config_dir, self.ws.path("link-to-config"))
        os.symlink(os.path.dirname(self.ws.state_dir), self.ws.path("link-to-state-parent"))
        for label, prefix in {
            "config dir with trailing slash": self.ws.config_dir + "/", "config dir through dotdot": self.ws.config_dir + "/../second-brain",
            "config dir through a double slash": self.ws.config_dir.replace("/.config/", "//.config//"), "symlink to the config dir": self.ws.path("link-to-config"),
            "inside the state dir": os.path.join(self.ws.state_dir, "sub", "root"), "state dir through a symlinked parent": self.ws.path("link-to-state-parent", "second-brain"),
            "parent of the config dir": os.path.dirname(self.ws.config_dir),
        }.items():
            with self.subTest(prefix=label):
                before = {path: read(path) for path in self.ws.sentinels}
                self.assert_rejected(self.install_argv(**{"--prefix": prefix}), ("root_overlaps_user_data", "root_invalid", "root_not_dedicated"), label=label)
                self.assertEqual({path: read(path) for path in self.ws.sentinels}, before)
                decoy.assert_untouched(self)

    def test_dotdot_and_trailing_slash_spellings_of_a_good_prefix_install_into_the_one_normalised_directory(self):
        spelled = self.ws.path("prefix", "x", "..", "second-brain") + "/"

        code, out, err = self.run_cli(self.install_argv(**{"--prefix": spelled}) + ["--json"])

        self.assertEqual((code, json.loads(out)["result"]), (0, "installed"), (out, err))
        self.assertTrue(os.path.isfile(os.path.join(self.ws.root, "manifest.json")))
        self.assertEqual(json.loads(read(os.path.join(self.ws.root, "manifest.json")))["root"], self.ws.root)


class BinDirOverlapTest(ArgumentCase):
    """`--bin-dir` that is, or lies inside, the install root, config dir or state dir is refused up front (bin_dir_invalid).

    Install and every later command share one predicate, so an accepted install is never bricked by manifest_invalid afterwards.
    """

    def bin_dir_spellings(self):
        link = self.ws.path("link-to-config")
        os.symlink(self.ws.config_dir, link)
        nested = os.path.join(self.ws.config_dir, "bin")
        os.makedirs(nested)
        for sub in ("versions", "tmp"):
            os.makedirs(os.path.join(self.ws.root, sub))
        return {
            "config dir": self.ws.config_dir, "state dir": self.ws.state_dir, "install root": self.ws.root,
            "root/versions": os.path.join(self.ws.root, "versions"), "root/tmp": os.path.join(self.ws.root, "tmp"),
            "config dir/bin": nested, "symlink to the config dir": link,
        }

    def test_a_bin_dir_inside_the_root_or_user_data_is_refused_by_install_and_dry_run_with_nothing_written(self):
        for label, bin_dir in self.bin_dir_spellings().items():
            for extra in ([], ["--dry-run"]):
                with self.subTest(bin_dir=label, extra=extra):
                    before = {path: read(path) for path in self.ws.sentinels}
                    self.assert_rejected(self.install_argv(**{"--bin-dir": bin_dir}) + extra, ("bin_dir_invalid",), exit_codes=(3,), label=label)
                    self.assertEqual({path: read(path) for path in self.ws.sentinels}, before)
                    self.assertFalse(os.path.lexists(os.path.join(bin_dir, "second-brain")), label)

    def test_a_bin_dir_whose_link_path_would_be_the_absent_config_or_state_dir_is_refused_by_install_and_dry_run_with_nothing_written(self):
        for label, user_dir in (("config dir", self.ws.config_dir), ("state dir", self.ws.state_dir)):
            for extra in ([], ["--dry-run"]):
                with self.subTest(link_path=label, extra=extra):
                    self.setUp()
                    user_dir = {"config dir": self.ws.config_dir, "state dir": self.ws.state_dir}[label]
                    shutil.rmtree(user_dir)
                    parent = os.path.dirname(user_dir)
                    self.assertEqual(os.path.join(parent, "second-brain"), user_dir)

                    self.assert_rejected(self.install_argv(**{"--bin-dir": parent}) + extra, ("bin_dir_invalid",), exit_codes=(3,), label=label)
                    self.assertFalse(os.path.lexists(user_dir), label)

    def test_a_bin_dir_inside_user_data_is_not_checked_when_no_bin_link_is_requested(self):
        code, out, err = self.run_cli(self.install_argv(**{"--bin-dir": self.ws.config_dir}) + ["--no-bin-link", "--json"])

        self.assertEqual((code, json.loads(out)["result"]), (0, "installed"), (out, err))
        self.assertEqual(os.listdir(self.ws.config_dir), ["config.toml"])

    def test_a_bin_dir_that_install_accepts_is_accepted_by_every_later_command(self):
        code, out, err = self.run_cli(self.install_argv() + ["--json"])
        self.assertEqual((code, json.loads(out)["result"]), (0, "installed"), (out, err))

        for command, codes in (("status", (0,)), ("recover", (0,)), ("rollback", (3,)), ("uninstall", (0,))):
            with self.subTest(command=command):
                code, out, err = self.run_cli([command, "--prefix", self.ws.root, "--json"])
                document = json.loads(out)
                self.assertIn(code, codes, (out, err))
                self.assertNotEqual((document.get("error") or {}).get("code"), "manifest_invalid")
        self.assertEqual(document["result"], "uninstalled")
        self.assertFalse(os.path.lexists(os.path.join(self.ws.bin_dir, "second-brain")))


if __name__ == "__main__":
    unittest.main()
