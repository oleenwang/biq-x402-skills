# Field reference: `/api/x402/v1/stablecoins`

## Response

Top level:

| Field | Meaning |
| --- | --- |
| `count` | Number of token-chain entries |
| `classes` | The minter classes used in `netIssuance7d` |

Then one object per token-chain pair.

## Entry fields

| Field | Type | Meaning |
| --- | --- | --- |
| `chain` | string | `ethereum`, `base`, `arbitrum` |
| `token` | string | `USDC`, `EURC` |
| `contract` | string | The token contract address on that chain |
| `asOfDay` | `YYYY-MM-DD` | Day the read is good for |
| `asOfBlock` | number | Block the read was taken at |
| `asOfTime` | ISO-8601 | Wall-clock time of the read |
| `totalSupply` | number | Token units. USDC in dollars, EURC in euros |
| `supplyChange` | object | `d1`, `d7`, `d30` — signed change |
| `netIssuance7d` | object | `cctpV1`, `cctpV2`, `gateway`, `unlabelled` |
| `completeDays7d` | number | Complete days available in the 7-day window |
| `mints7d` | number | Mint events in the last 7 days |
| `burns7d` | number | Burn events in the last 7 days |
| `paused` | boolean | Whether the contract is paused |
| `implementation` | string | Current implementation behind the proxy |
| `lastUpgradeAt` | ISO-8601 | Last upgrade timestamp |
| `roles` | object | Role name to holder address |
| `blacklist` | object | `current`, `complete`, `adds30d`, `removes30d` |
| `lastControlEvent` | object | Most recent control event |
| `historyFrom` | `YYYY-MM-DD` | Start of the daily history |
| `openGaps` | array | Days that could not be read, with a reason |
| `refreshedAt` | ISO-8601 | When this entry was refreshed |

## Interpreting the numbers

* `supplyChange.d7` is a **difference between two daily totals**. A positive
  number means supply grew.
* `netIssuance7d` is a **sum of mint and burn events over the window**, split
  by the minting pathway. These two are computed differently and can
  disagree when days are missing — check `completeDays7d` before quoting
  either as "the" 7-day figure.
* `unlabelled` means the mint could not be attributed to a known minter
  class. Report it as its own number.
* `blacklist.complete: false` means the blacklist size is a partial count.
  Never present it as the total.

## Payment

| Field | Value |
| --- | --- |
| Amount | 20000 atomic USDC ($0.02) |
| Network | Base mainnet (`eip155:8453`) |
| Asset | `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` (USDC) |
| Scheme | `exact` |
| 503 behaviour | Data older than 36 hours or missing; **not charged** |
