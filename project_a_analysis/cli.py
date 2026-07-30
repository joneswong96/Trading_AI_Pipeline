"""Local, secret-free operator inspection for Project A analysis."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

from project_a.case_database import ACTIVE_CASE_DATABASE, require_case_database
from project_a.runtime import enforce_python_floor

from .provider import OpenAIProviderConfig, request_manifest_sha256
from .store import (
    AnalysisStore, OWNER_CAPTURE_RECOVERY_CONFIRMATION, OWNER_FINAL_CAPTURE_DIAGNOSTIC_CONFIRMATION,
    OWNER_REPEAT_CAPTURE_RECOVERY_CONFIRMATION,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.getenv("PROJECT_A_DB", str(ACTIVE_CASE_DATABASE)))
    commands = parser.add_subparsers(dest="command", required=True)
    jobs = commands.add_parser("jobs")
    jobs.add_argument("--status", choices=(
        "PENDING_CAPTURE", "CAPTURED", "CLAIMED", "COMPLETED", "TECHNICAL_FAILURE"))
    commands.add_parser("active-story")
    commands.add_parser("health")
    audit = commands.add_parser("audit")
    audit.add_argument("--limit", type=int, default=50)
    request = commands.add_parser("request-manifest")
    request.add_argument("--job-id", required=True)
    decision = commands.add_parser("decision")
    decision.add_argument("--story-id", required=True)
    decision.add_argument("--value", required=True, choices=("ENTERED", "SKIPPED"))
    recovery = commands.add_parser("recover-capture")
    recovery.add_argument("--job-id", required=True)
    recovery.add_argument("--actor", required=True, choices=("JONES",))
    recovery.add_argument("--confirmation", required=True,
                           choices=(OWNER_CAPTURE_RECOVERY_CONFIRMATION,))
    repeat = commands.add_parser("recover-capture-repeat")
    repeat.add_argument("--job-id", required=True)
    repeat.add_argument("--actor", required=True, choices=("JONES",))
    repeat.add_argument("--confirmation", required=True,
                        choices=(OWNER_REPEAT_CAPTURE_RECOVERY_CONFIRMATION,))
    final_diagnostic = commands.add_parser("recover-capture-final-diagnostic")
    final_diagnostic.add_argument("--job-id", required=True)
    final_diagnostic.add_argument("--actor", required=True, choices=("JONES",))
    final_diagnostic.add_argument("--confirmation", required=True,
                                  choices=(OWNER_FINAL_CAPTURE_DIAGNOSTIC_CONFIRMATION,))
    return parser


def main(argv=None) -> int:
    enforce_python_floor(component="project_a_analysis.cli")
    args = _parser().parse_args(argv)
    args.db = str(require_case_database(args.db, surface="project_a_analysis.cli"))
    store = AnalysisStore(args.db)
    if args.command == "jobs":
        value = store.inspect_jobs(args.status)
    elif args.command == "active-story":
        value = store.active_story()
    elif args.command == "health":
        value = store.health()
    elif args.command == "audit":
        value = store.audit(limit=args.limit)
    elif args.command == "request-manifest":
        job, evidence = store.load_job_bundle(args.job_id)
        route = "SOL" if job["stage"] == "LIQ_BASELINE" else "TERRA"
        model = (
            OpenAIProviderConfig.SOL_MODEL
            if route == "SOL" else OpenAIProviderConfig.TERRA_MODEL
        )
        routed_job = {
            **job, "route": route, "routing_role": "PRIMARY",
            "reasoning_effort": "medium", "review_reason": None,
            "primary_candidate": None,
        }
        value = {
            "job_id": args.job_id,
            "analysis_id": job["analysis_id"],
            "model": model,
            "route": route,
            "reasoning_effort": "medium",
            "request_manifest_sha256": request_manifest_sha256(
                routed_job, evidence, model, "medium"
            ),
            "stage": job["stage"],
            "e1_count": job["e1_count"],
            "image_count": len(evidence.images),
        }
    elif args.command == "recover-capture":
        value = store.recover_terminal_capture_job(
            args.job_id, at=datetime.now(timezone.utc), actor=args.actor,
            confirmation=args.confirmation,
        )
    elif args.command == "recover-capture-repeat":
        value = store.recover_terminal_capture_job_repeat(
            args.job_id, at=datetime.now(timezone.utc), actor=args.actor,
            confirmation=args.confirmation,
        )
    elif args.command == "recover-capture-final-diagnostic":
        value = store.recover_terminal_capture_job_final_diagnostic(
            args.job_id, at=datetime.now(timezone.utc), actor=args.actor,
            confirmation=args.confirmation,
        )
    else:
        store.close_story(
            args.story_id, decision=args.value, at=datetime.now(timezone.utc), actor="JONES"
        )
        value = {"ok": True, "story_id": args.story_id, "decision": args.value}
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
