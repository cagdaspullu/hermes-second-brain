"""Pure rules of install-skill (WV2-3): constants, DIR text rules, overlap predicate, decisions, error codes."""

import hashlib
import re
import unittest

from hermes_second_brain.domain import skill_install as rules
from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError, exit_code_for

DIR_REFUSALS = (
    ("empty", ""),
    ("nul", "/home/u/sk\x00ills"),
    ("lone surrogate (not UTF-8)", "/home/u/sk\udc80ills"),
    ("relative", "skills"),
    ("relative with dir", "home/u/skills"),
    ("dot relative", "./skills"),
    ("tilde", "~"),
    ("tilde path", "~/skills"),
    ("tilde not expanded inside an absolute path", "~root/skills"),
    ("dot segment", "/home/u/./skills"),
    ("dot-dot segment", "/home/u/../skills"),
    ("trailing dot-dot", "/home/u/skills/.."),
    ("trailing dot", "/home/u/skills/."),
    ("doubled slash", "/home//u/skills"),
    ("leading doubled slash", "//home/u/skills"),
    ("trailing slash", "/home/u/skills/"),
)
DIR_ACCEPTED = ("/home/u/skills", "/skills", "/a/b/c/d", "/home/u/.hermes/skills", "/home/ü/skills", "/a/..b/.c/d.")


def error_of(call, *args):
    try:
        call(*args)
    except SecondBrainError as error:
        return error
    raise AssertionError("no SecondBrainError was raised")


class ConstantsTest(unittest.TestCase):
    def test_names_and_values(self):
        self.assertEqual(rules.SKILL_SUBDIR, "second-brain")
        self.assertEqual(rules.SKILL_FILE, "SKILL.md")
        self.assertEqual(rules.SKILL_MAX_BYTES, 1024 * 1024)
        self.assertEqual(rules.WARNING_CODE, "skill_installed_not_proof_of_host_loading")
        self.assertEqual(rules.WARNING_MESSAGE, "the skill file is installed; that does not prove a host loaded it")

    def test_sha256_constant_is_64_lowercase_hex(self):
        self.assertRegex(rules.SKILL_SHA256, r"^[0-9a-f]{64}$")

    def test_the_four_actions(self):
        self.assertEqual(
            (rules.ACTION_INSTALLED, rules.ACTION_UNCHANGED, rules.ACTION_WOULD_INSTALL, rules.ACTION_WOULD_LEAVE_UNCHANGED),
            ("installed", "unchanged", "would_install", "would_leave_unchanged"),
        )

    def test_action_for_maps_decision_and_dry_run(self):
        self.assertEqual(rules.action_for(rules.DECISION_INSTALL, False), "installed")
        self.assertEqual(rules.action_for(rules.DECISION_INSTALL, True), "would_install")
        self.assertEqual(rules.action_for(rules.DECISION_UNCHANGED, False), "unchanged")
        self.assertEqual(rules.action_for(rules.DECISION_UNCHANGED, True), "would_leave_unchanged")

    def test_the_four_protected_labels_are_distinct_static_text(self):
        labels = (rules.LABEL_INSTALL_ROOT, rules.LABEL_CONFIG_DIR, rules.LABEL_STATE_DIR, rules.LABEL_PYTHON_ENVIRONMENT)

        self.assertEqual(len(set(labels)), 4)


class PathsTest(unittest.TestCase):
    def test_subdir_and_file_paths(self):
        self.assertEqual(rules.skill_subdir_path("/home/u/skills"), "/home/u/skills/second-brain")
        self.assertEqual(rules.skill_file_path("/home/u/skills"), "/home/u/skills/second-brain/SKILL.md")

    def test_temp_name_pattern_and_path(self):
        name = rules.temp_file_name(4242, "0badc0de")

        self.assertEqual(name, ".SKILL.md.tmp.4242.0badc0de")
        self.assertRegex(name, r"^\.SKILL\.md\.tmp\.[0-9]+\.[0-9a-f]{8}$")
        self.assertEqual(rules.temp_file_path("/d", 7, "00ff00ff"), "/d/second-brain/.SKILL.md.tmp.7.00ff00ff")

    def test_temp_name_refuses_a_malformed_identity(self):
        for pid, token in ((-1, "0badc0de"), (True, "0badc0de"), ("1", "0badc0de"), (1, "0BADC0DE"), (1, "0badc0d"), (1, "0badc0de0"), (1, "../../x"), (1, "")):
            with self.subTest(pid=pid, token=token):
                with self.assertRaises(ValueError):
                    rules.temp_file_name(pid, token)


class DirTextRulesTest(unittest.TestCase):
    def test_every_refusal_raises_skill_dir_invalid_with_a_message(self):
        for label, text in DIR_REFUSALS:
            with self.subTest(rule=label):
                error = error_of(rules.validate_skill_dir_text, text)
                self.assertIs(error.code, ErrorCode.SKILL_DIR_INVALID)
                self.assertTrue(error.message)

    def test_a_tilde_gets_its_own_message_because_it_is_never_expanded(self):
        for text in ("~", "~/skills", "~root/skills"):
            with self.subTest(text=text):
                self.assertIn("never expanded", error_of(rules.validate_skill_dir_text, text).message)

    def test_accepted_texts_are_returned_unchanged(self):
        for text in DIR_ACCEPTED:
            with self.subTest(text=text):
                self.assertEqual(rules.validate_skill_dir_text(text), text)

    def test_the_root_passes_text_rules_and_is_refused_by_its_own_rule(self):
        self.assertEqual(rules.validate_skill_dir_text("/"), "/")
        self.assertIs(error_of(rules.require_not_filesystem_root, "/").code, ErrorCode.SKILL_DIR_INVALID)
        rules.require_not_filesystem_root("/home/u")

    def test_a_non_string_is_refused(self):
        for value in (None, 3, b"/x"):
            with self.subTest(value=value):
                self.assertIs(error_of(rules.validate_skill_dir_text, value).code, ErrorCode.SKILL_DIR_INVALID)

    def test_messages_never_echo_the_given_text(self):
        for label, text in DIR_REFUSALS:
            if text and "\x00" not in text and "\udc80" not in text:
                with self.subTest(rule=label):
                    self.assertNotIn(text, error_of(rules.validate_skill_dir_text, text).message)

    def test_directory_kind_rule(self):
        rules.require_existing_plain_directory(rules.KIND_DIR)
        for kind in (rules.KIND_ABSENT, rules.KIND_SYMLINK, rules.KIND_FILE, rules.KIND_OTHER):
            with self.subTest(kind=kind):
                self.assertIs(error_of(rules.require_existing_plain_directory, kind).code, ErrorCode.SKILL_DIR_INVALID)


class OverlapTest(unittest.TestCase):
    PROTECTED = (("install root", "/data/second-brain"), ("config dir", "/cfg/second-brain"), ("python environment", "/"))

    def test_within_is_equal_or_below_by_whole_segments(self):
        self.assertTrue(rules.within("/a/b", "/a/b"))
        self.assertTrue(rules.within("/a/b/c", "/a/b"))
        self.assertTrue(rules.within("/a/b/c", "/a/b/"))
        self.assertTrue(rules.within("/anything", "/"))
        self.assertFalse(rules.within("/a/bc", "/a/b"))
        self.assertFalse(rules.within("/a", "/a/b"))
        self.assertFalse(rules.within("/x/a/b", "/a/b"))

    def test_overlap_names_the_first_protected_label_that_contains_any_inspected_path(self):
        protected = self.PROTECTED[:2]
        cases = (
            (("/data/second-brain", "/data/second-brain/second-brain"), "install root"),
            (("/data", "/data/second-brain"), "install root"),
            (("/cfg/second-brain/skills", "/cfg/second-brain/skills/second-brain"), "config dir"),
            (("/cfg", "/cfg/second-brain"), "config dir"),
            (("/elsewhere", "/elsewhere/second-brain"), None),
            (("/data", "/data/other"), None),
            (("/data2/second-brain", "/data2/second-brain/second-brain"), None),
        )
        for inspected, expected in cases:
            with self.subTest(inspected=inspected):
                self.assertEqual(rules.protected_overlap(inspected, protected), expected)

    def test_a_protected_path_below_dir_is_not_an_overlap(self):
        self.assertIsNone(rules.protected_overlap(("/data", "/data/second-brain-x"), (("install root", "/data/sub/second-brain"),)))

    def test_require_no_overlap_raises_skill_dir_invalid_naming_the_label_only(self):
        error = error_of(rules.require_no_overlap, ("/data", "/data/second-brain"), self.PROTECTED[:1])

        self.assertIs(error.code, ErrorCode.SKILL_DIR_INVALID)
        self.assertIn("install root", error.message)
        self.assertNotIn("/data", error.message)
        rules.require_no_overlap(("/x", "/x/second-brain"), self.PROTECTED[:2])

    def test_an_empty_protected_list_never_overlaps(self):
        self.assertIsNone(rules.protected_overlap(("/", "/second-brain"), ()))


class DecisionTest(unittest.TestCase):
    GOOD = rules.SKILL_SHA256
    OTHER = hashlib.sha256(b"x").hexdigest()

    def test_subdir_absent_installs_and_target_is_not_consulted(self):
        self.assertEqual(rules.decide_install(rules.KIND_ABSENT, rules.TARGET_ABSENT, None), rules.DECISION_INSTALL)

    def test_subdir_that_is_not_a_plain_directory_is_skill_dir_invalid(self):
        for kind in (rules.KIND_FILE, rules.KIND_SYMLINK, rules.KIND_OTHER):
            with self.subTest(kind=kind):
                error = error_of(rules.decide_install, kind, rules.TARGET_ABSENT, None)
                self.assertIs(error.code, ErrorCode.SKILL_DIR_INVALID)

    def test_target_absent_installs(self):
        self.assertEqual(rules.decide_install(rules.KIND_DIR, rules.TARGET_ABSENT, None), rules.DECISION_INSTALL)

    def test_target_regular_with_the_constant_hash_is_unchanged(self):
        self.assertEqual(rules.decide_install(rules.KIND_DIR, rules.TARGET_REGULAR, self.GOOD), rules.DECISION_UNCHANGED)

    def test_target_regular_with_other_hash_is_foreign(self):
        error = error_of(rules.decide_install, rules.KIND_DIR, rules.TARGET_REGULAR, self.OTHER)

        self.assertIs(error.code, ErrorCode.SKILL_TARGET_FOREIGN)

    def test_target_other_is_foreign(self):
        self.assertIs(error_of(rules.decide_install, rules.KIND_DIR, rules.TARGET_OTHER, None).code, ErrorCode.SKILL_TARGET_FOREIGN)

    def test_regular_target_without_a_hash_is_foreign(self):
        self.assertIs(error_of(rules.decide_install, rules.KIND_DIR, rules.TARGET_REGULAR, None).code, ErrorCode.SKILL_TARGET_FOREIGN)

    def test_after_a_race_equal_bytes_are_unchanged_everything_else_is_foreign(self):
        self.assertEqual(rules.decide_after_race(rules.TARGET_REGULAR, self.GOOD), rules.DECISION_UNCHANGED)
        for state, digest in ((rules.TARGET_REGULAR, self.OTHER), (rules.TARGET_OTHER, None)):
            with self.subTest(state=state):
                self.assertIs(error_of(rules.decide_after_race, state, digest).code, ErrorCode.SKILL_TARGET_FOREIGN)

    def test_after_a_race_a_vanished_target_is_an_io_error(self):
        self.assertIs(error_of(rules.decide_after_race, rules.TARGET_ABSENT, None).code, ErrorCode.IO_ERROR)

    def test_messages_hold_no_file_contents_or_environment(self):
        for call, args in (
            (rules.decide_install, (rules.KIND_DIR, rules.TARGET_REGULAR, self.OTHER)),
            (rules.decide_install, (rules.KIND_FILE, rules.TARGET_ABSENT, None)),
        ):
            with self.subTest(args=args):
                self.assertNotIn(self.OTHER, error_of(call, *args).message)


class IntegrityTest(unittest.TestCase):
    def test_sha256_hex(self):
        self.assertEqual(rules.sha256_hex(b"abc"), hashlib.sha256(b"abc").hexdigest())

    def test_verify_accepts_bytes_with_the_constant_hash_only(self):
        # The real text is checked in test_wv2_skill_data; here a tampered text and non-bytes are refused.
        for data in (b"", b"tampered", None, "text"):
            with self.subTest(data=data):
                self.assertIs(error_of(rules.verify_packaged_bytes, data).code, ErrorCode.SKILL_INTEGRITY)


class ErrorCodesTest(unittest.TestCase):
    def test_three_new_members_with_values_equal_to_names_and_exit_codes(self):
        expected = {"SKILL_DIR_INVALID": 11, "SKILL_TARGET_FOREIGN": 12, "SKILL_INTEGRITY": 13}
        for name, status in expected.items():
            with self.subTest(code=name):
                self.assertEqual(ErrorCode[name].value, name)
                self.assertEqual(exit_code_for(ErrorCode[name]), status)

    def test_exit_codes_stay_unique(self):
        statuses = [exit_code_for(code) for code in ErrorCode]

        self.assertEqual(len(statuses), len(set(statuses)))


class SourceShapeTest(unittest.TestCase):
    def test_the_hash_literal_is_a_single_line_in_the_source(self):
        import inspect
        source = inspect.getsource(rules)

        self.assertEqual(len(re.findall(r'^SKILL_SHA256 = "[0-9a-f]{64}"$', source, re.MULTILINE)), 1)


if __name__ == "__main__":
    unittest.main()
