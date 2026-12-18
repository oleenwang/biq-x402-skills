#!/usr/bin/env python3
"""Verify Blockchain IQ's Signed Oracle — free offline, or $0.03 live.

Modes
-----
  python verify_signed_oracle.py                 # offline: verify the bundled real capture
  python verify_signed_oracle.py --log 2026-12-18  # free: verify a daily transparency log
  export X402_PRIVATE_KEY=0x...                   # live: pay $0.03 for one signed price
  python verify_signed_oracle.py --live cbBTC

Exit code 0 only when every check passed (ECDSA signer, ML-DSA-65,
SLH-DSA-SHA2-128f, digest binding, price consistency, freshness).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from biq_x402.oracle import (  # noqa: E402
    ORACLE_SYMBOLS,
    fetch_daily_log,
    fetch_oracle_keys,
    parse_oracle_keys,
    verify_daily_log,
    verify_oracle_report,
)

FIXTURES = os.path.join(ROOT, "tests", "fixtures", "oracle")


def _load(name: str) -> dict:
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as handle:
        return json.load(handle)


def _print_report(v: dict) -> None:
    c = v["checks"]
    print(f"scheme        {v['scheme']}")
    print(f"symbol/feed   {v['symbol']} / {v['feed']}")
    print(f"priceUsd      {v['priceUsd']}")
    print(f"observedAt    {v['observedAt']}   expiresAt {v['expiresAt']}")
    print(f"digest        {v['digest']}")
    print(f"ECDSA signer  {c['ecdsaSignerRecovered']}  matches published signer: {c['ecdsaSignerMatches']}")
    for r in c["postQuantum"]:
        print(f"PQ {r['alg']:<20} keyId {r['keyId']}  verified: {r['verified']}" + (f" ({r['error']})" if r.get("error") else ""))
    print(f"freshness     {c['freshness']}   value/10^decimals == priceUsd: {c['valueMatchesPrice']}")
    print(f"VERDICT       {'VERIFIED' if v['verified'] else 'REJECTED'}" + (" — " + "; ".join(v["failures"]) if v["failures"] else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--symbol", default="cbBTC", choices=list(ORACLE_SYMBOLS), help="symbol for --live")
    parser.add_argument("--live", metavar="SYMBOL", nargs="?", const="cbBTC", help="pay $0.03 for a live signed price and verify it")
    parser.add_argument("--log", metavar="YYYY-MM-DD", help="verify that UTC day's free transparency log")
    parser.add_argument("--now", type=int, default=None, help="override 'now' (unix seconds) for reproducible checks")
    args = parser.parse_args()

    if args.log:
        log = fetch_daily_log(args.log)
        v = verify_daily_log(log, fetch_oracle_keys())
        print(f"day {v['day']} complete={v['complete']} count={v['count']}")
        print(f"root computed  {v['rootComputed']}")
        print(f"root published {v['rootPublished']}  match: {v['rootMatches']}")
        for r in v["postQuantum"]:
            print(f"PQ {r['alg']:<20} keyId {r['keyId']}  verified: {r['verified']}" + (f" ({r['error']})" if r.get("error") else ""))
        print(f"VERDICT {v['verified'] and 'VERIFIED' or 'REJECTED'}" + (" — " + "; ".join(v["failures"]) if v["failures"] else ""))
        return 0 if v["verified"] else 1

    if args.live:
        symbol = args.live if args.live in ORACLE_SYMBOLS else args.symbol
        from biq_x402 import BiqX402Client
        from biq_x402.errors import BiqX402Error

        try:
            client = BiqX402Client.from_env()
            result = client.get(f"/api/x402/v1/oracle/price/{symbol}")
        except BiqX402Error as exc:
            print(f"failed: {exc}", file=sys.stderr)
            return 1
        v = verify_oracle_report(result.data, fetch_oracle_keys(), now=args.now)
        _print_report(v)
        print(f"tx            {result.tx_hash}")
        print(f"paid          ${result.terms.amount_usd:.4f} on {result.network}")
        if not v["verified"]:
            print("the paid report did not verify — do NOT use this price", file=sys.stderr)
            return 1
        return 0

    # offline default: the bundled real capture (2026-12-18, $0.03, tx 0x9700195f…)
    keys = parse_oracle_keys(_load("keys.json"))
    report = _load("price-cbbtc.json")
    log = _load("log-2026-12-18.json")
    # A fixed instant INSIDE the captured report's validity window; pass --now <unix> to change.
    now = args.now if args.now is not None else 1797570000
    print("Blockchain IQ Signed Oracle — offline verification (no network, no key, no USDC)")
    v = verify_oracle_report(report, keys, now=now)
    _print_report(v)
    lv = verify_daily_log(log, keys)
    print(f"daily log     {lv['day']} count={lv['count']} rootMatches={lv['rootMatches']} pq={lv['postQuantumAllVerified']} -> {'VERIFIED' if lv['verified'] else 'REJECTED'}")
    return 0 if (v["verified"] and lv["verified"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
