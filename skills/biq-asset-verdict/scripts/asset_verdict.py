#!/usr/bin/env python3
"""Turn three paid Blockchain IQ reads into one grounded asset verdict.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/asset_verdict.py --asset SOL
    python scripts/asset_verdict.py --asset SOL --json

Cost of one run: $0.02 (market cap) + $0.01 (market brief) + $0.02 (stablecoin
snapshot) = $0.05 in USDC on Base mainnet.

The other skills in this repository *print* one paid resource. This one
*combines* three separately priced resources into a single decision and then
proves that the decision is grounded: every evidence item names the exact
field of the exact paid payload it came from, and :func:`verify_grounding`
resolves those paths and fails if a value does not match or if a number in a
sentence cannot be found in the data that was paid for.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
if os.path.join(ROOT, "src") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "src"))

from biq_x402 import BiqX402Client, SpendBudget  # noqa: E402
from biq_x402.errors import (  # noqa: E402
    BiqX402Error,
    PaymentPolicyError,
    ResourceUnavailableError,
)

#: The three paid resources this skill buys: name -> (path, list price).
RESOURCES: dict[str, tuple[str, str]] = {
    "market-cap": ("/api/x402/v1/market-cap", "$0.02"),
    "brief": ("/api/x402/v1/brief", "$0.01"),
    "stablecoins": ("/api/x402/v1/stablecoins", "$0.02"),
}

#: Total list price of one full run, in atomic USDC (6 decimals).
RUN_COST_ATOMIC = 50000

#: Spend budget for one run, in atomic USDC: the cost plus 20% headroom.
RUN_BUDGET_ATOMIC = 60000

#: A number that is not glued to a letter or a dot. "change30d" and "30d" are
#: therefore NOT numbers here, while "-34.01%" is.
NUMBER_PATTERN = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?)(?![\w.])")

#: Path segments: "data", "[0]", "supplyChange".
PATH_PATTERN = re.compile(r"[^.\[\]]+|\[\d+\]")


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------


def _number(value: Any) -> float | None:
    """Return ``value`` as a float, or ``None`` when it is not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    """Clamp ``value`` into ``[low, high]``."""
    return max(low, min(high, value))


def _fmt(value: float) -> str:
    """Format a number so that it round-trips back to the same float."""
    text = repr(float(value))
    if "e" in text or "E" in text:
        text = f"{value:.12f}"
    return text


def resolve_path(payload: Any, path: str) -> Any:
    """Resolve a dotted path such as ``data[0].supplyChange.d7``.

    Returns ``None`` when any segment is missing.
    """
    current = payload
    for part in PATH_PATTERN.findall(path):
        if part.startswith("["):
            index = int(part[1:-1])
            if not isinstance(current, list) or index >= len(current):
                return None
            current = current[index]
        else:
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
    return current


def _numeric_leaves(payload: Any) -> list[float]:
    """Every numeric leaf anywhere in a payload."""
    leaves: list[float] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        else:
            number = _number(value)
            if number is not None:
                leaves.append(number)

    walk(payload)
    return leaves


def _same(left: float, right: float) -> bool:
    """Compare two numbers with a tolerance that survives display rounding."""
    if left == right:
        return True
    scale = max(abs(left), abs(right), 1.0)
    return abs(left - right) <= scale * 1e-6


def _matches(actual: Any, expected: Any) -> bool:
    """Compare a payload value with the value an item claims."""
    expected_number = _number(expected)
    actual_number = _number(actual)
    if expected_number is not None and actual_number is not None:
        return _same(expected_number, actual_number)
    return actual == expected


# --------------------------------------------------------------------------
# grounding
# --------------------------------------------------------------------------


def _check_item(item: dict[str, Any], payloads: dict[str, Any], leaves: list[float], label: str) -> list[str]:
    """Check one evidence or risk item against the paid payloads."""
    problems: list[str] = []
    source = str(item.get("source", ""))
    field = str(item.get("field", ""))
    payload = payloads.get(source)
    if payload is None:
        return [f"{label} {source}.{field}: the {source} payload was not paid for"]
    if field:
        actual = resolve_path(payload, field)
        if actual is None and item.get("value") is not None:
            problems.append(f"{label} {source}.{field}: path not found in the paid payload")
        elif not _matches(actual, item.get("value")):
            problems.append(
                f"{label} {source}.{field}: claims {item.get('value')!r} but the payload has {actual!r}"
            )
    if item.get("kind") == "quote":
        text = str(item.get("text", ""))
        blob = json.dumps(payload, sort_keys=True, default=str)
        if text and text not in blob:
            problems.append(f"{label} {source}.{field}: the quoted text is not in the paid payload")
        return problems
    for token in NUMBER_PATTERN.findall(str(item.get("say", item.get("text", "")))):
        try:
            number = float(token)
        except ValueError:
            continue
        cited = _number(item.get("value"))
        if cited is not None and _same(number, cited):
            continue
        if any(_same(number, leaf) for leaf in leaves):
            continue
        problems.append(f"{label} {source}.{field}: the number {token} is not in the paid data")
    return problems


def verify_grounding(
    evidence: list[dict[str, Any]], payloads: dict[str, Any], risks: list[dict[str, Any]] | None = None
) -> list[str]:
    """Check that every claim really comes from the paid payloads.

    For each item the named path is resolved in the named payload and compared
    with the item's value. Items marked ``kind: "quote"`` must also appear
    verbatim in the payload. For every other item, each number in the
    sentence must be the cited value or be found somewhere in the payloads.

    Args:
        evidence: The evidence items built by :func:`compute_verdict`.
        payloads: The paid bodies, keyed by source name.
        risks: The risk items built by :func:`compute_verdict`.

    Returns:
        A list of human-readable problems. An empty list means fully grounded.
    """
    leaves: list[float] = []
    for payload in payloads.values():
        if payload is None:
            continue
        leaves.extend(_numeric_leaves(payload))

    problems: list[str] = []
    for item in evidence:
        problems.extend(_check_item(item, payloads, leaves, "evidence"))
    for item in risks or []:
        problems.extend(_check_item(item, payloads, leaves, "risk"))
    return problems


# --------------------------------------------------------------------------
# payload lookups
# --------------------------------------------------------------------------


def _rows(body: Any, *path: str) -> list[dict[str, Any]]:
    """Walk a path and return the list it ends on, or an empty list."""
    current = body
    for part in path:
        if not isinstance(current, dict):
            return []
        current = current.get(part)
    if not isinstance(current, list):
        return []
    return [row for row in current if isinstance(row, dict)]


def find_market_cap_coin(body: Any, symbol: str) -> tuple[int, dict[str, Any]] | None:
    """Find a coin row in the market-cap payload, by symbol then coin id."""
    for index, row in enumerate(_rows(body, "data", "coins")):
        if str(row.get("symbol", "")).upper() == symbol.upper():
            return index, row
    for index, row in enumerate(_rows(body, "data", "coins")):
        if str(row.get("coinId", "")).lower() == symbol.lower():
            return index, row
    return None


def find_brief_coin(body: Any, symbol: str) -> tuple[int, dict[str, Any]] | None:
    """Find a coin row in the market-brief payload, by symbol then coin id."""
    for index, row in enumerate(_rows(body, "data", "coins")):
        if str(row.get("symbol", "")).upper() == symbol.upper():
            return index, row
    for index, row in enumerate(_rows(body, "data", "coins")):
        if str(row.get("coinId", "")).lower() == symbol.lower():
            return index, row
    return None


def usdc_rows(body: Any) -> list[tuple[int, dict[str, Any]]]:
    """Every USDC row in the stablecoin snapshot, with its index."""
    rows = _rows(body, "data")
    return [(index, row) for index, row in enumerate(rows) if str(row.get("token", "")).upper() == "USDC"]


# --------------------------------------------------------------------------
# the verdict
# --------------------------------------------------------------------------


def compute_verdict(asset: str, payloads: dict[str, Any]) -> dict[str, Any]:
    """Combine the three paid payloads into one verdict for ``asset``.

    The score is a weighted blend of three components, each derived from the
    paid payloads only:

    * momentum (55%) - 30d and 7d moves from the market brief.
    * liquidity (20%) - the circulating share of max supply from the
      market-cap read, and the 7-day change of Circle's USDC supply as a
      broad USD-liquidity proxy.
    * stability (25%) - risk flags and high-importance events from the brief,
      plus the health of the USDC contract you would pay with (paused flag,
      blacklist growth, incomplete days).

    Args:
        asset: The ticker to judge, e.g. ``"SOL"``.
        payloads: ``{"market-cap": body, "brief": body, "stablecoins": body}``.
            A missing or ``None`` body becomes a recorded data gap.

    Returns:
        A dict with the verdict, the score components, the evidence, the
        risks, the data gaps and the as-of stamps.
    """
    symbol = asset.strip().upper()
    evidence: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    gaps: list[str] = []
    components: dict[str, float] = {}

    # ---- momentum -------------------------------------------------------
    brief = payloads.get("brief")
    brief_coin = find_brief_coin(brief, symbol) if brief is not None else None
    momentum_parts: list[tuple[float, float]] = []
    if brief_coin is None:
        gaps.append(f"market brief has no row for {symbol}")
        components["momentum"] = 0.0
    else:
        index, row = brief_coin
        change30 = _number(row.get("change30d"))
        change7 = _number(row.get("change7d"))
        if change30 is not None:
            momentum_parts.append((0.65, _clamp(change30 / 30.0)))
            evidence.append(
                {
                    "kind": "number",
                    "source": "brief",
                    "field": f"data.coins[{index}].change30d",
                    "value": change30,
                    "say": f"{symbol} moved {_fmt(change30)}% over 30d",
                }
            )
        if change7 is not None:
            momentum_parts.append((0.35, _clamp(change7 / 14.0)))
            evidence.append(
                {
                    "kind": "number",
                    "source": "brief",
                    "field": f"data.coins[{index}].change7d",
                    "value": change7,
                    "say": f"{symbol} moved {_fmt(change7)}% over 7d",
                }
            )
        if not momentum_parts:
            gaps.append(f"market brief row for {symbol} has no 7d or 30d change")
            components["momentum"] = 0.0
        else:
            weight = sum(part[0] for part in momentum_parts)
            components["momentum"] = 100.0 * sum(w * v for w, v in momentum_parts) / weight

    # ---- liquidity ------------------------------------------------------
    market_cap = payloads.get("market-cap")
    cap_coin = find_market_cap_coin(market_cap, symbol) if market_cap is not None else None
    float_score = 0.0
    if cap_coin is None:
        gaps.append(f"market-cap read has no row for {symbol}")
    else:
        index, row = cap_coin
        circulating = _number(row.get("circulating"))
        total = _number(row.get("total"))
        market_cap_usd = _number(row.get("marketCapUsd"))
        if circulating is not None and total:
            ratio = circulating / total
            float_score = 100.0 * _clamp((ratio - 0.6) / 0.4)
            evidence.append(
                {
                    "kind": "number",
                    "source": "market-cap",
                    "field": f"data.coins[{index}].circulating",
                    "value": circulating,
                    "say": f"{symbol} has {_fmt(circulating)} circulating of {_fmt(total)} total supply",
                }
            )
            evidence.append(
                {
                    "kind": "number",
                    "source": "market-cap",
                    "field": f"data.coins[{index}].total",
                    "value": total,
                    "say": f"the total supply of {symbol} is {_fmt(total)}",
                }
            )
        if market_cap_usd is not None:
            evidence.append(
                {
                    "kind": "number",
                    "source": "market-cap",
                    "field": f"data.coins[{index}].marketCapUsd",
                    "value": market_cap_usd,
                    "say": f"the market capitalisation of {symbol} is {_fmt(market_cap_usd)} US dollars",
                }
            )
        if circulating is None or total is None:
            gaps.append(f"market-cap row for {symbol} has no circulating/total supply")

    stablecoins = payloads.get("stablecoins")
    usdc = usdc_rows(stablecoins) if stablecoins is not None else []
    usdc_score = 0.0
    if not usdc:
        gaps.append("stablecoin snapshot has no USDC row")
    else:
        usdc_7d_total = 0.0
        for index, row in usdc:
            change = _number((row.get("supplyChange") or {}).get("d7"))
            if change is None:
                continue
            usdc_7d_total += change
            evidence.append(
                {
                    "kind": "number",
                    "source": "stablecoins",
                    "field": f"data[{index}].supplyChange.d7",
                    "value": change,
                    "say": f"USDC on {row.get('chain')} changed {_fmt(change)} over 7d",
                }
            )
        usdc_score = 100.0 * _clamp(usdc_7d_total / 50_000_000.0)
    components["liquidity"] = 0.5 * float_score + 0.5 * usdc_score

    # ---- stability ------------------------------------------------------
    penalties = 0.0
    if brief is None:
        gaps.append("market brief was not paid for")
    else:
        flags = (brief.get("data") or {}).get("flags") or []
        for index, flag in enumerate(flags):
            penalties += 20.0
            risks.append(
                {
                    "kind": "quote",
                    "source": "brief",
                    "field": f"data.flags[{index}]",
                    "value": flag,
                    "text": str(flag),
                    "weight": 20.0,
                }
            )
        events = (brief.get("data") or {}).get("events") or []
        for index, event in enumerate(events):
            if not isinstance(event, dict):
                continue
            importance = _number(event.get("importance")) or 0.0
            if importance < 2:
                continue
            weight = 35.0 if importance >= 3 else 15.0
            penalties += weight
            risks.append(
                {
                    "kind": "quote",
                    "source": "brief",
                    "field": f"data.events[{index}].title",
                    "value": event.get("title", ""),
                    "text": str(event.get("title", "")),
                    "weight": weight,
                }
            )
    for index, row in usdc:
        if row.get("paused") is True:
            penalties += 50.0
            risks.append(
                {
                    "kind": "derived",
                    "source": "stablecoins",
                    "field": f"data[{index}].paused",
                    "value": True,
                    "text": f"USDC on {row.get('chain')} is paused",
                    "weight": 50.0,
                }
            )
        blacklist = row.get("blacklist") or {}
        adds = _number(blacklist.get("adds30d"))
        if adds:
            weight = min(25.0, 5.0 * adds)
            penalties += weight
            risks.append(
                {
                    "kind": "derived",
                    "source": "stablecoins",
                    "field": f"data[{index}].blacklist.adds30d",
                    "value": adds,
                    "text": f"USDC on {row.get('chain')} added {_fmt(adds)} blacklist addresses in 30d",
                    "weight": weight,
                }
            )
        complete = _number(row.get("completeDays7d"))
        if complete is not None and complete < 7:
            penalties += 10.0
            gaps.append(f"USDC on {row.get('chain')} has only {_fmt(complete)} complete days in the last week")
    components["stability"] = max(0.0, 100.0 - penalties)

    # ---- the decision ----------------------------------------------------
    score = (
        0.55 * components["momentum"]
        + 0.20 * components["liquidity"]
        + 0.25 * components["stability"]
    )
    if score >= 35.0:
        verdict = "ACCUMULATE"
    elif score <= -15.0:
        verdict = "REDUCE"
    else:
        verdict = "HOLD"

    confidence = 0.40
    if brief_coin is not None:
        confidence += 0.15
    if cap_coin is not None:
        confidence += 0.15
    if usdc:
        confidence += 0.15
    if not gaps:
        confidence += 0.15
    confidence = round(max(0.0, min(1.0, confidence)), 2)

    as_of = {
        "brief": (brief.get("data") or {}).get("asOf") if isinstance(brief, dict) else None,
        "market-cap": (market_cap.get("data") or {}).get("day") if isinstance(market_cap, dict) else None,
        "stablecoins": usdc[0][1].get("asOfDay") if usdc else None,
    }

    return {
        "asset": symbol,
        "verdict": verdict,
        "score": round(score, 2),
        "confidence": confidence,
        "components": {key: round(value, 2) for key, value in components.items()},
        "weights": {"momentum": 0.55, "liquidity": 0.20, "stability": 0.25},
        "evidence": evidence,
        "risks": risks,
        "dataGaps": gaps,
        "asOf": as_of,
        "listPriceUsd": {name: price for name, (_, price) in RESOURCES.items()},
        "runCostUsd": "$0.05",
    }


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------


def render(verdict: dict[str, Any], receipts: dict[str, dict[str, Any]], problems: list[str]) -> str:
    """Render the verdict as text for a human."""
    lines: list[str] = []
    lines.append(f"asset            {verdict['asset']}")
    lines.append(
        f"verdict          {verdict['verdict']}  (score {verdict['score']}, confidence {verdict['confidence']})"
    )
    components = verdict["components"]
    lines.append(
        "components       "
        + "  ".join(f"{key} {components[key]:+.2f}" for key in ("momentum", "liquidity", "stability"))
    )
    lines.append("")
    lines.append("evidence (every number below is resolved in the paid payload):")
    for item in verdict["evidence"]:
        lines.append(f"  - {item['source']}.{item['field']} = {item['value']}")
        lines.append(f"      {item['say']}")
    if verdict["risks"]:
        lines.append("")
        lines.append("risks:")
        for item in verdict["risks"]:
            lines.append(f"  - [{item['weight']:+.0f}] {item['source']}.{item['field']}: {item['text']}")
    if verdict["dataGaps"]:
        lines.append("")
        lines.append("data gaps:")
        for gap in verdict["dataGaps"]:
            lines.append(f"  - {gap}")
    if receipts:
        lines.append("")
        lines.append("payments:")
        for name, receipt in receipts.items():
            tx = receipt.get("tx") or "none"
            lines.append(
                f"  - {name:<13} {receipt.get('price')}  tx {tx}  https://basescan.org/tx/{tx}"
            )
    lines.append("")
    if problems:
        lines.append(f"grounding        FAILED - {len(problems)} problem(s):")
        for problem in problems:
            lines.append(f"  - {problem}")
    else:
        lines.append(
            f"grounding        OK - {len(verdict['evidence'])} evidence item(s) resolved in the paid payloads"
        )
    return "\n".join(lines)


def load_fixture_payloads(path: str) -> dict[str, Any]:
    """Load recorded payloads from a fixture file instead of paying for them.

    This is the offline path: it exercises the scoring and the grounding check
    against a recorded body without touching the network or moving money. The
    output is labelled as an offline run so it can never be mistaken for a
    live paid run.
    """
    with open(path, "r", encoding="utf-8") as handle:
        raw = json.load(handle)
    payloads: dict[str, Any] = {}
    for name in RESOURCES:
        payloads[name] = raw.get(name)
    return payloads


def main() -> int:
    """Buy the three resources, combine them and print the verdict."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", required=True, help="the ticker to judge, e.g. SOL")
    parser.add_argument("--json", action="store_true", help="print the verdict as JSON")
    parser.add_argument(
        "--fixtures",
        metavar="PATH",
        help=(
            "run offline against a recorded payload file instead of paying; "
            "no network, no key, no money"
        ),
    )
    args = parser.parse_args()

    payloads: dict[str, Any] = {}
    receipts: dict[str, dict[str, Any]] = {}

    if args.fixtures:
        payloads = load_fixture_payloads(args.fixtures)
        print("mode             OFFLINE FIXTURES (no payment, no network)")
        print(f"fixtures         {os.path.abspath(args.fixtures)}")
        print("")
    else:
        try:
            client = BiqX402Client.from_env(
                budget=SpendBudget(max_amount_atomic=RUN_BUDGET_ATOMIC)
            )
        except BiqX402Error as exc:
            print(f"configuration error: {exc}", file=sys.stderr)
            print("set X402_PRIVATE_KEY to the payer wallet private key", file=sys.stderr)
            return 2

        for name, (path, price) in RESOURCES.items():
            try:
                result = client.get(path)
            except PaymentPolicyError as exc:
                print(f"refused to pay for {name}: {exc}", file=sys.stderr)
                print("nothing was signed and nothing was charged", file=sys.stderr)
                return 3
            except ResourceUnavailableError as exc:
                print(f"{name} is unavailable and was not charged: {exc}", file=sys.stderr)
                payloads[name] = None
                continue
            except BiqX402Error as exc:
                print(f"could not buy {name}: {exc}", file=sys.stderr)
                payloads[name] = None
                continue
            payloads[name] = result.data
            receipts[name] = {
                "price": price,
                "tx": result.tx_hash,
                "payer": result.payer,
                "network": result.network,
                "amount": result.terms.amount,
            }

    verdict = compute_verdict(args.asset, payloads)
    problems = verify_grounding(verdict["evidence"], payloads, verdict["risks"])

    if args.json:
        verdict["mode"] = "offline-fixtures" if args.fixtures else "live-paid"
        verdict["payments"] = receipts
        verdict["groundingProblems"] = problems
        print(json.dumps(verdict, indent=2, default=str))
    else:
        print(render(verdict, receipts, problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
