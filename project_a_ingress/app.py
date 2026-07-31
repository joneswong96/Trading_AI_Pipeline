"""Authenticated Case-only ingress composition root.

The module owns no listener and reads no environment configuration.  Its default
application returns a stable disabled response.  A caller must explicitly opt
into an isolated temporary database and supply an in-memory bearer value before
the existing authoritative raw-producer adapter is constructed.
"""
from __future__ import annotations

import hmac
import json
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import ProjectARawProducerAdapter, detect_raw_producer
from project_a.case_database import ACTIVE_CASE_DATABASE, require_case_database
from project_a.campaign_gate import CAMPAIGN_ID


CASE_INGRESS_PATH = "/project-a/case/v1/recorded-receipt"
PUBLIC_CASE_INGRESS_PATH = "/alert"
AUTH_FIELD = "__project_a_auth"
MAX_BODY_BYTES = 262_144
RATE_LIMIT_WINDOW_SECONDS = 60.0
RATE_LIMIT_MAX_REQUESTS = 12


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


def _strip_and_authenticate(raw_body: bytes, expected: str) -> tuple[bytes | None, str | None]:
    """Authenticate and remove the envelope before any producer processing."""
    try:
        pairs: list[tuple[str, object]] = []

        def collect(items: list[tuple[str, object]]) -> dict[str, object]:
            pairs.extend(items)
            return dict(items)

        document = json.loads(raw_body.decode("utf-8", "strict"), object_pairs_hook=collect)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, "UNAUTHENTICATED"
    if not isinstance(document, dict):
        return None, "UNAUTHENTICATED"
    auth_pairs = [(key, value) for key, value in pairs if key == AUTH_FIELD]
    if len(auth_pairs) != 1 or not isinstance(auth_pairs[0][1], str) or not auth_pairs[0][1]:
        return None, "UNAUTHENTICATED"
    supplied = auth_pairs[0][1]
    if not hmac.compare_digest(supplied, expected):
        return None, "UNAUTHENTICATED"
    sanitized = {key: value for key, value in document.items() if key != AUTH_FIELD}
    return json.dumps(sanitized, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), None


def create_case_ingress(
    *,
    enabled: bool = False,
    database_path: str | Path | None = None,
    bearer_token: str | None = None,
    campaign_id: str | None = CAMPAIGN_ID,
    live: bool = False,
    clock: Callable[[], datetime] = _utc_now,
) -> FastAPI:
    """Create the narrow Case ingress without binding a port or enabling it globally.

    ``enabled=False`` is safe to import and cannot initialise a database.  The
    enabled form is restricted to an explicit temporary database; its bearer
    value stays in the application closure and is never logged, persisted, or
    passed to the underlying producer adapter.
    """
    if live:
        if not enabled:
            raise CaseIngressIsolationError("live Case ingress requires enabled=True")
        if database_path is None or Path(database_path).resolve() != ACTIVE_CASE_DATABASE.resolve():
            raise CaseIngressIsolationError("live Case ingress requires the active Project A Case database")
    app = FastAPI(
        title="project-a-case-ingress", version="1.0",
        docs_url=None, redoc_url=None, openapi_url=None,
    )

    if not enabled:
        @app.post(CASE_INGRESS_PATH)
        async def ingress_disabled() -> JSONResponse:
            return JSONResponse({"ok": False, "error_code": "CASE_INGRESS_DISABLED"}, status_code=503)

        return app

    if database_path is None:
        raise CaseIngressIsolationError("enabled Case ingress requires an explicit isolated database")
    if not isinstance(bearer_token, str) or not bearer_token:
        raise CaseIngressIsolationError("enabled Case ingress requires a non-empty in-memory bearer value")
    target_path = require_case_database(database_path, surface="project_a_ingress") if live else _authorised_isolated_database(database_path)
    adapter = ProjectARawProducerAdapter(
        ProjectAConfig(database_path=target_path), clock=clock, natural_ingress=live,
        campaign_id=campaign_id,
    )
    expected_authorization = "Bearer " + bearer_token
    request_times: deque[float] = deque()
    request_lock = Lock()

    def rate_limited() -> bool:
        now = monotonic()
        with request_lock:
            while request_times and now - request_times[0] >= RATE_LIMIT_WINDOW_SECONDS:
                request_times.popleft()
            if len(request_times) >= RATE_LIMIT_MAX_REQUESTS:
                return True
            request_times.append(now)
            return False

    async def receive_recorded_receipt(request: Request) -> JSONResponse:
        # Authenticate before accepting a producer receipt, so unauthenticated
        # bytes never enter the durable raw-receipt ledger.
        supplied = request.headers.get("authorization", "")
        raw_body = await request.body()
        if len(raw_body) > MAX_BODY_BYTES:
            return JSONResponse({"ok": False, "error_code": "BODY_TOO_LARGE"}, status_code=413)
        if live:
            sanitized_body, auth_error = _strip_and_authenticate(raw_body, bearer_token)
            if auth_error is not None:
                return JSONResponse({"ok": False, "error_code": auth_error}, status_code=401)
            raw_body = sanitized_body
        elif not hmac.compare_digest(supplied, expected_authorization):
            return JSONResponse({"ok": False, "error_code": "UNAUTHENTICATED"}, status_code=401)
        if rate_limited():
            return JSONResponse({"ok": False, "error_code": "RATE_LIMITED"}, status_code=429)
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

    if live:
        app.add_api_route(PUBLIC_CASE_INGRESS_PATH, receive_recorded_receipt, methods=["POST"])
    else:
        app.add_api_route(CASE_INGRESS_PATH, receive_recorded_receipt, methods=["POST"])

    return app


# There is intentionally no uvicorn entrypoint or environment-driven activation.
# Importing this module therefore cannot activate ingress or initialise a database.
app = create_case_ingress()
