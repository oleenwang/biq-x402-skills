"""Tests for the free x402 conformance prober."""

from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import CHALLENGE, FakeResponse, FakeSession, encode  # noqa: E402

from biq_x402.conformance import CHECKS, audit, evaluate, grade, probe  # noqa: E402


class TestGrading(unittest.TestCase):
    """The A-F scale behaves as documented."""

    def test_all_checks_passing_is_an_a(self) -> None:
        checks = {name: True for name in CHECKS}
        self.assertEqual(grade(checks)[0], "A")

    def test_no_checks_passing_is_an_f(self) -> None:
        checks = {name: False for name in CHECKS}
        self.assertEqual(grade(checks)[0], "F")

    def test_the_score_is_the_passed_fraction(self) -> None:
        checks = {name: True for name in CHECKS}
        checks["consistent_terms"] = False
        letter, score = grade(checks)
        self.assertEqual(letter, "B")
        self.assertAlmostEqual(score, 7 / 8)


class TestEvaluate(unittest.TestCase):
    """Grading a recorded challenge."""

    def test_the_recorded_challenge_passes_every_check(self) -> None:
        report = evaluate(CHALLENGE, 402)
        self.assertEqual(report.grade, "A")
        self.assertTrue(all(report.checks.values()))

    def test_a_v1_challenge_is_flagged(self) -> None:
        challenge = json.loads(json.dumps(CHALLENGE))
        challenge["x402Version"] = 1
        report = evaluate(challenge, 402)
        self.assertFalse(report.checks["v2"])
        self.assertNotEqual(report.grade, "A")

    def test_a_bare_network_name_is_flagged(self) -> None:
        challenge = json.loads(json.dumps(CHALLENGE))
        challenge["accepts"][0]["network"] = "base"
        report = evaluate(challenge, 402)
        self.assertFalse(report.checks["caip2_network"])

    def test_a_missing_schema_is_flagged(self) -> None:
        challenge = json.loads(json.dumps(CHALLENGE))
        del challenge["resource"]["mimeType"]
        report = evaluate(challenge, 402)
        self.assertFalse(report.checks["has_schema"])

    def test_inconsistent_amounts_are_flagged(self) -> None:
        challenge = json.loads(json.dumps(CHALLENGE))
        second = json.loads(json.dumps(challenge["accepts"][0]))
        second["amount"] = "5000"
        challenge["accepts"].append(second)
        report = evaluate(challenge, 402)
        self.assertFalse(report.checks["consistent_terms"])

    def test_a_zero_amount_is_flagged(self) -> None:
        challenge = json.loads(json.dumps(CHALLENGE))
        challenge["accepts"][0]["amount"] = "0"
        report = evaluate(challenge, 402)
        self.assertFalse(report.checks["has_amount"])

    def test_a_200_is_not_a_402(self) -> None:
        report = evaluate(CHALLENGE, 200)
        self.assertFalse(report.checks["returns_402"])


class TestProbe(unittest.TestCase):
    """Probing a live-shaped server, with no network access."""

    def test_a_conforming_server_is_granted_an_a(self) -> None:
        session = FakeSession([FakeResponse(402, {"PAYMENT-REQUIRED": encode(CHALLENGE)})])
        report = probe("https://example.test/api", session=session)
        self.assertEqual(report.grade, "A")
        self.assertEqual(report.status, 402)

    def test_a_server_without_the_header_is_graded_low(self) -> None:
        session = FakeSession([FakeResponse(200, {}, "{}")])
        report = probe("https://example.test/api", session=session)
        self.assertEqual(report.grade, "F")
        self.assertIn("no PAYMENT-REQUIRED header", report.details)

    def test_an_undecodable_header_is_graded_low(self) -> None:
        session = FakeSession([FakeResponse(402, {"PAYMENT-REQUIRED": "!!!"})])
        report = probe("https://example.test/api", session=session)
        self.assertEqual(report.grade, "F")

    def test_a_transport_failure_is_reported_not_raised(self) -> None:
        class BrokenSession:
            def get(self, url, headers=None, timeout=None):
                raise OSError("no route to host")

        report = probe("https://example.test/api", session=BrokenSession())
        self.assertEqual(report.grade, "F")
        self.assertTrue(any("request failed" in d for d in report.details))

    def test_audit_returns_one_report_per_url(self) -> None:
        session = FakeSession(
            [
                FakeResponse(402, {"PAYMENT-REQUIRED": encode(CHALLENGE)}),
                FakeResponse(402, {"PAYMENT-REQUIRED": encode(CHALLENGE)}),
            ]
        )
        reports = audit(["https://a.test/api", "https://b.test/api"], session=session)
        self.assertEqual(len(reports), 2)


if __name__ == "__main__":
    unittest.main()
