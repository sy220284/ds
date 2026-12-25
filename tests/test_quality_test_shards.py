"""Verify full module assignment before the CI sharded run."""
import unittest
from collections import Counter

from tools.quality_test_shards import plan_shards


class QualityShardTests(unittest.TestCase):
    def test_plan_assigns_every_module_once_and_balances_large_modules(self):
        modules = {"test_a": 10, "test_b": 7, "test_c": 3, "test_d": 1}
        shards = plan_shards(modules, 2)
        self.assertEqual(Counter(m for shard in shards for m in shard), Counter(modules.keys()))
        weights = [sum(modules[m] for m in shard) for shard in shards]
        self.assertLessEqual(abs(weights[0]-weights[1]), 3)

    def test_no_empty_workers_and_empty_suite_rejected(self):
        self.assertEqual(plan_shards({"test_a": 1}, 8), [["test_a"]])
        with self.assertRaises(ValueError):
            plan_shards({}, 2)
        with self.assertRaises(ValueError):
            plan_shards({"test_a": 1}, 0)
