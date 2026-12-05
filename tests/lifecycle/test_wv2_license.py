"""WV2-6: the MIT LICENSE file and the licence policy of the repository (contract section 3). Standard library only."""

import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LICENSE_PATH = os.path.join(REPO_ROOT, "LICENSE")

EXPECTED_LICENSE = (
    "MIT License\n"
    "\n"
    "Copyright (c) 2026 \u00c7a\u011fda\u015f Pullu\n"
    "\n"
    "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
    "of this software and associated documentation files (the \"Software\"), to deal\n"
    "in the Software without restriction, including without limitation the rights\n"
    "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
    "copies of the Software, and to permit persons to whom the Software is\n"
    "furnished to do so, subject to the following conditions:\n"
    "\n"
    "The above copyright notice and this permission notice shall be included in all\n"
    "copies or substantial portions of the Software.\n"
    "\n"
    "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
    "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
    "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
    "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
    "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
    "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
    "SOFTWARE.\n"
)
LICENCE_LIKE_NAME = re.compile(r"(?i)^(licen[sc]e|copying|notice|unlicense|cla|dco|contributing|authors|patents)([._-].*)?$")
SPDX_TAG = "SPDX-" + "License-Identifier"
SOURCE_ROOTS = ("src", "installer", "scripts", "adapters", "processing", "provenance")


def read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


class LicenseFileTest(unittest.TestCase):
    def test_the_file_exists_at_the_repository_root_as_a_regular_file(self):
        self.assertTrue(os.path.isfile(LICENSE_PATH))
        self.assertFalse(os.path.islink(LICENSE_PATH))

    def test_the_bytes_are_exactly_the_mit_text_of_the_owner(self):
        self.assertEqual(read_bytes(LICENSE_PATH), EXPECTED_LICENSE.encode("utf-8"))

    def test_utf8_without_bom_lf_only_and_one_trailing_newline(self):
        data = read_bytes(LICENSE_PATH)

        self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", data)
        self.assertTrue(data.endswith(b"\n"))
        self.assertFalse(data.endswith(b"\n\n"))
        data.decode("utf-8")

    def test_the_copyright_line_names_the_owner_and_the_year_2026_only(self):
        lines = [line for line in read_bytes(LICENSE_PATH).decode("utf-8").splitlines() if line.startswith("Copyright")]

        self.assertEqual(lines, ["Copyright (c) 2026 \u00c7a\u011fda\u015f Pullu"])

    def test_the_licence_text_holds_no_e_mail_address(self):
        self.assertNotIn(b"@", read_bytes(LICENSE_PATH))


class NoOtherLicenceMaterialTest(unittest.TestCase):
    def test_no_other_licence_notice_cla_or_dco_file_at_the_repository_root(self):
        names = [name for name in os.listdir(REPO_ROOT) if LICENCE_LIKE_NAME.match(name) and name != "LICENSE"]

        self.assertEqual(names, [])

    def test_no_licence_like_file_name_anywhere_in_the_shipped_source_trees(self):
        found = []
        for root in SOURCE_ROOTS:
            for directory, _, files in os.walk(os.path.join(REPO_ROOT, root)):
                found.extend(os.path.join(directory, name) for name in files if LICENCE_LIKE_NAME.match(name))

        self.assertEqual(found, [])

    def test_no_spdx_header_in_any_python_source_file(self):
        offenders = []
        for root in SOURCE_ROOTS:
            for directory, _, files in os.walk(os.path.join(REPO_ROOT, root)):
                for name in files:
                    if name.endswith(".py") and SPDX_TAG.encode("ascii") in read_bytes(os.path.join(directory, name)):
                        offenders.append(os.path.join(directory, name))

        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
