"""The test-only runner `sbprocessing.state_runner` (card P3.1-4a, D4): JSON shape, exit codes, no leaks, usage errors.

Synthetic temporary worlds only. The runner is a test tool: nothing under `processing/` may know it.
"""

import io
import json
import os
import subprocess
import tempfile
import unittest

from sbprocessing import crash_support as support
from sbprocessing.crash_support import (
    CRASH_EXIT_CODE, EXIT_CONFIG, EXIT_INTERNAL, EXIT_OK, EXIT_PROCESSING, EXIT_USAGE, PAUSE_ENV, World,
    command_arguments, run_runner,
)

CANARY_TEXT = "NOTE-CONTENT-CANARY-7f3a91c2"
COUNT_KEYS = {"pending", "done", "blocked", "missing"}


class RunnerWorld(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.world = World(os.path.join(os.path.realpath(holder.name), "world"))
        self.world.write_note("canary.md", f"# canary\n\n{CANARY_TEXT}\n")

    def run_command(self, command, *operands, **options):
        return run_runner(self.world, command_arguments(self.world, command, *operands), **options)

    def assert_ok(self, run, command):
        self.assertEqual((EXIT_OK, ""), (run.returncode, run.stderr), run.stdout)
        self.assertEqual(1, len(run.stdout.splitlines()), "exactly one JSON line")
        self.assertEqual({"ok", "command", "result"}, set(run.payload))
        self.assertEqual((True, command), (run.payload["ok"], run.payload["command"]))
        return run.payload["result"]


class SuccessShapeTest(RunnerWorld):
    def test_refresh_reports_changed_generation_counts_and_transition_count(self):
        result = self.assert_ok(self.run_command("refresh"), "refresh")
        self.assertEqual({"changed", "generation", "counts", "directory_synced", "transitions"}, set(result))
        self.assertEqual((True, 1, 4, True), (result["changed"], result["generation"], result["transitions"], result["directory_synced"]))
        self.assertEqual({"pending": 4, "done": 0, "blocked": 0, "missing": 0}, result["counts"])

    def test_show_reports_presence_generation_counts_root_and_previous(self):
        self.assertEqual({"present": False, "generation": 0}, {key: self.assert_ok(self.run_command("show"), "show")[key] for key in ("present", "generation")})
        self.run_command("refresh")
        result = self.assert_ok(self.run_command("show"), "show")
        self.assertEqual({"present", "generation", "counts", "root_matches", "previous_present"}, set(result))
        self.assertEqual((True, 1, True, False), (result["present"], result["generation"], result["root_matches"], result["previous_present"]))
        self.assertEqual(COUNT_KEYS, set(result["counts"]))

    def test_recover_reports_action_and_the_names_it_touched(self):
        result = self.assert_ok(self.run_command("recover"), "recover")
        self.assertEqual({"action": "absent", "quarantined": [], "removed_temporaries": []}, result)

    def test_rebuild_has_the_shape_of_refresh(self):
        self.run_command("refresh")
        result = self.assert_ok(self.run_command("rebuild"), "rebuild")
        self.assertEqual({"changed", "generation", "counts", "directory_synced", "transitions"}, set(result))
        self.assertEqual(1, result["generation"])

    def test_mark_done_reports_the_new_generation(self):
        self.run_command("refresh")
        result = self.assert_ok(self.run_command("mark-done", "a.md", self.world.note_sha256("a.md")), "mark-done")
        self.assertEqual({"generation": 2, "directory_synced": True}, result)

    def test_the_runner_agrees_with_the_library_it_drives(self):
        shown = self.assert_ok(self.run_command("refresh"), "refresh")
        again = self.world.library.refresh(self.world.config)
        self.assertEqual((False, shown["generation"]), (again.changed, again.generation))
        self.assertEqual(shown["counts"], {"pending": again.counts.pending, "done": again.counts.done,
                                           "blocked": again.counts.blocked, "missing": again.counts.missing})


class ExitCodeTest(RunnerWorld):
    def assert_refused(self, run, exit_code, code):
        self.assertEqual(exit_code, run.returncode, run.stdout + run.stderr)
        self.assertEqual("", run.stderr, "no traceback, nothing on stderr")
        self.assertEqual({"ok", "command", "error"}, set(run.payload))
        self.assertFalse(run.payload["ok"])
        self.assertEqual(code, run.payload["error"]["code"])
        return run.payload["error"]

    def test_a_missing_config_file_is_the_p1_code_with_exit_3(self):
        run = run_runner(self.world, ["refresh", "--config", os.path.join(self.world.base, "config", "absent.toml")])
        self.assert_refused(run, EXIT_CONFIG, "CONFIG_INVALID")

    def test_a_missing_source_root_is_the_p1_code_with_exit_3(self):
        os.rename(self.world.source, self.world.source + "-gone")
        self.assert_refused(self.run_command("refresh"), EXIT_CONFIG, "CONFIG_INVALID")

    def test_a_p1_error_carries_its_code_only(self):
        os.rename(self.world.source, self.world.source + "-gone")
        run = self.run_command("refresh")
        self.assertEqual({"code"}, set(run.payload["error"]), "the P1 message may name the root, so it is not forwarded")

    def test_a_processing_error_is_exit_20_with_its_code(self):
        self.run_command("refresh")
        with open(self.world.state_path, "wb") as handle:
            handle.write(support.DAMAGED_STATE)
        error = self.assert_refused(self.run_command("refresh"), EXIT_PROCESSING, "STATE_CORRUPT")
        self.assertEqual({"code", "message"}, set(error))

    def test_an_unknown_note_is_exit_20(self):
        self.run_command("refresh")
        self.assert_refused(self.run_command("mark-done", "nope.md", "0" * 64), EXIT_PROCESSING, "UNKNOWN_NOTE")

    def test_any_other_exception_is_exit_70_with_the_class_name_only(self):
        from sbprocessing import state_runner

        class Exploding:
            def refresh(self, config_path):
                raise ValueError(f"secret {self.__class__} {CANARY_TEXT} {self_root}")

        self_root = self.world.source
        out = io.StringIO()
        exit_code = state_runner.main(["refresh", "--config", self.world.config], environ={}, build=lambda hook, environment: Exploding(), stdout=out)
        self.assertEqual(EXIT_INTERNAL, exit_code)
        self.assertEqual({"ok": False, "command": "refresh", "error": {"code": "INTERNAL_ERROR", "type": "ValueError"}}, json.loads(out.getvalue()))
        for leaked in (CANARY_TEXT, self.world.source, "Traceback"):
            self.assertNotIn(leaked, out.getvalue())


class NoLeakTest(RunnerWorld):
    def test_no_command_prints_the_source_root_or_note_content(self):
        runs = [self.run_command("show"), self.run_command("refresh"), self.run_command("show"), self.run_command("recover"),
                self.run_command("mark-done", "canary.md", self.world.note_sha256("canary.md")), self.run_command("rebuild"),
                self.run_command("mark-done", "canary.md", "f" * 64), self.run_command("mark-done", "gone.md", "f" * 64)]
        os.rename(self.world.source, self.world.source + "-gone")
        runs.append(self.run_command("refresh"))
        for run in runs:
            for leaked in (self.world.source, CANARY_TEXT, "Traceback"):
                with self.subTest(command=run.payload["command"], leaked=leaked):
                    self.assertNotIn(leaked, run.stdout + run.stderr)


class UsageTest(RunnerWorld):
    def run_raw(self, *words):
        return subprocess.run(
            [*support.runner_argv([]), *words], env=support.minimal_environment(self.world.home), cwd=self.world.home,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False,
        )

    def test_an_unknown_crash_point_is_a_usage_error_so_a_typo_cannot_look_unreachable(self):
        run = self.run_raw("--crash-at", "after_lok", "--exit-code", str(CRASH_EXIT_CODE), "refresh", "--config", self.world.config)
        self.assertEqual((EXIT_USAGE, ""), (run.returncode, run.stdout))
        self.assertIn("usage", run.stderr.lower())
        self.assertFalse(os.path.exists(self.world.state))

    def test_an_abbreviated_option_is_refused(self):
        run = self.run_raw("--crash", "after_lock", "--exit-code", "77", "refresh", "--config", self.world.config)
        self.assertEqual((EXIT_USAGE, ""), (run.returncode, run.stdout))

    def test_a_crash_point_needs_an_exit_code_and_the_reverse(self):
        for words in (("--crash-at", "after_lock"), ("--exit-code", "77")):
            with self.subTest(words=words):
                run = self.run_raw(*words, "refresh", "--config", self.world.config)
                self.assertEqual((EXIT_USAGE, ""), (run.returncode, run.stdout))

    def test_an_exit_code_that_the_runner_itself_uses_is_refused(self):
        for code in ("0", "2", "3", "20", "70", "99", "256", "-1"):
            with self.subTest(code=code):
                run = self.run_raw("--crash-at", "after_lock", "--exit-code", code, "refresh", "--config", self.world.config)
                self.assertEqual((EXIT_USAGE, ""), (run.returncode, run.stdout))

    def test_an_unknown_pause_point_in_the_environment_is_a_usage_error(self):
        run = run_runner(self.world, command_arguments(self.world, "refresh"), extra_env={PAUSE_ENV: "after_lok"})
        self.assertEqual((EXIT_USAGE, ""), (run.returncode, run.stdout))
        self.assertFalse(os.path.exists(self.world.state))

    def test_a_missing_or_unknown_command_and_a_bad_hold_time_are_usage_errors(self):
        for words in ((), ("explode", "--config", self.world.config), ("refresh",), ("--hold-lock-seconds", "0", "refresh", "--config", self.world.config),
                      ("--hold-lock-seconds", "-3", "refresh", "--config", self.world.config), ("mark-done", "--config", self.world.config, "a.md")):
            with self.subTest(words=words):
                run = self.run_raw(*words)
                self.assertEqual((EXIT_USAGE, ""), (run.returncode, run.stdout))


class CrashHookTest(RunnerWorld):
    def test_the_hook_ends_the_process_with_the_chosen_code_and_prints_nothing(self):
        run = self.run_command("refresh", crash_at="after_lock")
        self.assertEqual((CRASH_EXIT_CODE, "", ""), (run.returncode, run.stdout, run.stderr))

    def test_a_point_the_command_never_reaches_lets_it_finish(self):
        run = self.run_command("show", crash_at="after_lock")
        self.assertEqual(EXIT_OK, run.returncode)
        self.assertTrue(run.payload["ok"])


class IsolationTest(unittest.TestCase):
    def test_nothing_under_processing_knows_the_test_runner_or_its_support(self):
        for directory, _subdirectories, files in os.walk(os.path.join(support.REPO_ROOT, "processing")):
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(directory, name), encoding="utf-8") as handle:
                        text = handle.read()
                    for word in ("state_runner", "crash_support", "kill_soak", PAUSE_ENV):
                        with self.subTest(file=name, word=word):
                            self.assertNotIn(word, text)

    def test_the_six_points_of_the_oracle_are_the_ones_of_the_store(self):
        from sb_processing.adapters.state_store import CRASH_POINTS

        self.assertEqual(CRASH_POINTS, support.POINTS)

    def test_the_runner_leaves_no_bytecode_behind(self):
        for tree in ("processing", os.path.join("tests", "sbprocessing")):
            for directory, subdirectories, _files in os.walk(os.path.join(support.REPO_ROOT, tree)):
                self.assertNotIn("__pycache__", subdirectories, directory)


if __name__ == "__main__":
    unittest.main()
