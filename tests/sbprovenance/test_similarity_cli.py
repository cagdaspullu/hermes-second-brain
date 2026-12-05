"""similarity through the command line: envelope (3.1), exit codes (3.2), refusals and read-only guarantees (3.3).

All text is invented at run time (seeded generator); the trees are built in temporary directories.
"""

import hashlib
import json
import os
import random
import re
import sys
import time
import unittest
from unittest import mock

from sb_provenance import cli, limits, output, similarity
from sbprovenance import PROVENANCE_DIR
from sbprovenance import test_py_subset as subset
from sbprovenance import test_similarity_pairs as support
from sbprovenance import test_static_rules as static
from sbprovenance.test_textscan_rules import run_cli
from sbprovenance.tree_support import listing, snapshot, td_digest_gnu, write

LINE = re.compile(r"^(similarity\.json|similarity\.md) ([0-9a-f]{64}) (\d+)$")
ENVELOPE_KEYS = ["command", "content_digest", "environment", "inputs", "limits", "result", "schema", "tool_version"]
VIEW_KEYS = ["common_dropped", "pairs_flagged", "parameters", "per_subject_max", "references", "subject", "top_pairs"]
code_lines, text_of = support.code_lines, support.text_of


class CliWorld(support.World):
    def reset(self):
        super().reset()
        self.out = os.path.join(self.base, "out")

    def argv(self, out=None, subject=None, refs=None):
        refs = sorted(self.refs.items()) if refs is None else refs
        argv = ["similarity", "--subject", self.subject if subject is None else subject]
        for name, path in refs:
            argv += ["--reference", "%s=%s" % (name, path)]
        return argv + ["--out", self.out if out is None else out]

    def invoke(self, **kwargs):
        return run_cli(*self.argv(**kwargs))

    def invoke_ok(self, **kwargs):
        code, stdout, stderr = self.invoke(**kwargs)
        self.assertEqual((code, stderr), (0, ""))
        return stdout

    def read(self, name, out=None):
        with open(os.path.join(out or self.out, name), "rb") as handle:
            return handle.read()

    def load(self, out=None):
        return json.loads(self.read("similarity.json", out).decode("ascii"))

    def refuse(self, expected_in_message=None, **kwargs):
        """Run, expect exit 3 with the message, and prove that the output path is exactly as it was before."""
        target = kwargs.get("out") or self.out
        before = listing(target)
        code, stdout, stderr = self.invoke(**kwargs)
        self.assertEqual((code, stdout), (3, ""))
        self.assertTrue(stderr.startswith("sb_provenance: refused: "), stderr)
        if expected_in_message:
            self.assertIn(expected_in_message, stderr)
        self.assertEqual(listing(target), before, "nothing may be written")

    def standard_trees(self):
        body = text_of(code_lines(random.Random(7), 80, "cl"))
        self.put("pkg/mod.py", body)
        self.put("copy/mod.py", body, ref="alpha")
        self.put("other.py", text_of(code_lines(random.Random(8), 60, "ot")), ref="beta")


class RegistrationTests(unittest.TestCase):
    def test_the_command_is_registered_in_the_dispatch_table(self):
        self.assertIs(cli.HANDLERS["similarity"], similarity.run)
        self.assertEqual(cli.COMMAND_USAGE["similarity"],
                         "similarity --subject ROOT --reference NAME=DIR [--reference NAME=DIR ...] --out DIR")

    def test_the_new_module_obeys_the_static_safety_rules_and_the_python_subset(self):
        path = os.path.join(PROVENANCE_DIR, "sb_provenance", "similarity.py")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        self.assertEqual(static.scan_source(source, "similarity.py"), [])
        self.assertEqual(subset.offences(source), [])
        self.assertIn(os.path.join("sb_provenance", "similarity.py"), static.provenance_sources())

    def test_the_module_does_not_write_and_does_not_import_network_or_process_modules(self):
        path = os.path.join(PROVENANCE_DIR, "sb_provenance", "similarity.py")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        self.assertEqual([x for x in static.scan_source(source, "similarity.py") if "outside" in x], [])
        for module in static.FORBIDDEN_MODULES:
            self.assertIsNone(re.search(r"^\s*(?:import|from)\s+%s\b" % module, source, re.M), module)


class OutputTests(CliWorld):
    def test_stdout_lists_the_two_files_with_their_hash_and_size_and_stderr_is_empty(self):
        self.standard_trees()
        code, stdout, stderr = self.invoke()
        self.assertEqual((code, stderr), (0, ""))
        lines = stdout.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(LINE.match(line) for line in lines), lines)
        self.assertEqual(sorted(listing(self.out)), ["similarity.json", "similarity.md"])
        for line in lines:
            name, sha, size = line.split(" ")
            data = self.read(name)
            self.assertEqual((hashlib.sha256(data).hexdigest(), str(len(data))), (sha, size))

    def test_envelope_shape_limits_and_digest_rule(self):
        self.standard_trees()
        self.invoke_ok()
        text = self.read("similarity.json").decode("ascii")
        envelope = json.loads(text)
        self.assertEqual(text, json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=True) + "\n")
        self.assertEqual(sorted(envelope), ENVELOPE_KEYS)
        self.assertEqual((envelope["schema"], envelope["command"], envelope["tool_version"]),
                         ("sb-provenance/1", "similarity", "1"))
        self.assertEqual(envelope["limits"],
                         [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR, limits.LIM_SIMILARITY])
        subset_text = json.dumps({k: v for k, v in envelope.items() if k not in ("environment", "content_digest")},
                                 sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self.assertEqual(envelope["content_digest"], hashlib.sha256(subset_text.encode("ascii")).hexdigest())
        self.assertEqual(sorted(envelope["environment"]), ["interpreter"])
        self.assertEqual(sorted(envelope["result"]), ["exact", "normalized"])
        for view in envelope["result"].values():
            self.assertEqual(sorted(view), VIEW_KEYS)

    def test_inputs_hold_labels_only(self):
        self.standard_trees()
        self.invoke_ok()
        envelope = self.load()
        self.assertEqual(envelope["inputs"], {"references": ["alpha", "beta"], "subject": "subject"})
        everything = self.read("similarity.json").decode("ascii") + self.read("similarity.md").decode("ascii")
        self.assertNotIn(self.base, everything)
        self.assertNotIn(os.path.dirname(self.base), everything)

    def test_markdown_is_rendered_from_the_json_only_and_shows_digest_and_limits_first(self):
        self.standard_trees()
        self.invoke_ok()
        envelope = self.load()
        markdown = self.read("similarity.md").decode("ascii")
        self.assertEqual(markdown, output.render_markdown(envelope))
        head = markdown.splitlines()[:12]
        self.assertTrue(any(envelope["content_digest"] in line for line in head))
        for sentence in envelope["limits"]:
            self.assertIn(sentence, markdown)
        self.assertLess(markdown.index(limits.LIM_SIMILARITY), markdown.index("## Result"))

    def test_the_positive_control_a_copied_file_is_flagged_in_both_views_with_containment_one(self):
        self.standard_trees()
        self.invoke_ok()
        result = self.load()["result"]
        for view in ("exact", "normalized"):
            flagged = [(p["subject"], p["reference"], p["reference_path"], p["containment"])
                       for p in result[view]["pairs_flagged"]]
            self.assertEqual(flagged, [("pkg/mod.py", "alpha", "copy/mod.py", 1.0)], view)

    def test_two_runs_give_byte_identical_files_and_the_reference_order_does_not_matter(self):
        self.standard_trees()
        first = self.invoke_ok()
        out_two = os.path.join(self.base, "out2")
        out_three = os.path.join(self.base, "out3")
        second = self.invoke_ok(out=out_two)
        third = self.invoke_ok(out=out_three, refs=list(reversed(sorted(self.refs.items()))))
        self.assertEqual(first, second)
        self.assertEqual(first, third)
        for name in ("similarity.json", "similarity.md"):
            self.assertEqual(self.read(name), self.read(name, out_two))
            self.assertEqual(self.read(name), self.read(name, out_three))

    def test_the_output_directory_may_exist_when_it_is_empty(self):
        self.standard_trees()
        os.makedirs(self.out)
        self.invoke_ok()
        self.assertEqual(sorted(listing(self.out)), ["similarity.json", "similarity.md"])


class NoReferenceTextTests(CliWorld):
    MARKERS = ("zqmarkerone", "zqmarkertwo", "zqmarkerthree")

    def test_no_text_of_a_reference_file_appears_in_json_or_markdown(self):
        rng = random.Random(7)
        shared = code_lines(rng, 50, "shr")
        own = ["%s_%s = '%s'" % (marker, marker, marker + "value") for marker in self.MARKERS] * 3
        reference_text = text_of(own + shared + ["# " + " ".join(m.upper() for m in self.MARKERS)])
        self.put("subject_only.py", text_of(code_lines(rng, 20, "so") + shared))
        self.put("lib/ref_file.py", reference_text, ref="r")
        self.put("notes.md", "the " + " ".join(self.MARKERS) + " words in a doc " * 10 + "\n", ref="r")
        self.invoke_ok()
        written = (self.read("similarity.json") + self.read("similarity.md")).decode("ascii").lower()
        for marker in self.MARKERS:
            self.assertNotIn(marker, written)
        # not a single token of the reference file (shared tokens included) is printed either
        tokens = {t for t in similarity.tokenize_code(reference_text).tokens if len(t) >= 8}
        self.assertTrue(tokens)
        for token in tokens:
            self.assertNotIn(token.lower(), written)
        result = self.load()["result"]["exact"]
        self.assertTrue(result["pairs_flagged"])
        for entry in result["pairs_flagged"]:
            self.assertEqual(sorted(entry), ["containment", "flagged", "reference", "reference_path",
                                             "reference_spans", "shared", "subject", "subject_spans"])
            self.assertEqual(entry["reference_path"], "lib/ref_file.py")


class RefusalTests(CliWorld):
    def setUp(self):
        super().setUp()
        self.standard_trees()

    def test_reference_inside_the_subject(self):
        inner = os.path.join(self.subject, "vendored")
        os.makedirs(inner)
        self.refuse("overlaps the subject", refs=[("inner", inner)])

    def test_reference_inside_the_subject_the_whole_repository_case(self):
        self.refuse("overlaps the subject", subject=self.base, refs=[("src", self.refs["alpha"])])

    def test_subject_inside_a_reference(self):
        self.refuse("overlaps the subject", refs=[("outer", self.base)])

    def test_reference_equal_to_the_subject(self):
        self.refuse("overlaps the subject", refs=[("same", self.subject)])

    def test_reference_equal_to_the_subject_through_a_trailing_slash_or_dot_segments(self):
        self.refuse("overlaps the subject", refs=[("same", self.subject + "/")])
        self.refuse("overlaps the subject", refs=[("same", self.subject + "/../subject")])

    def test_duplicate_reference_name(self):
        self.refuse("used twice", refs=[("dup", self.refs["alpha"]), ("dup", self.refs["beta"])])

    def test_bad_reference_names(self):
        for name in ("bad name", "a/b", "", "caf\u00e9", "x;y"):
            self.refuse("must match", refs=[(name, self.refs["alpha"])])

    def test_reference_spec_without_a_name(self):
        code, stdout, stderr = run_cli("similarity", "--subject", self.subject, "--reference", self.refs["alpha"],
                                       "--out", self.out)
        self.assertEqual((code, stdout), (3, ""))
        self.assertIn("not NAME=DIR", stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_reference_that_is_missing_a_file_or_a_symlink(self):
        missing = os.path.join(self.base, "nowhere")
        self.refuse("cannot be examined", refs=[("gone", missing)])
        afile = os.path.join(self.base, "afile.txt")
        write(self.base, "afile.txt", b"x")
        self.refuse("not a directory", refs=[("file", afile)])
        link = os.path.join(self.base, "linkref")
        os.symlink(self.refs["alpha"], link)
        self.refuse("is a symlink", refs=[("link", link)])

    def test_subject_that_is_missing_a_file_or_a_symlink(self):
        self.refuse("cannot be examined", subject=os.path.join(self.base, "nowhere"))
        link = os.path.join(self.base, "linksubject")
        os.symlink(self.subject, link)
        self.refuse("is a symlink", subject=link)
        self.refuse("not a directory", subject=write(self.base, "afile.txt", b"x"))

    def test_out_inside_the_subject_or_a_reference_or_equal_to_one(self):
        self.refuse("inside an input root", out=os.path.join(self.subject, "out"))
        self.refuse("inside an input root", out=os.path.join(self.refs["alpha"], "out"))
        self.refuse("inside an input root", out=self.subject)
        self.refuse("inside an input root", out=self.refs["beta"])

    def test_out_that_contains_an_input_root(self):
        self.refuse("contains an input root", out=self.base)

    def test_out_that_exists_and_is_not_empty_or_not_a_directory(self):
        os.makedirs(self.out)
        write(self.out, "keep.txt", b"x")
        self.refuse("not empty")
        self.assertEqual(listing(self.out), ["keep.txt"])
        other = os.path.join(self.base, "afile")
        write(self.base, "afile", b"x")
        self.refuse("not a directory", out=other)

    def test_out_whose_parent_is_missing(self):
        self.refuse("parent", out=os.path.join(self.base, "no", "such", "out"))

    def test_out_through_a_symlink_into_an_input_is_refused(self):
        link = os.path.join(self.base, "outlink")
        os.symlink(self.refs["alpha"], link)
        self.refuse("inside an input root", out=os.path.join(link, "x"))

    def test_the_trees_are_untouched_after_every_refusal(self):
        before = [snapshot(self.subject), snapshot(self.refs["alpha"]), snapshot(self.refs["beta"])]
        run_cli(*self.argv(refs=[("same", self.subject)]))
        run_cli(*self.argv(out=os.path.join(self.subject, "out")))
        self.assertEqual(before, [snapshot(self.subject), snapshot(self.refs["alpha"]), snapshot(self.refs["beta"])])


class UsageTests(CliWorld):
    def test_missing_reference_is_a_usage_error(self):
        code, stdout, stderr = run_cli("similarity", "--subject", self.subject, "--out", self.out)
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("--reference", stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_missing_subject_or_out_is_a_usage_error(self):
        self.put("a.py", "x\n")
        ref = self.reference("r")
        self.assertEqual(run_cli("similarity", "--reference", "r=" + ref, "--out", self.out)[0], 2)
        self.assertEqual(run_cli("similarity", "--subject", self.subject, "--reference", "r=" + ref)[0], 2)

    def test_the_reference_flag_can_be_repeated_and_an_empty_reference_tree_is_allowed(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 40, "up")))
        self.reference("one")
        self.reference("two")
        self.invoke_ok()
        result = self.load()["result"]["exact"]
        self.assertEqual(sorted(result["references"]), ["one", "two"])
        self.assertEqual((result["pairs_flagged"], result["top_pairs"], result["per_subject_max"]), ([], [], {}))

    def test_an_internal_error_gives_exit_one_and_leaves_nothing_behind(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 40, "ie")))
        self.reference("r")
        with mock.patch.object(similarity, "build_envelope", side_effect=RuntimeError("boom")):
            code, stdout, stderr = self.invoke()
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("unexpected internal error", stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_a_write_failure_leaves_no_partial_file(self):
        self.put("a.py", text_of(code_lines(random.Random(7), 40, "wf")))
        self.reference("r")
        os.makedirs(self.out)
        with mock.patch.object(output.os, "replace", side_effect=OSError(28, "no space")):
            code, stdout, stderr = self.invoke()
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(listing(self.out), [])


class ReadOnlyTests(CliWorld):
    def test_subject_and_references_are_byte_for_byte_unchanged_after_a_run(self):
        self.standard_trees()
        os.symlink("pkg", os.path.join(self.subject, "alias"))
        self.put("node_modules/x.py", "x = 1\n")
        self.put("notes.md", "words " * 100)
        roots = [self.subject] + [self.refs[n] for n in sorted(self.refs)]
        before_snapshots = [snapshot(root) for root in roots]
        before_digests = [td_digest_gnu(root) for root in roots]
        self.invoke_ok()
        self.assertEqual(before_snapshots, [snapshot(root) for root in roots])
        self.assertEqual(before_digests, [td_digest_gnu(root) for root in roots])  # None twice when GNU tools are missing

    def test_no_subprocess_or_network_is_used_by_a_run(self):
        self.standard_trees()
        import subprocess
        import socket
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("subprocess")), \
                mock.patch.object(socket, "socket", side_effect=AssertionError("network")):
            self.invoke_ok()


class PerformanceTests(CliWorld):
    def test_150_files_of_200_lines_against_two_references_of_150_files(self):
        rng = random.Random(7)
        names = ["d%d/m%03d.py" % (n % 5, n) for n in range(150)]
        verbatim = renamed = 0
        for number, name in enumerate(names):
            lines = code_lines(rng, 200, "pf", 6, 10)
            self.put(name, text_of(lines))
            if number % 10 == 0:
                self.put(name, text_of(lines), ref="one")
                verbatim += 1
            if number % 7 == 0:
                self.put("x/" + name, text_of([support.rename(line) for line in lines]), ref="two")
                renamed += 1
        for number in range(150 - verbatim):
            self.put("fill/f%03d.py" % number, text_of(code_lines(rng, 200, "o1", 6, 10)), ref="one")
        for number in range(150 - renamed):
            self.put("fill/g%03d.py" % number, text_of(code_lines(rng, 200, "o2", 6, 10)), ref="two")
        self.assertEqual((verbatim, renamed), (15, 22))
        started = time.perf_counter()
        self.invoke_ok()
        elapsed = time.perf_counter() - started
        sys.stderr.write("similarity performance: 150 subject files x 200 lines vs 2 references: %.2f s\n" % elapsed)
        self.assertLess(elapsed, 20.0)
        result = self.load()["result"]
        self.assertEqual(result["exact"]["subject"]["files"], 150)
        self.assertEqual(len(result["exact"]["pairs_flagged"]), 15)         # 15 verbatim copies in reference "one"
        self.assertEqual(len(result["normalized"]["pairs_flagged"]), 15 + 22)  # + 22 renamed copies in "two"


if __name__ == "__main__":
    unittest.main()
