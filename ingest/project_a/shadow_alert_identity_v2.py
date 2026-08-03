"""Additive, temporary-only identity ledger for disabled market-profile alerts.

This is deliberately outside the XAU Case and Section-2 pipelines.  It accepts
only a fully canonical LIQ_V2 touch whose identity is pinned to a disabled
allowlisted profile, and records no wake or downstream eligibility.
"""
from __future__ import annotations

import hashlib
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from project_a.market_profiles import PROFILES
from project_a.numeric_state import CanonicalEvent, canonical_json_bytes


SHADOW_ALERT_IDENTITY_V2_SCHEMA = """
CREATE TABLE IF NOT EXISTS project_a_shadow_alert_identity_v2_meta (
  version INTEGER PRIMARY KEY,
  checksum TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_a_shadow_alert_identity_v2_events (
  shadow_event_id TEXT PRIMARY KEY,
  profile_id TEXT NOT NULL,
  profile_sha256 TEXT NOT NULL,
  producer_id TEXT NOT NULL CHECK(producer_id='LIQ_V2'),
  producer_revision TEXT NOT NULL CHECK(producer_revision='9'),
  producer_event_id TEXT NOT NULL,
  source_bar_time TEXT NOT NULL,
  raw_sha256 TEXT NOT NULL,
  canonical_payload_sha256 TEXT NOT NULL,
  canonical_json TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  disposition TEXT NOT NULL CHECK(disposition='DISABLED_SHADOW'),
  case_eligible INTEGER NOT NULL CHECK(case_eligible=0),
  research_eligible INTEGER NOT NULL CHECK(research_eligible=0),
  provider_eligible INTEGER NOT NULL CHECK(provider_eligible=0),
  writer_eligible INTEGER NOT NULL CHECK(writer_eligible=0),
  order_eligible INTEGER NOT NULL CHECK(order_eligible=0),
  UNIQUE(profile_id, profile_sha256, producer_id, producer_revision, producer_event_id)
);
CREATE TRIGGER IF NOT EXISTS project_a_shadow_alert_identity_v2_no_update
  BEFORE UPDATE ON project_a_shadow_alert_identity_v2_events
  BEGIN SELECT RAISE(ABORT, 'project_a_shadow_alert_identity_v2_events is immutable'); END;
CREATE TRIGGER IF NOT EXISTS project_a_shadow_alert_identity_v2_no_delete
  BEFORE DELETE ON project_a_shadow_alert_identity_v2_events
  BEGIN SELECT RAISE(ABORT, 'project_a_shadow_alert_identity_v2_events is immutable'); END;
"""
SHADOW_ALERT_IDENTITY_V2_VERSION = 2
SHADOW_ALERT_IDENTITY_V2_CHECKSUM = "sha256:" + hashlib.sha256(
    SHADOW_ALERT_IDENTITY_V2_SCHEMA.encode("utf-8")
).hexdigest()


class ShadowAlertIdentityError(ValueError):
    """Fail-closed profile-identity error for the additive shadow contract."""

    def __init__(self, code: str, field: str) -> None:
        super().__init__(f"{code}:{field}")
        self.code = code
        self.field = field


def _temporary_path(path: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(Path(tempfile.gettempdir()).resolve())
    except ValueError:
        return False
    return True


def is_shadow_profile_candidate(event: CanonicalEvent) -> bool:
    """Identify only the declared disabled profile source; no wildcard route."""
    return (
        event.family == "LIQUIDITY"
        and (event.data["symbol"], event.data["feed"]) == ("SPY", "AMEX")
    )


class ShadowAlertIdentityV2Store:
    """Temporary-DB-only immutable ledger; it cannot create a Case or wake work."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).resolve(strict=False)
        if not _temporary_path(self.path):
            raise ShadowAlertIdentityError("SHADOW_PROFILE_TEMP_DB_REQUIRED", "database_path")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript("BEGIN IMMEDIATE;\n" + SHADOW_ALERT_IDENTITY_V2_SCHEMA + "\nCOMMIT;")
        conn.execute(
            "INSERT OR IGNORE INTO project_a_shadow_alert_identity_v2_meta(version,checksum) VALUES (?,?)",
            (SHADOW_ALERT_IDENTITY_V2_VERSION, SHADOW_ALERT_IDENTITY_V2_CHECKSUM),
        )
        rows = conn.execute(
            "SELECT version,checksum FROM project_a_shadow_alert_identity_v2_meta ORDER BY version"
        ).fetchall()
        if [(row["version"], row["checksum"]) for row in rows] != [
            (SHADOW_ALERT_IDENTITY_V2_VERSION, SHADOW_ALERT_IDENTITY_V2_CHECKSUM)
        ]:
            raise RuntimeError("shadow alert identity V2 schema mismatch")

    @staticmethod
    def _profile(event: CanonicalEvent, profile_claim: Mapping[str, Any]) -> Any:
        data = event.data
        profile_id = profile_claim.get("market_profile_id")
        profile_sha256 = profile_claim.get("market_profile_sha256")
        if not isinstance(profile_id, str) or not profile_id:
            raise ShadowAlertIdentityError("PROFILE_ID_REQUIRED", "market_profile_id")
        if not isinstance(profile_sha256, str) or len(profile_sha256) != 64:
            raise ShadowAlertIdentityError("PROFILE_VERSION_REQUIRED", "market_profile_sha256")
        profile = PROFILES.get(profile_id)
        if profile is None or profile.enabled:
            raise ShadowAlertIdentityError("DISABLED_PROFILE_REQUIRED", "market_profile_id")
        if profile.canonical_sha256 != profile_sha256:
            raise ShadowAlertIdentityError("PROFILE_VERSION_MISMATCH", "market_profile_sha256")
        if (data["symbol"], data["feed"]) != (profile.symbol, profile.feed):
            raise ShadowAlertIdentityError("PROFILE_SOURCE_MISMATCH", "symbol")
        # Numeric-state canonicalises hours as ``1h`` while profiles use the
        # repository vocabulary ``1H``.  This is representation normalisation,
        # not a permissive timeframe match.
        anchor_timeframe = str(data["anchor_timeframe"])
        profile_timeframe = (
            anchor_timeframe[:-1] + "H"
            if anchor_timeframe.endswith("h") else anchor_timeframe
        )
        if event.event != "LIQ_TOUCH" or profile_timeframe not in profile.entry_timeframes:
            raise ShadowAlertIdentityError("PROFILE_TRIGGER_MISMATCH", "anchor_timeframe")
        if not event.confirmed:
            raise ShadowAlertIdentityError("UNCONFIRMED_SHADOW_ALERT", "confirmed")
        return profile

    def record(
        self, event: CanonicalEvent, *, profile_claim: Mapping[str, Any], recorded_at: datetime,
    ) -> bool:
        """Record a disabled-profile alert.  ``True`` means already recorded."""
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise ValueError("recorded_at must be timezone-aware")
        profile = self._profile(event, profile_claim)
        identity = {
            "contract": "project_a.shadow_alert_identity/2",
            "profile_id": profile.profile_id,
            "profile_sha256": profile.canonical_sha256,
            "producer_id": event.data["producer_id"],
            "producer_revision": event.data["producer_revision"],
            "producer_event_id": event.producer_event_id,
        }
        shadow_event_id = "shadow_evt2_" + hashlib.sha256(canonical_json_bytes(identity)).hexdigest()
        canonical = dict(event.data)
        canonical.update({
            "shadow_event_id": shadow_event_id,
            "market_profile_id": profile.profile_id,
            "market_profile_sha256": profile.canonical_sha256,
            "disposition": "DISABLED_SHADOW",
        })
        recorded = recorded_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        conn = self._connect()
        try:
            self._ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT canonical_payload_sha256 FROM project_a_shadow_alert_identity_v2_events "
                "WHERE profile_id=? AND profile_sha256=? AND producer_id=? AND producer_revision=? AND producer_event_id=?",
                (profile.profile_id, profile.canonical_sha256, event.data["producer_id"],
                 event.data["producer_revision"], event.producer_event_id),
            ).fetchone()
            if existing is not None:
                if existing["canonical_payload_sha256"] != event.canonical_payload_sha256:
                    raise ShadowAlertIdentityError("SHADOW_EVENT_ID_CONFLICT", "event_id")
                conn.execute("COMMIT")
                return True
            conn.execute(
                "INSERT INTO project_a_shadow_alert_identity_v2_events("
                "shadow_event_id,profile_id,profile_sha256,producer_id,producer_revision,producer_event_id,"
                "source_bar_time,raw_sha256,canonical_payload_sha256,canonical_json,recorded_at,disposition,"
                "case_eligible,research_eligible,provider_eligible,writer_eligible,order_eligible"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,0,0,0,0)",
                (shadow_event_id, profile.profile_id, profile.canonical_sha256, event.data["producer_id"],
                 event.data["producer_revision"], event.producer_event_id, event.data["source_bar_time"],
                 event.payload_sha256, event.canonical_payload_sha256,
                 canonical_json_bytes(canonical).decode("utf-8"), recorded, "DISABLED_SHADOW"),
            )
            conn.execute("COMMIT")
            return False
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
