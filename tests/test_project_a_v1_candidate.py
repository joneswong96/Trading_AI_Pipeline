import json
import unittest
from decimal import Decimal
from pathlib import Path
from project_a_v1_candidate.analysis import e1_increment, full_baseline, telegram_estimate
from project_a_v1_candidate.dual_evidence import overlapping_field_report, validate_bundle
from project_a_v1_candidate.simulation import render_simulation
from project_a_v1_candidate.review_contract import DEFECT_TRACE, SETUP_RECOMMENDATIONS, assess_baseline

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
        self.assertIn(
            "LONG WIN%: 68%",
            telegram_estimate(
                confidence=Decimal("0.68"),
                decision="WAIT",
                supporting="fresh evidence",
                opposing="E1 only",
                direction="LONG",
            ),
        )

    def test_wrong_target_or_secret_fails_closed(self):
        invalid = bundle()
        invalid["mcp_9222"]["targets"] = invalid["mcp_9222"]["targets"][:1]
        with self.assertRaisesRegex(ValueError, "DXY 15m"):
            validate_bundle(invalid)
        invalid = bundle()
        invalid["mcp_9222"]["token"] = "do-not-persist"
        with self.assertRaisesRegex(ValueError, "credential"):
            validate_bundle(invalid)

    def test_overlap_is_explicit_and_never_a_fallback(self):
        report = overlapping_field_report(bundle())
        self.assertEqual([row["status"] for row in report], ["MATCH", "MATCH", "MATCH"])
        self.assertEqual(report[0]["field"], "last_price")
        invalid = bundle()
        invalid["mcp_9222"]["targets"][0]["fields"]["last_price"] = "3400.49"
        self.assertEqual(overlapping_field_report(invalid)[0]["status"], "CONFLICT")

    def test_baseline_simulation_is_nonpersistent_and_marks_fixture_gaps(self):
        event = json.loads((Path(__file__).parents[1] / "fixtures/project_a/section2_producer_events_v1.json").read_text())["events"][0]
        result = render_simulation(bundle(), event)
        self.assertTrue(result["simulation"])
        self.assertEqual(result["full_baseline"]["product_decision"], "WATCH — ENTRY NOT YET PERMITTED")
        self.assertIn("WAITING FOR E1", result["telegram_preview"])
        self.assertTrue(any(item["status"] == "UNAVAILABLE" for item in result["unavailable"]))

    def test_evidence_incomplete_is_not_silently_watch(self):
        assessment = assess_baseline(identity_coherent=False, pixels_safe=False, mcp_complete=False,
                                     required_fields_complete=False, conflicts=False)
        self.assertEqual(assessment["evidence_status"], "EVIDENCE_INVALID")
        self.assertEqual(assessment["entry_permission"], "NOT_PERMITTED")
        self.assertEqual(assessment["e1_gate"], "NOT_APPLICABLE")
        self.assertNotIn("E1_REQUIRED", assessment.values())
        self.assertNotIn("IGNORE", SETUP_RECOMMENDATIONS)
        self.assertEqual(len(DEFECT_TRACE), 20)
