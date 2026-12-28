#!/usr/bin/env bash
# One-command demo from a clean clone: venv + deps + tests + real testnet
# split transaction + independent Horizon verification.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install --quiet -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python splitsend.py demo
.venv/bin/python splitsend.py verify
echo "Demo complete. Open dashboard.html for the proof page."
