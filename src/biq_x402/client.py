"""The client that ties the handshake together.

One call looks like this:

1. ``GET`` the resource with no payment header.
2. Expect ``402`` and read the challenge from ``PAYMENT-REQUIRED``.
3. Check the terms against the :class:`~biq_x402.guards.GuardPolicy`.
4. Sign an EIP-3009 authorization for exactly those terms.
5. ``GET`` the resource again with ``PAYMENT-SIGNATURE`` attached.
6. Read the settlement receipt from ``PAYMENT-RESPONSE``.

Step 3 happens twice: once before signing and once again on the terms that
were actually signed, so a changed challenge cannot slip through.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Iterable

from .challenge import (
    PAYMENT_RESPONSE_HEADER,
    PAYMENT_SIGNATURE_HEADER,
    Challenge,
    PaymentTerms,
    challenge_from_headers,
    decode_b64_json,
)
from .errors import (
    PaymentPolicyError,
    ProtocolError,
    ResourceUnavailableError,
    SettlementError,
    TransportError,
    UnexpectedResponseError,
)
from .guards import GuardPolicy, SpendBudget
from .signing import SignedPayload, load_private_key, sign_with_sdk

DEFAULT_BASE_URL = "https://www.blockchainiq.co"


@dataclass
class PaidResult:
    """The outcome of a paid call."""

    status: int
    data: Any
    terms: PaymentTerms
    receipt: dict[str, Any] = field(default_factory=dict)
    tx_hash: str | None = None
    payer: str | None = None
    network: str | None = None
    challenge: Challenge | None = None

    @property
    def paid(self) -> bool:
        """True when the server answered with the data (not another 402)."""
        return self.status == 200

    def summary(self) -> dict[str, Any]:
        """A small, log-friendly summary. Never contains a private key."""
        return {
            "status": self.status,
            "network": self.network,
            "payer": self.payer,
            "tx_hash": self.tx_hash,
            "amount_atomic": self.terms.amount,
            "amount_usd": self.terms.amount_usd,
            "resource": self.terms.asset,
        }


class BiqX402Client:
    """A client for the Blockchain IQ x402 API.

    Example:
        >>> client = BiqX402Client.from_env()          # doctest: +SKIP
        >>> result = client.get("/api/x402/v1/brief")   # doctest: +SKIP
        >>> result.tx_hash                             # doctest: +SKIP
        '0x...'
    """

    def __init__(
        self,
        private_key: str,
        policy: GuardPolicy | None = None,
        budget: SpendBudget | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 3,
        session: Any = None,
        signer: str = "sdk",
    ) -> None:
        """Create a client.

        Args:
            private_key: The payer key, hex with or without ``0x``.
            policy: The spend policy. Defaults to Base + USDC + BIQ's payTo.
            budget: The running budget for this process.
            base_url: The API root.
            timeout: Per-request timeout in seconds.
            max_retries: Retries for *unpaid* transport failures.
            session: An object with a ``get(url, headers=..., timeout=...)``
                method returning a response with ``status_code``, ``headers``
                and ``text``. Defaults to ``requests``.
            signer: ``"sdk"`` to use the official x402 SDK, ``"native"`` to
                use the self-contained signer in this package.
        """
        self.private_key = private_key
        self.policy = policy or GuardPolicy()
        self.budget = budget or SpendBudget(max_amount_atomic=self.policy.max_amount_atomic)
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.signer = signer
        self._session = session
        self._sleep = time.sleep

    @classmethod
    def from_env(
        cls,
        policy: GuardPolicy | None = None,
        **kwargs: Any,
    ) -> "BiqX402Client":
        """Build a client from environment variables.

        Reads ``X402_PRIVATE_KEY`` (or ``PRIVATE_KEY``). Optional variables:
        ``X402_BASE_URL``, ``X402_MAX_AMOUNT_ATOMIC``, ``X402_NETWORK``,
        ``X402_SIGNER``.

        Raises:
            BiqX402Error: when the private key is missing.
        """
        import os

        key = load_private_key()
        policy = policy or GuardPolicy(
            network=os.environ.get("X402_NETWORK", GuardPolicy.network),
            max_amount_atomic=int(
                os.environ.get("X402_MAX_AMOUNT_ATOMIC", GuardPolicy.max_amount_atomic)
            ),
        )
        kwargs.setdefault("base_url", os.environ.get("X402_BASE_URL", DEFAULT_BASE_URL))
        kwargs.setdefault("signer", os.environ.get("X402_SIGNER", "sdk"))
        return cls(key, policy=policy, **kwargs)

    # ------------------------------------------------------------------ http

    @property
    def session(self) -> Any:
        """The HTTP session, created lazily."""
        if self._session is None:
            try:
                import requests
            except ImportError as exc:  # pragma: no cover - dependency problem
                raise TransportError(
                    "requests is required: pip install -r requirements.txt"
                ) from exc
            self._session = requests.Session()
        return self._session

    def _request(self, url: str, headers: dict[str, str] | None = None) -> Any:
        """GET ``url``, retrying only transport failures on unpaid requests."""
        delay = 1.0
        last: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return self.session.get(
                    url, headers=headers or {}, timeout=self.timeout
                )
            except Exception as exc:  # network-level failure
                last = exc
                if attempt == self.max_retries:
                    break
                self._sleep(delay)
                delay *= 2
        raise TransportError(
            f"request to {url} failed after {self.max_retries} attempts: {last}"
        )

    # ------------------------------------------------------------- handshake

    def get(self, path: str, params: dict[str, Any] | None = None) -> PaidResult:
        """Make a paid GET against the API.

        Args:
            path: A path such as ``/api/x402/v1/brief``.
            params: Optional query parameters.

        Returns:
            A :class:`PaidResult` with the data and the settlement receipt.

        Raises:
            PaymentPolicyError: when the terms are not allowed. Nothing signed.
            ProtocolError: when the server does not speak x402 v2.
            UnexpectedResponseError: on an unusable answer.
            SettlementError: when the payment does not settle.
        """
        url = self.base_url + path
        if params:
            import urllib.parse

            url = f"{url}?{urllib.parse.urlencode(params)}"

        # Step 1 - the unpaid request.
        response = self._request(url)
        status = getattr(response, "status_code", None)

        if status == 503:
            raise ResourceUnavailableError(
                f"{url} answered 503; the resource is unavailable and is not charged"
            )
        if status != 402:
            raise UnexpectedResponseError(
                "expected a 402 payment challenge before paying",
                status=status,
                body=getattr(response, "text", "") or "",
            )

        # Step 2 - the challenge.
        challenge = challenge_from_headers(getattr(response, "headers", {}))

        # Step 3 - the guards, before anything is signed.
        terms = challenge.select(
            network=self.policy.network,
            scheme=self.policy.scheme,
        )
        self.policy.check_terms(terms)
        self.budget.check(terms.amount)

        # Step 4 - sign exactly those terms.
        signed = self._sign(challenge, terms)

        # Step 5 - pay.
        paid_response = self._request(
            url, headers={PAYMENT_SIGNATURE_HEADER: signed.header}
        )
        paid_status = getattr(paid_response, "status_code", None)

        if paid_status == 402:
            raise SettlementError(
                "the server rejected the payment authorization "
                f"(HTTP 402): {(getattr(paid_response, 'text', '') or '')[:300]}"
            )
        if paid_status == 503:
            raise ResourceUnavailableError(
                f"{url} answered 503 after payment; contact support if you were charged"
            )
        if paid_status != 200:
            raise UnexpectedResponseError(
                "the paid request did not return data",
                status=paid_status,
                body=getattr(paid_response, "text", "") or "",
            )

        # Step 6 - the receipt.
        receipt = self._read_receipt(getattr(paid_response, "headers", {}))
        data = self._read_json(paid_response)

        tx_hash = receipt.get("transaction") or receipt.get("transactionHash")
        payer = receipt.get("payer")
        network = receipt.get("network") or terms.network

        self.budget.record(terms.amount, terms, tx_hash)

        return PaidResult(
            status=paid_status,
            data=data,
            terms=terms,
            receipt=receipt,
            tx_hash=tx_hash,
            payer=payer,
            network=network,
            challenge=challenge,
        )

    # ------------------------------------------------------------- helpers

    def _sign(self, challenge: Challenge, terms: PaymentTerms) -> SignedPayload:
        """Sign the agreed terms, then check them once more."""
        if self.signer == "native":
            from .signing import sign_payload

            signed = sign_payload(
                terms,
                self.private_key,
                resource=challenge.resource,
                extensions=challenge.extensions,
            )
        else:
            signed = sign_with_sdk(
                terms,
                self.private_key,
                resource=challenge.resource,
                extensions=challenge.extensions,
            )
        # Re-check the terms that were actually signed.
        self.policy.check_terms(signed.terms)
        self.policy.check_unchanged(terms, signed.terms)
        return signed

    @staticmethod
    def _read_receipt(headers: Any) -> dict[str, Any]:
        """Decode the ``PAYMENT-RESPONSE`` header, if there is one."""
        getter = getattr(headers, "get", None)
        if getter is None:
            return {}
        value = None
        for name in (PAYMENT_RESPONSE_HEADER, "payment-response", "X-PAYMENT-RESPONSE"):
            value = getter(name)
            if value:
                break
        if not value:
            return {}
        try:
            decoded = decode_b64_json(value)
        except ProtocolError:
            return {}
        return decoded if isinstance(decoded, dict) else {}

    @staticmethod
    def _read_json(response: Any) -> Any:
        """Parse the response body as JSON."""
        text = getattr(response, "text", "") or ""
        try:
            return json.loads(text)
        except ValueError:
            raise UnexpectedResponseError(
                "the response body was not JSON",
                status=getattr(response, "status_code", None),
                body=text,
            ) from None


def catalog(base_url: str = DEFAULT_BASE_URL, timeout: float = 30.0) -> list[dict[str, Any]]:
    """Fetch the free x402 catalog: every resource and its price.

    Args:
        base_url: The API root.
        timeout: Per-request timeout.

    Returns:
        A list of catalog entries.

    Raises:
        UnexpectedResponseError: when the catalog cannot be read.
    """
    try:
        import requests
    except ImportError as exc:  # pragma: no cover - dependency problem
        raise TransportError("requests is required: pip install -r requirements.txt") from exc

    url = base_url.rstrip("/") + "/api/x402/v1"
    try:
        response = requests.get(url, timeout=timeout)
    except Exception as exc:
        raise TransportError(f"could not read the catalog at {url}: {exc}") from exc
    if getattr(response, "status_code", None) != 200:
        raise UnexpectedResponseError(
            "the catalog could not be read",
            status=getattr(response, "status_code", None),
            body=getattr(response, "text", "") or "",
        )
    try:
        data = response.json()
    except ValueError:
        raise UnexpectedResponseError(
            "the catalog was not JSON",
            status=200,
            body=getattr(response, "text", "") or "",
        ) from None
    if isinstance(data, dict):
        entries = (
            data.get("data")
            or data.get("resources")
            or data.get("endpoints")
            or []
        )
        if isinstance(entries, dict):
            entries = [
                {"path": path, **(info if isinstance(info, dict) else {})}
                for path, info in entries.items()
            ]
        return list(entries)
    if isinstance(data, list):
        return list(data)
    return []
