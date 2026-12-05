"""similarity fingerprints (contract 7): k-gram hash, winnowing window rule, the guarantee, line mapping.

Token streams are invented from a fixed word list with a seeded generator; nothing is copied from anywhere.
"""

import hashlib
import random
import unittest

from sb_provenance import similarity

WORDS = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau "
         "upsilon phi chi psi omega").split()


def random_tokens(rng, count, tag=""):
    """Tokens that are unlikely to repeat: a word, a number and a tag."""
    return ["%s%s%d" % (rng.choice(WORDS), tag, rng.randrange(10 ** 6)) for _ in range(count)]


def reference_hash(tokens):
    return int.from_bytes(hashlib.sha256("\x1f".join(tokens).encode("utf-8")).digest()[:8], "big")


class KgramHashTests(unittest.TestCase):
    def test_known_values_pin_the_hash_function_and_the_separator(self):
        # first 8 bytes of sha256("a" + chr(31) + "b"), big-endian
        self.assertEqual(similarity.kgram_hash(["a", "b"]), 0xF04CDCED9736A69D)
        self.assertEqual(similarity.kgram_hash(["a", "b"]), 17315457580335015581)
        eight = "the quick brown fox jumps over the lazy".split()
        self.assertEqual(similarity.kgram_hash(eight), 5123411139420161776)

    def test_the_separator_matters(self):
        self.assertNotEqual(similarity.kgram_hash(["ab", "c"]), similarity.kgram_hash(["a", "bc"]))
        self.assertNotEqual(similarity.kgram_hash(["a", "b"]), reference_hash(["a b"]))

    def test_hash_is_a_64_bit_unsigned_integer(self):
        value = similarity.kgram_hash(["x"] * 12)
        self.assertIsInstance(value, int)
        self.assertTrue(0 <= value < 2 ** 64)

    def test_hashes_of_all_kgrams(self):
        tokens = random_tokens(random.Random(7), 30)
        found = similarity.kgram_hashes(tokens, 12)
        self.assertEqual(len(found), 30 - 12 + 1)
        for index in (0, 1, 17, 18):
            self.assertEqual(found[index], reference_hash(tokens[index:index + 12]))

    def test_fewer_tokens_than_k_have_no_kgram(self):
        self.assertEqual(similarity.kgram_hashes(["a"] * 11, 12), [])
        self.assertEqual(len(similarity.kgram_hashes(["a"] * 12, 12)), 1)


class WindowRuleTests(unittest.TestCase):
    def test_minimum_of_each_window_and_the_rightmost_one_on_ties(self):
        hashes = [5, 3, 8, 3, 9, 1, 1, 7]
        # windows of 3: [5,3,8]->idx1, [3,8,3]->idx3 (rightmost), [8,3,9]->idx3, [3,9,1]->idx5, [9,1,1]->idx6, [1,1,7]->idx6
        self.assertEqual(similarity.winnow(hashes, 3), [(3, 1), (3, 3), (1, 5), (1, 6)])

    def test_all_equal_hashes_take_the_rightmost_position_of_every_window(self):
        self.assertEqual(similarity.winnow([7] * 10, 4), [(7, index) for index in range(3, 10)])

    def test_a_tie_between_the_left_edge_and_the_middle_goes_to_the_middle_or_right(self):
        self.assertEqual(similarity.winnow([2, 5, 2], 3), [(2, 2)])
        self.assertEqual(similarity.winnow([2, 2, 5], 3), [(2, 1)])

    def test_the_selected_position_leaves_the_window_and_the_next_minimum_takes_over(self):
        self.assertEqual(similarity.winnow([1, 9, 9, 9, 9, 4, 9], 3), [(1, 0), (9, 3), (9, 4), (4, 5)])

    def test_every_position_is_reported_once(self):
        found = similarity.winnow([4, 4, 4, 4, 4], 2)
        self.assertEqual(found, [(4, 1), (4, 2), (4, 3), (4, 4)])
        self.assertEqual(len(found), len(set(found)))

    def test_window_of_one_selects_every_position(self):
        self.assertEqual(similarity.winnow([3, 1, 2], 1), [(3, 0), (1, 1), (2, 2)])

    def test_fewer_hashes_than_the_window_give_nothing(self):
        self.assertEqual(similarity.winnow([1, 2], 3), [])
        self.assertEqual(similarity.winnow([], 3), [])

    def test_window_rule_matches_a_slow_reference_on_random_input(self):
        rng = random.Random(7)
        for _ in range(60):
            w = rng.randrange(1, 9)
            hashes = [rng.randrange(6) for _ in range(rng.randrange(w, 40))]
            expected = set()
            for start in range(len(hashes) - w + 1):
                window = hashes[start:start + w]
                low = min(window)
                expected.add((low, start + max(i for i, value in enumerate(window) if value == low)))
            self.assertEqual(similarity.winnow(hashes, w), sorted(expected, key=lambda item: item[1]))

    def test_every_window_holds_a_fingerprint(self):
        rng = random.Random(7)
        for k, w in ((12, 8), (8, 6)):
            tokens = random_tokens(rng, 400)
            found = similarity.fingerprint_tokens(tokens, k, w)
            positions = [index for _, index in found]
            count = len(tokens) - k + 1
            self.assertEqual(positions, sorted(set(positions)))
            self.assertLessEqual(positions[0], w - 1)
            self.assertGreaterEqual(positions[-1], count - w)
            self.assertTrue(all(b - a <= w for a, b in zip(positions, positions[1:])))


class SmallFileTests(unittest.TestCase):
    def test_minimum_token_count_is_k_plus_w_minus_one(self):
        self.assertEqual(similarity.min_tokens(12, 8), 19)
        self.assertEqual(similarity.min_tokens(8, 6), 13)

    def test_exactly_the_minimum_gives_exactly_one_fingerprint(self):
        tokens = random_tokens(random.Random(7), 19)
        found = similarity.fingerprint_tokens(tokens, 12, 8)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], min(similarity.kgram_hashes(tokens, 12)))

    def test_one_token_less_than_the_minimum_gives_none(self):
        rng = random.Random(7)
        self.assertEqual(similarity.fingerprint_tokens(random_tokens(rng, 18), 12, 8), [])
        self.assertEqual(similarity.fingerprint_tokens(random_tokens(rng, 12), 12, 8), [])
        self.assertEqual(len(similarity.fingerprint_tokens(random_tokens(rng, 13), 8, 6)), 1)
        self.assertEqual(similarity.fingerprint_tokens(random_tokens(rng, 12), 8, 6), [])

    def test_is_small_uses_the_same_boundary(self):
        self.assertTrue(similarity.is_small(18, 12, 8))
        self.assertFalse(similarity.is_small(19, 12, 8))
        self.assertTrue(similarity.is_small(12, 8, 6))
        self.assertFalse(similarity.is_small(13, 8, 6))
        self.assertTrue(similarity.is_small(0, 8, 6))


class GuaranteeTests(unittest.TestCase):
    """A match of at least k+w-1 tokens always shares a fingerprint hash, wherever it sits in the two files."""

    def check(self, k, w, extra):
        rng = random.Random(7)
        length = k + w - 1 + extra
        for trial in range(120):
            block = random_tokens(rng, length, "m")
            left = random_tokens(rng, rng.randrange(0, 60), "l") + block + random_tokens(rng, rng.randrange(0, 60), "x")
            right = random_tokens(rng, rng.randrange(0, 60), "r") + block + random_tokens(rng, rng.randrange(0, 60), "y")
            first = {value for value, _ in similarity.fingerprint_tokens(left, k, w)}
            second = {value for value, _ in similarity.fingerprint_tokens(right, k, w)}
            self.assertTrue(first & second, (k, w, extra, trial))

    def test_code_parameters_at_the_exact_minimum_and_longer(self):
        for extra in (0, 1, 7, 40):
            self.check(similarity.K_CODE, similarity.W_CODE, extra)

    def test_docs_parameters_at_the_exact_minimum_and_longer(self):
        for extra in (0, 1, 5, 30):
            self.check(similarity.K_DOCS, similarity.W_DOCS, extra)

    def test_the_guarantee_holds_with_many_repeated_tokens(self):
        rng = random.Random(7)
        for _ in range(60):
            block = [rng.choice("ab") for _ in range(19)]
            left = [rng.choice("cd") for _ in range(rng.randrange(0, 30))] + block
            right = block + [rng.choice("ef") for _ in range(rng.randrange(0, 30))]
            first = {value for value, _ in similarity.fingerprint_tokens(left, 12, 8)}
            second = {value for value, _ in similarity.fingerprint_tokens(right, 12, 8)}
            self.assertTrue(first & second)

    def test_unrelated_random_files_share_nothing(self):
        rng = random.Random(7)
        first = {v for v, _ in similarity.fingerprint_tokens(random_tokens(rng, 500, "p"), 12, 8)}
        second = {v for v, _ in similarity.fingerprint_tokens(random_tokens(rng, 500, "q"), 12, 8)}
        self.assertEqual(first & second, set())


class DeterminismTests(unittest.TestCase):
    def test_same_tokens_same_fingerprints_and_independent_of_the_input_list_object(self):
        tokens = random_tokens(random.Random(7), 100)
        self.assertEqual(similarity.fingerprint_tokens(tokens, 12, 8), similarity.fingerprint_tokens(list(tokens), 12, 8))

    def test_a_known_fingerprint_list_pins_hash_window_and_positions(self):
        tokens = ["t%d" % i for i in range(25)]
        found = similarity.fingerprint_tokens(tokens, 12, 8)
        hashes = [reference_hash(tokens[i:i + 12]) for i in range(14)]
        expected = []
        for start in range(14 - 8 + 1):
            window = hashes[start:start + 8]
            low = min(window)
            item = (low, start + max(i for i, value in enumerate(window) if value == low))
            if item not in expected:
                expected.append(item)
        self.assertEqual(found, expected)
        self.assertEqual(found[0][0], reference_hash(tokens[found[0][1]:found[0][1] + 12]))


class LineMappingTests(unittest.TestCase):
    def test_span_of_a_fingerprint_runs_from_its_first_to_its_last_token_line(self):
        text = "".join("w%da w%db w%dc\n" % (i, i, i) for i in range(40))  # three tokens per line, token n on line n//3+1
        found = similarity.tokenize_code(text)
        self.assertEqual(len(found.tokens), 120)
        for index in (0, 1, 2, 3, 10, 47, 108):
            first, last = similarity.span_of(found, index, 12)
            self.assertEqual((first, last), (index // 3 + 1, (index + 11) // 3 + 1))

    def test_every_fingerprint_of_a_file_maps_into_the_file(self):
        text = "".join("v%da v%db v%dc\n" % (i, i, i) for i in range(40))
        found = similarity.tokenize_code(text)
        spans = similarity.fingerprint_spans(found, found.tokens, 12, 8)
        prints = similarity.fingerprint_tokens(found.tokens, 12, 8)
        self.assertTrue(spans)
        self.assertEqual(len(spans), len(prints))
        for (value, first, last), (same, index) in zip(spans, prints):
            self.assertEqual(value, same)
            self.assertEqual((first, last), (index // 3 + 1, (index + 11) // 3 + 1))

    def test_blank_lines_between_tokens_are_counted(self):
        tokens = ["a%d" % i for i in range(19)]
        text = "\n\n".join(tokens) + "\n"  # token n on line 2n+1
        found = similarity.tokenize_code(text)
        spans = similarity.fingerprint_spans(found, found.tokens, 12, 8)
        self.assertEqual(len(spans), 1)
        _, first, last = spans[0]
        index = [i for i in range(len(tokens)) if 2 * i + 1 == first][0]
        self.assertEqual(last, 2 * (index + 11) + 1)

    def test_docs_spans_use_the_lower_cased_text_lines(self):
        words = ["w%d" % i for i in range(30)]
        text = "\n".join(" ".join(w.upper() for w in words[i:i + 3]) for i in range(0, 30, 3)) + "\n"
        found = similarity.tokenize_docs(text)
        self.assertEqual(found.tokens, words)
        spans = similarity.fingerprint_spans(found, found.tokens, 8, 6)
        prints = similarity.fingerprint_tokens(found.tokens, 8, 6)
        self.assertTrue(spans)
        for (value, first, last), (same, index) in zip(spans, prints):
            self.assertEqual(value, same)
            self.assertEqual((first, last), (index // 3 + 1, (index + 7) // 3 + 1))


if __name__ == "__main__":
    unittest.main()
