# SplitSend — one payment, split atomically, with public proof

**Stellar Hacks: Full Orbit entry.** Built during the hackathon window
(14 Dec 2026 16:00 UTC – 29 Dec 2026 20:00 UTC) on Stellar **testnet**.
No real funds are used anywhere; accounts are funded by friendbot.

## The problem

A beginner freelancer (this project comes from an Indonesian gig worker
splitting small, irregular crypto income) receives money in lumps and then
has to remember to move it around: some for savings, some kept aside for
transaction fees ("gas fund"), some for donation. Manual transfers get
skipped, amounts get rounded, and afterwards nobody can prove the split
followed the rule that was promised.

## What SplitSend does

One amount is split by a fixed percentage rule (default **50% savings /
30% gas fund / 20% donation**, editable in `config.json` — no code change
needed) inside a **single multi-operation Stellar transaction**. Stellar
transactions are atomic: either every payment lands or none of them does.
There is no half-split state.

The split itself is the easy part; the product is the **proof**:

1. **Plan-bound memo.** The split plan (recipients, percentages, exact
   stroop amounts) is canonical JSON. Its SHA-256 — exactly 32 bytes —
   goes into the transaction's memo hash, so the on-chain transaction is
   bound to the precise plan it executed.
2. **Hash-chained journal.** `entry = sha256(prev | plan_hash | tx_hash)`,
   appended to `journal.json`. Anyone with the published plan and the tx
   hash can recompute the chain and detect tampering. (The memo cannot
   contain the tx hash — it only exists after submission — so the memo
   binds the plan, and the journal binds the transaction afterwards.
   That ordering is deliberate and documented, not hidden.)
3. **Live dashboard.** `dashboard.html` shows the plan and re-reads the
   transaction from Horizon testnet in the browser, checking that the
   memo hash still equals the plan hash.

Math is exact: percentages are basis points, amounts are integer stroops
(1 XLM = 10,000,000 stroops), split by the largest-remainder method, so
the parts always sum **exactly** to the total — no dust created or lost,
even for awkward totals like 10.0000001 XLM (the extra stroop goes to the
largest remainder, deterministically).

## Run it (one command, clean clone)

```bash
./run_demo.sh
```

That creates a venv, installs the pinned SDK, runs the unit tests, creates
fresh testnet accounts via friendbot, submits a real multi-payment split
transaction, verifies it independently against Horizon, appends to the
journal, and regenerates `evidence.json` + `dashboard.html`.
Requirements: Python 3.10+ and internet access. Testnet only.

Other commands:

```bash
.venv/bin/python splitsend.py plan       # dry-run the split math
.venv/bin/python splitsend.py verify     # re-check evidence vs Horizon
.venv/bin/python splitsend.py dashboard  # regenerate dashboard.html
.venv/bin/python -m unittest discover -s tests -v
```

## Proof from the first in-window run (14 Dec 2026)

- Tx hash: `882a5b3365ccfc831ff251fe3e0793c7c5b026e4119ca5f646ec0aa5ee62c6e6`
- Explorer: https://stellar.expert/explorer/testnet/tx/882a5b3365ccfc831ff251fe3e0793c7c5b026e4119ca5f646ec0aa5ee62c6e6
- Ledger 6248453, fee 300 stroops, 3 payment operations:
  5.0000001 / 3.0000000 / 2.0000000 XLM (total 10.0000001 XLM)
- Plan hash (memo hash): `169f9204136d365a30cd606fce2ffbcaaed12249dde7f84d07daa1fae0678d89`
- Recipient balance deltas matched the plan to the stroop; sender delta
  was exactly −(total + fee). Full record in `evidence.json`, chain in
  `journal.json`. Re-check any time with `splitsend.py verify` — the
  verifier uses only the Python standard library against Horizon, not
  the SDK that submitted the transaction.

## Tech choices (decided from evidence, 14 Dec 2026)

- **Python + `stellar-sdk==17.0.2`**: chosen after a clean venv install
  test on day one of the window (the alternative was Node). Core split
  math, hashing, journal, and Horizon verification are pure stdlib; the
  SDK is used only to build/sign/submit the transaction.
- **Classic multi-operation payments, no Soroban**: the split needs no
  contract state, and classic operations keep fees at 100 stroops/op.
- Pre-flight balance check (total + fee) before building, because one
  failing operation fails the whole atomic transaction.
- Submit timeouts are handled by precomputing the tx hash and checking
  Horizon before resubmitting the identical envelope (same sequence
  number, so it can land at most once). Friendbot note: it sits behind
  Cloudflare and rejects the default Python-urllib User-Agent with 403;
  the code identifies itself as `SplitSend/1.0`.
- Secrets: demo generates throwaway testnet keys, stored only in
  `.secrets.json` (gitignored, mode 600). Only public keys and tx hashes
  are published.

## Honest status / not done yet

- Testnet only. Mainnet use would need real-key handling and is out of
  scope for this hackathon entry.
- Recipients must already have Stellar accounts (friendbot creates them
  in the demo). Claimable balances ("send now, claim later") are a
  possible v2, not implemented.
- Public repo publication and the DoraHacks submission are done by the
  project owner personally; this codebase is submission-ready but the
  submission itself is pending at the time of writing.
- `spike/` is a pre-window feasibility spike (13 Dec, local math only,
  clearly marked) and is **not** claimed as hackathon work; everything
  else in this repo was built inside the window. `DESIGN.md` records the
  design decisions and an external critique that was partly accepted and
  partly rejected, with reasons.
