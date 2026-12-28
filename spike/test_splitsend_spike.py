"""Tests for the SplitSend spike. Run: python3 -m unittest discover -s spike -v"""
import copy
import random
import unittest

from splitsend_spike import (GENESIS_HASH, Recipient, canonical_plan,
                             journal_entry, plan_hash, split_stroops,
                             verify_journal)


def recips(*bps):
    return [Recipient(f"r{i}", f"G_{i}", bp) for i, bp in enumerate(bps)]


class SplitMath(unittest.TestCase):
    def test_exact_50_30_20(self):
        self.assertEqual(split_stroops(100_000_000, recips(5000, 3000, 2000)),
                         [50_000_000, 30_000_000, 20_000_000])

    def test_awkward_total_largest_remainder(self):
        # 10_000_001 * 50/30/20% = 5_000_000.5 / 3_000_000.3 / 2_000_000.2
        # leftover 1 stroop goes to the largest remainder (tabungan).
        self.assertEqual(split_stroops(10_000_001, recips(5000, 3000, 2000)),
                         [5_000_001, 3_000_000, 2_000_000])

    def test_one_stroop(self):
        parts = split_stroops(1, recips(5000, 3000, 2000))
        self.assertEqual(sum(parts), 1)
        self.assertEqual(parts, [1, 0, 0])

    def test_zero_total(self):
        self.assertEqual(split_stroops(0, recips(5000, 5000)), [0, 0])

    def test_sum_always_exact_random(self):
        rng = random.Random(20261213)
        for _ in range(500):
            n = rng.randint(1, 8)
            cuts = sorted(rng.randint(0, 10_000) for _ in range(n - 1))
            bps, prev = [], 0
            for c in cuts + [10_000]:
                bps.append(c - prev)
                prev = c
            total = rng.randint(0, 10**12)
            parts = split_stroops(total, recips(*bps))
            self.assertEqual(sum(parts), total)
            for bp, p in zip(bps, parts):
                exact = total * bp / 10_000
                self.assertLess(abs(p - exact), 1)

    def test_rejects_bad_percent_sum(self):
        with self.assertRaises(ValueError):
            split_stroops(100, recips(5000, 3000))

    def test_rejects_negative(self):
        with self.assertRaises(ValueError):
            split_stroops(-1, recips(10_000))


class Journal(unittest.TestCase):
    def _entry(self, prev=GENESIS_HASH, tx="a" * 64):
        r = recips(5000, 3000, 2000)
        parts = split_stroops(10_000_001, r)
        return journal_entry(prev, canonical_plan(10_000_001, r, parts), tx)

    def test_plan_hash_is_32_bytes(self):
        self.assertEqual(len(bytes.fromhex(plan_hash("{}"))), 32)

    def test_chain_verifies(self):
        e1 = self._entry()
        e2 = self._entry(prev=e1["entry_hash"], tx="b" * 64)
        self.assertTrue(verify_journal([e1, e2]))

    def test_tampered_stroops_detected(self):
        e = self._entry()
        bad = copy.deepcopy(e)
        bad["plan"]["recipients"][0]["stroops"] += 1
        self.assertFalse(verify_journal([bad]))

    def test_tampered_tx_hash_detected(self):
        e = self._entry()
        bad = copy.deepcopy(e)
        bad["tx_hash"] = "c" * 64
        self.assertFalse(verify_journal([bad]))

    def test_reordered_chain_detected(self):
        e1 = self._entry()
        e2 = self._entry(prev=e1["entry_hash"], tx="b" * 64)
        self.assertFalse(verify_journal([e2, e1]))


if __name__ == "__main__":
    unittest.main()
