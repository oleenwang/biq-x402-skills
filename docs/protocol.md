# The x402 handshake, as this client implements it

This is the reference for what the code in `src/biq_x402` actually puts on
the wire. It is written down here so that a reviewer can check the client
against the protocol without running it.

## 1. The unpaid request

```http
GET /api/x402/v1/brief HTTP/1.1
Host: www.blockchainiq.co
Accept: application/json
```

No key, no cookie, no token.

## 2. The challenge

```http
HTTP/1.1 402 Payment Required
PAYMENT-REQUIRED: eyJ4NDAyVmVyc2lvbiI6...
```

The header is base64-encoded JSON:

```jsonc
{
  "x402Version": 2,
  "accepts": [
    {
      "scheme": "exact",
      "network": "eip155:8453",
      "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
      "amount": "10000",
      "payTo": "0x617dA9383fbA67e86137BC4924b8b7E400fB7C9e",
      "maxTimeoutSeconds": 300,
      "extra": { "name": "USD Coin", "version": "2" }
    }
  ],
  "resource": {
    "url": "https://www.blockchainiq.co/api/x402/v1/brief",
    "description": "Market brief in one parameter-free call ...",
    "mimeType": "application/json",
    "serviceName": "Crypto Market Brief for Agents",
    "tags": ["crypto", "market-brief"]
  }
}
```

Note the field names: `payTo` and `maxTimeoutSeconds` are camelCase, and
`amount` is a **string** holding an integer number of atomic units.

## 3. The authorization

The client signs an EIP-712 `TransferWithAuthorization` — USDC's own
transfer-with-authorization scheme, not a plain ERC-20 `transfer`.

**Domain**

```json
{
  "name": "USD Coin",
  "version": "2",
  "chainId": 8453,
  "verifyingContract": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
}
```

**Types**

```json
{
  "TransferWithAuthorization": [
    { "name": "from",         "type": "address" },
    { "name": "to",           "type": "address" },
    { "name": "value",        "type": "uint256" },
    { "name": "validAfter",   "type": "uint256" },
    { "name": "validBefore",  "type": "uint256" },
    { "name": "nonce",        "type": "bytes32" }
  ]
}
```

**Message**

```json
{
  "from": "<payer>",
  "to": "<payTo>",
  "value": 10000,
  "validAfter": 0,
  "validBefore": "<now + maxTimeoutSeconds>",
  "nonce": "<32 random bytes>"
}
```

`value` is an integer in the typed data; in the payload it is a decimal
string. `validAfter` is `0` (immediately valid), `validBefore` is a Unix
timestamp. `nonce` is 32 random bytes, hex-encoded with a `0x` prefix.

## 4. The payload

The client sends this JSON, base64-encoded, in the `PAYMENT-SIGNATURE`
header:

```jsonc
{
  "x402Version": 2,
  "payload": {
    "authorization": {
      "from": "0x…", "to": "0x…", "value": "10000",
      "validAfter": "0", "validBefore": "1797208468", "nonce": "0x…"
    },
    "signature": "0x…"
  },
  "accepted": {
    "scheme": "exact",
    "network": "eip155:8453",
    "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
    "amount": "10000",
    "payTo": "0x617dA9383fbA67e86137BC4924b8b7E400fB7C9e",
    "maxTimeoutSeconds": 300,
    "extra": { "name": "USD Coin", "version": "2" }
  },
  "resource": { "url": "…", "description": "…", "mimeType": "application/json" }
}
```

`accepted` echoes the terms the client agreed to. The facilitator checks
the signature against `accepted` — so if `accepted` does not match what the
server asked for, the payment is refused. That is why this client copies
the server's terms verbatim rather than rebuilding them.

Facilitators also accept the same object nested as `paymentPayload`, and
the `PAYMENT-SIGNATURE` header may carry either the bare payload object or
that wrapper. This client sends the bare object, which is what the
official SDK sends.

## 5. Settlement

```http
HTTP/1.1 200 OK
PAYMENT-RESPONSE: eyJzdWNjZXNzIjp0cnVlLCJwYXllciI6...
Content-Type: application/json
```

The `PAYMENT-RESPONSE` header decodes to:

```json
{
  "success": true,
  "payer": "0x7D31…7B8D",
  "transaction": "0xec5b…8195",
  "network": "eip155:8453"
}
```

The `transaction` value is the Base transaction hash. It can be checked
independently on any Base explorer.

## 6. What the client refuses

Before any signature exists, the client checks:

1. `scheme == "exact"`.
2. `network` is the network you allowed (`eip155:8453` by default).
3. `asset` is the token you allowed on that network.
4. `payTo` is on your allowlist — an exact address match, not a prefix or
   a pattern.
5. `0 < amount <= max_amount_atomic` (default $0.02).
6. The running budget still has room.

If any check fails, the client raises `PaymentPolicyError` and stops. No
signature is produced, so no facilitator call is made and no funds move.

The same checks run again against the terms that were actually signed, so
a server that changes the amount between the challenge and the retry cannot
get a signature for the new amount.

## 7. Error codes the client maps

| HTTP / condition | Exception |
| --- | --- |
| 402 without `PAYMENT-REQUIRED` | `ProtocolError` |
| 402 with an undecodable header | `ProtocolError` |
| terms outside the policy | `PaymentPolicyError` |
| 503 | `ResourceUnavailableError` |
| 402 again after paying | `SettlementError` |
| any other status | `UnexpectedResponseError` |
| a body that is not JSON | `UnexpectedResponseError` |
| a network failure | `TransportError` (after retries) |

## References

* x402 protocol: <https://x402.org>
* Blockchain IQ x402 catalog (free): <https://www.blockchainiq.co/api/x402/v1>
* Facilitator skill reference:
  <https://facilitator.ultravioletadao.xyz/skill.md>
