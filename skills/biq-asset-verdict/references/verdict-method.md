# Verdict method

How `scripts/asset_verdict.py` turns three paid payloads into one verdict,
and how the grounding check works.

## Inputs

| Source | Paid resource | What is read |
| --- | --- | --- |
| `market-cap` | `/api/x402/v1/market-cap` | `data.coins[]`: `symbol`, `priceUsd`, `circulating`, `total`, `marketCapUsd` |
| `brief` | `/api/x402/v1/brief` | `data.coins[]`: `change24h`, `change7d`, `change30d`; `data.events[]`: `importance`, `title`; `data.flags[]` |
| `stablecoins` | `/api/x402/v1/stablecoins` | `data[]`: `token`, `chain`, `totalSupply`, `supplyChange.d7`, `paused`, `blacklist.adds30d`, `completeDays7d` |

A coin is matched by `symbol` (case-insensitive) first and by `coinId` second,
so `SOL`, `sol` and `solana` all resolve to the same row.

## Momentum (55%)

```
raw30 = clamp(change30d / 30, -1, 1)
raw7  = clamp(change7d  / 14, -1, 1)
momentum = 100 * (0.65 * raw30 + 0.35 * raw7) / (weights of the terms present)
```

The 30-day term carries more weight than the 7-day term because a 30-day move
is harder to reverse by accident. If one of the two changes is missing, the
other one carries the full weight; if both are missing, momentum is 0 and the
run is reported as a data gap.

## Liquidity (20%)

Two halves, averaged:

* **Supply structure.** `float = circulating / total`, then
  `floatScore = 100 * clamp((float - 0.6) / 0.4, 0, 1)`. A coin with 60% of
  its max supply circulating scores 0, one with 100% scores 100. This is the
  dilution-overhang proxy: the lower the float, the more supply can still
  arrive.
* **USD liquidity proxy.** The 7-day change of Circle's USDC supply is summed
  over every chain in the snapshot and scaled:
  `usdcScore = 100 * clamp(total7d / 50_000_000, -1, 1)`. $50M of net USDC
  expansion in a week is the saturation point of the scale.

This is deliberately labelled a **proxy**. The snapshot is Circle's USDC and
EURC on Ethereum, Base and Arbitrum; it says nothing about Solana-native
liquidity and should not be quoted as if it did.

## Stability (25%)

Starts at 100 and is reduced by:

| Condition | Penalty |
| --- | --- |
| each risk flag in the brief | 20 |
| each importance-3 event in the brief | 35 |
| each importance-2 event in the brief | 15 |
| a USDC contract with `paused: true` | 50 |
| each blacklist address added in 30 days | 5 (capped at 25) |
| fewer than 7 complete days in the USDC week | 10 |

The USDC penalties are the point of buying the third resource: they describe
the health of the token you would use to pay for the next call.

## Decision

```
score = 0.55 * momentum + 0.20 * liquidity + 0.25 * stability
score >=  35  ->  ACCUMULATE
score <= -15  ->  REDUCE
otherwise     ->  HOLD
```

Confidence starts at 0.40 and gains 0.15 for each of: the brief has a row for
the asset, the market-cap read has a row for the asset, the stablecoin
snapshot has a USDC row, and there are no data gaps at all. It is clamped to
1.0. Confidence is about **coverage of the inputs**, not about being right.

## Grounding

Each evidence and risk item has the shape:

```jsonc
{
  "kind": "number" | "quote" | "derived",
  "source": "brief" | "market-cap" | "stablecoins",
  "field": "data.coins[2].change30d",
  "value": -34.01,
  "say": "SOL moved -34.01% over 30d"
}
```

`verify_grounding()` then, for every item:

1. resolves `field` inside the payload of `source` and compares the result
   with `value` (numbers with a relative tolerance of 1e-6 so that display
   rounding does not create false alarms; everything else must match exactly);
2. for `kind: "quote"`, checks that `text` appears **verbatim** in the
   serialised payload;
3. for every other kind, scans the sentence for numbers. A number is allowed
   when it equals the cited value or when it exists somewhere in the paid
   payloads. Numbers that are glued to letters (`change30d`, `30d`) are not
   numbers for this check.

The script exits non-zero when the check fails, so a broken verdict cannot be
mistaken for a good one.

## What this is not

* It is not investment advice, and the seller says so too.
* It does not price anything: the score is a ranking aid over three cheap
  paid reads, not a fair value.
* It does not use the `event-risk` calendar ($0.05). The brief already carries
  the events inside its 48-hour window, which is what the stability component
  needs.
