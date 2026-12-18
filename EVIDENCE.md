# EVIDENCE — biq-x402-skills

**Contest:** Blockchain IQ "Happy Holidays" build contest, 2026.
**Slot:** **Bankr skills package**.
**Repository:** <https://github.com/oleenwang/biq-x402-skills>
**License:** MIT (public repository).

---

## 1. What this entry is

A package of **five** [Bankr-format](https://docs.bankr.bot/skills/in-bankr/skill-format)
agent skills that pay for Blockchain IQ market data over the **x402** payment
protocol, built on a small dependency-light Python client that makes those
payments safely and reproducibly.

Three of the skills read one paid resource each. The fourth,
**`biq-asset-verdict`**, buys **three** separately priced resources
($0.02 + $0.01 + $0.02 = **$0.05**), fuses them into a single decision
(**ACCUMULATE / HOLD / REDUCE**) and attaches a **grounding proof**: every
number it prints is resolved in the paid payload it came from, quoted seller
strings are matched verbatim, and the script exits non-zero if anything
cannot be proven. The fifth, **`biq-signed-oracle`**, pays $0.03 for a signed
price report and verifies it locally (ECDSA secp256k1 + ML-DSA-65 +
SLH-DSA-SHA2-128f + freshness + price consistency) before the number is used.

| Skill | Paid resource | Price | Purpose |
| --- | --- | --- | --- |
| `biq-market-brief` | `/api/x402/v1/brief` | $0.01 | Situation note from BTC/ETH/SOL/XRP momentum + 48h events |
| `biq-stablecoin-snapshot` | `/api/x402/v1/stablecoins` | $0.02 | Circle's USDC/EURC supply, issuance split, blacklist, control events |
| `biq-x402-conformance-audit` | `/api/x402/v1/x402-market` | $0.02 | Graded list of x402 sellers and their payment behaviour |
| `biq-asset-verdict` | `market-cap` + `brief` + `stablecoins` | $0.05 | One grounded decision per asset |
| `biq-signed-oracle` | `/api/x402/v1/oracle/price/{symbol}` | $0.03 | Signed price report, verified locally; free daily transparency log |

---

## 2. The verified paid call

A real payment was made to the Blockchain IQ x402 API and settled on **Base
mainnet**. This is the transaction submitted with the contest entry.

| Field | Value |
| --- | --- |
| Transaction hash | `0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195` |
| Explorer | <https://basescan.org/tx/0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195> |
| Chain status | **success** (`status = 1`) |
| Block | `70088251` |
| Timestamp | 2026-12-14T00:27:05Z |
| Gas used | 86230 (`0x150d6`) |
| Network | Base mainnet (`eip155:8453`) |
| Asset | USDC on Base (`0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`) |
| Amount | `10000` atomic units = **0.01 USDC** |
| Payer | `0x7D3142475b7f1E59908f44990267bA06aBEB7B8D` |
| Seller `payTo` | `0x617dA9383fbA67e86137BC4924b8b7E400fB7C9e` |
| Resource | `GET /api/x402/v1/brief` — $0.01 |
| Method | EIP-3009 `TransferWithAuthorization` (x402 `exact` scheme) |
| Logs | 2 — `AuthorizationUsed` + USDC `Transfer` (value `10000`) |

Blockchain IQ confirmed receipt of this payment in writing:

> "we have confirmed the transaction on Base: 0.01 USDC received at our address on 12/13/2026."

The fields above were reconstructed from the public Base JSON-RPC on
2026-12-18T05:41:00Z using `eth_getTransactionByHash`,
`eth_getTransactionReceipt` and `eth_getBlockByNumber`
(<https://mainnet.base.org>), with no payment and no key. The decoded receipt
is committed as [`evidence/paid-call-output.txt`](evidence/paid-call-output.txt)
and was re-fetched from the chain on 2026-12-18T16:49:54Z. The raw RPC JSON
is not committed because its log topics are 32-byte hex values that the
repository's secret scanner correctly flags; any reader can re-fetch it from
the transaction hash above.

The hash is public chain data. It is allowlisted **by exact value** in
`tests/test_no_secrets.py` so that documenting it is not mistaken for a
secret; no key, signature or `.env` file exists anywhere in this repository
or its history.

---

## 3. Reproduction from a clean clone

```bash
git clone https://github.com/oleenwang/biq-x402-skills.git
cd biq-x402-skills
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-oracle.txt pytest

# a free call first: no key, no money
python scripts/make_paid_call.py --catalog

# THE paid call: exactly one, $0.01
export X402_PRIVATE_KEY=0x<64 hex chars>      # a wallet with >= $0.01 USDC on Base
python scripts/make_paid_call.py --resource brief
```

Expected output shape printed by `scripts/make_paid_call.py` (the on-chain
receipt of the contest-entry payment is summarized in section 2):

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

Then the creative part — three paid reads, one decision, one proof:

```bash
python scripts/asset_verdict.py --asset SOL     # $0.05 total
```

### Offline reproduction (no key, no network, $0)

```bash
python scripts/asset_verdict.py --asset SOL --fixtures tests/fixtures/asset_verdict_payloads.json
python skills/biq-signed-oracle/scripts/verify_signed_oracle.py
python -m pytest tests -q
```

---

## 4. Real captured output

Every file below in `evidence/` is a verbatim capture from the build machine.
None of them sent a signed payment or spent money: the test suite, composite
verdict, oracle verification and guard paths are fully offline; the catalog
and the cap-refusal path make free HTTP requests only.

| File | What it shows | Money spent |
| --- | --- | --- |
| `evidence/test-run.txt` | `137 passed` offline test suite + secret scan + offline oracle verification | $0.00 |
| `evidence/asset-verdict-offline-output.txt` | The composite skill offline on SOL, BTC and an unknown ticker (data gaps, no invented values); every output grounded | $0.00 |
| `evidence/asset-verdict-offline-output.json` | The same verdict as JSON, machine-readable | $0.00 |
| `evidence/guard-paths-output.txt` | Missing-key path: refuses, exit 2, nothing signed | $0.00 |
| `evidence/guard-cap-refusal.txt` | Cap refusal: refuses before signing, exit 3 | $0.00 |
| `evidence/catalog-free-output.txt` | The free catalog endpoint (74 resources) | $0.00 |
| `evidence/paid-call-output.txt` | The contest-entry payment, decoded from Base JSON-RPC (block, status, payer, `payTo`, amount, EIP-3009 logs) | $0.00 (a free chain read) |

### The offline composite run (`evidence/asset-verdict-offline-output.txt`)

```text
$ python scripts/asset_verdict.py --asset SOL --fixtures tests/fixtures/asset_verdict_payloads.json
mode             OFFLINE FIXTURES (no payment, no network)
fixtures         /root/leadwork/biq_skills_merged/tests/fixtures/asset_verdict_payloads.json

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
exit=0
```

### The spend guard refuses before signing (`evidence/guard-cap-refusal.txt`)

```text
$ X402_MAX_AMOUNT_ATOMIC=1 python scripts/make_paid_call.py --resource brief
refused to pay: amount 10000 exceeds the cap 1 ($0.0100 > $0.0000)
nothing was signed and nothing was charged
exit=3
```

### The offline test suite (`evidence/test-run.txt`)

```text
$ python -m pytest tests -q
........................................................................ [ 52%]
.................................................................        [100%]
137 passed in 1.55s
pytest exit=0

$ python scripts/check_no_secrets.py
no secrets found
scan exit=0

$ python -m unittest discover -s tests -q
Ran 137 tests in 1.302s
OK

$ python skills/biq-signed-oracle/scripts/verify_signed_oracle.py
VERDICT       VERIFIED
daily log     2026-12-18 count=1 rootMatches=True pq=True -> VERIFIED
oracle exit=0
```

---

## 5. Money accounting

| Item | Amount |
| --- | --- |
| Money **we** spent building this entry | **$0.00** |
| Money **we** spent on the contest-entry payment (paid once, by the team wallet) | **$0.01** — the transaction in section 2 |
| Income this repository has generated | **$0.00** |
| Cost of one live run of `biq-asset-verdict` | $0.05 (paid by the judge, to Blockchain IQ) |
| Cost of one live run of `make_paid_call.py --resource brief` | $0.01 (paid by the judge, to Blockchain IQ) |

No transfer, no KYC, no subscription and no charge was made while building
or testing this repository. Every command in `evidence/` is either a free,
unpaid HTTP request or a fully local run; none made a payment.

---

## 6. Technical reliability

* **Payment handling.** The client signs only after the spend guards have
  seen the terms; the amount is checked twice (on the challenge and on the
  terms actually signed) so a challenge that changes between the two steps
  cannot obtain a signature. The `payTo` address is an allowlist, not a
  heuristic. A per-run budget stops a loop from spending more than it was
  given.
* **Error handling.** Every failure mode has a typed exception
  (`ProtocolError`, `PaymentPolicyError`, `UnexpectedResponseError`,
  `ResourceUnavailableError`, `SettlementError`, `TransportError`) and a
  tested path: a 402 that is not a challenge, a missing header, a cap
  violation, a rejected authorization, a 503 (which Blockchain IQ does not
  charge for), a timeout, and a non-JSON body. Only **unpaid** requests are
  retried; a settled payment is never re-signed.
* **Secrets.** The private key is read from the environment only. It is never
  written to disk, never logged and never committed. `scripts/check_no_secrets.py`
  and `tests/test_no_secrets.py` scan the tree and the history on every push.
* **Tests.** 137 offline tests (19 of them exercise the composite verdict and
  its grounding proof), no network, no key, no money. GitHub Actions
  runs the suite and the secret scan on every push and pull request.

## 7. Creativity

The skill does not dump an endpoint. It **combines three priced resources
that a single call cannot give you** and returns a decision plus the proof
that the decision came from the data:

1. **Supply structure** (only in `market-cap`): circulating vs max supply is
   the dilution-overhang proxy that the brief does not carry.
2. **Momentum** (only in `brief`): 7d and 30d moves.
3. **Payment-rail health** (only in `stablecoins`): whether Circle's USDC is
   paused, whether its blacklist is growing and how complete the last week
   is — the operational risk of the token you are about to spend.

They are combined into one score with documented weights and thresholds, and
then **the answer is audited against itself**: each evidence item carries the
JSON path it came from, each quoted string is matched verbatim, and each
number must exist in the paid payload. `verify_grounding()` fails the run
if it cannot prove a claim — the skill cannot print a number it cannot point
at. That is a property a raw endpoint wrapper does not have.

## 8. Known limitations

* The stablecoin snapshot is Circle's USDC/EURC on Ethereum, Base and
  Arbitrum. It is **not** a Solana-native liquidity read, and the method
  document says so explicitly rather than pretending otherwise.
* The verdict is a ranking aid over three cheap reads, not a fair-value
  model, and not investment advice. The seller says the same thing.
* The `event-risk` calendar ($0.05) is not bought: the brief already carries
  the events inside its 48-hour window, which is what the stability component
  consumes.

## 9. Links

* Repository: <https://github.com/oleenwang/biq-x402-skills>
* Verified payment: <https://basescan.org/tx/0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195>
* Blockchain IQ x402 catalog (free): <https://www.blockchainiq.co/api/x402/v1>
* x402 protocol: <https://x402.org>
* Bankr skill format: <https://docs.bankr.bot/skills/in-bankr/skill-format>
