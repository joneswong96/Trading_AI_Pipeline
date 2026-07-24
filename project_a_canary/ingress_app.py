"""Isolated CONTROLLED_CANARY HTTP ingress.

This is a minimal loopback app that runs the *real* current-branch Project A
producer ingress — the identical ``detect_raw_producer`` + ``ProjectARawProducerAdapter.receive``
code path the production ``/alert`` endpoint uses for candidate producers — without
importing the production webhook module (which binds the legacy ``trading.db``
AlertLog at import). It is never mounted in the production app, so it is
unavailable in ordinary runtime mode.

The target database comes from ``PROJECT_A_DB`` in the environment, which the
canary runner sets to a fresh, isolated canary database. It refuses to run
against the known live database path.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from capture.base import ROOT
from ingest.project_a.config import ProjectAConfig
from ingest.project_a.raw_producer_adapter import (
    ProjectARawProducerAdapter,
    detect_raw_producer,
)

_LIVE_DB = (ROOT / "storage" / "project_a.db").resolve()

app = FastAPI(title="project-a-canary-ingress", version="canary")
_adapter: ProjectARawProducerAdapter | None = None


def _get_adapter() -> ProjectARawProducerAdapter:
    global _adapter
    if _adapter is None:
        config = ProjectAConfig.from_env()
        if Path(config.database_path).resolve() == _LIVE_DB:
            raise RuntimeError("CANARY_ISOLATION_VIOLATION: ingress resolved to the live project_a.db")
        _adapter = ProjectARawProducerAdapter(config)
    return _adapter


@app.get("/canary/health")
def health() -> dict:
    return {"ok": True, "service": "project-a-canary-ingress", "canary": True,
            "live_execution": False}


@app.post("/canary/v1/producer-event")
async def producer_event(request: Request):
    raw_body = await request.body()
    producer = detect_raw_producer(raw_body)
    if not producer.candidate:
        return JSONResponse(
            {"ok": False, "accepted": False, "reason": "NOT_A_PROJECT_A_PRODUCER_ENVELOPE"},
            status_code=422,
        )
    result = _get_adapter().receive(raw_body, detection=producer)
    return JSONResponse(result.response(), status_code=result.http_status)
