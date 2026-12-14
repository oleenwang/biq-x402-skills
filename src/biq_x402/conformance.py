"""A free x402 conformance prober.

The point of this module is that you do **not** have to pay a seller to
find out whether it speaks x402 correctly. An ordinary unauthenticated
request is enough to see whether the seller:

* asks for payment at all (a valid 402),
* sends a decodable ``PAYMENT-REQUIRED`` header,
* speaks x402 v2,
* carries the ``resource`` schema,
* offers at least one way to pay,
* uses CAIP-2 network names,
* quotes a positive amount,
* and quotes the same amount and payTo across every scheme it offers.

Nothing here signs, nothing here pays, and nothing here calls a facilitator.
The prober is safe to run against a seller you do not trust.

The grades use the same A-F scale as the Blockchain IQ Conformance Index.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .challenge import (
    PAYMENT_REQUIRED_HEADER,
    PaymentTerms,
    decode_b64_json,
    parse_challenge,
)

#: The checks, in the order they are reported.
CHECKS = (
    "returns_402",
    "valid_challenge",
    "v2",
    "has_schema",
    "has_accepts",
    "caip2_network",
    "has_amount",
    "consistent_terms",
)

#: How many checks must pass for each grade.
GRADE_THRESHOLDS = (
    ("A", 8),
    ("B", 7),
    ("C", 6),
    ("D", 5),
    ("E", 3),
    ("F", 0),
)


@dataclass
class ConformanceReport:
    """The result of probing one resource."""

    url: str
    status: int | None = None
    grade: str = "F"
    score: float = 0.0
    checks: dict[str, bool] = field(default_factory=dict)
    details: list[str] = field(default_factory=list)
    terms: list[PaymentTerms] = field(default_factory=list)
    resource: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """A JSON-friendly view of the report."""
        return {
            "url": self.url,
            "status": self.status,
            "grade": self.grade,
            "score": self.score,
            "checks": self.checks,
            "details": self.details,
            "terms": [t.to_dict() for t in self.terms],
        }


def grade(checks: dict[str, bool]) -> tuple[str, float]:
    """Turn a check map into a letter grade and a score.

    Args:
        checks: The check results.

    Returns:
        ``(grade, score)`` where the score is the fraction of checks passed.
    """
    total = len(CHECKS)
    passed = sum(1 for name in CHECKS if checks.get(name))
    score = passed / total if total else 0.0
    for letter, needed in GRADE_THRESHOLDS:
        if passed >= needed:
            return letter, score
    return "F", score


def _is_caip2(network: str) -> bool:
    """True for a CAIP-2 network id such as ``eip155:8453``."""
    if ":" not in network:
        return False
    namespace, reference = network.split(":", 1)
    return bool(namespace) and bool(reference)


def evaluate(challenge_json: dict[str, Any], status: int | None) -> ConformanceReport:
    """Grade a decoded challenge.

    Args:
        challenge_json: The decoded ``PAYMENT-REQUIRED`` payload.
        status: The HTTP status the server answered with.

    Returns:
        A :class:`ConformanceReport`.
    """
    report = ConformanceReport(url=challenge_json.get("resource", {}).get("url", ""))
    report.status = status
    checks: dict[str, bool] = {name: False for name in CHECKS}
    details: list[str] = []

    checks["returns_402"] = status == 402

    try:
        challenge = parse_challenge(challenge_json)
    except Exception as exc:
        details.append(f"challenge could not be parsed: {exc}")
        report.checks = checks
        report.grade, report.score = grade(checks)
        report.details = details
        return report

    checks["valid_challenge"] = True
    checks["has_accepts"] = bool(challenge.terms)

    version = int(challenge_json.get("x402Version") or 0)
    checks["v2"] = version == 2
    if version != 2:
        details.append(f"x402Version is {version}, expected 2")

    resource = challenge.resource or {}
    schema_ok = all(key in resource for key in ("url", "description", "mimeType"))
    checks["has_schema"] = schema_ok
    if not schema_ok:
        missing = [k for k in ("url", "description", "mimeType") if k not in resource]
        details.append(f"resource is missing {', '.join(missing)}")

    checks["caip2_network"] = bool(challenge.terms) and all(
        _is_caip2(term.network) for term in challenge.terms
    )
    checks["has_amount"] = bool(challenge.terms) and all(
        term.amount > 0 for term in challenge.terms
    )

    consistent = True
    if challenge.terms:
        amounts = {term.amount for term in challenge.terms}
        pay_tos = {term.pay_to.lower() for term in challenge.terms}
        if len(amounts) > 1:
            consistent = False
            details.append(f"schemes quote different amounts: {sorted(amounts)}")
        if len(pay_tos) > 1:
            consistent = False
            details.append(f"schemes quote different payTo: {sorted(pay_tos)}")
    checks["consistent_terms"] = consistent

    report.checks = checks
    report.details = details
    report.terms = challenge.terms
    report.resource = resource
    report.grade, report.score = grade(checks)
    return report


def probe(url: str, timeout: float = 15.0, session: Any = None) -> ConformanceReport:
    """Probe a resource for x402 conformance. Free: nothing is paid.

    Args:
        url: The resource to probe.
        timeout: Per-request timeout in seconds.
        session: An optional session object with a ``get`` method.

    Returns:
        A :class:`ConformanceReport`. A transport failure is reported as a
        failed ``returns_402`` check rather than an exception, so a batch
        audit keeps going.
    """
    if session is None:
        try:
            import requests
        except ImportError:  # pragma: no cover - dependency problem
            requests = None  # type: ignore[assignment]
        if requests is not None:
            session = requests.Session()

    if session is None:
        report = ConformanceReport(url=url)
        report.details.append("no HTTP client available")
        return report

    try:
        response = session.get(url, timeout=timeout)
    except Exception as exc:
        report = ConformanceReport(url=url)
        report.details.append(f"request failed: {exc}")
        return report

    status = getattr(response, "status_code", None)
    headers = getattr(response, "headers", {}) or {}
    getter = getattr(headers, "get", None)
    raw = getter(PAYMENT_REQUIRED_HEADER) if getter else None
    if not raw:
        report = ConformanceReport(url=url, status=status)
        report.checks = {name: False for name in CHECKS}
        report.details.append("no PAYMENT-REQUIRED header")
        report.grade, report.score = grade(report.checks)
        return report

    try:
        decoded = decode_b64_json(raw)
    except Exception as exc:
        report = ConformanceReport(url=url, status=status)
        report.checks = {name: False for name in CHECKS}
        report.details.append(f"could not decode PAYMENT-REQUIRED: {exc}")
        report.grade, report.score = grade(report.checks)
        return report

    report = evaluate(decoded, status)
    report.url = url
    return report


def audit(
    urls: list[str], timeout: float = 15.0, session: Any = None
) -> list[ConformanceReport]:
    """Probe several resources and return the reports, in order.

    Args:
        urls: The resources to probe.
        timeout: Per-request timeout in seconds.
        session: An optional session object with a ``get`` method.

    Returns:
        One :class:`ConformanceReport` per URL.
    """
    reports = []
    for url in urls:
        reports.append(probe(url, timeout=timeout, session=session))
    return reports


def report_as_json(reports: list[ConformanceReport]) -> str:
    """Render a list of reports as a JSON string."""
    return json.dumps([r.to_dict() for r in reports], indent=2)
