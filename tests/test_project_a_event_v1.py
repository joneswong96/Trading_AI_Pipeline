from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from contracts import (
    EVENT_SCHEMA_V0_2,
    PROJECT_A_CANONICAL_EVENT_V1,
    PROJECT_A_WIRE_EVENT_V1,
    ContractError,
    canonical_json,
    canonical_json_bytes,
    canonicalize_wire_event_v1,
    read_project_a_event,
    semantic_evidence_projection,
    validate_canonical_event_v1,
    validate_legacy_event_v0_2,
    validate_wire_event_v1,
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


def sha256_canonical(value) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def canonicalize(name: str, **overrides) -> dict:
    wire = document(name)
    kwargs = {
        "raw_bytes": canonical_json_bytes(wire),
        "receipt_id": "rcpt_fixture_20260716_0001",
        "received_at": "2026-07-16T02:00:00Z",
        "transport_identity": "webhook_request_fixture_0001",
        "canonicalized_at": "2026-07-16T02:00:00.100Z",
    }
    kwargs.update(overrides)
    return canonicalize_wire_event_v1(wire, **kwargs)


def resolve_fixture_reference(reference: str) -> dict:
    prefix, locator = reference.split(":", 1)
    filename, path = locator.split("#", 1)
    source = load(FIXTURES / filename)
    if prefix == "known":
        keys = path.split(".")
    elif prefix == "frozen":
        keys = path.split(".")
    else:
        raise AssertionError(prefix)
    value = source
    for key in keys:
        value = value[key]
    return deepcopy(value)


def test_all_recorded_wire_vectors_are_valid_without_trading_thresholds():
    for name, wire in known()["documents"].items():
        assert validate_wire_event_v1(wire) is wire, name
    serialized = KNOWN_PATH.read_text(encoding="utf-8")
    for unratified in ('"0.60"', '"0.40"', '"0.3"', '"0.55"', '"expiry_bars"'):
        assert unratified not in serialized


def test_hash_vectors_use_the_one_canonical_utf8_serializer_and_hashlib():
    vectors = known()
    for name, expected in vectors["hash_vectors"].items():
        wire = vectors["documents"][name]
        assert sha256_canonical(wire) == expected["canonical_content_hash"]
        projection = semantic_evidence_projection(wire)
        assert sha256_canonical(projection) == expected["semantic_evidence_hash"]
        assert canonical_json_bytes(wire) == canonical_json(wire).encode("utf-8")
    value = {"z": [], "unicode": "黃金", "null": None, "bool": False, "a": {}}
    assert canonical_json(value) == '{"a":{},"bool":false,"null":null,"unicode":"黃金","z":[]}'


def test_canonical_event_binds_actual_receipt_wire_hashes_and_shadow_profile():
    wire = document("rejection_ready")
    raw = json.dumps(wire, ensure_ascii=False, indent=2).encode("utf-8")
    canonical = canonicalize_wire_event_v1(
        wire,
        raw_bytes=raw,
        receipt_id="rcpt_fixture_20260716_1001",
        received_at="2026-07-16T01:01:01.250Z",
        transport_identity="webhook_request_1001",
        canonicalized_at="2026-07-16T01:01:01.300Z",
    )
    assert validate_canonical_event_v1(canonical) is canonical
    assert canonical["receipt"]["raw_content_hash"] == "sha256:" + hashlib.sha256(raw).hexdigest()
    assert canonical["canonical_content_hash"] == sha256_canonical(wire)
    assert canonical["canonical_event_id"] == "cevt_" + canonical["canonical_content_hash"][7:]
    assert canonical["receipt"]["received_at"] == "2026-07-16T01:01:01.250Z"
    assert canonical["execution_profile"] == {
        "symbol": "XAUUSD", "base_tf": "1m", "mode": "SHADOW",
        "execution_environment": "MT5_DEMO", "live_execution": False, "rr": 1.0,
    }
    assert canonical["validation"]["dispatch_allowed"] is True


def test_exact_receipt_and_semantic_evidence_dedupe_are_independent():
    first = canonicalize("rejection_ready")
    exact = canonicalize(
        "rejection_ready",
        receipt_id="rcpt_fixture_20260716_0002",
        known_receipt_keys={("webhook_request_fixture_0001", first["canonical_content_hash"])},
        known_semantic_hashes={first["semantic_evidence_hash"]},
        prior_canonical_event_ids=[first["canonical_event_id"]],
    )
    assert exact["dedupe"] == {
        "exact_receipt_duplicate": True,
        "semantic_evidence_duplicate": True,
        "prior_canonical_event_ids": [first["canonical_event_id"]],
    }
    assert exact["validation"]["reason_codes"] == ["EXACT_RECEIPT_DUPLICATE"]
    assert exact["validation"]["dispatch_allowed"] is False

    noisy = canonicalize(
        "rejection_metadata_changed",
        receipt_id="rcpt_fixture_20260716_0003",
        transport_identity="webhook_request_fixture_0003",
        known_semantic_hashes={first["semantic_evidence_hash"]},
        prior_canonical_event_ids=[first["canonical_event_id"]],
    )
    assert noisy["canonical_content_hash"] != first["canonical_content_hash"]
    assert noisy["semantic_evidence_hash"] == first["semantic_evidence_hash"]
    assert noisy["dedupe"]["exact_receipt_duplicate"] is False
    assert noisy["dedupe"]["semantic_evidence_duplicate"] is True
    assert noisy["validation"]["reason_codes"] == ["SEMANTIC_EVIDENCE_DUPLICATE"]

    new_reaction = canonicalize(
        "rejection_new_reaction",
        receipt_id="rcpt_fixture_20260716_0004",
        transport_identity="webhook_request_fixture_0004",
        known_semantic_hashes={first["semantic_evidence_hash"]},
    )
    assert new_reaction["semantic_evidence_hash"] != first["semantic_evidence_hash"]
    assert new_reaction["validation"]["status"] == "ACCEPTED"
    assert new_reaction["validation"]["dispatch_allowed"] is True


@pytest.mark.parametrize("name", ["rejection_new_reaction", "strong_break", "setup_invalidation", "setup_expiry"])
def test_genuine_reaction_break_invalidation_and_expiry_have_distinct_evidence(name):
    baseline = canonicalize("rejection_ready")
    candidate = canonicalize(
        name,
        receipt_id=f"rcpt_fixture_{name}_0001",
        transport_identity=f"webhook_{name}_0001",
        known_semantic_hashes={baseline["semantic_evidence_hash"]},
    )
    assert candidate["semantic_evidence_hash"] != baseline["semantic_evidence_hash"]
    assert candidate["validation"]["status"] == "ACCEPTED"
    if candidate["wire_event"]["event_class"] == "LIFECYCLE":
        assert candidate["validation"]["state_mutation_allowed"] is True


def test_semantic_projection_excludes_ids_times_source_diagnostics_extensions_and_checksums():
    baseline = document("rejection_ready")
    changed = deepcopy(baseline)
    changed["producer_event_id"] = "wevt_xau_20260716_9999"
    changed["emitted_at"] = "2026-07-16T01:01:02Z"
    changed["source"]["version"] = "9.9.9"
    changed["source"]["diagnostics"] = {"retry_label": "noise"}
    changed["source"]["producer_checksum"] = {
        "algorithm": "SHA-256", "encoding": "UTF-8", "scope": "PRODUCER_DIAGNOSTIC_ONLY",
        "value": "sha256:" + "a" * 64,
    }
    changed["extensions"] = {"optional_5s_arrow": "UP", "spread": 7, "retry_count": 3}
    assert semantic_evidence_projection(changed) == semantic_evidence_projection(baseline)
    assert canonical_json(changed) != canonical_json(baseline)


def test_setup_identity_ignores_transport_event_and_timestamp_noise():
    baseline = canonicalize("rejection_ready")
    noisy = canonicalize(
        "rejection_metadata_changed",
        receipt_id="rcpt_fixture_20260716_0099",
        received_at="2026-07-16T03:00:00Z",
        transport_identity="webhook_request_different_0099",
        canonicalized_at="2026-07-16T03:00:00.100Z",
    )
    assert baseline["setup_id"] == noisy["setup_id"]


def _apply_negative(vector: dict) -> dict:
    candidate = document(vector["base"])
    for key, value in vector.get("set", {}).items():
        candidate[key] = value
    if "remove" in vector:
        candidate.pop(vector["remove"])
    special = vector.get("special")
    if special == "nan_trigger_price":
        candidate["evidence"]["trigger"]["price"] = float("nan")
    elif special == "infinity_trigger_price":
        candidate["evidence"]["trigger"]["price"] = float("inf")
    elif special == "oversized_extension":
        candidate["extensions"]["oversized"] = "x" * 4097
    return candidate


@pytest.mark.parametrize("vector", known()["negative_vectors"], ids=lambda item: item["name"])
def test_recorded_negative_vectors_fail_closed(vector):
    candidate = _apply_negative(vector)
    with pytest.raises(ContractError) as error:
        if vector["name"] in {"unknown_version", "ambiguous_v1"}:
            read_project_a_event(candidate)
        else:
            validate_wire_event_v1(candidate)
    assert error.value.code == vector["error_code"]


def test_provisional_htf_is_telemetry_only_and_geometry_is_not_repaired():
    ready = document("rejection_ready")
    ready["evidence"]["hpa"][0]["confirmation_state"] = "PROVISIONAL"
    with pytest.raises(ContractError, match="telemetry-only") as provisional:
        validate_wire_event_v1(ready)
    assert provisional.value.code == "provisional_htf_not_analysis_ready"

    telemetry = document("minimal_valid")
    telemetry["evidence"]["hpa"] = [deepcopy(ready["evidence"]["hpa"][0])]
    assert validate_wire_event_v1(telemetry)

    geometry = document("rejection_ready")
    geometry["evidence"]["geometry"]["tp"] = 2420.0
    with pytest.raises(ContractError) as invalid:
        validate_wire_event_v1(geometry)
    assert invalid.value.code == "rr_not_one_to_one"
    assert geometry["evidence"]["geometry"]["tp"] == 2420.0


def test_raw_json_must_be_utf8_unique_keyed_and_match_the_validated_object():
    wire = document("minimal_valid")
    args = {
        "receipt_id": "rcpt_fixture_20260716_0200",
        "received_at": "2026-07-16T02:00:00Z",
        "transport_identity": "webhook_request_0200",
        "canonicalized_at": "2026-07-16T02:00:00.100Z",
    }
    duplicate = b'{"schema_version":"1.0","schema_version":"1.0"}'
    with pytest.raises(ContractError) as duplicate_error:
        canonicalize_wire_event_v1(wire, raw_bytes=duplicate, **args)
    assert duplicate_error.value.code == "duplicate_json_key"
    with pytest.raises(ContractError) as utf8_error:
        canonicalize_wire_event_v1(wire, raw_bytes=b"\xff", **args)
    assert utf8_error.value.code == "wire_not_utf8"
    other = document("minimal_valid")
    other["producer_event_id"] = "wevt_xau_20260716_0201"
    with pytest.raises(ContractError) as mismatch:
        canonicalize_wire_event_v1(wire, raw_bytes=canonical_json_bytes(other), **args)
    assert mismatch.value.code == "raw_wire_mismatch"
    with pytest.raises(ContractError) as oversized:
        canonicalize_wire_event_v1(wire, raw_bytes=b" " * 262_145, **args)
    assert oversized.value.code == "raw_document_too_large"


def test_canonical_tampering_fails_recomputation():
    canonical = canonicalize("rejection_ready")
    canonical["semantic_evidence_hash"] = "sha256:" + "0" * 64
    with pytest.raises(ContractError) as error:
        validate_canonical_event_v1(canonical)
    assert error.value.code == "semantic_evidence_hash_mismatch"


def test_canonical_receipt_order_and_side_effect_bindings_fail_closed():
    wire = document("minimal_valid")
    with pytest.raises(ContractError) as ordering:
        canonicalize_wire_event_v1(
            wire,
            raw_bytes=canonical_json_bytes(wire),
            receipt_id="rcpt_fixture_20260716_0300",
            received_at="2026-07-16T03:00:00Z",
            transport_identity="webhook_request_0300",
            canonicalized_at="2026-07-16T02:59:59Z",
        )
    assert ordering.value.code == "canonicalized_before_received"

    canonical = canonicalize("rejection_ready")
    canonical["validation"]["dispatch_allowed"] = False
    with pytest.raises(ContractError) as binding:
        validate_canonical_event_v1(canonical)
    assert binding.value.code == "dispatch_binding"


def test_dual_reader_is_explicit_and_never_promotes_legacy_received_at():
    frozen = load(FIXTURES / "event_cases.json")["accepted_alert"]["payload"]
    unverified = read_project_a_event(frozen)
    assert unverified["contract"] == EVENT_SCHEMA_V0_2
    assert unverified["trusted_received_at"] is None
    assert unverified["legacy_declared_received_at"] == frozen["received_at"]
    trusted = read_project_a_event(
        frozen,
        legacy_receipt_metadata={
            "receipt_id": "rcpt_legacy_20260716_0001",
            "received_at": "2026-07-16T00:00:01.250Z",
            "provenance": "LEGACY_TRUSTED",
        },
    )
    assert trusted["trusted_received_at"] == "2026-07-16T00:00:01.250Z"
    assert read_project_a_event(document("minimal_valid"))["contract"] == PROJECT_A_WIRE_EVENT_V1
    canonical = canonicalize("rejection_ready")
    assert read_project_a_event(canonical)["contract"] == PROJECT_A_CANONICAL_EVENT_V1


def test_migration_fixture_cases_are_deterministic_and_non_production():
    migration = load(MIGRATION_PATH)
    assert migration["writer_enablement"] == "DISABLED"
    baseline = document("rejection_ready")
    baseline_content = sha256_canonical(baseline)
    baseline_semantic = sha256_canonical(semantic_evidence_projection(baseline))
    for case in migration["cases"]:
        source = resolve_fixture_reference(case["source"])
        source.update(deepcopy(case.get("mutate", {})))
        if case["source"].startswith("frozen:"):
            result = read_project_a_event(source, legacy_receipt_metadata=case.get("receipt_metadata"))
            for key, value in case["expected"].items():
                assert result[key] == value, case["name"]
            continue
        receipt = case["receipt"]
        known_receipt_keys = set()
        known_semantic_hashes = set()
        if case.get("prior", {}).get("receipt_source"):
            prior = resolve_fixture_reference(case["prior"]["receipt_source"])
            known_receipt_keys.add((receipt["transport_identity"], sha256_canonical(prior)))
        if case.get("prior", {}).get("semantic_source"):
            prior = resolve_fixture_reference(case["prior"]["semantic_source"])
            known_semantic_hashes.add(sha256_canonical(semantic_evidence_projection(prior)))
        result = canonicalize_wire_event_v1(
            source,
            raw_bytes=canonical_json_bytes(source),
            known_receipt_keys=known_receipt_keys,
            known_semantic_hashes=known_semantic_hashes,
            **receipt,
        )
        expected = case["expected"]
        assert result["validation"]["status"] == expected["status"], case["name"]
        assert result["dedupe"]["exact_receipt_duplicate"] == expected["exact_receipt_duplicate"]
        assert result["validation"]["dispatch_allowed"] == expected["dispatch_allowed"]
        if "semantic_evidence_duplicate" in expected:
            assert result["dedupe"]["semantic_evidence_duplicate"] == expected["semantic_evidence_duplicate"]
        if "reason_code" in expected:
            assert result["validation"]["reason_codes"] == [expected["reason_code"]]
    assert baseline_content == known()["hash_vectors"]["rejection_ready"]["canonical_content_hash"]
    assert baseline_semantic == known()["hash_vectors"]["rejection_ready"]["semantic_evidence_hash"]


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
    assert result["document"] is legacy


def test_unknown_malformed_and_machine_local_fields_fail_closed():
    with pytest.raises(ContractError) as unknown:
        read_project_a_event({"schema_version": "1.0"})
    assert unknown.value.code == "unknown_event_contract"
    wire = document("minimal_valid")
    wire["setup_origin"] = {"origin_id": "origin_valid_001", "aoi_id": "aoi_valid_001", "local_path": "machine-local-value"}
    wire["event_class"] = "SETUP_CANDIDATE"
    wire["event_type"] = "SETUP_CANDIDATE"
    with pytest.raises(ContractError) as local:
        validate_wire_event_v1(wire)
    assert local.value.code in {"schema_additionalProperties", "schema_anyOf"}


def test_v1_writers_remain_disabled_and_frozen_config_is_unchanged():
    config = yaml.safe_load((ROOT / "config" / "project_a.yaml").read_text(encoding="utf-8"))["project_a"]
    assert config["contracts"]["event"] == EVENT_SCHEMA_V0_2
    assert PROJECT_A_WIRE_EVENT_V1 not in config["contracts"].values()
    assert PROJECT_A_CANONICAL_EVENT_V1 not in config["contracts"].values()
    assert config["mode"] == "SHADOW"
    assert config["execution_environment"] == "MT5_DEMO"
    assert config["live_execution"] is False
    assert config["order_placement"] is False


def test_offline_replay_exercises_v1_readers_without_enabling_writers():
    result = replay.replay_event_v1_reader_foundation()
    assert result["status"] == "PASS"
    assert result["writer_enablement"] == "DISABLED"
    assert result["exact_duplicate"] == "DUPLICATE"
    assert result["metadata_only_duplicate"] == "DUPLICATE"
    assert result["new_evidence"] == "ACCEPTED"
    assert result["legacy_receipt_provenance"] == "LEGACY_UNVERIFIED"
