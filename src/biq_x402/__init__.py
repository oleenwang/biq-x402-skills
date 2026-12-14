"""biq_x402 - a small, safe client for the Blockchain IQ x402 API.

The package is deliberately split so that the money-touching parts are
small and auditable:

* :mod:`biq_x402.challenge` - decode and validate a 402 payment challenge.
* :mod:`biq_x402.guards`    - decide whether an amount is allowed to be paid.
* :mod:`biq_x402.signing`   - build and sign an EIP-3009 authorization.
* :mod:`biq_x402.errors`    - the exception hierarchy.
* :mod:`biq_x402.client`    - tie it together: request -> pay -> settle.
"""

from .errors import (
    BiqX402Error,
    PaymentPolicyError,
    ProtocolError,
    ResourceUnavailableError,
    SettlementError,
    TransportError,
    UnexpectedResponseError,
)
from .client import BiqX402Client, PaidResult, PaymentTerms
from .guards import GuardPolicy, SpendBudget

__all__ = [
    "BiqX402Client",
    "BiqX402Error",
    "GuardPolicy",
    "PaidResult",
    "PaymentPolicyError",
    "PaymentTerms",
    "ProtocolError",
    "ResourceUnavailableError",
    "SettlementError",
    "SpendBudget",
    "TransportError",
    "UnexpectedResponseError",
]

__version__ = "1.0.0"
