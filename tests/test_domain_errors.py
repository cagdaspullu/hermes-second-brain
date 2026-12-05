import unittest

from hermes_second_brain.domain.errors import ErrorCode, SecondBrainError, exit_code_for

EXPECTED_EXIT_CODES = {
    "CONFIG_INVALID": 3,
    "FTS5_UNAVAILABLE": 4,
    "INDEX_MISSING": 5,
    "INDEX_CORRUPT": 6,
    "QUERY_INVALID": 7,
    "IO_ERROR": 8,
    "SOURCE_NOT_READ_ONLY": 9,
    "INDEX_INCOMPLETE": 10,
    "SKILL_DIR_INVALID": 11,
    "SKILL_TARGET_FOREIGN": 12,
    "SKILL_INTEGRITY": 13,
    "INTERNAL_ERROR": 70,
}


class ErrorCodeTest(unittest.TestCase):
    def test_defines_exactly_the_codes_of_the_cli_contract(self):
        self.assertEqual({code.name for code in ErrorCode}, set(EXPECTED_EXIT_CODES))

    def test_code_value_is_its_name_as_printed_in_json(self):
        for code in ErrorCode:
            with self.subTest(code=code.name):
                self.assertEqual(code.value, code.name)

    def test_maps_every_code_to_its_documented_exit_status(self):
        for name, status in EXPECTED_EXIT_CODES.items():
            with self.subTest(code=name):
                self.assertEqual(exit_code_for(ErrorCode[name]), status)


class SecondBrainErrorTest(unittest.TestCase):
    def test_carries_code_and_message(self):
        error = SecondBrainError(ErrorCode.CONFIG_INVALID, "source.root is required")

        self.assertIs(error.code, ErrorCode.CONFIG_INVALID)
        self.assertEqual(error.message, "source.root is required")
        self.assertEqual(str(error), "source.root is required")

    def test_is_an_exception(self):
        with self.assertRaises(SecondBrainError):
            raise SecondBrainError(ErrorCode.IO_ERROR, "x")


if __name__ == "__main__":
    unittest.main()
