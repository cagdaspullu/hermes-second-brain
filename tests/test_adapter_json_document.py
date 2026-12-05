import json
import unittest

from hermes_second_brain.adapters.json_document import render_json


class RenderJsonTest(unittest.TestCase):
    def test_renders_one_document_with_two_space_indent_and_a_trailing_newline(self):
        self.assertEqual(render_json({"schema_version": 1, "a": [1]}), '{\n  "schema_version": 1,\n  "a": [\n    1\n  ]\n}\n')

    def test_keeps_the_insertion_order_of_keys(self):
        text = render_json({"schema_version": 1, "z": 1, "a": 2})

        self.assertEqual(list(json.loads(text)), ["schema_version", "z", "a"])

    def test_keeps_non_ascii_text_unescaped(self):
        self.assertIn("ışık çay İstanbul", render_json({"t": "ışık çay İstanbul"}))

    def test_escapes_invisible_and_bidi_controls_as_unicode_escapes(self):
        hostile = (
            [0x7F, 0x80, 0x85, 0x9F, 0x2028, 0x2029, 0x202A, 0x202E, 0x2066, 0x2069, 0xFEFF]
        )
        for code_point in hostile:
            with self.subTest(code_point=hex(code_point)):
                text = render_json({"t": f"a{chr(code_point)}b"})

                self.assertNotIn(chr(code_point), text)
                self.assertIn("\\u%04x" % code_point, text)
                self.assertEqual(json.loads(text)["t"], f"a{chr(code_point)}b")

    def test_leaves_neighbouring_code_points_unescaped(self):
        for code_point in (0xA0, 0x2027, 0x202F, 0x2065, 0x206A, 0xFEFE):
            with self.subTest(code_point=hex(code_point)):
                self.assertIn(chr(code_point), render_json({"t": chr(code_point)}))

    def test_escapes_c0_controls_quotes_and_backslashes_like_json(self):
        text = render_json({"t": 'q"\\\x1b\n'})

        self.assertIn('"q\\"\\\\\\u001b\\n"', text)

    def test_round_trips_arbitrary_text(self):
        document = {"schema_version": 1, "text": "a\u2028b\u0085c\x7f\ud800"}

        self.assertEqual(json.loads(render_json(document)), document)


if __name__ == "__main__":
    unittest.main()
