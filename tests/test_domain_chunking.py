import random
import unittest

from hermes_second_brain.domain.chunking import Chunk, chunk_note, make_chunk_id


def shape(chunks):
    return [(chunk.ordinal, chunk.text, chunk.line_start, chunk.line_end) for chunk in chunks]


class ChunkNoteSmallNotesTest(unittest.TestCase):
    def test_note_cases(self):
        cases = (
            ("empty note", "", []),
            ("only blank lines", "\n  \n\t\n", []),
            ("one short line", "hello", [(0, "hello", 1, 1)]),
            ("trailing newline adds no line or chunk", "hello\n", [(0, "hello", 1, 1)]),
            ("front matter and headings are ordinary text", "---\na: b\n---\n# T", [(0, "---\na: b\n---\n# T", 1, 4)]),
            (
                "short paragraphs pack with their blank lines kept",
                "one\ntwo\n\nthree\n\n\nfour",
                [(0, "one\ntwo\n\nthree\n\n\nfour", 1, 7)],
            ),
            ("leading blank lines are not part of a chunk", "\n\nabc\n", [(0, "abc", 3, 3)]),
            ("whitespace is kept inside lines", "  a  \n\tb", [(0, "  a  \n\tb", 1, 2)]),
        )
        for name, note, expected in cases:
            with self.subTest(name):
                self.assertEqual(shape(chunk_note(note)), expected)

    def test_chunk_is_an_immutable_value(self):
        chunk = Chunk(0, "a", 1, 1)

        with self.assertRaises(AttributeError):
            chunk.text = "b"


def paragraphs(*lengths, fill="abcdefghij"):
    """Synthetic paragraphs of exact code-point lengths, each one a single line."""
    return [(fill[index % len(fill)] * length) for index, length in enumerate(lengths)]


class ChunkNotePackingTest(unittest.TestCase):
    def test_two_paragraphs_filling_exactly_1100_code_points_share_a_chunk(self):
        first, second = paragraphs(548, 550)
        note = f"{first}\n\n{second}"
        self.assertEqual(len(note), 1100)

        chunks = chunk_note(note)

        self.assertEqual(shape(chunks), [(0, note, 1, 3)])

    def test_one_more_code_point_closes_the_chunk_before_the_next_paragraph(self):
        first, second = paragraphs(549, 550)

        chunks = chunk_note(f"{first}\n\n{second}")

        self.assertEqual(shape(chunks), [(0, first, 1, 1), (1, second, 3, 3)])

    def test_packing_stops_before_overflow_and_continues_with_a_new_chunk(self):
        a, b, c, d = paragraphs(500, 500, 97, 10)
        note = "\n\n".join((a, b, c, d))

        chunks = chunk_note(note)

        self.assertEqual(
            shape(chunks),
            [(0, f"{a}\n\n{b}", 1, 3), (1, f"{c}\n\n{d}", 5, 7)],
        )

    def test_a_paragraph_that_just_fits_after_a_pending_chunk_is_packed(self):
        a, b, c = paragraphs(500, 500, 96)

        chunks = chunk_note("\n\n".join((a, b, c)))

        self.assertEqual([chunk.line_end for chunk in chunks], [5])

    def test_multi_line_paragraph_counts_its_newlines(self):
        first = "x" * 400 + "\n" + "y" * 400  # 801 code points, 2 lines
        second = "z" * 297  # 801 + 2 + 297 = 1100

        packed = chunk_note(f"{first}\n\n{second}")
        split = chunk_note(f"{first}\n\n{second}z")

        self.assertEqual([(c.line_start, c.line_end) for c in packed], [(1, 4)])
        self.assertEqual([(c.line_start, c.line_end) for c in split], [(1, 2), (4, 4)])


def overlaps_by_140(chunks):
    return all(left.text[-140:] == right.text[:140] for left, right in zip(chunks, chunks[1:]))


class ChunkNoteLongParagraphTest(unittest.TestCase):
    def test_a_paragraph_of_exactly_1100_code_points_is_one_chunk(self):
        self.assertEqual(shape(chunk_note("x" * 1100)), [(0, "x" * 1100, 1, 1)])

    def test_a_paragraph_of_1101_code_points_without_whitespace_is_hard_cut_with_overlap(self):
        note = "x" * 1101

        chunks = chunk_note(note)

        self.assertEqual(shape(chunks), [(0, note[:1100], 1, 1), (1, note[960:], 1, 1)])

    def test_a_3000_code_point_paragraph_without_whitespace_is_hard_cut_every_960(self):
        note = "".join(chr(0x61 + (index // 7) % 26) for index in range(3000))

        chunks = chunk_note(note)

        self.assertEqual(
            [chunk.text for chunk in chunks],
            [note[0:1100], note[960:2060], note[1920:3000]],
        )
        self.assertTrue(overlaps_by_140(chunks))

    def test_a_window_ends_just_after_the_last_whitespace_in_its_tail(self):
        note = "a" * 900 + " " + "b" * 149 + " " + "c" * 1950  # spaces at 900 and 1050; length 3001

        chunks = chunk_note(note)

        self.assertEqual(chunks[0].text, note[:1051])
        self.assertEqual(chunks[1].text[:140], note[911:1051])
        self.assertTrue(overlaps_by_140(chunks))

    def test_whitespace_at_the_edge_of_the_tail_window_is_honoured_only_from_offset_801(self):
        too_early = "a" * 799 + " " + "b" * 1500  # space ends at 800: not in (800, 1100]
        just_late_enough = "a" * 800 + " " + "b" * 1500  # space ends at 801

        self.assertEqual(len(chunk_note(too_early)[0].text), 1100)
        self.assertEqual(len(chunk_note(just_late_enough)[0].text), 801)

    def test_whitespace_as_the_last_code_point_of_the_window_keeps_the_full_window(self):
        note = "a" * 1099 + " " + "b" * 500

        self.assertEqual(chunk_note(note)[0].text, note[:1100])

    def test_the_last_of_several_windows_ends_the_paragraph(self):
        note = "w" * 5000

        chunks = chunk_note(note)

        self.assertEqual(len(chunks), 6)
        self.assertEqual(chunks[-1].text, note[4800:])
        self.assertEqual([chunk.ordinal for chunk in chunks], [0, 1, 2, 3, 4, 5])

    def test_a_long_paragraph_closes_the_pending_chunk_and_the_next_paragraph_starts_a_new_one(self):
        short_before = "before\n\nbefore two"
        long_paragraph = "y" * 1500
        short_after = "after"
        note = f"{short_before}\n\n{long_paragraph}\n\n{short_after}"

        chunks = chunk_note(note)

        self.assertEqual(
            shape(chunks),
            [
                (0, short_before, 1, 3),
                (1, long_paragraph[:1100], 5, 5),
                (2, long_paragraph[960:], 5, 5),
                (3, short_after, 7, 7),
            ],
        )

    def test_window_line_ranges_follow_the_character_offsets_inside_the_paragraph(self):
        note = "\n".join("x" * 100 for _ in range(30))  # 3029 code points, newlines at 100 + 101k
        self.assertEqual(len(note), 3029)

        chunks = chunk_note(note)

        self.assertEqual(
            [(c.text, c.line_start, c.line_end) for c in chunks],
            [
                (note[0:1010], 1, 10),
                (note[870:1919], 9, 19),
                (note[1779:2828], 18, 28),
                (note[2688:], 27, 30),
            ],
        )

    def test_window_line_ranges_start_after_the_paragraph_first_line(self):
        note = "intro\n\n" + "z" * 1200

        chunks = chunk_note(note)

        self.assertEqual([(c.line_start, c.line_end) for c in chunks], [(1, 1), (3, 3), (3, 3)])


class ChunkNoteLineEndingsAndCharactersTest(unittest.TestCase):
    NOTE_LF = "# Title\n\nfirst paragraph\nsecond line\n\n" + "w" * 1300 + "\n\ntail\n"

    def test_crlf_and_lone_cr_notes_chunk_identically_to_the_lf_note(self):
        expected = chunk_note(self.NOTE_LF)
        for name, separator in (("CRLF", "\r\n"), ("CR", "\r")):
            with self.subTest(name):
                chunks = chunk_note(self.NOTE_LF.replace("\n", separator))

                self.assertEqual(chunks, expected)

    def test_mixed_line_endings_are_all_normalised(self):
        chunks = chunk_note("a\r\nb\rc\nd")

        self.assertEqual(shape(chunks), [(0, "a\nb\nc\nd", 1, 4)])

    def test_a_trailing_crlf_adds_no_line_or_chunk(self):
        self.assertEqual(shape(chunk_note("a\r\n")), [(0, "a", 1, 1)])

    def test_chunk_text_never_contains_a_carriage_return(self):
        self.assertNotIn("\r", "".join(chunk.text for chunk in chunk_note("a\r\n\r\nb\r" + "c" * 1500)))

    def test_lengths_count_unicode_code_points_not_utf8_bytes_or_graphemes(self):
        cases = (
            ("turkish letters", "ığüşçöİ"),
            ("emoji outside the BMP", "\U0001F600"),
            ("decomposed combining marks", "e\u0301"),
        )
        for name, unit in cases:
            with self.subTest(name):
                first_fits = (unit * 600)[:548]  # exactly 548 code points
                first_overflows = (unit * 600)[:549]
                second = "x" * 550

                self.assertEqual(len(chunk_note(f"{first_fits}\n\n{second}")), 1)
                self.assertEqual(len(chunk_note(f"{first_overflows}\n\n{second}")), 2)

    def test_a_window_never_splits_inside_a_code_point(self):
        note = "\U0001F600" * 1200

        chunks = chunk_note(note)

        self.assertEqual([chunk.text for chunk in chunks], [note[:1100], note[960:]])

    def test_line_separators_other_than_newline_do_not_start_a_new_line(self):
        chunks = chunk_note("a\u2028b\x0bc\x0c\x85d")

        self.assertEqual(shape(chunks), [(0, "a\u2028b\x0bc\x0c\x85d", 1, 1)])

    def test_a_line_of_only_unicode_whitespace_is_blank(self):
        chunks = chunk_note("a\n\u3000\u00a0\n" + "b" * 1100)

        self.assertEqual([(c.line_start, c.line_end) for c in chunks], [(1, 1), (3, 3)])


class MakeChunkIdTest(unittest.TestCase):
    def test_known_vectors(self):
        self.assertEqual(make_chunk_id("a.md", 0, "hello"), "96187910d5d77b28c415e7a88bd196b10d86417bec1b94d5b54c71b82c382663"[:32])
        self.assertEqual(make_chunk_id("kız/İ.md", 7, "çay\n"), "4c2d15c0b50bf3493580bed54b4c8eed19a9ecc8ee0d340d3cd6641455c180ed"[:32])

    def test_id_is_32_lowercase_hex_characters(self):
        chunk_id = make_chunk_id("a.md", 0, "t")

        self.assertRegex(chunk_id, r"\A[0-9a-f]{32}\Z")

    def test_id_is_stable_across_calls(self):
        self.assertEqual(make_chunk_id("a.md", 3, "x"), make_chunk_id("a.md", 3, "x"))

    def test_path_ordinal_and_text_each_change_the_id(self):
        base = make_chunk_id("a.md", 1, "text")

        self.assertNotEqual(base, make_chunk_id("b.md", 1, "text"))
        self.assertNotEqual(base, make_chunk_id("a.md", 2, "text"))
        self.assertNotEqual(base, make_chunk_id("a.md", 1, "text "))

    def test_fields_are_separated_so_boundaries_cannot_shift(self):
        self.assertNotEqual(make_chunk_id("a.md", 1, "2text"), make_chunk_id("a.md", 12, "text"))


WORDS = ("alpha", "beta", "kız", "İstanbul", "ışık", "\U0001F600", "e\u0301", "`code`", "#", "---", "x" * 40)
BLANKS = ("", " ", "\t", "\u3000", "  \t ")
LINE_ENDINGS = ("\n", "\r\n", "\r")


def random_line(rng):
    if rng.random() < 0.08:  # occasionally a very long line, with or without spaces
        separator = rng.choice(("", " ", "  "))
        return separator.join(rng.choice(WORDS) for _ in range(rng.randint(150, 700)))
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 60)))


def random_note_lines(rng):
    lines = []
    for _ in range(rng.randint(0, 12)):
        lines.extend(random_line(rng) for _ in range(rng.randint(1, 6)))
        lines.extend(rng.choice(BLANKS) for _ in range(rng.randint(1, 3)))
    return lines


def random_notes(count=300):
    rng = random.Random(1234)
    for _ in range(count):
        lines = random_note_lines(rng)
        ending = rng.choice(LINE_ENDINGS)
        yield "\n".join(lines) + ("\n" if rng.random() < 0.5 else ""), ending


def terminated_lines(normalised_note, line_start, line_end):
    lines = normalised_note.split("\n")
    return "".join(line + "\n" for line in lines[line_start - 1 : line_end])


def covered_positions(normalised_note, chunks):
    lines = normalised_note.split("\n")
    covered = set()
    for chunk in chunks:
        line_offset = sum(len(line) + 1 for line in lines[: chunk.line_start - 1])
        position = normalised_note.find(chunk.text, line_offset)
        covered.update(range(position, position + len(chunk.text)))
    return covered


class ChunkNotePropertiesTest(unittest.TestCase):
    def test_every_chunk_is_an_exact_substring_of_its_line_range(self):
        for note, _ in random_notes():
            for chunk in chunk_note(note):
                span = terminated_lines(note, chunk.line_start, chunk.line_end)
                self.assertIn(chunk.text, span)
                self.assertLessEqual(chunk.line_start, chunk.line_end)

    def test_chunks_never_exceed_1100_code_points(self):
        for note, _ in random_notes():
            for chunk in chunk_note(note):
                self.assertLessEqual(len(chunk.text), 1100)

    def test_every_non_whitespace_character_is_covered_by_a_chunk(self):
        for note, _ in random_notes():
            covered = covered_positions(note, chunk_note(note))
            missing = [i for i, character in enumerate(note) if not character.isspace() and i not in covered]
            self.assertEqual(missing, [])

    def test_ordinals_are_contiguous_from_zero(self):
        for note, _ in random_notes():
            self.assertEqual([c.ordinal for c in chunk_note(note)], list(range(len(chunk_note(note)))))

    def test_chunking_twice_gives_identical_output(self):
        for note, _ in random_notes():
            self.assertEqual(chunk_note(note), chunk_note(note))

    def test_any_line_ending_style_gives_the_chunks_of_the_lf_note(self):
        for note, ending in random_notes():
            self.assertEqual(chunk_note(note.replace("\n", ending)), chunk_note(note))

    def test_chunks_are_ordered_by_line_start_and_ids_are_unique_within_a_note(self):
        for note, _ in random_notes():
            chunks = chunk_note(note)
            ids = [make_chunk_id("n.md", c.ordinal, c.text) for c in chunks]

            self.assertEqual([c.line_start for c in chunks], sorted(c.line_start for c in chunks))
            self.assertEqual(len(set(ids)), len(ids))

    def test_the_random_corpus_exercises_packing_windows_and_unicode(self):
        sizes = [len(chunk_note(note)) for note, _ in random_notes()]

        self.assertTrue(any(size == 0 for size in sizes))
        self.assertTrue(any(size >= 4 for size in sizes))
        self.assertTrue(any(len(c.text) > 1000 for note, _ in random_notes() for c in chunk_note(note)))
