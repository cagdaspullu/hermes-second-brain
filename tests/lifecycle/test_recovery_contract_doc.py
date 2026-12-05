"""B8: the P2.3 part of docs/lifecycle/INSTALLER_CONTRACT.md names every new exit code, JSON key, crash point, recovery row and
operation, and its crash matrix agrees with what the code does."""

import json
import re
import unittest

from sb_installer.cli import build_parser
from sb_installer.domain import plan as plan_module
from sb_installer.domain.backup_record import BackupItem, BackupRecord, record_to_bytes
from sb_installer.domain.journal import STEPS_BY_OPERATION, new_journal, journal_to_bytes
from sb_installer.domain.recovery import RECOVERY_TABLE
from sb_installer.domain.report import RESULTS

from lifecycle.crash_matrix import POINTS, run_cell
from lifecycle.test_installer_contract_doc import HEADINGS, read, section, table_rows

P23 = HEADINGS[12 - 1]
NEW_OPS = ("RESTORE_SKILL", "REMOVE_SKILL", "REMOVE_DIR", "REMOVE_BIN", "RESTORE_BIN", "REMOVE_CURRENT", "REMOVE_VERSION", "REMOVE_MANIFEST",
           "REMOVE_BACKUPS", "REMOVE_TMP", "REMOVE_LOCK", "REMOVE_ROOT", "REMOVE_TEMP", "REMOVE_JOURNAL")
TXN = "20261125T120000Z-00000001"
V1, V2 = "0.1.0-" + "a" * 12, "0.1.1-" + "b" * 12


def p23():
    return section(read(), P23)


def subsection(title):
    text = p23()
    start = text.index(f"### {title}")
    following = re.search(r"^### ", text[start + 4:], re.MULTILINE)
    return text[start:start + 4 + following.start()] if following else text[start:]


class NewCodesTest(unittest.TestCase):
    def test_the_three_new_error_codes_are_documented_with_their_exit_codes(self):
        rows = {row[0].strip("`"): row for row in table_rows(section(read(), HEADINGS[3]))}

        for code, exit_code in (("no_rollback_target", "3"), ("backup_invalid", "3"), ("journal_invalid", "5")):
            with self.subTest(code=code):
                self.assertEqual(rows[code][1], exit_code)

    def test_the_new_commands_and_results_are_documented(self):
        commands = section(read(), HEADINGS[1])
        output = section(read(), HEADINGS[2])

        for command in ("rollback", "uninstall", "recover"):
            self.assertIn(f"`{command}", commands)
        for result in ("rolled_back", "uninstalled", "recovered"):
            self.assertIn(f"`{result}`", output)
            self.assertIn(result, RESULTS)

    def test_every_new_plan_op_is_in_the_vocabulary_table(self):
        text = section(read(), HEADINGS[4])

        for name in NEW_OPS:
            with self.subTest(op=name):
                self.assertIn(f"`{getattr(plan_module, name)}`", text)

    def test_recover_has_no_dry_run_flag_and_the_new_commands_take_no_bin_dir(self):
        subparsers = next(a for a in build_parser()._actions if a.dest == "command").choices
        flags = {name: {s for a in sub._actions for s in a.option_strings} for name, sub in subparsers.items()}

        self.assertNotIn("--dry-run", flags["recover"])
        for name in ("rollback", "uninstall", "recover"):
            self.assertNotIn("--bin-dir", flags[name])
        self.assertIn("`recover` has no `--dry-run`", " ".join(section(read(), HEADINGS[1]).split()))


class SchemasTest(unittest.TestCase):
    def test_every_journal_key_and_step_is_documented(self):
        document = json.loads(journal_to_bytes(new_journal("/r", TXN, "upgrade", V1, V2, None, None, None, False, False, ())))
        text = subsection("12.2")

        for key in list(document) + ["name", "done"]:
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", text)
        for names in STEPS_BY_OPERATION.values():
            for name in names:
                self.assertIn(f"`{name}`", text)
        for operation in STEPS_BY_OPERATION:
            self.assertIn(f"`{operation}`", text)

    def test_every_backup_key_and_item_is_documented(self):
        record = BackupRecord(TXN, "upgrade", V1, V2, True, False, False, (BackupItem("manifest.json", "file", sha256="a" * 64, mode="0600", size=1),
                                                                             BackupItem("current", "symlink", target="versions/x")))
        document = json.loads(record_to_bytes(record))
        text = subsection("12.3")

        for key in list(document) + list(document["items"][0]) + ["target"]:
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", text)
        for item in ("manifest.json", "current", "SKILL.md"):
            self.assertIn(f"`{item}`", text)

    def test_limits_and_retention_are_stated(self):
        text = " ".join((subsection("12.2") + subsection("12.3")).split())

        for needle in ("1 MiB", "5 MiB", "0600", "0700", "exactly one directory", "`no_rollback_target`", "`backup_invalid`", "`journal_invalid`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_json_examples_parse_and_carry_the_documented_keys(self):
        blocks = re.findall(r"```json\n(.*?)\n```", subsection("12.10"), re.DOTALL)

        self.assertEqual(len(blocks), 3)
        for block in blocks:
            document = json.loads(block)
            self.assertEqual(set(document), {"schema_version", "command", "result", "dry_run", "actions", "preserved", "warnings", "error", "entry_path"})
            self.assertIn(document["result"], RESULTS)
        self.assertEqual([json.loads(b)["command"] for b in blocks], ["rollback", "uninstall", "recover"])


class RecoveryTableTest(unittest.TestCase):
    def test_every_row_of_the_table_is_in_the_document_in_order(self):
        rows = [row for row in table_rows(subsection("12.4")) if row[0].isdigit()]

        self.assertEqual(len(rows), len(RECOVERY_TABLE))
        for documented, row in zip(rows, RECOVERY_TABLE):
            with self.subTest(row=row.number):
                self.assertEqual((documented[0], documented[1], documented[2], documented[3].strip("`")),
                                 (str(row.number), row.operation, row.found, row.action))
                self.assertEqual(documented[4], row.resulting_state)

    def test_the_sweep_rules_and_the_settle_order_are_stated(self):
        text = " ".join(subsection("12.4").split())

        for needle in ("take the lock", "before anything is removed", "`status` and every `--dry-run` never repair", "installer-made names only",
                       "never deleted", "zero writes", "`lock_busy`", "journal_invalid"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text.replace("only after that anything is removed", "before anything is removed"))


class CrashMatrixDocTest(unittest.TestCase):
    def documented_rows(self):
        return [row for row in table_rows(subsection("12.5")) if row[0] in POINTS]

    def test_every_operation_and_point_is_in_the_table_exactly_once(self):
        documented = [(row[0], row[1].strip("`")) for row in self.documented_rows()]

        self.assertEqual(documented, [(operation, point) for operation, points in POINTS.items() for point in points])

    def test_the_documented_matrix_is_what_the_code_does(self):
        for row in self.documented_rows():
            operation, point = row[0], row[1].strip("`")
            with self.subTest(operation=operation, point=point):
                cell, _ = run_cell(self, operation, point)
                self.assertEqual(row[2], f"exit {cell.crash_status}")
                self.assertEqual(row[3], f"{cell.recover_result} (exit {cell.recover_exit})")
                self.assertEqual(row[4], cell.state)
                self.assertEqual(row[5], f"{cell.rerun_result} (exit {cell.rerun_exit})")

    def test_the_invariants_and_the_claims_are_stated(self):
        text = " ".join(subsection("12.5").split() + subsection("12.11").split())

        for needle in ("whole previous state", "whole new state", "bytes, mode and mtime", "second `recover` changes nothing", "os._exit(137)",
                       "no power-loss claim", "NOT RUN", "CPython 3.11.18 sandbox"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_rollback_and_uninstall_semantics_are_stated(self):
        rollback = " ".join(subsection("12.6").split())
        uninstall = " ".join(subsection("12.7").split())

        for needle in ("`previous_id` `null`", "never copied verbatim", "`no_rollback_target`", "`--dry-run` runs the same preflight"):
            self.assertIn(needle, rollback)
        for needle in ("`deleting: true`", "roll-forward after its first deletion", "preserved", "No flag purges user data", "zero writes"):
            self.assertIn(needle, uninstall)

    def test_the_lock_semantics_are_stated(self):
        text = " ".join(subsection("12.9").split())

        for needle in ("flock(LOCK_EX|LOCK_NB)", "diagnostic only", "`lock_busy`", "never waits", "NFS is unknown"):
            self.assertIn(needle, text)


class SafetyOfTheDocTest(unittest.TestCase):
    def test_no_hermes_home_path_secret_or_env_value_is_named(self):
        text = read()

        for forbidden in ("~/.hermes", ".hermes/", "HERMES_HOME", "/home/hermes", "BEGIN PRIVATE", "password"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
