from __future__ import annotations

import ctypes

import pytest

from project_a_ingress.clipboard import ClipboardError, put_text


class DummyClipboard:
    def __init__(self, *, open_ok: bool = True):
        self.open_ok = open_ok
        self.opened = False
        self.data = None

    def open(self):
        self.opened = self.open_ok
        return self.open_ok

    def empty(self):
        self.data = None
        return True

    def allocate(self, size):
        self.buffer = ctypes.create_string_buffer(size)
        return 1

    def lock(self, handle):
        return ctypes.addressof(self.buffer)

    def unlock(self, handle):
        return True

    def set_data(self, handle):
        self.data = handle
        return True

    def free(self, handle):
        self.data = None

    def close(self):
        self.opened = False


def test_dummy_clipboard_success_does_not_emit_value(capsys):
    dummy = "d" * 48
    api = DummyClipboard()
    put_text(dummy, api=api)
    captured = capsys.readouterr()
    assert dummy not in captured.out and dummy not in captured.err
    assert api.opened is False and api.data == 1


def test_dummy_clipboard_forced_error_does_not_emit_value(capsys):
    dummy = "e" * 48
    with pytest.raises(ClipboardError, match="clipboard open failed"):
        put_text(dummy, api=DummyClipboard(open_ok=False))
    captured = capsys.readouterr()
    assert dummy not in captured.out and dummy not in captured.err
