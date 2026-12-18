---
name: biq-signed-oracle
description: Buy one signed price from Blockchain IQ's Oracle over x402 ($0.03 USDC on Base) and verify it locally — ECDSA signer recovery plus ML-DSA-65 and SLH-DSA-SHA2-128f post-quantum signatures over the same digest — then check the free daily transparency log. Use when an agent needs a price it can prove came from BIQ's oracle key, or needs to verify a report someone else forwarded, before acting on the number.
tags: [crypto, oracle, x402, ecdsa, ml-dsa-65, slh-dsa, post-quantum, verification, price-feed]
version: 1.0.0
---

# BIQ Signed Oracle

Most price feeds ask you to *trust* the seller. The Blockchain IQ Signed
Oracle asks you to *check* them: every paid price comes with an ECDSA
signature and two post-quantum signatures over the same 32-byte digest, and
all of it can be verified offline, with no key and no RPC.

**Resource:** `GET https://www.blockchainiq.co/api/x402/v1/oracle/price/{symbol}`
**Price:** $0.03 (30000 atomic USDC, Base mainnet)
**Symbols:** `WETH`, `cbXRP`, `cbBTC`, `cbETH` — tokenized equities only.
An unknown symbol returns **HTTP 404 and is not charged**.

## What is verified (all local)

| # | Check | How |
|---|---|---|
| 1 | Digest binding | `digest == pq.digest`, a 32-byte hex value |
| 2 | ECDSA signer | recover the address from `signature` over the digest (eth_keys), compare with `ecdsa.signer` from `/oracle/keys` |
| 3 | ML-DSA-65 (FIPS 204) | `dilithium-py`, message = digest, context = `reportContext` |
| 4 | SLH-DSA-SHA2-128f (FIPS 205) | `slh-dsa`, same digest, same context |
| 5 | Freshness | `report.observedAt <= now < report.expiresAt` |
| 6 | Price consistency | `report.value / 10**decimals == priceUsd`, chain/verifier/symbol pinned |

The context string is `"BIQ Oracle report v1"`. The ECDSA signature covers the
EIP-712 digest (`BIQ Oracle`, version `1`); the two PQ signatures cover the
same digest with that context (pure-signature encoding `0x00 || len(ctx) || ctx || digest`).

## How to run it

```bash
# 1) Offline: verify the bundled real capture (free, no key)
python scripts/verify_signed_oracle.py

# 2) Free: verify one UTC day's transparency log
python scripts/verify_signed_oracle.py --log 2026-12-18

# 3) Live: pay $0.03 for one signed price and verify it
export X402_PRIVATE_KEY=0x...          # the payer key, read from the environment only
python scripts/verify_signed_oracle.py --live cbBTC
```

The post-quantum checks need two optional pure-Python packages:

```bash
pip install -r requirements-oracle.txt    # dilithium-py, slh-dsa
```

Without them the ECDSA, digest, price and freshness checks still run and the
PQ rows print `verified: False (unavailable: ...)` — a missing package is
reported, never silently treated as a pass.

## What comes back (excerpt of the real 2026-12-18 cbBTC capture)

```jsonc
{
  "symbol": "cbBTC",
  "feed": "BIQ_PRICE_BASE:cbBTC/USD",
  "priceUsd": "45173.29105",
  "network": "base", "chainId": 8453,
  "verifier": "0x1ab62916a7978d7d700930bc9176533ce16bd330",
  "signer": "0x92AACe6225d11efCa7eCc47e247C588C8B4Ef681",
  "report": {
    "feedId": "0xdcb1cb50…6678f8",
    "value": "4517329105000", "decimals": 8,
    "observedAt": "1797555003", "expiresAt": "1797684603",
    "metaHash": "0x7f83d1e5…f775f9"
  },
  "signature": "0x…",                  // ECDSA, 65 bytes
  "digest": "0xd0047a2b…6569ea",       // EIP-712 digest all four signatures cover
  "meta": "{\"grade\":\"A\",\"decision\":\"sign\",\"n_pools\":9,…}",
  "check": { "decision": "sign", "concerns": [] },
  "pq": {
    "scheme": "biq-oracle-hybrid-v1",
    "context": "BIQ Oracle report v1",
    "signatures": [
      { "alg": "ML-DSA-65", "keyId": "94a794cb…142c2", "signature": "…" },
      { "alg": "SLH-DSA-SHA2-128f", "keyId": "9092bd7b…a4850", "signature": "…" }
    ]
  }
}
```

## The free transparency log

`GET https://www.blockchainiq.co/api/x402/v1/oracle/log/{YYYY-MM-DD}` returns
that UTC day's report digests and a root:

```
root = SHA-256( concat( sorted(report digests as 32 raw bytes) ) )
```

The root is signed by the same PQ keys with context
`"BIQ Oracle daily log v1"`. `verify_daily_log()` recomputes the root from the
listed digests and verifies both signatures over it. A report's own `digest`
appears in the log, so a price you were handed can be checked against a
public, append-only list.

## How an agent should use it

1. Before acting on a price someone gave you: call the tool, get `verified: true`,
   then read `priceUsd`. The helper refuses to return a price whose signatures
   fail — a tampered or expired report raises instead of returning a number.
2. Cross-check `meta.grade` / `check.decision` and `meta.previous_price_usd`
   for a sanity delta; treat `decision != "sign"` as a reason not to act.
3. If you need an audit trail, verify the daily log for the day of the report.

## Files

| File | Purpose |
|---|---|
| `src/biq_x402/oracle.py` | verifier: `verify_oracle_report`, `verify_daily_log`, `daily_log_root`, `recover_ecdsa_signer` |
| `scripts/verify_signed_oracle.py` | CLI: offline capture, `--log DAY`, `--live SYMBOL` |
| `tests/test_oracle.py` | offline tests over the real capture (negative cases included) |
| `tests/fixtures/oracle/` | real captured `keys.json`, `price-cbbtc.json`, `log-2026-12-18.json` |
| `requirements-oracle.txt` | optional PQ packages |
