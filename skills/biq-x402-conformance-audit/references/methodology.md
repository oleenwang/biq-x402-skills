# Methodology and grading

## What the paid roster is

`GET https://www.blockchainiq.co/api/x402/v1/x402-market` ($0.02) returns the
Blockchain IQ x402 Conformance Index: the top 1,000 x402 sellers, where a
seller is a `payTo` wallet on one network, ranked by a conformance grade
from Blockchain IQ's own daily unpaid probe of that seller's resources.

The response carries `asOf`, `lastProbeAt`, a `summary` of the day's
totals, a `methodology` block, an `attribution` block and the `sellers`
list.

## What the free local probe does

`biq_x402.conformance.probe(url)` sends an ordinary, unpaid request and
grades the answer. It costs nothing because no payment is ever made: the
402 is read, decoded and evaluated, and the client stops there.

| Check | Passes when |
| --- | --- |
| `returns_402` | The server answered `402 Payment Required` |
| `valid_challenge` | The `PAYMENT-REQUIRED` header decoded into a usable challenge |
| `v2` | `x402Version` is `2` |
| `has_schema` | `resource` has `url`, `description` and `mimeType` |
| `has_accepts` | The challenge offers at least one `accepts` entry |
| `caip2_network` | Every offered network is CAIP-2 (`eip155:8453`) |
| `has_amount` | Every offered amount is a positive integer |
| `consistent_terms` | All schemes quote the same amount and the same `payTo` |

## Grading

| Checks passed | Grade |
| --- | --- |
| 8 | A |
| 7 | B |
| 6 | C |
| 5 | D |
| 3–4 | E |
| 0–2 | F |

The score is `checks passed / 8`.

## Why this matters for a client, not just for a report

The checks are the same properties a payment client needs in order to work
on the first try:

* `caip2_network` — a v1-style bare network name such as `base` is
  rejected by current facilitators. A seller that quotes it will fail at
  settlement even though it looks correct in the challenge.
* `consistent_terms` — a seller that quotes two different amounts for two
  schemes can make a client sign the wrong one.
* `has_schema` — a client that echoes `resource` back to the facilitator
  needs `url`, `description` and `mimeType` to be present.
* `has_amount` — an amount of `0` is not a payment.

Running the probe before pointing a real client at a seller is therefore a
practical way to avoid a failed, possibly charged, first payment.

## Limits

* A grade describes observed behaviour, not a guarantee about the next call.
* The roster is a snapshot; a seller may change its implementation between
  the index build and your call.
* The probe reads only the unpaid answer. It cannot tell you whether the
  seller will actually settle once paid — only a paid call can show that,
  and that is exactly why this repository ships one.

## Sources

* Blockchain IQ Conformance Index (paid):
  <https://www.blockchainiq.co/api/x402/v1/x402-market>
* Blockchain IQ x402 catalog (free): <https://www.blockchainiq.co/api/x402/v1>
* x402 protocol: <https://x402.org>
