"""The building blocks of scripts/lifecycle_gate.py with an injected command runner (no installer, venv or pip is started)."""

import hashlib
import os
import unittest
from pathlib import Path

from lifecycle.lifecycle_gate_support import GOOD_ENVIRONMENT, NESTED_SKIP_REASON, OLD_ENVIRONMENT, FakeRun, REPO_ROOT, facts, lg, new_dir

FIXTURE = REPO_ROOT / "tests" / "fixtures" / "golden"
CANARY = "LG_TEST_CANARY_SECRET"
WHEEL = "hermes_second_brain-0.1.0-py3-none-any.whl"
SDIST = "hermes_second_brain-0.1.0.tar.gz"


def make_bundle(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, data in ((WHEEL, b"wheel-bytes-" * 20), (SDIST, b"sdist-bytes-" * 20), ("second-brain-installer.pyz", b"pyz"),
                       ("SKILL.md", b"skill\n"), ("SHA256SUMS", b"sums\n"), ("PROVENANCE.json", b"{}\n")):
        (directory / name).write_bytes(data)
    return directory


def make_context(testcase, environment=OLD_ENVIRONMENT, run=None, repo=REPO_ROOT, bundle=None, base_environment=None):
    work = new_dir(testcase) / "work"
    work.mkdir()
    return lg.GateContext(
        repo=Path(repo), fixture=FIXTURE, work_dir=work, python="/opt/py/bin/python3", environment=environment,
        base_environment=base_environment if base_environment is not None else {"PATH": os.environ.get("PATH", "/usr/bin")},
        run=run or FakeRun(), bundle_dir=bundle, bundle_is_given=bundle is not None,
    )


class ChildEnvironmentTest(unittest.TestCase):
    def test_only_the_allow_list_and_the_temp_tree_reach_a_child(self):
        context = make_context(self, base_environment={"PATH": "/p", "LANG": "C", CANARY: "s3cret", "PIP_INDEX_URL": "x", "PYTHONPATH": "/evil", "HOME": "/real/home", "XDG_CONFIG_HOME": "/real/config"})

        env = context.child_environment()

        self.assertEqual(set(env), {"PATH", "LANG", "HOME", "TMPDIR", "PYTHONDONTWRITEBYTECODE", "SECOND_BRAIN_LG_ACTIVE"})
        self.assertEqual((env["PYTHONDONTWRITEBYTECODE"], env["SECOND_BRAIN_LG_ACTIVE"]), ("1", "1"))
        self.assertTrue(env["HOME"].startswith(str(context.work_dir)))
        self.assertTrue(env["TMPDIR"].startswith(str(context.work_dir)))

    def test_a_world_puts_home_and_every_xdg_directory_inside_its_tree(self):
        context = make_context(self)
        world = lg.World(context.work_dir / "w", FIXTURE)

        env = context.child_environment(world=world, EXTRA="1")

        for key in ("HOME", "TMPDIR", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            self.assertTrue(env[key].startswith(str(world.top)), key)
        self.assertEqual(env["EXTRA"], "1")

    def test_without_a_path_in_the_parent_a_default_path_is_used(self):
        self.assertEqual(make_context(self, base_environment={}).child_environment()["PATH"], os.defpath)


class WorldTest(unittest.TestCase):
    def setUp(self):
        self.world = lg.World(new_dir(self) / "w", FIXTURE)

    def test_the_seeded_user_data_exists_and_the_notes_are_a_copy_of_the_fixture(self):
        self.assertTrue((self.world.config_dir / "config.toml").is_file())
        self.assertTrue((self.world.state_dir / "USER_SENTINEL_STATE.txt").is_file())
        self.assertTrue((self.world.lookalike / ".env").is_file())
        self.assertTrue((self.world.skill_dir / ".hub" / "index.json").is_file())
        self.assertTrue((self.world.skill_dir / "other-skill" / "SKILL.md").is_file())
        self.assertFalse(self.world.prefix.exists(), "the install root starts absent")
        self.assertIn(str(self.world.notes), (self.world.config_dir / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(len(list(self.world.notes.rglob("*.md"))), len(list((FIXTURE / "notes").rglob("*.md"))))

    def test_no_canary_looks_like_a_real_secret(self):
        for path in self.world.sentinel_files():
            if path.suffix in (".txt", "") or path.name in (".env", "config.yaml"):
                self.assertNotIn("sk-", path.read_text(encoding="utf-8"))

    def test_the_sentinel_snapshot_sees_a_changed_byte_a_changed_mode_and_a_removed_file(self):
        before = self.world.sentinel_snapshot()
        env_file = self.world.lookalike / ".env"

        env_file.write_text(env_file.read_text(encoding="utf-8") + "x", encoding="utf-8")
        self.assertNotEqual(self.world.sentinel_snapshot(), before)
        env_file.write_text(env_file.read_text(encoding="utf-8")[:-1], encoding="utf-8")
        os.utime(env_file, ns=(1, 1))
        self.assertNotEqual(self.world.sentinel_snapshot(), before, "an equal body with another mtime still counts")

    def test_the_managed_skill_directory_is_not_a_sentinel_but_its_siblings_are(self):
        (self.world.skill_dir / "second-brain").mkdir()
        (self.world.skill_dir / "second-brain" / "SKILL.md").write_text("ours", encoding="utf-8")

        names = {path.relative_to(self.world.top).as_posix() for path in self.world.sentinel_files()}

        self.assertNotIn("hermes-lookalike/skills/second-brain/SKILL.md", names)
        self.assertIn("hermes-lookalike/skills/other-skill/SKILL.md", names)

    def test_the_view_normalises_transaction_ids_and_leaves_out_the_lock(self):
        (self.world.prefix / "tmp" / "20261126T080041Z-8e078197").mkdir(parents=True)
        (self.world.prefix / "lock").write_text("pid", encoding="utf-8")
        (self.world.prefix / "manifest.json").write_text('{"txn": "20261126T080041Z-8e078197"}', encoding="utf-8")

        view = self.world.view()

        self.assertTrue(any("<txn>" in key for key in view))
        self.assertNotIn(str(self.world.prefix / "lock"), view)
        self.assertEqual(view[str(self.world.prefix / "manifest.json")][0], "file")

    def test_the_view_drops_empty_skeleton_directories_only(self):
        (self.world.prefix / "tmp").mkdir(parents=True)
        (self.world.prefix / "versions").mkdir()

        self.assertEqual(self.world.view(), {})

    def test_two_snapshots_of_an_untouched_tree_are_equal_and_a_new_file_is_a_difference(self):
        before = self.world.snapshot()
        self.assertEqual(lg.snapshot_differences(before, self.world.snapshot()), [])

        (self.world.top / "new.txt").write_text("x", encoding="utf-8")

        self.assertEqual(lg.snapshot_differences(before, self.world.snapshot()), ["added new.txt"])


class RunCheckTest(unittest.TestCase):
    def run_body(self, body, **options):
        context = make_context(self)
        return lg.run_check(context, "LG-X", body, **options)

    def test_a_body_that_returns_is_a_pass_with_its_reason(self):
        outcome = self.run_body(lambda session: "all good", with_world=False)

        self.assertEqual((outcome.status, outcome.reason), ("pass", "all good"))

    def test_a_failed_expectation_is_a_fail_with_the_message_and_the_commands_so_far(self):
        def body(session):
            session.execute(["/bin/true", "--flag"], cwd=session.context.work_dir, env={}, timeout=5, label="x")
            lg.require(False, "it broke")

        outcome = self.run_body(body, with_world=False)

        self.assertEqual((outcome.status, outcome.reason, outcome.commands), ("fail", "it broke", ("/bin/true --flag",)))

    def test_a_missing_prerequisite_is_not_run_and_a_skip_is_a_skip(self):
        def missing(session):
            raise lg.Unavailable("no bundle")

        def skipped(session):
            raise lg.Skipped("no baseline")

        self.assertEqual(self.run_body(missing, with_world=False).status, "not_run")
        self.assertEqual(self.run_body(skipped, with_world=False).status, "skip")

    def test_a_check_that_used_the_relaxed_composition_is_labelled_sandbox_relaxed(self):
        def body(session):
            session.relaxed = True
            return "ok"

        outcome = self.run_body(body, with_world=False)

        self.assertEqual(outcome.status, "sandbox_relaxed")
        self.assertIn("sandbox-relaxed", outcome.reason)

    def test_a_relaxed_check_that_failed_is_a_fail_not_a_relaxed_pass(self):
        def body(session):
            session.relaxed = True
            lg.require(False, "no")

        self.assertEqual(self.run_body(body, with_world=False).status, "fail")

    def test_a_crashing_check_becomes_a_failure_naming_the_error(self):
        def crash(context):
            raise KeyError("boom")

        results = lg.run_checks(make_context(self), (("LG-X", crash),))

        self.assertEqual((results[0].id, results[0].status), ("LG-X", "fail"))
        self.assertIn("KeyError", results[0].reason)

    def test_a_command_that_times_out_is_a_failure_with_the_exact_command(self):
        context = make_context(self, run=FakeRun(lambda argv: (None, "", "")))

        outcome = lg.run_check(context, "LG-X", lambda session: session.execute(
            ["/opt/py/bin/python3", "-B", "thing"], cwd=context.work_dir, env={}, timeout=7, label="the thing"), with_world=False)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("timed out after 7 s", outcome.reason)
        self.assertIn("<python> -B thing", outcome.reason)
        self.assertEqual(outcome.commands, ("<python> -B thing",))

    def test_recorded_commands_hide_the_machine_paths(self):
        context = make_context(self)
        session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))

        text = session.redacted(f"{context.python} {context.work_dir}/w/x {context.repo}/scripts/a.py")

        self.assertEqual(text, "<python> <world>/x <repo>/scripts/a.py")


class InstallerDriverTest(unittest.TestCase):
    def session(self, environment, **options):
        run = FakeRun(lambda argv: (0, '{"result": "installed", "error": null, "warnings": []}', ""))
        context = make_context(self, environment=environment, run=run, bundle=make_bundle(new_dir(self) / "bundle"), **options)
        return lg.Session(context, lg.World(context.work_dir / "w", FIXTURE)), run

    def test_a_production_interpreter_runs_the_pyz_with_no_pythonpath_and_is_not_relaxed(self):
        session, run = self.session(GOOD_ENVIRONMENT)

        outcome = session.installer("status", "--json")

        call = run.calls[0]
        self.assertEqual(call["argv"][:3], ["/opt/py/bin/python3", "-B", str(session.context.bundle_dir / "second-brain-installer.pyz")])
        self.assertNotIn("PYTHONPATH", call["env"])
        self.assertFalse(session.relaxed)
        self.assertEqual(outcome.result(), "installed")

    def test_an_old_interpreter_runs_the_test_only_runner_and_is_relaxed(self):
        session, run = self.session(OLD_ENVIRONMENT)

        session.installer("status", "--json")

        call = run.calls[0]
        self.assertEqual(call["argv"][2], str(REPO_ROOT / "tests" / "lifecycle" / "installer_test_runner.py"))
        self.assertEqual(call["env"]["PYTHONPATH"], str(REPO_ROOT / "installer"))
        self.assertTrue(session.relaxed)

    def test_a_crash_always_goes_through_the_runner_and_names_the_point_and_exit_code(self):
        session, run = self.session(GOOD_ENVIRONMENT)

        session.installer("install", "--json", crash_at="after_journal")

        argv = run.calls[0]["argv"]
        self.assertEqual(argv[2], str(REPO_ROOT / "tests" / "lifecycle" / "installer_test_runner.py"))
        self.assertEqual(argv[3:7], ["--crash-at", "after_journal", "--exit-code", "137"])
        self.assertFalse(session.relaxed, "the runner's relaxation has no effect on a >=3.12 interpreter, so it does not demote the result")

    def test_a_crash_on_an_old_interpreter_is_relaxed(self):
        session, _ = self.session(OLD_ENVIRONMENT)

        session.installer("install", "--json", crash_at="after_current")

        self.assertTrue(session.relaxed)

    def test_a_missing_test_runner_makes_the_check_not_run_not_failed(self):
        context = make_context(self, environment=OLD_ENVIRONMENT, repo=new_dir(self))
        session = lg.Session(context, lg.World(context.work_dir / "w", FIXTURE))

        with self.assertRaises(lg.Unavailable):
            session.installer("status", "--json")

    def test_the_child_never_sees_the_parent_canary(self):
        session, run = self.session(OLD_ENVIRONMENT, base_environment={"PATH": "/usr/bin", CANARY: "s3cret"})

        session.installer("status", "--json")
        session.installed("--version")

        for call in run.calls:
            self.assertNotIn(CANARY, call["env"])
            self.assertNotIn("s3cret", " ".join(call["env"].values()))
            self.assertTrue(call["env"]["HOME"].startswith(str(session.world.top)))
            self.assertTrue(call["cwd"].startswith(str(session.world.top)))

    def test_the_installed_cli_is_started_without_pythonpath_through_the_bin_link(self):
        session, run = self.session(OLD_ENVIRONMENT)

        session.installed("doctor", "--json")

        call = run.calls[0]
        self.assertEqual(call["argv"], [str(session.world.bin_dir / "second-brain"), "doctor", "--json"])
        self.assertNotIn("PYTHONPATH", call["env"])

    def test_install_args_for_the_bundle_wheel_use_the_checksums_file(self):
        session, _ = self.session(OLD_ENVIRONMENT)

        args = session.install_args()

        self.assertEqual(args[:3], ["install", "--wheel", str(session.context.bundle_dir / WHEEL)])
        self.assertIn("--checksums", args)
        self.assertNotIn("--sha256", args)
        self.assertNotIn("--skill-sha256", args)
        self.assertEqual(args[args.index("--prefix") + 1], str(session.world.prefix))
        self.assertEqual(args[-1], "--json")

    def test_install_args_for_another_wheel_give_both_sha256_values(self):
        session, _ = self.session(OLD_ENVIRONMENT)
        other = session.context.work_dir / "other-0.1.1-py3-none-any.whl"
        other.write_bytes(b"x")

        args = session.install_args(other, dry_run=True)

        self.assertNotIn("--checksums", args)
        self.assertEqual(args[args.index("--sha256") + 1], lg._sha256(b"x"))
        self.assertEqual(args[args.index("--skill-sha256") + 1], lg._sha256(b"skill\n"))
        self.assertEqual(args[-1], "--dry-run")

    def test_a_changed_sentinel_after_a_command_fails_the_check_naming_the_file(self):
        session, run = self.session(OLD_ENVIRONMENT)
        env_file = session.world.lookalike / ".env"

        def tamper(argv):
            env_file.write_text("changed", encoding="utf-8")
            return 0, "{}", ""

        run.answer = tamper
        with self.assertRaises(lg.CheckFailure) as caught:
            session.installer("status", "--json")

        self.assertIn("user data changed after status", str(caught.exception))
        self.assertIn(".env", str(caught.exception))

    def test_a_deleted_sentinel_also_fails_the_check(self):
        session, run = self.session(OLD_ENVIRONMENT)
        target = session.world.state_dir / "USER_SENTINEL_STATE.txt"

        def delete(argv):
            target.unlink()
            return 0, "{}", ""

        run.answer = delete
        with self.assertRaises(lg.CheckFailure):
            session.installer("uninstall", "--json")

    def test_expect_reports_exit_result_and_code_mismatches_in_one_message(self):
        session, _ = self.session(OLD_ENVIRONMENT)
        outcome = lg.Outcome(3, "", "boom", {"result": "refused", "error": {"code": "drift_present", "message": "m"}})

        with self.assertRaises(lg.CheckFailure) as caught:
            session.expect(outcome, 0, result="installed", code="x", what="the step")

        text = str(caught.exception)
        for part in ("the step", "exit 3, expected 0", "result 'refused', expected 'installed'", "error code 'drift_present', expected 'x'"):
            self.assertIn(part, text)

    def test_the_session_switches_worlds_and_takes_the_new_worlds_data_as_baseline(self):
        session, _ = self.session(OLD_ENVIRONMENT)
        other = lg.World(session.context.work_dir / "other", FIXTURE)

        session.use_world(other)
        session.watch_sentinels("after switching")

        self.assertIs(session.world, other)


NEEDS_CHECKSUM_TOOL = unittest.skipUnless(lg._platform_checksum_command({"PATH": os.environ.get("PATH", os.defpath)}), "neither sha256sum nor shasum is on PATH")


class BundleBodyTest(unittest.TestCase):
    def check(self, answer, bundle=True):
        run = FakeRun()
        run.answer = answer(run)
        directory = make_bundle(new_dir(self) / "given")
        context = make_context(self, run=run, bundle=directory if bundle else None)
        return lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False), run

    @staticmethod
    def answer(verify_good=0, verify_tampered=1, tool_good=0, tool_tampered=1):
        """Fake answers: release_bundle.py verify and the platform checksum tool, judged by the directory they look at."""
        def build(run):
            def respond(argv):
                tampered = "bundle-tampered" in (argv[4] if argv[1:2] == ["-B"] and len(argv) > 4 else run.calls[-1]["cwd"])
                if argv[1:2] == ["-B"] and argv[3:4] == ["verify"]:
                    return (verify_tampered if tampered else verify_good), "verify output", ""
                return (tool_tampered if tampered else tool_good), "", ""
            return respond
        return build

    def test_without_any_platform_checksum_tool_the_check_says_it_was_not_exercised(self):
        run = FakeRun()
        run.answer = self.answer()(run)
        context = make_context(self, run=run, bundle=make_bundle(new_dir(self) / "given"), base_environment={"PATH": str(new_dir(self))})

        outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "pass", outcome.reason)
        self.assertIn("not exercised", outcome.reason)
        self.assertEqual([s for s in outcome.evidence["steps"] if s["step"] == "platform_checksum_tool"][0]["status"][:13], "not exercised")

    def test_a_good_verify_and_a_refused_tampered_copy_pass(self):
        outcome, run = self.check(self.answer())

        self.assertEqual(outcome.status, "pass", outcome.reason)
        self.assertEqual(sorted(outcome.evidence["bundle_sha256"]), sorted(["PROVENANCE.json", "SHA256SUMS", "SKILL.md", "second-brain-installer.pyz", WHEEL, SDIST]))
        self.assertEqual(outcome.evidence["bundle_sha256"][SDIST], hashlib.sha256(b"sdist-bytes-" * 20).hexdigest())
        verifies = [call["argv"] for call in run.calls if "verify" in call["argv"]]
        self.assertEqual(len(verifies), 2)
        self.assertNotIn("--source-root", verifies[0], "a given bundle is not cross-checked against this tree")

    def test_a_failing_verify_is_a_failure_with_the_exit_status(self):
        outcome, _ = self.check(self.answer(verify_good=1))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("verify exited 1", outcome.reason)

    def test_a_tampered_copy_that_verify_accepts_is_a_failure(self):
        outcome, _ = self.check(self.answer(verify_tampered=0))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("one flipped byte", outcome.reason)

    @NEEDS_CHECKSUM_TOOL
    def test_a_platform_checksum_tool_that_rejects_the_good_bundle_is_a_failure(self):
        outcome, _ = self.check(self.answer(tool_good=1))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("on the untouched bundle", outcome.reason)

    def test_a_bundle_without_exactly_one_wheel_cannot_be_tampered_with_and_fails_the_check(self):
        for name, change in (("no wheel", lambda bundle: (bundle / WHEEL).unlink()),
                             ("two wheels", lambda bundle: (bundle / "hermes_second_brain-0.1.1-py3-none-any.whl").write_bytes(b"x"))):
            with self.subTest(case=name):
                directory = make_bundle(new_dir(self) / "given")
                change(directory)
                context = make_context(self, run=FakeRun(lambda argv: (0, "verify output", "")), bundle=directory)

                outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

                self.assertEqual(outcome.status, "fail")
                self.assertIn("the bundle has no single wheel to tamper with", outcome.reason)

    def test_a_bundle_without_exactly_one_sdist_fails_the_check_before_anything_is_verified(self):
        for name, change in (("no sdist", lambda bundle: (bundle / SDIST).unlink()),
                             ("two sdists", lambda bundle: (bundle / "hermes_second_brain-0.1.1.tar.gz").write_bytes(b"x"))):
            with self.subTest(case=name):
                directory = make_bundle(new_dir(self) / "given")
                change(directory)
                run = FakeRun(lambda argv: (0, "verify output", ""))
                context = make_context(self, run=run, bundle=directory)

                outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

                self.assertEqual(outcome.status, "fail")
                self.assertIn("the bundle has no single sdist", outcome.reason)
                self.assertEqual(run.calls, [])

    def test_the_context_finds_the_one_sdist_and_its_version(self):
        context = make_context(self, bundle=make_bundle(new_dir(self) / "b"))

        self.assertEqual(context.sdist_path().name, SDIST)
        self.assertEqual(lg.BUNDLE_SDIST_GLOB, "hermes_second_brain-*.tar.gz")
        self.assertEqual(len(lg.BUNDLE_FILES) + 2, 6, "four fixed names, one wheel and one sdist")
        (context.bundle_dir / SDIST).unlink()
        with self.assertRaises(lg.Unavailable):
            context.sdist_path()

    def test_the_tampered_copy_keeps_the_sdist_unchanged_and_flips_the_wheel(self):
        bundle = make_bundle(new_dir(self) / "bundle")
        context = make_context(self, bundle=bundle)

        copy = lg._tampered_copy(context, bundle)

        self.assertEqual((copy / SDIST).read_bytes(), (bundle / SDIST).read_bytes())
        self.assertNotEqual((copy / WHEEL).read_bytes(), (bundle / WHEEL).read_bytes())

    def test_a_bundle_that_changes_while_it_is_being_checked_fails_the_check(self):
        directory = make_bundle(new_dir(self) / "given")

        calls = []

        def answer(argv):
            calls.append(argv)
            (directory / "SKILL.md").write_bytes(b"changed by somebody while the gate was running\n")
            return (1 if len(calls) in (2, 4) else 0), "verify output", ""  # calls: verify, verify of the copy, checksum tool x2

        context = make_context(self, run=FakeRun(answer), bundle=directory)

        outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("the bundle changed while it was being checked", outcome.reason)

    def test_the_tamper_flips_exactly_one_byte_of_a_copy_and_never_of_the_bundle(self):
        bundle = make_bundle(new_dir(self) / "bundle")
        context = make_context(self, bundle=bundle)
        original = (bundle / WHEEL).read_bytes()

        copy = lg._tampered_copy(context, bundle)

        changed = [i for i, (a, b) in enumerate(zip(original, (copy / WHEEL).read_bytes())) if a != b]
        self.assertEqual(len(changed), 1)
        self.assertEqual((bundle / WHEEL).read_bytes(), original)
        self.assertEqual({p.name for p in copy.iterdir()}, {p.name for p in bundle.iterdir()})
        self.assertEqual((copy / "SKILL.md").read_bytes(), (bundle / "SKILL.md").read_bytes())

    @NEEDS_CHECKSUM_TOOL
    def test_a_platform_checksum_tool_that_accepts_the_tampered_copy_is_a_failure(self):
        outcome, _ = self.check(self.answer(tool_tampered=0))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("accepted the tampered copy", outcome.reason)

    def test_a_failing_build_is_a_failure_and_leaves_no_bundle_for_the_other_checks(self):
        run = FakeRun(lambda argv: (1, "", "pip exploded"))
        context = make_context(self, run=run)

        outcome = lg.run_check(context, "LG-BUNDLE", lg.bundle_body, with_world=False)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("build exited 1", outcome.reason)
        self.assertIsNone(context.bundle_dir)
        with self.assertRaises(lg.Unavailable):
            context.bundle_file("SKILL.md")


class ForgedWheelTest(unittest.TestCase):
    def test_the_forged_version_is_the_next_patch_version(self):
        self.assertEqual(lg._forged_version("0.1.0"), "0.1.1")
        self.assertEqual(lg._forged_version("1.2.9"), "1.2.10")

    def test_a_version_that_cannot_be_bumped_is_a_failure(self):
        for text in ("0.1", "0.1.0rc1", "x.y.z"):
            with self.subTest(text=text), self.assertRaises(lg.CheckFailure):
                lg._forged_version(text)

    def test_the_version_marker_must_occur_exactly_once(self):
        copy = new_dir(self) / "copy"
        (copy / "src" / "hermes_second_brain").mkdir(parents=True)
        init = copy / "src" / "hermes_second_brain" / "__init__.py"
        init.write_text('__version__ = "0.1.0"\n', encoding="utf-8")

        lg._force_version(copy, "0.1.0", "0.1.1")

        self.assertEqual(init.read_text(encoding="utf-8"), '__version__ = "0.1.1"\n')
        with self.assertRaises(lg.Unavailable):
            lg._force_version(copy, "0.1.0", "0.1.2")

    def test_the_sources_are_copied_to_a_temp_dir_without_bytecode_and_the_repo_is_untouched(self):
        context = make_context(self)
        destination = context.work_dir / "copy"

        lg._copy_sources(context, destination)

        names = {path.name for path in destination.rglob("*")}
        self.assertIn("pyproject.toml", names)
        self.assertIn("__init__.py", names)
        self.assertNotIn("__pycache__", names)
        self.assertNotIn("installer", names)
        self.assertNotIn("tests", names)

    def test_the_build_command_is_offline_and_relaxes_requires_python_only_on_old_interpreters(self):
        for environment, relaxed in ((OLD_ENVIRONMENT, True), (GOOD_ENVIRONMENT, False)):
            with self.subTest(relaxed=relaxed):
                run = FakeRun(lambda argv: (1, "", "stop here"))
                context = make_context(self, environment=environment, run=run, bundle=make_bundle(new_dir(self) / "b"))
                session = lg.Session(context)

                with self.assertRaises(lg.CheckFailure):
                    lg.forged_wheel(session)

                argv = run.calls[0]["argv"]
                for flag in ("--no-deps", "--no-build-isolation", "--no-index"):
                    self.assertIn(flag, argv)
                self.assertEqual("--ignore-requires-python" in argv, relaxed)
                self.assertEqual(run.calls[0]["env"]["PIP_CONFIG_FILE"], os.devnull)
                self.assertEqual(run.calls[0]["env"]["SOURCE_DATE_EPOCH"], "1700000000")

    def test_a_failed_forge_is_remembered_and_not_retried(self):
        run = FakeRun(lambda argv: (1, "", "no setuptools"))
        context = make_context(self, run=run, bundle=make_bundle(new_dir(self) / "b"))

        for _ in range(2):
            with self.assertRaises(lg.CheckFailure):
                lg.forged_wheel(lg.Session(context))

        self.assertEqual(len(run.calls), 1)


class UnitCheckTest(unittest.TestCase):
    def test_the_skip_reason_of_the_nested_harness_tests_carries_no_quote_character(self):
        # unittest prints a reason with an apostrophe in double quotes, which the shared line parser does not read
        self.assertNotIn(chr(39), NESTED_SKIP_REASON)
        self.assertNotIn(chr(34), NESTED_SKIP_REASON)

    OK_OUTPUT = (
        "test_a (lifecycle.test_x.A.test_a) ... ok\n"
        "test_b (test_y.B.test_b) ... skipped 'needs a real read-only mount'\n"
        "----------------------------------------------------------------------\nRan 2 tests in 0.1s\n\nOK (skipped=1)\n"
    )

    def outcome(self, code=0, out="", err=None):
        text = self.OK_OUTPUT if err is None else err
        context = make_context(self, run=FakeRun(lambda argv: (code, out, text)))
        return lg.run_check(context, "LG-UNIT", lg.unit_body, with_world=False)

    def test_a_clean_run_with_lifecycle_tests_passes_and_lists_every_skip(self):
        outcome = self.outcome()

        self.assertEqual(outcome.status, "pass", outcome.reason)
        self.assertEqual(outcome.evidence["skipped"], [{"test": "test_y.B.test_b", "reason": "needs a real read-only mount"}])
        self.assertEqual((outcome.evidence["tests_run"], outcome.evidence["lifecycle_tests_seen"]), (2, 1))

    def test_the_suite_command_is_the_documented_one_with_warnings_as_errors(self):
        run = FakeRun(lambda argv: (0, "", UnitCheckTest.OK_OUTPUT))
        context = make_context(self, run=run)

        outcome = lg.run_check(context, "LG-UNIT", lg.unit_body, with_world=False)

        self.assertEqual(run.calls[0]["argv"][1:], ["-B", "-W", "error", "-m", "unittest", "discover", "-s", "tests", "-v"])
        self.assertEqual(run.calls[0]["cwd"], str(REPO_ROOT))
        self.assertEqual(run.calls[0]["env"]["PYTHONPATH"], str(REPO_ROOT / "src"))
        self.assertEqual(run.calls[0]["env"]["SECOND_BRAIN_LG_ACTIVE"], "1")
        self.assertEqual(outcome.status, "pass")

    def test_a_nonzero_exit_is_a_failure(self):
        self.assertEqual(self.outcome(code=1).status, "fail")

    def test_a_failed_unittest_summary_is_a_failure_even_with_exit_zero(self):
        text = "test_a (lifecycle.x.A.test_a) ... FAIL\nRan 1 test in 0.1s\n\nFAILED (failures=1)\n"

        self.assertEqual(self.outcome(err=text).status, "fail")

    def test_zero_tests_is_a_failure(self):
        self.assertEqual(self.outcome(err="Ran 0 tests in 0.0s\n\nNO TESTS RAN\n").status, "fail")

    def test_a_run_without_any_lifecycle_test_is_a_failure(self):
        text = "test_a (test_y.B.test_a) ... ok\nRan 1 test in 0.1s\n\nOK\n"

        outcome = self.outcome(err=text)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("tests/lifecycle", outcome.reason)

    def test_the_footer_skip_count_is_recorded_next_to_the_listing(self):
        outcome = self.outcome()

        self.assertEqual(outcome.evidence["skipped_count"], 1)

    def test_a_skip_reason_with_an_apostrophe_that_the_parser_drops_fails_the_check(self):
        # unittest prints skipped "it's nested" with double quotes; the shared parser reads single quotes only
        text = ("test_a (lifecycle.test_x.A.test_a) ... ok\n"
                "test_b (test_y.B.test_b) ... skipped " + chr(34) + "it's nested" + chr(34) + "\n"
                "----------------------------------------------------------------------\nRan 2 tests in 0.1s\n\nOK (skipped=1)\n")

        outcome = self.outcome(err=text)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("skip list incomplete: listed 0 of 1", outcome.reason)
        self.assertEqual(outcome.evidence["skipped_count"], 1)

    def test_a_failed_footer_with_skips_is_counted_too(self):
        text = ("test_a (lifecycle.test_x.A.test_a) ... FAIL\n"
                "test_b (test_y.B.test_b) ... skipped 'x'\n"
                "Ran 2 tests in 0.1s\n\nFAILED (failures=1, skipped=1)\n")

        outcome = self.outcome(code=1, err=text)

        self.assertEqual(outcome.evidence["skipped_count"], 1)

    def test_a_footer_without_skips_means_zero(self):
        text = "test_a (lifecycle.x.A.test_a) ... ok\nRan 1 test in 0.1s\n\nOK\n"

        outcome = self.outcome(err=text)

        self.assertEqual((outcome.status, outcome.evidence["skipped_count"]), ("pass", 0))

    def test_a_timeout_is_a_failure_naming_the_command(self):
        context = make_context(self, run=FakeRun(lambda argv: (None, "", "")))

        outcome = lg.run_check(context, "LG-UNIT", lg.unit_body, with_world=False)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("timed out", outcome.reason)


class P1FrozenTest(unittest.TestCase):
    def fake_repo(self, entries):
        repo = new_dir(self) / "repo"
        (repo / "docs" / "lifecycle").mkdir(parents=True)
        lines = []
        for name, content, digest in entries:
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_bytes(content)
            lines.append(f"{digest or lg._sha256(content)}  {name}")
        (repo / "docs" / "lifecycle" / "P1_BASELINE.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return repo

    def outcome(self, repo, run=None):
        context = make_context(self, repo=repo, run=run or FakeRun())
        return lg.run_check(context, "LG-P1FROZEN", lg.p1frozen_body, with_world=False)

    def test_matching_files_pass(self):
        outcome = self.outcome(self.fake_repo([("src/a.py", b"a", None), ("README.md", b"r", None)]))

        self.assertEqual(outcome.status, "pass", outcome.reason)
        self.assertEqual(outcome.evidence["entries"], 2)

    def test_a_changed_file_fails_and_is_named(self):
        outcome = self.outcome(self.fake_repo([("src/a.py", b"a", "0" * 64)]))

        self.assertEqual(outcome.status, "fail")
        self.assertIn("changed src/a.py", outcome.reason)

    def test_a_missing_file_fails_and_is_named(self):
        repo = self.fake_repo([("src/a.py", b"a", None)])
        (repo / "src" / "a.py").unlink()

        outcome = self.outcome(repo)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("missing src/a.py", outcome.reason)

    def test_an_absent_baseline_file_is_a_skip_with_the_reason(self):
        outcome = self.outcome(new_dir(self))

        self.assertEqual(outcome.status, "skip")
        self.assertIn("P1_BASELINE.sha256 is absent", outcome.reason)

    def test_a_malformed_baseline_line_is_a_failure(self):
        repo = self.fake_repo([("src/a.py", b"a", None)])
        (repo / "docs" / "lifecycle" / "P1_BASELINE.sha256").write_text("not a checksum line\n", encoding="utf-8")

        self.assertEqual(self.outcome(repo).status, "fail")

    def test_an_empty_baseline_is_a_failure_not_a_vacuous_pass(self):
        repo = self.fake_repo([("src/a.py", b"a", None)])
        (repo / "docs" / "lifecycle" / "P1_BASELINE.sha256").write_text("", encoding="utf-8")

        self.assertEqual(self.outcome(repo).status, "fail")

    def test_the_platform_tool_disagreeing_is_a_failure_even_when_python_agrees(self):
        repo = self.fake_repo([("src/a.py", b"a", None)])

        outcome = self.outcome(repo, FakeRun(lambda argv: (1, "src/a.py: FAILED\n", "")))

        self.assertEqual(outcome.status, "fail")

    def test_the_real_repository_baseline_matches(self):
        context = make_context(self, run=FakeRun())

        outcome = lg.run_check(context, "LG-P1FROZEN", lg.p1frozen_body, with_world=False)

        self.assertEqual(outcome.status, "pass", outcome.reason)


class ImmutableCheckTest(unittest.TestCase):
    def context(self):
        base = new_dir(self)
        fixture = base / "fixture"
        (fixture / "notes").mkdir(parents=True)
        (fixture / "notes" / "a.md").write_text("a", encoding="utf-8")
        repo = base / "repo"
        repo.mkdir()
        (repo / "x.py").write_text("x", encoding="utf-8")
        (repo / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
        context = make_context(self, repo=repo)
        context.fixture = fixture
        context.fixture_snapshot_before = lg.snapshot_tree(fixture)
        context.repo_snapshot_before = lg.repo_snapshot(repo)
        return context, fixture, repo

    def check(self, context):
        return lg.run_check(context, "LG-IMMUTABLE", lg.immutable_body, with_world=False)

    def test_unchanged_trees_pass(self):
        context, _, _ = self.context()

        self.assertEqual(self.check(context).status, "pass")

    def test_a_changed_fixture_file_fails(self):
        context, fixture, _ = self.context()
        (fixture / "notes" / "a.md").write_text("b", encoding="utf-8")

        outcome = self.check(context)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("fixture: changed notes/a.md", outcome.reason)

    def test_a_new_file_in_the_repository_fails_and_a_pycache_is_caught(self):
        context, _, repo = self.context()
        (repo / "__pycache__").mkdir()

        outcome = self.check(context)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("repository: added __pycache__", outcome.reason)

    def test_the_git_entry_is_ignored(self):
        context, _, repo = self.context()
        (repo / ".git").write_text("gitdir: moved", encoding="utf-8")

        self.assertEqual(self.check(context).status, "pass")

    def test_a_given_bundle_that_changed_fails(self):
        context, _, _ = self.context()
        bundle = make_bundle(new_dir(self) / "bundle")
        context.bundle_dir, context.bundle_is_given = bundle, True
        context.bundle_snapshot_before = lg.snapshot_tree(bundle)
        (bundle / "SKILL.md").write_bytes(b"other")

        outcome = self.check(context)

        self.assertEqual(outcome.status, "fail")
        self.assertIn("given bundle: changed SKILL.md", outcome.reason)

    def test_a_missing_snapshot_is_a_failure_not_a_pass(self):
        context, _, _ = self.context()
        context.fixture_snapshot_before = None

        self.assertEqual(self.check(context).status, "fail")


class EnvironmentProbeTest(unittest.TestCase):
    def test_the_probe_facts_become_the_environment_and_the_command_is_recorded_without_paths(self):
        import json

        context = make_context(self, run=FakeRun(lambda argv: (0, json.dumps(facts()), "")))

        environment = lg.probe_environment(context)

        self.assertTrue(environment["environment_ok"])
        self.assertEqual(context.cache["probe_command"], "<python> -I -B <work>/probe.py")
        self.assertEqual(context.run.calls[0]["argv"][:3], ["/opt/py/bin/python3", "-I", "-B"])
        self.assertEqual(Path(context.run.calls[0]["argv"][3]).read_text(encoding="utf-8"), lg.PROBE_SOURCE)

    def test_an_interpreter_that_cannot_report_is_a_refusal(self):
        context = make_context(self, run=FakeRun(lambda argv: (1, "", "No module named sqlite3")))

        with self.assertRaises(lg.Refusal) as caught:
            lg.probe_environment(context)

        self.assertIn("could not report", str(caught.exception))

    def test_the_probe_source_runs_under_this_interpreter_and_reports_real_facts(self):
        import json
        import subprocess
        import sys

        probe = new_dir(self) / "probe.py"
        probe.write_text(lg.PROBE_SOURCE, encoding="utf-8")

        done = subprocess.run([sys.executable, "-I", "-B", str(probe)], capture_output=True, text=True, timeout=60, env={"PATH": os.environ.get("PATH", "")})

        reported = json.loads(done.stdout)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(reported["python_version"], list(sys.version_info[:3]))
        self.assertIs(reported["fts5_available"], True)
        self.assertEqual(reported["os_name"], os.name)


if __name__ == "__main__":
    unittest.main()
