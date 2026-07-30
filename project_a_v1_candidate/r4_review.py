"""Read-only review of the named pre-credential R4 capture package."""
from __future__ import annotations
import hashlib, json, sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from .review_contract import DEFECT_TRACE, assess_baseline

ROOT = Path(__file__).parents[1]
CASE_ID = "case_bd488477de44fd44a0093d392949c5b1"
CAPTURE_ID = "capture_4d5ff2eb06c6098a5998fb0bc05fb58f"

def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

def render_r4_review() -> dict[str, Any]:
    db = (ROOT / "storage/project_a_case.db").resolve()
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    row = con.execute("select manifest_json,manifest_sha256,structured_evidence_json,image_manifest_json,completed_at from project_a_analysis_captures where capture_id=?", (CAPTURE_ID,)).fetchone()
    baseline = con.execute("select liquidity_facts_json,baseline_job_id from project_a_case_baselines where case_id=?", (CASE_ID,)).fetchone()
    con.close()
    if not row or not baseline:
        raise ValueError("R4_CAPTURE_OR_CASE_NOT_FOUND")
    manifest, structured, images, liq = map(json.loads, (row[0], row[2], row[3], baseline[0]))
    image_inventory = []
    for image in images:
        path = Path(image["path"])
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        image_inventory.append({"evidence_id": image["evidence_id"], "filename": path.name,
                                "sha256": image["sha256"], "hash_verified": digest == image["sha256"],
                                "exists": path.exists()})
    screenshots = structured["screenshot_results"]
    coverage = [{"evidence_id": item["request_id"], "role": item["source"]["role"],
                 "panes": len(item["source"]["timeframes"]), "timeframes": item["source"]["timeframes"],
                 "layout_id": item["source"]["layout_id"], "target_id": item["source"]["target_id"]}
                for item in screenshots]
    reads = structured["structured_read_results"]
    current = next(r["fields"] for r in reads if r.get("request_id") == "read_9333_xau_current")
    event_at, captured_at = _utc(liq["source_bar_time"]), _utc(manifest["captured_at"])
    quote_at = _utc(current["source_time"])
    level_gap = current["distance_to_level"]
    identity_coherent = abs(level_gap) <= max(current["atr"] * 2, current["spread"] * 3)
    review = assess_baseline(identity_coherent=identity_coherent, pixels_safe=False,
                             mcp_complete=False, required_fields_complete=False, conflicts=False)
    field_status = []
    for read in reads:
        if read.get("status") == "UNAVAILABLE":
            field_status.append({"request_id": read["request_id"], "status": "UNAVAILABLE", "reason": read.get("reason")})
        else:
            for key, value in read["fields"].items():
                field_status.append({"request_id": read["request_id"], "field": key,
                                     "status": "UNAVAILABLE" if value is None else "PRESENT"})
    return {
        "schema": "project_a.r4_reviewer_simulation/1.0", "simulation": True,
        "disclaimer": "Read-only review of immutable pre-credential R4 evidence; no provider or runtime write.",
        "case": {"case_id": CASE_ID, "liquidity": liq, "baseline_job_id": baseline[1]},
        "capture": {"capture_id": CAPTURE_ID, "completed_at": row[4], "manifest_sha256": row[1],
                    "plan_version": manifest["capture_plan_version"], "plan_sha256": manifest["capture_plan_sha256"],
                    "immutable_manifest_sha256": manifest["immutable_evidence_manifest_sha256"]},
        "images": image_inventory, "coverage": coverage, "pane_count": sum(x["panes"] for x in coverage),
        "structured_reads": reads, "field_status": field_status,
        "time_alignment": {"event_at": liq["source_bar_time"], "captured_at": manifest["captured_at"],
                           "capture_after_event_seconds": (captured_at-event_at).total_seconds(),
                           "quote_source_time": current["source_time"], "quote_after_event_seconds": (quote_at-event_at).total_seconds(),
                           "level_price": liq["level_price"], "quote_price": current["ask"],
                           "level_to_quote_gap": level_gap, "identity_coherent": identity_coherent},
        "capture_safety": {"status": "NOT_PROVEN", "credential_surface_proven": False, "manual_review": "No settings panel observed; alert-log panel is visible in xau_htf artifact. Do not use this capture format after credentials exist."},
        "runtime_capability": {"historical_r4": "9333 capture completed; 9222 was not part of the historical R4 contract", "current_v1_9222": "UNAVAILABLE", "reason": "SOURCE_PORT_NOT_AUTHORIZED"},
        "review": review,
        "defect_trace": {key: {"status": value[0], "source_evidence": value[1], "remedy": value[2]}
                         for key, value in DEFECT_TRACE.items()},
        "market_analysis": {"status": "NOT_ISSUED", "market_story": "NOT ISSUED: event-level and capture-level price identity are discontinuous.",
                            "expansion": "UNAVAILABLE_FOR_LIQ_REVIEW", "reaction": "UNAVAILABLE_FOR_LIQ_REVIEW",
                            "reason_codes": review["evidence_reason_codes"], "e1_delta_required": []},
        "telegram_preview": f"SIMULATION | {CASE_ID}\nTechnical Evidence Invalid\nXAUUSD recorded LIQ level {liq['level_price']} ({liq['side']}) at {liq['source_bar_time']}\nCase action: {review['case_action']}\nReason: {', '.join(review['evidence_reason_codes'])}\nNo market analysis or E1 wait state issued.",
    }

if __name__ == "__main__":
    print(json.dumps(render_r4_review(), indent=2, sort_keys=True))
