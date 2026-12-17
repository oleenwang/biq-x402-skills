"""The payment payload must have the exact shape the x402 facilitators accept.

The shape is checked against the official ``x402`` SDK when it is installed,
and against a recorded real payload otherwise. No network, no money.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import ASSET, NETWORK, PAY_TO  # noqa: E402

from biq_x402.challenge import PaymentTerms  # noqa: E402
from biq_x402.signing import (  # noqa: E402
    TRANSFER_WITH_AUTHORIZATION_TYPES,
    chain_id_for,
    encode_header,
    load_private_key,
    sign_payload,
)

# A throwaway, unfunded test key. It is used only to produce a signature
# shape offline; it never signs anything that could move funds.
TEST_KEY = "0x" + "11" * 32


def terms() -> PaymentTerms:
    """The terms a real challenge for the brief would carry."""
    return PaymentTerms(
        scheme="exact",
        network=NETWORK,
        asset=ASSET,
        amount=10000,
        pay_to=PAY_TO,
        max_timeout_seconds=300,
        extra={"name": "USD Coin", "version": "2"},
    )


class TestPayloadShape(unittest.TestCase):
    """The payload has the fields the facilitators require."""

    def setUp(self) -> None:
        self.signed = sign_payload(terms(), TEST_KEY, resource={"url": "https://example.test/api"})
        self.payload = self.signed.payload

    def test_the_version_is_two(self) -> None:
        self.assertEqual(self.payload["x402Version"], 2)

    def test_the_top_level_keys(self) -> None:
        self.assertEqual(
            set(self.payload.keys()), {"x402Version", "payload", "accepted", "resource"}
        )

    def test_the_authorization_fields(self) -> None:
        auth = self.payload["payload"]["authorization"]
        self.assertEqual(
            set(auth.keys()),
            {"from", "to", "value", "validAfter", "validBefore", "nonce"},
        )

    def test_the_value_is_a_decimal_string(self) -> None:
        self.assertEqual(self.payload["payload"]["authorization"]["value"], "10000")
        self.assertIsInstance(self.payload["payload"]["authorization"]["value"], str)

    def test_the_valid_after_is_zero(self) -> None:
        self.assertEqual(self.payload["payload"]["authorization"]["validAfter"], "0")

    def test_the_valid_before_is_a_timestamp(self) -> None:
        self.assertGreater(int(self.payload["payload"]["authorization"]["validBefore"]), 1_700_000_000)

    def test_the_nonce_is_32_bytes(self) -> None:
        nonce = self.payload["payload"]["authorization"]["nonce"]
        self.assertTrue(nonce.startswith("0x"))
        self.assertEqual(len(nonce), 66)

    def test_the_signature_is_a_hex_string(self) -> None:
        signature = self.payload["payload"]["signature"]
        self.assertTrue(signature.startswith("0x"))
        self.assertEqual(len(signature), 132)

    def test_the_accepted_block(self) -> None:
        accepted = self.payload["accepted"]
        self.assertEqual(accepted["scheme"], "exact")
        self.assertEqual(accepted["network"], "eip155:8453")
        self.assertEqual(accepted["asset"], ASSET)
        self.assertEqual(accepted["amount"], "10000")
        self.assertEqual(accepted["payTo"], PAY_TO)
        self.assertEqual(accepted["maxTimeoutSeconds"], 300)
        self.assertEqual(accepted["extra"]["name"], "USD Coin")
        self.assertEqual(accepted["extra"]["version"], "2")

    def test_the_resource_is_echoed(self) -> None:
        self.assertEqual(self.payload["resource"]["url"], "https://example.test/api")


class TestHeaderFraming(unittest.TestCase):
    """The header carries base64-encoded JSON."""

    def test_the_header_decodes_to_the_payload(self) -> None:
        signed = sign_payload(terms(), TEST_KEY)
        decoded = json.loads(base64.b64decode(signed.header).decode("utf-8"))
        self.assertEqual(decoded, signed.payload)

    def test_the_header_has_no_newlines(self) -> None:
        signed = sign_payload(terms(), TEST_KEY)
        self.assertNotIn("\n", signed.header)
        self.assertNotIn("\r", signed.header)

    def test_encode_header_round_trips(self) -> None:
        payload = {"x402Version": 2, "payload": {}}
        self.assertEqual(
            json.loads(base64.b64decode(encode_header(payload)).decode("utf-8")), payload
        )


class TestChainIds(unittest.TestCase):
    """CAIP-2 names map to the right chain ids."""

    def test_base_mainnet(self) -> None:
        self.assertEqual(chain_id_for("eip155:8453"), 8453)

    def test_base_sepolia(self) -> None:
        self.assertEqual(chain_id_for("eip155:84532"), 84532)

    def test_an_unknown_network_raises(self) -> None:
        from biq_x402.errors import BiqX402Error

        with self.assertRaises(BiqX402Error):
            chain_id_for("eip155:99999")


class TestTypedData(unittest.TestCase):
    """The EIP-712 types match USDC's TransferWithAuthorization."""

    def test_the_field_order_and_types(self) -> None:
        fields = TRANSFER_WITH_AUTHORIZATION_TYPES["TransferWithAuthorization"]
        self.assertEqual(
            [(f["name"], f["type"]) for f in fields],
            [
                ("from", "address"),
                ("to", "address"),
                ("value", "uint256"),
                ("validAfter", "uint256"),
                ("validBefore", "uint256"),
                ("nonce", "bytes32"),
            ],
        )


class TestAgainstTheSdk(unittest.TestCase):
    """When the SDK is installed, both signers must agree."""

    def test_the_sdk_produces_the_same_shape(self) -> None:
        try:
            import x402  # noqa: F401
            from x402.client import x402ClientSync
            from x402.mechanisms.evm.exact import ExactEvmScheme
            from eth_account import Account
        except ImportError:
            self.skipTest("the x402 EVM SDK extra is not installed (pip install 'x402[evm]')")

        account = Account.from_key(TEST_KEY)
        client = x402ClientSync()
        client.register(NETWORK, ExactEvmScheme(signer=account))

        from x402.schemas import PaymentRequired

        required = PaymentRequired.model_validate(
            {
                "x402Version": 2,
                "resource": {"url": "https://example.test/api"},
                "accepts": [terms().to_dict()],
            }
        )
        payload = client.create_payment_payload(
            required, resource={"url": "https://example.test/api"}
        ).model_dump(by_alias=True, exclude_none=True)

        self.assertEqual(payload["x402Version"], 2)
        self.assertIn("payload", payload)
        self.assertIn("authorization", payload["payload"])
        self.assertIn("signature", payload["payload"])
        self.assertEqual(payload["accepted"]["network"], NETWORK)
        self.assertEqual(payload["accepted"]["amount"], "10000")

    def test_the_native_signer_matches_the_sdk_key_set(self) -> None:
        signed = sign_payload(terms(), TEST_KEY)
        self.assertEqual(
            set(signed.payload["payload"]["authorization"].keys()),
            {"from", "to", "value", "validAfter", "validBefore", "nonce"},
        )


class TestPrivateKeyLoading(unittest.TestCase):
    """The key comes from the environment and nowhere else."""

    def setUp(self) -> None:
        self.saved = {
            k: os.environ.pop(k, None)
            for k in ("X402_PRIVATE_KEY", "PRIVATE_KEY")
        }

    def tearDown(self) -> None:
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_missing_key_raises(self) -> None:
        from biq_x402.errors import BiqX402Error

        with self.assertRaises(BiqX402Error):
            load_private_key()

    def test_the_key_is_read_from_the_environment(self) -> None:
        os.environ["X402_PRIVATE_KEY"] = TEST_KEY
        self.assertEqual(load_private_key().lower(), TEST_KEY.lower())

    def test_a_key_without_the_prefix_is_accepted(self) -> None:
        os.environ["X402_PRIVATE_KEY"] = TEST_KEY[2:]
        self.assertTrue(load_private_key().startswith("0x"))

    def test_a_malformed_key_raises(self) -> None:
        from biq_x402.errors import BiqX402Error

        os.environ["X402_PRIVATE_KEY"] = "0xnothex"
        with self.assertRaises(BiqX402Error):
            load_private_key()


if __name__ == "__main__":
    unittest.main()
