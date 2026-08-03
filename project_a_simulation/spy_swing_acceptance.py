"""Manual non-XAU disabled-profile shadow acceptance; temp SQLite only."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone

from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter
from project_a.market_profiles import AMEX_SPY_SHADOW_SWING_V1
from project_a_analysis.position_store import PositionStore
from project_a_canary.events import liq_touch_event

from . import SIMULATION_LABEL
from .e1_acceptance import _temp_database


def _raw(document: dict) -> bytes:
    return json.dumps(document, separators=(",", ":"), sort_keys=True).encode()


def _count(database, table: str) -> int:
    with sqlite3.connect(database) as conn:
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] if exists else 0


def run() -> dict[str, object]:
    """Record one pinned disabled SPY LIQ alert, then prove Position V2 only."""
    database = _temp_database()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    event = liq_touch_event(run_id="manual-codex-spy-swing", now=now)
    event.update({
        "event_id": "manual-codex-spy-swing-liq-1", "symbol": "SPY", "feed": "AMEX",
        "anchor_timeframe": "1H", "market_profile_id": AMEX_SPY_SHADOW_SWING_V1.profile_id,
        "market_profile_sha256": AMEX_SPY_SHADOW_SWING_V1.canonical_sha256,
    })
    adapter = ProjectARawProducerAdapter(ProjectAConfig(database_path=database), clock=lambda: now)
    first = adapter.receive(_raw(event))
    duplicate = adapter.receive(_raw(event))
    if not (first.accepted and first.telemetry_status == "DISABLED_PROFILE_SHADOW_RECORDED" and duplicate.deduped):
        raise RuntimeError("disabled SPY shadow alert acceptance invariant failed")
    positions = PositionStore(database)
    candidate_id = positions.create_candidate(
        profile=AMEX_SPY_SHADOW_SWING_V1, idempotency_key="manual-codex-spy-position-1",
        direction="LONG", entry_price=600.00, stop_price=590.00,
        origin="CODEX_SIMULATION", at=now,
    )
    positions.close(candidate_id, reason="CODEX_SIMULATION", actor="CODEX_SIMULATION",
                    provenance=SIMULATION_LABEL, idempotency_key="manual-codex-spy-close-1", at=now)
    positions.close(candidate_id, reason="CODEX_SIMULATION", actor="CODEX_SIMULATION",
                    provenance=SIMULATION_LABEL, idempotency_key="manual-codex-spy-close-1", at=now)
    counts = {name: _count(database, name) for name in (
        "project_a_shadow_alert_identity_v2_events", "project_a_cases",
        "project_a_liq_research_requests", "project_a_analysis_captures",
        "project_a_durable_outputs", "project_a_position_v2_candidates",
        "project_a_position_v2_close_evidence",
    )}
    if any(counts[name] for name in ("project_a_cases", "project_a_liq_research_requests", "project_a_analysis_captures", "project_a_durable_outputs")):
        raise RuntimeError("disabled profile leaked into XAU case/research/capture/output")
    with sqlite3.connect(database) as conn:
        row = conn.execute("SELECT target_price,expiry_time,status,origin FROM project_a_position_v2_candidates WHERE candidate_id=?", (candidate_id,)).fetchone()
    if row != (None, None, "CLOSED", "CODEX_SIMULATION") or counts["project_a_position_v2_close_evidence"] != 1:
        raise RuntimeError("Position V2 simulation lifecycle invariant failed")
    return {"label": SIMULATION_LABEL, "acceptance": "SPY_SWING_DISABLED_SHADOW_ONLY",
            "database": str(database), "market_analysis": False, "live_mcp": False,
            "screenshots": False, "provider_called": False, "outputs_dispatched": False,
            "alert": {"accepted": first.accepted, "deduped_replay": duplicate.deduped,
                      "profile_id": AMEX_SPY_SHADOW_SWING_V1.profile_id},
            "position": {"candidate_id": candidate_id, "direction": "LONG", "target_price": None,
                         "expiry_time": None, "origin": "CODEX_SIMULATION", "status": "CLOSED",
                         "close_reason": "CODEX_SIMULATION", "close_idempotent": True},
            "evidence_counts": counts}


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    print(json.dumps(run(), sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
