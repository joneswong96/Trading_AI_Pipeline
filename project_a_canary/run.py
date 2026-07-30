r"""Execute one isolated CONTROLLED_CANARY vertical-slice run.

Drives the real current-branch deep pipeline in a fully isolated sandbox:

  canary LIQ envelope -> real HTTP ingress (loopback) -> canonical event ->
  durable Case -> LIQ_BASELINE job -> real read-only MCP capture from 9333 ->
  deterministic reviewer (no network) -> materialised Story State (capped B/WAIT)
  -> RENKO_E1 delta -> replay idempotency -> worker restart -> Case Console.

All evidence is written under %TEMP%\project-a-canary\<run_id>\ and is
CONTROLLED_CANARY / NOT_NATURAL_MARKET_EVIDENCE. Nothing is written to any live
database. Run with: python -m project_a_canary.run
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone

import httpx

from project_a.runtime import enforce_python_floor
from project_a_analysis.console import CaseConsole
from project_a_analysis.outcome_worker import OutcomeWorker
from project_a_analysis.store import AnalysisStore
from project_a_analysis.worker import AnalysisWorker, McpToolCapture
from project_a_capture_service.schemas import TOOL_NAME

from . import CANARY_LABELS
from .events import liq_touch_event, renko_e1_event
from .reviewer import DeterministicCanaryReviewer
from .runner import CanaryPaths, CanaryRunner, free_loopback_port, new_token


def _redact(value):
    if isinstance(value, dict):
        return {k: ("<redacted>" if "token" in k.lower() or "secret" in k.lower() else _redact(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def _post(url: str, payload: dict) -> dict:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    resp = httpx.post(url, content=body, headers={"content-type": "application/json"},
                      timeout=15, trust_env=False)
    return {"http_status": resp.status_code, "json": resp.json()}


def classify_tick(tick: dict) -> str | None:
    """Return a blocked-verdict for a non-completed worker tick, else None.

    A worker tick that captures/completes returns status COMPLETED. A capture
    integrity failure surfaces as a status dict (not an exception), so the
    verdict must inspect the dict — an ``ok`` tick that never completed is a
    CANARY_CAPTURE_BLOCKED, not a proven slice.
    """
    if tick.get("status") == "COMPLETED":
        return None
    if tick.get("failure_code") in {"CAPTURE_INTEGRITY_FAILURE", "CAPTURE_LEASE_LOST"}:
        return "CANARY_CAPTURE_BLOCKED"
    return "CANARY_PIPELINE_BLOCKED"


def _latest_job_failure(store, stage: str) -> dict | None:
    for job in store.inspect_jobs():
        if job["stage"] == stage and job["failure_code"]:
            history = store.job_status_history(job["job_id"])
            failed = [h for h in history if h["failure_code"]]
            return failed[-1] if failed else {"failure_code": job["failure_code"]}
    return None


def run(*, git_head: str) -> dict:
    enforce_python_floor(component="project_a_canary.run")
    now = datetime.now(timezone.utc)
    run_id = "canary-" + now.strftime("%Y%m%d-%H%M%S")
    paths = CanaryPaths.create(run_id)
    token = new_token()
    runner = CanaryRunner(paths=paths, token=token)
    evidence: dict = {"git_head": git_head, "started_at": now.isoformat(),
                      "canary_labels": list(CANARY_LABELS), "verdict": "PENDING"}
    try:
        capture_port = free_loopback_port()
        ingress_port = free_loopback_port()
        capture_child = runner.start_capture_service(capture_port)
        ingress_child = runner.start_ingress(ingress_port)
        evidence["children"] = [
            {"name": c.name, "pid": c.pid, "port": c.port, "db": c.db_path,
             "argv": " ".join(a for a in c.argv if "token" not in a.lower())}
            for c in runner.children
        ]

        ingress_url = f"http://127.0.0.1:{ingress_port}/canary/v1/producer-event"
        mcp_url = f"http://127.0.0.1:{capture_port}/mcp"
        capture = McpToolCapture(server_url=mcp_url, tool_name=TOOL_NAME, token=token,
                                 artifact_root=str(paths.mcp_evidence),
                                 expected_server_pid=capture_child.pid)
        reviewer = DeterministicCanaryReviewer()
        store = AnalysisStore(str(paths.canary_db))
        worker = AnalysisWorker(store=store, capture=capture, provider=reviewer,
                                worker_id="canary-worker")

        # C: LIQ ingress -> Case -> baseline job
        liq = liq_touch_event(run_id=run_id, now=now)
        evidence["liq_ingress"] = _post(ingress_url, liq)
        cases = store.active_cases(at=datetime.now(timezone.utc))
        evidence["case"] = _redact(cases[0]) if cases else None
        evidence["baseline_jobs"] = [
            {"job_id": j["job_id"], "stage": j["stage"], "status": j["status"]}
            for j in store.inspect_jobs() if j["stage"] == "LIQ_BASELINE"
        ]

        # D+E: real MCP capture + deterministic review -> Story State
        evidence["baseline_tick"] = _redact(worker.tick())
        story_id = cases[0]["story_id"]
        evidence["capability_status"] = store.capability_status()
        blocked = classify_tick(evidence["baseline_tick"])
        if blocked:
            evidence["verdict"] = blocked
            evidence["baseline_capture_failure"] = _latest_job_failure(store, "LIQ_BASELINE")
            return evidence  # preserve failure evidence; teardown runs in finally
        evidence["baseline_story_state"] = _redact(store.latest_story_state(story_id))

        # F: E1 incremental delta
        e1 = renko_e1_event(run_id=run_id, now=datetime.now(timezone.utc))
        evidence["e1_ingress"] = _post(ingress_url, e1)
        evidence["e1_projection"] = store.case_renko_projections(cases[0]["case_id"])
        evidence["e1_tick"] = _redact(worker.tick())
        blocked = classify_tick(evidence["e1_tick"])
        if blocked:
            evidence["verdict"] = blocked
            evidence["e1_capture_failure"] = _latest_job_failure(store, "E1_DELTA")
            return evidence

        # G: the same authenticated read-only service supplies one exact 5s
        # snapshot to every open hypothetical candidate. No external output or
        # model network is enabled in this controlled canary.
        outcome_worker = OutcomeWorker(
            store,
            url=mcp_url,
            token=token,
            expected_server_pid=capture_child.pid,
            enabled=True,
        )
        evidence["outcome_tick"] = _redact(asyncio.run(outcome_worker.tick()))
        evidence["hypothetical_candidates"] = _redact(
            store.outcomes.open_candidates()
        )

        # replay identical E1
        evidence["e1_replay"] = _post(ingress_url, e1)
        evidence["e1_projection_after_replay"] = store.case_renko_projections(cases[0]["case_id"])

        # H: restart worker against same canary DB
        restarted = AnalysisWorker(store=AnalysisStore(str(paths.canary_db)),
                                   capture=capture, provider=DeterministicCanaryReviewer(),
                                   worker_id="canary-worker-restarted")
        evidence["restart_tick"] = _redact(restarted.tick())
        evidence["audit_valid"] = store.audit()["chain_valid"]

        # I: read-only Case Console
        console = CaseConsole(store)
        evidence["console_health"] = _redact(console.health())
        evidence["console_cases"] = _redact(console.cases())
        with sqlite3.connect(paths.canary_db) as conn:
            evidence["durable_outputs"] = {
                "outputs": conn.execute(
                    "SELECT COUNT(*) FROM project_a_durable_outputs"
                ).fetchone()[0],
                "pending_destinations": conn.execute(
                    "SELECT COUNT(*) FROM project_a_durable_output_destinations "
                    "WHERE status='PENDING'"
                ).fetchone()[0],
            }
            evidence["outcome_candidates"] = [
                {
                    "candidate_id": row[0],
                    "status": row[1],
                    "direction": row[2],
                    "entry_time": row[3],
                    "expiry_time": row[4],
                }
                for row in conn.execute(
                    "SELECT candidate_id,status,direction,entry_time,expiry_time "
                    "FROM project_a_hypothetical_candidates ORDER BY candidate_id"
                )
            ]

        evidence["reviewer_network_calls"] = reviewer.network_calls
        evidence["verdict"] = "VERTICAL_SLICE_PROVEN"
    except Exception as exc:  # capture/pipeline failure -> preserve exact evidence
        evidence["error"] = {"type": type(exc).__name__, "detail": str(exc)[:600]}
        code = getattr(exc, "code", None)
        evidence["verdict"] = "CANARY_CAPTURE_BLOCKED" if code else "CANARY_PIPELINE_BLOCKED"
        if code:
            evidence["capture_failure_code"] = code
    finally:
        evidence["teardown"] = runner.teardown()
        runner.write_evidence_index(evidence)
    return evidence


def main() -> int:
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    evidence = run(git_head=head)
    print(json.dumps({"verdict": evidence["verdict"], "run_id": evidence.get("children"),
                      "evidence_index": str(evidence.get("teardown"))}, default=str))
    return 0 if evidence["verdict"] == "VERTICAL_SLICE_PROVEN" else 2


if __name__ == "__main__":
    raise SystemExit(main())
