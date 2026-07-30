"""Exact, read-only TradingView evidence reader for the controlled 9222 profile.

The vendored tradingview-mcp project informed the supported TradingView object
paths, but this adapter deliberately does not import or call its fuzzy target
selector.  Every read is bound to one exact saved-layout URL and uses the same
fixed, hash-pinned read script as the hardened 9333 reader.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol
from urllib.parse import urlsplit

import websocket

from .cdp import (
    MAX_METADATA_BYTES,
    SCRIPT_ID,
    SCRIPT_SHA256,
    SCRIPT_VERSION,
    CaptureFailure,
    Target,
    ViewSnapshot,
    _normalize_timeframe,
    _script,
    validate_view,
)
from .plans import ViewPlan


CDP9222_ENDPOINT = "http://127.0.0.1:9222"
VENDOR_COMMIT = "4795784a19dd64ff4e2649d2499a536b01bd2d68"
VENDOR_PACKAGE = "tradingview-mcp@1.0.0"
VENDOR_USAGE = "CONCEPTUAL_REFERENCE_NOT_RUNTIME_DEPENDENCY"
REGISTRY_VERSION = "project_a.9222_registry/1.1"
SCRIPT = _script()
FORBIDDEN_KEYS = frozenset({
    "auth", "authorization", "token", "password", "secret", "cookie",
    "apikey", "api_key",
})


@dataclass(frozen=True)
class RegistryEntry:
    role: str
    layout_id: str
    symbol: str
    feed: str
    timeframes: tuple[str, ...]
    chart_types: tuple[str, ...]
    deployment_required: bool
    require_macd: bool


REGISTRY = (
    RegistryEntry(
        "xau_9222_intraday", "cpPWuLlN", "XAUUSD", "ICMARKETS",
        ("1m", "5m"), ("volume_candles", "volume_candles"), True, True,
    ),
    RegistryEntry(
        "xau_9222_mid", "avpCVaw2", "XAUUSD", "ICMARKETS",
        ("15m", "30m"), ("volume_candles", "volume_candles"), True, True,
    ),
    RegistryEntry(
        "xau_9222_htf", "X8AjBAIW", "XAUUSD", "ICMARKETS",
        ("1H", "4H"), ("standard_candles", "standard_candles"), True, True,
    ),
    RegistryEntry(
        "dxy_1m", "ocVwlz2C", "DXY", "TVC",
        ("1m",), ("volume_candles",), False, False,
    ),
    RegistryEntry(
        "xau_9222_15s", "ocVwlz2C", "XAUUSD", "ICMARKETS",
        ("15s",), ("volume_candles",), False, False,
    ),
)


@dataclass(frozen=True)
class Target9222:
    target_id: str
    url: str
    websocket_url: str
    layout_id: str


class Backend9222(Protocol):
    def discover(self) -> list[Target9222]: ...

    def evaluate(self, target: Target9222, expression: str) -> dict[str, Any]: ...


def _layout(url: str) -> str:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in {"tradingview.com", "www.tradingview.com"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in {None, 443}
        or parsed.query
        or parsed.fragment
    ):
        raise CaptureFailure(
            "LAYOUT_MISMATCH",
            "9222 target is not an exact saved TradingView layout",
        )
    match = re.fullmatch(r"/chart/([A-Za-z0-9]+)/?", parsed.path)
    if not match:
        raise CaptureFailure(
            "LAYOUT_MISMATCH",
            "9222 target is not an exact saved TradingView layout",
        )
    return match.group(1)


def _reject_secrets(value: Any) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                raise CaptureFailure(
                    "SECRET_SHAPED_FIELD",
                    "9222 payload contains a credential-shaped field",
                    retryable=False,
                )
            _reject_secrets(nested)
    elif isinstance(value, list):
        for nested in value:
            _reject_secrets(nested)


def _read_json(path: str) -> Any:
    request = urllib.request.Request(
        CDP9222_ENDPOINT + path, headers={"Accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=3) as response:
        if response.status != 200:
            raise CaptureFailure(
                "CDP_ENDPOINT_IDENTITY_MISMATCH",
                f"9222 metadata status {response.status}",
            )
        raw = response.read(MAX_METADATA_BYTES + 1)
    if len(raw) > MAX_METADATA_BYTES:
        raise CaptureFailure(
            "CDP_ENDPOINT_IDENTITY_MISMATCH",
            "9222 metadata exceeded size limit",
        )
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CaptureFailure(
            "CDP_ENDPOINT_IDENTITY_MISMATCH",
            "9222 metadata is not JSON",
        ) from exc


class Production9222Backend:
    """Attest and read only the already-running loopback Chrome on port 9222."""

    def _attest_listener(self) -> None:
        if os.name != "nt":
            raise CaptureFailure(
                "CDP_ENDPOINT_IDENTITY_MISMATCH",
                "production 9222 listener attestation is Windows-only",
            )
        script = (
            "Import-Module -Name 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\Modules\\"
            "Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1';"
            "$r=@(Get-NetTCPConnection -State Listen -LocalPort 9222 -ErrorAction SilentlyContinue);"
            "if($r.Count -gt 0){$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$r[0].OwningProcess);"
            "$s=Get-AuthenticodeSignature -LiteralPath $p.ExecutablePath;"
            "[pscustomobject]@{addresses=@($r.LocalAddress);pids=@($r.OwningProcess);"
            "name=$p.Name;executable=$p.ExecutablePath;signature=$s.Status.ToString();"
            "signer=$s.SignerCertificate.Subject;command=$p.CommandLine}|ConvertTo-Json -Compress}"
        )
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            attestation = json.loads(completed.stdout.strip())
        except (subprocess.TimeoutExpired, ValueError) as exc:
            raise CaptureFailure(
                "CDP_ENDPOINT_IDENTITY_MISMATCH",
                "9222 listener attestation failed",
            ) from exc
        addresses = set(attestation.get("addresses") or [])
        pids = {int(value) for value in (attestation.get("pids") or [])}
        command = str(attestation.get("command") or "").lower()
        executable = str(attestation.get("executable") or "").lower()
        signer = str(attestation.get("signer") or "").lower()
        if (
            addresses != {"127.0.0.1"}
            or len(pids) != 1
            or str(attestation.get("name") or "").lower() != "chrome.exe"
            or executable != r"c:\program files\google\chrome\application\chrome.exe"
            or str(attestation.get("signature") or "") != "Valid"
            or "google llc" not in signer
            or not re.search(r"(?:^|\s)--remote-debugging-port=9222(?:\s|$)", command)
            or not re.search(
                r"(?:^|\s)--user-data-dir=(?:\"?)c:\\users\\jones\.w\\appdata\\local\\chromecdp(?:\"?)(?:\s|$)",
                command,
            )
        ):
            raise CaptureFailure(
                "CDP_ENDPOINT_IDENTITY_MISMATCH",
                "9222 is not the approved loopback Chrome profile",
            )

    def discover(self) -> list[Target9222]:
        self._attest_listener()
        version = _read_json("/json/version")
        inventory = _read_json("/json/list")
        if (
            not isinstance(version, dict)
            or not str(version.get("Browser", "")).startswith("Chrome/")
            or not isinstance(inventory, list)
        ):
            raise CaptureFailure(
                "CDP_ENDPOINT_IDENTITY_MISMATCH",
                "9222 browser identity is incomplete",
            )
        found: list[Target9222] = []
        for item in inventory:
            if not isinstance(item, dict) or item.get("type") != "page":
                continue
            try:
                layout = _layout(str(item.get("url", "")))
            except CaptureFailure:
                continue
            ident = str(item.get("id", ""))
            ws_url = str(item.get("webSocketDebuggerUrl", ""))
            parsed = urlsplit(ws_url)
            if (
                ident
                and len(ident) <= 128
                and parsed.scheme == "ws"
                and parsed.hostname == "127.0.0.1"
                and parsed.port == 9222
                and parsed.path == f"/devtools/page/{ident}"
                and not parsed.query
                and not parsed.fragment
            ):
                found.append(
                    Target9222(ident, str(item["url"]), ws_url, layout)
                )
        return found

    def evaluate(
        self, target: Target9222, expression: str
    ) -> dict[str, Any]:
        if expression != SCRIPT:
            raise CaptureFailure(
                "SCRIPT_INTEGRITY_FAILURE",
                "9222 requires the fixed hash-pinned read script",
                retryable=False,
            )
        parsed = urlsplit(target.websocket_url)
        if (
            parsed.scheme != "ws"
            or parsed.hostname != "127.0.0.1"
            or parsed.port != 9222
            or parsed.path != f"/devtools/page/{target.target_id}"
            or parsed.query
            or parsed.fragment
        ):
            raise CaptureFailure(
                "CDP_ENDPOINT_IDENTITY_MISMATCH",
                "9222 target socket escaped exact page authority",
            )
        connection = websocket.create_connection(
            target.websocket_url,
            timeout=8,
            suppress_origin=True,
            enable_multithread=False,
        )
        try:
            connection.send(json.dumps({
                "id": 1,
                "method": "Runtime.evaluate",
                "params": {
                    "expression": SCRIPT,
                    "returnByValue": True,
                    "awaitPromise": False,
                    "includeCommandLineAPI": False,
                    "silent": False,
                    "userGesture": False,
                },
            }))
            while True:
                message = json.loads(connection.recv())
                if message.get("id") != 1:
                    continue
                if "error" in message:
                    raise CaptureFailure("CDP_READ_FAILURE", str(message["error"]))
                result = message.get("result") or {}
                if result.get("exceptionDetails"):
                    raise CaptureFailure(
                        "STRUCTURED_READ_INCOMPLETE",
                        "9222 fixed TradingView read script failed",
                    )
                value = (result.get("result") or {}).get("value")
                if not isinstance(value, dict):
                    raise CaptureFailure(
                        "STRUCTURED_READ_INCOMPLETE",
                        "9222 fixed read returned no object",
                    )
                return value
        finally:
            connection.close()


def select_exact(
    entry: RegistryEntry, targets: list[Target9222]
) -> Target9222:
    matches = [
        target for target in targets if target.layout_id == entry.layout_id
    ]
    if len(matches) != 1:
        raise CaptureFailure(
            "TARGET_MISSING" if not matches else "TARGET_AMBIGUOUS",
            f"9222 layout={entry.layout_id} observed={len(matches)}",
        )
    return matches[0]


def _validate(
    entry: RegistryEntry,
    target: Target9222,
    raw: dict[str, Any],
    *,
    now: datetime,
) -> ViewSnapshot:
    _reject_secrets(raw)
    if (
        raw.get("script_id") != SCRIPT_ID
        or raw.get("script_version") != SCRIPT_VERSION
        or _layout(str(raw.get("location_url", ""))) != entry.layout_id
        or target.layout_id != entry.layout_id
    ):
        raise CaptureFailure(
            "LAYOUT_MISMATCH",
            "9222 script/layout provenance mismatch",
        )
    charts = raw.get("charts")
    if not isinstance(charts, list):
        raise CaptureFailure(
            "STRUCTURED_READ_INCOMPLETE",
            "9222 chart inventory is missing",
        )
    expected_symbol = f"{entry.feed}:{entry.symbol}"
    selected = [
        chart for chart in charts
        if isinstance(chart, dict)
        and str(chart.get("symbol") or "").upper() == expected_symbol
        and _normalize_timeframe(chart.get("interval")) in entry.timeframes
    ]
    if len(selected) != len(entry.timeframes):
        raise CaptureFailure(
            "TIMEFRAME_MISMATCH",
            f"9222 {entry.role} chart identity is incomplete",
        )
    pseudo_raw = dict(raw)
    pseudo_raw["charts"] = selected
    plan = ViewPlan(
        entry.role,
        entry.layout_id,
        entry.symbol,
        entry.feed,
        entry.timeframes,
        entry.chart_types,
    )
    snapshot = validate_view(
        plan,
        Target(
            target.target_id,
            target.url,
            "",
            target.websocket_url,
            target.layout_id,
        ),
        pseudo_raw,
        now=now,
    )
    if entry.require_macd:
        for chart in snapshot.charts:
            matches = [
                study for study in chart.get("studies", [])
                if isinstance(study, dict)
                and re.search(
                    r"MACD|Convergence",
                    str(study.get("description", "")),
                    re.IGNORECASE,
                )
            ]
            if len(matches) != 1:
                raise CaptureFailure(
                    "CAPTURE_PLAN_MISMATCH",
                    f"9222 {entry.role}/{chart['timeframe']} MACD identity is not unique",
                )
    return snapshot


class Exact9222Adapter:
    def __init__(
        self, backend: Backend9222 | None = None
    ) -> None:
        self.backend = backend or Production9222Backend()

    def capture(
        self,
        entries: tuple[RegistryEntry, ...] = REGISTRY,
        *,
        strict_required: bool = False,
    ) -> dict[str, Any]:
        targets = self.backend.discover()
        snapshots: dict[str, ViewSnapshot] = {}
        unavailable: dict[str, str] = {}
        bindings: list[dict[str, Any]] = []
        raw_by_layout: dict[str, dict[str, Any]] = {}
        target_by_layout: dict[str, Target9222] = {}
        now = datetime.now(timezone.utc)
        for entry in entries:
            target: Target9222 | None = None
            try:
                target = select_exact(entry, targets)
                existing_target = target_by_layout.get(entry.layout_id)
                if (
                    existing_target is not None
                    and existing_target.target_id != target.target_id
                ):
                    raise CaptureFailure(
                        "TARGET_AMBIGUOUS",
                        f"9222 layout={entry.layout_id} changed target binding",
                    )
                target_by_layout[entry.layout_id] = target
                raw = raw_by_layout.get(entry.layout_id)
                if raw is None:
                    raw = self.backend.evaluate(target, SCRIPT)
                    raw_by_layout[entry.layout_id] = raw
                snapshots[entry.role] = _validate(
                    entry, target, raw, now=now
                )
                status = "PRESENT"
                failure_code = None
            except CaptureFailure as exc:
                if strict_required and entry.deployment_required:
                    raise
                unavailable[entry.role] = exc.code
                status = "UNAVAILABLE"
                failure_code = exc.code
            bindings.append({
                "role": entry.role,
                "deployment_required": entry.deployment_required,
                "layout_id": entry.layout_id,
                "target_id": target.target_id if target else None,
                "symbol": entry.symbol,
                "feed": entry.feed,
                "timeframes": list(entry.timeframes),
                "chart_types": list(entry.chart_types),
                "status": status,
                "technical_failure_code": failure_code,
            })
        return {
            "snapshots": snapshots,
            "unavailable": unavailable,
            "provenance": {
                "registry_version": REGISTRY_VERSION,
                "script_id": SCRIPT_ID,
                "script_version": SCRIPT_VERSION,
                "script_sha256": SCRIPT_SHA256,
                "vendor_package": VENDOR_PACKAGE,
                "vendor_commit": VENDOR_COMMIT,
                "vendor_usage": VENDOR_USAGE,
                "observed_at": now.isoformat().replace("+00:00", "Z"),
                "bindings": bindings,
            },
        }
