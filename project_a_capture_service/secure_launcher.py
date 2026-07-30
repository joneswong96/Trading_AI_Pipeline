"""Non-logging Credential Manager launcher for the local capture service."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

import httpx

from capture.base import ROOT

from .schemas import CAPTURE_PLAN_VERSION
from .windows_credentials import (
    CREDENTIAL_TARGET, CredentialBackend, CredentialError, CredentialMissing, WindowsCredentialBackend,
    create_capture_token, credential_status, read_capture_token,
)


Popen = Callable[..., Any]
CAPTURE_DB = ROOT / "storage" / "project_a_capture_service.db"
CAPTURE_ARTIFACT_ROOT = ROOT / "storage" / "project_a_capture_evidence"
CASE_DB = ROOT / "storage" / "project_a_case.db"


def _authorised_target(target: str) -> None:
    if target != CREDENTIAL_TARGET:
        raise CredentialError("credential target is not authorised")


def _child_environment(parent: Mapping[str, str], token: str) -> dict[str, str]:
    """Construct an isolated child environment without mutating the parent."""
    environment = dict(parent)
    environment["PROJECT_A_CAPTURE_TOKEN"] = token
    environment["PROJECT_A_CAPTURE_HOST"] = "127.0.0.1"
    environment["PROJECT_A_CAPTURE_PORT"] = "8765"
    environment["PROJECT_A_CAPTURE_DB"] = str(CAPTURE_DB)
    environment["PROJECT_A_CAPTURE_ARTIFACT_ROOT"] = str(CAPTURE_ARTIFACT_ROOT)
    return environment


def launch_capture(*, backend: CredentialBackend, target: str = CREDENTIAL_TARGET,
                   parent_environment: Mapping[str, str] | None = None,
                   popen: Popen = subprocess.Popen) -> int:
    _authorised_target(target)
    token = read_capture_token(backend, target=target)
    try:
        child_environment = _child_environment(parent_environment or os.environ, token)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        child = popen(
            [sys.executable, "-m", "project_a_capture_service", "serve"],
            cwd=str(ROOT), env=child_environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
        return int(child.pid)
    finally:
        token = ""
        child_environment = {} if "child_environment" in locals() else {}


def launch_worker(*, backend: CredentialBackend, capture_pid: int, target: str = CREDENTIAL_TARGET,
                  parent_environment: Mapping[str, str] | None = None,
                  popen: Popen = subprocess.Popen) -> int:
    if capture_pid <= 0:
        raise CredentialError("capture listener identity is invalid")
    _authorised_target(target)
    token = read_capture_token(backend, target=target)
    try:
        environment = _child_environment(parent_environment or os.environ, token)
        environment.update({
            "PROJECT_A_MCP_SERVER_URL": "http://127.0.0.1:8765/mcp",
            "PROJECT_A_MCP_CAPTURE_TOOL": "project_a_capture_snapshot",
            "PROJECT_A_CAPTURE_SERVER_PID": str(capture_pid),
            "PROJECT_A_CAPTURE_MAX_ATTEMPTS": "1",
        })
        child = popen([sys.executable, "-m", "project_a_analysis.worker", "--db", str(CASE_DB), "--poll-seconds", "15"], cwd=str(ROOT), env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return int(child.pid)
    finally:
        token = ""
        environment = {} if "environment" in locals() else {}


def launch_outcome_worker(
    *,
    backend: CredentialBackend,
    capture_pid: int,
    target: str = CREDENTIAL_TARGET,
    parent_environment: Mapping[str, str] | None = None,
    popen: Popen = subprocess.Popen,
) -> int:
    """Launch only the read-only 5s outcome poller with the vault token."""
    if capture_pid <= 0:
        raise CredentialError("capture listener identity is invalid")
    _authorised_target(target)
    token = read_capture_token(backend, target=target)
    try:
        environment = _child_environment(parent_environment or os.environ, token)
        environment.update(
            {
                "PROJECT_A_OUTCOME_TRACKING_ENABLED": "1",
                "PROJECT_A_OUTCOME_MCP_URL": "http://127.0.0.1:8765/mcp",
                "PROJECT_A_CAPTURE_SERVER_PID": str(capture_pid),
            }
        )
        child = popen(
            [
                sys.executable,
                "-m",
                "project_a_analysis.outcome_worker",
                "--db",
                str(CASE_DB),
                "--poll-seconds",
                "60",
            ],
            cwd=str(ROOT),
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return int(child.pid)
    finally:
        token = ""
        environment = {} if "environment" in locals() else {}


def _health(*, authenticated: bool, backend: CredentialBackend | None = None,
            target: str = CREDENTIAL_TARGET) -> tuple[bool, int, str | None]:
    headers: dict[str, str] = {}
    token = ""
    try:
        if authenticated:
            if backend is None:
                raise CredentialError("credential backend is required")
            token = read_capture_token(backend, target=target)
            headers["Authorization"] = "Bearer " + token
        with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
            response = client.get("http://127.0.0.1:8765/health", headers=headers)
        plan = None
        if response.status_code == 200:
            value = response.json()
            plan = value.get("capture_plan_version") if isinstance(value, dict) else None
        return response.status_code == 200, response.status_code, plan
    finally:
        token = ""
        headers.clear()


def _runtime_attestation(*, backend: CredentialBackend, target: str = CREDENTIAL_TARGET) -> dict[str, str]:
    """Read the service's startup-captured revision without exposing the token."""
    token = ""
    headers: dict[str, str] = {}
    try:
        token = read_capture_token(backend, target=target)
        headers["Authorization"] = "Bearer " + token
        with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
            response = client.get("http://127.0.0.1:8765/health", headers=headers)
        if response.status_code != 200:
            raise CredentialError("capture runtime attestation is unavailable")
        value = response.json()
        revision = value.get("loaded_revision") if isinstance(value, dict) else None
        if not isinstance(revision, str) or (revision != "UNKNOWN" and not re.fullmatch(r"[0-9a-f]{40}", revision)):
            raise CredentialError("capture runtime revision is invalid")
        return {"service": "project-a-read-only-capture", "loaded_revision": revision}
    finally:
        token = ""
        headers.clear()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "create", "launch", "launch-worker", "launch-outcome-worker", "delete", "unauthenticated-health", "authenticated-health", "runtime-attestation"))
    parser.add_argument("--capture-pid", type=int)
    parser.add_argument("--target", default=CREDENTIAL_TARGET)
    return parser


def main(argv: list[str] | None = None, *, backend: CredentialBackend | None = None,
         popen: Popen = subprocess.Popen, parent_environment: Mapping[str, str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _authorised_target(args.target)
        store = backend or WindowsCredentialBackend()
        if args.command == "status":
            credential_status(store, target=args.target)
            print("credential_accessible")
        elif args.command == "create":
            create_capture_token(store, target=args.target)
            print("credential_created")
        elif args.command == "delete":
            store.delete(args.target)  # deliberately an explicit command only
            print("credential_deleted")
        elif args.command == "launch":
            launch_capture(backend=store, target=args.target, popen=popen,
                           parent_environment=parent_environment)
            print("launcher_started")
        elif args.command == "launch-worker":
            if args.capture_pid is None:
                raise CredentialError("capture listener identity is required")
            launch_worker(backend=store, target=args.target, capture_pid=args.capture_pid, popen=popen,
                          parent_environment=parent_environment)
            print("launcher_started")
        elif args.command == "launch-outcome-worker":
            if args.capture_pid is None:
                raise CredentialError("capture listener identity is required")
            launch_outcome_worker(
                backend=store,
                target=args.target,
                capture_pid=args.capture_pid,
                popen=popen,
                parent_environment=parent_environment,
            )
            print("launcher_started")
        elif args.command == "unauthenticated-health":
            _, status, _ = _health(authenticated=False)
            print("authentication_rejected" if status == 401 else "authentication_unexpected")
            return 0 if status == 401 else 2
        elif args.command == "runtime-attestation":
            print(json.dumps(_runtime_attestation(backend=store, target=args.target), sort_keys=True))
        else:
            ok, status, plan = _health(authenticated=True, backend=store, target=args.target)
            print("authenticated_health_ok" if ok and plan == CAPTURE_PLAN_VERSION else "authenticated_health_failed")
            return 0 if ok and plan == CAPTURE_PLAN_VERSION else 2
        return 0
    except CredentialMissing:
        print("credential_missing")
        return 2
    except Exception:
        # Error detail may be supplied by an OS/library and is never safe to echo.
        print("launcher_failed")
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
