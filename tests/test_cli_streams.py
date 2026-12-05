import contextlib
import io
import json
import unittest

from cli_harness import CliWorkspace
from hermes_second_brain.cli import main
from hermes_second_brain.doctor import CheckResult

TURKISH = "ışık"


def ascii_stream():
    raw = io.BytesIO()
    return raw, io.TextIOWrapper(raw, encoding="ascii", errors="strict", write_through=True)


class StreamEncodingTest(CliWorkspace):
    def run_with_ascii_streams(self, argv, checks):
        raw_out, text_out = ascii_stream()
        raw_err, text_err = ascii_stream()
        with contextlib.redirect_stdout(text_out), contextlib.redirect_stderr(text_err):
            exit_code = main(argv, checks=checks, environment=self.environment)
        return exit_code, raw_out.getvalue(), raw_err.getvalue()

    def test_text_mode_never_crashes_on_characters_the_locale_cannot_encode(self):
        checks = [lambda: CheckResult("fts5", True, TURKISH)]

        exit_code, stdout, stderr = self.run_with_ascii_streams(["doctor"], checks)

        self.assertEqual(exit_code, 0)
        self.assertEqual(stdout, b"ok    fts5: \\u0131\\u015f\\u0131k\n")
        self.assertEqual(stderr, b"config: not configured (optional for doctor)\n")

    def test_text_mode_shows_unencodable_path_characters_as_escapes_in_the_config_listing(self):
        source = self.make_dir(f"notes-{TURKISH}")
        config = self.write_config(self.config_text(source=source))

        exit_code, stdout, _ = self.run_with_ascii_streams(["status", "--config", config], None)

        self.assertEqual(exit_code, 0)
        self.assertIn(b"notes-\\u0131\\u015f\\u0131k", stdout)

    def test_json_mode_writes_utf8_whatever_the_locale(self):
        checks = [lambda: CheckResult("fts5", True, TURKISH)]

        exit_code, stdout, stderr = self.run_with_ascii_streams(["doctor", "--json"], checks)

        self.assertEqual(exit_code, 0)
        self.assertEqual(stderr, b"")
        self.assertEqual(json.loads(stdout.decode("utf-8"))["checks"][0]["detail"], TURKISH)
        self.assertIn(TURKISH.encode("utf-8"), stdout)


if __name__ == "__main__":
    unittest.main()
