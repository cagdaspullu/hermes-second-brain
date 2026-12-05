import hashlib
import json
import unittest
from unittest import mock

from sb_processing.domain import codec
from sb_processing.domain.codec import KIND, MAX_RECORDS, MAX_STATE_BYTES, decode_state, encode_state
from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode
from sb_processing.domain.state import NoteRecord, ProcessingState, SCHEMA_VERSION, empty_state

CORRUPT = ProcessingErrorCode.STATE_CORRUPT
UNSUPPORTED = ProcessingErrorCode.STATE_UNSUPPORTED
TOO_LARGE = ProcessingErrorCode.STATE_TOO_LARGE


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


ROOT = sha("root")
A, B, C = sha("a"), sha("b"), sha("c")


def sample_state(generation=9):
    records = [
        NoteRecord.done("caf\u00e9/a.md", A, 10),
        NoteRecord.pending("b.md", B, 0),
        NoteRecord.blocked("c d/%FF.md", "bad_name", C),
        NoteRecord.missing("k\u0131z.md", A),
        NoteRecord.blocked("z.md", "too_large"),
        NoteRecord.pending("\U0001f600.md", C, 2**40),
    ]
    records.sort(key=lambda record: record.source_path.encode("utf-8"))
    return ProcessingState(SCHEMA_VERSION, ROOT, generation, tuple(records))


# ---- independent oracle for the canonical form (the contract, section 6) -------------------------------------------

def canonical(document):
    return (json.dumps(document, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8")


def sealed(document):
    body = {key: value for key, value in document.items() if key != "content_sha256"}
    document = dict(body, content_sha256=hashlib.sha256(canonical(body)).hexdigest())
    return canonical(document)


def forged(mutate, state=None):
    document = json.loads(encode_state(state or sample_state()))
    mutate(document)
    return sealed(document)


def code_of(data):
    try:
        decode_state(data)
    except ProcessingError as error:
        return error.code
    raise AssertionError("the document was decoded, a refusal was expected")


ONE_RECORD_STATE = ProcessingState(1, ROOT, 1, (NoteRecord.pending("a.md", A, 1),))
DONE_PATH, PENDING_PATH, BLOCKED_PATH = "caf\u00e9/a.md", "b.md", "c d/%FF.md"


def record_of(document, path):
    return next(record for record in document["records"] if record["source_path"] == path)


class EncodeTest(unittest.TestCase):
    def test_golden_encoding_of_a_one_record_state(self):
        state = ProcessingState(1, ROOT, 3, (NoteRecord.pending("a.md", A, 1),))
        body = (
            '{"schema_version":1,"kind":"second-brain-processing-state","root_id":"%s","generation":3,'
            '"records":[{"source_path":"a.md","status":"pending","sha256":"%s","size_bytes":1,'
            '"done_sha256":null,"reason":null}]}\n' % (ROOT, A)
        )
        digest = hashlib.sha256(body.encode("ascii")).hexdigest()
        expected = body[: -len("}\n")] + ',"content_sha256":"%s"}\n' % digest

        self.assertEqual(expected.encode("ascii"), encode_state(state))

    def test_the_kind_constant(self):
        self.assertEqual("second-brain-processing-state", KIND)

    def test_the_limits_are_the_contract_values(self):
        self.assertEqual(64 * 1024 * 1024, MAX_STATE_BYTES)
        self.assertEqual(500_000, MAX_RECORDS)

    def test_output_is_ascii_bytes_with_one_trailing_newline_and_no_spaces(self):
        data = encode_state(sample_state())

        self.assertIsInstance(data, bytes)
        data.decode("ascii")
        self.assertTrue(data.endswith(b"}\n"))
        self.assertEqual(1, data.count(b"\n"))
        self.assertNotIn(b" ", data.replace(b"c d", b"cd"))

    def test_non_ascii_is_escaped_with_lowercase_hex_and_surrogate_pairs(self):
        data = encode_state(sample_state())

        self.assertIn(b"caf\\u00e9/a.md", data)
        self.assertIn(b"k\\u0131z.md", data)
        self.assertIn(b"\\ud83d\\ude00.md", data)

    def test_key_order_is_fixed_by_construction(self):
        document = json.loads(encode_state(sample_state()))

        self.assertEqual(["schema_version", "kind", "root_id", "generation", "records", "content_sha256"], list(document))
        for record in document["records"]:
            self.assertEqual(["source_path", "status", "sha256", "size_bytes", "done_sha256", "reason"], list(record))

    def test_content_sha256_covers_the_canonical_encoding_without_that_key(self):
        document = json.loads(encode_state(sample_state()))
        claimed = document.pop("content_sha256")

        self.assertEqual(hashlib.sha256(canonical(document)).hexdigest(), claimed)

    def test_is_deterministic(self):
        self.assertEqual(encode_state(sample_state()), encode_state(sample_state()))

    def test_the_generation_changes_the_bytes_and_the_hash(self):
        self.assertNotEqual(encode_state(sample_state(1)), encode_state(sample_state(2)))

    def test_generation_zero_is_never_encoded(self):
        with self.assertRaises(ValueError):
            encode_state(empty_state(ROOT))

    def test_a_state_with_no_records_but_generation_one_is_encodable(self):
        state = ProcessingState(1, ROOT, 1, ())

        self.assertEqual(state, decode_state(encode_state(state)))

    def test_a_state_that_could_not_be_read_back_is_refused(self):
        with mock.patch.object(codec, "MAX_RECORDS", 2):
            with self.assertRaises(ProcessingError) as caught:
                encode_state(sample_state())
        self.assertIs(TOO_LARGE, caught.exception.code)

        with mock.patch.object(codec, "MAX_STATE_BYTES", 100):
            with self.assertRaises(ProcessingError) as caught:
                encode_state(sample_state())
        self.assertIs(TOO_LARGE, caught.exception.code)


    def test_the_limits_are_inclusive_when_encoding(self):
        data = encode_state(sample_state())

        with mock.patch.object(codec, "MAX_RECORDS", 6):
            self.assertEqual(data, encode_state(sample_state()))
        with mock.patch.object(codec, "MAX_STATE_BYTES", len(data)):
            self.assertEqual(data, encode_state(sample_state()))
        with mock.patch.object(codec, "MAX_STATE_BYTES", len(data) - 1):
            with self.assertRaises(ProcessingError):
                encode_state(sample_state())


class RoundTripTest(unittest.TestCase):
    def test_decode_inverts_encode(self):
        state = sample_state()

        self.assertEqual(state, decode_state(encode_state(state)))

    def test_re_encoding_a_decoded_state_gives_the_same_bytes(self):
        data = encode_state(sample_state())

        self.assertEqual(data, encode_state(decode_state(data)))

    def test_every_status_and_every_reason_round_trips(self):
        reasons = ("unreadable", "not_utf8", "too_large", "has_nul", "bad_name")
        records = [NoteRecord.blocked(f"b{index}.md", reason, A if index % 2 else None) for index, reason in enumerate(reasons)]
        records += [NoteRecord.done("d.md", A, 1), NoteRecord.pending("p.md", B, 2), NoteRecord.missing("m.md"), NoteRecord.missing("m2.md", C)]
        records.sort(key=lambda record: record.source_path.encode("utf-8"))
        state = ProcessingState(1, ROOT, 12, tuple(records))

        self.assertEqual(state, decode_state(encode_state(state)))

    def test_backslash_percent_and_quote_names_round_trip(self):
        paths = sorted(['q"uote.md', "back\\slash.md", "50%.md", "new\nline.md", "tab\t.md"], key=lambda p: p.encode("utf-8"))
        state = ProcessingState(1, ROOT, 1, tuple(NoteRecord.pending(path, A, 1) for path in paths))

        self.assertEqual(state, decode_state(encode_state(state)))

    def test_a_large_generation_and_size_round_trip(self):
        state = ProcessingState(1, ROOT, 2**63, (NoteRecord.pending("a.md", A, 2**70),))

        self.assertEqual(state, decode_state(encode_state(state)))

    def test_the_decoded_state_is_a_generation_one_or_more_state(self):
        self.assertEqual(9, decode_state(encode_state(sample_state())).generation)


class ForgeMachineryTest(unittest.TestCase):
    """The forged documents of the next test class must be valid unless a mutation breaks them."""

    def test_an_unmutated_forged_document_is_the_canonical_encoding(self):
        self.assertEqual(encode_state(sample_state()), forged(lambda document: None))


class StructureRejectionTest(unittest.TestCase):
    def assertCode(self, code, data, label=""):
        self.assertIs(code, code_of(data), label)

    def test_a_wrong_content_hash_is_corrupt(self):
        def tamper(document):
            document["content_sha256"] = sha("other")

        document = json.loads(encode_state(sample_state()))
        tamper(document)

        self.assertCode(CORRUPT, canonical(document))

    def test_a_missing_or_extra_top_level_key_is_corrupt(self):
        cases = {
            "no content_sha256": lambda document: document.pop("content_sha256"),
            "no kind": lambda document: document.pop("kind"),
            "no schema_version": lambda document: document.pop("schema_version"),
            "no root_id": lambda document: document.pop("root_id"),
            "no generation": lambda document: document.pop("generation"),
            "no records": lambda document: document.pop("records"),
            "extra key": lambda document: document.update(extra=1),
        }
        for label, mutate in cases.items():
            with self.subTest(label):
                document = json.loads(encode_state(sample_state()))
                mutate(document)
                self.assertCode(CORRUPT, canonical(document) if label == "no content_sha256" else sealed(document))

    def test_a_missing_or_extra_record_key_is_corrupt(self):
        for key in ("source_path", "status", "sha256", "size_bytes", "done_sha256", "reason"):
            with self.subTest(missing=key):
                self.assertCode(CORRUPT, forged(lambda document: document["records"][0].pop(key)))
        self.assertCode(CORRUPT, forged(lambda document: document["records"][0].update(extra=None)))
        self.assertCode(CORRUPT, forged(lambda document: document["records"][0].update(extra=None), ONE_RECORD_STATE))

    def test_the_top_level_value_must_be_an_object(self):
        for data in (b"[]\n", b'"x"\n', b"null\n", b"5\n", b"true\n", b"{}\n", b"[{}]\n"):
            with self.subTest(data=data):
                self.assertCode(CORRUPT, data)

    def test_an_unknown_kind_or_schema_version_is_unsupported(self):
        self.assertCode(UNSUPPORTED, forged(lambda document: document.update(kind="another-kind")))
        self.assertCode(UNSUPPORTED, forged(lambda document: document.update(kind="")))
        for version in (0, 2, -1, 10**30):
            with self.subTest(version=version):
                self.assertCode(UNSUPPORTED, forged(lambda document: document.update(schema_version=version)))

    def test_unsupported_is_decided_before_the_other_fields_are_looked_at(self):
        def break_everything(document):
            document.update(root_id="nope", generation=-5, records="x")

        self.assertCode(UNSUPPORTED, forged(lambda document: (break_everything(document), document.update(schema_version=2))))
        self.assertCode(UNSUPPORTED, forged(lambda document: (break_everything(document), document.update(kind="other"))))

    def test_unsupported_is_decided_even_with_a_wrong_content_hash(self):
        document = json.loads(encode_state(sample_state()))
        document["schema_version"] = 2

        self.assertCode(UNSUPPORTED, canonical(document))

    def test_a_kind_or_version_of_the_wrong_type_is_corrupt(self):
        for label, change in (
            ("kind int", dict(kind=5)),
            ("kind null", dict(kind=None)),
            ("version true", dict(schema_version=True)),
            ("version string", dict(schema_version="1")),
            ("version float", dict(schema_version=1.0)),
            ("version null", dict(schema_version=None)),
        ):
            with self.subTest(label):
                self.assertCode(CORRUPT, forged(lambda document: document.update(change)))

    def test_root_id_must_be_64_lowercase_hex(self):
        for bad in (ROOT.upper(), ROOT[:-1], ROOT + "0", "", 5, None, ["x"]):
            with self.subTest(bad=bad):
                self.assertCode(CORRUPT, forged(lambda document: document.update(root_id=bad)))

    def test_generation_must_be_an_int_of_at_least_one(self):
        for bad in (0, -1, True, False, 1.0, "1", None, [1]):
            with self.subTest(bad=bad):
                self.assertCode(CORRUPT, forged(lambda document: document.update(generation=bad)))

    def test_records_must_be_a_list_of_objects(self):
        for bad in ({}, None, "x", 5, [1], ["a.md"], [None], [[]]):
            with self.subTest(bad=bad):
                self.assertCode(CORRUPT, forged(lambda document: document.update(records=bad)))

    def test_a_record_that_violates_the_status_table_is_corrupt(self):
        def change(path, **fields):
            return lambda document: record_of(document, path).update(fields)

        cases = {
            "unknown status": change(DONE_PATH, status="archived"),
            "status upper case": change(DONE_PATH, status="DONE"),
            "status int": change(DONE_PATH, status=1),
            "status null": change(DONE_PATH, status=None),
            "status list": change(DONE_PATH, status=["done"]),
            "status object": change(DONE_PATH, status={"done": 1}),
            "done with another done_sha256": change(DONE_PATH, done_sha256=B),
            "done without done_sha256": change(DONE_PATH, done_sha256=None),
            "done with a reason": change(DONE_PATH, reason="unreadable"),
            "pending with done_sha256": change(PENDING_PATH, done_sha256=A),
            "pending without sha": change(PENDING_PATH, sha256=None),
            "pending with reason": change(PENDING_PATH, reason="has_nul"),
            "blocked with unknown reason": change(BLOCKED_PATH, reason="gone"),
            "blocked without reason": change(BLOCKED_PATH, reason=None),
            "blocked with sha": change(BLOCKED_PATH, sha256=A, size_bytes=1),
        }
        for label, mutate in cases.items():
            with self.subTest(label):
                self.assertCode(CORRUPT, forged(mutate))

    def test_wrong_types_inside_a_record_are_corrupt(self):
        cases = {
            "bool for int": dict(size_bytes=True),
            "float for int": dict(size_bytes=10.0),
            "str for int": dict(size_bytes="10"),
            "negative size": dict(size_bytes=-1),
            "int for str (path)": dict(source_path=5),
            "int for str (sha)": dict(sha256=5),
            "int for str (done_sha256)": dict(done_sha256=5),
            "null path": dict(source_path=None),
            "list for str": dict(sha256=[A]),
            "upper case hex": dict(sha256=A.upper()),
            "short hex": dict(sha256=A[:-1]),
        }
        for label, change in cases.items():
            with self.subTest(label):
                self.assertCode(CORRUPT, forged(lambda document: record_of(document, PENDING_PATH).update(change)))

    def test_invalid_source_paths_are_corrupt(self):
        for bad in ("/abs.md", "", "..", "../x.md", "a/../b.md", "./a.md", "a//b.md", "a/", "e\u0301.md", "a\x00b.md", "\ud800.md"):
            with self.subTest(path=bad):
                self.assertCode(CORRUPT, forged(lambda document: document["records"][0].update(source_path=bad), ONE_RECORD_STATE))

    def test_valid_but_unusual_source_paths_are_accepted(self):
        for good in ("back\\slash.md", "a b/%41.md", "..hidden.md", "a/.../b.md", "\u00e9.md"):
            with self.subTest(path=good):
                self.assertEqual(good, decode_state(forged(lambda document: document["records"][0].update(source_path=good), ONE_RECORD_STATE)).records[0].source_path)

    def test_unsorted_or_duplicated_records_are_corrupt(self):
        self.assertCode(CORRUPT, forged(lambda document: document["records"].reverse()))
        self.assertCode(CORRUPT, forged(lambda document: document["records"].insert(1, document["records"][0])))
        self.assertCode(CORRUPT, forged(lambda document: document["records"].append(document["records"][-1])))

    def test_utf16_order_is_not_accepted_where_utf8_order_is_required(self):
        low, high = NoteRecord.pending("\uff5e.md", A, 1), NoteRecord.pending("\U0001f600.md", A, 1)
        state = ProcessingState(1, ROOT, 1, (low, high))  # UTF-8 order
        self.assertEqual(state, decode_state(encode_state(state)))

        self.assertCode(CORRUPT, forged(lambda document: document["records"].reverse(), state))

    def test_error_messages_do_not_echo_document_values(self):
        data = forged(lambda document: document["records"][0].update(source_path="/SECRET-NAME.md"), ONE_RECORD_STATE)

        with self.assertRaises(ProcessingError) as caught:
            decode_state(data)

        self.assertNotIn("SECRET-NAME", caught.exception.message)


class NonCanonicalBytesRejectionTest(unittest.TestCase):
    """Valid content in a non-canonical form is corrupt: encode(decode(x)) must equal x."""

    def setUp(self):
        self.data = encode_state(sample_state())

    def assertCorrupt(self, data):
        self.assertIs(CORRUPT, code_of(data))

    def test_extra_whitespace(self):
        text = self.data.decode("ascii")
        for variant in (
            text.replace(",", ", ", 1),
            text.replace(":", ": ", 1),
            text.replace("{", "{ ", 1),
            " " + text,
            "\n" + text,
            text.replace("\n", " \n"),
            text.replace("\n", "\r\n"),
            text.replace('"records":[', '"records": [', 1),
        ):
            with self.subTest(variant=variant[:60]):
                self.assertCorrupt(variant.encode("ascii"))

    def test_trailing_bytes(self):
        for tail in (b"\n", b" ", b"x", b"\x00", b"{}", b"\r\n"):
            with self.subTest(tail=tail):
                self.assertCorrupt(self.data + tail)

    def test_missing_trailing_newline(self):
        self.assertCorrupt(self.data[:-1])

    def test_a_byte_order_mark(self):
        self.assertCorrupt(b"\xef\xbb\xbf" + self.data)

    def test_two_documents_back_to_back(self):
        self.assertCorrupt(self.data + self.data)

    def test_key_reordering_with_a_valid_hash(self):
        document = json.loads(self.data)
        reordered = {key: document[key] for key in ("kind", "schema_version", "root_id", "generation", "records", "content_sha256")}

        self.assertCorrupt(canonical(reordered))

    def test_record_key_reordering(self):
        document = json.loads(self.data)
        record = document["records"][0]
        document["records"][0] = {key: record[key] for key in reversed(list(record))}

        self.assertCorrupt(sealed(document))

    def test_non_canonical_escapes(self):
        text = self.data.decode("ascii")
        for old, new in (
            ("b.md", "\\u0062.md"),
            ("\\u00e9", "\\u00E9"),
            ("\\ud83d\\ude00", "\\uD83D\\uDE00"),
            ("/a.md", "\\/a.md"),
            ('"pending"', '"pend\\u0069ng"'),
        ):
            with self.subTest(old=old, new=new):
                self.assertIn(old, text)
                self.assertCorrupt(text.replace(old, new, 1).encode("ascii"))

    def test_raw_non_ascii_where_the_encoder_escapes(self):
        raw = self.data.replace(b"\\u00e9", "\u00e9".encode("utf-8"))

        self.assertNotEqual(self.data, raw)
        self.assertCorrupt(raw)

    def test_an_integer_written_in_another_form(self):
        text = self.data.decode("ascii")
        for old, new in (('"generation":9', '"generation":09'), ('"generation":9', '"generation":9.0'), ('"generation":9', '"generation":9e0'), ('"size_bytes":0', '"size_bytes":-0')):
            with self.subTest(new=new):
                self.assertIn(old, text)
                self.assertCorrupt(text.replace(old, new, 1).encode("ascii"))


class StrictJsonRejectionTest(unittest.TestCase):
    def setUp(self):
        self.text = encode_state(sample_state()).decode("ascii")

    def assertCorrupt(self, data):
        self.assertIs(CORRUPT, code_of(data if isinstance(data, bytes) else data.encode("utf-8")))

    def test_a_duplicate_key_at_the_top_level(self):
        self.assertCorrupt(self.text.replace('{"schema_version":1,', '{"schema_version":1,"schema_version":1,', 1))

    def test_a_duplicate_key_inside_a_record(self):
        self.assertCorrupt(self.text.replace('{"source_path":"b.md",', '{"source_path":"b.md","source_path":"b.md",', 1))

    def test_a_duplicate_key_even_with_an_equal_value_and_a_recomputed_hash(self):
        body = '{"schema_version":1,"schema_version":1,"kind":"%s","root_id":"%s","generation":1,"records":[]}\n' % (KIND, ROOT)
        digest = hashlib.sha256(body.encode("ascii")).hexdigest()

        self.assertCorrupt(body[:-2] + ',"content_sha256":"%s"}\n' % digest)

    def test_nan_and_infinity(self):
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                self.assertCorrupt(self.text.replace('"generation":9', '"generation":' + constant, 1))
                self.assertCorrupt(self.text.replace('"size_bytes":0', '"size_bytes":' + constant, 1))

    def test_invalid_utf8(self):
        for data in (b"\xff", b"\xc0\x80", b"\xed\xa0\x80", self.text.encode("ascii").replace(b"pending", b"pend\xffng", 1)):
            with self.subTest(data=data[:20]):
                self.assertCorrupt(data)

    def test_a_lone_surrogate_escape_in_a_path(self):
        self.assertCorrupt(self.text.replace("b.md", "\\ud800.md", 1))

    def test_empty_and_degenerate_inputs(self):
        for data in (b"", b"\n", b" ", b"{", b"}", b"{}", b"null", b"0", b"\x00"):
            with self.subTest(data=data):
                self.assertCorrupt(data)

    def test_very_deep_nesting_is_corrupt_not_a_crash(self):
        for depth in (1_000, 200_000):
            with self.subTest(depth=depth):
                self.assertCorrupt(b"[" * depth)
                self.assertCorrupt(b'{"a":' * depth)

    def test_a_huge_integer_is_corrupt_not_a_crash(self):
        self.assertCorrupt(self.text.replace('"generation":9', '"generation":' + "9" * 100_000, 1))

    def test_input_that_is_not_bytes_is_refused_as_corrupt(self):
        for data in (self.text, None, 5, bytearray(self.text, "ascii")):
            with self.subTest(type=type(data).__name__):
                self.assertIs(CORRUPT, code_of(data))


class StageIndependenceTest(unittest.TestCase):
    """Each strict stage refuses on its own, so none depends on the final canonical-equality check."""

    def test_the_parser_refuses_duplicate_keys_nan_and_invalid_utf8_by_itself(self):
        for data in (b'{"a":1,"a":1}', b'{"a":NaN}', b'{"a":-Infinity}', b'{"a":"\xff"}', b'{"a":{"b":1,"b":2}}', b"[1,"):
            with self.subTest(data=data):
                with self.assertRaises(ProcessingError) as caught:
                    codec._parse_object(data)
                self.assertIs(CORRUPT, caught.exception.code)

    def test_the_parser_accepts_a_plain_object(self):
        self.assertEqual({"a": [1, None, "x"]}, codec._parse_object(b'{"a":[1,null,"x"]}'))

    def test_the_key_check_refuses_missing_extra_and_non_object_values_by_itself(self):
        keys = ("a", "b")
        for item in ({"a": 1}, {"a": 1, "b": 2, "c": 3}, {}, [], None, "ab"):
            with self.subTest(item=item):
                with self.assertRaises(ProcessingError) as caught:
                    codec._check_keys(item, keys)
                self.assertIs(CORRUPT, caught.exception.code)
        codec._check_keys({"b": 1, "a": 2}, keys)


class LimitsTest(unittest.TestCase):
    def test_more_than_the_maximum_number_of_bytes_is_too_large(self):
        self.assertIs(TOO_LARGE, code_of(b"x" * (MAX_STATE_BYTES + 1)))

    def test_exactly_the_maximum_number_of_bytes_is_judged_by_content(self):
        self.assertIs(CORRUPT, code_of(b"x" * MAX_STATE_BYTES))

    def test_the_byte_limit_is_checked_before_anything_is_parsed(self):
        self.assertIs(TOO_LARGE, code_of(b"\xff" * (MAX_STATE_BYTES + 1)))

    def document_with(self, count):
        records = ",".join(["{}"] * count)
        return ('{"schema_version":1,"kind":"%s","root_id":"%s","generation":1,"records":[%s],"content_sha256":"%s"}\n' % (KIND, ROOT, records, "0" * 64)).encode("ascii")

    def test_more_than_the_maximum_number_of_records_is_too_large(self):
        data = self.document_with(MAX_RECORDS + 1)

        self.assertLess(len(data), MAX_STATE_BYTES)
        self.assertIs(TOO_LARGE, code_of(data))

    def test_exactly_the_maximum_number_of_records_is_judged_by_content(self):
        self.assertIs(CORRUPT, code_of(self.document_with(MAX_RECORDS)))

    def test_the_record_limit_is_read_from_the_module_constant(self):
        data = encode_state(sample_state())

        with mock.patch.object(codec, "MAX_RECORDS", 5):
            self.assertIs(TOO_LARGE, code_of(data))
        with mock.patch.object(codec, "MAX_RECORDS", 6):
            self.assertEqual(sample_state(), decode_state(data))

    def test_the_byte_limit_is_read_from_the_module_constant(self):
        data = encode_state(sample_state())

        with mock.patch.object(codec, "MAX_STATE_BYTES", len(data) - 1):
            self.assertIs(TOO_LARGE, code_of(data))
        with mock.patch.object(codec, "MAX_STATE_BYTES", len(data)):
            self.assertEqual(sample_state(), decode_state(data))


class ExhaustiveDamageTest(unittest.TestCase):
    """Any single damaged byte and any truncation of a sample document is refused, always as a ProcessingError."""

    MASKS = (0x01, 0x20, 0x80, 0xFF)

    def setUp(self):
        self.data = encode_state(sample_state())
        self.identity_spans = self.spans_of_kind_and_version()

    def spans_of_kind_and_version(self):
        version = self.data.index(b'"schema_version":') + len(b'"schema_version":')
        kind = self.data.index(KIND.encode("ascii"))
        return range(version, version + 1), range(kind, kind + len(KIND))

    def refusal(self, data):
        try:
            decode_state(data)
        except ProcessingError as error:
            return error.code
        return None

    def test_the_sample_is_big_enough_to_mean_something(self):
        self.assertGreater(len(self.data), 800)
        self.assertEqual(6, len(sample_state().records))

    def test_every_single_byte_flip_is_refused(self):
        problems = []
        for index in range(len(self.data)):
            for mask in self.MASKS:
                damaged = bytearray(self.data)
                damaged[index] ^= mask
                code = self.refusal(bytes(damaged))
                inside_identity = any(index in span for span in self.identity_spans)
                allowed = (CORRUPT, UNSUPPORTED) if inside_identity else (CORRUPT,)
                if code not in allowed:
                    problems.append((index, mask, code))

        self.assertEqual([], problems[:10])

    def test_a_flip_outside_the_kind_and_version_values_is_never_unsupported(self):
        # the only bytes that may produce STATE_UNSUPPORTED are those of the two identity values
        unsupported = set()
        for index in range(len(self.data)):
            damaged = bytearray(self.data)
            damaged[index] ^= 0x01
            if self.refusal(bytes(damaged)) is UNSUPPORTED:
                unsupported.add(index)

        self.assertTrue(unsupported)
        self.assertTrue(all(any(index in span for span in self.identity_spans) for index in unsupported))

    def test_every_truncation_prefix_is_corrupt(self):
        problems = []
        for length in range(len(self.data)):
            code = self.refusal(self.data[:length])
            if code is not CORRUPT:
                problems.append((length, code))

        self.assertEqual([], problems[:10])

    def test_the_complete_document_is_accepted(self):
        self.assertEqual(sample_state(), decode_state(self.data))

    def test_every_one_byte_insertion_is_refused(self):
        problems = []
        for index in range(0, len(self.data) + 1):
            code = self.refusal(self.data[:index] + b" " + self.data[index:])
            inside_identity = any(index in range(span.start, span.stop + 1) for span in self.identity_spans)
            allowed = (CORRUPT, UNSUPPORTED) if inside_identity else (CORRUPT,)
            if code not in allowed:
                problems.append((index, code))

        self.assertEqual([], problems[:10])


if __name__ == "__main__":
    unittest.main()
