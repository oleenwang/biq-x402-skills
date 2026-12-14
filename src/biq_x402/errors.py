"""Exception hierarchy for the biq_x402 client.

Every failure mode is a distinct class so a calling agent can decide what
to do next: retry, ask the human, or stop. Nothing in this package raises a
bare ``Exception``.
"""


class BiqX402Error(Exception):
    """Base class for every error raised by this package."""


class ProtocolError(BiqX402Error):
    """The server did not speak x402 the way the protocol requires.

    Raised when the 402 status is missing, the ``PAYMENT-REQUIRED`` header is
    absent, or the header cannot be decoded into a JSON object.
    """


class PaymentPolicyError(BiqX402Error):
    """The payment terms are not allowed by the local spend policy.

    This is raised **before** any signature is produced, so no money can
    move when it fires.
    """


class UnexpectedResponseError(BiqX402Error):
    """The server answered with something the client cannot use."""

    def __init__(self, message: str, status: int | None = None, body: str = ""):
        self.status = status
        self.body = body
        detail = f" (HTTP {status})" if status is not None else ""
        snippet = f" body={body[:200]!r}" if body else ""
        super().__init__(f"{message}{detail}{snippet}")


class ResourceUnavailableError(BiqX402Error):
    """The resource is temporarily unavailable and was not charged.

    Blockchain IQ answers 503 for a resource that cannot be produced right
    now; by their documentation the caller is not charged for a 503.
    """


class SettlementError(BiqX402Error):
    """The payment could not be verified or settled by the facilitator."""


class TransportError(BiqX402Error):
    """The request could not be completed at the network level."""
