"""Offline tests for the Signed Oracle verifier.

Fixtures in ``tests/fixtures/oracle/`` are a real captured response from
``GET /api/x402/v1/oracle/price/cbBTC`` (paid, $0.03, 2026-12-18) plus the free
``/oracle/keys`` and ``/oracle/log/2026-12-18`` bodies. Everything here is
local cryptography: no network, no key, no USDC spent.

The two post-quantum checks use optional pure-Python packages
(``pip install -r requirements-oracle.txt``). When they are absent the tests
assert that the PQ step is reported as unavailable and that the ECDSA +
binding + price + freshness checks still hold; when present they assert both
signatures verify.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import unittest

from biq_x402.oracle import (
    ORACLE_SYMBOLS,
    daily_log_root,
    parse_oracle_keys,
    recover_ecdsa_signer,
    verify_daily_log,
    verify_oracle_report,
)

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "oracle")


def load(name: str) -> dict:
    with open(os.path.join(FIX, name), "r", encoding="utf-8") as handle:
        return json.load(handle)


KEYS = parse_oracle_keys(load("keys.json"))
REPORT = load("price-cbbtc.json")
LOG = load("log-2026-12-18.json")
# A fixed "now" INSIDE the captured report's validity window, for reproducibility.
NOW = 1797570000

HAS_ML_DSA = importlib.util.find_spec("dilithium_py") is not None
HAS_SLH_DSA = importlib.util.find_spec("slhdsa") is not None
PQ_AVAILABLE = HAS_ML_DSA and HAS_SLH_DSA


class TestKeys(unittest.TestCase):
    def test_published_hybrid_key_set(self) -> None:
        self.assertEqual(KEYS["scheme"], "biq-oracle-hybrid-v1")
        self.assertEqual(KEYS["network"], "base")
        self.assertEqual(KEYS["chainId"], 8453)
        self.assertEqual(KEYS["verifier"].lower(), "0x1ab62916a7978d7d700930bc9176533ce16bd330")
        self.assertEqual(KEYS["ecdsa"]["signer"], "0x92AACe6225d11efCa7eCc47e247C588C8B4Ef681")
        self.assertEqual(KEYS["postQuantum"]["reportContext"], "BIQ Oracle report v1")
        self.assertEqual(KEYS["postQuantum"]["logContext"], "BIQ Oracle daily log v1")
        algs = sorted(k["alg"] for k in KEYS["postQuantum"]["keys"])
        self.assertEqual(algs, ["ML-DSA-65", "SLH-DSA-SHA2-128f"])
        import base64

        lens = {k["alg"]: len(base64.b64decode(k["publicKey"])) for k in KEYS["postQuantum"]["keys"]}
        self.assertEqual(lens, {"ML-DSA-65": 1952, "SLH-DSA-SHA2-128f": 32})

    def test_symbols_are_the_four_tokenized_equities(self) -> None:
        self.assertEqual(ORACLE_SYMBOLS, ("WETH", "cbXRP", "cbBTC", "cbETH"))


class TestReport(unittest.TestCase):
    def test_ecdsa_signer_recovery(self) -> None:
        data = REPORT["data"]
        self.assertEqual(recover_ecdsa_signer(data["digest"], data["signature"]), KEYS["ecdsa"]["signer"])

    def test_real_capture_verdict(self) -> None:
        v = verify_oracle_report(REPORT, KEYS, now=NOW)
        c = v["checks"]
        self.assertTrue(c["digestBinding"])
        self.assertTrue(c["contextMatches"])
        self.assertTrue(c["ecdsaSignerMatches"])
        self.assertEqual(c["ecdsaSignerRecovered"], KEYS["ecdsa"]["signer"])
        self.assertTrue(c["valueMatchesPrice"])
        self.assertTrue(c["networkPinned"])
        self.assertEqual(c["freshness"], "fresh")
        self.assertEqual(v["symbol"], "cbBTC")
        self.assertEqual(v["feed"], "BIQ_PRICE_BASE:cbBTC/USD")
        self.assertEqual(v["priceUsd"], 45173.29105)
        self.assertEqual(v["grade"], "A")
        self.assertEqual(v["decision"], "sign")
        if PQ_AVAILABLE:
            self.assertTrue(c["postQuantumAllVerified"], v["failures"])
            self.assertEqual(len(c["postQuantum"]), 2)
            self.assertTrue(all(r["verified"] and r["knownKey"] for r in c["postQuantum"]))
            self.assertTrue(v["verified"], v["failures"])
        else:
            # graceful: PQ step reports unavailable and the verdict is not a silent pass
            self.assertFalse(c["postQuantumAllVerified"])
            self.assertFalse(v["verified"])
            self.assertTrue(any("unavailable" in f for f in v["failures"]))

    def test_tampered_digest_breaks_binding_and_signatures(self) -> None:
        bad = copy.deepcopy(REPORT)
        d = bad["data"]["digest"]
        flipped = d[:2] + ("%x" % (int(d[2], 16) ^ 1)) + d[3:]
        bad["data"]["digest"] = flipped
        bad["data"]["pq"]["digest"] = flipped
        v = verify_oracle_report(bad, KEYS, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["ecdsaSignerMatches"])
        self.assertFalse(v["checks"]["postQuantumAllVerified"])

    def test_tampered_price_is_rejected(self) -> None:
        bad = copy.deepcopy(REPORT)
        bad["data"]["priceUsd"] = "99999"
        v = verify_oracle_report(bad, KEYS, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["valueMatchesPrice"])

    def test_tampered_value_is_rejected(self) -> None:
        bad = copy.deepcopy(REPORT)
        bad["data"]["report"]["value"] = "9999999999999"
        v = verify_oracle_report(bad, KEYS, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["valueMatchesPrice"])

    def test_expired_report_is_rejected(self) -> None:
        v = verify_oracle_report(REPORT, KEYS, now=1797684604)
        self.assertFalse(v["verified"])
        self.assertEqual(v["checks"]["freshness"], "expired")

    def test_future_report_is_rejected(self) -> None:
        v = verify_oracle_report(REPORT, KEYS, now=1797554999)
        self.assertFalse(v["verified"])
        self.assertEqual(v["checks"]["freshness"], "not-yet-valid")

    def test_max_age_tightens_freshness(self) -> None:
        v = verify_oracle_report(REPORT, KEYS, now=NOW, max_age_seconds=60)
        self.assertFalse(v["verified"])
        self.assertEqual(v["checks"]["freshness"], "expired")

    def test_wrong_ecdsa_signer_in_keys_is_rejected(self) -> None:
        other = copy.deepcopy(KEYS)
        other["ecdsa"]["signer"] = "0x000000000000000000000000000000000000dEaD"
        v = verify_oracle_report(REPORT, other, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["ecdsaSignerMatches"])

    def test_wrong_context_is_rejected(self) -> None:
        other = copy.deepcopy(KEYS)
        other["postQuantum"]["reportContext"] = "BIQ Oracle report v2"
        v = verify_oracle_report(REPORT, other, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["contextMatches"])
        self.assertFalse(v["checks"]["postQuantumAllVerified"])

    def test_unknown_key_id_is_not_trusted(self) -> None:
        bad = copy.deepcopy(REPORT)
        bad["data"]["pq"]["signatures"][0]["keyId"] = "deadbeefdeadbeefdeadbeefdeadbeef"
        v = verify_oracle_report(bad, KEYS, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["postQuantum"][0]["knownKey"])
        self.assertFalse(v["checks"]["postQuantum"][0]["verified"])

    def test_wrong_chain_is_rejected(self) -> None:
        bad = copy.deepcopy(REPORT)
        bad["data"]["chainId"] = 1
        v = verify_oracle_report(bad, KEYS, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["networkPinned"])

    @unittest.skipUnless(PQ_AVAILABLE, "optional post-quantum packages not installed")
    def test_flipped_slh_signature_byte_is_rejected(self) -> None:
        import base64

        bad = copy.deepcopy(REPORT)
        sig = next(s for s in bad["data"]["pq"]["signatures"] if s["alg"] == "SLH-DSA-SHA2-128f")
        raw = bytearray(base64.b64decode(sig["signature"]))
        raw[0] ^= 0xFF
        sig["signature"] = base64.b64encode(bytes(raw)).decode("ascii")
        v = verify_oracle_report(bad, KEYS, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["postQuantumAllVerified"])

    @unittest.skipUnless(PQ_AVAILABLE, "optional post-quantum packages not installed")
    def test_dropping_one_pq_algorithm_is_rejected(self) -> None:
        bad = copy.deepcopy(REPORT)
        bad["data"]["pq"]["signatures"] = [s for s in bad["data"]["pq"]["signatures"] if s["alg"] == "ML-DSA-65"]
        v = verify_oracle_report(bad, KEYS, now=NOW)
        self.assertFalse(v["verified"])
        self.assertFalse(v["checks"]["postQuantumAllVerified"])


class TestDailyLog(unittest.TestCase):
    def test_root_recomputation_matches_published_root(self) -> None:
        root = daily_log_root([r["digest"] for r in LOG["data"]["reports"]])
        self.assertEqual(root, LOG["data"]["root"])

    def test_root_is_sorted_and_concatenated(self) -> None:
        import hashlib

        a = "0x" + "11" * 32
        b = "0x" + "22" * 32
        expected = "0x" + hashlib.sha256(bytes.fromhex("11" * 32) + bytes.fromhex("22" * 32)).hexdigest()
        self.assertEqual(daily_log_root([a, b]), expected)
        self.assertEqual(daily_log_root([b, a]), expected)
        self.assertNotEqual(daily_log_root([a, b]), daily_log_root([a]))

    def test_real_log_verdict(self) -> None:
        v = verify_daily_log(LOG, KEYS)
        self.assertTrue(v["rootMatches"])
        self.assertTrue(v["digestBinding"])
        self.assertTrue(v["contextMatches"])
        self.assertEqual(v["day"], "2026-12-18")
        self.assertEqual(v["rootComputed"], "0x831f06b1621401adaf04c0d453cc4a3dd7b26b3801437bd40fa821af684e5585")
        if PQ_AVAILABLE:
            self.assertTrue(v["verified"], v["failures"])
            self.assertTrue(v["postQuantumAllVerified"])
        else:
            self.assertFalse(v["verified"])
            self.assertFalse(v["postQuantumAllVerified"])

    def test_tampered_digest_breaks_root(self) -> None:
        bad = copy.deepcopy(LOG)
        d = bad["data"]["reports"][0]["digest"]
        bad["data"]["reports"][0]["digest"] = d[:-1] + ("1" if d.endswith("0") else "0")
        v = verify_daily_log(bad, KEYS)
        self.assertFalse(v["verified"])
        self.assertFalse(v["rootMatches"])

    @unittest.skipUnless(PQ_AVAILABLE, "optional post-quantum packages not installed")
    def test_tampered_root_signature_is_rejected(self) -> None:
        import base64

        bad = copy.deepcopy(LOG)
        sig = bad["data"]["rootSignatures"]["signatures"][0]
        raw = bytearray(base64.b64decode(sig["signature"]))
        raw[5] ^= 0xFF
        sig["signature"] = base64.b64encode(bytes(raw)).decode("ascii")
        v = verify_daily_log(bad, KEYS)
        self.assertFalse(v["verified"])
        self.assertFalse(v["postQuantumAllVerified"])

    def test_log_context_differs_from_report_context(self) -> None:
        self.assertNotEqual(KEYS["postQuantum"]["logContext"], KEYS["postQuantum"]["reportContext"])
        bad = copy.deepcopy(LOG)
        bad["data"]["rootSignatures"]["context"] = "BIQ Oracle report v1"
        v = verify_daily_log(bad, KEYS)
        self.assertFalse(v["verified"])
        self.assertFalse(v["contextMatches"])


if __name__ == "__main__":
    unittest.main()
