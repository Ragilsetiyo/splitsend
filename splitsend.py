#!/usr/bin/env python3
"""SplitSend — split one Stellar payment into many, atomically, with proof.

Built during the Stellar Hacks: Full Orbit hackathon window
(14 Dec 2026 16:00 UTC - 29 Dec 2026 20:00 UTC). Testnet only; no real funds.

Idea: a beginner freelancer receives small, irregular income. Instead of
manually moving money around afterwards, one incoming amount is split by a
fixed percentage rule (e.g. 50% savings / 30% gas fund / 20% donation) in a
SINGLE multi-operation Stellar transaction: either every payment succeeds
or none of them does.

Three layers of public proof (the product is the proof, not just the split):
1. The split plan is canonical JSON; its SHA-256 (32 bytes) goes into the
   transaction's memo hash, binding the on-chain tx to the exact plan.
2. A hash-chained journal: entry = sha256(prev | plan_hash | tx_hash).
   Anyone can recompute it from the published plan + tx hash and detect
   tampering. (The memo cannot contain the tx hash — it only exists after
   submission — so the memo binds the plan and the journal binds the tx.)
3. A dashboard that re-reads the transaction from Horizon testnet live.

Math: percentages are basis points (5000 = 50.00%), amounts are integer
stroops (1 XLM = 10_000_000 stroops), split by the largest-remainder method
so the parts always sum EXACTLY to the total — no dust created or lost.

Usage:
    python3 splitsend.py demo       # fresh testnet accounts, real split tx
    python3 splitsend.py verify     # re-check evidence.json against Horizon
    python3 splitsend.py dashboard  # regenerate dashboard.html from evidence
    python3 splitsend.py plan       # dry-run the split math from config.json
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

STROOPS_PER_XLM = 10_000_000
GENESIS_HASH = "0" * 64
HORIZON = "https://horizon-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"
ROOT = Path(__file__).resolve().parent


# --------------------------------------------------------------------------
# Core split math (pure, unit-tested)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Recipient:
    label: str
    account: str  # Stellar account id (G...)
    percent_bp: int  # basis points: 5000 = 50.00%


def split_stroops(total_stroops: int, recipients: list[Recipient]) -> list[int]:
    """Largest-remainder split. Sum of parts == total_stroops, always."""
    if not isinstance(total_stroops, int) or isinstance(total_stroops, bool):
        raise ValueError("total_stroops must be an int")
    if total_stroops < 0:
        raise ValueError("total_stroops must be >= 0")
    if not recipients:
        raise ValueError("need at least one recipient")
    total_bp = sum(r.percent_bp for r in recipients)
    if total_bp != 10_000:
        raise ValueError(f"percents must sum to 10000 bp, got {total_bp}")
    if any(r.percent_bp < 0 for r in recipients):
        raise ValueError("percent_bp must be >= 0")
    if len({r.account for r in recipients}) != len(recipients):
        raise ValueError("recipient accounts must be unique")

    floors, remainders = [], []
    for r in recipients:
        numerator = total_stroops * r.percent_bp  # over 10000
        floors.append(numerator // 10_000)
        remainders.append(numerator % 10_000)

    leftover = total_stroops - sum(floors)  # 0 <= leftover < len(recipients)
    # One extra stroop to the largest remainders; ties by recipient order,
    # so the result is fully deterministic.
    order = sorted(range(len(recipients)), key=lambda i: (-remainders[i], i))
    parts = list(floors)
    for i in order[:leftover]:
        parts[i] += 1
    assert sum(parts) == total_stroops
    return parts


def parse_xlm_to_stroops(text: str) -> int:
    """Exact decimal-string -> stroops. No floats anywhere near money."""
    text = text.strip()
    if text.startswith("-"):
        raise ValueError("amount must not be negative")
    whole, dot, frac = text.partition(".")
    if not whole.isdigit() or (dot and (not frac.isdigit() or len(frac) > 7)):
        raise ValueError(f"invalid XLM amount: {text!r} (max 7 decimals)")
    return int(whole) * STROOPS_PER_XLM + int((frac + "0000000")[:7] or 0)


def stroops_to_xlm(stroops: int) -> str:
    """Exact stroops -> decimal string with 7 places (Stellar amount format)."""
    sign = "-" if stroops < 0 else ""
    whole, frac = divmod(abs(stroops), STROOPS_PER_XLM)
    return f"{sign}{whole}.{frac:07d}"


def canonical_plan(total_stroops: int, recipients: list[Recipient],
                   parts: list[int], asset: str = "native") -> str:
    """Deterministic plan JSON: sorted keys, fixed separators."""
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
    """SHA-256 hex (64 chars = 32 bytes, exactly a Stellar memo hash)."""
    return hashlib.sha256(plan_json.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# Hash-chained journal (pure, unit-tested)
# --------------------------------------------------------------------------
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
        recips = [Recipient(r["label"], r["account"], r["percent_bp"])
                  for r in e["plan"]["recipients"]]
        if split_stroops(e["plan"]["total_stroops"], recips) != \
                [r["stroops"] for r in e["plan"]["recipients"]]:
            return False
        prev = e["entry_hash"]
    return True


# --------------------------------------------------------------------------
# Horizon / friendbot reads (stdlib only — verification must not depend on
# the same SDK that submitted the transaction)
# --------------------------------------------------------------------------
def http_get_json(url: str, timeout: int = 30) -> dict:
    # Friendbot sits behind Cloudflare, which 403s the default
    # Python-urllib User-Agent; identify ourselves honestly instead.
    req = urllib.request.Request(url, headers={
        "Accept": "application/json", "User-Agent": "SplitSend/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def horizon_account_balance_stroops(account: str) -> int:
    data = http_get_json(f"{HORIZON}/accounts/{account}")
    for bal in data["balances"]:
        if bal["asset_type"] == "native":
            return parse_xlm_to_stroops(bal["balance"])
    raise RuntimeError(f"no native balance for {account}")


def fund_with_friendbot(account: str, attempts: int = 5) -> None:
    url = f"{FRIENDBOT}/?addr={urllib.parse.quote(account)}"
    last = None
    for i in range(attempts):
        try:
            http_get_json(url, timeout=60)
            return
        except urllib.error.HTTPError as exc:  # already funded counts as ok
            if exc.code == 400:
                try:
                    horizon_account_balance_stroops(account)
                    return
                except Exception:
                    pass
            last = exc
        except Exception as exc:  # transient network / friendbot hiccup
            last = exc
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"friendbot failed for {account}: {last}")


def fetch_tx(tx_hash: str, attempts: int = 10) -> dict:
    last = None
    for i in range(attempts):
        try:
            return http_get_json(f"{HORIZON}/transactions/{tx_hash}")
        except Exception as exc:
            last = exc
            time.sleep(2)
    raise RuntimeError(f"tx {tx_hash} not readable from Horizon: {last}")


def fetch_operations(tx_hash: str) -> list[dict]:
    data = http_get_json(
        f"{HORIZON}/transactions/{tx_hash}/operations?limit=100&order=asc")
    return data["_embedded"]["records"]


def memo_hash_hex(tx: dict) -> str | None:
    """Horizon returns hash memos base64-encoded; normalize to hex."""
    if tx.get("memo_type") != "hash" or not tx.get("memo"):
        return None
    return base64.b64decode(tx["memo"]).hex()


def verify_against_horizon(plan: dict, tx_hash: str) -> dict:
    """Independent check: plan vs what Horizon says actually happened."""
    plan_json = json.dumps(plan, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False)
    expected_hash = plan_hash(plan_json)
    tx = fetch_tx(tx_hash)
    ops = [o for o in fetch_operations(tx_hash) if o["type"] == "payment"]
    checks = {
        "tx_successful": bool(tx.get("successful")),
        "memo_hash_matches_plan": memo_hash_hex(tx) == expected_hash,
        "operation_count_matches": len(ops) == len(plan["recipients"]),
        "payments_match_plan": all(
            op["to"] == r["account"]
            and op["asset_type"] == "native"
            and parse_xlm_to_stroops(op["amount"]) == r["stroops"]
            for op, r in zip(ops, plan["recipients"])),
        "parts_sum_to_total":
            sum(r["stroops"] for r in plan["recipients"])
            == plan["total_stroops"],
    }
    return {"tx_hash": tx_hash, "ledger": tx.get("ledger"),
            "fee_charged_stroops": int(tx.get("fee_charged", 0)),
            "plan_hash": expected_hash, "checks": checks,
            "all_ok": all(checks.values())}


# --------------------------------------------------------------------------
# Demo: fresh testnet accounts -> one atomic multi-payment split tx
# --------------------------------------------------------------------------
def load_config() -> dict:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def cmd_plan() -> int:
    cfg = load_config()
    total = parse_xlm_to_stroops(cfg["total_xlm"])
    recips = [Recipient(r["label"], r.get("account", f"G_{r['label']}"),
                        r["percent_bp"]) for r in cfg["recipients"]]
    parts = split_stroops(total, recips)
    print(f"Total {stroops_to_xlm(total)} XLM ({total} stroops)")
    for r, p in zip(recips, parts):
        print(f"  {r.label:<12} {r.percent_bp / 100:5.2f}%  "
              f"{stroops_to_xlm(p)} XLM ({p} stroops)")
    print(f"Sum exact: {sum(parts) == total}")
    return 0


def cmd_demo() -> int:
    from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder

    cfg = load_config()
    total = parse_xlm_to_stroops(cfg["total_xlm"])

    sender = Keypair.random()
    recipient_keys = [(r["label"], r["percent_bp"], Keypair.random())
                      for r in cfg["recipients"]]
    print("Creating testnet accounts via friendbot (free, no real funds)...")
    fund_with_friendbot(sender.public_key)
    for label, _, kp in recipient_keys:
        fund_with_friendbot(kp.public_key)
        print(f"  funded {label}: {kp.public_key}")
    print(f"  funded sender: {sender.public_key}")

    # Secrets stay local only, never in git (see .gitignore).
    secrets_path = ROOT / ".secrets.json"
    secrets_path.write_text(json.dumps({
        "network": "testnet",
        "sender": sender.secret,
        "recipients": {label: kp.secret for label, _, kp in recipient_keys},
    }, indent=2), encoding="utf-8")
    os.chmod(secrets_path, 0o600)

    recipients = [Recipient(label, kp.public_key, bp)
                  for label, bp, kp in recipient_keys]
    parts = split_stroops(total, recipients)
    plan_json = canonical_plan(total, recipients, parts)
    ph = plan_hash(plan_json)
    print(f"\nSplit plan: {stroops_to_xlm(total)} XLM, plan hash {ph}")
    for r, p in zip(recipients, parts):
        print(f"  {r.label:<12} {r.percent_bp / 100:5.2f}%  "
              f"{stroops_to_xlm(p)} XLM")

    # Pre-flight: one failing operation fails the whole (atomic) tx, so
    # check balance covers total + fee before building anything.
    server = Server(HORIZON)
    base_fee = server.fetch_base_fee()
    fee_estimate = base_fee * len(recipients)
    balance = horizon_account_balance_stroops(sender.public_key)
    if balance < total + fee_estimate:
        raise RuntimeError(
            f"insufficient balance: {balance} < {total} + {fee_estimate}")
    print(f"Pre-flight ok: balance {stroops_to_xlm(balance)} XLM, "
          f"fee estimate {fee_estimate} stroops")

    balances_before = {r.label: horizon_account_balance_stroops(r.account)
                       for r in recipients}
    sender_before = balance

    builder = TransactionBuilder(
        source_account=server.load_account(sender.public_key),
        network_passphrase=Network.TESTNET_NETWORK_PASSPHRASE,
        base_fee=base_fee,
    ).add_hash_memo(ph)
    for r, p in zip(recipients, parts):
        builder.append_payment_op(r.account, Asset.native(),
                                  stroops_to_xlm(p))
    tx = builder.set_timeout(300).build()
    tx.sign(sender)
    # The hash is known before submission, so a submit timeout is never
    # ambiguous: check Horizon for this exact hash before retrying, and
    # only ever resubmit the identical envelope (same sequence number,
    # so it can land at most once).
    tx_hash = tx.hash().hex()
    print("\nSubmitting one multi-payment transaction to testnet...")
    print(f"Tx hash (precomputed): {tx_hash}")
    for attempt in range(1, 4):
        try:
            server.submit_transaction(tx)
            break
        except Exception as exc:
            print(f"  submit attempt {attempt} error: {type(exc).__name__}; "
                  "checking Horizon for the tx...")
            try:
                fetch_tx(tx_hash, attempts=5)
                print("  tx already on Horizon; not resubmitting.")
                break
            except RuntimeError:
                if attempt == 3:
                    raise
                print("  not on Horizon yet; resubmitting same envelope.")
    print(f"Tx hash: {tx_hash}")
    print(f"Explorer: https://stellar.expert/explorer/testnet/tx/{tx_hash}")

    # Independent verification straight from Horizon (stdlib, no SDK).
    verification = verify_against_horizon(json.loads(plan_json), tx_hash)
    balances_after = {r.label: horizon_account_balance_stroops(r.account)
                      for r in recipients}
    sender_after = horizon_account_balance_stroops(sender.public_key)
    deltas = {r.label: balances_after[r.label] - balances_before[r.label]
              for r in recipients}
    deltas_ok = all(deltas[r.label] == p for r, p in zip(recipients, parts))
    sender_delta = sender_after - sender_before
    sender_ok = sender_delta == -(total + verification["fee_charged_stroops"])
    print(f"Horizon checks: {verification['checks']}")
    print(f"Recipient balance deltas exact: {deltas_ok} {deltas}")
    print(f"Sender delta {sender_delta} stroops "
          f"(total+fee = {total + verification['fee_charged_stroops']}): "
          f"{sender_ok}")
    if not (verification["all_ok"] and deltas_ok and sender_ok):
        raise RuntimeError("verification failed — see checks above")

    # Append to the hash-chained journal (public proof, no secrets).
    journal_path = ROOT / "journal.json"
    journal = (json.loads(journal_path.read_text(encoding="utf-8"))
               if journal_path.exists() else [])
    if journal and not verify_journal(journal):
        raise RuntimeError("existing journal.json fails verification")
    prev = journal[-1]["entry_hash"] if journal else GENESIS_HASH
    entry = journal_entry(prev, plan_json, tx_hash)
    journal.append(entry)
    journal_path.write_text(json.dumps(journal, indent=2), encoding="utf-8")
    assert verify_journal(journal)

    evidence = {
        "network": "testnet",
        "horizon": HORIZON,
        "sender": sender.public_key,
        "plan": json.loads(plan_json),
        "plan_hash": ph,
        "tx_hash": tx_hash,
        "ledger": verification["ledger"],
        "fee_charged_stroops": verification["fee_charged_stroops"],
        "recipient_balance_deltas_stroops": deltas,
        "sender_delta_stroops": sender_delta,
        "horizon_checks": verification["checks"],
        "journal_entry_hash": entry["entry_hash"],
        "explorer": f"https://stellar.expert/explorer/testnet/tx/{tx_hash}",
    }
    (ROOT / "evidence.json").write_text(
        json.dumps(evidence, indent=2), encoding="utf-8")
    cmd_dashboard()
    print("\nWrote evidence.json, journal.json, dashboard.html")
    print("All checks passed.")
    return 0


def cmd_verify() -> int:
    evidence = json.loads((ROOT / "evidence.json").read_text(encoding="utf-8"))
    result = verify_against_horizon(evidence["plan"], evidence["tx_hash"])
    journal = json.loads((ROOT / "journal.json").read_text(encoding="utf-8"))
    journal_ok = verify_journal(journal)
    print(json.dumps(result, indent=2))
    print(f"Journal ({len(journal)} entries) verifies: {journal_ok}")
    ok = result["all_ok"] and journal_ok
    print("VERIFY OK" if ok else "VERIFY FAILED")
    return 0 if ok else 1


def cmd_dashboard() -> int:
    evidence = json.loads((ROOT / "evidence.json").read_text(encoding="utf-8"))
    journal = json.loads((ROOT / "journal.json").read_text(encoding="utf-8"))
    rows = "\n".join(
        f"<tr><td>{r['label']}</td><td>{r['percent_bp'] / 100:.2f}%</td>"
        f"<td>{stroops_to_xlm(r['stroops'])} XLM</td>"
        f"<td class='mono'>{r['account']}</td></tr>"
        for r in evidence["plan"]["recipients"])
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>SplitSend — testnet proof</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;
padding:0 1rem;line-height:1.5;color:#1a1a2e;background:#fafaf7}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;
padding:.45rem .6rem;text-align:left}}.mono{{font-family:monospace;
font-size:.78rem;word-break:break-all}}.ok{{color:#0a7d2c;font-weight:700}}
.card{{background:#fff;border:1px solid #ddd;border-radius:10px;padding:1rem 1.2rem}}
</style></head><body>
<h1>SplitSend — one payment, split atomically, with proof</h1>
<p>One Stellar testnet transaction split
<b>{stroops_to_xlm(evidence['plan']['total_stroops'])} XLM</b> by a fixed
percentage rule. Either every payment lands or none does. The transaction's
memo hash binds it to the exact split plan below, and a hash-chained journal
({len(journal)} entr{'y' if len(journal) == 1 else 'ies'}) binds the plan to
the transaction — anyone can recompute both.</p>
<div class="card">
<h2>Split plan</h2>
<table><tr><th>Bucket</th><th>Share</th><th>Amount</th><th>Account</th></tr>
{rows}</table>
<p>Plan hash (memo hash): <span class="mono">{evidence['plan_hash']}</span></p>
<p>Sender: <span class="mono">{evidence['sender']}</span></p>
<p>Tx: <a href="{evidence['explorer']}">{evidence['tx_hash']}</a>
(ledger {evidence['ledger']}, fee {evidence['fee_charged_stroops']} stroops)</p>
<p>Live Horizon re-check: <span id="live">checking…</span></p>
</div>
<script>
const TX = "{evidence['tx_hash']}";
const PLAN_HASH = "{evidence['plan_hash']}";
fetch("{HORIZON}/transactions/" + TX).then(r => r.json()).then(tx => {{
  const raw = atob(tx.memo);
  const hex = [...raw].map(c => c.charCodeAt(0).toString(16).padStart(2, "0")).join("");
  const ok = tx.successful && tx.memo_type === "hash" && hex === PLAN_HASH;
  document.getElementById("live").innerHTML = ok
    ? "<span class='ok'>OK — Horizon confirms tx success and memo hash = plan hash</span>"
    : "MISMATCH — do not trust this page";
}}).catch(e => document.getElementById("live").textContent =
  "Horizon unreachable right now (" + e + "); snapshot above was verified at build time.");
</script>
</body></html>
"""
    (ROOT / "dashboard.html").write_text(html, encoding="utf-8")
    print("Wrote dashboard.html")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", nargs="?", default="demo",
                        choices=["demo", "verify", "dashboard", "plan"])
    args = parser.parse_args(argv)
    return {"demo": cmd_demo, "verify": cmd_verify,
            "dashboard": cmd_dashboard, "plan": cmd_plan}[args.command]()


if __name__ == "__main__":
    sys.exit(main())
