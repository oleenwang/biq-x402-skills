"""Tests for challenge decoding and validation."""

from __future__ import annotations

import base64
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import CHALLENGE, encode  # noqa: E402

from biq_x402.challenge import (  # noqa: E402
    Challenge,
    decode_b64_json,
    parse_challenge,
    challenge_from_headers,
)
from biq_x402.errors import ProtocolError  # noqa: E402


class TestDecode(unittest.TestCase):
    """Base64 framing differences between servers must not matter."""

    def test_decodes_padded_base64(self) -> None:
        self.assertEqual(decode_b64_json(encode(CHALLENGE))["x402Version"], 2)

    def test_decodes_unpadded_base64(self) -> None:
        raw = base64.b64encode(json.dumps(CHALLENGE).encode()).decode().rstrip("=")
        self.assertEqual(decode_b64_json(raw)["x402Version"], 2)

    def test_decodes_urlsafe_base64(self) -> None:
        payload = {"x402Version": 2, "value": "??>>~~"}
        raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        self.assertEqual(decode_b64_json(raw)["value"], payload["value"])

    def test_rejects_an_empty_value(self) -> None:
        with self.assertRaises(ProtocolError):
            decode_b64_json("")

    def test_rejects_a_non_json_payload(self) -> None:
        with self.assertRaises(ProtocolError):
            decode_b64_json(base64.b64encode(b"not json").decode())

    def test_rejects_a_json_array(self) -> None:
        with self.assertRaises(ProtocolError):
            decode_b64_json(base64.b64encode(b"[1,2,3]").decode())


class TestParse(unittest.TestCase):
    """A challenge that cannot be used must fail loudly."""

    def test_parses_the_recorded_challenge(self) -> None:
        challenge = parse_challenge(CHALLENGE)
        self.assertEqual(len(challenge.terms), 1)
        self.assertEqual(challenge.terms[0].amount, 10000)
        self.assertEqual(challenge.terms[0].network, "eip155:8453")
        self.assertEqual(challenge.resource["mimeType"], "application/json")

    def test_the_amount_is_exposed_in_dollars(self) -> None:
        challenge = parse_challenge(CHALLENGE)
        self.assertAlmostEqual(challenge.terms[0].amount_usd, 0.01)

    def test_rejects_a_challenge_without_accepts(self) -> None:
        with self.assertRaises(ProtocolError):
            parse_challenge({"x402Version": 2})

    def test_rejects_a_non_numeric_amount(self) -> None:
        bad = json.loads(json.dumps(CHALLENGE))
        bad["accepts"][0]["amount"] = "free"
        with self.assertRaises(ProtocolError):
            parse_challenge(bad)

    def test_rejects_a_negative_amount(self) -> None:
        bad = json.loads(json.dumps(CHALLENGE))
        bad["accepts"][0]["amount"] = "-1"
        with self.assertRaises(ProtocolError):
            parse_challenge(bad)

    def test_rejects_an_entry_missing_pay_to(self) -> None:
        bad = json.loads(json.dumps(CHALLENGE))
        del bad["accepts"][0]["payTo"]
        with self.assertRaises(ProtocolError):
            parse_challenge(bad)


class TestSelect(unittest.TestCase):
    """Selecting the right set of terms."""

    def setUp(self) -> None:
        self.challenge = parse_challenge(CHALLENGE)

    def test_selects_the_base_usdc_terms(self) -> None:
        chosen = self.challenge.select(
            network="eip155:8453",
            asset="0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        )
        self.assertEqual(chosen.amount, 10000)

    def test_fails_when_the_network_is_not_offered(self) -> None:
        with self.assertRaises(ProtocolError):
            self.challenge.select(network="eip155:1", asset="0x" + "11" * 20)

    def test_fails_when_the_asset_is_not_offered(self) -> None:
        with self.assertRaises(ProtocolError):
            self.challenge.select(network="eip155:8453", asset="0x" + "11" * 20)


class TestFromHeaders(unittest.TestCase):
    """Reading the challenge off the response headers."""

    def test_reads_the_header(self) -> None:
        challenge = challenge_from_headers({"PAYMENT-REQUIRED": encode(CHALLENGE)})
        self.assertEqual(challenge.terms[0].amount, 10000)

    def test_fails_without_the_header(self) -> None:
        with self.assertRaises(ProtocolError):
            challenge_from_headers({})

    def test_fails_with_an_undecodable_header(self) -> None:
        with self.assertRaises(ProtocolError):
            challenge_from_headers({"PAYMENT-REQUIRED": "!!!!"})


if __name__ == "__main__":
    unittest.main()
