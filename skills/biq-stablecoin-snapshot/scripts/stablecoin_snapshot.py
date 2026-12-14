#!/usr/bin/env python3
"""Pay $0.02 for the BIQ stablecoin snapshot and print it plus the receipt.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/stablecoin_snapshot.py
"""

from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from biq_x402 import BiqX402Client  # noqa: E402
from biq_x402.errors import BiqX402Error  # noqa: E402

PATH = "/api/x402/v1/stablecoins"


def main() -> int:
    try:
        client = BiqX402Client.from_env()
        result = client.get(PATH)
    except BiqX402Error as exc:
        print(f"failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result.data, indent=2))
    print("\n--- payment ---")
    print(f"paid ${result.terms.amount_usd:.4f} on {result.network}")
    print(f"payer {result.payer}")
    print(f"tx    {result.tx_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
