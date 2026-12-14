---
name: biq-market-brief
description: Pay $0.01 for Blockchain IQ's one-call market brief (BTC, ETH, SOL, XRP on BIQ Price, 24h/7d/30d moves, events in the next 48 hours, risk flags) over x402 and turn it into a short, citable situation note. Use when you need a fast, paid, single-call read of the market before making a decision or writing a market summary.
tags: [crypto, market-data, x402, market-brief, trading, macro, research]
version: 1.0.0
---

# BIQ Market Brief

One paid call buys a complete opening read of the market. No API key, no
account, no subscription.

**Resource:** `GET https://www.blockchainiq.co/api/x402/v1/brief`
**Price:** $0.01 (10000 atomic USDC, Base mainnet)
**Parameters:** none — it is parameter-free by design.

## When to use this

* You are opening an agent loop and need context before the first real step.
* You need 24h / 7d / 30d moves and a market-cap rank for the four majors.
* You need to know whether a scheduled macro or crypto event lands in the next
  48 hours before you act.
* You want a citable, timestamped snapshot rather than a free web page.

## How to run it

```bash
export X402_PRIVATE_KEY=0x...          # the payer key, read from the environment only
python scripts/market_brief.py         # from this skill's directory
```

Or through the shared client:

```python
from biq_x402 import BiqX402Client

client = BiqX402Client.from_env()
result = client.get("/api/x402/v1/brief")
print(result.data)      # the brief
print(result.tx_hash)   # the Base settlement transaction
```

## What comes back

```jsonc
{
  "source": "Blockchain IQ",
  "disclaimer": "Market data and analysis, not investment advice.",
  "terms": "https://www.blockchainiq.co/terms",
  "flagCount": 1,
  "eventCount": 1,
  "data": {
    "asOf": "2026-10-10T07:10:24.000Z",
    "coins": [
      {
        "coinId": "bitcoin", "symbol": "btc",
        "price": 82655, "change24h": 0.21, "change7d": -4.1, "change30d": -8.7,
        "marketCapRank": 1, "priceSource": "biq"
      }
    ],
    "events": [
      { "date": "2026-10-10", "time": "08:30",
        "title": "Producer Price Index (PPI)", "category": "Macro", "importance": 3 }
    ],
    "flags": ["1 high-importance event in the next 48h: Producer Price Index (PPI) (2026-10-10 08:30 ET)"]
  }
}
```

`priceSource: "biq"` means the price is Blockchain IQ's own, not a re-quote of
someone else's feed. Say so when you cite it.

## Turning the brief into output

1. Read `data.asOf` first. Every claim in the note is as of that timestamp.
2. Group the coins: what moved in the last 24 hours versus the last 30.
3. Quote the `events` list verbatim — event titles and times are the part a
   reader most needs and most often gets wrong.
4. Carry `flags` through unchanged, or say explicitly that you dropped them.
5. Add the disclaimer and the terms link if you publish the numbers.

## Notes

* The brief is refreshed every minute, but a *paid* brief is a snapshot of
  the moment you paid for it. Keep the `asOf` value with your citation.
* The price is per call. Do not poll it in a tight loop; the spend budget in
  `biq_x402.guards.SpendBudget` exists for exactly that reason.
* If the endpoint answers 503, you were **not** charged — retry later.

See `references/brief-fields.md` for the field-by-field description, and
`scripts/market_brief.py` for a runnable version that prints both the data
and the transaction hash.
