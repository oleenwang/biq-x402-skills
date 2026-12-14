---
name: biq-x402-conformance-audit
description: Pay $0.02 for Blockchain IQ's x402 Conformance Index (the top 1,000 x402 sellers ranked A-F by how correctly they answer a payment challenge) over x402, then cross-check the roster against a free local probe to produce a graded audit of which sellers actually implement x402 v2 correctly. Use when you need to know who in the x402 market is safe to pay, or when you are building a payment client and want to know the shape of the market you are joining.
tags: [x402, conformance, audit, payments, discovery, agents, research]
version: 1.0.0
---

# BIQ x402 Conformance Audit

The roster of sellers is a paid read. The *audit* is free: this skill ships a
local conformance checker that probes an endpoint itself, without paying, and
grades what it finds.

**Paid resource:** `GET https://www.blockchainiq.co/api/x402/v1/x402-market`
**Price:** $0.02 (20000 atomic USDC, Base mainnet)
**Parameters:** none.

## When to use this

* You are choosing a seller to pay and want a graded list, not anecdotes.
* You are writing your own x402 client and want to see the shape of the
  market you are joining.
* You want to find out how much of the x402 market actually returns a valid
  402, actually speaks v2, and actually carries a schema.

## How to run it

```bash
export X402_PRIVATE_KEY=0x...
python scripts/x402_conformance_audit.py            # paid roster + local audit
python scripts/x402_conformance_audit.py --free     # local audit only, no payment
```

## What comes back

```jsonc
{
  "asOf": "2026-11-…",
  "lastProbeAt": "2026-11-…",
  "summary": { /* the day's totals and the share of probed resources that
                   returned a valid 402, spoke x402 v2 and carried a schema */ },
  "methodology": { /* how the index is built */ },
  "attribution": { /* provenance */ },
  "sellers": [
    {
      "rank": 1, "payTo": "0x…", "network": "eip155:8453", "asset": "0x…",
      "scheme": "exact", "grade": "A", "score": 0.97,
      "resources": 12, "hosts": ["…"], "hostnames": ["…"], "serviceNames": ["…"],
      "uptime7d": 0.999, "firstSeenDay": "2026-03-…", "lastSeenAt": "2026-11-…",
      "minPriceUsd": 0.01, "maxPriceUsd": 0.5,
      "l30Payers": 41, "l30Calls": 233, "sampleResource": null
    }
  ]
}
```

`scheme` and `sampleResource` are `null` until the roll-up carries them.

## The free part: `biq_x402.conformance`

The interesting piece of this skill is that the audit does not need to trust
the grade. `biq_x402.conformance.probe()` sends an ordinary unauthenticated
request to a seller's resource and grades the answer:

| Check | What it grades |
| --- | --- |
| `returns_402` | The seller actually asks for payment |
| `valid_challenge` | The `PAYMENT-REQUIRED` header decodes into a usable challenge |
| `v2` | `x402Version` is 2 |
| `has_schema` | The challenge carries a `resource` object with `url`, `description`, `mimeType` |
| `has_accepts` | The challenge offers at least one `accepts` entry |
| `caip2_network` | The offered network is CAIP-2 (`eip155:8453`), not a bare name |
| `has_amount` | The amount is a positive integer string |
| `consistent_terms` | `amount` and `payTo` agree across every offered scheme |

The grader returns a letter from the same A–F scale and a per-check detail
list. Probing is free: the request is not paid, so no facilitator call is
made and no funds move.

```python
from biq_x402.conformance import probe, grade

report = probe("https://example-seller.example/api/data")
print(report.grade, report.checks)
```

## Reading it honestly

1. **A grade is not a guarantee.** `grade` reflects the seller's observed
   behaviour over the probe window, not a future payment.
2. **The roster is a snapshot of `payTo` wallets on one network.** A wallet
   can host several hosts; `hosts` and `hostnames` tell you which.
3. **`uptime7d` and `l30Calls` are volume signals.** A low-volume seller
   with a high grade is a worse bet than a busy one with the same grade.
4. **Cross-check with the free local probe** before you point a real client
   at a seller you have never paid.

## Files

* `references/methodology.md` — how the index is built and how to read a grade.
* `scripts/x402_conformance_audit.py` — the runnable audit.
* `src/biq_x402/conformance.py` — the free prober and grader (in the
  repository's `src/` directory).
