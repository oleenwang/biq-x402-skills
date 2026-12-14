#!/usr/bin/env python3
"""The reproducible paid call.

This is the file the contest entry points at. Clone the repository, set
``X402_PRIVATE_KEY``, run this, and one real x402 payment is made against
the Blockchain IQ API.

Usage:
    export X402_PRIVATE_KEY=0x...
    python examples/paid_call.py

It makes exactly one paid call, to the cheapest resource in the catalog:
``GET https://www.blockchainiq.co/api/x402/v1/brief`` at $0.01.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
)

from biq_x402 import BiqX402Client  # noqa: E402
from biq_x402.errors import BiqX402Error  # noqa: E402

RESOURCE = "/api/x402/v1/brief"


def main() -> int:
    """Make one paid call and print the receipt."""
    try:
        client = BiqX402Client.from_env()
    except BiqX402Error as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        print("set X402_PRIVATE_KEY to the payer key before running this", file=sys.stderr)
        return 2

    print(f"paying for {RESOURCE} ...")
    try:
        result = client.get(RESOURCE)
    except BiqX402Error as exc:
        print(f"the call failed: {exc}", file=sys.stderr)
        return 1

    print()
    print(f"amount    ${result.terms.amount_usd:.4f} ({result.terms.amount} atomic USDC)")
    print(f"network   {result.network}")
    print(f"asset     {result.terms.asset}")
    print(f"payTo     {result.terms.pay_to}")
    print(f"payer     {result.payer}")
    print(f"tx        {result.tx_hash}")
    print(f"explorer  https://basescan.org/tx/{result.tx_hash}")
    print()
    print(json.dumps(result.data, indent=2)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
