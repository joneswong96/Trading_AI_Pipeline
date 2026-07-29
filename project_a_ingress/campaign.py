"""Owner-only controls for an explicitly named natural acceptance slot."""
from __future__ import annotations

from datetime import datetime, timezone

from project_a.campaign_gate import CAMPAIGN_ID, arm, ensure_schema, rollback, snapshot
from project_a.case_database import ACTIVE_CASE_DATABASE
from ingest.project_a.database import ProjectADatabase


def arm_campaign(*, campaign_id: str = CAMPAIGN_ID) -> None:
    database = ProjectADatabase(ACTIVE_CASE_DATABASE)
    with database.transaction(immediate=True) as conn:
        ensure_schema(conn, datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
        arm(conn, campaign_id=campaign_id)


def rollback_campaign(*, campaign_id: str = CAMPAIGN_ID) -> None:
    database = ProjectADatabase(ACTIVE_CASE_DATABASE)
    with database.transaction(immediate=True) as conn:
        rollback(conn, campaign_id=campaign_id)


def campaign_state(*, campaign_id: str = CAMPAIGN_ID) -> dict[str, object]:
    database = ProjectADatabase(ACTIVE_CASE_DATABASE)
    conn = database.connect()
    try:
        row = snapshot(conn, campaign_id=campaign_id)
        return {key: row[key] for key in row.keys()}
    finally:
        conn.close()


__all__ = ["CAMPAIGN_ID", "arm_campaign", "rollback_campaign", "campaign_state"]
