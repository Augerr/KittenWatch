import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scrapper import age_in_months


class AgeParsingTests(unittest.TestCase):
    def test_months(self):
        self.assertEqual(age_in_months("2 months old"), 2)

    def test_years(self):
        self.assertEqual(age_in_months("1 year old"), 12)

    def test_weeks(self):
        self.assertAlmostEqual(age_in_months("8 weeks old"), 1.846, places=3)

    def test_unknown(self):
        self.assertIsNone(age_in_months("Age unknown"))


if __name__ == "__main__":
    unittest.main()
