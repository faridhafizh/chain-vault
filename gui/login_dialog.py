"""Setup / unlock dialog. Mirrors the TUI LoginScreen behavior."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from core.crypto import generate_key_from_password, hash_master_password
from core.store import save_master_info

MAX_ATTEMPTS = 3
MIN_PASSWORD_LENGTH = 8


class LoginDialog(QDialog):
    def __init__(self, is_setup: bool, stored_hash, stored_salt, parent=None):
        super().__init__(parent)
        self.is_setup = is_setup
        self.stored_hash = stored_hash
        self.stored_salt = stored_salt
        self.attempts = 0
        self.master_password: str | None = None
        self.encryption_key: bytes | None = None

        self.setWindowTitle("⛓ ChainVault")
        self.setModal(True)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(10)

        title = QLabel("⛓ ChainVault")
        title.setObjectName("TitleLabel")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("Local encrypted password manager — blockchain ledger")
        subtitle.setObjectName("MutedLabel")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)

        self._mode_label = QLabel(
            "First-time setup — create your master password"
            if is_setup
            else "Unlock your vault"
        )
        self._mode_label.setObjectName("SubtitleLabel")
        self._mode_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._mode_label)

        self._pw1_edit: QLineEdit | None = None
        self._pw2_edit: QLineEdit | None = None
        self._pw_edit: QLineEdit | None = None
        self._show_check = QCheckBox("Show passwords")
        self._show_check.toggled.connect(self._toggle_visibility)

        if is_setup:
            self._pw1_edit = self._make_password_edit("New master password (min 8 chars)")
            self._pw2_edit = self._make_password_edit("Confirm master password")
            layout.addWidget(self._pw1_edit)
            layout.addWidget(self._pw2_edit)
            first_edit = self._pw1_edit
        else:
            self._pw_edit = self._make_password_edit("Master password")
            layout.addWidget(self._pw_edit)
            first_edit = self._pw_edit

        layout.addWidget(self._show_check)

        self._error_label = QLabel("")
        self._error_label.setObjectName("ErrorLabel")
        self._error_label.setWordWrap(True)
        layout.addWidget(self._error_label)

        button_row = QHBoxLayout()
        self._go_button = QPushButton("Create vault" if is_setup else "Unlock")
        self._go_button.setObjectName("PrimaryButton")
        self._go_button.clicked.connect(self._submit)
        quit_button = QPushButton("Quit")
        quit_button.clicked.connect(self.reject)
        button_row.addWidget(self._go_button)
        button_row.addWidget(quit_button)
        layout.addLayout(button_row)

        first_edit.setFocus()

    # ── helpers ──
    def _make_password_edit(self, placeholder: str) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.returnPressed.connect(self._submit)
        return edit

    def _password_edits(self) -> list[QLineEdit]:
        edits = [e for e in (self._pw1_edit, self._pw2_edit, self._pw_edit) if e is not None]
        return edits

    def _toggle_visibility(self, checked: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        for edit in self._password_edits():
            edit.setEchoMode(mode)

    def _set_error(self, msg: str) -> None:
        self._error_label.setText(msg)

    def _finish(self, password: str, key: bytes) -> None:
        self.master_password = password
        self.encryption_key = key
        self.accept()

    # ── submit ──
    def _submit(self) -> None:
        if self.is_setup:
            assert self._pw1_edit is not None and self._pw2_edit is not None
            pw1 = self._pw1_edit.text()
            pw2 = self._pw2_edit.text()
            if len(pw1) < MIN_PASSWORD_LENGTH:
                self._set_error(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
                return
            if pw1 != pw2:
                self._set_error("Passwords do not match. Try again.")
                return
            stored_hash = hash_master_password(pw1)
            salt = os.urandom(16)
            save_master_info(stored_hash, salt)
            key, _ = generate_key_from_password(pw1, salt)
            self._finish(pw1, key)
        else:
            assert self._pw_edit is not None
            pw = self._pw_edit.text()
            if not pw:
                self._set_error("Enter your master password.")
                return
            if self.stored_hash is not None and hash_master_password(pw) == self.stored_hash:
                assert self.stored_salt is not None
                key, _ = generate_key_from_password(pw, self.stored_salt)
                self._finish(pw, key)
            else:
                self.attempts += 1
                left = MAX_ATTEMPTS - self.attempts
                self._pw_edit.clear()
                if left <= 0:
                    self._set_error("Authentication failed. Exiting…")
                    # Deferred reject so the message paints before closing.
                    from PySide6.QtCore import QTimer

                    QTimer.singleShot(400, self.reject)
                else:
                    self._set_error(f"Incorrect password. {left} attempt(s) left.")
