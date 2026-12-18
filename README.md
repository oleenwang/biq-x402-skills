# biq-x402-skills

**Blockchain IQ Happy Holidays contest — Bankr skills package slot.**

Five [Bankr-format](https://docs.bankr.bot/skills/in-bankr/skill-format)
agent skills that buy Blockchain IQ market data over the **x402** payment
protocol, plus the small, dependency-light Python client that makes those
payments safely and reproducibly.

Three of the skills read one paid resource each and print it. The fourth —
**`biq-asset-verdict`** — buys *three* separately priced resources, fuses them
into one decision (**ACCUMULATE / HOLD / REDUCE**) and then **proves** the
decision is grounded: every number it prints is resolved in the payload that
was actually paid for, and the script exits non-zero if it cannot. The fifth —
**`biq-signed-oracle`** — pays $0.03 for a signed price and verifies the
ECDSA + ML-DSA-65 + SLH-DSA-SHA2-128f signatures locally before you use it.

Everything in this repository runs from a clean clone. The only things you
need are a Python 3.9+ interpreter, an EVM wallet with a little USDC on
**Base mainnet**, and that wallet's private key in an environment variable.
**No API key, no account, no registration, no KYC.**

### Judge: 30-second reproduction

```bash
git clone https://github.com/oleenwang/biq-x402-skills.git && cd biq-x402-skills
pip install -r requirements.txt
export X402_PRIVATE_KEY=0x<your 64-hex-char key>       # a wallet with >= $0.01 USDC on Base
python scripts/make_paid_call.py --resource brief       # ONE real paid call, $0.01
```

That performs one real x402 payment to
`https://www.blockchainiq.co/api/x402/v1/brief` ($0.01) and prints the
settlement receipt, including the Base transaction hash:

```text
[challenge] 402 from https://www.blockchainiq.co/api/x402/v1/brief
[terms]     network=eip155:8453 asset=0x833589…2913 payTo=0x617d…7C9e amount=10000 ($0.0100)
[guard]     amount within cap $0.0200; budget spent $0.0000
[payment]   PAYMENT-SIGNATURE header attached (EIP-3009, exact scheme)
[response]  200
[receipt]   success=True payer=0x7D31…7B8D network=eip155:8453
[tx]        0x<the Base transaction hash of this payment>
[explorer]  https://basescan.org/tx/0x<the same hash>
```

The transaction hash of the contest-entry payment is public chain data and is
listed in [`EVIDENCE.md`](EVIDENCE.md); its receipt was reconstructed from the
public Base JSON-RPC (`eth_getTransactionByHash`, `eth_getTransactionReceipt`,
`eth_getBlockByNumber`) and decoded in section 2 of that file.

### The composite skill — what this entry actually does

```bash
python scripts/asset_verdict.py --asset SOL      # $0.05 total, three paid reads, one verdict
```

| Order | Resource | Price | What it contributes |
| --- | --- | --- | --- |
| 1 | `/api/x402/v1/market-cap` | $0.02 | supply structure (circulating vs max) and market cap |
| 2 | `/api/x402/v1/brief` | $0.01 | 7d/30d momentum, events in the next 48h, risk flags |
| 3 | `/api/x402/v1/stablecoins` | $0.02 | USDC supply change, paused flag, blacklist growth |

The score blends momentum (55%), liquidity (20%) and stability (25%), then
walks every evidence item back into the paid body it came from. A quoted
seller string must appear verbatim; a number must exist in the data. If
anything fails, the script prints `grounding FAILED` and exits non-zero — it
cannot print a number it cannot point at.

---

### Judges' quickstart (5 minutes)

| | |
|---|---|
| **Slot** | Bankr skills package (5 skills; the slot requires at least 3) |
| **Repo** | <https://github.com/oleenwang/biq-x402-skills> (public, MIT) |
| **Payout wallet (Base)** | `0x7D3142475b7f1E59908f44990267bA06aBEB7B8D` |
| **Commitment** | The repository stays public for at least 90 days after payment. |

```sh
git clone https://github.com/oleenwang/biq-x402-skills && cd biq-x402-skills
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-oracle.txt pytest
python scripts/check_no_secrets.py                  # -> "no secrets found"
python -m pytest tests -q                           # 137 offline tests (134 passed + 3 skipped without the oracle extras)
python skills/biq-signed-oracle/scripts/verify_signed_oracle.py   # offline: VERIFIED (ECDSA + ML-DSA-65 + SLH-DSA-SHA2-128f)
python scripts/asset_verdict.py --asset SOL --fixtures tests/fixtures/asset_verdict_payloads.json  # offline, $0
export X402_PRIVATE_KEY=0x...                       # your own funded Base wallet (USDC only)
python scripts/make_paid_call.py --resource brief   # ONE real paid call: GET /brief, $0.01 USDC on Base
```

The last command prints the `[challenge]` / `[terms]` / `[guard]` / `[payment]` /
`[response]` / `[receipt]` / `[tx]` / `[explorer]` lines shown above. The
optional `requirements-oracle.txt` (`dilithium-py`, `slh-dsa`, both pure
Python) turns on the two post-quantum checks; everything else works without
it, and without those packages the three PQ tests are skipped, never silently
passed.

**Real paid calls already settled on Base mainnet**

| When | Resource | Price | Transaction |
|---|---|---|---|
| 2026-12-13 | `GET /brief` through the client | $0.01 | [`0xec5b425c…cd8195`](https://basescan.org/tx/0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195) |
| 2026-12-18 | `GET /oracle/price/cbBTC` — Signed Oracle | $0.03 | [`0x9700195f…793d51c`](https://basescan.org/tx/0x9700195f10f1a635f08284131c3e293a721243f312fed519ba224c707793d51c) |

### How the judging criteria map to this repo

| Criterion | Where to look |
|---|---|
| **Payment handling** (technical) | `src/biq_x402/`: `challenge.py` decodes the 402 `PAYMENT-REQUIRED`; `guards.py` enforces the per-call cap and budget before signing; `signing.py` builds the EIP-3009 authorization; `client.py` drives 402 → sign → retry → 200 + receipt. Tests: `tests/test_client.py`, `tests/test_guards.py`, `tests/test_challenge.py`, `tests/test_wire_format.py`. |
| **Error handling** (technical) | `src/biq_x402/errors.py` hierarchy: policy refusals, transport errors, unexpected responses, settlement failures. A malformed challenge, an over-cap amount, a wrong asset/payTo or a failed settlement raises instead of pretending success. Tests: `tests/test_client.py`, `tests/test_guards.py`. |
| **No secrets** (technical) | `scripts/check_no_secrets.py` scans every text file for key-shaped values (exit 1 if found) and `tests/test_no_secrets.py` makes that part of the suite. `X402_PRIVATE_KEY` is read from the environment only; tests use an unfunded throwaway key. |
| **Tests** (technical) | `python -m pytest tests -q` = 137 offline tests (134 passed + 3 skipped when the optional PQ packages are absent; 137 passed with them). No network, no money. CI runs the secret scan and the suite on every push. |
| **Creativity** | Two differentiators. **`biq-asset-verdict`**: combines three separately priced reads ($0.02 + $0.01 + $0.02) into one decision and audits every printed number back to the paid payload (`skills/biq-asset-verdict/`, `tests/test_asset_verdict.py`). **Signed Oracle** (below): pay $0.03 for a *signed claim*, then verify it locally — ECDSA signer recovery + ML-DSA-65 + SLH-DSA-SHA2-128f over the same digest — plus the free daily transparency log (`src/biq_x402/oracle.py`, `skills/biq-signed-oracle/`). |

## What is in this repository

| Path | What it is |
| --- | --- |
| `skills/` | Five [Bankr-format](https://docs.bankr.bot/skills/in-bankr/skill-format) skills, each with a `SKILL.md` |
| `src/biq_x402/` | The reusable client: 402 challenge handling, payment signing, spend guards, error handling |
| `scripts/` | Runnable entry points, including the one-line paid call above |
| `tests/` | Offline unit tests. No network access, no money, no private key required |
| `docs/` | Protocol notes: how the handshake works, what the guards do, how to audit an endpoint |
| `evidence/` | Real captured output of the offline commands quoted in this README (no network, no key, no money) |
| `EVIDENCE.md` | Contest evidence: verified payment receipt, reproduction steps, spend accounting, limitations |
| `requirements-oracle.txt` | Optional `dilithium-py` + `slh-dsa` that enable the two post-quantum checks |
| `tests/fixtures/oracle/` | Real captured signed-oracle report, `/oracle/keys` and daily log (public signed values) |
| `tests/fixtures/asset_verdict_payloads.json` | Recorded market-cap, brief and stablecoin payloads for the offline composite run |

### The five skills

1. **`biq-market-brief`** — opens an agent loop with a $0.01 market brief
   (BTC/ETH/SOL/XRP, 24h/7d/30d moves, events in the next 48h, risk flags)
   and turns it into a short, citable situation note.
2. **`biq-stablecoin-snapshot`** — a $0.02 read of Circle's USDC/EURC
   contracts: supply and supply change, mint/burn counts, net issuance split
   by minter class, blacklist size and control events.
3. **`biq-x402-conformance-audit`** — a $0.02 read of the Blockchain IQ x402
   Conformance Index, cross-checked against the free public index, producing
   a graded list of x402 sellers and their payment behaviour.
4. **`biq-asset-verdict`** — the composite: buys market-cap ($0.02), brief
   ($0.01) and stablecoins ($0.02) for $0.05, blends momentum 55% / liquidity
   20% / stability 25% into ACCUMULATE / HOLD / REDUCE, and attaches a
   grounding proof that resolves every printed number and verbatim quote in
   the paid payloads. Exit code 1 if grounding fails; reasoning in
   `skills/biq-asset-verdict/references/verdict-method.md`.
5. **`biq-signed-oracle`** — pays $0.03 for a signed price and verifies it locally (ECDSA + ML-DSA-65 + SLH-DSA-SHA2-128f + freshness + price consistency), then checks the free daily transparency log; refuses to return an unverified number.

Each skill ships a `SKILL.md` with YAML frontmatter (`name`, `description`,
`tags`, `version`), a `references/` folder with the details an agent needs,
and a `scripts/` folder with the runnable helper.

---

## How the payment actually works

x402 is a two-message HTTP handshake. The client never sends an API key and
never sends a credit card; it sends a *signed authorization* instead.

1. **Request.** `GET https://www.blockchainiq.co/api/x402/v1/brief`
2. **Challenge.** The server answers `402 Payment Required` and puts the
   payment terms in the `PAYMENT-REQUIRED` header (base64-encoded JSON):
   which network, which asset, which `payTo` address, and the exact amount.
3. **Authorization.** The client signs an EIP-3009
   `TransferWithAuthorization` for that exact amount, and re-sends the
   request with the payload in the `PAYMENT-SIGNATURE` header.
4. **Settlement.** A facilitator verifies the signature, pulls the funds and
   settles the payment on-chain, then the server returns the data with a
   `PAYMENT-RESPONSE` header containing the payer and the transaction hash.

The important property for an agent is that **the client decides how much it
is willing to pay before it signs anything**. This repository treats that as
a hard rule, not a convention — see [Spend guards](#spend-guards).

### x402 v2 payload shape

```jsonc
{
  "x402Version": 2,
  "payload": {
    "authorization": {
      "from": "0x…",           // the payer
      "to": "0x…",             // the server's payTo
      "value": "10000",        // 10000 atomic USDC = $0.01
      "validAfter": "0",
      "validBefore": "1797208468",
      "nonce": "0x…"
    },
    "signature": "0x…"        // EIP-712 signature over the authorization
  },
  "accepted": {                // the terms the client agreed to
    "scheme": "exact",
    "network": "eip155:8453",
    "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", // USDC on Base
    "amount": "10000",
    "payTo": "0x617dA9383fbA67e86137BC4924b8b7E400fB7C9e",
    "maxTimeoutSeconds": 300,
    "extra": { "name": "USD Coin", "version": "2" }
  },
  "resource": { "url": "…", "description": "…", "mimeType": "application/json" }
}
```

The EIP-712 domain is `{ name: "USD Coin", version: "2", chainId: 8453,
verifyingContract: <USDC on Base> }`.

---

## Install

```bash
git clone https://github.com/oleenwang/biq-x402-skills.git
cd biq-x402-skills
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` installs the official [`x402`](https://pypi.org/project/x402/)
SDK with its EVM extra (`x402[evm]`), plus `eth-account` and `eth-utils`. The
SDK is used when it is importable; the client also contains a self-contained
fallback signer so the repository still works if the SDK cannot be installed.
Both paths produce the same wire format — `tests/test_wire_format.py` asserts
that against the SDK's `ExactEvmScheme` on every test run. `pytest` is only
needed to run the tests: `pip install pytest` (or use the `[test]` / `[sdk]`
extras declared in `pyproject.toml`).

## Configure

```bash
export X402_PRIVATE_KEY=0x<64 hex chars>     # required, read from the environment only
export X402_MAX_AMOUNT_ATOMIC=20000           # optional, default 20000 ($0.02)
export X402_NETWORK=eip155:8453               # optional, default Base mainnet
export X402_BASE_URL=https://www.blockchainiq.co
```

The private key is read from `X402_PRIVATE_KEY` (or `PRIVATE_KEY`) and is
never written to disk, never logged, and never committed. `.gitignore` covers
`.env*`, `*.key` and `*.pem`. `scripts/check_no_secrets.py` scans the tree and
fails if anything key-shaped is committed.

## Run

```bash
# one paid call ($0.01) with the full receipt printed
python scripts/make_paid_call.py --resource brief

# a free call: the catalog lists every resource and its price
python scripts/make_paid_call.py --catalog

# the three single-resource skills
python scripts/market_brief.py
python scripts/stablecoin_snapshot.py
python scripts/x402_conformance_audit.py

# the composite skill: three paid reads -> one grounded verdict ($0.05)
python scripts/asset_verdict.py --asset SOL
python scripts/asset_verdict.py --asset SOL --json

# the composite skill offline, against recorded payloads: no network, no key, no money
python scripts/asset_verdict.py --asset SOL --fixtures tests/fixtures/asset_verdict_payloads.json

# the Signed Oracle offline, against the real captured report: no network, no key
python skills/biq-signed-oracle/scripts/verify_signed_oracle.py
```

`make_paid_call.py` prints the challenge it was given, the amount it
agreed to, and the settlement receipt:

```text
[challenge] 402 from https://www.blockchainiq.co/api/x402/v1/brief
[terms]     network=eip155:8453 asset=0x833589…2913 payTo=0x617d…7C9e amount=10000 ($0.0100)
[guard]     amount within cap $0.0200; budget spent $0.0000
[payment]   PAYMENT-SIGNATURE header attached (EIP-3009, exact scheme)
[response]  200
[receipt]   success=True payer=0x7D31…7B8D network=eip155:8453
[tx]        0x<the Base transaction hash of this payment>
[explorer]  https://basescan.org/tx/0x<the same hash>
```

`asset_verdict.py` prints the decision, every evidence item with the payload
path it came from, the risks, and the grounding result. This is the offline
run against `tests/fixtures/asset_verdict_payloads.json` (only the
machine-specific absolute path on the `fixtures` line is shortened):

```text
mode             OFFLINE FIXTURES (no payment, no network)
fixtures         /path/to/biq-x402-skills/tests/fixtures/asset_verdict_payloads.json

asset            SOL
verdict          REDUCE  (score -38.88, confidence 1.0)
components       momentum -90.10  liquidity +28.36  stability +20.00

evidence (every number below is resolved in the paid payload):
  - brief.data.coins[1].change30d = -25.43
      SOL moved -25.43% over 30d
  - brief.data.coins[1].change7d = -14.19
      SOL moved -14.19% over 7d
  - market-cap.data.coins[1].circulating = 420000000.0
      SOL has 420000000.0 circulating of 500000000.0 total supply
  - market-cap.data.coins[1].total = 500000000.0
      the total supply of SOL is 500000000.0
  - market-cap.data.coins[1].marketCapUsd = 22671600000.0
      the market capitalisation of SOL is 22671600000.0 US dollars
  - stablecoins.data[0].supplyChange.d7 = -1642516.689717
      USDC on base changed -1642516.689717 over 7d

risks:
  - [+20] brief.data.flags[0]: 1 high-importance event in the next 48h: Bank of Japan rate decision (2026-12-18)
  - [+35] brief.data.events[0].title: Bank of Japan rate decision
  - [+25] stablecoins.data[0].blacklist.adds30d: USDC on base added 11.0 blacklist addresses in 30d

grounding        OK - 6 evidence item(s) resolved in the paid payloads
```

A live run prints the same structure plus a `payments:` block with the real
Base transaction hash of each of the three paid calls. The human output and
the `--json` form are both in [`evidence/`](evidence/). Neither the human nor
the JSON output of a live run prints a key.

### Environment variables

| Variable | Required | Default | Meaning |
| --- | --- | --- | --- |
| `X402_PRIVATE_KEY` | **yes, for a paid call** | – | The payer wallet's private key. Read from the environment only; never logged, never written to disk. `PRIVATE_KEY` is accepted as a fallback name. |
| `X402_MAX_AMOUNT_ATOMIC` | no | `20000` | Per-call ceiling in atomic USDC ($0.02). A challenge above this is refused **before** signing. The composite run uses its own $0.06 budget. |
| `X402_NETWORK` | no | `eip155:8453` | The only network the guards will pay on. Base mainnet. |
| `X402_BASE_URL` | no | `https://www.blockchainiq.co` | The seller. Change it only if you deliberately want to point the client somewhere else. |
| `X402_SIGNER` | no | `sdk` | `sdk` uses the official x402 SDK; `native` uses the self-contained signer in `src/biq_x402/signing.py`. Both produce the same wire format — `tests/test_wire_format.py` asserts it. |

**No API key, no Blockchain IQ account, no registration, no KYC.** The only
credential the client uses is the payer wallet's own key, and it needs that
key because the payment *is* the authentication.

### Troubleshooting

| Symptom | What it means | What to do |
| --- | --- | --- |
| `configuration error: no private key in the environment: set X402_PRIVATE_KEY=0x<64 hex chars>` | No payer key in the environment. Exit code **2**. Nothing was signed. | `export X402_PRIVATE_KEY=0x…` and retry. |
| `refused to pay: amount 10000 exceeds the cap 1 ($0.0100 > $0.0000)` | The server asked for more than the guard allows. Exit code **3**. **Nothing was signed and nothing was charged.** | Raise `X402_MAX_AMOUNT_ATOMIC` deliberately, or use a cheaper resource. |
| `SettlementError` — facilitator rejected the authorization | The facilitator would not honour the signed authorization — usually a stale nonce or a balance problem. | Check the USDC balance and nonce; retry. |
| `TransportError` — request timed out | Network hiccup. Only **unpaid** requests are retried, with exponential backoff (3 attempts). | Retry; if it persists, check the free `catalog` endpoint. |
| `ResourceUnavailableError` (503) | The seller's data is stale. **BIQ does not charge for a 503.** | Retry later. The composite skill records this as a data gap and continues. |
| `Insufficient funds` / settlement rejected | The payer wallet does not hold enough USDC on Base. | Fund the wallet with at least $0.01 of Base USDC (`0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`). |
| `SignatureError` / `InvalidSignature` | The key does not match the payer address the server expects, or the key is malformed. | Check that the key is 64 hex characters and that it is the key of the wallet you funded. |
| The payment went through but the receipt is missing | The facilitator settled on-chain but the response header was lost. | Check BaseScan for the hash. The money moved exactly once — the client never re-signs a settled payment. |
| `grounding FAILED` from `asset_verdict.py` | The verdict contained a claim that could not be resolved in the paid payload. This is the safety net working. | Exit code **1**. Report it — it means a bug in the skill, not in the data. |

---

## Verified paid call (Base mainnet)

A real paid call was made to `GET /api/x402/v1/brief` and settled on Base. The transaction was included in the contest entry, and Blockchain IQ confirmed receipt on 2026-12-15 (UTC):

> "we have confirmed the transaction on Base: 0.01 USDC received at our address on 12/13/2026."

| Field | Value |
| --- | --- |
| Transaction | `0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195` |
| Explorer | <https://basescan.org/tx/0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195> |
| Network | Base mainnet (`eip155:8453`) |
| Asset | USDC on Base (`0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`) |
| Amount | `10000` atomic units = **0.01 USDC** (the Transfer log's data field is `…2710` hex) |
| Resource / price | `/api/x402/v1/brief` — $0.01 |
| Receipt | `status = 1` (success), block `70088251`, 2 logs (`AuthorizationUsed` + USDC `Transfer`) |

The transaction hash is public chain data; it is allowlisted by exact value in the secret scanner so that documenting it is not mistaken for a key. No wallet key, signature or `.env` file is in this repository. The scripts and the offline test suite never send a real payment: only `make_paid_call.py` (with your own `X402_PRIVATE_KEY`) does.

---

## Spend guards

`src/biq_x402/guards.py` refuses to sign unless **all** of these hold:

* the scheme is `exact` and the network is the one you allowed
  (`eip155:8453` by default);
* the asset is the expected token on that network (USDC on Base by default);
* the `payTo` address is on your allowlist — an allowlist, not a
  "does it look right" check;
* the amount is above zero and at or below `X402_MAX_AMOUNT_ATOMIC`
  (default `20000`, i.e. $0.02);
* the amount has not changed between the challenge and the signing step.

If a server asks for more than the cap, the client raises
`PaymentPolicyError` and **no signature is produced**. The checks run
twice: once on the terms the server sent, and once more on the terms that
were actually signed, so a challenge that changes between the two steps
cannot get a signature for the new amount.

The whole budget for one process run is also tracked, so a script that
loops cannot quietly spend more than it was given.

## Error handling

| Situation | Behaviour |
| --- | --- |
| Server does not return 402 | `UnexpectedResponseError`, with the status and body excerpt |
| Challenge header missing or undecodable | `ProtocolError` |
| Terms violate the allowlist or the cap | `PaymentPolicyError`, nothing signed |
| Facilitator rejects the authorization | `SettlementError`, with the facilitator's message |
| Server answers 503 | `ResourceUnavailableError` — BIQ does not charge for a 503 |
| Network timeout / connection reset | `TransportError`, with the retry count |
| Body is not JSON | `UnexpectedResponseError` with the first 200 characters |

Network errors are retried with exponential backoff (3 attempts by default).
Retries **never** re-sign and re-send a payment: only unpaid requests are
retried.

## Signed Oracle — verify the data, don't just trust it

Blockchain IQ's **Signed Oracle** (`GET /api/x402/v1/oracle/price/{symbol}`, **$0.03 USDC on Base**, symbols `WETH`, `cbXRP`, `cbBTC`, `cbETH`; an unknown symbol is HTTP 404 and **not charged**) returns a price plus four signatures over the same 32-byte EIP-712 digest. `src/biq_x402/oracle.py` verifies all of it locally — no key, no RPC:

| Check | Verified with |
|---|---|
| Digest binding | `digest == pq.digest`, 32 bytes |
| ECDSA secp256k1 | recover the signer over the digest (`eth_keys`, already a dependency of `eth-account`) and compare with the published `ecdsa.signer` and the report's own `signer` |
| **ML-DSA-65** (FIPS 204) | `dilithium-py` verify over the digest, context `"BIQ Oracle report v1"` |
| **SLH-DSA-SHA2-128f** (FIPS 205) | `slh-dsa` verify over the same digest and context; both must verify |
| Freshness | `report.observedAt <= now < report.expiresAt` (optionally a tighter `max_age_seconds`) |
| Price consistency | `report.value / 10**decimals == priceUsd`; chain 8453, network `base`, verifier and symbol pinned |

```python
from biq_x402.oracle import verify_oracle_report, verify_daily_log, fetch_oracle_keys

keys = fetch_oracle_keys()          # free GET /oracle/keys
verdict = verify_oracle_report(result.data, keys)   # result = client.get("/api/x402/v1/oracle/price/cbBTC")
assert verdict["verified"], verdict["failures"]
print(verdict["priceUsd"])          # only use the number if verified is True
```

`verify_daily_log()` checks the free daily transparency log (`GET /oracle/log/{YYYY-MM-DD}`): the root is `SHA-256` over that UTC day's report digests, sorted and concatenated (32 raw bytes each), signed by the same PQ keys with context `"BIQ Oracle daily log v1"`.

```text
$ python skills/biq-signed-oracle/scripts/verify_signed_oracle.py
Blockchain IQ Signed Oracle — offline verification (no network, no key, no USDC)
scheme        biq-oracle-hybrid-v1
symbol/feed   cbBTC / BIQ_PRICE_BASE:cbBTC/USD
priceUsd      45173.29105
digest        0xd0047a2be6ab024fd291c01e02799f14c66db7baeffdf035c32f08014f6569ea
ECDSA signer  0x92AACe6225d11efCa7eCc47e247C588C8B4Ef681  matches published signer: True
PQ ML-DSA-65            keyId 94a794cbfd6fe84ba08968de96f142c2  verified: True
PQ SLH-DSA-SHA2-128f    keyId 9092bd7b14f0707ff3fd597a722a4850  verified: True
freshness     fresh   value/10^decimals == priceUsd: True
VERDICT       VERIFIED
daily log     2026-12-18 count=1 rootMatches=True pq=True -> VERIFIED
```

The CLI has three modes: offline over the bundled real capture (default), `--log 2026-12-18` (free, live), and `--live cbBTC` (pays $0.03 and verifies). `tests/test_oracle.py` covers the real capture and negative cases: tampered digest (ECDSA and both PQ checks fail), tampered `priceUsd`/`report.value`, expired/future report, wrong signer, wrong context, unknown `keyId`, flipped signature byte, dropped algorithm, wrong chain, tampered log root/signature. Without the optional PQ packages those three tests are skipped and the PQ rows print `unavailable` — never a silent pass.

## Tests

```bash
pip install pytest                 # test runner only; not required at runtime
python -m pytest tests -q          # or: python -m unittest discover -s tests
python scripts/check_no_secrets.py # standalone secret scan over the tree
```

Expected result (Python 3.11, requirements and oracle extras installed): **137 passed** in about 2 seconds; without the optional oracle extras: **134 passed, 3 skipped**. The 19 composite-skill tests in `tests/test_asset_verdict.py` drive the scoring rules and the grounding proof (tampered value, number not in data, non-verbatim quote, unpaid source, data gaps) against `tests/fixtures/asset_verdict_payloads.json`, entirely offline. One of the other tests drives the installed `x402` SDK's `ExactEvmScheme` with the same terms and asserts it produces the same payload shape as the built-in signer; it is skipped only if the SDK's EVM extra is missing (`pip install 'x402[evm]'`).

The test suite is offline: it mocks the HTTP layer with recorded 402 challenges and never touches the network, never needs a private key and never spends money. It covers challenge decoding, every spend-guard rejection, payload construction, base64 framing, error mapping, SDK wire compatibility, the Signed Oracle verification and negative cases, the composite verdict's scoring and grounding proof, and a secret-scanning check over the repository itself. GitHub Actions (`.github/workflows/ci.yml`) runs the secret scan and the offline suite on every push and pull request. The captured current run is in [`evidence/test-run.txt`](evidence/test-run.txt); guard paths are in [`evidence/guard-paths-output.txt`](evidence/guard-paths-output.txt) and [`evidence/guard-cap-refusal.txt`](evidence/guard-cap-refusal.txt).

---

## Slot

This entry is for the **Bankr skills package** slot of the Blockchain IQ
Happy Holidays build contest: a package of five skills in
`skills/`, each a `SKILL.md` with frontmatter and a runnable script, all
built on a payment client that makes real paid calls to the Blockchain IQ
x402 API. See [`EVIDENCE.md`](EVIDENCE.md) for the verified payment, the
reproduction steps, the captured output and the spend accounting.

## Links

* Blockchain IQ x402 catalog: <https://www.blockchainiq.co/api/x402/v1>
* Contest page: <https://www.blockchainiq.co/happy-holidays>
* x402 protocol: <https://x402.org>
* Bankr skill format: <https://docs.bankr.bot/skills/in-bankr/skill-format>

## License

MIT — see [LICENSE](LICENSE).
