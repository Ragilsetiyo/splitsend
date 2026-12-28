#!/usr/bin/env python3
"""SplitSend feasibility spike (pre-window, 13 Dec 2026).

NOT submission code: the hackathon window opens 14 Dec 2026 16:00 UTC and
only work done during the hackathon is scored. This spike only proves the
split math + journal design locally with the Python standard library, so the
in-window build starts from verified decisions instead of guesses.

What it proves:
1. Percentage splits in integer stroops (1 XLM = 10_000_000 stroops) using
   the largest-remainder method: parts always sum EXACTLY to the total,
   no dust created or destroyed.
2. A canonical split-plan JSON whose SHA-256 fits Stellar's 32-byte memo
   hash, binding the on-chain transaction to the off-chain plan.
3. A hash-chained journal: entry_hash = sha256(prev_hash | plan_hash | tx_hash).
   Anyone with the published plan + tx hash can recompute and detect tampering.

Run:  python3 spike/splitsend_spike.py
Test: python3 -m unittest discover -s spike -v
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

STROOPS_PER_XLM = 10_000_000
GENESIS_HASH = "0" * 64


@dataclass(frozen=True)
class Recipient:
    label: str
    account: str  # Stellar account id (G...), or a placeholder in the spike
    percent_bp: int  # basis points: 5000 = 50.00%


def split_stroops(total_stroops: int, recipients: list[Recipient]) -> list[int]:
    """Largest-remainder split. Sum of parts == total_stroops, always."""
    if total_stroops < 0:
        raise ValueError("total_stroops must be >= 0")
    if not recipients:
        raise ValueError("need at least one recipient")
    total_bp = sum(r.percent_bp for r in recipients)
    if total_bp != 10_000:
        raise ValueError(f"percents must sum to 10000 bp, got {total_bp}")
    if any(r.percent_bp < 0 for r in recipients):
        raise ValueError("percent_bp must be >= 0")

    floors, remainders = [], []
    for r in recipients:
        exact_numerator = total_stroops * r.percent_bp  # over 10000
        floors.append(exact_numerator // 10_000)
        remainders.append(exact_numerator % 10_000)

    leftover = total_stroops - sum(floors)
    # leftover < len(recipients): hand 1 stroop to largest remainders first;
    # ties broken by recipient order so the result is deterministic.
    order = sorted(range(len(recipients)), key=lambda i: (-remainders[i], i))
    parts = list(floors)
    for i in order[:leftover]:
        parts[i] += 1
    assert sum(parts) == total_stroops
    return parts


def canonical_plan(total_stroops: int, recipients: list[Recipient],
                   parts: list[int], asset: str = "native") -> str:
    """Deterministic JSON: sorted keys, no whitespace variance."""
    plan = {
        "asset": asset,
        "total_stroops": total_stroops,
        "recipients": [
            {"label": r.label, "account": r.account,
             "percent_bp": r.percent_bp, "stroops": p}
            for r, p in zip(recipients, parts)
        ],
    }
    return json.dumps(plan, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def plan_hash(plan_json: str) -> str:
    """SHA-256 hex (64 chars = 32 bytes, fits Stellar memo hash)."""
    return hashlib.sha256(plan_json.encode("utf-8")).hexdigest()


def journal_entry(prev_hash: str, plan_json: str, tx_hash: str) -> dict:
    ph = plan_hash(plan_json)
    entry_hash = hashlib.sha256(
        f"{prev_hash}|{ph}|{tx_hash}".encode("utf-8")).hexdigest()
    return {"prev_hash": prev_hash, "plan": json.loads(plan_json),
            "plan_hash": ph, "tx_hash": tx_hash, "entry_hash": entry_hash}


def verify_journal(entries: list[dict]) -> bool:
    prev = GENESIS_HASH
    for e in entries:
        plan_json = json.dumps(e["plan"], sort_keys=True,
                               separators=(",", ":"), ensure_ascii=False)
        rebuilt = journal_entry(prev, plan_json, e["tx_hash"])
        if rebuilt["plan_hash"] != e["plan_hash"]:
            return False
        if rebuilt["entry_hash"] != e["entry_hash"] or e["prev_hash"] != prev:
            return False
        # The plan itself must still be arithmetically exact.
        recips = [Recipient(r["label"], r["account"], r["percent_bp"])
                  for r in e["plan"]["recipients"]]
        if split_stroops(e["plan"]["total_stroops"], recips) != \
                [r["stroops"] for r in e["plan"]["recipients"]]:
            return False
        prev = e["entry_hash"]
    return True


def xlm(stroops: int) -> str:
    return f"{stroops / STROOPS_PER_XLM:.7f}".rstrip("0").rstrip(".") or "0"


def demo() -> None:
    recipients = [
        Recipient("tabungan", "G_PLACEHOLDER_TABUNGAN", 5000),
        Recipient("modal-gas", "G_PLACEHOLDER_GAS", 3000),
        Recipient("donasi", "G_PLACEHOLDER_DONASI", 2000),
    ]
    # Deliberately awkward total: 1.0000001 XLM forces remainder handling.
    total = 10_000_001
    parts = split_stroops(total, recipients)
    plan = canonical_plan(total, recipients, parts)
    print(f"Total: {total} stroops ({xlm(total)} XLM)")
    for r, p in zip(recipients, parts):
        print(f"  {r.label:<12} {r.percent_bp / 100:5.2f}%  "
              f"{p:>10} stroops  ({xlm(p)} XLM)")
    print(f"Sum of parts: {sum(parts)} stroops (exact: {sum(parts) == total})")
    print(f"Plan JSON: {plan}")
    print(f"Plan hash (memo hash, 32 bytes): {plan_hash(plan)}")

    fake_tx = "f" * 64  # placeholder; real testnet tx hash goes here in-window
    entry = journal_entry(GENESIS_HASH, plan, fake_tx)
    print(f"Journal entry hash: {entry['entry_hash']}")
    print(f"Journal verifies: {verify_journal([entry])}")
    tampered = json.loads(json.dumps(entry))
    tampered["plan"]["recipients"][0]["stroops"] += 1
    print(f"Tampered journal verifies (must be False): "
          f"{verify_journal([tampered])}")


if __name__ == "__main__":
    demo()
