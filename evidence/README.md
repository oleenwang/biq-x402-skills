# Captured evidence

These files are verbatim captures from the machine that built and tested the
merged tree (client + Signed Oracle + `biq-asset-verdict`). None of them sent
a signed payment, used a private key, or spent money.

| File | Command / what it proves |
| --- | --- |
| `test-run.txt` | `python -m pytest tests -q` (137 passed, offline), `scripts/check_no_secrets.py`, `unittest discover`, and the offline Signed Oracle verification |
| `asset-verdict-offline-output.txt` | `scripts/asset_verdict.py --asset SOL/BTC/NOPE --fixtures tests/fixtures/asset_verdict_payloads.json` — no network, no key, $0 |
| `asset-verdict-offline-output.json` | the same composite verdict as machine-readable JSON |
| `guard-paths-output.txt` | missing-key paths for `asset_verdict.py` and `make_paid_call.py` refuse with exit 2 before signing |
| `guard-cap-refusal.txt` | `X402_MAX_AMOUNT_ATOMIC=1` refuses the free 402 challenge before signing (throwaway key, nothing signed, $0) |
| `catalog-free-output.txt` | `make_paid_call.py --catalog` — the free catalog endpoint (74 resources, $0) |

The contest-entry payment receipt is decoded in
[`paid-call-output.txt`](paid-call-output.txt) and summarized in
[`../EVIDENCE.md`](../EVIDENCE.md) section 2. Its raw RPC JSON is not committed
because the receipt's log topics are 32-byte hex strings that
`scripts/check_no_secrets.py` and `tests/test_no_secrets.py` correctly refuse
to allowlist; the transaction hash already lets anyone re-fetch it from Base.
