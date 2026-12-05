import unittest

from sb_processing.domain.errors import ProcessingError, ProcessingErrorCode, state_corrupt

SECTION_12_CODES = (
    "STATE_CORRUPT",
    "STATE_UNSUPPORTED",
    "STATE_ROOT_MISMATCH",
    "STATE_LOCKED",
    "STATE_UNSAFE",
    "STATE_TOO_LARGE",
    "STATE_IO",
    "UNKNOWN_NOTE",
    "NOT_PENDING",
    "STALE_FINGERPRINT",
)


class ProcessingErrorCodeTest(unittest.TestCase):
    def test_has_exactly_the_ten_codes_of_the_contract(self):
        self.assertEqual(SECTION_12_CODES, tuple(code.name for code in ProcessingErrorCode))

    def test_every_value_equals_its_name(self):
        for code in ProcessingErrorCode:
            with self.subTest(code=code.name):
                self.assertEqual(code.name, code.value)

    def test_a_code_compares_equal_to_its_string(self):
        self.assertEqual("STATE_CORRUPT", ProcessingErrorCode.STATE_CORRUPT)
        self.assertIs(ProcessingErrorCode.STATE_CORRUPT, ProcessingErrorCode("STATE_CORRUPT"))


class StateCorruptHelperTest(unittest.TestCase):
    def test_builds_a_state_corrupt_error_with_the_message(self):
        error = state_corrupt("bad field")

        self.assertIsInstance(error, ProcessingError)
        self.assertIs(ProcessingErrorCode.STATE_CORRUPT, error.code)
        self.assertEqual("STATE_CORRUPT: bad field", str(error))


class ProcessingErrorTest(unittest.TestCase):
    def test_carries_code_and_message(self):
        error = ProcessingError(ProcessingErrorCode.NOT_PENDING, "the note is done")

        self.assertIs(ProcessingErrorCode.NOT_PENDING, error.code)
        self.assertEqual("the note is done", error.message)

    def test_str_is_code_colon_message(self):
        error = ProcessingError(ProcessingErrorCode.UNKNOWN_NOTE, "no such note")

        self.assertEqual("UNKNOWN_NOTE: no such note", str(error))

    def test_str_does_not_depend_on_enum_formatting(self):
        for code in ProcessingErrorCode:
            with self.subTest(code=code.name):
                self.assertEqual(f"{code.name}: m", str(ProcessingError(code, "m")))

    def test_is_an_exception_and_has_no_exit_code(self):
        error = ProcessingError(ProcessingErrorCode.STATE_IO, "m")

        self.assertIsInstance(error, Exception)
        self.assertFalse(hasattr(error, "exit_code"))

    def test_can_be_raised_and_caught_by_code(self):
        with self.assertRaises(ProcessingError) as caught:
            raise ProcessingError(ProcessingErrorCode.STATE_LOCKED, "locked")

        self.assertIs(ProcessingErrorCode.STATE_LOCKED, caught.exception.code)

    def test_a_plain_string_code_is_refused(self):
        with self.assertRaises(TypeError):
            ProcessingError("STATE_CORRUPT", "m")


if __name__ == "__main__":
    unittest.main()
