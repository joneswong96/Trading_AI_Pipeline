"""Reader-first Project A Wire/Canonical Event V1 foundations.

No writer or runtime endpoint is enabled here. The module validates recorded
documents, builds deterministic canonical records at a trusted ingress boundary,
and selects explicitly versioned readers without reinterpreting Event 0.2.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from typing import AbstractSet, Any, Iterable

from .registry import (
    EVENT_SCHEMA_V0_2,
    PROJECT_A_CANONICAL_EVENT_V1,
    PROJECT_A_WIRE_EVENT_V1,
)
from .validation import (
    MAX_DOCUMENT_BYTES,
    ContractError,
    canonical_json,
    canonical_json_bytes,
    validate_contract,
)

VALIDATOR_VERSION = "project-a-event-v1/1.0"
PROJECTION_VERSION = "project-a-evidence/1.0"
UNSUPPORTED_LIFECYCLE_V02 = "UNSUPPORTED_LIFECYCLE_V02"
_UTC_V1 = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z$")
_LIFECYCLE_TYPES = {
    "SETUP_INVALIDATED",
    "SETUP_EXPIRED",
    "ENTRY_WINDOW_OPEN",
    "ENTRY_WINDOW_CLOSED",
    "THESIS_INVALIDATED",
}
_UNSUPPORTED_V02_LIFECYCLE = {
    "ENTRY_WINDOW_OPEN",
    "ENTRY_WINDOW_CLOSED",
    "THESIS_INVALIDATED",
}
_TIMEFRAME_ORDER = {"1m": 0, "5m": 1, "15m": 2, "30m": 3}


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _strict_utc(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_V1.fullmatch(value):
        raise ContractError("timestamp_not_rfc3339_utc", "expected strict UTC RFC 3339", field)
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)
    except ValueError as exc:
        raise ContractError("timestamp_invalid", str(exc), field) from exc


def _json_no_duplicate_keys(raw_bytes: bytes) -> Any:
    def pairs(pairs_: Iterable[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs_:
            if key in result:
                raise ContractError("duplicate_json_key", f"duplicate key: {key}")
            result[key] = value
        return result

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ContractError("wire_not_utf8", str(exc)) from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=pairs,
            parse_constant=lambda value: (_ for _ in ()).throw(
                ContractError("non_finite_number", value)
            ),
        )
    except ContractError:
        raise
    except (json.JSONDecodeError, ValueError) as exc:
        raise ContractError("wire_json_invalid", str(exc)) from exc


def _validate_unique_timeframes(items: list[dict], field: str) -> None:
    values = [item["timeframe"] for item in items]
    if len(values) != len(set(values)):
        raise ContractError("duplicate_timeframe_evidence", "timeframe entries must be unique", field)


def _validate_geometry(geometry: dict, hypothesis: str | None) -> None:
    direction = geometry["direction"]
    entry, sl, tp = geometry["entry"], geometry["sl"], geometry["tp"]
    if hypothesis is not None and direction != hypothesis:
        raise ContractError("geometry_hypothesis_mismatch", "geometry direction must match hypothesis")
    if direction == "LONG" and not (sl < entry < tp):
        raise ContractError("trade_geometry", "LONG requires sl < entry < tp")
    if direction == "SHORT" and not (tp < entry < sl):
        raise ContractError("trade_geometry", "SHORT requires tp < entry < sl")
    if not math.isclose(abs(tp - entry), abs(entry - sl), rel_tol=0, abs_tol=1e-9):
        raise ContractError("rr_not_one_to_one", "geometry must be exactly 1:1")


def validate_wire_event_v1(document: dict) -> dict:
    """Validate a producer-known Wire Event V1 without adding ingress fields."""
    validate_contract(PROJECT_A_WIRE_EVENT_V1, document)
    occurred = _strict_utc(document["occurred_at"], "$.occurred_at")
    if document.get("emitted_at") is not None:
        emitted = _strict_utc(document["emitted_at"], "$.emitted_at")
        if emitted < occurred:
            raise ContractError("emitted_before_occurred", "emitted_at precedes occurred_at")

    expected_types = {
        "TELEMETRY": {"SNR_UPDATE", "EXPANSION_UPDATE"},
        "SETUP_CANDIDATE": {"SETUP_CANDIDATE"},
        "ANALYSIS_READY": {"SNR_REJECTION_READY", "SNR_BREAK_READY"},
        "LIFECYCLE": _LIFECYCLE_TYPES,
    }
    if document["event_type"] not in expected_types[document["event_class"]]:
        raise ContractError("event_class_type_mismatch", "event type is invalid for event class")

    evidence = document["evidence"]
    _validate_unique_timeframes(evidence["hpa"], "$.evidence.hpa")
    _validate_unique_timeframes(evidence["momentum"], "$.evidence.momentum")
    snr = evidence["snr"]
    if snr is not None and snr["low"] > snr["high"]:
        raise ContractError("snr_bounds", "snr.low must be <= snr.high")

    if document["event_class"] != "TELEMETRY" and document["setup_origin"] is None:
        raise ContractError("setup_origin_required", "non-telemetry events require setup origin")
    if document["event_class"] == "ANALYSIS_READY":
        for field in ("hypothesis", "path"):
            if document[field] is None:
                raise ContractError(f"analysis_ready_{field}_required", f"{field} is required")
        if snr is None or evidence["trigger"] is None:
            raise ContractError("analysis_ready_evidence_required", "SNR and trigger are required")
        for group in ("hpa", "momentum"):
            for item in evidence[group]:
                if item["timeframe"] in {"5m", "15m", "30m"} and item["confirmation_state"] != "CONFIRMED":
                    raise ContractError(
                        "provisional_htf_not_analysis_ready",
                        "developing HTF evidence is telemetry-only",
                        f"$.evidence.{group}",
                    )

    required_evidence = {
        "SNR_REJECTION_READY": "rejection",
        "SNR_BREAK_READY": "break",
        "SETUP_INVALIDATED": "invalidation",
        "THESIS_INVALIDATED": "invalidation",
        "SETUP_EXPIRED": "expiry",
        "ENTRY_WINDOW_OPEN": "entry_window",
        "ENTRY_WINDOW_CLOSED": "entry_window",
    }
    field = required_evidence.get(document["event_type"])
    if field and evidence[field] is None:
        raise ContractError("event_evidence_required", f"{document['event_type']} requires {field}")
    if evidence["entry_window"] is not None:
        expected = "OPEN" if document["event_type"] == "ENTRY_WINDOW_OPEN" else "CLOSED"
        if document["event_type"] in {"ENTRY_WINDOW_OPEN", "ENTRY_WINDOW_CLOSED"} and evidence["entry_window"]["transition"] != expected:
            raise ContractError("entry_window_transition_mismatch", "transition does not match event type")
    if evidence["geometry"] is not None:
        _validate_geometry(evidence["geometry"], document["hypothesis"])
    return document


def _normalized_semantic(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractError("non_finite_number", "semantic evidence must be finite")
        decimal = Decimal(str(value))
        rendered = format(decimal.normalize(), "f")
        return "0" if rendered in {"-0", "-0.0"} else rendered
    if isinstance(value, list):
        return [_normalized_semantic(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalized_semantic(value[key]) for key in sorted(value)}
    raise ContractError("semantic_value_type", f"unsupported value: {type(value).__name__}")


def _stable_setup_id(document: dict) -> str | None:
    origin = document["setup_origin"]
    snr = document["evidence"]["snr"]
    hypothesis = document["hypothesis"]
    if origin is None or snr is None or hypothesis is None:
        return None
    inputs = {
        "symbol": document["symbol"],
        "aoi_id": origin["aoi_id"],
        "snr_identity": snr["identity"],
        "hypothesis": hypothesis,
        "setup_origin": origin["origin_id"],
    }
    return "setup_" + hashlib.sha256(canonical_json_bytes(inputs)).hexdigest()[:32]


def semantic_evidence_projection(document: dict, *, setup_id: str | None = None) -> dict:
    """Return the exact metadata-insensitive evidence projection for V1 dedupe."""
    validate_wire_event_v1(document)
    evidence = document["evidence"]
    projection = {
        "projection_version": PROJECTION_VERSION,
        "setup_id": _stable_setup_id(document) if setup_id is None else setup_id,
        "event_class": document["event_class"],
        "event_type": document["event_type"],
        "path": document["path"],
        "hypothesis": document["hypothesis"],
        "snr": evidence["snr"],
        "hpa": sorted(evidence["hpa"], key=lambda item: _TIMEFRAME_ORDER[item["timeframe"]]),
        "momentum": sorted(evidence["momentum"], key=lambda item: _TIMEFRAME_ORDER[item["timeframe"]]),
        "rejection": evidence["rejection"],
        "break": evidence["break"],
        "invalidation": evidence["invalidation"],
        "expiry": evidence["expiry"],
        "entry_window": evidence["entry_window"],
        "trigger": evidence["trigger"],
        "geometry": evidence["geometry"],
    }
    # Top-level occurred_at is intentionally absent. Event-specific evidence
    # time participates only inside the relevant trigger/transition object.
    return _normalized_semantic(projection)


def canonicalize_wire_event_v1(
    document: dict,
    *,
    raw_bytes: bytes,
    receipt_id: str,
    received_at: str,
    transport_identity: str,
    canonicalized_at: str,
    replay_clock: str | None = None,
    known_receipt_keys: AbstractSet[tuple[str, str]] = frozenset(),
    known_semantic_hashes: AbstractSet[str] = frozenset(),
    prior_canonical_event_ids: Iterable[str] = (),
) -> dict:
    """Build a trusted Canonical Event V1 from exact received bytes."""
    validate_wire_event_v1(document)
    if len(raw_bytes) > MAX_DOCUMENT_BYTES:
        raise ContractError("raw_document_too_large", f"maximum is {MAX_DOCUMENT_BYTES} bytes")
    parsed = _json_no_duplicate_keys(raw_bytes)
    if parsed != document:
        raise ContractError("raw_wire_mismatch", "raw bytes do not decode to the supplied wire event")
    received_time = _strict_utc(received_at, "$.receipt.received_at")
    canonicalized_time = _strict_utc(canonicalized_at, "$.audit.canonicalized_at")
    if canonicalized_time < received_time:
        raise ContractError("canonicalized_before_received", "canonicalized_at precedes received_at")
    if replay_clock is not None:
        _strict_utc(replay_clock, "$.audit.replay_clock")

    content_hash = _sha256(canonical_json_bytes(document))
    setup_id = _stable_setup_id(document)
    projection = semantic_evidence_projection(document, setup_id=setup_id)
    semantic_hash = _sha256(canonical_json_bytes(projection))
    canonical_event_id = "cevt_" + content_hash.removeprefix("sha256:")
    exact_duplicate = (transport_identity, content_hash) in known_receipt_keys
    semantic_duplicate = semantic_hash in known_semantic_hashes
    if exact_duplicate:
        status, reasons = "DUPLICATE", ["EXACT_RECEIPT_DUPLICATE"]
    elif semantic_duplicate:
        status, reasons = "DUPLICATE", ["SEMANTIC_EVIDENCE_DUPLICATE"]
    else:
        status, reasons = "ACCEPTED", ["VALIDATED"]
    actionable = status == "ACCEPTED"
    canonical = {
        "contract_family": "PROJECT_A_CANONICAL_EVENT",
        "schema_version": "1.0",
        "source_wire_version": document["schema_version"],
        "wire_event": deepcopy(document),
        "receipt": {
            "receipt_id": receipt_id,
            "received_at": received_at,
            "transport_identity": transport_identity,
            "raw_content_hash": _sha256(raw_bytes),
        },
        "canonical_event_id": canonical_event_id,
        "canonical_content_hash": content_hash,
        "semantic_evidence_hash": semantic_hash,
        "setup_id": setup_id,
        "correlation_id": document["correlation_id"],
        "causation_id": document["causation_id"],
        "validation": {
            "status": status,
            "reason_codes": reasons,
            "state_mutation_allowed": actionable and document["event_class"] == "LIFECYCLE",
            "dispatch_allowed": actionable and document["event_class"] == "ANALYSIS_READY",
        },
        "dedupe": {
            "exact_receipt_duplicate": exact_duplicate,
            "semantic_evidence_duplicate": semantic_duplicate,
            "prior_canonical_event_ids": list(prior_canonical_event_ids),
        },
        "execution_profile": {
            "symbol": document["symbol"],
            "base_tf": document["base_tf"],
            "mode": document["mode"],
            "execution_environment": document["execution_environment"],
            "live_execution": document["live_execution"],
            "rr": 1.0,
        },
        "audit": {
            "canonicalized_at": canonicalized_at,
            "validator_version": VALIDATOR_VERSION,
            "receipt_provenance": "TRUSTED_INGRESS",
            "replay_clock": replay_clock,
            "migration": None,
        },
    }
    return validate_canonical_event_v1(canonical)


def validate_canonical_event_v1(document: dict) -> dict:
    """Validate Canonical Event V1 and recompute every deterministic binding."""
    validate_contract(PROJECT_A_CANONICAL_EVENT_V1, document)
    wire = validate_wire_event_v1(document["wire_event"])
    received_time = _strict_utc(document["receipt"]["received_at"], "$.receipt.received_at")
    canonicalized_time = _strict_utc(document["audit"]["canonicalized_at"], "$.audit.canonicalized_at")
    if canonicalized_time < received_time:
        raise ContractError("canonicalized_before_received", "canonicalized_at precedes received_at")
    if document["audit"]["replay_clock"] is not None:
        _strict_utc(document["audit"]["replay_clock"], "$.audit.replay_clock")

    expected_content_hash = _sha256(canonical_json_bytes(wire))
    expected_canonical_id = "cevt_" + expected_content_hash.removeprefix("sha256:")
    expected_setup_id = _stable_setup_id(wire)
    expected_semantic_hash = _sha256(
        canonical_json_bytes(semantic_evidence_projection(wire, setup_id=expected_setup_id))
    )
    checks = {
        "canonical_content_hash_mismatch": document["canonical_content_hash"] == expected_content_hash,
        "canonical_event_id_mismatch": document["canonical_event_id"] == expected_canonical_id,
        "setup_id_mismatch": document["setup_id"] == expected_setup_id,
        "semantic_evidence_hash_mismatch": document["semantic_evidence_hash"] == expected_semantic_hash,
        "correlation_id_mismatch": document["correlation_id"] == wire["correlation_id"],
        "causation_id_mismatch": document["causation_id"] == wire["causation_id"],
    }
    for code, passed in checks.items():
        if not passed:
            raise ContractError(code, "canonical field does not match trusted recomputation")

    profile = document["execution_profile"]
    for field in ("symbol", "base_tf", "mode", "execution_environment", "live_execution"):
        if profile[field] != wire[field]:
            raise ContractError("execution_profile_mismatch", f"{field} differs from wire event")
    duplicate = document["dedupe"]["exact_receipt_duplicate"] or document["dedupe"]["semantic_evidence_duplicate"]
    if duplicate != (document["validation"]["status"] == "DUPLICATE"):
        raise ContractError("dedupe_status_mismatch", "dedupe flags and validation status disagree")
    if duplicate and (document["validation"]["state_mutation_allowed"] or document["validation"]["dispatch_allowed"]):
        raise ContractError("duplicate_side_effect", "duplicate events cannot mutate state or dispatch")
    accepted = document["validation"]["status"] == "ACCEPTED"
    expected_state_mutation = accepted and wire["event_class"] == "LIFECYCLE"
    expected_dispatch = accepted and wire["event_class"] == "ANALYSIS_READY"
    if document["validation"]["state_mutation_allowed"] != expected_state_mutation:
        raise ContractError("state_mutation_binding", "state mutation does not match validated class")
    if document["validation"]["dispatch_allowed"] != expected_dispatch:
        raise ContractError("dispatch_binding", "dispatch does not match validated class")
    return document


def validate_legacy_event_v0_2(document: dict) -> dict:
    """Call the frozen Event 0.2 validator without changing or enriching it."""
    return validate_contract(EVENT_SCHEMA_V0_2, document)


def _legacy_receipt(receipt_metadata: dict | None) -> tuple[str, str | None]:
    if receipt_metadata is None:
        return "LEGACY_UNVERIFIED", None
    if set(receipt_metadata) != {"receipt_id", "received_at", "provenance"}:
        raise ContractError("legacy_receipt_shape", "receipt metadata fields are exact")
    if receipt_metadata["provenance"] != "LEGACY_TRUSTED":
        raise ContractError("legacy_receipt_provenance", "trusted legacy provenance is required")
    if not re.fullmatch(r"rcpt_[A-Za-z0-9._:-]{8,120}", receipt_metadata["receipt_id"]):
        raise ContractError("legacy_receipt_id", "invalid receipt_id")
    _strict_utc(receipt_metadata["received_at"], "$.receipt_metadata.received_at")
    return "LEGACY_TRUSTED", receipt_metadata["received_at"]


def read_project_a_event(document: dict, *, legacy_receipt_metadata: dict | None = None) -> dict:
    """Select exactly one registered event reader and fail closed on ambiguity."""
    if not isinstance(document, dict):
        raise ContractError("document_type", "document must be a JSON object")
    version = document.get("schema_version")
    family = document.get("contract_family")
    if version == "0.2" and family is None:
        validate_legacy_event_v0_2(document)
        provenance, trusted_received_at = _legacy_receipt(legacy_receipt_metadata)
        unsupported = document["event_type"] in _UNSUPPORTED_V02_LIFECYCLE
        lifecycle_mutation = (
            document["event_type"] == "SETUP_INVALIDATED"
            and document["disposition"]["status"] == "STRUCTURAL_BREAK"
        ) or (
            document["event_type"] == "SETUP_EXPIRED"
            and document["disposition"]["status"] == "EXPIRED"
        )
        return {
            "contract": EVENT_SCHEMA_V0_2,
            "status": "UNSUPPORTED" if unsupported else "ACCEPTED",
            "reason_code": UNSUPPORTED_LIFECYCLE_V02 if unsupported else "LEGACY_V02_VALIDATED",
            "state_mutation_allowed": lifecycle_mutation and not unsupported,
            "dispatch_allowed": document["event_class"] == "ANALYSIS_READY" and not unsupported,
            "receipt_provenance": provenance,
            "trusted_received_at": trusted_received_at,
            "legacy_declared_received_at": document["received_at"],
            "document": document,
        }
    if version == "1.0" and family == "PROJECT_A_WIRE_EVENT":
        if legacy_receipt_metadata is not None:
            raise ContractError("receipt_metadata_wrong_family", "legacy receipt metadata is V0.2-only")
        validate_wire_event_v1(document)
        return {"contract": PROJECT_A_WIRE_EVENT_V1, "status": "ACCEPTED", "document": document}
    if version == "1.0" and family == "PROJECT_A_CANONICAL_EVENT":
        if legacy_receipt_metadata is not None:
            raise ContractError("receipt_metadata_wrong_family", "legacy receipt metadata is V0.2-only")
        validate_canonical_event_v1(document)
        return {"contract": PROJECT_A_CANONICAL_EVENT_V1, "status": document["validation"]["status"], "document": document}
    raise ContractError("unknown_event_contract", "unknown or ambiguous event family/version")
