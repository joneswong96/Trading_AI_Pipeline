from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from project_a_ingress import AUTH_FIELD, PUBLIC_CASE_INGRESS_PATH, create_case_ingress
from project_a_ingress import app as ingress_module
from project_a_ingress.credentials import (
    INGRESS_CREDENTIAL_TARGET, create_ingress_token, read_ingress_token,
)
from project_a_capture_service.windows_credentials import CredentialError, CredentialMissing
from project_a_analysis.store import AnalysisStore

ROOT = Path(__file__).parents[1]
LIQ = json.loads((ROOT / "fixtures/project_a/section2_producer_events_v1.json").read_text())["events"][0]


class DummyVault:
    def __init__(self, value: str | None = None):
        self.value = value

    def exists(self, target: str) -> bool:
        return target == INGRESS_CREDENTIAL_TARGET and self.value is not None

    def read(self, target: str) -> str:
        if target != INGRESS_CREDENTIAL_TARGET or self.value is None:
            raise CredentialMissing("dummy credential missing")
        return self.value

    def write(self, target: str, value: str) -> None:
        assert target == INGRESS_CREDENTIAL_TARGET
        self.value = value

    def delete(self, target: str) -> None:
        self.value = None


class BrokenVault(DummyVault):
    def read(self, target: str) -> str:
        raise CredentialError("forced dummy read failure")


def test_dummy_transfer_success_and_forced_error_are_non_disclosing(capsys):
    dummy = "d" * 48
    vault = DummyVault(dummy)
    assert read_ingress_token(vault) == dummy
    captured = capsys.readouterr()
    assert dummy not in captured.out and dummy not in captured.err
    with pytest.raises(CredentialError, match="forced dummy read failure"):
        read_ingress_token(BrokenVault(dummy))
    captured = capsys.readouterr()
    assert dummy not in captured.out and dummy not in captured.err


def test_dummy_creation_is_same_process_and_does_not_overwrite():
    vault = DummyVault()
    create_ingress_token(vault)
    assert read_ingress_token(vault)
    with pytest.raises(Exception):
        create_ingress_token(vault)


def test_live_body_auth_is_stripped_before_validation_and_persistence(tmp_path, monkeypatch):
    import project_a.case_database as case_database

    path = (tmp_path / "case.db").resolve()
    monkeypatch.setattr(ingress_module, "ACTIVE_CASE_DATABASE", path)
    monkeypatch.setattr(case_database, "ACTIVE_CASE_DATABASE", path)
    token = "b" * 48
    app = create_case_ingress(
        enabled=True, live=True, database_path=path, bearer_token=token,
    )
    payload = {"business": "invalid", AUTH_FIELD: token}

    async def send():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.post(PUBLIC_CASE_INGRESS_PATH, json=payload)

    response = asyncio.run(send())
    assert response.status_code == 422
    assert response.json()["error_code"] == "NOT_A_PROJECT_A_PRODUCER_ENVELOPE"
    assert token not in path.read_bytes().decode("utf-8", errors="ignore") if path.exists() else True
    assert AnalysisStore(path).active_cases(at=datetime.now(timezone.utc)) == []

    business = dict(LIQ)
    business[AUTH_FIELD] = token

    async def send_business():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.post(PUBLIC_CASE_INGRESS_PATH, json=business)

    accepted = asyncio.run(send_business())
    assert accepted.status_code == 200
    with __import__("sqlite3").connect(path) as connection:
        raw = connection.execute("SELECT raw_body FROM project_a_producer_receipts").fetchone()[0]
    assert token.encode() not in raw
    assert AUTH_FIELD.encode() not in raw
    assert json.loads(raw)["event"] == LIQ["event"]


def test_live_missing_wrong_duplicate_and_url_auth_fail_closed(tmp_path, monkeypatch):
    import project_a.case_database as case_database

    path = (tmp_path / "case.db").resolve()
    monkeypatch.setattr(ingress_module, "ACTIVE_CASE_DATABASE", path)
    monkeypatch.setattr(case_database, "ACTIVE_CASE_DATABASE", path)
    token = "b" * 48
    app = create_case_ingress(enabled=True, live=True, database_path=path, bearer_token=token)

    async def send(body, url=PUBLIC_CASE_INGRESS_PATH):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.post(url, content=json.dumps(body, separators=(",", ":")))

    async def send_raw(raw: str):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.post(PUBLIC_CASE_INGRESS_PATH, content=raw)

    results = [
        asyncio.run(send({"business": "invalid"})),
        asyncio.run(send({"business": "invalid", AUTH_FIELD: "wrong"})),
        asyncio.run(send({"business": "invalid", AUTH_FIELD: [token]})),
        asyncio.run(send({"business": "invalid", AUTH_FIELD: token}, PUBLIC_CASE_INGRESS_PATH + "?probe=1")),
        asyncio.run(send_raw('{"business":"invalid","__project_a_auth":"' + token + '","__project_a_auth":"' + token + '"}')),
    ]
    assert [result.status_code for result in results] == [401, 401, 401, 422, 401]
    assert not path.exists() or token not in path.read_bytes().decode("utf-8", errors="ignore")
