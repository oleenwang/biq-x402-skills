---
name: biq-asset-verdict
description: Buy three Blockchain IQ resources over x402 (market cap $0.02, market brief $0.01, stablecoin snapshot $0.02) and combine them into one grounded asset verdict - ACCUMULATE, HOLD or REDUCE - where every number in the answer is proven to come from the paid payloads. Use when you need a decision on one asset rather than a raw dump of one endpoint.
tags: [crypto, market-data, x402, verdict, research, decision, risk, portfolio]
version: 1.0.0
---

# BIQ Asset Verdict

The other skills in this package answer one question with one paid call. This
one **buys three separately priced resources and fuses them into a single
decision**, then proves the decision is grounded in the data that was paid
for.

**Cost of one run: $0.05** ($0.02 market cap + $0.01 market brief + $0.02
stablecoin snapshot), settled in USDC on Base mainnet.

## When to use this

* You must decide something about **one asset** (accumulate, hold, reduce) and
  a single endpoint is not enough to justify the decision.
* You need the **supply structure** (circulating vs max supply) that only the
  market-cap read carries, next to **momentum** from the brief.
* You need to know whether the **payment rail itself is healthy** - the
  stablecoin snapshot tells you if Circle's USDC is paused, whether the
  blacklist is growing and how complete the last week is, which is risk you
  take *before* you can even buy more data.
* You want an answer that cannot silently invent a number.

## How to run it

```bash
export X402_PRIVATE_KEY=0x...        # the payer key, read from the environment only
python scripts/asset_verdict.py --asset SOL
```

From the repository root:

```bash
python scripts/asset_verdict.py --asset SOL
python scripts/asset_verdict.py --asset SOL --json
```

## What it buys

| Order | Resource | Path | Price |
| --- | --- | --- | --- |
| 1 | Market cap | `/api/x402/v1/market-cap` | $0.02 |
| 2 | Market brief | `/api/x402/v1/brief` | $0.01 |
| 3 | Stablecoin snapshot | `/api/x402/v1/stablecoins` | $0.02 |

The client signs nothing until the guards have seen the terms. If any of the
three calls exceeds the per-call cap of $0.02, the script refuses **before**
signing and nothing is charged.

## How the verdict is built

The score is a weighted blend of three components, each computed only from
the paid payloads:

| Component | Weight | What it reads |
| --- | --- | --- |
| momentum | 55% | 30d and 7d moves of the asset from the market brief |
| liquidity | 20% | circulating share of max supply (market cap) + 7-day change of Circle's USDC supply as a broad USD-liquidity proxy |
| stability | 25% | risk flags and importance-3 events (brief) + USDC paused flag, blacklist growth and incomplete days (stablecoins) |

Thresholds: **score >= 35 -> ACCUMULATE**, **score <= -15 -> REDUCE**,
everything in between -> **HOLD**.

## The grounding check

This is the part that makes the skill worth having. Every piece of evidence
is stored as a pointer into the paid payload:

```jsonc
{
  "source": "brief",
  "field": "data.coins[2].change30d",   // a path in the paid body
  "value": -34.01,                       // the value claimed
  "say": "SOL moved -34.01% over 30d"   // the sentence shown to a human
}
```

After the verdict is computed, `verify_grounding()` walks every item:

1. it resolves `field` in the payload that was actually bought and compares
   it with `value` (numbers with a rounding tolerance, everything else
   exactly);
2. for items that quote the seller, the quote must appear **verbatim** in the
   payload;
3. for every other item, every number in the sentence must be either the
   cited value or a number that exists somewhere in the paid data.

If anything fails, the script prints `grounding FAILED` and exits non-zero.
It cannot print a number it cannot point at.

## Output shape

```text
asset            SOL
verdict          HOLD  (score -6.42, confidence 0.85)
components       momentum -70.13  liquidity 47.05  stability 74.00

evidence (every number below is resolved in the paid payload):
  - brief.data.coins[2].change30d = -34.01
      SOL moved -34.01% over 30d
  ...

risks:
  - [-20] brief.data.flags[0]: 1 high-importance event in the next 48h: ...

payments:
  - market-cap    $0.02  tx 0x...  https://basescan.org/tx/0x...
  - brief        $0.01  tx 0x...  https://basescan.org/tx/0x...
  - stablecoins  $0.02  tx 0x...  https://basescan.org/tx/0x...

grounding        OK - 8 evidence item(s) resolved in the paid payloads
```

The example above is the *shape* of the output, not a live run. The repository's
`evidence/` folder holds a real captured run.

## Notes

* The stablecoin snapshot covers USDC on Ethereum, Base and Arbitrum - it is
  **not** a Solana-specific liquidity read. It is used here for two honest
  reasons: broad USD liquidity, and the operational health of the token you
  would use to pay.
* A 503 from Blockchain IQ means the data is stale; you are **not** charged.
  The skill records that as a data gap and continues with what it has.
* The spend budget for one run is $0.06, so the three calls together cannot
  run away.
* If a resource is missing for your asset, the verdict is produced anyway with
  a lower confidence and an explicit `data gaps` list - never with a silent
  substitution.

See `references/verdict-method.md` for the scoring and grounding rules in
full, and `scripts/asset_verdict.py` for the runnable version.
