"""Disabled-by-default durable poller for read-only hypothetical outcomes."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import signal
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from contracts import canonical_json
from project_a.case_database import ACTIVE_CASE_DATABASE, require_case_database
from project_a.runtime import enforce_python_floor
from project_a_capture_service.cdp import SCRIPT_SHA256
from project_a_capture_service.local_identity import attest_capture_listener
from project_a_capture_service.schemas import (
    CAPTURE_INPUT_SCHEMA,
    CAPTURE_OUTPUT_SCHEMA,
    OUTCOME_INPUT_SCHEMA,
    OUTCOME_OUTPUT_SCHEMA,
    OUTCOME_TOOL_NAME,
    TOOL_NAME,
    OutcomeSnapshotResult,
)

from .store import AnalysisStore


def _utc_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(
        timespec="milliseconds"
    ).replace("+00:00", "Z")


class OutcomeWorker:
    def __init__(
        self,
        store: AnalysisStore,
        *,
        url: str,
        token: str,
        expected_server_pid: int,
        enabled: bool,
        clock: Callable[[], datetime] | None = None,
    ):
        parsed = urlsplit(url)
        if (
            parsed.scheme != "http"
            or parsed.hostname != "127.0.0.1"
            or parsed.path != "/mcp"
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or not parsed.port
        ):
            raise ValueError(
                "PROJECT_A_OUTCOME_MCP_URL must be exact loopback HTTP /mcp"
            )
        if len(token.encode("utf-8")) < 32 or len(token.encode("utf-8")) > 256:
            raise ValueError(
                "PROJECT_A_CAPTURE_TOKEN must contain 32..256 UTF-8 bytes"
            )
        if not isinstance(expected_server_pid, int) or expected_server_pid <= 0:
            raise ValueError("PROJECT_A_CAPTURE_SERVER_PID must be configured")
        self.store = store
        self.url = url
        self.token = token
        self.server_port = int(parsed.port)
        self.expected_server_pid = expected_server_pid
        self.enabled = enabled
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    @staticmethod
    def _attribute(value: Any, *names: str, default=None):
        for name in names:
            if isinstance(value, dict) and name in value:
                return value[name]
            if hasattr(value, name):
                return getattr(value, name)
        return default

    async def _read_snapshot(self, request_id: str) -> dict:
        attest_capture_listener(
            port=self.server_port, expected_pid=self.expected_server_pid
        )
        async with httpx.AsyncClient(
            headers={"Authorization": "Bearer " + self.token},
            timeout=httpx.Timeout(20, connect=3),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            async with streamable_http_client(
                self.url, http_client=client
            ) as streams:
                async with ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    inventory = {
                        tool.name: (tool.inputSchema, tool.outputSchema)
                        for tool in tools.tools
                    }
                    expected = {
                        TOOL_NAME: (CAPTURE_INPUT_SCHEMA, CAPTURE_OUTPUT_SCHEMA),
                        OUTCOME_TOOL_NAME: (
                            OUTCOME_INPUT_SCHEMA,
                            OUTCOME_OUTPUT_SCHEMA,
                        ),
                    }
                    if inventory != expected:
                        raise ValueError(
                            "MCP tool inventory differs from fixed read-only boundary"
                        )
                    result = await session.call_tool(
                        OUTCOME_TOOL_NAME,
                        {
                            "request_id": request_id,
                            "expected_account": "Jonesy_Wong",
                            "expected_symbol": "ICMARKETS:XAUUSD",
                        },
                    )
        if self._attribute(result, "isError", "is_error", default=False):
            raise RuntimeError("outcome MCP tool returned an error")
        structured = self._attribute(
            result, "structuredContent", "structured_content"
        )
        value = OutcomeSnapshotResult.model_validate(structured).model_dump(
            mode="json"
        )
        if value["request_id"] != request_id:
            raise ValueError("outcome request binding mismatch")
        if value["script_sha256"] != SCRIPT_SHA256:
            raise ValueError("outcome script identity mismatch")
        evidence_document = {
            "request_id": value["request_id"],
            "observed_at": value["observed_at"],
            "target_id": value["target_id"],
            "layout_id": value["layout_id"],
            "bars": value["bars"],
            "script_sha256": value["script_sha256"],
        }
        expected_sha = hashlib.sha256(
            canonical_json(evidence_document).encode("utf-8")
        ).hexdigest()
        if value["evidence_sha256"] != expected_sha:
            raise ValueError("outcome evidence identity mismatch")
        return value

    def _record_failure(self, candidates: tuple[dict, ...], *, at: datetime) -> None:
        for candidate in candidates:
            try:
                self.store.outcomes.record_poll_failure(
                    candidate["candidate_id"],
                    attempted_at=at,
                    failure_code="OUTCOME_POLL_FAILED",
                )
            except Exception:
                # A failure for one candidate is isolated from every other Case.
                continue

    async def tick(self) -> dict:
        if not self.enabled:
            return {"enabled": False, "polled": 0, "failures": 0}
        candidates = self.store.outcomes.open_candidates()
        if not candidates:
            return {"enabled": True, "polled": 0, "failures": 0}
        attempted_at = self.clock().astimezone(timezone.utc)
        request_id = "outcome_poll_" + hashlib.sha256(
            f"{os.getpid()}|{_utc_z(attempted_at)}".encode("utf-8")
        ).hexdigest()[:32]
        try:
            value = await self._read_snapshot(request_id)
            observed = datetime.fromisoformat(
                value["observed_at"][:-1] + "+00:00"
            ).astimezone(timezone.utc)
        except Exception:
            self._record_failure(candidates, at=attempted_at)
            return {
                "enabled": True,
                "polled": 0,
                "failures": len(candidates),
                "failure_code": "OUTCOME_POLL_FAILED",
            }
        polled = failures = 0
        for candidate in candidates:
            try:
                self.store.outcomes.ingest_snapshot(
                    candidate["candidate_id"],
                    value["bars"],
                    observed_at=observed,
                    provenance="project_a_outcome_snapshot/9333",
                    evidence_sha256=value["evidence_sha256"],
                )
                polled += 1
            except Exception:
                failures += 1
                try:
                    self.store.outcomes.record_poll_failure(
                        candidate["candidate_id"],
                        attempted_at=attempted_at,
                        failure_code="OUTCOME_INGEST_FAILED",
                    )
                except Exception:
                    pass
        return {"enabled": True, "polled": polled, "failures": failures}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", default=os.getenv("PROJECT_A_DB", str(ACTIVE_CASE_DATABASE))
    )
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--poll-seconds",
        type=int,
        default=int(os.getenv("PROJECT_A_OUTCOME_POLL_SECONDS", "60")),
    )
    return parser


def main(argv=None) -> int:
    enforce_python_floor(component="project_a_analysis.outcome_worker")
    args = _parser().parse_args(argv)
    if not 10 <= args.poll_seconds <= 60:
        raise ValueError("outcome poll interval must be 10..60 seconds")
    enabled = (
        os.getenv("PROJECT_A_OUTCOME_TRACKING_ENABLED", "").strip() == "1"
    )
    if not enabled:
        print(json.dumps({"enabled": False, "reason": "activation gate closed"}))
        return 0
    token = os.getenv("PROJECT_A_CAPTURE_TOKEN", "")
    try:
        expected_pid = int(os.getenv("PROJECT_A_CAPTURE_SERVER_PID", ""))
    except ValueError as exc:
        raise ValueError("PROJECT_A_CAPTURE_SERVER_PID must be configured") from exc
    store = AnalysisStore(
        require_case_database(Path(args.db), surface="OutcomeWorker")
    )
    worker = OutcomeWorker(
        store,
        url=os.getenv(
            "PROJECT_A_OUTCOME_MCP_URL", "http://127.0.0.1:8765/mcp"
        ),
        token=token,
        expected_server_pid=expected_pid,
        enabled=True,
    )
    if args.once:
        print(json.dumps(asyncio.run(worker.tick()), sort_keys=True))
        return 0
    stop = threading.Event()
    for name in ("SIGINT", "SIGTERM"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_args: stop.set())
    while not stop.is_set():
        print(json.dumps(asyncio.run(worker.tick()), sort_keys=True))
        stop.wait(args.poll_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
