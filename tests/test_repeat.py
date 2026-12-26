import unittest

from analysis.repeat import compare, match
from load.repeat import subset


class RepeatTests(unittest.TestCase):
    def setUp(self):
        names = ("db", "mode", "n", "profile", "pool", "rep", "duration")
        self.base = [
            dict(zip(names, args), rps=100, p95=12, utc="2026-01-01") for args in subset()
        ]

    def test_completeness(self):
        self.assertEqual(len(match(self.base)), 27)
        with self.assertRaises(ValueError):
            match(self.base[:-1] + [self.base[0]])

    def test_matching(self):
        later = [dict(x, utc="2026-01-02", rps=110, p95=9) for x in reversed(self.base)]
        output = list(compare(self.base, later))
        self.assertEqual(len(output), 9)
        for row in output:
            self.assertEqual(row["pairs"], 3)
            self.assertAlmostEqual(row["rps_change_pct"], 10)
            self.assertAlmostEqual(row["p95_change_pct"], -25)
        with self.assertRaises(ValueError):
            list(compare(self.base, self.base))
