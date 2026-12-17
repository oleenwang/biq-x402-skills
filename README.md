# biq-x402-skills

Agent skills that pay for Blockchain IQ market data over the **x402** payment
protocol, plus a small, dependency-light Python client that makes those
payments safely and reproducibly.

Everything in this repository runs from a clean clone. The only things you
need are a Python 3.9+ interpreter, an EVM wallet with a little USDC on
**Base mainnet**, and that wallet's private key in an environment variable.

```
$ pip install -r requirements.txt
$ export X402_PRIVATE_KEY=0x...            # never commit this, never paste it into a repo
$ python scripts/make_paid_call.py --resource brief
```

The script above performs **one real paid call** to
`https://www.blockchainiq.co/api/x402/v1/brief` ($0.01) and prints the
settlement receipt, including the Base transaction hash.

---

## What is in this repository

| Path | What it is |
| --- | --- |
| `skills/` | Three [Bankr-format](https://docs.bankr.bot/skills/in-bankr/skill-format) skills, each with a `SKILL.md` |
| `src/biq_x402/` | The reusable client: 402 challenge handling, payment signing, spend guards, error handling |
| `scripts/` | Runnable entry points, including the one-line paid call above |
| `tests/` | Offline unit tests. No network access, no money, no private key required |
| `docs/` | Protocol notes: how the handshake works, what the guards do, how to audit an endpoint |

### The three skills

1. **`biq-market-brief`** — opens an agent loop with a $0.01 market brief
   (BTC/ETH/SOL/XRP, 24h/7d/30d moves, events in the next 48h, risk flags)
   and turns it into a short, citable situation note.
2. **`biq-stablecoin-snapshot`** — a $0.02 read of Circle's USDC/EURC
   contracts: supply and supply change, mint/burn counts, net issuance split
   by minter class, blacklist size and control events.
3. **`biq-x402-conformance-audit`** — a $0.02 read of the Blockchain IQ x402
   Conformance Index, cross-checked against the free public index, producing
   a graded list of x402 sellers and their payment behaviour.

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

# the three skills
python scripts/market_brief.py
python scripts/stablecoin_snapshot.py
python scripts/x402_conformance_audit.py
```

`make_paid_call.py` prints the challenge it was given, the amount it
agreed to, and the settlement receipt:

```text
[challenge] 402 from https://www.blockchainiq.co/api/x402/v1/brief
[terms]     network=eip155:8453 asset=0x833589…2913 payTo=0x617d…7C9e amount=10000 ($0.0100)
[guard]     amount within cap $0.0200
[payment]   PAYMENT-SIGNATURE header attached (EIP-3009, exact scheme)
[response]  200
[receipt]   success=true payer=0x7D31…7B8D network=eip155:8453
[tx]        0x<the Base transaction hash of this payment>
[explorer]  https://basescan.org/tx/0x<the same hash>
```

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

## Tests

```bash
pip install pytest                 # test runner only; not required at runtime
python -m pytest tests -q          # or: python -m unittest discover -s tests
python scripts/check_no_secrets.py # standalone secret scan over the tree
```

Expected result (Python 3.12, requirements installed): **95 passed** in about 3 seconds. One of those tests drives the installed `x402` SDK's `ExactEvmScheme` with the same terms and asserts it produces the same payload shape as the built-in signer; it is skipped only if the SDK's EVM extra is missing (`pip install 'x402[evm]'`).

The test suite is offline: it mocks the HTTP layer with recorded 402 challenges and never touches the network, never needs a private key and never spends money. It covers challenge decoding, every spend-guard rejection, payload construction, base64 framing, error mapping, SDK wire compatibility and a secret-scanning check over the repository itself. GitHub Actions (`.github/workflows/ci.yml`) runs the secret scan and the offline suite on every push and pull request.

---

## Slot

This entry is for the **Bankr skills package** slot of the Blockchain IQ
Happy Holidays build contest: a package of three skills in
`skills/`, each a `SKILL.md` with frontmatter and a runnable script, all
built on a payment client that makes a real paid call to the Blockchain IQ
x402 API.

## Links

* Blockchain IQ x402 catalog: <https://www.blockchainiq.co/api/x402/v1>
* Contest page: <https://www.blockchainiq.co/happy-holidays>
* x402 protocol: <https://x402.org>
* Bankr skill format: <https://docs.bankr.bot/skills/in-bankr/skill-format>

## License

MIT — see [LICENSE](LICENSE).
