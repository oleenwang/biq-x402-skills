"""End-to-end tests of the client handshake, with a fake HTTP session.

No network, no private key, no money: the session is scripted and the
signer is replaced by a stub that produces a valid-shaped payload.
"""

from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import (  # noqa: E402
    CHALLENGE,
    FakeResponse,
    FakeSession,
    challenge_response,
    encode,
    paid_response,
)

from biq_x402 import BiqX402Client  # noqa: E402
from biq_x402.challenge import PaymentTerms  # noqa: E402
from biq_x402.errors import (  # noqa: E402
    PaymentPolicyError,
    ProtocolError,
    ResourceUnavailableError,
    SettlementError,
    TransportError,
    UnexpectedResponseError,
)
from biq_x402.guards import GuardPolicy  # noqa: E402
from biq_x402.signing import SignedPayload  # noqa: E402

# A throwaway key. It is a well-known test vector, never funded, and only
# ever used to shape a payload in an offline test.
TEST_KEY = "0x" + "11" * 32


def stub_signer(terms: PaymentTerms, private_key: str, resource=None, extensions=None) -> SignedPayload:
    """A signer that produces a valid-shaped payload without any crypto."""
    payload = {
        "x402Version": 2,
        "payload": {
            "authorization": {
                "from": "0x7D3142475b7f1E59908f44990267bA06aBEB7B8D",
                "to": terms.pay_to,
                "value": str(terms.amount),
                "validAfter": "0",
                "validBefore": "1797208468",
                "nonce": "0x" + "22" * 32,
            },
            "signature": "0x" + "33" * 65,
        },
        "accepted": terms.to_dict(),
    }
    if resource:
        payload["resource"] = resource
    return SignedPayload(
        payload=payload,
        header=encode(payload),
        terms=terms,
        signer_address="0x7D3142475b7f1E59908f44990267bA06aBEB7B8D",
    )


def make_client(session, policy: GuardPolicy | None = None) -> BiqX402Client:
    """A client wired to the stub signer and the scripted session."""
    client = BiqX402Client(
        TEST_KEY, policy=policy or GuardPolicy(), session=session, signer="stub"
    )
    client._sign = lambda challenge, terms: stub_signer(terms, TEST_KEY, challenge.resource)
    return client


class TestHappyPath(unittest.TestCase):
    """The normal case: 402, pay, 200."""

    def test_the_handshake_completes(self) -> None:
        session = FakeSession([challenge_response(), paid_response()])
        client = make_client(session)
        result = client.get("/api/x402/v1/brief")
        self.assertEqual(result.status, 200)
        self.assertTrue(result.paid)
        self.assertEqual(result.data["source"], "Blockchain IQ")
        self.assertEqual(len(session.calls), 2)

    def test_the_second_request_carries_the_payment_header(self) -> None:
        session = FakeSession([challenge_response(), paid_response()])
        client = make_client(session)
        client.get("/api/x402/v1/brief")
        headers = session.calls[1]["headers"]
        self.assertIn("PAYMENT-SIGNATURE", headers)
        self.assertTrue(headers["PAYMENT-SIGNATURE"])

    def test_the_receipt_is_decoded(self) -> None:
        session = FakeSession([challenge_response(), paid_response("0x" + "ab" * 32)])
        client = make_client(session)
        result = client.get("/api/x402/v1/brief")
        self.assertEqual(result.tx_hash, "0x" + "ab" * 32)
        self.assertTrue(result.receipt["success"])

    def test_the_budget_records_the_payment(self) -> None:
        session = FakeSession([challenge_response(), paid_response()])
        client = make_client(session)
        client.get("/api/x402/v1/brief")
        self.assertEqual(client.budget.spent_atomic, 10000)


class TestRefusals(unittest.TestCase):
    """Anything outside the policy must fail before a signature exists."""

    def test_a_raised_price_is_refused(self) -> None:
        expensive = json.loads(json.dumps(CHALLENGE))
        expensive["accepts"][0]["amount"] = "1000000"
        session = FakeSession([challenge_response(expensive)])
        client = make_client(session)
        with self.assertRaises(PaymentPolicyError):
            client.get("/api/x402/v1/brief")
        self.assertEqual(len(session.calls), 1)

    def test_an_unknown_pay_to_is_refused(self) -> None:
        hostile = json.loads(json.dumps(CHALLENGE))
        hostile["accepts"][0]["payTo"] = "0x" + "99" * 20
        session = FakeSession([challenge_response(hostile)])
        client = make_client(session)
        with self.assertRaises(PaymentPolicyError):
            client.get("/api/x402/v1/brief")

    def test_an_unknown_asset_is_refused(self) -> None:
        hostile = json.loads(json.dumps(CHALLENGE))
        hostile["accepts"][0]["asset"] = "0x" + "77" * 20
        session = FakeSession([challenge_response(hostile)])
        client = make_client(session)
        with self.assertRaises(PaymentPolicyError):
            client.get("/api/x402/v1/brief")

    def test_a_tight_cap_is_refused(self) -> None:
        policy = GuardPolicy(max_amount_atomic=5000)
        session = FakeSession([challenge_response()])
        client = make_client(session, policy)
        with self.assertRaises(PaymentPolicyError):
            client.get("/api/x402/v1/brief")


class TestErrorMapping(unittest.TestCase):
    """Every failure mode maps to its own exception."""

    def test_a_503_is_reported_as_unavailable(self) -> None:
        session = FakeSession([FakeResponse(503, {}, "busy")])
        client = make_client(session)
        with self.assertRaises(ResourceUnavailableError):
            client.get("/api/x402/v1/brief")

    def test_a_200_without_a_challenge_is_an_unexpected_response(self) -> None:
        session = FakeSession([FakeResponse(200, {}, "{}")])
        client = make_client(session)
        with self.assertRaises(UnexpectedResponseError):
            client.get("/api/x402/v1/brief")

    def test_a_402_without_the_header_is_a_protocol_error(self) -> None:
        session = FakeSession([FakeResponse(402, {}, "")])
        client = make_client(session)
        with self.assertRaises(ProtocolError):
            client.get("/api/x402/v1/brief")

    def test_a_second_402_is_a_settlement_error(self) -> None:
        session = FakeSession([challenge_response(), challenge_response()])
        client = make_client(session)
        with self.assertRaises(SettlementError):
            client.get("/api/x402/v1/brief")

    def test_a_non_json_body_is_an_unexpected_response(self) -> None:
        session = FakeSession([challenge_response(), FakeResponse(200, {}, "not json")])
        client = make_client(session)
        with self.assertRaises(UnexpectedResponseError):
            client.get("/api/x402/v1/brief")


class TestRetries(unittest.TestCase):
    """Transport failures are retried; payment failures are not."""

    def test_a_transport_failure_is_retried(self) -> None:
        class FlakySession(FakeSession):
            def get(self, url, headers=None, timeout=None):
                self.calls.append({"url": url, "headers": headers or {}})
                if len(self.calls) == 1:
                    raise OSError("connection reset")
                if len(self.calls) == 2:
                    return challenge_response()
                return paid_response()

        session = FlakySession([])
        client = make_client(session)
        client.max_retries = 3
        client.timeout = 0.01
        client._sleep = lambda _seconds: None
        # The first attempt fails at the transport level; the second one gets
        # the challenge and the third one is the paid call.
        result = client.get("/api/x402/v1/brief")
        self.assertEqual(result.status, 200)
        self.assertEqual(len(session.calls), 3)

    def test_a_persistent_transport_failure_raises(self) -> None:
        class BrokenSession:
            def __init__(self):
                self.calls = []

            def get(self, url, headers=None, timeout=None):
                self.calls.append(url)
                raise OSError("connection reset")

        session = BrokenSession()
        client = make_client(session)
        client.max_retries = 2
        client._sleep = lambda _seconds: None
        with self.assertRaises(TransportError):
            client.get("/api/x402/v1/brief")
        self.assertEqual(len(session.calls), 2)

if __name__ == "__main__":
    unittest.main()
