"""Every assertion of the lifecycle checks can fail: one test per assertion, each breaking exactly one answer of a scripted installer.

The baseline tests prove that the scripted installer satisfies the real check bodies, so a failure in the other tests is
caused by the one broken answer and by nothing else. Same style as test_lifecycle_gate_scenarios.py.
"""

import json
import shutil
import unittest
from pathlib import Path
from unittest import mock

from lifecycle.lifecycle_gate_fakes import COMMANDS, NEW_VERSION, OLD_VERSION, FakeInstaller, option, reply
from lifecycle.lifecycle_gate_support import lg


def run(fake, check_id, body):
    """Run one check body exactly like the harness does, in the world of the fake, and return the recorded result."""
    real, own = lg._new_world, check_id.lower()
    with mock.patch.object(lg, "_new_world", lambda context, name: fake.world if name == own else real(context, name)):
        return lg.run_check(fake.context, check_id, body)


def after_default(fake, key, mutate):
    """Answer like the baseline, then let `mutate(argv, answer)` break one thing behind the answer."""
    handler = fake.installer if key.startswith("installer") else fake.installed

    def hook(argv):
        answer = handler(argv)
        mutate(argv, answer)
        return answer

    fake.hooks[key] = hook


def touch(path, text="changed by the installed CLI\n"):
    path.write_text(text, encoding="utf-8")


class Case(unittest.TestCase):
    def fake(self):
        return FakeInstaller(self)

    def assert_fails(self, outcome, *phrases):
        self.assertEqual(outcome.status, "fail", outcome.reason)
        for phrase in phrases:
            self.assertIn(phrase, outcome.reason)


class BaselineTest(Case):
    def test_the_scripted_installer_satisfies_every_scenario_body(self):
        for check_id, body in (("LG-FRESH", lg.fresh_body), ("LG-IDEMPOTENT", lg.idempotent_body), ("LG-DRYRUN", lg.dryrun_body),
                               ("LG-NOCLOBBER", lg.noclobber_body), ("LG-UPGRADE", lg.upgrade_body), ("LG-INTERRUPT", lg.interrupt_body),
                               ("LG-ROLLBACK", lg.rollback_body), ("LG-UNINSTALL", lg.uninstall_body)):
            with self.subTest(check=check_id):
                fake = self.fake()

                outcome = run(fake, check_id, body)

                self.assertEqual(outcome.status, "pass", outcome.reason)

    def test_the_scripted_installer_knows_every_installer_command(self):
        self.assertEqual(set(COMMANDS), {"install", "status", "rollback", "uninstall", "recover"})


class FreshInstallExpectationsTest(Case):
    def test_a_doctor_that_exits_nonzero_fails_the_check(self):
        fake = self.fake()
        fake.hooks["installed:doctor"] = lambda argv: (1, json.dumps({"ok": False}), "broken")

        self.assert_fails(run(fake, "LG-FRESH", lg.fresh_body), "`second-brain doctor --json` exit 1")

    def test_a_doctor_that_prints_no_json_fails_the_check(self):
        fake = self.fake()
        fake.hooks["installed:doctor"] = lambda argv: (0, "all fine, trust me", "")

        self.assert_fails(run(fake, "LG-FRESH", lg.fresh_body), "`second-brain doctor --json` exit 0")

    def test_a_hit_whose_citation_does_not_resolve_fails_and_names_the_verdict(self):
        extra = {"source_path": "english/nowhere.md", "line_start": 1, "line_end": 2, "source_sha256": "0" * 64, "excerpt": "x"}
        for name, change, verdict in (("stale hash", {"source_sha256": "0" * 64}, "stale_hash"),
                                      ("excerpt not in the cited lines", {"excerpt": "words that are in no note"}, "excerpt_mismatch")):
            with self.subTest(case=name):
                fake = self.fake()
                real = fake.hits
                fake.hits = lambda words, real=real, change=change: [{**hit, **change} for hit in real(words)]

                outcome = run(fake, "LG-FRESH", lg.fresh_body)

                self.assert_fails(outcome, "citation of english/gardening.md resolved to " + verdict)
        with self.subTest(case="a further hit that is not a note file"):
            fake = self.fake()
            real = fake.hits
            fake.hits = lambda words, real=real: real(words) + [extra]

            outcome = run(fake, "LG-FRESH", lg.fresh_body)

            self.assert_fails(outcome, "citation of english/nowhere.md resolved to missing_file")

    def test_a_search_with_no_cited_hit_for_any_query_fails_the_check(self):
        fake = self.fake()
        only_negative = [query for query in lg.load_golden_queries(lg_fixture()) if not query["expected_paths"]][:1]

        with mock.patch.object(lg, "load_golden_queries", lambda fixture: only_negative):
            outcome = run(fake, "LG-FRESH", lg.fresh_body)

        self.assert_fails(outcome, "no cited hit was returned by any golden query")

    def test_a_golden_query_that_finds_nothing_fails_the_check(self):
        fake = self.fake()
        fake.hits = lambda words: []

        self.assert_fails(run(fake, "LG-FRESH", lg.fresh_body), "query english-single-note found no hit")

    def test_a_query_that_must_find_nothing_but_finds_a_note_fails_the_check(self):
        fake = self.fake()
        real = fake.hits
        fake.hits = lambda words: real(("persimmon",)) if tuple(words) == ("zanzibarplan",) else real(words)

        self.assert_fails(run(fake, "LG-FRESH", lg.fresh_body), "should find nothing")


def lg_fixture():
    from lifecycle.test_lifecycle_gate_checks import FIXTURE

    return FIXTURE


class InstalledCliMustNotTouchUserDataTest(Case):
    def sentinel_paths(self, world):
        return {"state sentinel": world.state_dir / "USER_SENTINEL_STATE.txt", "config sentinel": world.config_dir / "USER_SENTINEL_CONFIG.txt",
                "config.toml": world.config_dir / "config.toml", "look-alike .env": world.lookalike / ".env",
                "look-alike other skill": world.skill_dir / "other-skill" / "SKILL.md"}

    def test_each_installed_command_that_changes_a_user_file_fails_the_session_and_names_the_command(self):
        for sub in ("index", "doctor", "search"):
            for name in self.sentinel_paths(FakeInstaller(self).world):
                with self.subTest(command=sub, file=name):
                    fake = self.fake()
                    target = self.sentinel_paths(fake.world)[name]
                    after_default(fake, f"installed:{sub}", lambda argv, answer, target=target: touch(target))

                    with self.assertRaises(lg.CheckFailure) as caught:
                        fake.session.installed(sub, "--json", *(["--", "persimmon"] if sub == "search" else []))

                    self.assertIn(f"user data changed after installed {sub}", str(caught.exception))
                    self.assertIn(target.relative_to(fake.world.top).as_posix(), str(caught.exception))

    def test_a_fresh_install_check_fails_when_the_installed_doctor_changes_the_config(self):
        fake = self.fake()
        after_default(fake, "installed:doctor", lambda argv, answer: touch(fake.world.config_dir / "config.toml"))

        self.assert_fails(run(fake, "LG-FRESH", lg.fresh_body), "user data changed after installed doctor")

    def test_a_deleted_user_file_is_a_change_too(self):
        fake = self.fake()
        after_default(fake, "installed:index", lambda argv, answer: (fake.world.state_dir / "USER_SENTINEL_STATE.txt").unlink())

        with self.assertRaises(lg.CheckFailure) as caught:
            fake.session.installed("index", "--json")

        self.assertIn("user data changed after installed index", str(caught.exception))


class DryRunExpectationsTest(Case):
    def test_a_dry_run_install_that_creates_the_install_root_fails_the_check(self):
        fake = self.fake()

        def create_root(argv):
            if "--dry-run" in argv and not fake.has_manifest():
                fake.world.prefix.mkdir(parents=True)
                return reply(0, "dry_run", dry_run=True)

        fake.hooks["installer:install"] = create_root

        self.assert_fails(run(fake, "LG-DRYRUN", lg.dryrun_body), "dry-run install changed the tree", "added install-root")


class UpgradeExpectationsTest(Case):
    def test_an_upgrade_that_drops_the_previous_version_directory_fails_the_check(self):
        fake = self.fake()

        def drop_previous(argv, answer):
            if json.loads(answer[1])["result"] == "upgraded":
                shutil.rmtree(fake.world.prefix / "versions" / fake.manifest()["previous_id"])

        after_default(fake, "installer:install", drop_previous)

        self.assert_fails(run(fake, "LG-UPGRADE", lg.upgrade_body), "the previous version directory was not retained")

    def test_an_upgrade_that_records_the_wrong_previous_id_fails_the_check(self):
        fake = self.fake()

        def wrong_previous(argv, answer):
            if json.loads(answer[1])["result"] == "upgraded":
                fake.write_manifest(fake.manifest()["version_id"], "something-else")

        after_default(fake, "installer:install", wrong_previous)

        self.assert_fails(run(fake, "LG-UPGRADE", lg.upgrade_body), "manifest after the upgrade")


class RollbackExpectationsTest(Case):
    def test_a_rollback_that_leaves_the_rolled_back_from_version_on_disk_fails_the_check(self):
        fake = self.fake()

        def leave_the_directory(argv):
            rolled_back_from = fake.manifest()["version_id"]
            answer = fake.installer(argv)
            if json.loads(answer[1])["result"] == "rolled_back":
                (fake.world.prefix / "versions" / rolled_back_from).mkdir()
            return answer

        fake.hooks["installer:rollback"] = leave_the_directory

        self.assert_fails(run(fake, "LG-ROLLBACK", lg.rollback_body), "the version rolled back from was not pruned")

    def test_a_rollback_that_keeps_the_new_manifest_fails_the_check(self):
        fake = self.fake()
        after_default(fake, "installer:rollback", lambda argv, answer: fake.write_manifest(fake.manifest()["version_id"], "x-1"))

        self.assert_fails(run(fake, "LG-ROLLBACK", lg.rollback_body), "manifest after the rollback")


class InterruptExpectationsTest(Case):
    def prepared(self, fake):
        session = fake.session
        forged = fake.context.cache["forged"][0]
        lg._install_own_wheel(session)
        stash = lg.Stash(fake.world, fake.context.work_dir / "stash")
        return session, forged, stash, fake.world.view()

    def test_the_next_install_after_a_kill_at_a_debris_point_must_report_an_upgrade(self):
        for answer in ("installed", "unchanged"):
            with self.subTest(next_install=answer):
                fake = self.fake()
                session, forged, stash, _ = self.prepared(fake)
                fake.hooks["installer:install"] = lambda argv, answer=answer: None if "--crash-at" in argv else reply(0, answer)

                with self.assertRaises(lg.CheckFailure) as caught:
                    lg._debris_point(session, forged, stash, "after_lock")

                self.assertIn(f"the next install after a kill at after_lock: result '{answer}', expected 'upgraded'", str(caught.exception))

    def test_a_second_recover_that_changes_the_tree_fails_the_check(self):
        fake = self.fake()
        session, forged, stash, previous_view = self.prepared(fake)
        calls = {"recover": 0}

        def noisy(argv):
            calls["recover"] += 1
            if calls["recover"] == 2:
                (fake.world.prefix / "stray-file").write_text("left by the second recover", encoding="utf-8")
                return reply(0, "unchanged")

        fake.hooks["installer:recover"] = noisy

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._hard_kill(session, forged, stash, previous_view, {}, "after_journal", {"previous": OLD_VERSION, "new": NEW_VERSION})

        self.assertEqual(calls["recover"], 2)
        self.assertIn("killed at after_journal: a second recover changed the tree", str(caught.exception))

    def hard_kill(self, fake, **setup):
        session, forged, stash, previous_view = self.prepared(fake)
        with self.assertRaises(lg.CheckFailure) as caught:
            lg._hard_kill(session, forged, stash, previous_view, {}, "after_journal", {"previous": OLD_VERSION, "new": NEW_VERSION})
        return str(caught.exception)

    def test_a_status_that_is_not_clean_after_recover_fails_the_check(self):
        fake = self.fake()
        status_drift(fake, "recover:recovered")

        self.assertIn("after recover (after_journal): status: exit 6, expected 0", self.hard_kill(fake))

    def test_an_installed_cli_of_another_version_after_recover_fails_the_check(self):
        fake = self.fake()
        say_version(fake, "second-brain 9.9.9\n", "recover:recovered")

        self.assertIn("after recover (after_journal): installed `second-brain --version` printed 'second-brain 9.9.9'", self.hard_kill(fake))

    def test_debris_that_the_settled_state_comparison_cannot_see_is_still_caught_after_recover(self):
        fake = self.fake()
        lg._install_own_wheel(fake.session)
        (fake.world.prefix / "tmp" / "20261126T000000Z-bbbbbbbb").mkdir(parents=True)
        stash = lg.Stash(fake.world, fake.context.work_dir / "stash")
        previous_view = fake.world.view()

        with self.assertRaises(lg.CheckFailure) as caught:
            lg._hard_kill(fake.session, fake.context.cache["forged"][0], stash, previous_view, {}, "after_journal", {"previous": OLD_VERSION, "new": NEW_VERSION})

        self.assertIn("killed at after_journal: staging debris is left under tmp/", str(caught.exception))

    def debris_point(self, fake):
        session, forged, stash, _ = self.prepared(fake)
        with self.assertRaises(lg.CheckFailure) as caught:
            lg._debris_point(session, forged, stash, "after_lock")
        return str(caught.exception)

    def test_a_debris_point_run_that_is_not_killed_fails_the_check(self):
        fake = self.fake()
        fake.hooks["installer:install"] = lambda argv: reply(0, "upgraded") if "--crash-at" in argv else None

        self.assertIn("killed at after_lock: exit 0, expected 137", self.debris_point(fake))

    def test_a_status_that_is_not_clean_after_the_next_install_fails_the_check(self):
        fake = self.fake()
        status_drift(fake, "install:upgraded")

        self.assertIn("after the next install (after_lock): status: exit 6, expected 0", self.debris_point(fake))

    def test_debris_left_by_the_next_install_fails_the_check(self):
        fake = self.fake()
        after(fake, "installer:install", result_is("upgraded"), lambda document: (fake.world.prefix / "tmp" / "20261126T000001Z-cccccccc").mkdir(parents=True))

        self.assertIn("killed at after_lock: staging debris is left under tmp/", self.debris_point(fake))

    def test_an_index_that_fails_before_the_kills_fails_the_check(self):
        fake = self.fake()
        index_fails(fake)

        self.assert_fails(run(fake, "LG-INTERRUPT", lg.interrupt_body), "index before the kills: exit 1, expected 0")

    def test_a_second_recover_that_changes_the_tree_fails_the_whole_interrupt_check(self):
        fake = self.fake()
        calls = {"recover": 0}

        def noisy(argv):
            calls["recover"] += 1
            if calls["recover"] % 2 == 0:
                (fake.world.prefix / "stray-file").write_text("x", encoding="utf-8")
                return reply(0, "unchanged")

        fake.hooks["installer:recover"] = noisy

        self.assert_fails(run(fake, "LG-INTERRUPT", lg.interrupt_body), "a second recover changed the tree")


if __name__ == "__main__":
    unittest.main()


# --- one test per remaining assertion of the check bodies --------------------------------------------------------


def after(fake, key, when, change, exit_code=None):
    """Let the baseline do its work and answer; then, when `when(argv, document)`, apply `change(document)` (which may also touch
    files) and report the changed document, with another exit code when `exit_code` is given."""
    handler = fake.installer if key.startswith("installer") else fake.installed

    def hook(argv):
        answer = handler(argv)
        try:
            document = json.loads(answer[1])
        except ValueError:  # a kill prints nothing
            return answer
        if not when(argv, document):
            return answer
        change(document)
        return (answer[0] if exit_code is None else exit_code), json.dumps(document), answer[2]

    fake.hooks[key] = hook


def result_is(result):
    return lambda argv, document: document["result"] == result


def becomes(result):
    return lambda document: document.update(result=result)


def modified_world(argv):
    """uninstall_body runs its second half in a world of its own: there the user's idea.md lies in the install root."""
    return (Path(option(argv, "--prefix")) / "idea.md").exists()


def clean_world(argv):
    return not modified_world(argv)


def skill_file(fake):
    return fake.layout.skill_dir / "second-brain" / "SKILL.md"


def edit_skill(fake):
    return lambda document: skill_file(fake).write_bytes(b"not the bundle skill\n")


def recreate_bin(fake):
    return lambda document: fake.layout.bin_file.write_text("left behind", encoding="utf-8")


def delete_index(fake):
    return lambda document: shutil.rmtree(fake.layout.state_dir / "index")


def say_version(fake, text, flag):
    fake.hooks["installed:--version"] = lambda argv: (0, text, "") if fake.flags.get(flag) else None


def status_drift(fake, flag=None):
    fake.hooks["installer:status"] = lambda argv: reply(6, "failed", error_code="drift_present") if flag is None or fake.flags.get(flag) else None


def search_finds_nothing(fake, flag):
    fake.hooks["installed:search"] = lambda argv: (0, json.dumps({"results": []}), "") if fake.flags.get(flag) else None


def index_fails(fake, when=lambda: True):
    fake.hooks["installed:index"] = lambda argv: (1, json.dumps({"ok": False, "notes": 0}), "boom") if when() else None


def hits_with(fake, edit):
    real = fake.hits
    fake.hits = lambda words: [edit(hit) for hit in real(words)]


# (id, check, body, break one answer, what the failure must say)
def _case(name, check, body, setup, *phrases):
    return name, check, body, setup, phrases


FRESH, UPGRADE, ROLLBACK = ("LG-FRESH", lg.fresh_body), ("LG-UPGRADE", lg.upgrade_body), ("LG-ROLLBACK", lg.rollback_body)
DRYRUN, NOCLOBBER, UNINSTALL = ("LG-DRYRUN", lg.dryrun_body), ("LG-NOCLOBBER", lg.noclobber_body), ("LG-UNINSTALL", lg.uninstall_body)

CASES = (
    _case("search exits 1", *FRESH, lambda f: f.hooks.__setitem__("installed:search", lambda argv: (1, "", "boom")), "search english-single-note: exit 1"),
    _case("top hit is not the expected lines", *FRESH, lambda f: hits_with(f, lambda hit: {**hit, "line_end": hit["line_end"] + 1}), "is not the expected one"),
    _case("index exits 1", *FRESH, lambda f: index_fails(f), "installed `second-brain index` exit 1"),
    _case("index says not ok", *FRESH, lambda f: f.hooks.__setitem__("installed:index", lambda argv: (0, json.dumps({"ok": False, "notes": 5}), "")), "installed `second-brain index` exit 0"),
    _case("index found no note", *FRESH, lambda f: f.hooks.__setitem__("installed:index", lambda argv: (0, json.dumps({"ok": True, "notes": 0}), "")), "installed `second-brain index` exit 0"),
    _case("install carries no host-loading warning", *FRESH, lambda f: after(f, "installer:install", result_is("installed"), lambda d: d.update(warnings=[])),
          "skill_installed_not_proof_of_host_loading"),
    _case("install reports another entry path", *FRESH, lambda f: after(f, "installer:install", result_is("installed"), lambda d: d.update(entry_path="/x/second-brain")),
          "unexpected entry path"),
    _case("installed CLI prints another version", *FRESH, lambda f: f.hooks.__setitem__("installed:--version", lambda argv: (0, "second-brain 9.9.9\n", "")),
          "fresh install: installed `second-brain --version` printed 'second-brain 9.9.9'"),
    _case("installed CLI --version exits 1", *FRESH, lambda f: f.hooks.__setitem__("installed:--version", lambda argv: (1, "second-brain 0.1.0\n", "")), "(exit 1)"),
    _case("installed SKILL.md differs after the fresh install", *FRESH, lambda f: after(f, "installer:install", result_is("installed"), edit_skill(f)),
          "fresh install: the installed SKILL.md differs"),
    _case("a status that is not clean after the dry runs", *DRYRUN, lambda f: status_drift(f), "after the dry runs: status: exit 6, expected 0"),
    _case("the upgrade is reported as unchanged (noclobber)", *NOCLOBBER, lambda f: after(f, "installer:install", result_is("upgraded"), becomes("unchanged")),
          "upgrade: result 'unchanged', expected 'upgraded'"),
    _case("the rollback is reported as unchanged (noclobber)", *NOCLOBBER, lambda f: after(f, "installer:rollback", result_is("rolled_back"), becomes("unchanged")),
          "rollback: result 'unchanged', expected 'rolled_back'"),
    _case("the uninstall is reported as unchanged (noclobber)", *NOCLOBBER, lambda f: after(f, "installer:uninstall", result_is("uninstalled"), becomes("unchanged")),
          "uninstall: result 'unchanged', expected 'uninstalled'"),
    _case("index fails before the upgrade", *UPGRADE, lambda f: index_fails(f), "index before the upgrade: exit 1, expected 0"),
    _case("the upgrade is reported as unchanged", *UPGRADE, lambda f: after(f, "installer:install", result_is("upgraded"), becomes("unchanged")), "upgrade: result 'unchanged'"),
    _case("installed CLI still prints the old version after the upgrade", *UPGRADE, lambda f: say_version(f, "second-brain 0.1.0\n", "install:upgraded"),
          "after the upgrade: installed `second-brain --version` printed 'second-brain 0.1.0'"),
    _case("status is not clean after the upgrade", *UPGRADE, lambda f: status_drift(f, "install:upgraded"), "after the upgrade: status: exit 6, expected 0"),
    _case("nothing is found after the upgrade", *UPGRADE, lambda f: search_finds_nothing(f, "install:upgraded"), "the indexed note is no longer found"),
    _case("the installed SKILL.md differs after the upgrade", *UPGRADE, lambda f: after(f, "installer:install", result_is("upgraded"), edit_skill(f)),
          "after the upgrade: the installed SKILL.md differs"),
    _case("a repeat of the upgrade is not unchanged", *UPGRADE, lambda f: after(f, "installer:install", result_is("unchanged"), becomes("upgraded")),
          "repeat of the upgrade: result 'upgraded', expected 'unchanged'"),
    _case("index fails before the upgrade in the rollback check", *ROLLBACK, lambda f: index_fails(f), "index before the upgrade: exit 1, expected 0"),
    _case("installed CLI prints the new version after the rollback", *ROLLBACK, lambda f: say_version(f, "second-brain 0.1.1\n", "rollback:rolled_back"),
          "after the rollback: installed `second-brain --version` printed 'second-brain 0.1.1'"),
    _case("status is not clean after the rollback", *ROLLBACK, lambda f: status_drift(f, "rollback:rolled_back"), "after the rollback: status: exit 6, expected 0"),
    _case("the installed SKILL.md differs after the rollback", *ROLLBACK, lambda f: after(f, "installer:rollback", result_is("rolled_back"), edit_skill(f)),
          "after the rollback: the installed SKILL.md differs"),
    _case("nothing is found after the rollback", *ROLLBACK, lambda f: search_finds_nothing(f, "rollback:rolled_back"), "the indexed note is no longer found"),
    _case("a second rollback is not refused", *ROLLBACK, lambda f: after(f, "installer:rollback", lambda a, d: d["result"] == "refused", becomes("rolled_back"), exit_code=0),
          "second rollback: exit 0, expected 3"),
    _case("index fails before the clean uninstall", *UNINSTALL, lambda f: index_fails(f), "index before the uninstall: exit 1, expected 0"),
    _case("index fails before the uninstall with user changes", *UNINSTALL, lambda f: index_fails(f, lambda: f.layout.top != f.world.top),
          "index before the uninstall: exit 1, expected 0"),
    _case("the clean uninstall is reported as unchanged", *UNINSTALL, lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "uninstalled" and clean_world(a), becomes("unchanged")),
          "uninstall: result 'unchanged', expected 'uninstalled'"),
    _case("the uninstall leaves the bin link behind", *UNINSTALL, lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "uninstalled" and clean_world(a), recreate_bin(f)),
          "uninstall left second-brain behind"),
    _case("the uninstall deletes the index in the state dir", *UNINSTALL, lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "uninstalled" and clean_world(a), delete_index(f)),
          "clean uninstall: the index in the state dir is gone"),
    _case("a second clean uninstall is not unchanged", *UNINSTALL, lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "unchanged" and clean_world(a), becomes("uninstalled")),
          "second uninstall: result 'uninstalled', expected 'unchanged'"),
    _case("the uninstall with user changes does not report them as preserved", *UNINSTALL,
          lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "uninstalled" and modified_world(a), lambda d: d.update(preserved=[])),
          "did not report the user's files as preserved"),
    _case("the uninstall changes the user-modified file", *UNINSTALL,
          lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "uninstalled" and modified_world(a),
                          lambda d: (Path(d["preserved"][0]["path"])).write_text("rewritten by the uninstall\n", encoding="utf-8")),
          "a user-modified file was changed by the uninstall"),
    _case("the uninstall with user changes leaves the bin link behind", *UNINSTALL,
          lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "uninstalled" and modified_world(a), recreate_bin(f)),
          "uninstall left second-brain behind"),
    _case("the uninstall with user changes deletes the index", *UNINSTALL,
          lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "uninstalled" and modified_world(a), delete_index(f)),
          "uninstall with user changes: the index in the state dir is gone"),
    _case("a second uninstall with user changes is not unchanged", *UNINSTALL,
          lambda f: after(f, "installer:uninstall", lambda a, d: d["result"] == "unchanged" and modified_world(a), becomes("uninstalled")),
          "second uninstall: result 'uninstalled', expected 'unchanged'"),
)


class EveryRemainingAssertionCanFailTest(Case):
    def test_each_broken_answer_fails_its_check_and_names_the_reason(self):
        for name, check_id, body, setup, phrases in CASES:
            with self.subTest(case=name):
                fake = self.fake()
                setup(fake)

                self.assert_fails(run(fake, check_id, body), *phrases)
