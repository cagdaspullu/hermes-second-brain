"""Output envelope (contract 3.1): keys, content_digest, canonical JSON, markdown derived from the JSON only."""

import hashlib
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

from sb_provenance import limits, output

INPUTS = {"root": "tree"}
RESULT = {"b": [1, 2], "a": {"z": "caf\u00e9", "y": None}, "n": 3}


def make(command="manifest", environment=None):
    return output.build_envelope(command, INPUTS, RESULT, environment=environment)


class EnvelopeTests(unittest.TestCase):
    def test_top_level_keys_exactly(self):
        envelope = make()
        self.assertEqual(
            sorted(envelope),
            ["command", "content_digest", "environment", "inputs", "limits", "result", "schema", "tool_version"],
        )
        self.assertEqual(sorted(output.ENVELOPE_KEYS), sorted(envelope))

    def test_fixed_values(self):
        envelope = make()
        self.assertEqual(envelope["schema"], "sb-provenance/1")
        self.assertEqual(envelope["tool_version"], "1")
        self.assertEqual(envelope["command"], "manifest")
        self.assertEqual(envelope["inputs"], INPUTS)
        self.assertEqual(envelope["result"], RESULT)

    def test_limits_are_the_three_sentences_in_order(self):
        self.assertEqual(make()["limits"], [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR])

    def test_limits_for_other_commands(self):
        base = [limits.LIM_NO_PROOF, limits.LIM_NOT_LEGAL, limits.LIM_INDICATOR]
        self.assertEqual(limits.limits_for("similarity"), base + [limits.LIM_SIMILARITY])
        self.assertEqual(limits.limits_for("sample"), base + [limits.LIM_SAMPLE])
        for name in ("manifest", "inventory", "textscan"):
            self.assertEqual(limits.limits_for(name), base)

    def test_environment_is_interpreter_triple_as_text(self):
        env = make()["environment"]
        triple = "%d.%d.%d" % sys.version_info[:3]
        self.assertEqual(env, {"interpreter": {"implementation": sys.implementation.name, "version": triple}})

    def test_environment_can_be_extended_by_the_command(self):
        env = make(environment={"extra": ["x"]})["environment"]
        self.assertEqual(env["extra"], ["x"])
        self.assertIn("interpreter", env)

    def test_content_digest_rule(self):
        envelope = make()
        subset = {k: v for k, v in envelope.items() if k not in ("environment", "content_digest")}
        text = json.dumps(subset, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self.assertEqual(envelope["content_digest"], hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertRegex(envelope["content_digest"], r"^[0-9a-f]{64}$")
        self.assertEqual(output.compute_content_digest(envelope), envelope["content_digest"])

    def test_digest_ignores_environment_but_sees_everything_else(self):
        base = make()
        other_env = make(environment={"interpreter": {"implementation": "other", "version": "9.9.9"}})
        self.assertEqual(base["content_digest"], other_env["content_digest"])
        changed_result = output.build_envelope("manifest", INPUTS, dict(RESULT, n=4))
        changed_inputs = output.build_envelope("manifest", {"root": "tree2"}, RESULT)
        changed_command = output.build_envelope("inventory", INPUTS, RESULT)
        for other in (changed_result, changed_inputs, changed_command):
            self.assertNotEqual(base["content_digest"], other["content_digest"])
        tampered = dict(base, limits=base["limits"][:2])
        self.assertNotEqual(output.compute_content_digest(tampered), base["content_digest"])
        for key in ("schema", "tool_version"):
            self.assertNotEqual(output.compute_content_digest(dict(base, **{key: "x"})), base["content_digest"])

    def test_no_absolute_path_in_the_envelope_helpers(self):
        with self.assertRaises(ValueError):
            output.build_envelope("manifest", {"root": "/etc/x"}, RESULT)
        with self.assertRaises(ValueError):
            output.build_envelope("manifest", {"root": "a\\b"}, RESULT)
        with self.assertRaises(ValueError):
            output.build_envelope("manifest", {"nested": ["C:\\Users"]}, RESULT)


class CanonicalJsonTests(unittest.TestCase):
    def test_exact_recipe(self):
        envelope = make()
        text = output.canonical_json(envelope)
        self.assertEqual(text, json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=True) + "\n")
        self.assertTrue(text.endswith("}\n"))
        self.assertFalse(text.endswith("\n\n"))

    def test_ascii_only_and_escaped(self):
        text = output.canonical_json({"k": "caf\u00e9 \U0001f600"})
        self.assertTrue(text.isascii())
        self.assertIn("\\u00e9", text)
        self.assertIn("\\ud83d\\ude00", text)

    def test_keys_sorted_and_round_trip(self):
        envelope = make()
        text = output.canonical_json(envelope)
        self.assertEqual(json.loads(text), envelope)
        self.assertLess(text.index('"a"'), text.index('"b"'))


class MarkdownTests(unittest.TestCase):
    def test_header_digest_and_limits_come_first(self):
        envelope = make()
        md = output.render_markdown(envelope)
        self.assertTrue(md.startswith("# sb-provenance manifest\n"))
        result_at = md.index("## Result")
        self.assertLess(md.index(envelope["content_digest"]), result_at)
        for sentence in envelope["limits"]:
            self.assertLess(md.index(sentence), result_at)
        self.assertTrue(md.endswith("\n"))
        self.assertFalse(md.endswith("\n\n"))

    def test_rendered_from_the_json_only(self):
        envelope = make()
        reloaded = json.loads(output.canonical_json(envelope))
        self.assertEqual(output.render_markdown(reloaded), output.render_markdown(envelope))
        self.assertEqual(output.render_markdown(envelope), output.render_markdown(envelope))

    def test_markdown_changes_when_the_json_changes(self):
        other = output.build_envelope("manifest", INPUTS, dict(RESULT, n=4))
        self.assertNotEqual(output.render_markdown(make()), output.render_markdown(other))

    def test_markdown_does_not_read_clock_environment_or_files(self):
        envelope = make()
        with mock.patch.dict(os.environ, {"HOME": "/home/someone", "USER": "someone"}):
            first = output.render_markdown(envelope)
        with mock.patch.dict(os.environ, {"HOME": "/home/other", "USER": "other"}), mock.patch("time.time", return_value=1):
            second = output.render_markdown(envelope)
        self.assertEqual(first, second)
        self.assertNotIn("someone", first)

    def test_long_lists_are_cut_in_markdown_but_counted(self):
        envelope = output.build_envelope("manifest", INPUTS, {"files": ["f%03d" % i for i in range(120)]})
        md = output.render_markdown(envelope)
        self.assertIn("f000", md)
        self.assertNotIn("f119", md)
        self.assertRegex(md, r"95 more items? in the JSON file")

    def test_markdown_header_is_ascii_even_for_non_ascii_header_fields(self):
        envelope = dict(make(), command="caf\u00e9", limits=["caf\u00e9 sentence"])
        md = output.render_markdown(envelope)
        self.assertTrue(md.isascii())
        self.assertIn("caf\\xe9", md)

    def test_markdown_is_ascii_safe_for_odd_text(self):
        envelope = output.build_envelope("manifest", INPUTS, {"x": ["```", "caf\u00e9", "line\nbreak"]})
        md = output.render_markdown(envelope)
        self.assertTrue(md.isascii())
        self.assertEqual(md.count("```json"), md.count("\n```\n"))


class WriteOutputsTests(unittest.TestCase):
    def test_writes_two_files_and_returns_lines(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "out")
            os.mkdir(out)
            envelope = make()
            lines = output.write_outputs(out, "manifest", envelope)
            self.assertEqual(sorted(os.listdir(out)), ["manifest.json", "manifest.md"])
            self.assertEqual([entry.name for entry in lines], ["manifest.json", "manifest.md"])
            for entry in lines:
                with open(os.path.join(out, entry.name), "rb") as handle:
                    data = handle.read()
                self.assertEqual((entry.sha256, entry.size), (hashlib.sha256(data).hexdigest(), len(data)))
                self.assertEqual(output.format_line(entry), "%s %s %d" % (entry.name, entry.sha256, entry.size))
            with open(os.path.join(out, "manifest.json"), encoding="ascii") as handle:
                self.assertEqual(handle.read(), output.canonical_json(envelope))
            with open(os.path.join(out, "manifest.md"), encoding="ascii") as handle:
                self.assertEqual(handle.read(), output.render_markdown(envelope))

    def test_creates_a_missing_out_directory(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "fresh")
            output.write_outputs(out, "manifest", make())
            self.assertEqual(sorted(os.listdir(out)), ["manifest.json", "manifest.md"])

    def test_failure_before_the_renames_leaves_nothing_and_removes_a_created_directory(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "fresh")
            with mock.patch.object(output, "render_markdown", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    output.write_outputs(out, "manifest", make())
            self.assertFalse(os.path.exists(out))

    def test_failure_at_the_first_rename_removes_the_directory_this_call_created(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "fresh")
            with mock.patch.object(output.os, "replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    output.write_outputs(out, "manifest", make())
            self.assertFalse(os.path.exists(out))
            self.assertEqual(os.listdir(base), [])

    def test_failure_while_writing_the_second_temporary_file_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "out")
            os.mkdir(out)
            real = os.fsync
            calls = []

            def flaky(fd):
                calls.append(fd)
                if len(calls) == 2:
                    raise OSError("io error")
                return real(fd)

            with mock.patch.object(output.os, "fsync", side_effect=flaky):
                with self.assertRaises(OSError):
                    output.write_outputs(out, "manifest", make())
            self.assertEqual(os.listdir(out), [])

    def test_failure_on_the_second_rename_leaves_an_empty_pre_existing_directory(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "out")
            os.mkdir(out)
            real = os.replace
            calls = []

            def flaky(src, dst):
                calls.append((os.path.dirname(src), os.path.dirname(dst)))
                if len(calls) == 2:
                    raise OSError("disk full")
                return real(src, dst)

            with mock.patch.object(output.os, "replace", side_effect=flaky):
                with self.assertRaises(OSError):
                    output.write_outputs(out, "manifest", make())
            self.assertEqual(os.listdir(out), [])
            self.assertEqual(len(calls), 2)
            for src_dir, dst_dir in calls:
                self.assertEqual(src_dir, out)  # temporary names live inside --out ...
                self.assertEqual(dst_dir, out)  # ... so the rename stays on one file system

    def test_temporary_names_are_not_the_final_names_and_do_not_survive(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "out")
            os.mkdir(out)
            seen = []
            real = os.replace

            def spy(src, dst):
                seen.append(os.path.basename(src))
                return real(src, dst)

            with mock.patch.object(output.os, "replace", side_effect=spy):
                output.write_outputs(out, "manifest", make())
            self.assertEqual(len(seen), 2)
            self.assertFalse(set(seen) & {"manifest.json", "manifest.md"})
            self.assertEqual(sorted(os.listdir(out)), ["manifest.json", "manifest.md"])

    def test_files_are_not_world_writable(self):
        with tempfile.TemporaryDirectory() as base:
            out = os.path.join(base, "out")
            output.write_outputs(out, "manifest", make())
            for name in os.listdir(out):
                self.assertEqual(os.stat(os.path.join(out, name)).st_mode & 0o777, 0o644)

    def test_line_format_regex(self):
        line = output.format_line(output.OutputLine("manifest.json", "0" * 64, 12))
        self.assertTrue(re.fullmatch(r"manifest\.json [0-9a-f]{64} \d+", line))


if __name__ == "__main__":
    unittest.main()
