"""Offline tests for the composite asset-verdict skill.

The skill combines three paid Blockchain IQ resources into one decision and
then proves the decision is grounded in those payloads. These tests exercise
both halves with recorded fixtures: no network, no private key, no money.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(
    ROOT, "skills", "biq-asset-verdict", "scripts", "asset_verdict.py"
)
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "asset_verdict_payloads.json")


def load_skill():
    """Import the skill script as a module."""
    spec = importlib.util.spec_from_file_location("biq_asset_verdict", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


skill = load_skill()


def payloads() -> dict:
    """A fresh copy of the recorded fixtures."""
    with open(FIXTURE, "r", encoding="utf-8") as handle:
        raw = json.load(handle)
    return {
        "market-cap": copy.deepcopy(raw["market-cap"]),
        "brief": copy.deepcopy(raw["brief"]),
        "stablecoins": copy.deepcopy(raw["stablecoins"]),
    }


class TestVerdictScoring(unittest.TestCase):
    """The verdict follows the documented scoring rules."""

    def test_a_falling_asset_is_marked_reduce(self) -> None:
        verdict = skill.compute_verdict("SOL", payloads())
        self.assertEqual(verdict["asset"], "SOL")
        self.assertEqual(verdict["verdict"], "REDUCE")
        self.assertLessEqual(verdict["score"], -15.0)

    def test_a_rising_asset_is_marked_accumulate(self) -> None:
        data = payloads()
        coin = data["brief"]["data"]["coins"][1]
        coin["change7d"] = 18.5
        coin["change30d"] = 62.4
        verdict = skill.compute_verdict("SOL", data)
        self.assertEqual(verdict["verdict"], "ACCUMULATE")
        self.assertGreaterEqual(verdict["score"], 35.0)

    def test_a_flat_asset_is_marked_hold(self) -> None:
        data = payloads()
        coin = data["brief"]["data"]["coins"][1]
        coin["change7d"] = 0.4
        coin["change30d"] = -0.8
        verdict = skill.compute_verdict("SOL", data)
        self.assertEqual(verdict["verdict"], "HOLD")

    def test_the_score_is_the_documented_weighted_sum(self) -> None:
        verdict = skill.compute_verdict("SOL", payloads())
        components = verdict["components"]
        expected = (
            0.55 * components["momentum"]
            + 0.20 * components["liquidity"]
            + 0.25 * components["stability"]
        )
        self.assertAlmostEqual(verdict["score"], round(expected, 2), places=2)

    def test_the_ticker_is_matched_case_insensitively(self) -> None:
        for ticker in ("SOL", "sol", "Sol"):
            verdict = skill.compute_verdict(ticker, payloads())
            self.assertEqual(verdict["asset"], "SOL")
            self.assertTrue(verdict["evidence"])

    def test_a_missing_resource_becomes_a_data_gap(self) -> None:
        data = payloads()
        data["stablecoins"] = None
        verdict = skill.compute_verdict("SOL", data)
        self.assertIn("stablecoin snapshot has no USDC row", verdict["dataGaps"])
        self.assertLess(verdict["confidence"], 1.0)

    def test_an_unknown_asset_is_reported_not_invented(self) -> None:
        verdict = skill.compute_verdict("XYZ", payloads())
        self.assertEqual(verdict["asset"], "XYZ")
        self.assertTrue(any("XYZ" in gap for gap in verdict["dataGaps"]))
        self.assertFalse(
            [item for item in verdict["evidence"] if "XYZ" in item.get("say", "")]
        )

    def test_a_paused_usdc_contract_is_a_risk(self) -> None:
        data = payloads()
        data["stablecoins"]["data"][0]["paused"] = True
        verdict = skill.compute_verdict("SOL", data)
        paused = [risk for risk in verdict["risks"] if risk["field"].endswith(".paused")]
        self.assertEqual(len(paused), 1)
        self.assertEqual(paused[0]["weight"], 50.0)

    def test_a_growing_blacklist_is_a_risk(self) -> None:
        verdict = skill.compute_verdict("SOL", payloads())
        blacklist = [
            risk for risk in verdict["risks"] if risk["field"].endswith(".adds30d")
        ]
        self.assertEqual(len(blacklist), 1)
        self.assertEqual(blacklist[0]["value"], 11)
        self.assertEqual(blacklist[0]["weight"], 25.0)


class TestGrounding(unittest.TestCase):
    """The grounding check is the point of the skill."""

    def test_the_fixture_verdict_is_fully_grounded(self) -> None:
        data = payloads()
        verdict = skill.compute_verdict("SOL", data)
        problems = skill.verify_grounding(verdict["evidence"], data, verdict["risks"])
        self.assertEqual(problems, [], f"unexpected grounding problems: {problems}")

    def test_every_evidence_item_points_at_a_real_path(self) -> None:
        data = payloads()
        verdict = skill.compute_verdict("SOL", data)
        for item in verdict["evidence"]:
            resolved = skill.resolve_path(data[item["source"]], item["field"])
            self.assertIsNotNone(resolved, f"{item['field']} does not resolve")
            self.assertEqual(float(resolved), float(item["value"]))

    def test_a_tampered_value_is_caught(self) -> None:
        data = payloads()
        verdict = skill.compute_verdict("SOL", data)
        data["brief"]["data"]["coins"][1]["change30d"] = -99.99
        problems = skill.verify_grounding(verdict["evidence"], data, verdict["risks"])
        self.assertTrue(problems)
        self.assertTrue(any("change30d" in problem for problem in problems))

    def test_a_number_that_is_not_in_the_data_is_caught(self) -> None:
        data = payloads()
        evidence = [
            {
                "kind": "number",
                "source": "brief",
                "field": "data.coins[1].change30d",
                "value": -25.43,
                "say": "SOL moved -99.99% over 30d",
            }
        ]
        problems = skill.verify_grounding(evidence, data)
        self.assertTrue(problems)
        self.assertTrue(any("99.99" in problem for problem in problems))

    def test_a_quote_that_is_not_verbatim_is_caught(self) -> None:
        data = payloads()
        risks = [
            {
                "kind": "quote",
                "source": "brief",
                "field": "data.flags[0]",
                "value": data["brief"]["data"]["flags"][0],
                "text": "something the seller never said",
                "weight": 20.0,
            }
        ]
        problems = skill.verify_grounding([], data, risks)
        self.assertTrue(problems)
        self.assertTrue(any("quoted text" in problem for problem in problems))

    def test_an_unpaid_source_is_reported_as_a_data_gap(self) -> None:
        data = payloads()
        data["brief"] = None
        verdict = skill.compute_verdict("SOL", data)
        self.assertIn("market brief was not paid for", verdict["dataGaps"])
        self.assertFalse([item for item in verdict["evidence"] if item["source"] == "brief"])

    def test_claiming_data_from_an_unpaid_source_is_caught(self) -> None:
        data = payloads()
        data["brief"] = None
        evidence = [
            {
                "kind": "number",
                "source": "brief",
                "field": "data.coins[1].change30d",
                "value": -25.43,
                "say": "SOL moved -25.43% over 30d",
            }
        ]
        problems = skill.verify_grounding(evidence, data)
        self.assertTrue(problems)
        self.assertTrue(any("was not paid for" in problem for problem in problems))

    def test_window_words_are_not_mistaken_for_numbers(self) -> None:
        data = payloads()
        verdict = skill.compute_verdict("SOL", data)
        for item in verdict["evidence"]:
            if "30d" in item.get("say", ""):
                self.assertNotIn(" 30 ", item["say"].replace("30d", ""))


class TestMoneyGuards(unittest.TestCase):
    """The skill must never sign more than it should."""

    def test_the_run_budget_covers_the_three_calls(self) -> None:
        total = 0
        for _name, (_path, price) in skill.RESOURCES.items():
            total += int(round(float(price.replace("$", "")) * 1_000_000))
        self.assertEqual(total, skill.RUN_COST_ATOMIC)
        self.assertGreaterEqual(skill.RUN_BUDGET_ATOMIC, skill.RUN_COST_ATOMIC)

    def test_the_three_resources_are_the_documented_ones(self) -> None:
        self.assertEqual(
            sorted(skill.RESOURCES),
            ["brief", "market-cap", "stablecoins"],
        )
        self.assertEqual(skill.RESOURCES["brief"][0], "/api/x402/v1/brief")
        self.assertEqual(skill.RESOURCES["market-cap"][0], "/api/x402/v1/market-cap")
        self.assertEqual(skill.RESOURCES["stablecoins"][0], "/api/x402/v1/stablecoins")

    def test_the_composite_skill_costs_five_cents(self) -> None:
        verdict = skill.compute_verdict("SOL", payloads())
        self.assertEqual(verdict["runCostUsd"], "$0.05")


if __name__ == "__main__":
    unittest.main()
