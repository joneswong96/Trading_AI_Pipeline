import json
import unittest
from decimal import Decimal
from pathlib import Path
from project_a_v1_candidate.analysis import e1_increment, full_baseline, telegram_estimate
from project_a_v1_candidate.dual_evidence import validate_bundle

def bundle():
    return json.loads((Path(__file__).parents[1] / "fixtures/project_a/dual_evidence_v1.json").read_text())

class CandidateVerticalSliceTests(unittest.TestCase):
    def test_fixture_vertical_slice_binds_two_sources_and_e1_metrics(self):
        baseline = full_baseline(bundle())
        self.assertEqual(baseline["product_decision"], "WATCH — ENTRY NOT YET PERMITTED")
        e1 = {"event": "RENKO_E1", "event_id": "fixture-renko-e1-1", "source_bar_time": "2026-07-20T01:02:15Z", "signal_price": "3400.40"}
        delta = e1_increment(baseline, e1, bundle())
        self.assertEqual(delta["elapsed_seconds"], "15.0")
        self.assertEqual(delta["price_delta"], "-0.10")
        self.assertEqual(delta["speed_per_second"], str(Decimal("-0.10") / Decimal("15.0")))
        self.assertIn("Buy Win%: 68%", telegram_estimate(confidence=Decimal("0.68"), decision="WAIT", supporting="fresh evidence", opposing="E1 only"))

    def test_wrong_target_or_secret_fails_closed(self):
        invalid = bundle()
        invalid["mcp_9222"]["target"]["timeframe"] = "5m"
        with self.assertRaisesRegex(ValueError, "DXY 1m"):
            validate_bundle(invalid)
        invalid = bundle()
        invalid["mcp_9222"]["token"] = "do-not-persist"
        with self.assertRaisesRegex(ValueError, "credential"):
            validate_bundle(invalid)
