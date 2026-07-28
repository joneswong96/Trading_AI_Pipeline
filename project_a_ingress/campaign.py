"""Owner-only controls for the persistent A-NATURAL-01 acceptance slot."""
from __future__ import annotations

from project_a.campaign_gate import CAMPAIGN_ID, arm, rollback, snapshot
from project_a.case_database import ACTIVE_CASE_DATABASE
from ingest.project_a.database import ProjectADatabase


def arm_campaign() -> None:
    database = ProjectADatabase(ACTIVE_CASE_DATABASE)
    with database.transaction(immediate=True) as conn:
        arm(conn)


def rollback_campaign() -> None:
    database = ProjectADatabase(ACTIVE_CASE_DATABASE)
    with database.transaction(immediate=True) as conn:
        rollback(conn)


def campaign_state() -> dict[str, object]:
    database = ProjectADatabase(ACTIVE_CASE_DATABASE)
    conn = database.connect()
    try:
        row = snapshot(conn)
        return {key: row[key] for key in row.keys()}
    finally:
        conn.close()


__all__ = ["CAMPAIGN_ID", "arm_campaign", "rollback_campaign", "campaign_state"]
