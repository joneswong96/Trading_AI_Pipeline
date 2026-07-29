from __future__ import annotations

from project_a_ingress import activation


class Vault:
    def __init__(self, value: str = "x" * 48):
        self.value = value

    def exists(self, target: str) -> bool:
        return bool(self.value)

    def read(self, target: str) -> str:
        return self.value

    def write(self, target: str, value: str) -> None:
        self.value = value


class Response:
    def __init__(self, status_code: int):
        self.status_code = status_code


class Client:
    def __init__(self):
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, *, content):
        self.calls.append((url, content))
        return Response((401, 401, 422)[len(self.calls) - 1])

    def get(self, url):
        return Response(404)


def test_probe_never_prints_token(monkeypatch, capsys):
    token = "secret-shaped-value-" + "x" * 40
    vault = Vault(token)
    monkeypatch.setattr(activation, "current_user_backend", lambda: vault)
    client = Client()
    monkeypatch.setattr(activation.httpx, "Client", lambda **kwargs: client)
    assert activation.main(["probe"]) == 0
    output = capsys.readouterr()
    assert token not in output.out and token not in output.err
    assert token.encode() in client.calls[2][1]


def test_clipboard_handoff_is_same_process_and_non_disclosing(monkeypatch, capsys):
    token = "secret-shaped-value-" + "y" * 40
    monkeypatch.setattr(activation, "current_user_backend", lambda: Vault(token))
    received = []
    monkeypatch.setattr(activation, "put_text", received.append)
    assert activation.main(["clipboard"]) == 0
    output = capsys.readouterr()
    assert token not in output.out and token not in output.err
    assert received == [token]
