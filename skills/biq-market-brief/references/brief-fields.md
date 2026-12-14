# Field reference: `/api/x402/v1/brief`

Snapshot of the response shape as served by Blockchain IQ. Free to read here
because the *shape* is public; the *data* is what costs $0.01.

## Top level

| Field | Type | Meaning |
| --- | --- | --- |
| `source` | string | Always `"Blockchain IQ"`. |
| `disclaimer` | string | Must be passed on if you republish the numbers. |
| `terms` | string | URL of Blockchain IQ's terms. |
| `flagCount` | number | How many risk flags follow in `data.flags`. |
| `eventCount` | number | How many scheduled events follow in `data.events`. |
| `data` | object | The payload described below. |

## `data`

| Field | Type | Meaning |
| --- | --- | --- |
| `asOf` | ISO-8601 string | The moment the brief was computed. Always cite this. |
| `coins` | array | One entry per covered coin. |
| `events` | array | Scheduled macro and crypto events in the next 48 hours. |
| `flags` | array of string | Short, human-readable risk flags derived from the events. |

## `data.coins[]`

| Field | Type | Meaning |
| --- | --- | --- |
| `coinId` | string | Canonical id, e.g. `bitcoin`. |
| `symbol` | string | Ticker, lowercase. |
| `price` | number | Blockchain IQ's own price. |
| `change24h` | number | Percent change over 24 hours. |
| `change7d` | number | Percent change over 7 days. |
| `change30d` | number | Percent change over 30 days. |
| `marketCapRank` | number | Rank by circulating market cap. |
| `priceSource` | string | `biq` means the price is Blockchain IQ's own read. |

Covered coins in the standard brief: BTC, ETH, SOL and XRP.

## `data.events[]`

| Field | Type | Meaning |
| --- | --- | --- |
| `date` | `YYYY-MM-DD` | Event date. |
| `time` | `HH:MM` | Event time in Eastern Time. |
| `title` | string | Event name, e.g. `Producer Price Index (PPI)`. |
| `category` | string | `Macro`, `Crypto`, `Regulatory`, ... |
| `importance` | number | 1 (low) to 3 (high). |

## `data.flags[]`

One string per flag, already written in prose, e.g.

```
1 high-importance event in the next 48h: Producer Price Index (PPI) (2026-10-10 08:30 ET)
```

Flags are derived from the events. Do not present a flag as an independent
finding — it is a restatement.

## Payment

| Field | Value |
| --- | --- |
| Amount | 10000 atomic USDC ($0.01) |
| Network | Base mainnet (`eip155:8453`) |
| Asset | `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` (USDC) |
| Scheme | `exact` |
| Settlement | Facilitator settles on-chain; the receipt carries the transaction hash |
