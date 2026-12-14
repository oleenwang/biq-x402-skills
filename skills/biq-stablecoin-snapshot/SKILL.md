---
name: biq-stablecoin-snapshot
description: Pay $0.02 for Blockchain IQ's stablecoin snapshot (Circle's USDC on Ethereum, Base and Arbitrum and EURC on Ethereum and Base, with supply, 7/30-day supply change, net issuance by minter class, mints and burns, pause state and blacklist activity) read straight from the token contracts over x402. Use when you need to judge stablecoin supply direction, issuer behaviour or blacklist activity without trusting an aggregator's numbers.
tags: [stablecoin, usdc, eurc, circle, x402, supply, onchain, research]
version: 1.0.0
---

# BIQ Stablecoin Snapshot

A paid, parameter-free read of Circle's stablecoin contracts: supply,
supply direction, who minted, who burned, whether the token is paused, and
how big the blacklist is.

**Resource:** `GET https://www.blockchainiq.co/api/x402/v1/stablecoins`
**Price:** $0.02 (20000 atomic USDC, Base mainnet)
**Parameters:** none.

## When to use this

* You are asked whether stablecoin supply is expanding or contracting.
* You want net issuance split by minter class (CCTP v1, CCTP v2, gateway,
  unlabelled) rather than a single supply number.
* You are checking whether a token is paused, when it was last upgraded, or
  who holds the roles.
* You need blacklist size and 30-day add/remove counts.

## How to run it

```bash
export X402_PRIVATE_KEY=0x...
python scripts/stablecoin_snapshot.py
```

```python
from biq_x402 import BiqX402Client

client = BiqX402Client.from_env()
result = client.get("/api/x402/v1/stablecoins")
for entry in result.data["tokens"]:
    print(entry["chain"], entry["token"], entry["totalSupply"])
```

## What comes back

A list of entries, one per token-chain pair, plus a top-level `count` and
the minter `classes`.

Each entry:

| Field | Meaning |
| --- | --- |
| `chain`, `token`, `contract` | Which token on which chain |
| `asOfDay`, `asOfBlock`, `asOfTime` | How fresh the read is |
| `totalSupply` | Total supply in token units (USDC in dollars, EURC in euros) |
| `supplyChange` | `d1`, `d7`, `d30` change |
| `netIssuance7d` | 7-day net issuance split by `cctpV1`, `cctpV2`, `gateway`, `unlabelled` |
| `completeDays7d` | How many of the last 7 days are complete — lower means gaps |
| `mints7d`, `burns7d` | 7-day counts |
| `paused` | Whether the token contract is paused |
| `implementation` | The current implementation behind the proxy |
| `lastUpgradeAt` | When it last upgraded |
| `roles` | Who holds which admin role |
| `blacklist` | `current` size, `complete` flag, `adds30d`, `removes30d` |
| `lastControlEvent` | The most recent control event seen |
| `historyFrom` | How far back the daily history goes |
| `openGaps` | Days that could not be read |
| `refreshedAt` | When this entry was last refreshed |

## Reading it honestly

1. **Check `completeDays7d` and `openGaps` first.** A supply change computed
   over 5 complete days is not a 7-day change. Say which days you had.
2. **`supplyChange` and `netIssuance7d` can disagree** — supply change is a
   level-to-level diff across a date boundary, net issuance is a sum of
   events. If they disagree materially, the gap is the interesting part.
3. **`unlabelled` issuance is a real category, not a rounding error.** Do
   not silently fold it into a minter class.
4. **`paused: true` dominates every other field.** A paused token's supply
   number describes the past, not the present.
5. **A 503 means you were not charged.** The service returns 503 when the
   data is more than 36 hours old or missing. Do not report it as a
   failure of the payment.

## Related paid resources

* `/api/x402/v1/stablecoins/events` ($0.02) — every control event, with a
  cursor. Each page is a separate paid call.
* `/api/x402/v1/stablecoins/history` ($0.02) — daily history for one
  token-chain.

See `references/fields.md` for the full field list and
`scripts/stablecoin_snapshot.py` for the runnable version.
