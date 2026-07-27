"""Dependency-free current-user Windows Credential Manager boundary.

Only Generic Credentials are supported.  This module never prints, logs, or
serialises credential values; callers receive them only for immediate in-memory
child-environment injection.
"""
from __future__ import annotations

import ctypes
import os
import secrets
from ctypes import wintypes
from typing import Protocol


CREDENTIAL_TARGET = "ProjectA/CaptureToken"
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2  # persistent, but scoped to the current user vault
MINIMUM_TOKEN_BYTES = 32


class CredentialError(RuntimeError):
    """Non-secret Credential Manager failure."""


class CredentialMissing(CredentialError):
    pass


class CredentialAlreadyExists(CredentialError):
    pass


class CredentialBackend(Protocol):
    def exists(self, target: str) -> bool: ...
    def read(self, target: str) -> str: ...
    def write(self, target: str, value: str) -> None: ...
    def delete(self, target: str) -> None: ...


class _CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
    ]


class WindowsCredentialBackend:
    """Windows user-vault Generic Credential adapter using Advapi32 only."""

    def __init__(self, *, platform: str | None = None) -> None:
        if (platform or os.name) != "nt":
            raise CredentialError("Windows Credential Manager is unavailable")
        self._api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        self._api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                        ctypes.POINTER(ctypes.POINTER(_CREDENTIALW))]
        self._api.CredReadW.restype = wintypes.BOOL
        self._api.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), wintypes.DWORD]
        self._api.CredWriteW.restype = wintypes.BOOL
        self._api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self._api.CredDeleteW.restype = wintypes.BOOL
        self._api.CredFree.argtypes = [ctypes.c_void_p]
        self._api.CredFree.restype = None

    def exists(self, target: str) -> bool:
        try:
            self.read(target)
        except CredentialMissing:
            return False
        return True

    def read(self, target: str) -> str:
        credential = ctypes.POINTER(_CREDENTIALW)()
        if not self._api.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(credential)):
            if ctypes.get_last_error() == 1168:  # ERROR_NOT_FOUND
                raise CredentialMissing("credential is missing")
            raise CredentialError("Credential Manager read failed")
        try:
            size = int(credential.contents.CredentialBlobSize)
            if size <= 0 or not credential.contents.CredentialBlob:
                raise CredentialError("credential payload is invalid")
            try:
                return ctypes.string_at(credential.contents.CredentialBlob, size).decode("utf-8")
            except UnicodeDecodeError as exc:
                raise CredentialError("credential payload is invalid") from exc
        finally:
            self._api.CredFree(credential)

    def write(self, target: str, value: str) -> None:
        raw = value.encode("utf-8")
        if not raw:
            raise CredentialError("credential payload is invalid")
        blob = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
        credential = _CREDENTIALW(
            Flags=0, Type=CRED_TYPE_GENERIC, TargetName=target, Comment=None,
            LastWritten=wintypes.FILETIME(), CredentialBlobSize=len(raw),
            CredentialBlob=ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte)),
            Persist=CRED_PERSIST_LOCAL_MACHINE, AttributeCount=0, Attributes=None,
            TargetAlias=None, UserName=None,
        )
        if not self._api.CredWriteW(ctypes.byref(credential), 0):
            raise CredentialError("Credential Manager write failed")

    def delete(self, target: str) -> None:
        if not self._api.CredDeleteW(target, CRED_TYPE_GENERIC, 0):
            if ctypes.get_last_error() == 1168:
                raise CredentialMissing("credential is missing")
            raise CredentialError("Credential Manager delete failed")


def _require_target(target: str) -> None:
    if target != CREDENTIAL_TARGET:
        raise CredentialError("credential target is not authorised")


def _validate_token(token: str) -> None:
    encoded = token.encode("utf-8")
    if not (MINIMUM_TOKEN_BYTES <= len(encoded) <= 256):
        raise CredentialError("credential payload does not satisfy capture-token policy")


def create_capture_token(backend: CredentialBackend, *, target: str = CREDENTIAL_TARGET) -> None:
    """Create exactly one strong current-user credential; never overwrite."""
    _require_target(target)
    if backend.exists(target):
        raise CredentialAlreadyExists("capture credential already exists")
    token = secrets.token_urlsafe(MINIMUM_TOKEN_BYTES)
    try:
        _validate_token(token)
        backend.write(target, token)
    finally:
        token = ""


def read_capture_token(backend: CredentialBackend, *, target: str = CREDENTIAL_TARGET) -> str:
    _require_target(target)
    token = backend.read(target)
    try:
        _validate_token(token)
        return token
    except Exception:
        token = ""
        raise


def credential_status(backend: CredentialBackend, *, target: str = CREDENTIAL_TARGET) -> bool:
    """Verify existence and policy validity without returning credential material."""
    token = read_capture_token(backend, target=target)
    token = ""
    return True
