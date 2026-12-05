"""WV2-5: the `install-skill` command through the real parser, composition and presenters (in process, real temp dirs).

The use case and the two adapters have their own tests (test_wv2_skill_*). This module pins what the card adds: the
parser (flags, usage errors), the routing and exit codes, the composition (the environment mapping reaches the protected
locations; the config is never read), and the two presenters (document key order, text lines, escaping).
Evidence: CPython 3.11.18 sandbox only; synthetic temp directories.
"""

import argparse
import contextlib
import io
import json
import os
import unittest
from unittest import mock

from hermes_second_brain import composition
from hermes_second_brain.adapters.json_presenter import JsonPresenter
from hermes_second_brain.adapters.text_presenter import TextPresenter
from hermes_second_brain.cli import build_parser, main
from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode, exit_code_for
from hermes_second_brain.usecases.install_skill import InstallSkill, InstallSkillResponse, SkillWarning

from lifecycle.hostile_support import AuditRecorder
from lifecycle.wv2_skill_fs_support import OTHER_BYTES, World, names, read_file, snapshot, write_file

WARNING = SkillWarning(rules.WARNING_CODE, rules.WARNING_MESSAGE)
DOCUMENT_KEYS = ["schema_version", "ok", "action", "dry_run", "skill_file", "sha256", "created_dir", "warnings"]


def run_main(argv, environment=None):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(argv, environment=environment if environment is not None else {})
    return code, stdout.getvalue(), stderr.getvalue()


def run_usage(argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        with unittest.TestCase().assertRaises(SystemExit) as caught:
            main(argv, environment={})
    return caught.exception.code, stdout.getvalue(), stderr.getvalue()


def response(action="installed", skill_file="/d/second-brain/SKILL.md", dry_run=False, created_dir=True):
    return InstallSkillResponse(action, dry_run, skill_file, rules.SKILL_SHA256, created_dir, (WARNING,))


class ParserTest(unittest.TestCase):
    def test_the_command_takes_skill_dir_dry_run_and_json_and_no_config(self):
        parsed = build_parser("0").parse_args(["install-skill", "--skill-dir", "/x", "--dry-run", "--json"])

        self.assertEqual((parsed.command, parsed.skill_dir, parsed.dry_run, parsed.json), ("install-skill", "/x", True, True))
        self.assertFalse(hasattr(parsed, "config"))

    def test_the_defaults_are_a_real_run_with_text_output(self):
        parsed = build_parser("0").parse_args(["install-skill", "--skill-dir", "/x"])

        self.assertEqual((parsed.dry_run, parsed.json), (False, False))

    def test_a_missing_skill_dir_an_unknown_flag_and_config_are_usage_errors_with_no_document(self):
        for label, argv in (
            ("missing flag", ["install-skill"]),
            ("missing flag with json", ["install-skill", "--json"]),
            ("missing value", ["install-skill", "--skill-dir"]),
            ("unknown flag", ["install-skill", "--skill-dir", "/x", "--force"]),
            ("config is not accepted", ["install-skill", "--skill-dir", "/x", "--config", "/c.toml"]),
            ("positional", ["install-skill", "--skill-dir", "/x", "extra"]),
            ("source flag", ["install-skill", "--skill-dir", "/x", "--skill-source", "/s"]),
        ):
            with self.subTest(label):
                code, stdout, stderr = run_usage(argv)

                self.assertEqual(code, 2)
                self.assertEqual(stdout, "")
                self.assertIn("usage:", stderr)
                self.assertNotIn("schema_version", stderr)

    def test_the_help_text_is_honest(self):
        parser = build_parser("0")
        subparsers = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
        text = " ".join(subparsers.choices["install-skill"].format_help().split())

        for phrase in ("packaged skill file only", "never replaces", "not proof", "--skill-dir DIR", "--dry-run", "--json"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)
        self.assertNotIn("--config", text)
        self.assertIn("existing absolute directory", text)

    def test_the_one_line_summary_in_the_command_list_is_honest_too(self):
        listing = " ".join(build_parser("0").format_help().split())

        for phrase in ("install-skill", "install the packaged skill file only", "never replaces a file", "not proof that a host loaded it"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, listing)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.world = World(self)

    def run_command(self, *extra, skill_dir=None, environment=None):
        argv = ["install-skill", "--skill-dir", self.world.dir if skill_dir is None else skill_dir, *extra]
        return run_main(argv, self.world.environment if environment is None else environment)

    def test_text_mode_prints_three_lines_on_stdout_and_nothing_on_stderr(self):
        code, stdout, stderr = self.run_command()

        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertEqual(
            stdout.split("\n"),
            [f"install-skill: installed {self.world.target}", f"sha256: {rules.SKILL_SHA256}",
             f"warning: {rules.WARNING_CODE}: {rules.WARNING_MESSAGE}", ""],
        )
        self.assertEqual(read_file(self.world.target), read_file(os.path.join(
            os.path.dirname(rules.__file__), os.pardir, "skill_data", "SKILL.md")))

    def test_json_mode_prints_one_document_in_the_documented_key_order(self):
        code, stdout, stderr = self.run_command("--json")

        self.assertEqual((code, stderr), (0, ""))
        document = json.loads(stdout)
        self.assertEqual(list(document), DOCUMENT_KEYS)
        self.assertEqual(
            document,
            {"schema_version": 1, "ok": True, "action": "installed", "dry_run": False, "skill_file": self.world.target,
             "sha256": rules.SKILL_SHA256, "created_dir": True,
             "warnings": [{"code": rules.WARNING_CODE, "message": rules.WARNING_MESSAGE}]},
        )
        self.assertEqual(stdout.count("\n"), stdout.rstrip("\n").count("\n") + 1)

    def test_a_dry_run_writes_nothing_and_says_would_install(self):
        before = snapshot(self.world.root)

        code, stdout, _ = self.run_command("--dry-run", "--json")

        self.assertEqual(code, 0)
        document = json.loads(stdout)
        self.assertEqual((document["action"], document["dry_run"], document["created_dir"]), ("would_install", True, True))
        self.assertEqual(snapshot(self.world.root), before)

    def test_a_repeat_is_unchanged_with_exit_zero_and_still_carries_the_warning_in_both_modes(self):
        self.run_command()

        for extra in ((), ("--json",), ("--dry-run",), ("--dry-run", "--json")):
            with self.subTest(extra=extra):
                code, stdout, stderr = self.run_command(*extra)

                self.assertEqual((code, stderr), (0, ""))
                self.assertIn(rules.WARNING_CODE, stdout)
                self.assertIn("unchanged" if "--dry-run" not in extra else "would_leave_unchanged", stdout)
        self.assertEqual(names(self.world.subdir), ["SKILL.md"])

    def test_a_foreign_file_is_exit_12_and_stays_byte_equal(self):
        os.mkdir(self.world.subdir)
        write_file(self.world.target, OTHER_BYTES)

        code, stdout, stderr = self.run_command("--json")

        self.assertEqual(code, exit_code_for(ErrorCode.SKILL_TARGET_FOREIGN))
        self.assertEqual(code, 12)
        self.assertEqual(stderr, "")
        self.assertEqual(json.loads(stdout)["error"]["code"], "SKILL_TARGET_FOREIGN")
        self.assertEqual(read_file(self.world.target), OTHER_BYTES)

    def test_an_invalid_dir_is_exit_11_in_text_mode_on_stderr_only(self):
        code, stdout, stderr = self.run_command(skill_dir="relative/dir")

        self.assertEqual((code, stdout), (11, ""))
        self.assertTrue(stderr.startswith("error: SKILL_DIR_INVALID: "), stderr)
        self.assertEqual(stderr.count("\n"), 1)

    def test_an_invalid_dir_in_json_mode_is_the_error_document_on_stdout_only(self):
        code, stdout, stderr = self.run_command("--json", skill_dir=self.world.path("missing"))

        self.assertEqual((code, stderr), (11, ""))
        document = json.loads(stdout)
        self.assertEqual(list(document), ["schema_version", "error"])
        self.assertEqual(list(document["error"]), ["code", "message"])
        self.assertEqual(document["error"]["code"], "SKILL_DIR_INVALID")

    def test_a_tampered_package_is_exit_13_and_writes_nothing(self):
        class TamperedPackage:
            def read_skill(self):
                return OTHER_BYTES

        before = snapshot(self.world.root)
        with mock.patch.object(composition, "PackagedSkill", TamperedPackage):
            code, stdout, stderr = self.run_command("--json")

        self.assertEqual((code, stderr), (13, ""))
        self.assertEqual(json.loads(stdout)["error"]["code"], "SKILL_INTEGRITY")
        self.assertEqual(snapshot(self.world.root), before)

    def test_an_input_output_failure_is_exit_8(self):
        with mock.patch("hermes_second_brain.adapters.skill_directory.FilesystemSkillDirectory.lstat_kind", side_effect=PermissionError):
            code, stdout, _ = self.run_command("--json")

        self.assertEqual(code, 8)
        self.assertEqual(json.loads(stdout)["error"]["code"], "IO_ERROR")

    def test_an_unexpected_exception_is_exit_70_with_the_class_name_only(self):
        with mock.patch("hermes_second_brain.adapters.skill_directory.FilesystemSkillDirectory.lstat_kind", side_effect=RuntimeError("secret detail")):
            code, stdout, stderr = self.run_command()

        self.assertEqual((code, stdout), (70, ""))
        self.assertEqual(stderr, "error: INTERNAL_ERROR: RuntimeError\n")

    def test_the_exit_code_of_every_failure_comes_from_exit_code_for(self):
        for error, expected in ((ErrorCode.SKILL_DIR_INVALID, 11), (ErrorCode.SKILL_TARGET_FOREIGN, 12), (ErrorCode.SKILL_INTEGRITY, 13),
                                (ErrorCode.IO_ERROR, 8), (ErrorCode.INTERNAL_ERROR, 70)):
            with self.subTest(error=error):
                self.assertEqual(exit_code_for(error), expected)

    def test_the_streams_are_configured_like_the_other_commands(self):
        with mock.patch("hermes_second_brain.cli._configure_streams") as configure:
            self.run_command("--json")
            self.run_command()

        self.assertEqual([call.args for call in configure.call_args_list], [(True,), (False,)])


TURKISH = "ışık"


def ascii_stream():
    raw = io.BytesIO()
    return raw, io.TextIOWrapper(raw, encoding="ascii", errors="strict", write_through=True)


class StreamEncodingTest(unittest.TestCase):
    """Same promise as for the other commands (tests/test_cli_streams.py): never crash on unencodable output; JSON is UTF-8."""

    def setUp(self):
        self.world = World(self)
        self.skill_dir = os.path.join(self.world.root, f"skills-{TURKISH}")
        os.mkdir(self.skill_dir)

    def run_with_ascii_streams(self, argv):
        raw_out, text_out = ascii_stream()
        raw_err, text_err = ascii_stream()
        with contextlib.redirect_stdout(text_out), contextlib.redirect_stderr(text_err):
            code = main(argv, environment=self.world.environment)
        return code, raw_out.getvalue(), raw_err.getvalue()

    def test_text_mode_shows_unencodable_characters_as_escapes(self):
        code, stdout, stderr = self.run_with_ascii_streams(["install-skill", "--skill-dir", self.skill_dir, "--dry-run"])

        self.assertEqual((code, stderr), (0, b""))
        self.assertIn(b"skills-\\u0131\\u015f\\u0131k/second-brain/SKILL.md", stdout)

    def test_json_mode_writes_utf8_whatever_the_locale(self):
        code, stdout, stderr = self.run_with_ascii_streams(["install-skill", "--skill-dir", self.skill_dir, "--dry-run", "--json"])

        self.assertEqual((code, stderr), (0, b""))
        self.assertEqual(json.loads(stdout.decode("utf-8"))["skill_file"], os.path.join(self.skill_dir, "second-brain", "SKILL.md"))
        self.assertIn(TURKISH.encode("utf-8"), stdout)

    def test_an_error_in_text_mode_never_crashes_on_an_unencodable_character(self):
        code, stdout, stderr = self.run_with_ascii_streams(["install-skill", "--skill-dir", f"relative-{TURKISH}"])

        self.assertEqual((code, stdout), (11, b""))
        self.assertTrue(stderr.startswith(b"error: SKILL_DIR_INVALID: "))


class NeverReadsTheConfigTest(unittest.TestCase):
    """install-skill must work with no config file and with SECOND_BRAIN_CONFIG pointing at a missing file."""

    def setUp(self):
        self.world = World(self)

    def test_it_works_with_a_missing_explicit_config_in_the_environment_and_never_opens_it(self):
        missing = self.world.path("no-such-config.toml")
        environment = {**self.world.environment, "SECOND_BRAIN_CONFIG": missing, "XDG_CONFIG_HOME": self.world.path("no-xdg")}

        with AuditRecorder() as recorder:
            code, stdout, stderr = run_main(["install-skill", "--skill-dir", self.world.dir, "--json"], environment)

        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["action"], "installed")
        touched = [path for _, path in recorder.paths() if path.startswith((missing, self.world.path("no-xdg")))]
        self.assertEqual(touched, [])

    def test_the_config_source_and_the_checks_of_the_application_are_never_called(self):
        class Tripwire:
            def __getattr__(self, name):
                raise AssertionError(f"install-skill touched the config source: {name}")

        with mock.patch.object(composition, "TomlConfigSource", lambda environment: Tripwire()):
            code, _, stderr = run_main(["install-skill", "--skill-dir", self.world.dir], self.world.environment)

        self.assertEqual((code, stderr), (0, ""))

    def test_the_command_does_not_depend_on_the_config_flag_machinery(self):
        code, _, stderr = run_main(["install-skill", "--skill-dir", self.world.dir], {"SECOND_BRAIN_CONFIG": ""})

        self.assertEqual((code, stderr), (0, ""))


class CompositionTest(unittest.TestCase):
    def test_the_application_has_an_install_skill_use_case(self):
        application = composition.build_application({})

        self.assertIsInstance(application.install_skill, InstallSkill)

    def test_the_environment_mapping_given_to_the_composition_reaches_the_protected_locations(self):
        world = World(self)
        data_home = world.path("data")
        install_root = os.path.join(data_home, "second-brain")
        os.makedirs(install_root)

        refused = run_main(["install-skill", "--skill-dir", install_root, "--json"], {"HOME": world.home, "XDG_DATA_HOME": data_home})
        accepted = run_main(["install-skill", "--skill-dir", install_root, "--dry-run", "--json"], {"HOME": world.home})

        self.assertEqual(refused[0], 11)
        self.assertEqual(json.loads(refused[1])["error"]["code"], "SKILL_DIR_INVALID")
        self.assertEqual(accepted[0], 0)
        self.assertEqual(os.listdir(install_root), [])

    def test_without_a_mapping_the_real_process_environment_is_used(self):
        world = World(self)
        install_root = os.path.join(world.path("data"), "second-brain")
        os.makedirs(install_root)

        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": world.path("data"), "HOME": world.home}):
            code, stdout, _ = run_via_real_environment(["install-skill", "--skill-dir", install_root, "--json"])

        self.assertEqual(code, 11)
        self.assertEqual(json.loads(stdout)["error"]["code"], "SKILL_DIR_INVALID")


def run_via_real_environment(argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class JsonPresenterTest(unittest.TestCase):
    def render(self, value):
        return JsonPresenter().install_skill(value)

    def test_the_document_has_the_documented_keys_in_order_and_goes_to_stdout_only(self):
        presentation = self.render(response())

        self.assertEqual(presentation.stderr, "")
        document = json.loads(presentation.stdout)
        self.assertEqual(list(document), DOCUMENT_KEYS)
        self.assertEqual(document["schema_version"], 1)
        self.assertIs(document["ok"], True)
        self.assertEqual(list(document["warnings"][0]), ["code", "message"])

    def test_every_action_and_flag_is_passed_through(self):
        for action, dry_run, created in (("installed", False, True), ("unchanged", False, False), ("would_install", True, True),
                                         ("would_leave_unchanged", True, False)):
            with self.subTest(action=action):
                document = json.loads(self.render(response(action, dry_run=dry_run, created_dir=created)).stdout)

                self.assertEqual((document["action"], document["dry_run"], document["created_dir"]), (action, dry_run, created))

    def test_serialisation_is_the_one_of_every_other_document(self):
        from hermes_second_brain.adapters.json_document import render_json

        value = response(skill_file="/d/\u2028\u202e\x85/second-brain/SKILL.md")
        document = {"schema_version": 1, "ok": True, "action": "installed", "dry_run": False, "skill_file": value.skill_file,
                    "sha256": value.sha256, "created_dir": True, "warnings": [{"code": WARNING.code, "message": WARNING.message}]}

        text = self.render(value).stdout

        self.assertEqual(text, render_json(document))
        for raw in ("\u2028", "\u202e", "\x85"):
            self.assertNotIn(raw, text)
        self.assertIn("\\u2028", text)

    def test_the_warnings_are_listed_in_order(self):
        two = InstallSkillResponse("installed", False, "/d/second-brain/SKILL.md", "a" * 64, True, (WARNING, SkillWarning("w2", "second")))

        codes = [item["code"] for item in json.loads(self.render(two).stdout)["warnings"]]

        self.assertEqual(codes, [rules.WARNING_CODE, "w2"])


class TextPresenterTest(unittest.TestCase):
    def render(self, value):
        return TextPresenter().install_skill(value)

    def test_three_lines_on_stdout_and_nothing_on_stderr(self):
        presentation = self.render(response("would_install", dry_run=True))

        self.assertEqual(presentation.stderr, "")
        self.assertEqual(
            presentation.stdout,
            f"install-skill: would_install /d/second-brain/SKILL.md\nsha256: {rules.SKILL_SHA256}\n"
            f"warning: {rules.WARNING_CODE}: {rules.WARNING_MESSAGE}\n",
        )

    def test_one_warning_line_per_warning(self):
        two = InstallSkillResponse("unchanged", False, "/d/second-brain/SKILL.md", "a" * 64, False, (WARNING, SkillWarning("w2", "second")))

        lines = self.render(two).stdout.splitlines()

        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[3], "warning: w2: second")

    def test_a_newline_or_control_character_in_the_path_cannot_start_a_forged_line(self):
        value = response(skill_file="/d/x\nwarning: forged: line\x1b[31m/second-brain/SKILL.md")

        presentation = self.render(value)

        self.assertEqual(len(presentation.stdout.splitlines()), 3)
        self.assertNotIn("\x1b", presentation.stdout)
        self.assertIn("\\n", presentation.stdout)
        self.assertIn("\\x1b", presentation.stdout)

    def test_errors_use_the_existing_error_presentation(self):
        from hermes_second_brain.domain.errors import SecondBrainError

        error = SecondBrainError(ErrorCode.SKILL_TARGET_FOREIGN, "m")

        self.assertEqual(TextPresenter().error(error).stderr, "error: SKILL_TARGET_FOREIGN: m\n")
        self.assertEqual(json.loads(JsonPresenter().error(error).stdout)["error"], {"code": "SKILL_TARGET_FOREIGN", "message": "m"})


if __name__ == "__main__":
    unittest.main()
