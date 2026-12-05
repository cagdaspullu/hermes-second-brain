"""similarity pair statistics (contract 7): flag rule, common filter, spans, ordering, skips, per-view results.

All text is invented at run time from a fixed word list with random.Random(7); nothing is copied from anywhere.
Trees with exact fingerprint sets are built directly (constructed SimFile objects) to test the thresholds.
"""

import os
import random
import tempfile
import unittest
from unittest import mock

from sb_provenance import similarity, walk
from sbprovenance.tree_support import snapshot, write

VOCAB = ("amber birch cedar dune ember fjord glade harbor islet jungle knoll lagoon meadow nectar orchid prairie "
         "quartz ridge summit tundra umber valley willow xenon yonder zephyr").split()
PUNCT = list("+-*/=<>(){}[],.:;%&|")


def code_tokens(rng, count, tag):
    """Random token texts: identifiers with a random suffix, numbers, strings and punctuation."""
    out = []
    for _ in range(count):
        roll = rng.random()
        if roll < 0.45:
            out.append("%s_%s%d" % (rng.choice(VOCAB), tag, rng.randrange(10 ** 6)))
        elif roll < 0.55:
            out.append(str(rng.randrange(10 ** 5)))
        elif roll < 0.65:
            out.append("'%s%d'" % (rng.choice(VOCAB), rng.randrange(10 ** 5)))
        else:
            out.append(rng.choice(PUNCT))
    return out


def code_lines(rng, count, tag, low=14, high=20):
    return [" ".join(code_tokens(rng, rng.randrange(low, high + 1), tag)) for _ in range(count)]


def prose_lines(rng, count, tag="p"):
    lines = []
    for _ in range(count):
        words = ["%s%s%d" % (rng.choice(VOCAB), tag, rng.randrange(10 ** 4)) for _ in range(rng.randrange(9, 15))]
        lines.append(" ".join(words).capitalize() + ".")
    return lines


def rename(line):
    """Rename every identifier-shaped token of a generated line (strings and numbers stay)."""
    out = []
    for token in line.split(" "):
        if token[:1].isalpha():
            token = "ren_" + token
        out.append(token)
    return " ".join(out)


def text_of(lines):
    return "\n".join(lines) + "\n"


class World(unittest.TestCase):
    def setUp(self):
        self.reset()

    def reset(self):
        """A fresh, empty subject tree and no references."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = os.path.realpath(tmp.name)
        self.subject = os.path.join(self.base, "subject")
        os.makedirs(self.subject)
        self.refs = {}

    def reference(self, name):
        if name not in self.refs:
            self.refs[name] = os.path.join(self.base, "ref-" + name)
            os.makedirs(self.refs[name])
        return self.refs[name]

    def put(self, rel, text, ref=None):
        base = self.subject if ref is None else self.reference(ref)
        return write(base, rel, text.encode("utf-8") if isinstance(text, str) else text)

    def result(self):
        pairs = sorted(self.refs.items())
        return similarity.build_result(self.subject, pairs)

    def view(self, name="exact"):
        return self.result()[name]


def pair_of(view, subject, reference="r", reference_path=None, key="pairs_flagged"):
    found = [p for p in view[key] if p["subject"] == subject and p["reference"] == reference
             and (reference_path is None or p["reference_path"] == reference_path)]
    return found[0] if found else None


# ---- constructed fingerprint sets ----

def fake_file(path, hashes, size=100):
    prints = similarity.Prints(frozenset(hashes), [(h, 1, 1) for h in sorted(hashes)])
    return similarity.SimFile(path, size, 50, {"exact": prints, "normalized": prints})


def fake_tree(files):
    return similarity.Tree(list(files), sum(f.tokens for f in files), sum(f.size for f in files), similarity.empty_skips())


def compare(view, subject_files, references):
    """references: {name: [files]}"""
    return similarity.compare_view(view, fake_tree(subject_files), [(n, fake_tree(f)) for n, f in sorted(references.items())])


def shared_case(view, shared, size):
    """One subject file with `size` hashes, one reference file sharing exactly `shared` of them."""
    subject = fake_file("s.py", range(1000, 1000 + size))
    reference = fake_file("r.py", list(range(1000, 1000 + shared)) + list(range(50000, 50000 + 500)))
    return compare(view, [subject], {"r": [reference]})


class FlagFunctionTests(unittest.TestCase):
    def test_exact_view_boundaries(self):
        flag = similarity.is_flagged
        self.assertFalse(flag("exact", 19, 1.0))
        self.assertTrue(flag("exact", 20, 1.0))
        self.assertTrue(flag("exact", 20, 0.30))
        self.assertFalse(flag("exact", 20, 0.29))
        self.assertFalse(flag("exact", 59, 0.29))
        self.assertTrue(flag("exact", 60, 0.01))
        self.assertTrue(flag("exact", 59, 0.30))
        self.assertTrue(flag("exact", 61, 0.0))
        self.assertFalse(flag("exact", 0, 0.0))

    def test_normalized_view_boundaries(self):
        flag = similarity.is_flagged
        self.assertFalse(flag("normalized", 39, 1.0))
        self.assertTrue(flag("normalized", 40, 1.0))
        self.assertTrue(flag("normalized", 40, 0.50))
        self.assertFalse(flag("normalized", 40, 0.49))
        self.assertFalse(flag("normalized", 119, 0.49))
        self.assertTrue(flag("normalized", 120, 0.01))
        self.assertTrue(flag("normalized", 119, 0.50))

    def test_the_same_numbers_flag_differently_in_the_two_views(self):
        self.assertTrue(similarity.is_flagged("exact", 25, 0.40))
        self.assertFalse(similarity.is_flagged("normalized", 25, 0.40))
        self.assertTrue(similarity.is_flagged("exact", 60, 0.01))
        self.assertFalse(similarity.is_flagged("normalized", 60, 0.01))

    def test_containment_is_shared_over_the_size_of_the_subject_set(self):
        self.assertEqual(similarity.containment(30, 100), 0.3)
        self.assertEqual(similarity.containment(1, 4), 0.25)
        self.assertEqual(similarity.containment(0, 0), 0.0)


class ThresholdThroughTheComparisonTests(unittest.TestCase):
    def flagged(self, view, shared, size):
        found = shared_case(view, shared, size)["pairs_flagged"]
        return bool(found)

    def test_exact_shared_20_needs_containment_30_percent(self):
        self.assertTrue(self.flagged("exact", 20, 66))   # 0.303
        self.assertFalse(self.flagged("exact", 20, 67))  # 0.2985
        self.assertTrue(self.flagged("exact", 30, 100))  # exactly 0.30
        self.assertFalse(self.flagged("exact", 29, 100))  # 0.29
        self.assertFalse(self.flagged("exact", 19, 19))   # 1.0 but 19 shared

    def test_exact_shared_60_needs_no_containment(self):
        self.assertFalse(self.flagged("exact", 59, 400))
        self.assertTrue(self.flagged("exact", 60, 400))
        self.assertTrue(self.flagged("exact", 60, 5000))

    def test_normalized_shared_40_needs_containment_50_percent(self):
        self.assertTrue(self.flagged("normalized", 40, 80))   # exactly 0.50
        self.assertFalse(self.flagged("normalized", 40, 81))  # 0.4938
        self.assertFalse(self.flagged("normalized", 39, 39))
        self.assertTrue(self.flagged("normalized", 50, 100))
        self.assertFalse(self.flagged("normalized", 49, 100))

    def test_normalized_shared_120_needs_no_containment(self):
        self.assertFalse(self.flagged("normalized", 119, 900))
        self.assertTrue(self.flagged("normalized", 120, 900))

    def test_a_pair_is_reported_with_its_numbers_and_rounded_containment(self):
        found = shared_case("exact", 30, 90)["pairs_flagged"][0]
        self.assertEqual((found["subject"], found["reference"], found["reference_path"]), ("s.py", "r", "r.py"))
        self.assertEqual((found["shared"], found["containment"], found["flagged"]), (30, 0.3333, True))

    def test_pairs_without_a_shared_hash_do_not_exist(self):
        subject = fake_file("s.py", range(100))
        reference = fake_file("r.py", range(500, 600))
        view = compare("exact", [subject], {"r": [reference]})
        self.assertEqual((view["pairs_flagged"], view["top_pairs"], view["per_subject_max"]), ([], [], {}))


class CommonFilterTests(unittest.TestCase):
    def subject_files(self, copies, extra=0):
        """`copies` subject files that all hold the hashes 0..69 (boilerplate); each also has 100 own hashes."""
        files = []
        for number in range(copies):
            files.append(fake_file("s%d.py" % number, list(range(70)) + list(range(10000 * (number + 1), 10000 * (number + 1) + 100))))
        return files

    def test_hash_in_4_distinct_subject_files_is_dropped_and_counted(self):
        reference = fake_file("r.py", range(70))
        view = compare("exact", self.subject_files(4), {"r": [reference]})
        self.assertEqual(view["pairs_flagged"], [])
        self.assertEqual(view["common_dropped"]["subject"], 70)
        self.assertEqual(view["top_pairs"], [])

    def test_hash_in_3_subject_files_is_kept(self):
        reference = fake_file("r.py", range(70))
        view = compare("exact", self.subject_files(3), {"r": [reference]})
        self.assertEqual(view["common_dropped"]["subject"], 0)
        self.assertEqual(len(view["pairs_flagged"]), 3)
        self.assertTrue(all(p["shared"] == 70 for p in view["pairs_flagged"]))

    def test_dropped_subject_hashes_do_not_count_in_the_containment_size(self):
        files = self.subject_files(4)
        reference = fake_file("r.py", list(range(10000, 10030)))  # 30 of the first file's own 100 hashes
        view = compare("exact", files, {"r": [reference]})
        # the file holds 170 hashes, 70 of them dropped: containment is 30 / 100, not 30 / 170
        self.assertEqual((view["pairs_flagged"][0]["shared"], view["pairs_flagged"][0]["containment"]), (30, 0.3))

    def test_hash_in_21_files_of_one_reference_is_dropped_and_in_20_is_kept(self):
        subject = fake_file("s.py", list(range(70)) + list(range(9000000, 9000100)))
        twenty = [fake_file("r%02d.py" % n, list(range(70)) + list(range(10000 * (n + 1), 10000 * (n + 1) + 10))) for n in range(20)]
        view = compare("exact", [subject], {"r": twenty})
        self.assertEqual(view["common_dropped"]["references"], {"r": 0})
        self.assertEqual(len(view["pairs_flagged"]), 20)
        twenty_one = twenty + [fake_file("r20.py", list(range(70)))]
        view = compare("exact", [subject], {"r": twenty_one})
        self.assertEqual(view["common_dropped"]["references"], {"r": 70})
        self.assertEqual(view["pairs_flagged"], [])
        self.assertEqual(view["top_pairs"], [])

    def test_dropped_reference_hashes_do_not_count_in_the_containment_size_either(self):
        subject = fake_file("s.py", list(range(70)) + list(range(10000, 10100)))
        crowded = [fake_file("c%02d.py" % n, range(70)) for n in range(21)] + [fake_file("own.py", range(10000, 10030))]
        view = compare("exact", [subject], {"r": crowded})
        self.assertEqual(view["common_dropped"]["references"], {"r": 70})
        self.assertEqual([(p["reference_path"], p["shared"], p["containment"]) for p in view["pairs_flagged"]],
                         [("own.py", 30, 0.3)])   # 30 / 100, not 30 / 170

    def test_spans_leave_out_the_hashes_that_the_common_filter_dropped(self):
        def with_spans(path, entries):
            prints = similarity.Prints(frozenset(h for h, _, _ in entries), list(entries))
            return similarity.SimFile(path, 10, 10, {"exact": prints, "normalized": prints})

        boiler = [(1, 1, 1), (2, 2, 2)]
        files = [with_spans("s%d.py" % n, boiler + [(100 + n, 50, 50)]) for n in range(3)]
        files[0] = with_spans("s0.py", boiler + [(7, 20, 22), (100, 50, 50)])
        files.append(with_spans("s3.py", boiler + [(103, 50, 50)]))
        reference = with_spans("r.py", [(1, 5, 5), (2, 6, 6), (7, 30, 32), (900, 40, 40)])
        view = compare("exact", files, {"r": [reference]})
        top = view["top_pairs"][0]
        self.assertEqual((top["subject"], top["shared"]), ("s0.py", 1))
        self.assertEqual((top["subject_spans"], top["reference_spans"]), ([[20, 22]], [[30, 32]]))

    def test_spans_also_leave_out_the_hashes_dropped_on_the_reference_side(self):
        def with_spans(path, entries):
            prints = similarity.Prints(frozenset(h for h, _, _ in entries), list(entries))
            return similarity.SimFile(path, 10, 10, {"exact": prints, "normalized": prints})

        subject = with_spans("s.py", [(3, 40, 41), (7, 20, 22)])
        crowd = [with_spans("c%02d.py" % n, [(3, 1, 1), (800 + n, 2, 2)]) for n in range(21)]
        target = with_spans("t.py", [(3, 9, 9), (7, 60, 62)])
        view = compare("exact", [subject], {"r": crowd + [target]})
        self.assertEqual(view["common_dropped"]["references"], {"r": 1})
        top = view["top_pairs"][0]
        self.assertEqual((top["reference_path"], top["shared"]), ("t.py", 1))
        self.assertEqual((top["subject_spans"], top["reference_spans"]), ([[20, 22]], [[60, 62]]))

    def test_the_reference_limit_is_per_reference(self):
        subject = fake_file("s.py", list(range(70)) + list(range(90000, 90100)))
        crowded = [fake_file("c%02d.py" % n, list(range(70))) for n in range(21)]
        lonely = [fake_file("only.py", list(range(70)))]
        view = compare("exact", [subject], {"crowded": crowded, "lonely": lonely})
        self.assertEqual(view["common_dropped"]["references"], {"crowded": 70, "lonely": 0})
        self.assertEqual([(p["reference"], p["reference_path"]) for p in view["pairs_flagged"]], [("lonely", "only.py")])

    def test_three_identical_subject_files_are_below_the_common_limit(self):
        reference = fake_file("r.py", range(70))
        files = [fake_file("s0.py", range(70)), fake_file("s1.py", range(70)), fake_file("s2.py", range(70))]
        view = compare("exact", files, {"r": [reference]})
        self.assertEqual(view["common_dropped"]["subject"], 0)


class RealFileTrees(World):
    def block(self, seed, lines=40):
        return code_lines(random.Random(seed), lines, "blk")

    def test_identical_file_is_flagged_in_both_views_with_containment_one(self):
        body = text_of(code_lines(random.Random(7), 80, "id"))
        self.put("pkg/mod.py", body)
        self.put("copy/mod.py", body, ref="r")
        for name in ("exact", "normalized"):
            found = pair_of(self.view(name), "pkg/mod.py", "r", "copy/mod.py")
            self.assertIsNotNone(found, name)
            self.assertEqual((found["containment"], found["flagged"]), (1.0, True), name)
            self.assertGreaterEqual(found["shared"], 60, name)

    def test_renamed_variables_are_flagged_in_normalized_only(self):
        lines = code_lines(random.Random(7), 80, "rn")
        self.put("a.py", text_of(lines))
        self.put("b.py", text_of([rename(line) for line in lines]), ref="r")
        result = self.result()
        self.assertIsNone(pair_of(result["exact"], "a.py"))
        found = pair_of(result["normalized"], "a.py", "r", "b.py")
        self.assertIsNotNone(found)
        self.assertEqual(found["containment"], 1.0)

    def test_a_copied_block_inside_a_different_file_is_flagged_with_the_right_spans(self):
        rng = random.Random(7)
        block = code_lines(random.Random(11), 40, "cp")
        subject = code_lines(rng, 60, "sa") + block + code_lines(rng, 60, "sb")   # block on lines 61..100
        reference = code_lines(rng, 30, "ra") + block + code_lines(rng, 20, "rb")  # block on lines 31..70
        self.put("big.py", text_of(subject))
        self.put("other.py", text_of(reference), ref="r")
        for name in ("exact", "normalized"):
            found = pair_of(self.view(name), "big.py", "r", "other.py")
            self.assertIsNotNone(found, name)
            self.assertEqual(found["subject_spans"], [[61, 100]], name)
            self.assertEqual(found["reference_spans"], [[31, 70]], name)
            self.assertLess(found["containment"], 0.6, name)

    def test_reordered_functions_are_still_flagged(self):
        rng = random.Random(7)
        functions = [code_lines(rng, 12, "fn%d" % n) for n in range(6)]
        self.put("a.py", text_of([line for fn in functions for line in fn + [""]]))
        self.put("b.py", text_of([line for fn in reversed(functions) for line in fn + [""]]), ref="r")
        for name in ("exact", "normalized"):
            found = pair_of(self.view(name), "a.py", "r", "b.py")
            self.assertIsNotNone(found, name)
            self.assertGreater(found["containment"], 0.7, name)

    def test_unrelated_random_files_are_not_flagged_and_share_nothing(self):
        rng = random.Random(7)
        self.put("a.py", text_of(code_lines(rng, 120, "ua")))
        self.put("b.py", text_of(code_lines(rng, 120, "ub")), ref="r")
        result = self.result()
        for name in ("exact", "normalized"):
            self.assertEqual(result[name]["pairs_flagged"], [], name)
            self.assertEqual(result[name]["top_pairs"], [], name)

    def test_boilerplate_in_four_subject_files_is_dropped_but_in_three_it_is_kept(self):
        rng = random.Random(7)
        boiler = code_lines(random.Random(5), 40, "bp")
        for count, expect_dropped in ((3, False), (4, True)):
            self.reset()
            for n in range(count):
                self.put("s%d.py" % n, text_of(code_lines(rng, 30, "own%d" % n) + boiler))
            self.put("r.py", text_of(code_lines(rng, 10, "rr") + boiler), ref="r")
            view = self.view("exact")
            if expect_dropped:
                self.assertEqual(view["pairs_flagged"], [])
                self.assertGreater(view["common_dropped"]["subject"], 30)
            else:
                self.assertEqual(len(view["pairs_flagged"]), 3)
                self.assertEqual(view["common_dropped"]["subject"], 0)

    def test_boilerplate_in_21_reference_files_is_dropped_but_in_20_it_is_kept(self):
        rng = random.Random(7)
        boiler = code_lines(random.Random(5), 40, "bp")
        for count, expect_dropped in ((20, False), (21, True)):
            self.reset()
            self.put("s.py", text_of(code_lines(rng, 30, "own") + boiler))
            for n in range(count):
                self.put("r%02d.py" % n, text_of(code_lines(rng, 5, "rr%d" % n) + boiler), ref="r")
            view = self.view("exact")
            if expect_dropped:
                self.assertEqual(view["pairs_flagged"], [])
                self.assertGreater(view["common_dropped"]["references"]["r"], 30)
            else:
                self.assertEqual(len(view["pairs_flagged"]), 20)
                self.assertEqual(view["common_dropped"]["references"], {"r": 0})

    def test_a_markdown_pair_uses_docs_words_in_both_views_and_ignores_case(self):
        lines = prose_lines(random.Random(7), 60)
        self.put("docs/guide.md", text_of(lines))
        self.put("manual.md", text_of(lines).upper(), ref="r")
        for name in ("exact", "normalized"):
            found = pair_of(self.view(name), "docs/guide.md", "r", "manual.md")
            self.assertIsNotNone(found, name)
            self.assertEqual(found["containment"], 1.0, name)

    def test_rst_and_txt_are_docs_and_json_toml_yaml_are_code(self):
        for ext in ("rst", "txt"):
            self.put("a." + ext, text_of(prose_lines(random.Random(3), 40)))
        self.put("b.json", text_of(code_lines(random.Random(4), 40, "js")))
        self.put("c.toml", text_of(code_lines(random.Random(5), 40, "tm")))
        self.put("d.yaml", text_of(code_lines(random.Random(6), 40, "ym")))
        self.put("e.yml", text_of(code_lines(random.Random(7), 40, "yl")))
        self.put("f.py", text_of(code_lines(random.Random(8), 40, "py")))
        self.put("noise.txt", "x\n", ref="r")
        self.assertEqual(self.view()["subject"]["files"], 7)

    def test_two_references_with_the_same_file_give_two_entries(self):
        body = text_of(code_lines(random.Random(7), 80, "tw"))
        self.put("a.py", body)
        self.put("x.py", body, ref="one")
        self.put("y.py", body, ref="two")
        for name in ("exact", "normalized"):
            entries = [(p["reference"], p["reference_path"]) for p in self.view(name)["pairs_flagged"]]
            self.assertEqual(entries, [("one", "x.py"), ("two", "y.py")], name)

    def test_the_subject_file_is_compared_with_every_file_of_a_reference_not_only_the_best(self):
        body = text_of(code_lines(random.Random(7), 80, "ev"))
        self.put("a.py", body)
        self.put("x.py", body, ref="r")
        self.put("sub/y.py", body, ref="r")
        entries = [p["reference_path"] for p in self.view()["pairs_flagged"]]
        self.assertEqual(entries, ["sub/y.py", "x.py"])


class FileSelectionTests(World):
    def body(self, tag):
        return text_of(code_lines(random.Random(7), 40, tag))

    def test_extension_filter(self):
        text = self.body("ex")
        self.put("keep.json", text)
        self.put("skip.png", text)
        self.put("skip.pyc", text)
        self.put("Makefile", text)
        self.put("UPPER.PY", text)
        self.put("ref.py", text, ref="r")
        view = self.view()
        self.assertEqual(view["subject"]["files"], 2)
        self.assertEqual(view["subject"]["skipped"]["extension"], 3)
        self.assertEqual({p["subject"] for p in view["pairs_flagged"]}, {"UPPER.PY", "keep.json"})

    def test_excluded_directory_names_are_not_entered_at_any_depth(self):
        text = self.body("dn")
        for name in (".git", "node_modules", "dist", "build", "__pycache__", ".venv", "venv", "vendor", ".next",
                     "coverage", "target"):
            self.put("%s/inner.py" % name, text)
            self.put("deep/%s/inner.py" % name, text)
        self.put("src/ok.py", text)
        self.put("src/dist.py", text)       # a file called dist is not a directory
        self.put("ref.py", text, ref="r")
        view = self.view()
        self.assertEqual(view["subject"]["files"], 2)
        self.assertEqual(view["subject"]["skipped"]["excluded_dirs"], 22)
        self.assertEqual({p["subject"] for p in view["pairs_flagged"]}, {"src/dist.py", "src/ok.py"})

    def test_symlinks_are_skipped_and_counted_never_followed(self):
        self.put("real.py", self.body("sl"))
        os.symlink("real.py", os.path.join(self.subject, "link.py"))
        os.makedirs(os.path.join(self.base, "elsewhere"))
        write(os.path.join(self.base, "elsewhere"), "t.py", self.body("sl2").encode())
        os.symlink(os.path.join(self.base, "elsewhere"), os.path.join(self.subject, "linkdir"))
        self.put("ref.py", self.body("sl"), ref="r")
        view = self.view()
        self.assertEqual(view["subject"]["files"], 1)
        self.assertEqual(view["subject"]["skipped"]["symlink"], 2)
        self.assertEqual([p["subject"] for p in view["pairs_flagged"]], ["real.py"])

    def test_skip_counts_for_every_reason_per_tree(self):
        self.put("good.py", self.body("sk"))
        self.put("tiny.py", "x = 1\n")
        self.put("blank.py", "")
        self.put("bin.py", b"abc\x00def" + b"x" * 100)
        self.put("latin.py", b"caf\xe9 " * 30)
        self.put("huge.py", b"x = 1\n" * 200000)   # 1.2 MB
        self.put("pic.png", b"\x89PNG")
        self.put("ref/ok.py", self.body("sk2"), ref="r")
        self.put("ref/tiny.md", "two words\n", ref="r")
        self.put("ref/data.bin", b"\x00", ref="r")
        view = self.view()
        self.assertEqual(view["subject"]["files"], 1)
        self.assertEqual(view["subject"]["skipped"], dict(similarity.empty_skips(), small=1, empty=1, binary=2, large=1, extension=1))
        reference = view["references"]["r"]
        self.assertEqual(reference["files"], 1)
        self.assertEqual(reference["skipped"], dict(similarity.empty_skips(), small=1, extension=1))
        self.assertGreater(reference["tokens"], 100)
        self.assertEqual(reference["bytes"], os.path.getsize(os.path.join(self.refs["r"], "ref", "ok.py")))

    def test_a_file_of_exactly_one_mebibyte_is_read_and_one_byte_more_is_large(self):
        head = " ".join("w%d" % n for n in range(30)) + "\n"
        exact = head + " " * (1048576 - len(head))
        self.assertEqual(len(exact), 1048576)
        self.put("edge.py", exact)
        self.put("over.py", exact + "\n")
        view = self.view()
        self.assertEqual(view["subject"]["files"], 1)
        self.assertEqual(view["subject"]["skipped"]["large"], 1)

    def test_skip_counts_are_the_same_in_both_views(self):
        self.put("good.py", self.body("sv"))
        self.put("tiny.py", "x = 1\n")
        self.put("ref.py", self.body("sv"), ref="r")
        result = self.result()
        self.assertEqual(result["exact"]["subject"], result["normalized"]["subject"])
        self.assertEqual(result["exact"]["references"], result["normalized"]["references"])

    def test_unreadable_file_is_counted_and_the_run_goes_on(self):
        self.put("good.py", self.body("ur"))
        self.put("locked.py", self.body("ur2"))
        real_open = walk.open_file

        def opener(path):
            if os.fsdecode(path).endswith("locked.py"):
                raise PermissionError(13, "denied")
            return real_open(path)

        with mock.patch.object(walk, "open_file", opener):
            view = self.view()
        self.assertEqual(view["subject"]["files"], 1)
        self.assertEqual(view["subject"]["skipped"]["unreadable"], 1)

    def test_an_unreadable_directory_is_counted(self):
        self.put("good.py", self.body("ud"))
        os.makedirs(os.path.join(self.subject, "closed"))
        real = walk._list_directory

        def lister(path):
            if os.fsdecode(path).endswith("closed"):
                raise PermissionError(13, "denied")
            return real(path)

        with mock.patch.object(walk, "_list_directory", lister):
            view = self.view()
        self.assertEqual(view["subject"]["skipped"]["unreadable"], 1)
        self.assertEqual(view["subject"]["files"], 1)

    def test_a_name_that_is_not_utf8_or_holds_a_backslash_is_an_odd_name(self):
        self.put("good.py", self.body("on"))
        for raw in (b"bad\xff.py", b"back\\slash.py", b"new\nline.py"):
            try:
                handle = os.open(os.path.join(os.fsencode(self.subject), raw), os.O_WRONLY | os.O_CREAT)
            except OSError:
                self.skipTest("the file system refuses the odd name %r" % raw)
            os.write(handle, self.body("on").encode())
            os.close(handle)
        view = self.view()
        self.assertEqual(view["subject"]["files"], 1)
        self.assertEqual(view["subject"]["skipped"]["odd_name"], 3)

    def test_the_tree_is_not_modified(self):
        self.put("a.py", self.body("ro"))
        self.put("r.py", self.body("ro"), ref="r")
        before = [snapshot(self.subject), snapshot(self.refs["r"])]
        self.result()
        self.assertEqual(before, [snapshot(self.subject), snapshot(self.refs["r"])])


class OrderingAndLimitsTests(unittest.TestCase):
    def test_ties_are_ordered_by_shared_then_subject_then_reference_name_then_reference_path(self):
        subjects = [fake_file("b.py", range(0, 30)), fake_file("a.py", range(100, 130)), fake_file("c.py", range(200, 215))]
        refs = {
            "zz": [fake_file("one.py", list(range(0, 30)) + list(range(100, 130)))],
            "aa": [fake_file("two.py", list(range(100, 130))), fake_file("one.py", list(range(0, 30)))],
            "mm": [fake_file("x.py", range(200, 215))],
        }
        view = compare("exact", subjects, refs)
        order = [(p["shared"], p["subject"], p["reference"], p["reference_path"]) for p in view["top_pairs"]]
        self.assertEqual(order, [
            (30, "a.py", "aa", "two.py"), (30, "a.py", "zz", "one.py"),
            (30, "b.py", "aa", "one.py"), (30, "b.py", "zz", "one.py"),
            (15, "c.py", "mm", "x.py"),
        ])
        self.assertEqual([(p["shared"], p["subject"], p["reference"]) for p in view["pairs_flagged"]],
                         [(30, "a.py", "aa"), (30, "a.py", "zz"), (30, "b.py", "aa"), (30, "b.py", "zz")])

    def test_same_subject_and_reference_name_order_by_reference_path(self):
        subject = fake_file("s.py", range(40))
        refs = {"r": [fake_file("z.py", range(40)), fake_file("a.py", range(40)), fake_file("m.py", range(40))]}
        view = compare("exact", [subject], refs)
        self.assertEqual([p["reference_path"] for p in view["pairs_flagged"]], ["a.py", "m.py", "z.py"])

    def test_larger_shared_comes_first_even_when_the_names_sort_later(self):
        subject = fake_file("s.py", range(100))
        refs = {"a": [fake_file("1.py", range(25))], "b": [fake_file("2.py", range(40))]}
        view = compare("exact", [subject], refs)
        self.assertEqual([p["reference"] for p in view["top_pairs"]], ["b", "a"])

    def test_top_pairs_holds_at_most_25_and_includes_unflagged_pairs(self):
        subject = fake_file("s.py", range(1000, 1500))
        starts = [n * (n + 1) // 2 for n in range(30)]   # disjoint slices of the subject set, n+1 hashes for file n
        refs = {"r": [fake_file("r%02d.py" % n, range(1000 + starts[n], 1000 + starts[n] + n + 1)) for n in range(30)]}
        view = compare("exact", [subject], refs)
        self.assertEqual(len(view["top_pairs"]), 25)
        self.assertEqual([p["shared"] for p in view["top_pairs"]], list(range(30, 5, -1)))
        self.assertEqual(len(view["pairs_flagged"]), 0)   # 30 shared of 500 is below every threshold
        self.assertTrue(all(p["flagged"] is False for p in view["top_pairs"]))

    def test_the_running_top_list_keeps_the_true_top_25_across_many_pairs(self):
        subject = fake_file("s.py", range(100000, 106000))
        files, start = [], 100000
        for n in range(300):                       # 300 pairs: shares cycle through 1..10; ties go by reference path
            share = n % 10 + 1
            files.append(fake_file("r%03d.py" % n, range(start, start + share)))
            start += share
        view = compare("exact", [subject], {"r": files})
        expected = sorted(((-(n % 10 + 1), "r%03d.py" % n) for n in range(300)))[:25]
        self.assertEqual([(-p["shared"], p["reference_path"]) for p in view["top_pairs"]], expected)
        self.assertEqual(len({p["shared"] for p in view["top_pairs"]}), 1)

    def test_the_top_list_is_pruned_while_collecting(self):
        import random as rnd
        rng = rnd.Random(7)
        top = similarity.TopPairs(5)
        pairs = []
        for number in range(1000):
            shared = rng.randrange(1, 50)
            pair = similarity.Pair(similarity._pair_key(shared, "s%04d.py" % number, "r", "x.py"), None, "r", None, shared, 0.0, None)
            pairs.append(pair)
            top.add(pair)
            self.assertLessEqual(len(top.items), 8 * 5 + 1)
        self.assertEqual(top.best(), sorted(pairs, key=lambda item: item.key)[:5])
        self.assertEqual(len(top.best()), 5)

    def test_every_flagged_pair_is_listed_even_beyond_25(self):
        subjects = [fake_file("s%02d.py" % n, range(1000 * n, 1000 * n + 40)) for n in range(30)]
        refs = {"r": [fake_file("r%02d.py" % n, range(1000 * n, 1000 * n + 40)) for n in range(30)]}
        view = compare("exact", subjects, refs)
        self.assertEqual(len(view["pairs_flagged"]), 30)
        self.assertEqual(len(view["top_pairs"]), 25)

    def test_the_25_are_the_highest_shared_across_all_references(self):
        subject = fake_file("s.py", range(2000))
        refs = {
            "a": [fake_file("a%02d.py" % n, range(100 * n, 100 * n + n + 1)) for n in range(20)],
            "b": [fake_file("b%02d.py" % n, range(1000 + 10 * n, 1000 + 10 * n + 3 + n)) for n in range(20)],
        }
        view = compare("exact", [subject], refs)
        expected = sorted([n + 1 for n in range(20)] + [3 + n for n in range(20)], reverse=True)[:25]
        self.assertEqual([p["shared"] for p in view["top_pairs"]], expected)
        self.assertEqual({p["reference"] for p in view["top_pairs"]}, {"a", "b"})


class PerSubjectMaxTests(unittest.TestCase):
    def test_threshold_is_five_percent_of_the_filtered_set(self):
        low = fake_file("low.py", range(0, 100))
        edge = fake_file("edge.py", range(1000, 1100))
        below = fake_file("below.py", range(2000, 2100))
        reference = fake_file("r.py", list(range(0, 4)) + list(range(1000, 1005)) + list(range(2000, 2004)))
        view = compare("exact", [low, edge, below], {"r": [reference]})
        self.assertEqual(sorted(view["per_subject_max"]), ["edge.py"])
        self.assertEqual(view["per_subject_max"]["edge.py"], {"containment": 0.05, "reference": "r"})

    def test_highest_containment_and_its_reference_name(self):
        subject = fake_file("s.py", range(100))
        refs = {"a": [fake_file("1.py", range(10))], "b": [fake_file("2.py", range(60)), fake_file("3.py", range(25))],
                "c": [fake_file("4.py", range(60))]}
        view = compare("exact", [subject], refs)
        self.assertEqual(view["per_subject_max"], {"s.py": {"containment": 0.6, "reference": "b"}})

    def test_equal_containment_goes_to_the_reference_name_before_the_reference_path(self):
        subject = fake_file("s.py", range(100))
        refs = {"c": [fake_file("1.py", range(60))], "b": [fake_file("9.py", range(60))]}
        view = compare("exact", [subject], refs)
        self.assertEqual(view["per_subject_max"], {"s.py": {"containment": 0.6, "reference": "b"}})

    def test_the_containment_is_rounded_to_four_decimals(self):
        view = compare("exact", [fake_file("s.py", range(111))], {"r": [fake_file("1.py", range(37))]})
        self.assertEqual(view["per_subject_max"], {"s.py": {"containment": 0.3333, "reference": "r"}})

    def test_per_subject_max_includes_unflagged_pairs(self):
        subject = fake_file("s.py", range(100))
        view = compare("exact", [subject], {"r": [fake_file("1.py", range(12))]})
        self.assertEqual(view["pairs_flagged"], [])
        self.assertEqual(view["per_subject_max"], {"s.py": {"containment": 0.12, "reference": "r"}})

    def test_keys_are_listed_for_every_qualifying_subject_file(self):
        subjects = [fake_file("a.py", range(100)), fake_file("b.py", range(500, 600))]
        refs = {"r": [fake_file("1.py", list(range(10)) + list(range(500, 520)))]}
        view = compare("exact", subjects, refs)
        self.assertEqual(view["per_subject_max"], {"a.py": {"containment": 0.1, "reference": "r"},
                                                   "b.py": {"containment": 0.2, "reference": "r"}})


class SpanTests(unittest.TestCase):
    def test_merge_joins_overlapping_and_touching_spans_but_not_gaps(self):
        self.assertEqual(similarity.merge_spans([(5, 7), (1, 3), (4, 4), (10, 12), (11, 11)]), [(1, 7), (10, 12)])
        self.assertEqual(similarity.merge_spans([(1, 2), (4, 5)]), [(1, 2), (4, 5)])
        self.assertEqual(similarity.merge_spans([(1, 9), (2, 3)]), [(1, 9)])
        self.assertEqual(similarity.merge_spans([]), [])

    def test_the_five_largest_are_kept_largest_first_and_ties_by_first_line(self):
        spans = [(1, 1), (10, 12), (20, 29), (40, 40), (50, 54), (60, 60), (70, 73), (80, 80)]
        self.assertEqual(similarity.largest_spans(spans), [[20, 29], [50, 54], [70, 73], [10, 12], [1, 1]])

    def test_fewer_than_five_spans_are_all_kept(self):
        self.assertEqual(similarity.largest_spans([(3, 4)]), [[3, 4]])

    def test_spans_come_only_from_fingerprints_of_shared_hashes(self):
        prints = similarity.Prints(frozenset([1, 2, 3]), [(1, 1, 2), (2, 10, 11), (3, 30, 30)])
        subject = similarity.SimFile("s.py", 10, 10, {"exact": prints, "normalized": prints})
        other = similarity.Prints(frozenset([1, 3, 9]), [(1, 5, 6), (3, 7, 7), (9, 8, 8)])
        reference = similarity.SimFile("r.py", 10, 10, {"exact": other, "normalized": other})
        view = compare("exact", [subject], {"r": [reference]})
        top = view["top_pairs"][0]
        self.assertEqual((top["subject_spans"], top["reference_spans"]), ([[1, 2], [30, 30]], [[5, 7]]))


class ViewResultShapeTests(World):
    def test_keys_and_the_two_views(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 40, "sh")))
        self.put("r.py", text_of(code_lines(random.Random(7), 40, "sh")), ref="r")
        result = self.result()
        self.assertEqual(sorted(result), ["exact", "normalized"])
        for view in result.values():
            self.assertEqual(sorted(view), ["common_dropped", "pairs_flagged", "parameters", "per_subject_max",
                                            "references", "subject", "top_pairs"])
            self.assertEqual(sorted(view["subject"]), ["files", "skipped", "tokens"])
            self.assertEqual(sorted(view["references"]["r"]), ["bytes", "files", "skipped", "tokens"])
            self.assertEqual(sorted(view["common_dropped"]), ["references", "subject"])
            self.assertEqual(sorted(view["top_pairs"][0]),
                             ["containment", "flagged", "reference", "reference_path", "reference_spans", "shared",
                              "subject", "subject_spans"])

    def test_references_are_sorted_by_name_and_listed_even_when_empty(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 40, "sh")))
        self.reference("zeta")
        self.reference("alpha")
        view = self.view()
        self.assertEqual(list(view["references"]), ["alpha", "zeta"])
        self.assertEqual(view["references"]["alpha"], {"files": 0, "tokens": 0, "bytes": 0,
                                                       "skipped": similarity.empty_skips()})
        self.assertEqual(view["common_dropped"]["references"], {"alpha": 0, "zeta": 0})

    def test_token_counts_are_the_same_in_both_views(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 40, "tc")))
        self.put("a.md", text_of(prose_lines(random.Random(7), 40)))
        result = self.result()
        self.assertEqual(result["exact"]["subject"]["tokens"], result["normalized"]["subject"]["tokens"])
        self.assertGreater(result["exact"]["subject"]["tokens"], 700)

    def test_containment_is_rounded_to_four_decimals(self):
        view = shared_case("exact", 37, 111)
        self.assertEqual(view["top_pairs"][0]["containment"], round(37 / 111, 4))
        self.assertEqual(view["top_pairs"][0]["containment"], 0.3333)

    def test_references_given_in_any_order_come_out_sorted_by_name(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 40, "so")))
        for name in ("zeta", "alpha", "mid"):
            self.put("f.py", text_of(code_lines(random.Random(7), 40, "so")), ref=name)
        pairs = [("zeta", self.refs["zeta"]), ("alpha", self.refs["alpha"]), ("mid", self.refs["mid"])]
        result = similarity.build_result(self.subject, pairs)
        for view in result.values():
            self.assertEqual(list(view["references"]), ["alpha", "mid", "zeta"])
            self.assertEqual(list(view["common_dropped"]["references"]), ["alpha", "mid", "zeta"])
            self.assertEqual([p["reference"] for p in view["pairs_flagged"]], ["alpha", "mid", "zeta"])
        self.assertEqual(result, similarity.build_result(self.subject, list(reversed(pairs))))

    def test_results_are_identical_on_a_second_run(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 60, "dt")))
        self.put("r.py", text_of(code_lines(random.Random(7), 60, "dt")), ref="r")
        self.assertEqual(self.result(), self.result())


if __name__ == "__main__":
    unittest.main()
