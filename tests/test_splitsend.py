"""Unit tests for SplitSend core math, plan hashing, and journal chain.

Run: python3 -m unittest discover -s tests -v
(No network, no SDK needed: core logic is pure stdlib.)
"""
import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from splitsend import (  # noqa: E402
    GENESIS_HASH, Recipient, canonical_plan, journal_entry,
    parse_xlm_to_stroops, plan_hash, split_stroops, stroops_to_xlm,
    verify_journal,
)

R = [Recipient("savings", "G_SAVINGS", 5000),
     Recipient("gas-fund", "G_GAS", 3000),
     Recipient("donation", "G_DONATION", 2000)]


class SplitMath(unittest.TestCase):
    def test_awkward_total_exact(self):
        # 1.0000001 XLM: the extra stroop goes to the largest remainder.
        self.assertEqual(split_stroops(10_000_001, R),
                         [5_000_001, 3_000_000, 2_000_000])

    def test_demo_total_exact(self):
        parts = split_stroops(100_000_001, R)
        self.assertEqual(sum(parts), 100_000_001)
        self.assertEqual(parts, [50_000_001, 30_000_000, 20_000_000])

    def test_one_stroop(self):
        self.assertEqual(split_stroops(1, R), [1, 0, 0])

    def test_zero_total(self):
        self.assertEqual(split_stroops(0, R), [0, 0, 0])

    def test_random_totals_always_exact(self):
        rng = random.Random(20261214)
        for _ in range(500):
            total = rng.randrange(0, 10**12)
            parts = split_stroops(total, R)
            self.assertEqual(sum(parts), total)
            for part, r in zip(parts, R):  # within 1 stroop of exact share
                self.assertLessEqual(abs(part * 10_000 - total * r.percent_bp),
                                     10_000)

    def test_random_recipient_sets(self):
        rng = random.Random(7)
        for _ in range(200):
            n = rng.randrange(1, 9)
            cuts = sorted(rng.sample(range(1, 10_000), n - 1)) if n > 1 else []
            bps = [b - a for a, b in zip([0] + cuts, cuts + [10_000])]
            recips = [Recipient(f"r{i}", f"G_{i}", bp)
                      for i, bp in enumerate(bps)]
            total = rng.randrange(0, 10**10)
            self.assertEqual(sum(split_stroops(total, recips)), total)

    def test_rejects_bad_percent_sum(self):
        with self.assertRaises(ValueError):
            split_stroops(100, [Recipient("a", "G_A", 5000)])

    def test_rejects_negative_total(self):
        with self.assertRaises(ValueError):
            split_stroops(-1, R)

    def test_rejects_duplicate_accounts(self):
        dup = [Recipient("a", "G_SAME", 5000), Recipient("b", "G_SAME", 5000)]
        with self.assertRaises(ValueError):
            split_stroops(100, dup)


class AmountParsing(unittest.TestCase):
    def test_parse_exact(self):
        self.assertEqual(parse_xlm_to_stroops("10.0000001"), 100_000_001)
        self.assertEqual(parse_xlm_to_stroops("1"), 10_000_000)
        self.assertEqual(parse_xlm_to_stroops("0.0000001"), 1)

    def test_format_exact(self):
        self.assertEqual(stroops_to_xlm(100_000_001), "10.0000001")
        self.assertEqual(stroops_to_xlm(1), "0.0000001")
        self.assertEqual(stroops_to_xlm(-5), "-0.0000005")

    def test_roundtrip(self):
        for stroops in [0, 1, 9_999_999, 100_000_001, 10**12 + 3]:
            self.assertEqual(parse_xlm_to_stroops(stroops_to_xlm(stroops)),
                             stroops)

    def test_rejects_too_many_decimals_and_floats(self):
        with self.assertRaises(ValueError):
            parse_xlm_to_stroops("1.00000001")
        with self.assertRaises(ValueError):
            parse_xlm_to_stroops("-1.0")


class PlanAndJournal(unittest.TestCase):
    def _plan(self, total=100_000_001):
        return canonical_plan(total, R, split_stroops(total, R))

    def test_plan_hash_is_32_bytes(self):
        self.assertEqual(len(bytes.fromhex(plan_hash(self._plan()))), 32)

    def test_plan_deterministic(self):
        self.assertEqual(self._plan(), self._plan())
        self.assertEqual(plan_hash(self._plan()), plan_hash(self._plan()))

    def test_journal_chain_verifies(self):
        e1 = journal_entry(GENESIS_HASH, self._plan(), "a" * 64)
        e2 = journal_entry(e1["entry_hash"], self._plan(50_000_000), "b" * 64)
        self.assertTrue(verify_journal([e1, e2]))

    def test_journal_tamper_detected(self):
        e1 = journal_entry(GENESIS_HASH, self._plan(), "a" * 64)
        tampered = json.loads(json.dumps(e1))
        tampered["plan"]["recipients"][0]["stroops"] += 1
        self.assertFalse(verify_journal([tampered]))
        tampered2 = json.loads(json.dumps(e1))
        tampered2["tx_hash"] = "c" * 64
        self.assertFalse(verify_journal([tampered2]))


if __name__ == "__main__":
    unittest.main()
