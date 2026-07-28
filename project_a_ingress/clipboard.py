"""Same-process Windows clipboard handoff with non-disclosing failures."""
from __future__ import annotations

import ctypes
import os
from typing import Protocol


class ClipboardError(RuntimeError):
    """A non-secret clipboard operation failure."""


class ClipboardApi(Protocol):
    def open(self) -> bool: ...
    def empty(self) -> bool: ...
    def allocate(self, size: int) -> int: ...
    def lock(self, handle: int) -> int: ...
    def unlock(self, handle: int) -> bool: ...
    def set_data(self, handle: int) -> bool: ...
    def free(self, handle: int) -> None: ...
    def close(self) -> None: ...


class _WindowsClipboardApi:
    def __init__(self) -> None:
        if os.name != "nt":
            raise ClipboardError("Windows clipboard is unavailable")
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._open = user32.OpenClipboard
        self._empty = user32.EmptyClipboard
        self._set_data = user32.SetClipboardData
        self._close = user32.CloseClipboard
        self._alloc = kernel32.GlobalAlloc
        self._lock = kernel32.GlobalLock
        self._unlock = kernel32.GlobalUnlock
        self._free = kernel32.GlobalFree
        self._open.argtypes = [ctypes.c_void_p]
        self._open.restype = ctypes.c_bool
        self._empty.argtypes = []
        self._empty.restype = ctypes.c_bool
        self._set_data.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        self._set_data.restype = ctypes.c_void_p
        self._close.argtypes = []
        self._close.restype = ctypes.c_bool
        self._alloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        self._alloc.restype = ctypes.c_void_p
        self._lock.argtypes = [ctypes.c_void_p]
        self._lock.restype = ctypes.c_void_p
        self._unlock.argtypes = [ctypes.c_void_p]
        self._unlock.restype = ctypes.c_bool
        self._free.argtypes = [ctypes.c_void_p]
        self._free.restype = ctypes.c_void_p

    def open(self) -> bool:
        return bool(self._open(None))

    def empty(self) -> bool:
        return bool(self._empty())

    def allocate(self, size: int) -> int:
        return int(self._alloc(0x0002, size) or 0)

    def lock(self, handle: int) -> int:
        return int(self._lock(handle) or 0)

    def unlock(self, handle: int) -> bool:
        return bool(self._unlock(handle))

    def set_data(self, handle: int) -> bool:
        return bool(self._set_data(13, handle))  # CF_UNICODETEXT

    def free(self, handle: int) -> None:
        self._free(handle)

    def close(self) -> None:
        self._close()


def put_text(value: str, *, api: ClipboardApi | None = None) -> None:
    """Replace clipboard contents from this process without exposing ``value``."""
    if not isinstance(value, str) or not value or len(value.encode("utf-8")) > 256:
        raise ClipboardError("clipboard value is invalid")
    clipboard = api or _WindowsClipboardApi()
    handle = 0
    transferred = False
    opened = False
    try:
        if not clipboard.open():
            raise ClipboardError("clipboard open failed")
        opened = True
        if not clipboard.empty():
            raise ClipboardError("clipboard clear failed")
        encoded = (value + "\x00").encode("utf-16-le")
        handle = clipboard.allocate(len(encoded))
        if not handle:
            raise ClipboardError("clipboard allocation failed")
        address = clipboard.lock(handle)
        if not address:
            raise ClipboardError("clipboard lock failed")
        ctypes.memmove(address, encoded, len(encoded))
        # GlobalUnlock returns FALSE when the final lock count reaches zero;
        # that is the normal successful result.  The API's last-error value is
        # not a safe disclosure surface, so no error text is propagated.
        clipboard.unlock(handle)
        if not clipboard.set_data(handle):
            raise ClipboardError("clipboard transfer failed")
        transferred = True
    finally:
        if handle and not transferred:
            clipboard.free(handle)
        if opened:
            clipboard.close()


def clear(*, api: ClipboardApi | None = None) -> None:
    """Clear clipboard contents from this process."""
    clipboard = api or _WindowsClipboardApi()
    opened = False
    try:
        if not clipboard.open():
            raise ClipboardError("clipboard open failed")
        opened = True
        if not clipboard.empty():
            raise ClipboardError("clipboard clear failed")
    finally:
        if opened:
            clipboard.close()
