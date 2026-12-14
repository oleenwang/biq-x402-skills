"""Spend guards.

The rule this package enforces is simple: **the client decides what it is
willing to pay, and it checks that decision against the server's terms
immediately before it signs.** A server that asks for more than the agreed
budget never gets a signature.

Two independent layers are used:

* :class:`GuardPolicy` - a stateless allowlist (network, asset, payTo,
  maximum amount) checked against the challenge.
* :class:`SpendBudget` - a running total for one process, so a loop cannot
  quietly spend more than the caller allowed.

Both raise :class:`~biq_x402.errors.PaymentPolicyError` *before* any
signature exists, so a rejection cannot move money.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .challenge import PaymentTerms
from .errors import PaymentPolicyError

#: USDC on Base mainnet.
DEFAULT_ASSET = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
#: Blockchain IQ's Base `payTo` address.
DEFAULT_PAY_TO = "0x617dA9383fbA67e86137BC4924b8b7E400fB7C9e"
#: Base mainnet in CAIP-2 form.
DEFAULT_NETWORK = "eip155:8453"
#: 20000 atomic USDC = $0.02.
DEFAULT_MAX_AMOUNT_ATOMIC = 20_000


@dataclass(frozen=True)
class GuardPolicy:
    """What this client is allowed to pay, and to whom."""

    network: str = DEFAULT_NETWORK
    asset: str = DEFAULT_ASSET
    scheme: str = "exact"
    allowed_pay_to: frozenset[str] = frozenset({DEFAULT_PAY_TO})
    max_amount_atomic: int = DEFAULT_MAX_AMOUNT_ATOMIC

    def check_terms(self, terms: PaymentTerms) -> None:
        """Raise :class:`PaymentPolicyError` unless ``terms`` may be paid.

        Args:
            terms: The terms the server asked for.

        Raises:
            PaymentPolicyError: on any mismatch.
        """
        if terms.scheme != self.scheme:
            raise PaymentPolicyError(
                f"scheme {terms.scheme!r} is not allowed (allowed: {self.scheme!r})"
            )
        if terms.network != self.network:
            raise PaymentPolicyError(
                f"network {terms.network!r} is not allowed (allowed: {self.network!r})"
            )
        if terms.asset.lower() != self.asset.lower():
            raise PaymentPolicyError(
                f"asset {terms.asset!r} is not allowed (allowed: {self.asset!r})"
            )
        allowed = {p.lower() for p in self.allowed_pay_to}
        if terms.pay_to.lower() not in allowed:
            raise PaymentPolicyError(
                f"payTo {terms.pay_to!r} is not on the allowlist "
                f"(allowed: {sorted(allowed)})"
            )
        if terms.amount <= 0:
            raise PaymentPolicyError("amount must be positive")
        if terms.amount > self.max_amount_atomic:
            raise PaymentPolicyError(
                f"amount {terms.amount} exceeds the cap {self.max_amount_atomic} "
                f"(${terms.amount / 1e6:.4f} > ${self.max_amount_atomic / 1e6:.4f})"
            )

    def check_unchanged(self, agreed: PaymentTerms, now: PaymentTerms) -> None:
        """Raise unless the terms are still exactly the ones that were checked.

        Guards against a server that changes the amount between the
        challenge and the retry.

        Raises:
            PaymentPolicyError: when anything differs.
        """
        for field_name in ("scheme", "network", "asset", "amount", "pay_to"):
            before = getattr(agreed, field_name)
            after = getattr(now, field_name)
            if before != after:
                raise PaymentPolicyError(
                    f"payment terms changed between challenge and signing: "
                    f"{field_name} {before!r} -> {after!r}"
                )


@dataclass
class SpendBudget:
    """A running budget for one process."""

    max_amount_atomic: int = DEFAULT_MAX_AMOUNT_ATOMIC
    spent_atomic: int = 0
    payments: list[dict] = field(default_factory=list)

    @property
    def remaining_atomic(self) -> int:
        """How much is left."""
        return self.max_amount_atomic - self.spent_atomic

    def check(self, amount_atomic: int) -> None:
        """Raise when ``amount_atomic`` would break the budget.

        Raises:
            PaymentPolicyError: on a zero, negative or over-budget amount.
        """
        if amount_atomic <= 0:
            raise PaymentPolicyError("amount must be positive")
        if amount_atomic > self.remaining_atomic:
            raise PaymentPolicyError(
                f"amount {amount_atomic} exceeds the remaining budget "
                f"{self.remaining_atomic} of {self.max_amount_atomic}"
            )

    def record(self, amount_atomic: int, terms: PaymentTerms, tx_hash: str | None) -> None:
        """Note a completed payment against the budget."""
        self.spent_atomic += amount_atomic
        self.payments.append(
            {
                "amount_atomic": amount_atomic,
                "network": terms.network,
                "asset": terms.asset,
                "pay_to": terms.pay_to,
                "tx_hash": tx_hash,
            }
        )
