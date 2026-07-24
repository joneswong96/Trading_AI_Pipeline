"""Bounded, isolation-guarded CONTROLLED_CANARY runner primitives.

These primitives select free loopback ports, create fresh isolated paths outside
tracked repository content, generate an in-memory token, refuse any live path or
forbidden port, start/stop only the canary's own child processes by exact PID,
and emit a labelled evidence index. Nothing here binds 8000/8765, uses 4999,
touches ngrok, or resolves to live storage.
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from capture.base import ROOT

from . import CANARY_LABELS


# Ports that must never be used/bound by the canary.
FORBIDDEN_PORTS = frozenset({8000, 8765, 4999, 9222, 9333, 4040})
# Live storage the canary must never resolve to.
LIVE_STORAGE = (ROOT / "storage").resolve()
LIVE_DBS = frozenset({
    (ROOT / "storage" / "project_a.db").resolve(),
    (ROOT / "storage" / "project_a_capture_service.db").resolve(),
    (ROOT / "storage" / "trading.db").resolve(),
})
LIVE_ARTIFACTS = (ROOT / "storage" / "project_a_capture_evidence").resolve()


class CanaryIsolationError(RuntimeError):
    """Raised when a canary would touch a live port, path, or process."""


def assert_port_allowed(port: int) -> int:
    if not isinstance(port, int) or not 1024 <= port <= 65535:
        raise CanaryIsolationError(f"canary port {port} outside 1024..65535")
    if port in FORBIDDEN_PORTS:
        raise CanaryIsolationError(f"canary refuses forbidden port {port}")
    return port


def free_loopback_port() -> int:
    """Return a currently-free loopback port, verified not to be forbidden."""
    for _ in range(50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        if port not in FORBIDDEN_PORTS:
            return port
    raise CanaryIsolationError("could not find a free non-forbidden loopback port")


def assert_path_isolated(path: str | Path) -> Path:
    resolved = Path(path).resolve()
    if resolved in LIVE_DBS or resolved == LIVE_ARTIFACTS:
        raise CanaryIsolationError(f"canary path resolves to live storage: {resolved}")
    try:
        resolved.relative_to(LIVE_STORAGE)
    except ValueError:
        return resolved  # good: outside the live storage tree
    raise CanaryIsolationError(f"canary path is inside live storage tree: {resolved}")


def new_token() -> str:
    """Generate a fresh in-memory capture token (>=32 bytes). Never logged."""
    token = secrets.token_urlsafe(48)
    if not 32 <= len(token.encode("utf-8")) <= 256:
        raise CanaryIsolationError("generated token outside 32..256 bytes")
    return token


@dataclass(frozen=True)
class CanaryPaths:
    run_id: str
    base: Path
    canary_db: Path
    capture_db: Path
    capture_artifacts: Path
    mcp_evidence: Path
    process_log: Path
    evidence_index: Path
    checksums: Path
    teardown_receipt: Path

    @classmethod
    def create(cls, run_id: str, *, temp_root: str | Path | None = None) -> "CanaryPaths":
        root = Path(temp_root) if temp_root else Path(os.environ.get("TEMP", "/tmp")) / "project-a-canary"
        base = (root / run_id).resolve()
        assert_path_isolated(base)
        base.mkdir(parents=True, exist_ok=True)
        paths = cls(
            run_id=run_id, base=base,
            canary_db=base / "project_a_canary.db",
            capture_db=base / "capture_service.db",
            capture_artifacts=base / "capture_evidence",
            mcp_evidence=base / "mcp_evidence",
            process_log=base / "process.log",
            evidence_index=base / "evidence_index.json",
            checksums=base / "checksums.json",
            teardown_receipt=base / "teardown_receipt.json",
        )
        for p in (paths.canary_db, paths.capture_db, paths.capture_artifacts, paths.mcp_evidence):
            assert_path_isolated(p)
        paths.capture_artifacts.mkdir(parents=True, exist_ok=True)
        paths.mcp_evidence.mkdir(parents=True, exist_ok=True)
        return paths


def _wait_for_listener(port: int, *, timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.25)
    return False


@dataclass
class CanaryChild:
    name: str
    port: int
    pid: int
    argv: list[str]
    db_path: str
    process: subprocess.Popen


@dataclass
class CanaryRunner:
    paths: CanaryPaths
    token: str
    python: str = sys.executable
    children: list[CanaryChild] = field(default_factory=list)

    def _spawn(self, name: str, argv: list[str], env: dict, port: int, db_path: str) -> CanaryChild:
        assert_port_allowed(port)
        assert_path_isolated(db_path)
        proc = subprocess.Popen(
            argv, env=env, stdout=open(self.paths.process_log, "a", encoding="utf-8"),
            stderr=subprocess.STDOUT, cwd=str(ROOT),
        )
        child = CanaryChild(name=name, port=port, pid=proc.pid, argv=argv, db_path=db_path, process=proc)
        self.children.append(child)
        if not _wait_for_listener(port):
            raise CanaryIsolationError(f"canary {name} did not open loopback listener on {port}")
        return child

    def start_capture_service(self, port: int) -> CanaryChild:
        assert_port_allowed(port)
        env = {**os.environ,
               "PROJECT_A_CAPTURE_HOST": "127.0.0.1",
               "PROJECT_A_CAPTURE_PORT": str(port),
               "PROJECT_A_CAPTURE_TOKEN": self.token,
               "PROJECT_A_CAPTURE_DB": str(self.paths.capture_db),
               "PROJECT_A_CAPTURE_ARTIFACT_ROOT": str(self.paths.capture_artifacts)}
        argv = [self.python, "-m", "project_a_capture_service", "serve"]
        return self._spawn("capture_service", argv, env, port, str(self.paths.capture_db))

    def start_ingress(self, port: int) -> CanaryChild:
        assert_port_allowed(port)
        env = {**os.environ, "PROJECT_A_DB": str(self.paths.canary_db)}
        # Never allow the canary ingress to reuse a live capture/ingress port.
        argv = [self.python, "-m", "uvicorn", "project_a_canary.ingress_app:app",
                "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"]
        return self._spawn("ingress", argv, env, port, str(self.paths.canary_db))

    def teardown(self) -> dict:
        """Terminate only our own exact child PIDs; preserve evidence."""
        receipt = {"canary_labels": list(CANARY_LABELS), "stopped": []}
        for child in self.children:
            proc = child.process
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=8)
            except Exception as exc:  # pragma: no cover - defensive
                receipt["stopped"].append({"name": child.name, "pid": child.pid,
                                           "error": type(exc).__name__})
                continue
            receipt["stopped"].append({"name": child.name, "pid": child.pid,
                                       "port_released": not _listener_open(child.port),
                                       "exit_code": proc.returncode})
        self.paths.teardown_receipt.write_text(
            json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
        return receipt

    def write_evidence_index(self, sections: dict) -> Path:
        index = {"canary_labels": list(CANARY_LABELS), "run_id": self.paths.run_id,
                 "base": str(self.paths.base), **sections}
        self.paths.evidence_index.write_text(
            json.dumps(index, indent=2, sort_keys=True, default=str), encoding="utf-8")
        return self.paths.evidence_index


def _listener_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0
