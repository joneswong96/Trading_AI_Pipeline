from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from project_a_capture_service import secure_launcher as launcher
from project_a_capture_service import windows_credentials as credentials


TOKEN = "x" * 48


class MemoryVault:
    def __init__(self, values=None):
        self.values = dict(values or {})
        self.deleted = []

    def exists(self, target):
        return target in self.values

    def read(self, target):
        try:
            return self.values[target]
        except KeyError as exc:
            raise credentials.CredentialMissing("missing") from exc

    def write(self, target, value):
        self.values[target] = value

    def delete(self, target):
        if target not in self.values:
            raise credentials.CredentialMissing("missing")
        self.deleted.append(target)
        del self.values[target]


class FakeProcess:
    pid = 4242


def test_stable_target_and_missing_credential_fail_closed():
    vault = MemoryVault()
    assert credentials.CREDENTIAL_TARGET == "ProjectA/CaptureToken"
    with pytest.raises(credentials.CredentialMissing):
        credentials.read_capture_token(vault)


def test_missing_status_is_non_secret(capsys):
    assert launcher.main(["status"], backend=MemoryVault()) == 2
    assert capsys.readouterr().out == "credential_missing\n"


@pytest.mark.parametrize("value", ["", "short", "x" * 31])
def test_undersized_credential_is_rejected(value):
    vault = MemoryVault({credentials.CREDENTIAL_TARGET: value})
    with pytest.raises(credentials.CredentialError):
        credentials.read_capture_token(vault)


def test_wrong_target_fails_closed_and_delete_is_explicit():
    vault = MemoryVault({credentials.CREDENTIAL_TARGET: TOKEN})
    with pytest.raises(credentials.CredentialError):
        launcher.launch_capture(backend=vault, target="Other/Token")
    assert vault.deleted == []
    assert launcher.main(["delete"], backend=vault) == 0
    assert vault.deleted == [credentials.CREDENTIAL_TARGET]


def test_launcher_injects_only_child_environment_and_never_command_token(monkeypatch):
    vault = MemoryVault({credentials.CREDENTIAL_TARGET: TOKEN})
    seen = {}

    def popen(argv, **kwargs):
        seen["argv"] = argv
        seen["env"] = kwargs["env"]
        seen["kwargs"] = kwargs
        return FakeProcess()

    parent = {"KEEP": "value", "PROJECT_A_CAPTURE_TOKEN": "parent-token"}
    before = dict(parent)
    assert launcher.launch_capture(backend=vault, parent_environment=parent, popen=popen) == 4242
    assert parent == before
    assert os.environ.get("PROJECT_A_CAPTURE_TOKEN") != TOKEN
    assert TOKEN not in " ".join(seen["argv"])
    assert seen["env"]["PROJECT_A_CAPTURE_TOKEN"] == TOKEN
    assert seen["env"]["PROJECT_A_CAPTURE_HOST"] == "127.0.0.1"
    assert seen["kwargs"]["cwd"] == str(launcher.ROOT)
    assert seen["kwargs"]["stdout"] is __import__("subprocess").DEVNULL


def test_outcome_launcher_is_vault_only_read_only_and_pid_bound():
    vault = MemoryVault({credentials.CREDENTIAL_TARGET: TOKEN})
    seen = {}

    def popen(argv, **kwargs):
        seen["argv"] = argv
        seen["env"] = kwargs["env"]
        return FakeProcess()

    assert launcher.launch_outcome_worker(
        backend=vault,
        capture_pid=87654,
        parent_environment={"KEEP": "value"},
        popen=popen,
    ) == 4242
    assert TOKEN not in " ".join(seen["argv"])
    assert seen["env"]["PROJECT_A_CAPTURE_TOKEN"] == TOKEN
    assert seen["env"]["PROJECT_A_CAPTURE_SERVER_PID"] == "87654"
    assert seen["env"]["PROJECT_A_OUTCOME_TRACKING_ENABLED"] == "1"
    assert seen["env"]["PROJECT_A_OUTCOME_MCP_URL"] == "http://127.0.0.1:8765/mcp"
    assert "project_a_analysis.outcome_worker" in seen["argv"]
    assert "--poll-seconds" in seen["argv"] and "60" in seen["argv"]


def test_launcher_errors_and_output_do_not_echo_secret(capsys):
    vault = MemoryVault({credentials.CREDENTIAL_TARGET: TOKEN})

    def boom(*args, **kwargs):
        raise RuntimeError("token=" + TOKEN)

    assert launcher.main(["launch"], backend=vault, popen=boom) == 2
    assert TOKEN not in capsys.readouterr().out


def test_runtime_attestation_prints_only_revision(monkeypatch, capsys):
    vault = MemoryVault({credentials.CREDENTIAL_TARGET: TOKEN})

    class Client:
        def __init__(self, **_kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return None
        def get(self, _url, *, headers):
            assert headers["Authorization"].endswith(TOKEN)
            return SimpleNamespace(status_code=200, json=lambda: {"loaded_revision": "a" * 40})

    monkeypatch.setattr(launcher.httpx, "Client", Client)
    assert launcher.main(["runtime-attestation"], backend=vault) == 0
    output = capsys.readouterr().out
    assert '"loaded_revision": "' in output and TOKEN not in output


def test_create_never_overwrites_and_no_plaintext_artifact(tmp_path, monkeypatch):
    vault = MemoryVault()
    before = sorted(path.name for path in tmp_path.iterdir())
    credentials.create_capture_token(vault)
    assert credentials.credential_status(vault) is True
    with pytest.raises(credentials.CredentialAlreadyExists):
        credentials.create_capture_token(vault)
    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_non_windows_backend_fails_closed():
    with pytest.raises(credentials.CredentialError):
        credentials.WindowsCredentialBackend(platform="posix")
