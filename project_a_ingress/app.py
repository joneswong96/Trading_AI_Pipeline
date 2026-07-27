"""Authenticated Case-only ingress, deliberately inactive until separately enabled.

The module owns no listener and reads no environment configuration.  Its default
application returns a stable disabled response.  A caller must explicitly opt
into an isolated temporary database and supply an in-memory bearer value before
the existing authoritative raw-producer adapter is constructed.
"""
from __future__ import annotations

import hmac
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter, detect_raw_producer
from project_a.case_database import ACTIVE_CASE_DATABASE, require_case_database


CASE_INGRESS_PATH = "/project-a/case/v1/recorded-receipt"


class CaseIngressIsolationError(ValueError):
    """Raised before an enabled ingress could target a live Case database."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _authorised_isolated_database(path: str | Path) -> Path:
    candidate = require_case_database(path, surface="project_a_ingress")
    if candidate == ACTIVE_CASE_DATABASE:
        raise CaseIngressIsolationError(
            "Case-only ingress is inactive by default and refuses the live Case database"
        )
    return candidate


def _sequence_rejection(raw_body: bytes) -> str | None:
    """Apply the Case ingress's narrow Renko sequence boundary before receipt write."""
    try:
        document = json.loads(raw_body.decode("utf-8", "strict"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None  # the authoritative producer parser records its own shape rejection
    if not isinstance(document, dict):
        return None
    event = document.get("event")
    if not isinstance(event, str) or not event.startswith("RENKO_"):
        return None
    sequence = document.get("event_sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        return "INVALID_RENKO_SEQUENCE"
    expected_stage = event.removeprefix("RENKO_")
    if document.get("stage") != expected_stage:
        return "RENKO_STAGE_SEQUENCE_MISMATCH"
    return None


def create_case_ingress(
    *,
    enabled: bool = False,
    database_path: str | Path | None = None,
    bearer_token: str | None = None,
    clock: Callable[[], datetime] = _utc_now,
) -> FastAPI:
    """Create the narrow Case ingress without binding a port or enabling it globally.

    ``enabled=False`` is safe to import and cannot initialise a database.  The
    enabled form is restricted to an explicit temporary database; its bearer
    value stays in the application closure and is never logged, persisted, or
    passed to the underlying producer adapter.
    """
    app = FastAPI(title="project-a-case-ingress", version="1.0")

    if not enabled:
        @app.post(CASE_INGRESS_PATH)
        async def ingress_disabled() -> JSONResponse:
            return JSONResponse({"ok": False, "error_code": "CASE_INGRESS_DISABLED"}, status_code=503)

        return app

    if database_path is None:
        raise CaseIngressIsolationError("enabled Case ingress requires an explicit isolated database")
    if not isinstance(bearer_token, str) or not bearer_token:
        raise CaseIngressIsolationError("enabled Case ingress requires a non-empty in-memory bearer value")
    isolated_path = _authorised_isolated_database(database_path)
    adapter = ProjectARawProducerAdapter(ProjectAConfig(database_path=isolated_path), clock=clock)
    expected_authorization = "Bearer " + bearer_token

    @app.post(CASE_INGRESS_PATH)
    async def receive_recorded_receipt(request: Request) -> JSONResponse:
        # Authenticate before accepting a producer receipt, so unauthenticated
        # bytes never enter the durable raw-receipt ledger.
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied, expected_authorization):
            return JSONResponse({"ok": False, "error_code": "UNAUTHENTICATED"}, status_code=401)
        raw_body = await request.body()
        if len(raw_body) > 262_144:
            return JSONResponse({"ok": False, "error_code": "BODY_TOO_LARGE"}, status_code=413)
        sequence_error = _sequence_rejection(raw_body)
        if sequence_error is not None:
            return JSONResponse({"ok": False, "error_code": sequence_error}, status_code=422)
        detection = detect_raw_producer(raw_body)
        if not detection.candidate:
            return JSONResponse(
                {"ok": False, "error_code": "NOT_A_PROJECT_A_PRODUCER_ENVELOPE"},
                status_code=422,
            )
        result = adapter.receive(raw_body, detection=detection)
        return JSONResponse(result.response(), status_code=result.http_status)

    return app


# There is intentionally no uvicorn entrypoint or environment-driven activation.
# Importing this module therefore cannot activate ingress or initialise a database.
app = create_case_ingress()
