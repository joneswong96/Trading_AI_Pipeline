"""Fixed Runtime.evaluate-only 5s outcome snapshot reader."""
from __future__ import annotations
import hashlib
import math
from datetime import datetime, timezone
from typing import Any, Callable

from contracts import canonical_json
from .cdp import CaptureFailure, ProductionCdpBackend, ReadOnlyBackend, SCRIPT_ID, SCRIPT_SHA256, SCRIPT_VERSION, Target, utc_z, validate_view
from .plans import ViewPlan
from .schemas import OutcomeSnapshotRequest, OutcomeSnapshotResult

OUTCOME_VIEW = ViewPlan("renko", "YclFo8Ax", "XAUUSD", "ICMARKETS", ("5s",), ("standard_candles",))

def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise CaptureFailure("STRUCTURED_READ_INCOMPLETE", f"{name} is not finite positive")
    return float(value)

def snapshot(request: OutcomeSnapshotRequest, *, backend: ReadOnlyBackend | None = None,
             clock: Callable[[], datetime] | None = None) -> dict:
    backend = backend or ProductionCdpBackend()
    now = (clock or (lambda: datetime.now(timezone.utc)))().astimezone(timezone.utc)
    targets = [target for target in backend.discover() if target.layout_id == OUTCOME_VIEW.layout_id]
    if len(targets) != 1: raise CaptureFailure("TARGET_AMBIGUOUS", "outcome layout target is not unique")
    target: Target = targets[0]
    view = validate_view(OUTCOME_VIEW, target, backend.read(target), now=now)
    chart = view.charts[0]
    raw = chart.get("recent_closed_bars")
    if not isinstance(raw, list) or len(raw) < 25: raise CaptureFailure("STRUCTURED_READ_INCOMPLETE", "25 closed 5s bars required")
    bars=[]
    for item in raw:
        if not isinstance(item, dict): raise CaptureFailure("STRUCTURED_READ_INCOMPLETE", "closed bar invalid")
        timestamp = item.get("time")
        if not isinstance(timestamp, (int,float)) or isinstance(timestamp,bool): raise CaptureFailure("STRUCTURED_READ_INCOMPLETE", "bar time invalid")
        seconds=timestamp/1000 if timestamp > 10_000_000_000 else timestamp
        text=utc_z(datetime.fromtimestamp(seconds,tz=timezone.utc))
        o,h,l,c=(_number(item.get(key),key) for key in ("open","high","low","close"))
        if h < max(o,c) or l > min(o,c) or h < l: raise CaptureFailure("STRUCTURED_READ_INCOMPLETE", "bar OHLC invalid")
        bars.append({"source_bar_time":text,"timeframe":"5s","open":o,"high":h,"low":l,"close":c,"confirmed":True})
    bars=sorted(bars,key=lambda item:item["source_bar_time"])[-25:]
    if len({item['source_bar_time'] for item in bars}) != 25: raise CaptureFailure("STRUCTURED_READ_INCOMPLETE", "bar times not unique")
    document={"request_id":request.request_id,"observed_at":utc_z(now),"target_id":target.target_id,"layout_id":"YclFo8Ax","bars":bars,"script_sha256":SCRIPT_SHA256}
    value=OutcomeSnapshotResult(status="COMPLETED",request_id=request.request_id,observed_at=utc_z(now),cdp_endpoint="http://127.0.0.1:9333",target_id=target.target_id,layout_id="YclFo8Ax",symbol="XAUUSD",feed="ICMARKETS",timeframe="5s",chart_type="standard_candles",target_binding_verified=True,script_id=SCRIPT_ID,script_version=SCRIPT_VERSION,script_sha256=SCRIPT_SHA256,bars=bars,evidence_sha256=hashlib.sha256(canonical_json(document).encode()).hexdigest())
    return value.model_dump(mode="json")
