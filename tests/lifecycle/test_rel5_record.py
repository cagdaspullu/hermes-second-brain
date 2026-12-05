"""REL-5: the REL-4 Linux receipts on the wheel v3 / README bundle, the six new hashes, and the old wheel as history.

Every fact below is typed here independently from the REL-4 comment series (card t_77166802, comments 668-678, joined text
sha256 f8dae197...9395) and from the REL-3 bundle text (card t_21e9bc7e), so a copying slip in a document fails a test.
Standard library only; the mutation tests edit a copy of the documents.
"""

import os
import re
import shutil
import tempfile
import unittest

from lifecycle import path_b_check as pbc
from lifecycle import skill_receipts_check as src
from lifecycle import support_matrix_check as smc

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO_ROOT, "docs", "lifecycle")
TESTS = os.path.join(REPO_ROOT, "tests")

V3 = {
    "wheel": "0bc29dcb23e4a7ab8500a825f38fc4f1915e692fd3bead7c489449b940e2d896",
    "sdist": "b34b032de6a3daa5d40cde8de3e222d2d820c1cd2428785c571a658f8a9fe108",
    "pyz": "e45041fe14a7ad39d4f3fd0ac85b3e98f3f2b138e519ab87973af275d54c3d2b",
    "skill": "2cc44c8b71c47de8726ab66d650ea82c7cc504aa10114f9fbae6403f1cf9489d",
    "sums": "c5cbbb77321a51e6329e50abc84b552fb0bf00f98f5578bc93783d967a4a3e46",
    "provenance": "922ef9eb192042c6666ff2cff84ac20952135b452d6191e8807c609b2f959c45",
}
OLD_HASHES = {  # the bundle of 2026-11-29 (wheel v2): history
    "wheel": "97b29bff6eb2c3481b84475b14e3d007c4817d56677bcfb775b70f336c58908d",
    "sdist": "0369177201b6f2619f588015446a85bc487e69b1484113904bf2cac38af67b36",
    "sums": "0d1dc9542638f5becefded656c05c606e63c49df8bfd7c925b9860e08b2752bf",
    "provenance": "8de929d209e8d3dd30c3f22afcdce12948f44429cb2418aec7a66219d2d28adb",
}
STABLE_DIGEST = "48440373d5ba0e307269533aad5d6a5501ea7acfd80f8d74e3c6b6ba11d286d9"
JOINED_SHA = "f8dae19789ae9ed507936077fe92824552f186723e65eb63a705975a0b1d9395"

# id -> (verdict, exit, tests, skips, sums prefix, provenance prefix, report json sha256)
GATE = {
    "P2-L-v6-cp3.12.3-plain": ("INCOMPLETE", 3, 221, None, None, "bc32f3f15d9a628063b82505d4fa0126c8960924c687c97eaa5ac468181de6e7"),
    "P2-L-v6-cp3.12.3-overlay": ("PASS", 0, 35, "c55c9621fd6e6213f0395fd6b9af7023e6eb476ef87fc30917a4d057934f1530",
                                 "8daec53f016b27e2677785d0f872e11d5b38f4a9d76259b30870753c542940cb", "f0af183d40ee5747dbf8d95f305e5c05730d34f37c545c003c3954cc8a5574e0"),
    "P2-L-v6-cp3.14.9-plain": ("INCOMPLETE", 3, 217, None, None, "71d9cba2e668514abe4d1a92036ea87da30616bb40517569e351961cf60284ea"),
    "P2-L-v6-cp3.14.9-overlay": ("PASS", 0, 37, "75fe33f914ae144a841a8bb17eb99a759f9417561395bfe32ac45e988e7e2228",
                                 "8abe51b074a1e16a950d264ce0a431317bc9f78292321e7d96805dd7e48716b8", "387abc98115d44dafc11dd71244db0c323d841e99806ea3b00a861de54cecae3"),
}
# id -> (tool_version, cpython, hash_pinned, harness report sha256)
PATH_B = {
    "PB-L-v3-cp3.12.3-pip": ("pip 24.0", "3.12.3", "pass", "92fa3e04dfde51f8e0962e964d4892cb64d97d4b57765fced876e0967e8d022b"),
    "PB-L-v3-cp3.12.3-uv": ("uv 0.13.5 (x86_64-unknown-linux-gnu)", "3.12.3", "not_run", "b58db2d75582e97f35729ba280b78dc1f24ab189ef15a040bbccbed3da63b25f"),
    "PB-L-v3-cp3.12.3-pipx": ("pipx 1.19.2", "3.12.3", "not_run", "4daf14b0ca948d48e917d221d27b5dfa3de72a76eb7bac8f8aa0e4f9c6058470"),
    "PB-L-v3-cp3.14.9-pip": ("pip 26.2.2", "3.14.9", "pass", "93694c6c21a4f22990cc6a81d8425a7ef99a5d99eaab011897fcf488e4e36671"),
    "PB-L-v3-cp3.14.9-uv": ("uv 0.13.5 (x86_64-unknown-linux-gnu)", "3.14.9", "not_run", "3a373d508c4ae4e47794184451c0c750fdcb8d4a4885c8fdfb834819e77171e3"),
    "PB-L-v3-cp3.14.9-pipx": ("pipx 1.19.2", "3.14.9", "not_run", "a168e433b5c2df03422a3cb46cc277ed3869b09f36f6de5ff0f54d85af8d319a"),
}
SKILL = {
    "H-v3-cp3.12.3": ("3.12.3", "2e8eff413b088f067d981ca9a2c683926957d08ae83003d2b698dad54d606d78"),
    "H-v3-cp3.14.9": ("3.14.9", "d56328629702a4ff59895713b7639e9c8975f09ce47c5350e1f8d87b8e688a50"),
}
MAC_NEW = "macOS for the new wheel: NOT RUN (the owner's Mac run comes after the commit, from the owner kit)"
FORBIDDEN = re.compile(r"(?i)\b(supported|certified|safe|approved|clean|released|published)\b")
NEGATION = re.compile(r"(?i)(\bnot\b|\bno\b|\bnever\b|\bnor\b|\bnothing\b|n't|\bwithout\b)[^.;|\n]{0,60}$")


def text_of(name):
    return pbc.read(os.path.join(DOCS, name))


def squeeze(value):
    return " ".join(value.split())


def clauses(text):
    return [item for item in re.split(r"[;\n|]|\. ", text) if item.strip()]


def unnegated(clause, match):
    return NEGATION.search(clause[:match.start()]) is None


class GateReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = smc.load_documents(DOCS)
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}
        self.rows = {row["row_id"]: row for row in self.matrix["rows"]}

    def test_the_real_documents_pass_all_three_checkers(self):
        self.assertEqual(smc.check_documents(DOCS) + smc.check_receipt_narrative(DOCS), [])
        self.assertEqual(pbc.check_documents(DOCS) + pbc.check_receipt_narrative(DOCS), [])
        self.assertEqual(src.check_documents(DOCS) + src.check_receipt_narrative(DOCS), [])

    def test_the_four_gate_receipts_are_the_rel4_ones(self):
        for receipt_id, (verdict, exit_code, skips, sums, provenance, report) in GATE.items():
            with self.subTest(receipt=receipt_id):
                item = self.by_id[receipt_id]
                self.assertEqual((item["kind"], item["run"], item["operator"]), ("lifecycle-gate", 6, "default"))
                self.assertEqual(item["source"]["card"], "t_77166802")
                self.assertIn("REL HOST LINUX RECEIPTS FULL TEXT (wheel v3 / README bundle)", item["source"]["label"])
                self.assertEqual((item["verdict"], item["exit_code"]), (verdict, exit_code))
                self.assertEqual(item["unit"], {"tests": 5495, "skips": skips, "failures": 0, "errors": 0})
                self.assertEqual(item["os_version"], "6.8.0-147-generic")
                self.assertIn("report json sha256 " + report, " ".join(item["notes"]))
                if verdict == "PASS":
                    self.assertEqual(item["bundle"], {"wheel": V3["wheel"], "sdist": V3["sdist"], "pyz": V3["pyz"], "skill": V3["skill"],
                                                      "sums": sums, "provenance": provenance})
                    self.assertEqual(set(item["checks"].values()), {"pass"})
                else:
                    self.assertIsNone(item["bundle"])
                    self.assertEqual(item["checks"]["LG-ENV"], "pass")
                    self.assertEqual([name for name, state in item["checks"].items() if state == "not_run"],
                                     ["LG-BUNDLE", "LG-FRESH", "LG-IDEMPOTENT", "LG-DRYRUN", "LG-NOCLOBBER", "LG-UPGRADE", "LG-INTERRUPT", "LG-ROLLBACK", "LG-UNINSTALL"])

    def test_the_gate_built_sums_and_provenance_differ_from_the_bundle_and_the_four_artifacts_are_equal(self):
        for receipt_id in ("P2-L-v6-cp3.12.3-overlay", "P2-L-v6-cp3.14.9-overlay"):
            bundle = self.by_id[receipt_id]["bundle"]
            self.assertNotEqual(bundle["sums"], V3["sums"])
            self.assertNotEqual(bundle["provenance"], V3["provenance"])
            for name in ("wheel", "sdist", "pyz", "skill"):
                self.assertEqual(bundle[name], V3[name])

    def test_the_four_linux_rows_cite_run_six_and_keep_run_five_in_their_history(self):
        for row_id, receipt_id in (("linux-x86_64-cp3.12.3-plain", "P2-L-v6-cp3.12.3-plain"), ("linux-x86_64-cp3.12.3-overlay", "P2-L-v6-cp3.12.3-overlay"),
                                   ("linux-x86_64-cp3.14.9-plain", "P2-L-v6-cp3.14.9-plain"), ("linux-x86_64-cp3.14.9-overlay", "P2-L-v6-cp3.14.9-overlay")):
            with self.subTest(row=row_id):
                row = self.rows[row_id]
                self.assertEqual((row["latest_receipt"], row["wheel_generation"], row["support_claim"]), (receipt_id, "wheel v3", "none"))
                self.assertEqual(row["run_verdict"], GATE[receipt_id][0])
                self.assertEqual(row["history"][-1], {"receipt": receipt_id.replace("-v6-", "-v5-"), "verdict": row["history"][-1]["verdict"]})
                # unchanged by REL-5: the P1 handshake (receipt B) covers CPython 3.14.9 only and was not rerun
                self.assertEqual(row["host_skill_loading"]["status"], "P1-B-PASS" if row["cpython"] == "3.14.9" else "NOT RUN")
                expected = "TESTED-PASS" if GATE[receipt_id][0] == "PASS" else "NOT RUN"
                self.assertEqual({field["status"] for field in row["package_install_lifecycle"].values()}, {expected})
                if GATE[receipt_id][0] == "PASS":
                    self.assertEqual(row["bundle"], {"wheel_sha256_12": V3["wheel"][:12], "sdist_sha256_12": V3["sdist"][:12],
                                                     "pyz_sha256_12": V3["pyz"][:12], "sums_sha256_12": GATE[receipt_id][3][:12]})

    def test_the_macos_rows_stay_on_the_old_wheel_and_the_new_wheel_has_no_macos_receipt(self):
        row = self.rows["macos-arm64-cp3.13"]
        self.assertEqual((row["wheel_generation"], row["latest_receipt"]), ("old wheel", "P2-M-v2-cp3.13.5-conda-plain"))
        self.assertEqual(self.rows["macos-arm64-cp3.12"]["run_verdict"], "NOT RUN")
        for item in self.receipts["receipts"]:
            if item["os"] == "macOS":
                self.assertNotIn("v3", item["id"])
                self.assertNotIn("v6", item["id"])


class PathBReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = pbc.load_documents(DOCS)
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}
        self.rows = {row["row_id"]: row for row in self.matrix["rows"]}

    def test_the_run_four_header_is_the_one_rel4_posted(self):
        run = next(item for item in self.receipts["runs"] if item["run"] == 4)
        self.assertEqual(run["wheel"], {"name": "hermes_second_brain-0.1.0-py3-none-any.whl", "sha256": V3["wheel"]})
        self.assertEqual(run["source"], {"card": "t_77166802", "comment": None})
        self.assertEqual((run["network_enforcement"], run["host"]["arch"], run["host"]["os_version"]), ("not enforced", "x86_64", "6.8.0-147-generic"))
        self.assertEqual(run["script"], {"name": "phase2.sh", "sha256": "f72651d14e59fb74fcc985f39cfa11146aa7602efb9d9377afe168fc0c14b150"})
        self.assertIn("pip install pipx", run["network_enforcement_detail"])
        self.assertIn("not reproduced by another agent", run["operator"])

    def test_six_receipts_pass_with_the_harness_digests_and_the_hash_pinned_install_only_where_it_ran(self):
        for receipt_id, (version, cpython, pinned, digest) in PATH_B.items():
            with self.subTest(receipt=receipt_id):
                item = self.by_id[receipt_id]
                self.assertEqual((item["kind"], item["run"], item["tool_version"], item["cpython"]), ("path-b-run", 4, version, cpython))
                self.assertEqual(item["wheel"]["sha256"], V3["wheel"])
                self.assertEqual(item["harness"]["report_sha256"], digest)
                self.assertEqual((item["harness"]["verdict"], item["harness"]["scenarios_passed"], item["harness"]["scenarios_total"]), ("PASS", 10, 10))
                self.assertEqual(item["harness"]["support_claim"], "none")
                self.assertEqual(item["checks"]["hash_pinned_install"], pinned)
                self.assertEqual(item["checks"]["skill_manual_copy"], "not_run")
                self.assertEqual(item["checks"]["install_skill"], "pass")
                for name in ("install", "version", "doctor", "uninstall"):
                    self.assertEqual(item["checks"][name], "pass")
                if pinned == "pass":
                    self.assertIn("THESE PACKAGES DO NOT MATCH THE HASHES", item["observed"]["wrong_hash_refusal"])
                else:
                    self.assertIn("NOT RUN", item["observed"]["hash_pinned_install"])

    def test_the_pipx_and_uv_receipts_carry_the_command_text_the_readme_test_looks_for(self):
        for receipt_id in PATH_B:
            item = self.by_id[receipt_id]
            joined = "\n".join(item["commands"])
            if item["tool"] == "pipx":
                self.assertIn("pipx install", joined)
                self.assertNotIn("--pip-args", " ".join(item["commands"][1:2]))
                self.assertIn("NETWORK", item["tool_location_class"])
                self.assertIn("1.19.2", item["tool_version"])
            if item["tool"] == "uv":
                self.assertIn("uv tool install --offline", joined)

    def test_the_current_rows_are_the_six_wheel_v3_rows_and_the_older_wheels_are_history_rows(self):
        current = [row for row in self.matrix["rows"] if row["wheel_generation"] == "wheel v3"]
        self.assertEqual(sorted(row["latest_receipt"] for row in current), sorted(PATH_B))
        for row in current:
            self.assertTrue(row["row_id"].endswith("-wv3"), row["row_id"])
            self.assertEqual((row["support_claim"], row["host_skill_loading"]["status"]), ("none", "NOT RUN"))
            self.assertEqual(row["checks"]["install"]["status"], "TESTED-PASS")
            self.assertEqual(row["checks"]["skill_manual_copy"]["status"], "NOT RUN")
        self.assertEqual(len([row for row in self.matrix["rows"] if row["wheel_generation"] == "wheel v2"]), 5 + 3)
        for row in self.matrix["rows"]:
            if row["os"] == "macOS":
                self.assertEqual(row["wheel_generation"], "wheel v2")
        self.assertNotIn("pathb-macos-arm64-cp3.13.5-pip-wv3", self.rows)

    def test_the_old_pipx_not_run_receipts_stay_history_and_the_macos_pipx_stays_not_run(self):
        self.assertEqual(self.by_id["PB-L-v2-pipx-notrun"]["kind"], "path-b-not-run")
        self.assertEqual(self.by_id["PB-M-v2-pipx-notrun"]["kind"], "path-b-not-run")
        self.assertEqual(self.by_id["PB-M-v2-pipx-notrun"]["origin"], "owner-supplied")

    def test_the_path_b_tables_are_split_by_wheel_generation(self):
        text = text_of("SUPPORT_MATRIX.md")
        current = text[text.index(pbc.TABLE_BEGIN):text.index(pbc.TABLE_END)]
        history_v2 = text[text.index(pbc.HISTORY_V2_TABLE_BEGIN):text.index(pbc.HISTORY_V2_TABLE_END)]
        history = text[text.index(pbc.HISTORY_TABLE_BEGIN):text.index(pbc.HISTORY_TABLE_END)]
        self.assertEqual(current.count("-wv3"), 6)
        self.assertNotIn("-wv2", current)
        self.assertEqual(history_v2.count("-wv2"), 5 + 3)
        self.assertNotIn("-wv3", history_v2 + history)
        self.assertEqual(history.count("PB-L-v1-"), 5)


class SkillReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.matrix, self.receipts = src.load_documents(DOCS)
        self.by_id = {item["id"]: item for item in self.receipts["receipts"]}
        self.rows = {row["receipt"]: row for row in self.matrix["rows"]}

    def test_the_two_install_skill_receipts_of_the_wheel_v3_are_pass_15_of_15(self):
        for receipt_id, (cpython, digest) in SKILL.items():
            with self.subTest(receipt=receipt_id):
                item = self.by_id[receipt_id]
                self.assertEqual((item["path"], item["mode"], item["cpython"]), ("A", "--pyz", cpython))
                self.assertEqual(item["wheel"]["sha256"], V3["wheel"])
                self.assertEqual(item["bundle"], {"pyz": V3["pyz"], "skill": V3["skill"]})
                self.assertEqual(item["harness"]["report_sha256"], digest)
                self.assertEqual((item["harness"]["verdict"], item["harness"]["exit_code"]), ("PASS", 0))
                self.assertEqual(set(item["harness"]["scenarios"].values()), {"pass"})
                self.assertEqual(len(item["harness"]["scenarios"]), 15)
                row = self.rows[receipt_id]
                self.assertEqual((row["status"], row["wheel_generation"], row["support_claim"]), ("TESTED-PASS", "wheel v3", "none"))
                self.assertEqual(row["host_skill_loading"]["status"], "NOT RUN")
                self.assertTrue(row["row_id"].endswith("-wv3"))
        self.assertEqual(self.rows["H-cp3.12.3"]["wheel_generation"], "wheel v2")
        self.assertEqual(self.rows["H-cp3.14.9"]["wheel_generation"], "wheel v2")

    def test_a_receipt_of_an_unknown_wheel_is_still_refused(self):
        item = self.by_id["H-v3-cp3.12.3"]
        mutated = dict(item, wheel=dict(item["wheel"], sha256="0" * 64))
        self.assertTrue(any("wheel" in line for line in src._receipt_rules(mutated)))


class NewHashesAndHistoryTest(unittest.TestCase):
    def test_the_six_new_hashes_are_stated_in_full_as_the_current_bundle(self):
        text = squeeze(text_of("RELEASE_ARTIFACT.md"))
        for name, digest in V3.items():
            with self.subTest(file=name):
                self.assertTrue(digest in text, name)
        self.assertRegex(text, r"(?i)the current bundle is the wheel v3 / README bundle")
        for document in ("INSTALL.md", "SUPPORT_MATRIX.md"):
            body = squeeze(text_of(document))
            needle = "The current wheel is the wheel v3 / README bundle (wheel sha256 %s, sdist sha256 %s" % (V3["wheel"], V3["sdist"])
            self.assertTrue(needle in body, document)

    def test_the_four_reproducibility_hashes_the_policy_and_the_stable_digest_are_recorded(self):
        text = squeeze(text_of("RELEASE_ARTIFACT.md")).replace("`", "")
        for fragment in ("SOURCE_DATE_EPOCH=1700000000", "setuptools==79.0.1", STABLE_DIGEST, "wheel, sdist, pyz and SKILL.md",
                         "SHA256SUMS and PROVENANCE.json are expected to differ", "build object"):
            with self.subTest(fragment=fragment):
                self.assertTrue(fragment in text, fragment)

    def test_an_old_hash_is_never_in_the_same_clause_as_the_word_current_unless_that_is_negated(self):
        for name in sorted(os.listdir(DOCS)):
            if not name.endswith(".md"):
                continue
            for clause in clauses(text_of(name)):
                if not any(old[:8] in clause for old in OLD_HASHES.values()):
                    continue
                for match in re.finditer(r"(?i)\bcurrent\b", clause):
                    with self.subTest(document=name, clause=clause[:120]):
                        self.assertFalse(unnegated(clause, match), clause)

    def test_prose_and_tables_that_name_an_old_hash_say_it_is_history_or_name_the_old_wheel(self):
        # Machine-readable receipt data, `Facts:` lines (rendered by the checkers from the JSON) and the verbatim `As received` text of the
        # receipts of the wheel v2 are exempt: they are history by their section; the rule below is for the prose of the three guides.
        marker = re.compile(r"(?i)history|old wheel|wheel v2|bundle of 2026-11-29")
        for name in ("INSTALL.md", "SUPPORT_MATRIX.md", "RELEASE_ARTIFACT.md", "RELEASE_BLOCKERS.md"):
            lines = text_of(name).splitlines()
            for number, line in enumerate(lines):
                if not any(old[:8] in line for old in OLD_HASHES.values()) or line.lstrip().startswith(('"', "{", "}", "]", "[")):
                    continue
                context = line
                if line.startswith("|") and not marker.search(line):  # a table row: the paragraph that introduces the table says what the table is
                    back = number
                    while back > 0 and (lines[back].startswith("|") or not lines[back].strip()):
                        back -= 1
                    context = lines[back]
                with self.subTest(document=name, line=line[:100]):
                    self.assertTrue(marker.search(context), line[:160])

    def test_the_old_wheel_label_names_the_bundle_of_2026_11_29(self):
        for document in ("INSTALL.md", "SUPPORT_MATRIX.md", "RELEASE_ARTIFACT.md"):
            body = squeeze(text_of(document))
            self.assertRegex(body, r"old wheel \(97b29bff[0-9a-f.]*, bundle of 2026-11-29\)", document)

    def test_the_old_checker_constants_are_history_not_current(self):
        self.assertEqual(pbc.CURRENT_WHEEL, "wheel v3")
        self.assertEqual(pbc.WHEEL_V3_SHA256, V3["wheel"])
        self.assertEqual(pbc.generation_of(OLD_HASHES["wheel"]), "wheel v2")
        self.assertEqual(pbc.generation_of(V3["wheel"]), "wheel v3")
        self.assertEqual(smc.WHEEL_V3_SHA256, V3["wheel"])
        self.assertEqual(src.WHEEL_V3_SHA256, V3["wheel"])


class NarrativeAndNonClaimsTest(unittest.TestCase):
    def test_the_macos_statement_for_the_new_wheel_and_the_not_run_list_are_in_all_three_documents(self):
        for document in ("RECORDED_HOST_RESULTS.md", "SUPPORT_MATRIX.md", "INSTALL.md"):
            self.assertTrue(MAC_NEW in squeeze(text_of(document)), document)
        for fragment in ("twine check: NOT RUN", "twine absent", "not available in the sandbox or on the host interpreters", "the owner runs it on his Mac"):
            self.assertTrue(fragment in squeeze(text_of("RECORDED_HOST_RESULTS.md")), fragment)
        for document in ("SUPPORT_MATRIX.md", "RELEASE_ARTIFACT.md"):
            self.assertTrue("twine" in text_of(document) and "owner runs it on his Mac" in squeeze(text_of(document)), document)

    def test_the_rel4_series_is_identified_and_pipx_provenance_is_stated_plainly(self):
        text = squeeze(text_of("RECORDED_HOST_RESULTS.md"))
        for fragment in (JOINED_SHA, "comments 668-678", "t_77166802", "pipx 1.19.2", "from PyPI into a scratch venv",
                         "tool provenance NOT reviewed", "--pip-args", "FAILED", "plain `pipx install --python PY WHEEL`",
                         "Could not find a version that satisfies the requirement pip>=26.2.2"):
            with self.subTest(fragment=fragment):
                self.assertTrue(fragment in text, fragment)
        install = squeeze(text_of("INSTALL.md"))
        self.assertTrue("### pipx: NOT RUN" not in install and "### pipx\n" in text_of("INSTALL.md"))
        self.assertTrue("pipx install --python" in install)
        matrix = squeeze(text_of("SUPPORT_MATRIX.md"))
        self.assertTrue("pipx: NOT RUN" not in matrix and "pipx install --python PY WHEEL" in matrix)

    def test_no_stale_pipx_not_run_wording_contradicts_the_wheel_v3_pipx_receipts(self):
        # review round 1: three stale statements; extends the pin above, never weakens it
        install = squeeze(text_of("INSTALL.md"))
        matrix = squeeze(text_of("SUPPORT_MATRIX.md"))
        self.assertTrue("(pipx: NOT RUN)" not in install)
        self.assertTrue('see "pipx: NOT RUN"' not in install)
        for found in re.finditer(r"(?i)no pipx could be found on the host", install):
            self.assertTrue("history" in install[max(0, found.start() - 120):found.start()], found.group(0))
        prereq = install.split("### Prerequisites for Path B", 1)[1].split("### ", 1)[0]
        for fragment in ("PB-L-v2-pipx-notrun", "pipx 1.19.2", "scratch venv", "tool provenance NOT reviewed"):
            self.assertTrue(fragment in prereq, fragment)
        uninstall = install.split("### Uninstall", 1)[1].split("### ", 1)[0]
        for fragment in ("PB-L-v3-cp3.12.3-pipx", "PB-L-v3-cp3.14.9-pipx", "macOS pipx stays NOT RUN"):
            self.assertTrue(fragment in uninstall, fragment)
        self.assertTrue(re.search(r"pipx[^.]{0,30}NOT RUN", uninstall.replace("macOS pipx stays NOT RUN", "")) is None)
        refreshed = matrix.split("Refreshed for the wheel v3 / README bundle", 1)[1].split("## 9.", 1)[0]
        for found in re.finditer(r"\*\*pipx[^*]*\*\*:?\s*NOT RUN", refreshed):
            self.assertTrue("macOS" in refreshed[found.start():found.start() + 160], found.group(0))
        self.assertTrue(re.search(r"\*\*pipx\*\*: NOT RUN \(PB-L-v2-pipx-notrun\)", matrix) is None)
        self.assertTrue("PB-M-v2-pipx-notrun" in refreshed and "PB-L-v3-cp3.12.3-pipx" in refreshed)

    def test_the_twine_sentence_of_section_11_6_is_pinned_on_its_own(self):
        section = squeeze(text_of("RECORDED_HOST_RESULTS.md")).split("### 11.6 ", 1)[1].split("### 11.7", 1)[0]
        for fragment in ("twine check: NOT RUN (twine absent:", "the owner runs it on his Mac",
                         "not available in the sandbox or on the host interpreters"):
            self.assertTrue(fragment in section, fragment)
        self.assertTrue(re.search(r"twine check: PASS", section) is None)

    def test_the_provenance_diff_of_the_gate_built_bundles_is_recorded_exactly(self):
        text = squeeze(text_of("RECORDED_HOST_RESULTS.md"))
        for fragment in ("7 differing paths, all under `build`", "8 differing paths, all under `build`", "build.build_python_meets_requires",
                         "build.toolchain.wheel", "build.toolchain.pip", "Outside the `build` object: NOTHING differs",
                         "4 lines identical", "check-sdist-rebuild", "IDENTICAL"):
            with self.subTest(fragment=fragment):
                self.assertTrue(fragment in text, fragment)

    def test_the_new_text_of_the_record_section_uses_no_claim_word_without_a_negation(self):
        text = text_of("RECORDED_HOST_RESULTS.md")
        start = text.index("## 11. ")
        for clause in clauses(text[start:]):
            for match in FORBIDDEN.finditer(clause):
                with self.subTest(clause=clause[:120]):
                    self.assertFalse(unnegated(clause, match), clause)

    def test_the_new_receipt_ids_have_a_section_each_and_no_receipt_says_supported(self):
        text = text_of("RECORDED_HOST_RESULTS.md")
        for receipt_id in list(GATE) + list(PATH_B) + list(SKILL):
            self.assertTrue("\n### %s\n" % receipt_id in text, receipt_id)
        _, receipts = smc.load_documents(DOCS)
        for item in receipts["receipts"]:
            if item["id"].startswith(("P2-L-v6-", "H-v3-")):
                self.assertNotIn("support_claim\": \"supported", str(item))

    def test_the_status_of_the_pipx_rows_and_macos_in_the_install_guide(self):
        install = squeeze(text_of("INSTALL.md"))
        for needle in ("PB-L-v3-cp3.12.3-pipx", "PB-L-v3-cp3.14.9-pipx", "macOS pipx stays NOT RUN"):
            self.assertTrue(needle in install, needle)


class BlockerRowsTest(unittest.TestCase):
    def setUp(self):
        rows = [line for line in text_of("RELEASE_BLOCKERS.md").splitlines() if line.startswith("| B")]
        self.rows = {line.split("|")[1].strip(): line for line in rows}

    def test_b4_names_the_new_bundle_as_the_bundle_prepared_for_the_owner_and_keeps_its_status(self):
        row = self.rows["B4"]
        self.assertTrue("bundle prepared for the owner" in row)
        for digest in V3.values():
            self.assertIn(digest, row)
        self.assertIn("BLOCKED", row)

    def test_b9_keeps_its_owner_decision_text_and_status_and_gains_the_rel3_rel4_observations(self):
        row = squeeze(self.rows["B9"])
        for fragment in ("NOT DONE", "STILL OPEN", "SAME toolchain pin", "NOT a toolchain-independent check", "check-sdist-rebuild", "3.12.3", "3.14.9",
                         "wheel, sdist, pyz and SKILL.md", "SHA256SUMS", "PROVENANCE.json", "`build`", "7 paths", "8 paths"):
            with self.subTest(fragment=fragment):
                self.assertTrue(fragment in row, fragment)
        new_text = row[row.index("Update (REL-3 and REL-4"):]  # the clean-copies sentence before it is older text, kept unchanged
        for match in FORBIDDEN.finditer(new_text):
            self.assertFalse(unnegated(new_text, match), new_text[max(0, match.start() - 60):match.end() + 20])


class NoExpectedFailureTest(unittest.TestCase):
    def test_no_test_file_carries_an_expected_failure_mark(self):
        token = "expected" + "Failure"
        for folder, _, names in os.walk(TESTS):
            for name in names:
                if name.endswith(".py") and name != "test_rel5_record.py":
                    with open(os.path.join(folder, name), encoding="utf-8") as stream:
                        self.assertNotIn("@unittest." + token, stream.read(), os.path.join(folder, name))


class SizeAndShapeTest(unittest.TestCase):
    def test_the_receipts_document_stays_under_the_agreed_size_and_no_file_is_over_350000_bytes(self):
        self.assertLess(os.path.getsize(os.path.join(DOCS, "RECORDED_HOST_RESULTS.md")), 340000)
        for folder, names, files in os.walk(REPO_ROOT):
            names[:] = [name for name in names if name not in (".git", "__pycache__")]
            for name in files:
                if not name.endswith(".pyc"):
                    self.assertLess(os.path.getsize(os.path.join(folder, name)), 350000, os.path.join(folder, name))


class MutationTest(unittest.TestCase):
    """Each mutation edits a copy of the documents and must be refused by a checker."""

    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.docs = os.path.join(self.work, "lifecycle")
        shutil.copytree(DOCS, self.docs)
        self.addCleanup(shutil.rmtree, self.work, True)

    def refused(self):
        return smc.check_documents(self.docs) + pbc.check_documents(self.docs) + src.check_documents(self.docs)

    def test_the_unmutated_copy_is_clean(self):
        self.assertEqual(self.refused(), [])

    def test_a_pass_without_the_harness_digest_is_refused(self):
        matrix, receipts = pbc.load_documents(self.docs)
        for item in receipts["receipts"]:
            if item["id"] == "PB-L-v3-cp3.12.3-pipx":
                item["harness"]["report_sha256"] = None
        pbc.write_documents(self.docs, matrix, receipts)
        self.assertTrue(any("PB-L-v3-cp3.12.3-pipx" in line for line in self.refused()))

    def test_a_v3_gate_receipt_flipped_to_pass_with_a_not_run_check_is_refused(self):
        matrix, receipts = smc.load_documents(self.docs)
        for item in receipts["receipts"]:
            if item["id"] == "P2-L-v6-cp3.12.3-plain":
                item["verdict"] = "PASS"
        smc.write_documents(self.docs, matrix, receipts)
        self.assertTrue(any("P2-L-v6-cp3.12.3-plain" in line for line in self.refused()))

    def test_a_skill_receipt_that_carries_the_old_pyz_hash_or_a_failed_scenario_is_refused(self):
        matrix, receipts = src.load_documents(self.docs)
        receipts["receipts"][-1]["harness"]["scenarios"]["S05"] = "fail"
        src.write_documents(self.docs, matrix, receipts)
        self.assertTrue(any("H-v3" in line for line in self.refused()))

    def test_a_support_claim_on_a_new_row_is_refused(self):
        matrix, receipts = pbc.load_documents(self.docs)
        for row in matrix["rows"]:
            if row["row_id"].endswith("pipx-wv3"):
                row["support_claim"] = "supported"
        pbc.write_documents(self.docs, matrix, receipts)
        self.assertTrue(any("support_claim" in line for line in self.refused()))


if __name__ == "__main__":
    unittest.main()
