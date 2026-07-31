"""Reconcile one immutable accepted LIQ receipt into the live Case flow."""
from __future__ import annotations

import argparse
import json

from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter
from project_a.case_database import ACTIVE_CASE_DATABASE


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canonical-event-id", required=True)
    args = parser.parse_args(argv)
    try:
        adapter = ProjectARawProducerAdapter(
            ProjectAConfig(database_path=ACTIVE_CASE_DATABASE),
            natural_ingress=True,
            campaign_id=None,
        )
        result = adapter.reconcile_accepted_liq(args.canonical_event_id)
        safe = {
            key: value for key, value in result.items()
            if key in {
                "queued", "duplicate", "retouched", "reconciled", "reason",
                "case_id", "story_id", "job_id", "analysis_id",
                "canonical_event_id", "generation", "stage", "e1_count",
            }
        }
        print(json.dumps(safe, sort_keys=True))
        return 0
    except Exception:
        # Database/library details are intentionally not exposed by the live CLI.
        print("reconciliation_failed")
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
