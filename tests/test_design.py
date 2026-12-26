import unittest
from collections import Counter

from analysis.summary import paired_effect, quant
from load.matrix import plan
from load.scenarios import Scenario


class DesignTests(unittest.TestCase):
    def test_runs(self):
        runs = list(plan())
        self.assertEqual(len(set(runs)), 399)
        self.assertEqual(len(runs), 399)
        self.assertEqual(runs, list(plan()))
        self.assertEqual(Counter(row[4] for row in runs), {8: 387, 2: 6, 32: 6})

    def test_keys_and_operation_order(self):
        for profile in "RMW":
            for warm in [False, True]:
                user = Scenario(profile, 499, 1, warm)
                present = False
                for _ in range(1000):
                    op, key = user.next_operation()
                    base = 4000 if warm else 0
                    if op == 0:
                        self.assertTrue(base <= key < base + 3000)
                    elif op == 2:
                        self.assertEqual(key, base + 3499)
                    else:
                        self.assertEqual(op, 3 if present else 1)
                        self.assertEqual(key, base + 20499)
                        present = not present
                    user.accept(op)

    def test_nearest_rank(self):
        self.assertEqual(quant(Counter(i * 1000 for i in range(1, 101)), 0.95), 95)

    def test_sign_test(self):
        rows = [({"rps": 110}, {"rps": 100})] * 10
        result = paired_effect(rows, "rps")
        self.assertAlmostEqual(result["effect"], 10)
        self.assertEqual(result["p"], 2 / 1024)
        self.assertEqual(paired_effect([({"rps": 1}, {"rps": 1})], "rps")["p"], 1)
