"""Read-only Case Console for Project A operators / AI Son.

The Console never starts a service, mutates a Case, closes a Story, calls a
provider, or writes an output. It only reads durable local state and renders it
deterministically. Jones closure remains the sole closing authority and lives in
``project_a_analysis.cli decision`` — it is displayed here, never invoked.

Health is classified HEALTHY / DEGRADED / BLOCKED / UNKNOWN. Optional future
1m numeric context is reported as evidence metadata and does not degrade the
current Case path.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from typing import Any

from project_a.case_database import ACTIVE_CASE_DATABASE, require_case_database
from project_a.runtime import enforce_python_floor, python_runtime_status

from .store import AnalysisStore, utc_z


HEARTBEAT_STALE_SECONDS = 120
_SEVERITY = {"HEALTHY": 0, "UNKNOWN": 1, "DEGRADED": 2, "BLOCKED": 3}
# Field-name substrings that must never be emitted (defence-in-depth; the store
# reads never select these, but the Console redacts anyway).
_SECRET_HINTS = ("token", "secret", "password", "api_key", "apikey", "credential", "authorization")


def _worst(*states: str) -> str:
    ranked = [state for state in states if state in _SEVERITY]
    if not ranked:
        return "UNKNOWN"
    return max(ranked, key=lambda state: _SEVERITY[state])


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ("<redacted>" if any(hint in key.lower() for hint in _SECRET_HINTS) else _redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _age_seconds(now: datetime, timestamp: str | None) -> float | None:
    if not timestamp:
        return None
    moment = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return max(0.0, (now.astimezone(timezone.utc) - moment).total_seconds())


class CaseConsole:
    def __init__(self, store: AnalysisStore, *, now: datetime | None = None):
        self.store = store
        self.now = now or datetime.now(timezone.utc)

    # ---- health -----------------------------------------------------------
    def health(self) -> dict[str, Any]:
        runtime = python_runtime_status()
        python_component = {**runtime, "health": "HEALTHY" if runtime["supported"] else "BLOCKED"}

        workers = self.store.health()
        heartbeats = [
            {"worker_id": w["worker_id"], "provider_enabled": bool(w["provider_enabled"]),
             "last_heartbeat_at": w["last_heartbeat_at"], "last_error_code": w["last_error_code"],
             "age_seconds": _age_seconds(self.now, w["last_heartbeat_at"])}
            for w in workers
        ]
        freshest = min((h["age_seconds"] for h in heartbeats if h["age_seconds"] is not None), default=None)
        if freshest is None:
            worker_health = "UNKNOWN"      # no worker has ever checked in
        elif freshest > HEARTBEAT_STALE_SECONDS:
            worker_health = "BLOCKED"      # a worker existed but its heartbeat is stale
        else:
            worker_health = "HEALTHY"
        provider_enabled = any(h["provider_enabled"] for h in heartbeats)

        capability = self.store.capability_status()
        capability_component = {
            **capability,
            "health": "DEGRADED" if capability["degraded"] else "HEALTHY",
        }

        counters = self.store.quarantine_counters(at=self.now)
        sweep_missing = counters["last_successful_sweep_at"] is None and counters["pending_reorder"] > 0
        sweep_failed = counters["last_sweep_failure_at"] is not None
        quarantine_health = "DEGRADED" if (sweep_failed or sweep_missing) else "HEALTHY"

        jobs = self.store.inspect_jobs()
        by_status: dict[str, int] = {}
        for job in jobs:
            by_status[job["status"]] = by_status.get(job["status"], 0) + 1
        technical_failures = by_status.get("TECHNICAL_FAILURE", 0)
        capture_retry = {
            "technical_failures": technical_failures,
            "health": "DEGRADED" if technical_failures else "HEALTHY",
        }

        memory_failures = [
            m for m in self.store.story_memory_health() if m["status"] != "OK"
        ]
        story_memory_component = {
            "failures": len(memory_failures),
            "health": "DEGRADED" if memory_failures else "HEALTHY",
        }

        audit = self.store.audit(limit=1)
        audit_component = {
            "chain_valid": audit["chain_valid"], "record_count": audit["record_count"],
            "health": "HEALTHY" if audit["chain_valid"] else "BLOCKED",
        }

        provider_component = {
            "enabled": provider_enabled,
            # provider disabled by policy is expected, not an error
            "policy": "APPROVAL_GATED_DISABLED_BY_DEFAULT",
            "health": "HEALTHY",
        }
        trading_boundaries = {
            "writer_enabled": False, "broker_enabled": False, "order_enabled": False,
            "mt5_connection": False, "note": "sealed by schema CHECK constraints; disabled is required",
            "health": "HEALTHY",
        }

        overall = _worst(
            python_component["health"], worker_health, capability_component["health"],
            quarantine_health, capture_retry["health"], story_memory_component["health"],
            audit_component["health"], provider_component["health"], trading_boundaries["health"],
        )
        return {
            "overall": overall,
            "observed_at": utc_z(self.now),
            "python_runtime": python_component,
            "database_schema": {"status": "MANAGED", "health": "HEALTHY"},
            "worker": {"heartbeats": heartbeats, "freshest_age_seconds": freshest,
                       "stale_threshold_seconds": HEARTBEAT_STALE_SECONDS, "health": worker_health},
            "provider": provider_component,
            "trading_boundaries": trading_boundaries,
            "capability_1m": capability_component,
            "quarantine": {**counters, "health": quarantine_health},
            "capture_retry": capture_retry,
            "story_memory": story_memory_component,
            "jobs": {**by_status, "health": capture_retry["health"]},
            "audit": audit_component,
            "cases": {"open": len(self.store.active_cases(at=self.now))},
        }

    # ---- cases ------------------------------------------------------------
    def _baseline_reconstruction(self, case_id: str) -> dict[str, Any] | None:
        baseline = self.store.immutable_baseline(case_id)
        if baseline is None:
            return None
        job = next((item for item in self.store.inspect_jobs()
                    if item["job_id"] == baseline["baseline_job_id"]), None)
        if job is None:
            return {
                "status": "MISSING_JOB",
                "baseline_job_id": baseline["baseline_job_id"],
                "grade": "B", "entry_gate": "E1_REQUIRED", "entry_decision": "WAIT",
                "source": "DETERMINISTIC_BASELINE_GATE_NO_PROVIDER",
            }
        capture = self.store.capture_for_job(job["job_id"])
        if capture is None:
            return {
                "status": job["status"],
                "baseline_job_id": job["job_id"],
                "analysis_id": job["analysis_id"],
                "grade": "B", "entry_gate": "E1_REQUIRED", "entry_decision": "WAIT",
                "source": "DETERMINISTIC_BASELINE_GATE_NO_PROVIDER",
            }
        manifest = json.loads(capture["manifest_json"])
        numeric = manifest.get("numeric_evidence_freshness", manifest.get("evidence_freshness"))
        visual = manifest.get("visual_evidence_freshness", "UNVERIFIED")
        quality = "MIXED" if (manifest.get("status") == "COMPLETED" and numeric == "FRESH"
                               and visual == "UNVERIFIED" and manifest.get("structured_reads_complete") is True
                               and manifest.get("screenshots_complete") is True) else "INCOMPLETE"
        return {
            "status": job["status"],
            "analysis_id": job["analysis_id"],
            "baseline_job_id": job["job_id"],
            "capture_id": capture["capture_id"],
            "capture_manifest_sha256": capture["manifest_sha256"],
            "captured_at": capture["completed_at"],
            "capture_plan_version": manifest.get("capture_plan_version"),
            "evidence_quality": quality,
            "numeric_evidence_freshness": numeric,
            "visual_evidence_freshness": visual,
            "grade": "B", "entry_gate": "E1_REQUIRED", "entry_decision": "WAIT",
            "source": "DETERMINISTIC_BASELINE_GATE_NO_PROVIDER",
        }

    def cases(self, *, limit: int = 200) -> list[dict[str, Any]]:
        rows = self.store.active_cases(at=self.now)[:limit]
        result = []
        for case in rows:
            history = self.store.case_event_history(case["case_id"])
            initial = next((h for h in history if h["event_kind"] == "INITIAL_LIQ"), None)
            touch = max((h["touch_count"] for h in history), default=None)
            state = self.store.latest_story_state(case["story_id"])
            projections = self.store.case_renko_projections(case["case_id"])
            baseline = self._baseline_reconstruction(case["case_id"])
            e1_count = max((p["e1_count"] for p in projections if p["event_name"] == "RENKO_E1"), default=0)
            result.append({
                "case_id": case["case_id"], "story_id": case["story_id"],
                "level_id": case["level_id"], "level_version": case["level_version"],
                "generation": case["generation"],
                "liq_source_bar_time": initial["source_bar_time"] if initial else None,
                "touch_count": touch, "case_version": case["case_version"],
                "e1_count": e1_count,
                "status": case["effective_status"],
                "latest_grade": ((state or {}).get("latest_grade", {}).get("grade") if state
                                  else None) or (baseline or {}).get("grade"),
                "latest_entry_decision": ((state or {}).get("latest_grade", {}).get("entry_decision") if state
                                           else None) or (baseline or {}).get("entry_decision"),
                "evidence_status": "DEGRADED_EVIDENCE" if self.store.capability_status()["degraded"] else "COMPLETE_EVIDENCE",
                "closed_by_jones": (state or {}).get("closed_by_jones", False) if state else False,
                "last_update": (state or {}).get("recorded_at") if state else None,
            })
        return result

    def case(self, case_id: str) -> dict[str, Any]:
        case = self.store.case_by_id(case_id)
        if case is None:
            raise KeyError(case_id)
        story_id = case["story_id"]
        state = self.store.latest_story_state(story_id)
        capability = self.store.capability_status()
        return {
            "case": case,
            "supersession": {
                "effective_status": case["effective_status"],
                "successor_case_id": case["superseded_by_case_id"],
                "superseded_at": case["superseded_at"],
                "note": "SUPERSEDED stops future E1 projection; it is not a Jones closure.",
            },
            "immutable_baseline": self.store.immutable_baseline(case_id),
            "baseline_reconstruction": self._baseline_reconstruction(case_id),
            "liq_retouch_history": self.store.case_event_history(case_id),
            "renko_projections": self.store.case_renko_projections(case_id),
            "latest_story_state": state,
            "capability_gate": {
                "evidence_status": "DEGRADED_EVIDENCE" if capability["degraded"] else "COMPLETE_EVIDENCE",
                "missing_capabilities": capability["missing_capabilities"],
                "pending_source": capability["pending_source"],
            },
            "story_memory_health": self.store.story_memory_health(story_id),
            "jones_closure": {
                "closed_by_jones": (state or {}).get("closed_by_jones", False) if state else False,
                "decision": (state or {}).get("decision") if state else None,
                "closing_authority": "JONES_ENTERED_OR_SKIPPED_ONLY",
                "note": "elapsed time, quarantine orphaning, degraded evidence, technical "
                        "failure, and E2/MAIN/FIRE/RESET can never close a Case",
            },
        }

    def quarantine(self, *, limit: int = 100) -> dict[str, Any]:
        return {
            "counters": self.store.quarantine_counters(at=self.now),
            "observations": self.store.quarantine_observations(at=self.now, limit=limit),
        }

    def jobs(self, *, status: str | None = None, stage: str | None = None,
             case_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        rows = self.store.inspect_jobs(status)
        result = []
        for job in rows:
            if stage and job["stage"] != stage:
                continue
            if case_id:
                context = json.loads(job["request_context_json"])
                if context.get("case_id") != case_id:
                    continue
            result.append({
                "job_id": job["job_id"], "analysis_id": job["analysis_id"],
                "story_id": job["story_id"], "stage": job["stage"], "e1_count": job["e1_count"],
                "status": job["status"], "failure_code": job["failure_code"],
                "capture_scope": job["capture_scope"],
                "provider_attempts": self.store.provider_attempts(job["job_id"]),
                "status_history": self.store.job_status_history(job["job_id"]),
            })
            if len(result) >= limit:
                break
        return result

    def audit(self, *, limit: int = 50) -> dict[str, Any]:
        report = self.store.audit(limit=limit)
        first_invalid = None
        if not report["chain_valid"]:
            first_invalid = report["record_count"]
        return {"chain_valid": report["chain_valid"], "record_count": report["record_count"],
                "first_invalid_index": first_invalid, "records": report["records"]}


def _render_text(command: str, payload: Any) -> str:
    if command == "health":
        lines = [f"OVERALL: {payload['overall']}  ({payload['observed_at']})"]
        for key in ("python_runtime", "worker", "provider", "trading_boundaries", "capability_1m",
                    "quarantine", "capture_retry", "story_memory", "audit"):
            component = payload[key]
            lines.append(f"  {key}: {component.get('health', '?')}")
        lines.append(f"  cases open: {payload['cases']['open']}")
        return "\n".join(lines)
    if command == "cases":
        lines = [f"{c['case_id']}  gen{c['generation']}  e1={c['e1_count']}  "
                 f"grade={c['latest_grade']}  entry={c['latest_entry_decision']}  "
                 f"closed_by_jones={c['closed_by_jones']}" for c in payload]
        return "\n".join(lines) if lines else "(no open cases)"
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only Project A Case Console")
    import os
    parser.add_argument("--db", default=os.getenv("PROJECT_A_DB", str(ACTIVE_CASE_DATABASE)))
    parser.add_argument("--format", choices=("json", "text"), default="json")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("health")
    cases = commands.add_parser("cases")
    cases.add_argument("--limit", type=int, default=200)
    case = commands.add_parser("case")
    case.add_argument("--case-id", required=True)
    quarantine = commands.add_parser("quarantine")
    quarantine.add_argument("--limit", type=int, default=100)
    jobs = commands.add_parser("jobs")
    jobs.add_argument("--status", choices=(
        "PENDING_CAPTURE", "CAPTURED", "CLAIMED", "COMPLETED", "TECHNICAL_FAILURE"))
    jobs.add_argument("--stage", choices=("LIQ_BASELINE", "E1_DELTA"))
    jobs.add_argument("--case-id")
    jobs.add_argument("--limit", type=int, default=200)
    audit = commands.add_parser("audit")
    audit.add_argument("--limit", type=int, default=50)
    return parser


def main(argv=None) -> int:
    enforce_python_floor(component="project_a_analysis.console")
    args = _parser().parse_args(argv)
    args.db = str(require_case_database(args.db, surface="project_a_analysis.console"))
    console = CaseConsole(AnalysisStore(args.db))
    try:
        if args.command == "health":
            payload: Any = console.health()
        elif args.command == "cases":
            payload = console.cases(limit=args.limit)
        elif args.command == "case":
            payload = console.case(args.case_id)
        elif args.command == "quarantine":
            payload = console.quarantine(limit=args.limit)
        elif args.command == "jobs":
            payload = console.jobs(status=args.status, stage=args.stage,
                                   case_id=args.case_id, limit=args.limit)
        else:
            payload = console.audit(limit=args.limit)
    except KeyError as exc:
        print(json.dumps({"error": "NOT_FOUND", "detail": str(exc)}, ensure_ascii=False))
        return 3
    payload = _redact(payload)
    if args.format == "text":
        print(_render_text(args.command, payload))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
