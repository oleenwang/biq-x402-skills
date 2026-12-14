"""Tests for the spend guards. These are the tests that protect the money."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import ASSET, PAY_TO, NETWORK  # noqa: E402

from biq_x402.challenge import PaymentTerms  # noqa: E402
from biq_x402.errors import PaymentPolicyError  # noqa: E402
from biq_x402.guards import GuardPolicy, SpendBudget  # noqa: E402


def terms(**overrides) -> PaymentTerms:
    """Build terms with sane defaults, overridable per test."""
    base = {
        "scheme": "exact",
        "network": NETWORK,
        "asset": ASSET,
        "amount": 10000,
        "pay_to": PAY_TO,
        "max_timeout_seconds": 300,
        "extra": {"name": "USD Coin", "version": "2"},
    }
    base.update(overrides)
    return PaymentTerms(**base)


class TestGuardPolicy(unittest.TestCase):
    """The policy accepts the good case and refuses everything else."""

    def setUp(self) -> None:
        self.policy = GuardPolicy()

    def test_accepts_the_expected_terms(self) -> None:
        self.policy.check_terms(terms())

    def test_rejects_another_scheme(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(scheme="permit"))

    def test_rejects_another_network(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(network="eip155:1"))

    def test_rejects_a_bare_network_name(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(network="base"))

    def test_rejects_another_asset(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(asset="0x" + "22" * 20))

    def test_asset_comparison_is_case_insensitive(self) -> None:
        self.policy.check_terms(terms(asset=ASSET.lower()))

    def test_rejects_an_unknown_pay_to(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(pay_to="0x" + "33" * 20))

    def test_pay_to_comparison_is_case_insensitive(self) -> None:
        self.policy.check_terms(terms(pay_to=PAY_TO.lower()))

    def test_rejects_zero_amount(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(amount=0))

    def test_rejects_a_negative_amount(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(amount=-1))

    def test_rejects_an_amount_over_the_cap(self) -> None:
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_terms(terms(amount=20001))

    def test_accepts_an_amount_exactly_at_the_cap(self) -> None:
        self.policy.check_terms(terms(amount=20000))

    def test_rejects_changed_terms(self) -> None:
        before = terms()
        after = terms(amount=20000)
        with self.assertRaises(PaymentPolicyError):
            self.policy.check_unchanged(before, after)

    def test_accepts_unchanged_terms(self) -> None:
        before = terms()
        self.policy.check_unchanged(before, terms())

    def test_a_custom_allowlist_is_respected(self) -> None:
        policy = GuardPolicy(allowed_pay_to=frozenset({"0x" + "44" * 20}))
        with self.assertRaises(PaymentPolicyError):
            policy.check_terms(terms())


class TestSpendBudget(unittest.TestCase):
    """The budget stops a loop from quietly spending more than allowed."""

    def test_a_single_payment_within_budget_is_allowed(self) -> None:
        budget = SpendBudget(max_amount_atomic=20000)
        budget.check(10000)

    def test_a_payment_over_budget_is_refused(self) -> None:
        budget = SpendBudget(max_amount_atomic=20000)
        with self.assertRaises(PaymentPolicyError):
            budget.check(20001)

    def test_zero_is_refused(self) -> None:
        budget = SpendBudget(max_amount_atomic=20000)
        with self.assertRaises(PaymentPolicyError):
            budget.check(0)

    def test_the_remaining_amount_shrinks_after_a_payment(self) -> None:
        budget = SpendBudget(max_amount_atomic=20000)
        budget.record(10000, terms(), "0xabc")
        self.assertEqual(budget.remaining_atomic, 10000)
        with self.assertRaises(PaymentPolicyError):
            budget.check(10001)

    def test_the_payment_log_records_the_transaction(self) -> None:
        budget = SpendBudget(max_amount_atomic=20000)
        budget.record(10000, terms(), "0xabc")
        self.assertEqual(budget.payments[0]["tx_hash"], "0xabc")
        self.assertEqual(budget.payments[0]["amount_atomic"], 10000)


if __name__ == "__main__":
    unittest.main()
