"""Shared test helpers: a recorded 402 challenge and a fake HTTP session."""

from __future__ import annotations

import base64
import json
import os
import sys
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

PAY_TO = "0x617dA9383fbA67e86137BC4924b8b7E400fB7C9e"
ASSET = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
NETWORK = "eip155:8453"
URL = "https://www.blockchainiq.co/api/x402/v1/brief"

#: A challenge recorded from a real 402 response, with the amounts and
#: addresses matching what Blockchain IQ actually serves.
CHALLENGE: dict[str, Any] = {
    "x402Version": 2,
    "accepts": [
        {
            "scheme": "exact",
            "network": NETWORK,
            "asset": ASSET,
            "amount": "10000",
            "payTo": PAY_TO,
            "maxTimeoutSeconds": 300,
            "extra": {"name": "USD Coin", "version": "2"},
        }
    ],
    "resource": {
        "url": URL,
        "description": "Market brief in one parameter-free call.",
        "mimeType": "application/json",
        "serviceName": "Crypto Market Brief for Agents",
        "tags": ["crypto", "market-brief"],
    },
}


def encode(value: dict[str, Any]) -> str:
    """Base64-encode a JSON object the way an HTTP header carries it."""
    return base64.b64encode(json.dumps(value).encode("utf-8")).decode("ascii")


class FakeResponse:
    """A minimal stand-in for a ``requests`` response."""

    def __init__(self, status_code: int, headers: dict[str, str] | None = None, body: str = ""):
        self.status_code = status_code
        self.headers = headers or {}
        self.text = body

    def json(self) -> Any:
        """Parse the body as JSON."""
        return json.loads(self.text)


class FakeSession:
    """A scripted session: hands out responses in order and records calls."""

    def __init__(self, responses: list[FakeResponse]):
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, headers: dict[str, str] | None = None, timeout: float | None = None):
        """Return the next scripted response."""
        self.calls.append({"url": url, "headers": headers or {}, "timeout": timeout})
        if not self.responses:
            raise AssertionError(f"no scripted response left for {url}")
        return self.responses.pop(0)


def challenge_response(challenge: dict[str, Any] | None = None, status: int = 402) -> FakeResponse:
    """A 402 response carrying the recorded challenge."""
    payload = challenge if challenge is not None else CHALLENGE
    return FakeResponse(status, {"PAYMENT-REQUIRED": encode(payload)})


def paid_response(
    tx_hash: str = "0x" + "11" * 32,
    payer: str = "0x7D3142475b7f1E59908f44990267bA06aBEB7B8D",
) -> FakeResponse:
    """A 200 response carrying the settlement receipt."""
    receipt = {
        "success": True,
        "payer": payer,
        "transaction": tx_hash,
        "network": NETWORK,
    }
    body = json.dumps({"source": "Blockchain IQ", "data": {"asOf": "2026-10-10T07:10:24.000Z"}})
    return FakeResponse(200, {"PAYMENT-RESPONSE": encode(receipt)}, body)
