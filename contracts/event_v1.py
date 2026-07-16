"""Reader-only Project A Event V1 trust-boundary foundation.

JSON Schema validation establishes document shape only.  Receipt, dedupe,
validation, mutation, dispatch, and audit authority exist only on the frozen
runtime wrappers produced by the trusted constructor or verifier below.  No V1
writer or external endpoint is enabled by this module.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Iterable, Mapping

from .registry import (
    EVENT_SCHEMA_V0_2,
    PROJECT_A_CANONICAL_EVENT_V1,
    PROJECT_A_WIRE_EVENT_V1,
)
from .validation import (
    MAX_DOCUMENT_BYTES,
    ContractError,
    canonical_json_bytes,
    validate_contract,
)

VALIDATOR_VERSION = "project-a-event-v1/1.1"
PROJECTION_VERSION = "project-a-evidence/1.1"
UNSUPPORTED_LIFECYCLE_V02 = "UNSUPPORTED_LIFECYCLE_V02"
MISSING_CANONICAL_SETUP_IDENTITY = "MISSING_CANONICAL_SETUP_IDENTITY"
_UTC_V1 = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z$")
_SAFE_RECEIPT_ID = re.compile(r"^rcpt_[A-Za-z0-9._:-]{8,120}$")
_SAFE_IDENTITY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,119}$")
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
_SEMANTIC_TIMESTAMP_KEYS = {
    "bar_close", "evidence_time", "started_at", "ended_at", "effective_at"
}
_RESERVED_EXTENSION_CONCEPTS = {
    "broker", "account", "order", "trade", "execution", "live", "mt5live",
    "endpoint", "webhook", "route", "routing", "receipt", "receivedat",
    "canonical", "hash", "validation", "dedupe", "dispatch", "retry", "audit",
    "permission", "statemutation", "secret", "token", "credential",
}
_TRUSTED_RUNTIME_MARKER = object()


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _strict_utc(value: str, field_name: str) -> datetime:
    if not isinstance(value, str) or not _UTC_V1.fullmatch(value):
        raise ContractError(
            "timestamp_not_rfc3339_utc",
            "expected UTC RFC 3339 with zero to three fractional digits",
            field_name,
        )
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)
    except ValueError as exc:
        raise ContractError("timestamp_invalid", str(exc), field_name) from exc


def _normalized_utc_millis(value: str, field_name: str) -> str:
    parsed = _strict_utc(value, field_name)
    return parsed.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _bounded_raw_hash(raw_bytes: bytes) -> str:
    if not isinstance(raw_bytes, bytes):
        raise ContractError("raw_bytes_required", "trusted ingress requires exact bytes")
    if len(raw_bytes) > MAX_DOCUMENT_BYTES:
        raise ContractError("raw_document_too_large", f"maximum is {MAX_DOCUMENT_BYTES} bytes")
    return _sha256(raw_bytes)


def _strict_json_object(raw_bytes: bytes) -> dict:
    """Hashing is performed by the caller before this decode/parse step."""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raise ContractError("wire_bom_forbidden", "UTF-8 BOM is prohibited")

    def pairs(items: Iterable[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise ContractError("duplicate_json_key", f"duplicate key: {key}")
            result[key] = value
        return result

    try:
        text = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ContractError("wire_not_utf8", str(exc)) from exc
    try:
        value = json.loads(
            text,
            object_pairs_hook=pairs,
            parse_int=Decimal,
            parse_float=Decimal,
            parse_constant=lambda token: (_ for _ in ()).throw(
                ContractError("non_finite_number", token)
            ),
        )
    except ContractError:
        raise
    except (json.JSONDecodeError, ValueError) as exc:
        raise ContractError("wire_json_invalid", str(exc)) from exc
    if not isinstance(value, dict):
        raise ContractError("wire_json_object_required", "Wire Event V1 must be one JSON object")
    return value


def _document_copy(value: Mapping[str, Any]) -> dict:
    return deepcopy(dict(value))


@dataclass(frozen=True)
class ParsedWireEventV1:
    """Shape-valid Wire V1 data; this wrapper carries no receipt authority."""

    _document: dict = field(repr=False)
    observed_raw_content_hash: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "_document", deepcopy(self._document))

    @property
    def document(self) -> dict:
        return deepcopy(self._document)


@dataclass(frozen=True)
class CanonicalEventV1Document:
    """Shape-valid canonical JSON document with explicitly no trusted authority."""

    _document: dict = field(repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_document", deepcopy(self._document))

    @property
    def document(self) -> dict:
        return deepcopy(self._document)


@dataclass(frozen=True, init=False)
class TrustedCanonicalEventV1:
    """Authority-bearing runtime value; construction requires a private marker."""

    _document: dict = field(repr=False)
    _authority_marker: object = field(repr=False, compare=False)

    def __init__(self, document: dict, authority_marker: object) -> None:
        if authority_marker is not _TRUSTED_RUNTIME_MARKER:
            raise ContractError("trusted_factory_required", "trusted events require the factory")
        object.__setattr__(self, "_document", deepcopy(document))
        object.__setattr__(self, "_authority_marker", authority_marker)

    @property
    def document(self) -> dict:
        return deepcopy(self._document)

    def __getitem__(self, key: str) -> Any:
        return deepcopy(self._document[key])


@dataclass(frozen=True, init=False)
class TrustedReceiptContext:
    """Non-JSON authority minted only by trusted ingress/replay infrastructure."""

    receipt_id: str
    received_at: str
    transport_identity: str
    source_adapter_identity: str
    receipt_provenance: str
    raw_content_hash: str
    immutable_raw_reference: str
    canonicalized_at: str
    replay_clock: str | None
    transport_attempt_id: str | None
    _authority_marker: object = field(repr=False, compare=False)

    def __init__(
        self,
        *,
        receipt_id: str,
        received_at: str,
        transport_identity: str,
        source_adapter_identity: str,
        receipt_provenance: str,
        raw_content_hash: str,
        immutable_raw_reference: str,
        canonicalized_at: str,
        replay_clock: str | None,
        transport_attempt_id: str | None,
        authority_marker: object,
    ) -> None:
        if authority_marker is not _TRUSTED_RUNTIME_MARKER:
            raise ContractError("trusted_receipt_factory_required", "receipt context is not caller data")
        for name, value in locals().copy().items():
            if name not in {"self", "authority_marker"}:
                object.__setattr__(self, name, value)
        object.__setattr__(self, "_authority_marker", authority_marker)


def _issue_trusted_receipt_context(
    raw_bytes: bytes,
    *,
    receipt_id: str,
    received_at: str,
    transport_identity: str,
    source_adapter_identity: str,
    immutable_raw_reference: str,
    canonicalized_at: str,
    replay_clock: str | None = None,
    transport_attempt_id: str | None = None,
) -> TrustedReceiptContext:
    """Internal ingress hook: bind/hash bytes before any decode or JSON parse."""
    raw_hash = _bounded_raw_hash(raw_bytes)
    if not _SAFE_RECEIPT_ID.fullmatch(receipt_id):
        raise ContractError("trusted_receipt_id", "invalid trusted receipt_id")
    for name, value in {
        "transport_identity": transport_identity,
        "source_adapter_identity": source_adapter_identity,
        "immutable_raw_reference": immutable_raw_reference,
    }.items():
        if not isinstance(value, str) or not _SAFE_IDENTITY.fullmatch(value):
            raise ContractError("trusted_receipt_identity", f"invalid {name}")
    received = _strict_utc(received_at, "$.trusted_receipt.received_at")
    canonicalized = _strict_utc(canonicalized_at, "$.trusted_receipt.canonicalized_at")
    if canonicalized < received:
        raise ContractError("canonicalized_before_received", "canonicalized_at precedes received_at")
    if replay_clock is not None:
        _strict_utc(replay_clock, "$.trusted_receipt.replay_clock")
    if transport_attempt_id is not None and not _SAFE_IDENTITY.fullmatch(transport_attempt_id):
        raise ContractError("trusted_receipt_identity", "invalid transport_attempt_id")
    return TrustedReceiptContext(
        receipt_id=receipt_id,
        received_at=received_at,
        transport_identity=transport_identity,
        source_adapter_identity=source_adapter_identity,
        receipt_provenance="TRUSTED_INGRESS",
        raw_content_hash=raw_hash,
        immutable_raw_reference=immutable_raw_reference,
        canonicalized_at=canonicalized_at,
        replay_clock=replay_clock,
        transport_attempt_id=transport_attempt_id,
        authority_marker=_TRUSTED_RUNTIME_MARKER,
    )


@dataclass(frozen=True)
class DedupeDecision:
    exact_receipt_duplicate: bool
    semantic_evidence_duplicate: bool
    prior_canonical_event_ids: tuple[str, ...]


class DedupeAuthorityUnavailable(RuntimeError):
    pass


class DedupeAuthority(ABC):
    """Required durable authority contract; absence/unavailability fails closed."""

    @property
    @abstractmethod
    def durable(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def evaluate_and_record(
        self,
        *,
        receipt_id: str,
        transport_identity: str,
        canonical_content_hash: str,
        semantic_evidence_hash: str,
        canonical_event_id: str,
    ) -> DedupeDecision:
        raise NotImplementedError

    @abstractmethod
    def decision_for(
        self,
        *,
        receipt_id: str,
        transport_identity: str,
        canonical_content_hash: str,
        semantic_evidence_hash: str,
        canonical_event_id: str,
    ) -> DedupeDecision:
        raise NotImplementedError


class InMemoryDedupeAuthority(DedupeAuthority):
    """Deterministic offline-test/replay implementation, never a production store."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self._exact: dict[tuple[str, str], list[str]] = {}
        self._semantic: dict[str, list[str]] = {}
        self._receipts: dict[str, tuple[tuple[str, str, str], DedupeDecision]] = {}

    @property
    def durable(self) -> bool:
        return False

    def _require_available(self) -> None:
        if not self.available:
            raise DedupeAuthorityUnavailable("dedupe authority unavailable")

    def evaluate_and_record(
        self,
        *,
        receipt_id: str,
        transport_identity: str,
        canonical_content_hash: str,
        semantic_evidence_hash: str,
        canonical_event_id: str,
    ) -> DedupeDecision:
        self._require_available()
        if receipt_id in self._receipts:
            raise ContractError("duplicate_receipt_id", "receipt_id already recorded")
        exact_key = (transport_identity, canonical_content_hash)
        exact_ids = self._exact.get(exact_key, [])
        semantic_ids = self._semantic.get(semantic_evidence_hash, [])
        decision = DedupeDecision(
            bool(exact_ids),
            bool(semantic_ids),
            tuple(dict.fromkeys([*exact_ids, *semantic_ids]))[:16],
        )
        identity = (transport_identity, canonical_content_hash, semantic_evidence_hash)
        self._receipts[receipt_id] = (identity, decision)
        self._exact.setdefault(exact_key, []).append(canonical_event_id)
        self._semantic.setdefault(semantic_evidence_hash, []).append(canonical_event_id)
        return decision

    def decision_for(
        self,
        *,
        receipt_id: str,
        transport_identity: str,
        canonical_content_hash: str,
        semantic_evidence_hash: str,
        canonical_event_id: str,
    ) -> DedupeDecision:
        self._require_available()
        stored = self._receipts.get(receipt_id)
        if stored is None:
            raise ContractError("dedupe_receipt_not_recorded", "receipt has no durable decision")
        identity, decision = stored
        expected = (transport_identity, canonical_content_hash, semantic_evidence_hash)
        if identity != expected:
            raise ContractError("dedupe_identity_mismatch", "durable dedupe identity differs")
        return decision


def _require_dedupe_authority(
    authority: DedupeAuthority | None,
    context: TrustedReceiptContext,
) -> DedupeAuthority:
    if not isinstance(authority, DedupeAuthority):
        raise ContractError("dedupe_authority_required", "trusted processing requires dedupe authority")
    if not authority.durable and context.replay_clock is None:
        raise ContractError(
            "durable_dedupe_authority_required",
            "non-replay trusted ingress requires a durable dedupe authority",
        )
    return authority


def _dedupe_call(callable_, **kwargs) -> DedupeDecision:
    try:
        return callable_(**kwargs)
    except DedupeAuthorityUnavailable as exc:
        raise ContractError("dedupe_authority_unavailable", str(exc)) from exc


def _validate_extension_safety(document: Mapping[str, Any]) -> None:
    bags = (
        ("$.extensions", document.get("extensions")),
        ("$.source.diagnostics", document.get("source", {}).get("diagnostics")
         if isinstance(document.get("source"), Mapping) else None),
    )
    for path, bag in bags:
        if not isinstance(bag, Mapping):
            continue
        for key, value in bag.items():
            normalized_key = re.sub(r"[^a-z0-9]", "", str(key).lower())
            if any(concept in normalized_key for concept in _RESERVED_EXTENSION_CONCEPTS):
                raise ContractError("reserved_extension_key", "control-like extension key is prohibited", f"{path}.{key}")
            if isinstance(value, str):
                normalized_value = re.sub(r"[^a-z0-9]", "", value.lower())
                if any(concept in normalized_value for concept in _RESERVED_EXTENSION_CONCEPTS):
                    raise ContractError("reserved_extension_value", "control-like extension value is prohibited", f"{path}.{key}")


def _validate_unique_timeframes(items: list[dict], field_name: str) -> None:
    values = [item["timeframe"] for item in items]
    if len(values) != len(set(values)):
        raise ContractError("duplicate_timeframe_evidence", "timeframe entries must be unique", field_name)


def _validate_geometry(geometry: dict, hypothesis: str | None) -> None:
    direction = geometry["direction"]
    entry, sl, tp = geometry["entry"], geometry["sl"], geometry["tp"]
    if hypothesis is not None and direction != hypothesis:
        raise ContractError("geometry_hypothesis_mismatch", "geometry direction must match hypothesis")
    if direction == "LONG" and not (sl < entry < tp):
        raise ContractError("trade_geometry", "LONG requires sl < entry < tp")
    if direction == "SHORT" and not (tp < entry < sl):
        raise ContractError("trade_geometry", "SHORT requires tp < entry < sl")
    if Decimal(str(abs(tp - entry))) != Decimal(str(abs(entry - sl))):
        raise ContractError("rr_not_one_to_one", "geometry must be exactly 1:1")


def _validate_semantic_timestamps(value: Any, path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if key in _SEMANTIC_TIMESTAMP_KEYS:
                _strict_utc(child, child_path)
            else:
                _validate_semantic_timestamps(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _validate_semantic_timestamps(child, f"{path}[{index}]")


def validate_wire_event_v1_shape(document: dict) -> dict:
    """Validate Wire V1 syntax/shape/producer semantics without granting authority."""
    if not isinstance(document, dict):
        raise ContractError("document_type", "document must be a JSON object")
    _validate_extension_safety(document)
    validate_contract(PROJECT_A_WIRE_EVENT_V1, document)
    _validate_semantic_timestamps(document["evidence"], "$.evidence")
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
        for name in ("hypothesis", "path"):
            if document[name] is None:
                raise ContractError(f"analysis_ready_{name}_required", f"{name} is required")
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
        "SNR_REJECTION_READY": "rejection", "SNR_BREAK_READY": "break",
        "SETUP_INVALIDATED": "invalidation", "THESIS_INVALIDATED": "invalidation",
        "SETUP_EXPIRED": "expiry", "ENTRY_WINDOW_OPEN": "entry_window",
        "ENTRY_WINDOW_CLOSED": "entry_window",
    }
    required = required_evidence.get(document["event_type"])
    if required and evidence[required] is None:
        raise ContractError("event_evidence_required", f"{document['event_type']} requires {required}")
    if evidence["entry_window"] is not None and document["event_type"] in {"ENTRY_WINDOW_OPEN", "ENTRY_WINDOW_CLOSED"}:
        expected = "OPEN" if document["event_type"] == "ENTRY_WINDOW_OPEN" else "CLOSED"
        if evidence["entry_window"]["transition"] != expected:
            raise ContractError("entry_window_transition_mismatch", "transition does not match event type")
    if evidence["geometry"] is not None:
        _validate_geometry(evidence["geometry"], document["hypothesis"])
    return document


def parse_wire_event_v1_bytes(raw_bytes: bytes) -> ParsedWireEventV1:
    """Hash exact bounded bytes first, then strictly decode, parse, and shape-check."""
    raw_hash = _bounded_raw_hash(raw_bytes)
    parsed = _strict_json_object(raw_bytes)
    validate_wire_event_v1_shape(parsed)
    return ParsedWireEventV1(parsed, observed_raw_content_hash=raw_hash)


def _normalized_semantic(value: Any, key: str | None = None) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, str):
        return _normalized_utc_millis(value, f"$.semantic.{key}") if key in _SEMANTIC_TIMESTAMP_KEYS else value
    if isinstance(value, (int, float, Decimal)):
        rendered = canonical_json_bytes(value).decode("utf-8")
        return rendered
    if isinstance(value, list):
        return [_normalized_semantic(item) for item in value]
    if isinstance(value, Mapping):
        return {name: _normalized_semantic(value[name], name) for name in sorted(value)}
    raise ContractError("semantic_value_type", f"unsupported value: {type(value).__name__}")


def _stable_setup_id(document: dict) -> str | None:
    origin = document["setup_origin"]
    snr = document["evidence"]["snr"]
    hypothesis = document["hypothesis"]
    if origin is None or snr is None or hypothesis is None:
        return None
    inputs = {
        "symbol": document["symbol"], "aoi_id": origin["aoi_id"],
        "snr_identity": snr["identity"], "hypothesis": hypothesis,
        "setup_origin": origin["origin_id"],
    }
    return "setup_" + hashlib.sha256(canonical_json_bytes(inputs)).hexdigest()[:32]


def semantic_evidence_projection(document: dict, *, setup_id: str | None = None) -> dict:
    """Return metadata-insensitive evidence with fixed millisecond UTC timestamps."""
    validate_wire_event_v1_shape(document)
    evidence = document["evidence"]
    projection = {
        "projection_version": PROJECTION_VERSION,
        "setup_id": _stable_setup_id(document) if setup_id is None else setup_id,
        "event_class": document["event_class"], "event_type": document["event_type"],
        "path": document["path"], "hypothesis": document["hypothesis"],
        "snr": evidence["snr"],
        "hpa": sorted(evidence["hpa"], key=lambda item: _TIMEFRAME_ORDER[item["timeframe"]]),
        "momentum": sorted(evidence["momentum"], key=lambda item: _TIMEFRAME_ORDER[item["timeframe"]]),
        "rejection": evidence["rejection"], "break": evidence["break"],
        "invalidation": evidence["invalidation"], "expiry": evidence["expiry"],
        "entry_window": evidence["entry_window"], "trigger": evidence["trigger"],
        "geometry": evidence["geometry"],
    }
    return _normalized_semantic(projection)


def validate_canonical_event_v1_shape(document: dict) -> CanonicalEventV1Document:
    """Confirm canonical-document schema only; never confer trusted authority."""
    validate_contract(PROJECT_A_CANONICAL_EVENT_V1, document)
    return CanonicalEventV1Document(document)


def _identity_values(wire: dict) -> tuple[str, str | None, str, str, str]:
    canonical_hash = _sha256(canonical_json_bytes(wire))
    setup_id = _stable_setup_id(wire)
    semantic_hash = _sha256(canonical_json_bytes(semantic_evidence_projection(wire, setup_id=setup_id)))
    canonical_id = "cevt_" + canonical_hash.removeprefix("sha256:")
    return canonical_hash, setup_id, semantic_hash, canonical_id, wire["schema_version"]


def _derive_validation(wire: dict, setup_id: str | None, decision: DedupeDecision) -> dict:
    if wire["event_class"] == "LIFECYCLE" and setup_id is None:
        status, reasons = "REJECTED", [MISSING_CANONICAL_SETUP_IDENTITY]
    elif decision.exact_receipt_duplicate:
        status, reasons = "DUPLICATE", ["EXACT_RECEIPT_DUPLICATE"]
    elif decision.semantic_evidence_duplicate:
        status, reasons = "DUPLICATE", ["SEMANTIC_EVIDENCE_DUPLICATE"]
    else:
        status, reasons = "ACCEPTED", ["VALIDATED"]
    accepted = status == "ACCEPTED"
    return {
        "status": status,
        "reason_codes": reasons,
        "state_mutation_allowed": accepted and wire["event_class"] == "LIFECYCLE" and setup_id is not None,
        "dispatch_allowed": accepted and wire["event_class"] == "ANALYSIS_READY",
    }


def _build_canonical(
    wire: dict,
    context: TrustedReceiptContext,
    decision: DedupeDecision,
) -> dict:
    canonical_hash, setup_id, semantic_hash, canonical_id, source_version = _identity_values(wire)
    canonical = {
        "contract_family": "PROJECT_A_CANONICAL_EVENT", "schema_version": "1.0",
        "source_wire_version": source_version, "wire_event": deepcopy(wire),
        "receipt": {
            "receipt_id": context.receipt_id, "received_at": context.received_at,
            "transport_identity": context.transport_identity,
            "source_adapter_identity": context.source_adapter_identity,
            "raw_content_hash": context.raw_content_hash,
        },
        "canonical_event_id": canonical_id, "canonical_content_hash": canonical_hash,
        "semantic_evidence_hash": semantic_hash, "setup_id": setup_id,
        "correlation_id": wire["correlation_id"], "causation_id": wire["causation_id"],
        "validation": _derive_validation(wire, setup_id, decision),
        "dedupe": {
            "exact_receipt_duplicate": decision.exact_receipt_duplicate,
            "semantic_evidence_duplicate": decision.semantic_evidence_duplicate,
            "prior_canonical_event_ids": list(decision.prior_canonical_event_ids),
        },
        "execution_profile": {
            "symbol": wire["symbol"], "base_tf": wire["base_tf"], "mode": wire["mode"],
            "execution_environment": wire["execution_environment"],
            "live_execution": wire["live_execution"], "rr": Decimal("1"),
        },
        "audit": {
            "canonicalized_at": context.canonicalized_at,
            "validator_version": VALIDATOR_VERSION,
            "receipt_provenance": context.receipt_provenance,
            "immutable_raw_reference": context.immutable_raw_reference,
            "replay_clock": context.replay_clock,
            "migration": None,
        },
    }
    validate_canonical_event_v1_shape(canonical)
    return canonical


def _validate_trusted_context(context: TrustedReceiptContext) -> TrustedReceiptContext:
    if not isinstance(context, TrustedReceiptContext) or context._authority_marker is not _TRUSTED_RUNTIME_MARKER:
        raise ContractError("trusted_receipt_context_required", "caller dictionaries have no receipt authority")
    return context


def construct_trusted_canonical_event_v1(
    raw_bytes: bytes,
    trusted_receipt_context: TrustedReceiptContext,
    dedupe_authority: DedupeAuthority,
) -> TrustedCanonicalEventV1:
    """Construct authority from the exact byte receipt, context, and durable dedupe."""
    context = _validate_trusted_context(trusted_receipt_context)
    authority = _require_dedupe_authority(dedupe_authority, context)
    raw_hash = _bounded_raw_hash(raw_bytes)
    if raw_hash != context.raw_content_hash:
        raise ContractError("trusted_raw_receipt_mismatch", "bytes differ from trusted receipt context")
    parsed = parse_wire_event_v1_bytes(raw_bytes)
    wire = parsed.document
    canonical_hash, _, semantic_hash, canonical_id, _ = _identity_values(wire)
    decision = _dedupe_call(
        authority.evaluate_and_record,
        receipt_id=context.receipt_id,
        transport_identity=context.transport_identity,
        canonical_content_hash=canonical_hash,
        semantic_evidence_hash=semantic_hash,
        canonical_event_id=canonical_id,
    )
    return TrustedCanonicalEventV1(
        _build_canonical(wire, context, decision), _TRUSTED_RUNTIME_MARKER
    )


def _assert_trusted_document_matches(expected: dict, actual: dict) -> None:
    checks = [
        ("receipt_id_binding", actual["receipt"]["receipt_id"] == expected["receipt"]["receipt_id"]),
        ("received_at_binding", actual["receipt"]["received_at"] == expected["receipt"]["received_at"]),
        ("transport_identity_binding", actual["receipt"]["transport_identity"] == expected["receipt"]["transport_identity"]),
        ("source_adapter_identity_binding", actual["receipt"]["source_adapter_identity"] == expected["receipt"]["source_adapter_identity"]),
        ("raw_content_hash_mismatch", actual["receipt"]["raw_content_hash"] == expected["receipt"]["raw_content_hash"]),
        ("canonical_content_hash_mismatch", actual["canonical_content_hash"] == expected["canonical_content_hash"]),
        ("semantic_evidence_hash_mismatch", actual["semantic_evidence_hash"] == expected["semantic_evidence_hash"]),
        ("canonical_event_id_mismatch", actual["canonical_event_id"] == expected["canonical_event_id"]),
        ("setup_id_mismatch", actual["setup_id"] == expected["setup_id"]),
        ("correlation_id_mismatch", actual["correlation_id"] == expected["correlation_id"]),
        ("causation_id_mismatch", actual["causation_id"] == expected["causation_id"]),
        ("validation_authority_mismatch", actual["validation"] == expected["validation"]),
        ("dedupe_authority_mismatch", actual["dedupe"] == expected["dedupe"]),
        ("execution_profile_mismatch", actual["execution_profile"] == expected["execution_profile"]),
        ("audit_authority_mismatch", actual["audit"] == expected["audit"]),
        ("embedded_wire_mismatch", actual["wire_event"] == expected["wire_event"]),
    ]
    for code, passed in checks:
        if not passed:
            raise ContractError(code, "canonical document differs from trusted recomputation")
    if canonical_json_bytes(actual) != canonical_json_bytes(expected):
        raise ContractError("trusted_document_mismatch", "canonical document is not the trusted result")


def verify_trusted_canonical_event_v1(
    canonical_document: dict | CanonicalEventV1Document,
    raw_bytes: bytes,
    trusted_receipt_context: TrustedReceiptContext,
    dedupe_authority: DedupeAuthority,
) -> TrustedCanonicalEventV1:
    """Independently bind raw bytes/context and replay the durable dedupe decision."""
    context = _validate_trusted_context(trusted_receipt_context)
    authority = _require_dedupe_authority(dedupe_authority, context)
    actual = canonical_document.document if isinstance(canonical_document, CanonicalEventV1Document) else deepcopy(canonical_document)
    validate_canonical_event_v1_shape(actual)
    raw_hash = _bounded_raw_hash(raw_bytes)
    if raw_hash != context.raw_content_hash:
        raise ContractError("trusted_raw_receipt_mismatch", "bytes differ from trusted receipt context")
    wire = parse_wire_event_v1_bytes(raw_bytes).document
    canonical_hash, _, semantic_hash, canonical_id, _ = _identity_values(wire)
    decision = _dedupe_call(
        authority.decision_for,
        receipt_id=context.receipt_id,
        transport_identity=context.transport_identity,
        canonical_content_hash=canonical_hash,
        semantic_evidence_hash=semantic_hash,
        canonical_event_id=canonical_id,
    )
    expected = _build_canonical(wire, context, decision)
    _assert_trusted_document_matches(expected, actual)
    return TrustedCanonicalEventV1(expected, _TRUSTED_RUNTIME_MARKER)


def canonicalize_wire_event_v1(*args, **kwargs):
    """Disabled compatibility name: a caller mapping can never mint authority."""
    raise ContractError(
        "mapping_constructor_disabled",
        "use construct_trusted_canonical_event_v1 with exact bytes and trusted context",
    )


def validate_wire_event_v1(document: dict) -> dict:
    """Compatibility alias for shape-only validation; it grants no authority."""
    return validate_wire_event_v1_shape(document)


def validate_canonical_event_v1(document: dict) -> CanonicalEventV1Document:
    """Compatibility alias for shape-only validation; use trusted verification."""
    return validate_canonical_event_v1_shape(document)


def validate_legacy_event_v0_2(document: dict) -> dict:
    return validate_contract(EVENT_SCHEMA_V0_2, document)


def read_project_a_event(
    document: dict,
    *,
    raw_bytes: bytes | None = None,
    trusted_receipt_context: TrustedReceiptContext | None = None,
    dedupe_authority: DedupeAuthority | None = None,
    legacy_receipt_metadata: dict | None = None,
) -> dict:
    """Version-select shape readers; trusted canonical status needs all authorities."""
    if not isinstance(document, dict):
        raise ContractError("document_type", "document must be a JSON object")
    if legacy_receipt_metadata is not None:
        raise ContractError(
            "legacy_trusted_migration_disabled",
            "caller metadata cannot establish LEGACY_TRUSTED; no immutable adapter exists",
        )
    version, family = document.get("schema_version"), document.get("contract_family")
    if version == "0.2" and family is None:
        validate_legacy_event_v0_2(document)
        unsupported = document["event_type"] in _UNSUPPORTED_V02_LIFECYCLE
        return {
            "contract": EVENT_SCHEMA_V0_2,
            "status": "UNSUPPORTED" if unsupported else "SHAPE_VALID",
            "reason_code": UNSUPPORTED_LIFECYCLE_V02 if unsupported else "LEGACY_V02_UNVERIFIED",
            "state_mutation_allowed": False,
            "dispatch_allowed": False,
            "receipt_provenance": "LEGACY_UNVERIFIED",
            "trusted_received_at": None,
            "legacy_declared_received_at": document["received_at"],
            "document": document,
        }
    if version == "1.0" and family == "PROJECT_A_WIRE_EVENT":
        if any(value is not None for value in (raw_bytes, trusted_receipt_context, dedupe_authority)):
            raise ContractError("wire_reader_authority_forbidden", "Wire shape reader cannot grant authority")
        validate_wire_event_v1_shape(document)
        return {
            "contract": PROJECT_A_WIRE_EVENT_V1,
            "status": "SHAPE_VALID",
            "authority": "NONE",
            "document": ParsedWireEventV1(document),
        }
    if version == "1.0" and family == "PROJECT_A_CANONICAL_EVENT":
        supplied = [raw_bytes is not None, trusted_receipt_context is not None, dedupe_authority is not None]
        if any(supplied) and not all(supplied):
            raise ContractError("trusted_verification_context_incomplete", "raw bytes, receipt context, and dedupe authority are all required")
        if all(supplied):
            trusted = verify_trusted_canonical_event_v1(
                document, raw_bytes, trusted_receipt_context, dedupe_authority
            )
            return {
                "contract": PROJECT_A_CANONICAL_EVENT_V1,
                "status": trusted["validation"]["status"],
                "authority": "TRUSTED_VERIFIED",
                "document": trusted,
            }
        shaped = validate_canonical_event_v1_shape(document)
        return {
            "contract": PROJECT_A_CANONICAL_EVENT_V1,
            "status": "SHAPE_VALID",
            "authority": "NONE",
            "document": shaped,
        }
    raise ContractError("unknown_event_contract", "unknown or ambiguous event family/version")
