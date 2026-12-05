import platform
import sqlite3
import unittest

from hermes_second_brain.sqlite_fts5 import SqliteFts5Probe
from hermes_second_brain.usecases.ports import Fts5Availability


def connect_that_fails():
    raise sqlite3.OperationalError("unable to open database file")


class SqliteFts5ProbeTest(unittest.TestCase):
    def test_reports_availability_of_the_real_runtime(self):
        availability = SqliteFts5Probe().probe()

        self.assertEqual(
            availability,
            Fts5Availability(True, f"SQLite {sqlite3.sqlite_version}; Python {platform.python_version()}"),
        )

    def test_reports_unavailability_with_the_failure_detail(self):
        availability = SqliteFts5Probe(connect=connect_that_fails).probe()

        self.assertEqual(
            availability,
            Fts5Availability(False, f"unable to open database file; Python {platform.python_version()}"),
        )


if __name__ == "__main__":
    unittest.main()
