"""Clipboard helper with timed auto-clear.

Copies a secret, then clears the clipboard after a timeout — but only if
the clipboard still holds exactly what we copied (so we never clobber
something the user copied afterwards).
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QGuiApplication

from gui.session import CLIPBOARD_CLEAR_SECONDS


class ClipboardHelper(QObject):
    def __init__(self, parent=None, timeout_seconds: int = CLIPBOARD_CLEAR_SECONDS):
        super().__init__(parent)
        self._timeout_ms = timeout_seconds * 1000
        self._copied_text: str | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.clear_if_unchanged)

    def copy_secret(self, text: str) -> None:
        if not text:
            return
        clipboard = QGuiApplication.clipboard()
        clipboard.setText(text)
        self._copied_text = text
        self._timer.start(self._timeout_ms)

    def clear_if_unchanged(self) -> None:
        if self._copied_text is None:
            return
        clipboard = QGuiApplication.clipboard()
        if clipboard.text() == self._copied_text:
            clipboard.clear()
        self._copied_text = None

    def clear_now(self) -> None:
        self._timer.stop()
        if self._copied_text is not None:
            clipboard = QGuiApplication.clipboard()
            if clipboard.text() == self._copied_text:
                clipboard.clear()
            self._copied_text = None
