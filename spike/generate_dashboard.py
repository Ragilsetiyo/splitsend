#!/usr/bin/env python3
"""Generate spike/dashboard.html from the spike's own computed numbers.

Numbers are derived by running the split math, never hand-typed, so the
dashboard cannot drift from the code. This is a local pre-window demo mock:
account ids and the tx hash are placeholders, clearly labelled in the page.
In-window, the same page shape will read real testnet data from Horizon.
"""
import html
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splitsend_spike import (GENESIS_HASH, Recipient, canonical_plan,
                             journal_entry, split_stroops, verify_journal, xlm)

recipients = [
    Recipient("tabungan", "G_PLACEHOLDER_TABUNGAN", 5000),
    Recipient("modal-gas", "G_PLACEHOLDER_GAS", 3000),
    Recipient("donasi", "G_PLACEHOLDER_DONASI", 2000),
]
total = 10_000_001
parts = split_stroops(total, recipients)
plan = canonical_plan(total, recipients, parts)
entry = journal_entry(GENESIS_HASH, plan, "f" * 64)

rows = "\n".join(
    f"<tr><td>{html.escape(r.label)}</td><td>{r.percent_bp / 100:.2f}%</td>"
    f"<td>{p:,}</td><td>{xlm(p)} XLM</td></tr>"
    for r, p in zip(recipients, parts))

page = f"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8">
<title>SplitSend — demo lokal (spike pra-jendela)</title>
<style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;padding:.4rem .6rem;text-align:left}}
code{{word-break:break-all}}.warn{{background:#fff3cd;padding:.6rem;border-radius:6px}}</style></head>
<body>
<h1>SplitSend — satu pembayaran, terbelah otomatis</h1>
<p class="warn">DEMO LOKAL / SPIKE PRA-JENDELA (13 Des 2026). Akun dan tx hash
masih placeholder; belum ada transaksi testnet. Versi lomba dibangun di dalam
jendela hackathon (14–29 Des 2026) dan akan membaca data testnet asli.</p>
<p>Total masuk: <b>{total:,} stroops ({xlm(total)} XLM)</b>, dibelah dalam satu
transaksi multi-operasi Stellar:</p>
<table><tr><th>Penerima</th><th>Persen</th><th>Stroops</th><th>XLM</th></tr>
{rows}
<tr><td><b>Jumlah</b></td><td><b>100.00%</b></td><td><b>{sum(parts):,}</b></td>
<td><b>{xlm(sum(parts))} XLM</b></td></tr></table>
<p>Jumlah belahan tepat sama dengan total (metode largest-remainder, tanpa
debu hilang/dobel): <b>{sum(parts) == total}</b></p>
<h2>Bukti yang bisa diverifikasi siapa pun</h2>
<ul>
<li>Hash rencana belah (masuk memo hash tx, 32 byte):<br><code>{entry['plan_hash']}</code></li>
<li>Hash entri jurnal (rantai: prev | plan | tx):<br><code>{entry['entry_hash']}</code></li>
<li>Jurnal terverifikasi ulang dari rencana + tx hash: <b>{verify_journal([entry])}</b></li>
</ul>
<p>Rencana kanonis:</p><pre>{html.escape(plan)}</pre>
</body></html>
"""

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")
with open(out, "w", encoding="utf-8") as f:
    f.write(page)
print(f"wrote {out} ({len(page)} bytes)")
