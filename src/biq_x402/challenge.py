"""Decoding and validation of an x402 payment challenge.

A 402 challenge arrives in the ``PAYMENT-REQUIRED`` header as base64-encoded
JSON (x402 v2). The important part of the challenge is the ``accepts`` list:
each entry states the scheme, the CAIP-2 network, the asset, the amount and
the ``payTo`` address for one way of paying.

This module only *reads* a challenge. It never signs anything.
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any

from .errors import ProtocolError

PAYMENT_REQUIRED_HEADER = "PAYMENT-REQUIRED"
PAYMENT_SIGNATURE_HEADER = "PAYMENT-SIGNATURE"
PAYMENT_RESPONSE_HEADER = "PAYMENT-RESPONSE"

#: Decimal places used by the assets this client pays with (USDC: 6).
ASSET_DECIMALS = 6


@dataclass(frozen=True)
class PaymentTerms:
    """One way of paying, as offered by the server."""

    scheme: str
    network: str
    asset: str
    amount: int
    pay_to: str
    max_timeout_seconds: int
    extra: dict[str, Any]

    @property
    def amount_usd(self) -> float:
        """The amount in dollars, for humans. Never used for a decision."""
        return self.amount / (10 ** ASSET_DECIMALS)

    def to_dict(self) -> dict[str, Any]:
        """The ``accepted`` object as it appears in the payment payload."""
        return {
            "scheme": self.scheme,
            "network": self.network,
            "asset": self.asset,
            "amount": str(self.amount),
            "payTo": self.pay_to,
            "maxTimeoutSeconds": self.max_timeout_seconds,
            "extra": self.extra,
        }


@dataclass(frozen=True)
class Challenge:
    """A decoded 402 challenge."""

    x402_version: int
    terms: list[PaymentTerms]
    resource: dict[str, Any]
    extensions: dict[str, Any]
    raw: dict[str, Any]

    def select(
        self,
        network: str,
        asset: str | None = None,
        scheme: str = "exact",
    ) -> PaymentTerms:
        """Return the one set of terms matching network + asset + scheme.

        Args:
            network: The CAIP-2 network to accept.
            asset: The asset to accept. ``None`` accepts any asset, which
                leaves the asset check to the spend policy.
            scheme: The payment scheme to accept.

        Raises:
            ProtocolError: when the server offered no matching terms.
        """
        wanted_asset = asset.lower() if asset else None
        for term in self.terms:
            if (
                term.network == network
                and term.scheme == scheme
                and (wanted_asset is None or term.asset.lower() == wanted_asset)
            ):
                return term
        offered = ", ".join(
            f"{t.scheme}/{t.network}/{t.asset}/{t.amount}" for t in self.terms
        ) or "none"
        raise ProtocolError(
            f"no accepted terms for {scheme}/{network}/{asset}; server offered: {offered}"
        )


def decode_b64_json(value: str) -> dict[str, Any]:
    """Decode a base64 header value into a JSON object.

    Both padded and unpadded, standard and URL-safe base64 are accepted,
    because different servers encode it differently.
    """
    if not value:
        raise ProtocolError("empty header value")
    raw = value.strip().encode("ascii", errors="strict")
    padded = raw + b"=" * ((-len(raw)) % 4)
    last_error: Exception | None = None
    for decoder in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            decoded = decoder(padded)
            data = json.loads(decoded.decode("utf-8"))
        except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
            last_error = exc
            continue
        if not isinstance(data, dict):
            raise ProtocolError("payment challenge did not decode to a JSON object")
        return data
    raise ProtocolError(f"could not decode payment challenge: {last_error}")


def parse_challenge(challenge_json: dict[str, Any]) -> Challenge:
    """Turn a decoded challenge object into a :class:`Challenge`.

    Raises:
        ProtocolError: when the challenge has no usable ``accepts`` list.
    """
    accepts = challenge_json.get("accepts")
    if not isinstance(accepts, list) or not accepts:
        raise ProtocolError("payment challenge has no 'accepts' list")

    terms: list[PaymentTerms] = []
    for entry in accepts:
        if not isinstance(entry, dict):
            continue
        try:
            amount = int(str(entry["amount"]))
        except (KeyError, TypeError, ValueError):
            raise ProtocolError(f"challenge entry has an unusable amount: {entry!r}")
        if amount < 0:
            raise ProtocolError(f"challenge entry has a negative amount: {entry!r}")
        try:
            terms.append(
                PaymentTerms(
                    scheme=str(entry["scheme"]),
                    network=str(entry["network"]),
                    asset=str(entry["asset"]),
                    amount=amount,
                    pay_to=str(entry["payTo"]),
                    max_timeout_seconds=int(entry.get("maxTimeoutSeconds") or 3600),
                    extra=dict(entry.get("extra") or {}),
                )
            )
        except KeyError as exc:
            raise ProtocolError(f"challenge entry is missing {exc.args[0]!r}: {entry!r}")

    version = int(challenge_json.get("x402Version") or 2)
    resource = challenge_json.get("resource") or {}
    extensions = challenge_json.get("extensions") or {}
    return Challenge(
        x402_version=version,
        terms=terms,
        resource=resource if isinstance(resource, dict) else {},
        extensions=extensions if isinstance(extensions, dict) else {},
        raw=challenge_json,
    )


def challenge_from_headers(headers: Any) -> Challenge:
    """Parse the challenge carried by a 402 response's headers.

    Raises:
        ProtocolError: when the ``PAYMENT-REQUIRED`` header is missing.
    """
    getter = getattr(headers, "get", None)
    value = None
    if getter is not None:
        for name in (PAYMENT_REQUIRED_HEADER, "payment-required", "X-PAYMENT"):
            value = getter(name)
            if value:
                break
    if not value:
        raise ProtocolError(
            "402 response carried no PAYMENT-REQUIRED header; "
            "this endpoint does not look like an x402 v2 resource"
        )
    return parse_challenge(decode_b64_json(value))
