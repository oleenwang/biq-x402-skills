#!/usr/bin/env python3
"""Make one real paid call to the Blockchain IQ x402 API and print the receipt.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/make_paid_call.py --resource brief

This performs exactly one paid call. The cheapest resource in the catalog is
used by default (``/api/x402/v1/brief``, $0.01).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from biq_x402 import BiqX402Client, PaymentPolicyError  # noqa: E402
from biq_x402.client import catalog  # noqa: E402
from biq_x402.errors import BiqX402Error  # noqa: E402

#: The cheap, parameter-free resources, keyed by the name used on the CLI.
RESOURCES = {
    "brief": "/api/x402/v1/brief",
    "stablecoins": "/api/x402/v1/stablecoins",
    "x402-market": "/api/x402/v1/x402-market",
    "market-cap": "/api/x402/v1/market-cap",
}


def print_catalog(base_url: str) -> None:
    """Print the free catalog of resources and prices."""
    entries = catalog(base_url)
    print(f"{len(entries)} resources in the x402 catalog at {base_url}")
    for entry in entries:
        path = entry.get("path") or entry.get("url") or "?"
        price = entry.get("price") or entry.get("priceUsd") or "?"
        description = (entry.get("description") or "").strip().split("\n")[0]
        if len(description) > 90:
            description = description[:87] + "..."
        print(f"  {str(price):>8}  {path}")
        if description:
            print(f"            {description}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resource",
        default="brief",
        help="short name (brief, stablecoins, x402-market, market-cap) or a full path",
    )
    parser.add_argument(
        "--catalog",
        action="store_true",
        help="print the free catalog instead of paying",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the result as JSON instead of text",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("X402_BASE_URL", "https://www.blockchainiq.co"),
    )
    args = parser.parse_args()

    if args.catalog:
        print_catalog(args.base_url)
        return 0

    path = RESOURCES.get(args.resource, args.resource)
    if not path.startswith("/"):
        print(f"unknown resource {args.resource!r}; try --catalog", file=sys.stderr)
        return 2

    try:
        client = BiqX402Client.from_env(base_url=args.base_url)
    except BiqX402Error as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    try:
        result = client.get(path)
    except PaymentPolicyError as exc:
        print(f"refused to pay: {exc}", file=sys.stderr)
        print("nothing was signed and nothing was charged", file=sys.stderr)
        return 3
    except BiqX402Error as exc:
        print(f"call failed: {exc}", file=sys.stderr)
        return 4

    if args.json:
        print(json.dumps({"summary": result.summary(), "data": result.data}, indent=2))
        return 0

    print(f"[challenge] 402 from {client.base_url}{path}")
    print(
        f"[terms]     network={result.terms.network} asset={result.terms.asset} "
        f"payTo={result.terms.pay_to} amount={result.terms.amount} "
        f"(${result.terms.amount_usd:.4f})"
    )
    print(
        f"[guard]     amount within cap "
        f"${client.policy.max_amount_atomic / 1e6:.4f}; "
        f"budget spent ${client.budget.spent_atomic / 1e6:.4f}"
    )
    print("[payment]   PAYMENT-SIGNATURE header attached (EIP-3009, exact scheme)")
    print(f"[response]  {result.status}")
    print(f"[receipt]   success={result.receipt.get('success')} payer={result.payer} network={result.network}")
    if result.tx_hash:
        print(f"[tx]        {result.tx_hash}")
        print(f"[explorer]  https://basescan.org/tx/{result.tx_hash}")
    else:
        print("[tx]        no transaction hash in the receipt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
