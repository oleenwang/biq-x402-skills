# Security notes

## The threat this client is built against

An x402 client signs an authorization that transfers real money. The
dangerous failure is not a crash — it is signing *more* than you meant to,
or signing for *someone else*. Every design decision below follows from
those two.

## Keys

* The private key is read from the environment variable `X402_PRIVATE_KEY`
  (or `PRIVATE_KEY`). It is never read from a file, never read from a
  config file, never prompted for interactively.
* The key is never logged. No log line, exception message, repr or summary
  in this package contains it. The `signing` module holds it in a local
  variable and drops it when it goes out of scope.
* The key is never written to disk by this code.
* `.gitignore` excludes `.env*`, `*.key`, `*.pem`, `keystore` files and
  `wallet.json`.
* `scripts/check_no_secrets.py` scans the tree for key-shaped strings, and
  `tests/test_no_secrets.py` fails the suite if one is committed. Both run
  offline.

**Use a dedicated wallet.** The wallet in `X402_PRIVATE_KEY` should hold
only what a single call costs. Do not put a long-lived vault key in it.

## Spending

The amount cap defaults to **$0.02** (20000 atomic USDC). A server that
asks for more gets no signature. The cap is configurable with
`X402_MAX_AMOUNT_ATOMIC`.

`SpendBudget` tracks the running total for a process, so a loop that calls
the API repeatedly cannot quietly spend more than the budget you gave it.

The `payTo` allowlist is an exact-address match against a known set, not a
prefix or a shape check. A malicious or compromised seller cannot redirect
your payment by changing one field in the challenge.

## What is retried, and what is not

Transport failures on the **unpaid** request are retried with exponential
backoff (3 attempts by default). A request that has already been paid is
never retried automatically: a retry could be charged twice. If the paid
request fails, the client reports `SettlementError` and you can look up the
transaction on-chain.

## Third-party code

The client uses `requests`, `eth-account` and `eth-utils`, and optionally
the official `x402` SDK. The SDK is used when it is importable; the
self-contained signer is the fallback. Both produce the same wire format,
and `tests/test_wire_format.py` asserts that.

## The free prober

`biq_x402.conformance.probe()` sends an ordinary unauthenticated request
and grades the answer. It never signs and never calls a facilitator, so
probing a seller you do not trust costs nothing and cannot move money.

## Reporting a problem

Open an issue on the repository. Please do not include a private key, a
mnemonic, or a full transaction payload that contains one.
