"""Building and signing an x402 v2 payment payload.

Two signers are provided:

* :func:`sign_with_sdk` - uses the official ``x402`` Python SDK when it is
  installed. This is the reference implementation.
* :func:`sign_payload` - a self-contained signer built on ``eth-account``
  alone, so the repository keeps working when the SDK is unavailable.

Both produce the same wire format. ``tests/test_wire_format.py`` asserts
that when the SDK is importable.

The private key never leaves this module: it is used to sign and is not
stored, logged or returned.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

from .challenge import PaymentTerms
from .errors import BiqX402Error

#: EIP-712 domain for USDC on Base mainnet, used when the server does not
#: name the token explicitly.
DEFAULT_TOKEN_NAME = "USD Coin"
DEFAULT_TOKEN_VERSION = "2"

CHAIN_IDS = {
    "eip155:8453": 8453,   # Base mainnet
    "eip155:84532": 84532,  # Base Sepolia
    "eip155:1": 1,          # Ethereum mainnet
    "eip155:137": 137,      # Polygon
}

TRANSFER_WITH_AUTHORIZATION_TYPES = {
    "TransferWithAuthorization": [
        {"name": "from", "type": "address"},
        {"name": "to", "type": "address"},
        {"name": "value", "type": "uint256"},
        {"name": "validAfter", "type": "uint256"},
        {"name": "validBefore", "type": "uint256"},
        {"name": "nonce", "type": "bytes32"},
    ]
}


@dataclass(frozen=True)
class SignedPayload:
    """A signed payment payload and the header value that carries it."""

    payload: dict[str, Any]
    header: str
    terms: PaymentTerms
    signer_address: str


def load_private_key(env_var: str = "X402_PRIVATE_KEY") -> str:
    """Read the private key from the environment.

    ``X402_PRIVATE_KEY`` is preferred; ``PRIVATE_KEY`` is accepted as a
    fallback so existing tooling keeps working.

    Raises:
        BiqX402Error: when no key is present or it is malformed.
    """
    key = os.environ.get(env_var) or os.environ.get("PRIVATE_KEY")
    if not key:
        raise BiqX402Error(
            f"no private key in the environment: set {env_var}=0x<64 hex chars>"
        )
    key = key.strip()
    if not key.startswith("0x"):
        key = "0x" + key
    body = key[2:]
    if len(body) != 64 or any(c not in "0123456789abcdefABCDEF" for c in body):
        raise BiqX402Error("private key must be 32 bytes of hex")
    return key


def chain_id_for(network: str) -> int:
    """Return the EVM chain id for a CAIP-2 network string.

    Raises:
        BiqX402Error: for an unknown network.
    """
    try:
        return CHAIN_IDS[network]
    except KeyError:
        raise BiqX402Error(f"no chain id known for network {network!r}") from None


def sign_payload(
    terms: PaymentTerms,
    private_key: str,
    resource: dict[str, Any] | None = None,
    extensions: dict[str, Any] | None = None,
) -> SignedPayload:
    """Sign an EIP-3009 authorization and build the x402 v2 payload.

    This is the self-contained signer. It needs ``eth-account`` and
    ``eth-utils`` only.

    Args:
        terms: The payment terms that were checked by the guards.
        private_key: The payer key, hex, with or without ``0x``.
        resource: The ``resource`` object from the challenge, echoed back.
        extensions: The ``extensions`` object from the challenge, echoed back.

    Returns:
        A :class:`SignedPayload` with the payload and the base64 header.

    Raises:
        BiqX402Error: when the signing libraries are missing or the key is bad.
    """
    try:
        from eth_account import Account
        from eth_account.messages import encode_typed_data
        from eth_utils import keccak, to_checksum_address
    except ImportError as exc:  # pragma: no cover - dependency problem
        raise BiqX402Error(
            "signing needs eth-account and eth-utils: pip install -r requirements.txt"
        ) from exc

    account = Account.from_key(private_key)
    chain_id = chain_id_for(terms.network)

    name = str((terms.extra or {}).get("name") or DEFAULT_TOKEN_NAME)
    version = str((terms.extra or {}).get("version") or DEFAULT_TOKEN_VERSION)
    domain = {
        "name": name,
        "version": version,
        "chainId": chain_id,
        "verifyingContract": to_checksum_address(terms.asset),
    }

    nonce = "0x" + keccak(os.urandom(32)).hex()
    valid_after = 0
    valid_before = int(time.time()) + int(terms.max_timeout_seconds or 3600)

    message = {
        "from": account.address,
        "to": to_checksum_address(terms.pay_to),
        "value": int(terms.amount),
        "validAfter": valid_after,
        "validBefore": valid_before,
        "nonce": nonce,
    }
    signable = encode_typed_data(
        domain, TRANSFER_WITH_AUTHORIZATION_TYPES, message
    )
    signature = "0x" + account.sign_message(signable).signature.hex()

    payload = {
        "x402Version": 2,
        "payload": {
            "authorization": {
                "from": account.address,
                "to": to_checksum_address(terms.pay_to),
                "value": str(terms.amount),
                "validAfter": str(valid_after),
                "validBefore": str(valid_before),
                "nonce": nonce,
            },
            "signature": signature,
        },
        "accepted": terms.to_dict(),
    }
    if resource:
        payload["resource"] = resource
    if extensions:
        payload["extensions"] = extensions

    return SignedPayload(
        payload=payload,
        header=encode_header(payload),
        terms=terms,
        signer_address=account.address,
    )


def sign_with_sdk(
    terms: PaymentTerms,
    private_key: str,
    resource: dict[str, Any] | None = None,
    extensions: dict[str, Any] | None = None,
) -> SignedPayload:
    """Sign with the official ``x402`` SDK.

    Falls back to :func:`sign_payload` when the SDK is not importable.

    Raises:
        BiqX402Error: when the SDK is present but cannot be used.
    """
    try:
        from x402.client import x402ClientSync
        from x402.mechanisms.evm.exact import ExactEvmScheme
        from x402.schemas import PaymentRequired
        from eth_account import Account
    except ImportError:
        return sign_payload(terms, private_key, resource, extensions)

    try:
        account = Account.from_key(private_key)
        client = x402ClientSync()
        client.register(terms.network, ExactEvmScheme(signer=account))
        required = PaymentRequired.model_validate(
            {
                "x402Version": 2,
                "resource": resource or {},
                "accepts": [terms.to_dict()],
                **({"extensions": extensions} if extensions else {}),
            }
        )
        payment_payload = client.create_payment_payload(required, resource=resource)
        payload = payment_payload.model_dump(by_alias=True, exclude_none=True)
    except Exception as exc:  # pragma: no cover - SDK behaviour
        raise BiqX402Error(f"the x402 SDK could not build the payment payload: {exc}") from exc

    return SignedPayload(
        payload=payload,
        header=encode_header(payload),
        terms=terms,
        signer_address=Account.from_key(private_key).address,
    )


def encode_header(payload: dict[str, Any]) -> str:
    """Base64-encode a payload for the ``PAYMENT-SIGNATURE`` header."""
    import base64
    import json

    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")
