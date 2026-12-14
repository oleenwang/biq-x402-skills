#!/usr/bin/env python3
"""Audit x402 sellers: a paid roster, plus a free local conformance probe.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/x402_conformance_audit.py            # paid roster + free probe
    python scripts/x402_conformance_audit.py --free     # free probe only
    python scripts/x402_conformance_audit.py --url https://example.com/api/x
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from biq_x402 import BiqX402Client  # noqa: E402
from biq_x402.conformance import probe, report_as_json  # noqa: E402
from biq_x402.errors import BiqX402Error  # noqa: E402

PATH = "/api/x402/v1/x402-market"


def show_roster(data: dict) -> list[str]:
    """Print the paid roster and return the sample resources to probe."""
    sellers = data.get("sellers") or []
    print(f"asOf        {data.get('asOf')}")
    print(f"lastProbeAt {data.get('lastProbeAt')}")
    print(f"sellers     {len(sellers)}")
    summary = data.get("summary") or {}
    for key, value in summary.items():
        print(f"  {key}: {value}")
    print()
    print(f"{'rank':>4}  {'grade':<5} {'score':>5}  {'net':<14} {'$/call':<8} host")
    samples: list[str] = []
    for seller in sellers[:25]:
        print(
            f"{seller.get('rank', '?'):>4}  {seller.get('grade', '?'):<5} "
            f"{seller.get('score', 0):>5}  {seller.get('network', '?'):<14} "
            f"{str(seller.get('minPriceUsd', '?')):<8} "
            f"{(seller.get('hostnames') or ['-'])[0]}"
        )
        sample = seller.get("sampleResource")
        hosts = seller.get("hosts") or seller.get("hostnames") or []
        if sample:
            samples.append(sample)
        elif hosts:
            samples.append(hosts[0])
    return samples


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--free", action="store_true", help="skip the paid roster")
    parser.add_argument("--url", action="append", default=[], help="probe this URL")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()

    samples: list[str] = list(args.url)

    if not args.free:
        try:
            client = BiqX402Client.from_env()
            result = client.get(PATH)
        except BiqX402Error as exc:
            print(f"roster unavailable: {exc}", file=sys.stderr)
            result = None
        if result is not None:
            if args.json:
                print(json.dumps(result.data, indent=2))
            else:
                samples = samples + show_roster(result.data)
            print(f"\npaid ${result.terms.amount_usd:.4f}  tx {result.tx_hash}\n")

    if samples:
        reports = [probe(url) for url in samples[:10]]
        if args.json:
            print(report_as_json(reports))
        else:
            print(f"{'grade':<6} {'score':>5}  url")
            for report in reports:
                print(f"{report.grade:<6} {report.score:>5}  {report.url}")
                for detail in report.details:
                    print(f"          - {detail}")
    elif args.free:
        print("nothing to probe; pass --url")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
