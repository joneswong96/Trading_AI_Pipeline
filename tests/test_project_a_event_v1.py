from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unicodedata
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from contracts import (
    EVENT_SCHEMA_V0_2,
    PROJECT_A_CANONICAL_EVENT_V1,
    PROJECT_A_WIRE_EVENT_V1,
    CanonicalEventV1Document,
    ContractError,
    InMemoryDedupeAuthority,
    ParsedWireEventV1,
    TrustedCanonicalEventV1,
    canonical_json,
    canonical_json_bytes,
    canonicalize_wire_event_v1,
    construct_trusted_canonical_event_v1,
    parse_wire_event_v1_bytes,
    read_project_a_event,
    semantic_evidence_projection,
    validate_canonical_event_v1_shape,
    validate_contract,
    validate_legacy_event_v0_2,
    validate_wire_event_v1_shape,
    verify_trusted_canonical_event_v1,
)
from contracts.event_v1 import (
    MISSING_CANONICAL_SETUP_IDENTITY,
    TrustedCanonicalEventV1 as TrustedType,
    TrustedReceiptContext,
    _issue_trusted_receipt_context,
)
from project_a import replay

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures" / "project_a"
KNOWN_PATH = FIXTURES / "event_v1_known_vectors.json"
MIGRATION_PATH = FIXTURES / "event_v1_migration_cases.json"
FROZEN_EVENT_HASH = "cc751d83d5648c167c663ec2a449ddb1650ae5f7507912303bd66253a7e8d6a4"
FROZEN_SCHEMA_HASH = "2b9f9ec23fbfaecd7bf161a5f29a2aa4f0ab2b4c128223d8fe3122402f1579ca"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def known() -> dict:
    return load(KNOWN_PATH)


def document(name: str) -> dict:
    return deepcopy(known()["documents"][name])


def issue_context(
    raw: bytes,
    suffix: str,
    *,
    transport_identity: str | None = None,
    attempt: str | None = None,
):
    return _issue_trusted_receipt_context(
        raw,
        receipt_id=f"rcpt_fixture_{suffix}",
        received_at="2026-07-16T02:00:00Z",
        transport_identity=transport_identity or f"provider_delivery_{suffix}",
        source_adapter_identity="offline_fixture_adapter_v1",
        immutable_raw_reference=f"receipt_store_{suffix}",
        canonicalized_at="2026-07-16T02:00:00.100Z",
        replay_clock="2026-07-16T03:00:00Z",
        transport_attempt_id=attempt,
    )


def construct(
    name: str,
    suffix: str = "20260716_0001",
    *,
    authority: InMemoryDedupeAuthority | None = None,
    raw: bytes | None = None,
    transport_identity: str | None = None,
    attempt: str | None = None,
):
    wire = document(name)
    raw = canonical_json_bytes(wire) if raw is None else raw
    context = issue_context(
        raw, suffix, transport_identity=transport_identity, attempt=attempt
    )
    authority = authority or InMemoryDedupeAuthority()
    trusted = construct_trusted_canonical_event_v1(raw, context, authority)
    return trusted, context, authority, raw


def sha256_canonical(value) -> str:
    return "sha256:" + hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def test_all_recorded_wire_vectors_are_shape_valid_without_trading_thresholds():
    for name, wire in known()["documents"].items():
        assert validate_wire_event_v1_shape(wire) is wire, name
    serialized = KNOWN_PATH.read_text(encoding="utf-8")
    for unratified in ('"0.60"', '"0.40"', '"0.3"', '"0.55"', '"expiry_bars"'):
        assert unratified not in serialized


def _apply_negative(vector: dict) -> dict:
    candidate = document(vector["base"])
    for key, value in vector.get("set", {}).items():
        candidate[key] = value
    if "remove" in vector:
        candidate.pop(vector["remove"])
    if vector.get("special") == "nan_trigger_price":
        candidate["evidence"]["trigger"]["price"] = float("nan")
    elif vector.get("special") == "infinity_trigger_price":
        candidate["evidence"]["trigger"]["price"] = float("inf")
    elif vector.get("special") == "oversized_extension":
        candidate["extensions"]["oversized"] = "x" * 4097
    return candidate


@pytest.mark.parametrize("vector", known()["negative_vectors"], ids=lambda item: item["name"])
def test_recorded_negative_vectors_fail_closed(vector):
    candidate = _apply_negative(vector)
    with pytest.raises(ContractError) as error:
        if vector["name"] in {"unknown_version", "ambiguous_v1"}:
            read_project_a_event(candidate)
        else:
            validate_wire_event_v1_shape(candidate)
    assert error.value.code == vector["error_code"]


def test_known_vectors_use_decimal_canonical_utf8_and_independent_hashlib():
    vectors = known()
    for name, expected in vectors["hash_vectors"].items():
        wire = vectors["documents"][name]
        assert sha256_canonical(wire) == expected["canonical_content_hash"]
        assert sha256_canonical(semantic_evidence_projection(wire)) == expected["semantic_evidence_hash"]
    assert canonical_json({"a": 1, "b": 1.0, "c": Decimal("1e0"), "d": -0.0}) == '{"a":1,"b":1,"c":1,"d":0}'


def test_provisional_htf_geometry_and_machine_local_fields_fail_closed_without_repair():
    ready = document("rejection_ready")
    ready["evidence"]["hpa"][0]["confirmation_state"] = "PROVISIONAL"
    with pytest.raises(ContractError) as provisional:
        validate_wire_event_v1_shape(ready)
    assert provisional.value.code == "provisional_htf_not_analysis_ready"

    geometry = document("rejection_ready")
    geometry["evidence"]["geometry"]["tp"] = 2420
    with pytest.raises(ContractError) as invalid:
        validate_wire_event_v1_shape(geometry)
    assert invalid.value.code == "rr_not_one_to_one"
    assert geometry["evidence"]["geometry"]["tp"] == 2420

    local = document("minimal_valid")
    local["setup_origin"] = {
        "origin_id": "origin_valid_001", "aoi_id": "aoi_valid_001",
        "local_path": "machine-local-value",
    }
    local["event_class"] = "SETUP_CANDIDATE"
    local["event_type"] = "SETUP_CANDIDATE"
    with pytest.raises(ContractError) as local_error:
        validate_wire_event_v1_shape(local)
    assert local_error.value.code in {"schema_additionalProperties", "schema_anyOf"}


def test_canonical_policy_is_not_rfc8785_and_unicode_is_not_nfc_normalized():
    composed = "é"
    decomposed = unicodedata.normalize("NFD", composed)
    assert composed != decomposed
    assert canonical_json({"text": composed}) != canonical_json({"text": decomposed})
    assert canonical_json({"n": 1}) == canonical_json({"n": 1.0})
    assert canonical_json({"n": -0.0}) == canonical_json({"n": 0})
    assert canonical_json({"n": 1e1}) == canonical_json({"n": 10})


def test_raw_byte_first_variants_change_raw_hash_not_canonical_hash():
    wire = document("rejection_ready")
    wire["extensions"]["fixture_note"] = "黃金"
    variants = [
        json.dumps(wire, ensure_ascii=False, separators=(",", ":")).encode(),
        json.dumps(wire, ensure_ascii=False, indent=2).encode(),
        json.dumps(wire, ensure_ascii=False, sort_keys=True).encode(),
        json.dumps(wire, ensure_ascii=True, sort_keys=True).encode(),
        json.dumps(wire, ensure_ascii=False, sort_keys=True).encode() + b"\r\n  ",
    ]
    parsed = [parse_wire_event_v1_bytes(raw) for raw in variants]
    assert len({item.observed_raw_content_hash for item in parsed}) == len(variants)
    assert len({sha256_canonical(item.document) for item in parsed}) == 1
    assert all(item.document["extensions"]["fixture_note"] == "黃金" for item in parsed)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b'{"schema_version":"1.0","schema_version":"1.0"}', "duplicate_json_key"),
        (b"\xff", "wire_not_utf8"),
        (b"\xef\xbb\xbf{}", "wire_bom_forbidden"),
        (b"{} trailing", "wire_json_invalid"),
        (b"[]", "wire_json_object_required"),
        (b'{"x":NaN}', "non_finite_number"),
        (b'{"x":Infinity}', "non_finite_number"),
    ],
)
def test_strict_raw_parser_rejects_invalid_receipts(raw, code):
    with pytest.raises(ContractError) as error:
        parse_wire_event_v1_bytes(raw)
    assert error.value.code == code


def test_raw_receipt_is_hashed_before_parse_and_retained_on_parse_failure():
    raw = b"\xff"
    context = issue_context(raw, "20260716_badparse")
    assert context.raw_content_hash == "sha256:" + hashlib.sha256(raw).hexdigest()
    with pytest.raises(ContractError, match="wire_not_utf8"):
        construct_trusted_canonical_event_v1(raw, context, InMemoryDedupeAuthority())


def test_raw_receipt_size_limit_fails_before_decode_or_parse():
    raw = b" " * 262_145
    with pytest.raises(ContractError) as error:
        parse_wire_event_v1_bytes(raw)
    assert error.value.code == "raw_document_too_large"


def test_mapping_cannot_substitute_for_bytes_or_restore_the_disabled_constructor():
    wire = document("minimal_valid")
    raw = canonical_json_bytes(wire)
    context = issue_context(raw, "20260716_mapping")
    with pytest.raises(ContractError, match="mapping_constructor_disabled"):
        canonicalize_wire_event_v1(wire, raw_bytes=raw)
    with pytest.raises(ContractError, match="raw_bytes_required"):
        construct_trusted_canonical_event_v1(wire, context, InMemoryDedupeAuthority())


def test_context_and_bytes_are_cryptographically_bound():
    raw_a = canonical_json_bytes(document("minimal_valid"))
    changed = document("minimal_valid")
    changed["producer_event_id"] = "wevt_xau_20260716_changed"
    raw_b = canonical_json_bytes(changed)
    context = issue_context(raw_a, "20260716_mismatch")
    with pytest.raises(ContractError) as error:
        construct_trusted_canonical_event_v1(raw_b, context, InMemoryDedupeAuthority())
    assert error.value.code == "trusted_raw_receipt_mismatch"


def test_trusted_clock_cannot_precede_received_at():
    raw = canonical_json_bytes(document("minimal_valid"))
    with pytest.raises(ContractError) as error:
        _issue_trusted_receipt_context(
            raw,
            receipt_id="rcpt_fixture_badclock_0001",
            received_at="2026-07-16T02:00:00Z",
            transport_identity="provider_delivery_badclock",
            source_adapter_identity="offline_fixture_adapter_v1",
            immutable_raw_reference="receipt_store_badclock",
            canonicalized_at="2026-07-16T01:59:59Z",
        )
    assert error.value.code == "canonicalized_before_received"


def test_caller_dict_and_direct_context_constructor_have_no_receipt_authority():
    raw = canonical_json_bytes(document("minimal_valid"))
    forged = {
        "receipt_id": "rcpt_forged_20260716_0001",
        "received_at": "2026-07-16T02:00:00Z",
        "transport_identity": "provider_delivery_forged",
    }
    with pytest.raises(ContractError, match="trusted_receipt_context_required"):
        construct_trusted_canonical_event_v1(raw, forged, InMemoryDedupeAuthority())
    with pytest.raises(ContractError, match="trusted_receipt_factory_required"):
        TrustedReceiptContext(
            receipt_id="rcpt_forged_20260716_0001", received_at="2026-07-16T02:00:00Z",
            transport_identity="provider_delivery_forged", source_adapter_identity="adapter_forged",
            receipt_provenance="TRUSTED_INGRESS", raw_content_hash="sha256:" + "0" * 64,
            immutable_raw_reference="store_forged", canonicalized_at="2026-07-16T02:00:00Z",
            replay_clock=None, transport_attempt_id=None, authority_marker=object(),
        )


def test_trusted_constructor_binds_receipt_hashes_profile_and_permissions():
    trusted, context, authority, raw = construct("rejection_ready")
    doc = trusted.document
    assert isinstance(trusted, TrustedCanonicalEventV1)
    assert doc["receipt"] == {
        "receipt_id": context.receipt_id,
        "received_at": context.received_at,
        "transport_identity": context.transport_identity,
        "source_adapter_identity": context.source_adapter_identity,
        "raw_content_hash": "sha256:" + hashlib.sha256(raw).hexdigest(),
    }
    assert doc["audit"]["immutable_raw_reference"] == context.immutable_raw_reference
    assert doc["execution_profile"] == {
        "symbol": "XAUUSD", "base_tf": "1m", "mode": "SHADOW",
        "execution_environment": "MT5_DEMO", "live_execution": False, "rr": Decimal("1"),
    }
    assert doc["validation"] == {
        "status": "ACCEPTED", "reason_codes": ["VALIDATED"],
        "state_mutation_allowed": False, "dispatch_allowed": True,
    }
    assert verify_trusted_canonical_event_v1(doc, raw, context, authority).document == doc


@pytest.mark.parametrize(
    "mutation",
    [
        ("receipt", "receipt_id", "rcpt_forged_20260716_9999"),
        ("receipt", "received_at", "2026-07-16T02:00:01Z"),
        ("receipt", "source_adapter_identity", "forged_adapter_v1"),
        ("receipt", "raw_content_hash", "sha256:" + "0" * 64),
        (None, "canonical_content_hash", "sha256:" + "0" * 64),
        (None, "semantic_evidence_hash", "sha256:" + "0" * 64),
        (None, "canonical_event_id", "cevt_" + "0" * 64),
        (None, "setup_id", "setup_" + "0" * 32),
        (None, "correlation_id", "corr_forged_20260716"),
        (None, "causation_id", "cause_forged_20260716"),
        ("validation", "status", "REJECTED"),
        ("validation", "reason_codes", ["FORGED_REASON"]),
        ("validation", "dispatch_allowed", False),
        ("validation", "state_mutation_allowed", True),
        ("dedupe", "exact_receipt_duplicate", True),
        ("dedupe", "semantic_evidence_duplicate", True),
        ("audit", "receipt_provenance", "LEGACY_TRUSTED"),
        ("audit", "immutable_raw_reference", "forged_store_ref"),
        ("audit", "canonicalized_at", "2026-07-16T02:00:00.200Z"),
        ("audit", "replay_clock", "2026-07-16T03:00:01Z"),
        ("audit", "migration", {"source_contract": "PROJECT_A_WIRE_EVENT_V1", "adapter_version": "forged/v1", "source_record_id": "forged_record"}),
        ("execution_profile", "rr", 2),
    ],
)
def test_every_trusted_field_tamper_rejects(mutation):
    trusted, context, authority, raw = construct("rejection_ready")
    forged = trusted.document
    parent, key, value = mutation
    target = forged if parent is None else forged[parent]
    target[key] = value
    with pytest.raises(ContractError):
        verify_trusted_canonical_event_v1(forged, raw, context, authority)


def test_embedded_wire_tampering_rejects_even_when_document_is_internally_shape_valid():
    trusted, context, authority, raw = construct("rejection_ready")
    forged = trusted.document
    forged["wire_event"]["producer_event_id"] = "wevt_xau_20260716_forged"
    with pytest.raises(ContractError):
        verify_trusted_canonical_event_v1(forged, raw, context, authority)


def test_duplicate_cannot_be_promoted_to_accepted_dispatch_or_mutation():
    authority = InMemoryDedupeAuthority()
    construct("rejection_ready", "20260716_dupe1", authority=authority, transport_identity="provider_delivery_dupe")
    duplicate, context, _, raw = construct(
        "rejection_ready", "20260716_dupe2", authority=authority,
        transport_identity="provider_delivery_dupe",
    )
    assert duplicate["validation"]["status"] == "DUPLICATE"
    forged = duplicate.document
    forged["dedupe"]["exact_receipt_duplicate"] = False
    forged["dedupe"]["semantic_evidence_duplicate"] = False
    forged["validation"] = {
        "status": "ACCEPTED", "reason_codes": ["VALIDATED"],
        "state_mutation_allowed": False, "dispatch_allowed": True,
    }
    with pytest.raises(ContractError):
        verify_trusted_canonical_event_v1(forged, raw, context, authority)
    read = read_project_a_event(forged)
    assert read["status"] == "SHAPE_VALID"
    assert read["authority"] == "NONE"


def test_trusted_wrapper_cannot_be_forged_with_public_json_or_marker():
    with pytest.raises(ContractError, match="trusted_factory_required"):
        TrustedType({}, object())


def test_dedupe_authority_is_required_and_unavailability_is_distinct():
    raw = canonical_json_bytes(document("minimal_valid"))
    context = issue_context(raw, "20260716_dedupe")
    with pytest.raises(ContractError) as missing:
        construct_trusted_canonical_event_v1(raw, context, None)
    assert missing.value.code == "dedupe_authority_required"
    with pytest.raises(ContractError) as unavailable:
        construct_trusted_canonical_event_v1(raw, context, InMemoryDedupeAuthority(available=False))
    assert unavailable.value.code == "dedupe_authority_unavailable"


def test_in_memory_dedupe_is_replay_only_and_cannot_back_trusted_ingress():
    raw = canonical_json_bytes(document("minimal_valid"))
    context = _issue_trusted_receipt_context(
        raw,
        receipt_id="rcpt_fixture_nondurable_0001",
        received_at="2026-07-16T02:00:00Z",
        transport_identity="provider_delivery_nondurable",
        source_adapter_identity="offline_fixture_adapter_v1",
        immutable_raw_reference="receipt_store_nondurable",
        canonicalized_at="2026-07-16T02:00:00.100Z",
        replay_clock=None,
    )
    with pytest.raises(ContractError) as error:
        construct_trusted_canonical_event_v1(raw, context, InMemoryDedupeAuthority())
    assert error.value.code == "durable_dedupe_authority_required"


def test_transport_attempt_metadata_is_not_stable_dedupe_identity():
    authority = InMemoryDedupeAuthority()
    first, _, _, _ = construct(
        "rejection_ready", "20260716_attempt1", authority=authority,
        transport_identity="provider_delivery_stable", attempt="attempt_001",
    )
    second, _, _, _ = construct(
        "rejection_ready", "20260716_attempt2", authority=authority,
        transport_identity="provider_delivery_stable", attempt="attempt_999",
    )
    assert first["validation"]["status"] == "ACCEPTED"
    assert second["dedupe"]["exact_receipt_duplicate"] is True
    assert second["validation"]["dispatch_allowed"] is False


def test_same_bytes_different_provider_key_is_semantic_not_exact_duplicate():
    authority = InMemoryDedupeAuthority()
    construct("rejection_ready", "20260716_key1", authority=authority, transport_identity="provider_key_one")
    second, _, _, _ = construct(
        "rejection_ready", "20260716_key2", authority=authority,
        transport_identity="provider_key_two",
    )
    assert second["dedupe"]["exact_receipt_duplicate"] is False
    assert second["dedupe"]["semantic_evidence_duplicate"] is True


@pytest.mark.parametrize("change", ["format", "producer_id", "emitted_at", "diagnostics", "spread", "optional_5s"])
def test_metadata_or_format_changes_do_not_dispatch_same_semantics_twice(change):
    authority = InMemoryDedupeAuthority()
    construct("rejection_ready", f"20260716_meta_{change}1", authority=authority)
    wire = document("rejection_ready")
    if change == "producer_id":
        wire["producer_event_id"] = "wevt_xau_20260716_metadata"
    elif change == "emitted_at":
        wire["emitted_at"] = "2026-07-16T01:01:02Z"
    elif change == "diagnostics":
        wire["source"]["diagnostics"] = {"build_note": "different"}
    elif change == "spread":
        wire["extensions"] = {"observed_spread_points": 9}
    elif change == "optional_5s":
        wire["extensions"] = {"optional_5s_arrow": "UP"}
    raw = json.dumps(wire, ensure_ascii=False, indent=2).encode() if change == "format" else canonical_json_bytes(wire)
    context = issue_context(raw, f"20260716_meta_{change}2")
    duplicate = construct_trusted_canonical_event_v1(raw, context, authority)
    assert duplicate["dedupe"]["semantic_evidence_duplicate"] is True
    assert duplicate["validation"]["dispatch_allowed"] is False


@pytest.mark.parametrize("name", ["rejection_new_reaction", "strong_break", "setup_invalidation", "setup_expiry"])
def test_genuine_reaction_break_invalidation_and_expiry_are_new_semantics(name):
    authority = InMemoryDedupeAuthority()
    baseline, _, _, _ = construct("rejection_ready", f"20260716_{name}1", authority=authority)
    candidate, _, _, _ = construct(name, f"20260716_{name}2", authority=authority)
    assert candidate["semantic_evidence_hash"] != baseline["semantic_evidence_hash"]
    assert candidate["validation"]["status"] == "ACCEPTED"
    if candidate["wire_event"]["event_class"] == "LIFECYCLE":
        assert candidate["validation"]["state_mutation_allowed"] is True


def _rewrite_semantic_timestamps(value, replacement):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"bar_close", "evidence_time", "started_at", "ended_at", "effective_at"}:
                value[key] = replacement(child)
            else:
                _rewrite_semantic_timestamps(child, replacement)
    elif isinstance(value, list):
        for child in value:
            _rewrite_semantic_timestamps(child, replacement)


def test_equivalent_rfc3339_fractional_forms_have_one_semantic_hash():
    base = document("rejection_ready")
    variants = []
    for suffix in ("Z", ".0Z", ".000Z"):
        candidate = deepcopy(base)
        _rewrite_semantic_timestamps(
            candidate,
            lambda value, suffix=suffix: value.split(".", 1)[0].removesuffix("Z") + suffix,
        )
        variants.append(candidate)
    projections = [semantic_evidence_projection(item) for item in variants]
    assert projections[0] == projections[1] == projections[2]
    assert all(".000Z" in canonical_json(projection) for projection in projections)


@pytest.mark.parametrize(
    ("timestamp", "expected_code"),
    [
        ("2026-07-16T01:01:00+00:00", "schema_anyOf"),
        ("2026-07-16T01:01:00.0001Z", "schema_anyOf"),
        ("2026-07-16T01:01:00", "schema_anyOf"),
        ("2026-07-16T01:01:60Z", "timestamp_invalid"),
        ("2026-02-30T01:01:00Z", "timestamp_invalid"),
    ],
)
def test_timestamp_offset_precision_timezone_leap_and_calendar_policy(timestamp, expected_code):
    wire = document("rejection_ready")
    wire["evidence"]["trigger"]["evidence_time"] = timestamp
    with pytest.raises(ContractError) as error:
        validate_wire_event_v1_shape(wire)
    assert error.value.code == expected_code


def test_historical_utc_timestamp_is_valid_and_normalized_to_millis():
    wire = document("rejection_ready")
    wire["evidence"]["trigger"]["evidence_time"] = "1999-12-31T23:59:59Z"
    projection = semantic_evidence_projection(wire)
    assert projection["trigger"]["evidence_time"] == "1999-12-31T23:59:59.000Z"


@pytest.mark.parametrize(
    "key",
    [
        "broker_route", "order_placement", "live_order", "mt5_live",
        "execution_mode", "dispatch_allowed", "validation_status", "received_at",
        "canonical_hash", "retry_route", "audit_override",
    ],
)
def test_extensions_reject_hidden_control_keys_case_and_separator_insensitively(key):
    wire = document("minimal_valid")
    wire["extensions"] = {key: True}
    with pytest.raises(ContractError) as error:
        validate_wire_event_v1_shape(wire)
    assert error.value.code == "reserved_extension_key"


def test_diagnostic_control_values_are_rejected_and_benign_values_never_affect_semantics():
    wire = document("rejection_ready")
    wire["source"]["diagnostics"] = {"build_note": "please dispatch_allowed true"}
    with pytest.raises(ContractError) as error:
        validate_wire_event_v1_shape(wire)
    assert error.value.code == "reserved_extension_value"
    benign = document("rejection_ready")
    benign["source"]["diagnostics"] = {"producer_latency_ms": 50}
    assert semantic_evidence_projection(benign) == semantic_evidence_projection(document("rejection_ready"))


def test_lifecycle_without_canonical_setup_identity_is_trusted_rejection_only():
    wire = document("setup_invalidation")
    wire["hypothesis"] = None
    wire["evidence"]["snr"] = None
    raw = canonical_json_bytes(wire)
    context = issue_context(raw, "20260716_missing_setup")
    trusted = construct_trusted_canonical_event_v1(raw, context, InMemoryDedupeAuthority())
    assert trusted["setup_id"] is None
    assert trusted["validation"] == {
        "status": "REJECTED", "reason_codes": [MISSING_CANONICAL_SETUP_IDENTITY],
        "state_mutation_allowed": False, "dispatch_allowed": False,
    }


def test_shape_types_and_trusted_types_are_visible_and_separate():
    trusted, context, authority, raw = construct("rejection_ready")
    shape = validate_canonical_event_v1_shape(trusted.document)
    assert isinstance(shape, CanonicalEventV1Document)
    assert not isinstance(shape, TrustedCanonicalEventV1)
    generic = validate_contract(PROJECT_A_CANONICAL_EVENT_V1, trusted.document)
    assert isinstance(generic, dict)
    assert read_project_a_event(trusted.document)["authority"] == "NONE"
    verified = read_project_a_event(
        trusted.document, raw_bytes=raw,
        trusted_receipt_context=context, dedupe_authority=authority,
    )
    assert verified["authority"] == "TRUSTED_VERIFIED"
    assert isinstance(verified["document"], TrustedCanonicalEventV1)
    wire_read = read_project_a_event(document("minimal_valid"))
    assert wire_read["status"] == "SHAPE_VALID"
    assert isinstance(wire_read["document"], ParsedWireEventV1)


def test_generic_reader_rejects_partial_trust_context_and_unknown_or_ambiguous_versions():
    trusted, _, _, raw = construct("rejection_ready")
    with pytest.raises(ContractError, match="trusted_verification_context_incomplete"):
        read_project_a_event(trusted.document, raw_bytes=raw)
    for candidate in ({"schema_version": "1.0"}, {"schema_version": "9.9"}):
        with pytest.raises(ContractError) as error:
            read_project_a_event(candidate)
        assert error.value.code == "unknown_event_contract"


def test_ordinary_legacy_reads_are_always_unverified_and_non_authoritative():
    frozen = load(FIXTURES / "event_cases.json")["accepted_alert"]["payload"]
    result = read_project_a_event(frozen)
    assert result["status"] == "SHAPE_VALID"
    assert result["receipt_provenance"] == "LEGACY_UNVERIFIED"
    assert result["trusted_received_at"] is None
    assert result["state_mutation_allowed"] is False
    assert result["dispatch_allowed"] is False
    with pytest.raises(ContractError) as error:
        read_project_a_event(
            frozen,
            legacy_receipt_metadata={
                "receipt_id": "rcpt_legacy_20260716_0001",
                "received_at": "2026-07-16T00:00:01.250Z",
                "provenance": "LEGACY_TRUSTED",
            },
        )
    assert error.value.code == "legacy_trusted_migration_disabled"


def test_migration_fixture_is_deterministic_non_production_and_has_no_trusted_legacy_case():
    migration = load(MIGRATION_PATH)
    assert migration["writer_enablement"] == "DISABLED"
    assert "LEGACY_TRUSTED" not in MIGRATION_PATH.read_text(encoding="utf-8")
    authority = InMemoryDedupeAuthority()
    for index, case in enumerate(migration["cases"]):
        prefix, locator = case["source"].split(":", 1)
        filename, path = locator.split("#", 1)
        value = load(FIXTURES / filename)
        for key in path.split("."):
            value = value[key]
        source = deepcopy(value)
        source.update(deepcopy(case.get("mutate", {})))
        if prefix == "frozen":
            result = read_project_a_event(source)
            for key, expected in case["expected"].items():
                assert result[key] == expected, case["name"]
            continue
        raw = canonical_json_bytes(source)
        receipt = case["receipt"]
        context = _issue_trusted_receipt_context(
            raw,
            receipt_id=receipt["receipt_id"], received_at=receipt["received_at"],
            transport_identity=receipt["transport_identity"],
            source_adapter_identity="migration_fixture_adapter_v1",
            immutable_raw_reference=f"migration_fixture_{index}",
            canonicalized_at=receipt["canonicalized_at"],
            replay_clock="2026-07-16T03:00:00Z",
        )
        result = construct_trusted_canonical_event_v1(raw, context, authority)
        expected = case["expected"]
        assert result["validation"]["status"] == expected["status"], case["name"]
        assert result["dedupe"]["exact_receipt_duplicate"] == expected["exact_receipt_duplicate"]
        assert result["validation"]["dispatch_allowed"] == expected["dispatch_allowed"]
        if "semantic_evidence_duplicate" in expected:
            assert result["dedupe"]["semantic_evidence_duplicate"] == expected["semantic_evidence_duplicate"]
        if "reason_code" in expected:
            assert result["validation"]["reason_codes"] == [expected["reason_code"]]


def test_cross_process_canonicalization_and_semantic_hash_are_stable():
    code = (
        "import hashlib,json; from pathlib import Path; "
        "from contracts import canonical_json_bytes,semantic_evidence_projection; "
        "d=json.loads(Path('fixtures/project_a/event_v1_known_vectors.json').read_text(encoding='utf-8'))"
        "['documents']['rejection_ready']; "
        "print(hashlib.sha256(canonical_json_bytes(d)).hexdigest()); "
        "print(hashlib.sha256(canonical_json_bytes(semantic_evidence_projection(d))).hexdigest())"
    )
    outputs = [subprocess.check_output([sys.executable, "-c", code], cwd=ROOT, text=True) for _ in range(2)]
    assert outputs[0] == outputs[1]


def test_frozen_v02_schema_fixture_and_validator_are_byte_identical_and_green():
    event_bytes = (FIXTURES / "event_cases.json").read_bytes()
    schema_bytes = (ROOT / "contracts" / "schemas" / "event_schema_v0_2.json").read_bytes()
    assert hashlib.sha256(event_bytes).hexdigest() == FROZEN_EVENT_HASH
    assert hashlib.sha256(schema_bytes).hexdigest() == FROZEN_SCHEMA_HASH
    cases = json.loads(event_bytes)
    assert validate_legacy_event_v0_2(cases["accepted_alert"]["payload"])
    assert validate_legacy_event_v0_2(cases["structural_break"]["payload"])
    assert validate_legacy_event_v0_2(cases["expired_event"]["payload"])


@pytest.mark.parametrize("event_type", ["ENTRY_WINDOW_OPEN", "ENTRY_WINDOW_CLOSED", "THESIS_INVALIDATED"])
def test_unsupported_v02_lifecycle_is_retained_without_mutation_or_dispatch(event_type):
    legacy = load(FIXTURES / "event_cases.json")["structural_break"]["payload"]
    legacy["event_type"] = event_type
    legacy["disposition"] = {
        "status": "INVALID", "reason_code": "UNSUPPORTED_TRANSITION",
        "detail": "V0.2 cannot apply this transition.",
    }
    result = read_project_a_event(legacy)
    assert result["status"] == "UNSUPPORTED"
    assert result["reason_code"] == "UNSUPPORTED_LIFECYCLE_V02"
    assert result["state_mutation_allowed"] is False
    assert result["dispatch_allowed"] is False


def test_v1_writers_remain_disabled_and_frozen_config_is_unchanged():
    config = yaml.safe_load((ROOT / "config" / "project_a.yaml").read_text(encoding="utf-8"))["project_a"]
    assert config["contracts"]["event"] == EVENT_SCHEMA_V0_2
    assert PROJECT_A_WIRE_EVENT_V1 not in config["contracts"].values()
    assert PROJECT_A_CANONICAL_EVENT_V1 not in config["contracts"].values()
    assert config["mode"] == "SHADOW"
    assert config["execution_environment"] == "MT5_DEMO"
    assert config["live_execution"] is False
    assert config["order_placement"] is False


def test_offline_replay_exercises_trusted_v1_readers_without_enabling_writers():
    result = replay.replay_event_v1_reader_foundation()
    assert result["status"] == "PASS"
    assert result["writer_enablement"] == "DISABLED"
    assert result["exact_duplicate"] == "DUPLICATE"
    assert result["metadata_only_duplicate"] == "DUPLICATE"
    assert result["new_evidence"] == "ACCEPTED"
    assert result["legacy_receipt_provenance"] == "LEGACY_UNVERIFIED"
