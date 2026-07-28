"""Same-process current-user credential boundary for the Project A ingress."""
from __future__ import annotations

import secrets

from project_a_capture_service.windows_credentials import (
    CredentialAlreadyExists, CredentialBackend, CredentialError, WindowsCredentialBackend,
)

INGRESS_CREDENTIAL_TARGET = "ProjectA/IngressToken"
MINIMUM_TOKEN_BYTES = 32


def _validate(value: str) -> None:
    if not (MINIMUM_TOKEN_BYTES <= len(value.encode("utf-8")) <= 256):
        raise CredentialError("ingress credential payload is invalid")


def create_ingress_token(backend: CredentialBackend) -> None:
    if backend.exists(INGRESS_CREDENTIAL_TARGET):
        raise CredentialAlreadyExists("Project A ingress credential already exists")
    value = secrets.token_urlsafe(MINIMUM_TOKEN_BYTES)
    _validate(value)
    backend.write(INGRESS_CREDENTIAL_TARGET, value)
    del value


def read_ingress_token(backend: CredentialBackend) -> str:
    value = backend.read(INGRESS_CREDENTIAL_TARGET)
    _validate(value)
    return value


def current_user_backend() -> WindowsCredentialBackend:
    return WindowsCredentialBackend()
