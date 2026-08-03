"""Authenticated isolated LIQ → Renko E1 acceptance path.

This is deliberately a manual-only local simulation.  It accepts no database
argument and creates a fresh SQLite file below the operating system temp root.
It does not start a listener, call a provider, capture browser evidence, or
dispatch any external output.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from project_a.case_database import ACTIVE_CASE_DATABASE, require_case_database
from project_a_ingress.app import CASE_INGRESS_PATH, create_case_ingress
from project_a_analysis.store import AnalysisStore
from project_a_canary.events import liq_touch_event, renko_e1_event

from . import SIMULATION_LABEL


class ManualSimulationIsolationError(RuntimeError):
    """Raised before a manual acceptance path can touch a non-temp target."""


def _temp_database() -> Path:
    root = Path(tempfile.mkdtemp(prefix="project-a-manual-codex-"))
    path = (root / "manual_codex_simulation_case.db").resolve()
    temp = Path(tempfile.gettempdir()).resolve()
    try:
        path.relative_to(temp)
    except ValueError as exc:  # pragma: no cover - defensive OS invariant
        raise ManualSimulationIsolationError("simulation database must be under OS temp") from exc
    if path == ACTIVE_CASE_DATABASE or require_case_database(path, surface="manual_codex_simulation") == ACTIVE_CASE_DATABASE:
        raise ManualSimulationIsolationError("simulation refuses active Project A Case database")
    return path


async def _post(app, token: str, document: dict) -> dict:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://manual.invalid") as client:
        response = await client.post(CASE_INGRESS_PATH, headers={"Authorization": "Bearer " + token},
                                     content=json.dumps(document, separators=(",", ":")).encode())
    if response.status_code not in {200, 201, 202}:
        raise RuntimeError(f"isolated ingress rejected simulated producer event: {response.status_code}")
    return response.json()


def run() -> dict[str, object]:
    """Run one narrow, authenticated and provider-free E1 projection proof."""
    database = _temp_database()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    run_id = "manual-codex-simulation"
    token = "manual-codex-token-not-a-runtime-secret"
    # create_case_ingress rejects active DBs; AnalysisStore constructs the managed
    # schema before receipts so the existing real projection path is exercised.
    app = create_case_ingress(enabled=True, database_path=database, bearer_token=token, campaign_id=None)
    store = AnalysisStore(database, now=now)
    try:
        liq = liq_touch_event(run_id=run_id, now=now)
        e1 = renko_e1_event(run_id=run_id, now=now + timedelta(seconds=10))
        liq_response = asyncio.run(_post(app, token, liq))
        e1_response = asyncio.run(_post(app, token, e1))
        duplicate_response = asyncio.run(_post(app, token, e1))
        case = store.active_cases(at=now)[0]
        projections = store.case_renko_projections(case["case_id"])
        jobs = [job for job in store.inspect_jobs() if job["stage"] == "E1_DELTA"]
        conn = store.database.connect()
        try:
            observation_count = conn.execute("SELECT COUNT(*) FROM project_a_renko_observations").fetchone()[0]
        finally:
            conn.close()
        if observation_count != 1 or len(projections) != 1 or projections[0]["e1_count"] != 1 or len(jobs) != 1 or jobs[0]["status"] != "PENDING_CAPTURE":
            raise RuntimeError("manual E1 acceptance invariant failed")
        if not duplicate_response.get("deduped"):
            raise RuntimeError("manual E1 duplicate was not idempotent")
        return {
            "label": SIMULATION_LABEL, "database": str(database), "provider_called": False,
            "outputs_dispatched": False, "liq": {"accepted": liq_response.get("accepted")},
            "e1": {"accepted": e1_response.get("accepted"), "observation_count": observation_count,
                   "projection_count": len(projections), "e1_count": projections[0]["e1_count"],
                   "job_id": jobs[0]["job_id"], "job_status": jobs[0]["status"]},
            "duplicate": {"deduped": duplicate_response.get("deduped")},
        }
    finally:
        token = ""


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    print(json.dumps(run(), sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
