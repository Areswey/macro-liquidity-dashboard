import unittest

from src.weekly import to_weekly_eop


class TestWeekly(unittest.TestCase):
    def test_weekly_eop_picks_last_date_in_week(self):
        pts = [
            ("2024-01-01", 1.0),  # Mon
            ("2024-01-03", 2.0),
            ("2024-01-05", 3.0),  # Fri
            ("2024-01-08", 4.0),  # next Mon
        ]
        out = to_weekly_eop(pts)
        self.assertEqual(out, [("2024-01-05", 3.0), ("2024-01-08", 4.0)])


if __name__ == "__main__":
  unittest.main()
