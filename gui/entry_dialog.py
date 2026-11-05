"""Add / edit entry dialog with password generator and strength meter."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from core.generator import generate_password
from core.store import (
    add_password,
    calculate_password_health,
    password_health_reason,
    update_password,
)


class EntryDialog(QDialog):
    def __init__(self, session, entry: dict | None = None, parent=None):
        super().__init__(parent)
        self.session = session
        self.entry = entry
        self.old_service = entry["service"] if entry else None
        self.saved = False
        self._saved_message = ""

        self.setWindowTitle("Edit entry" if entry else "Add new entry")
        self.setModal(True)
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("Edit entry" if entry else "Add new entry")
        title.setObjectName("TitleLabel")
        layout.addWidget(title)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)

        self._service_edit = QLineEdit(entry["service"] if entry else "")
        self._service_edit.setPlaceholderText("Service (e.g. GitHub)")
        form.addRow("Service", self._service_edit)

        self._user_edit = QLineEdit(entry["username"] if entry else "")
        self._user_edit.setPlaceholderText("Username")
        form.addRow("Username", self._user_edit)

        self._pass_edit = QLineEdit(
            (entry["password"] or "") if entry and entry["password"] else ""
        )
        self._pass_edit.setPlaceholderText("Password")
        self._pass_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._pass_edit.textChanged.connect(self._update_strength)

        self._show_check = QCheckBox("Show")
        self._show_check.toggled.connect(
            lambda checked: self._pass_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )

        pass_row = QHBoxLayout()
        pass_row.addWidget(self._pass_edit, 1)
        pass_row.addWidget(self._show_check)
        form.addRow("Password", pass_row)

        self._url_edit = QLineEdit((entry["url"] or "") if entry else "")
        self._url_edit.setPlaceholderText("URL (optional)")
        form.addRow("URL", self._url_edit)

        layout.addLayout(form)

        self._strength_label = QLabel("")
        self._strength_label.setObjectName("MutedLabel")
        self._strength_label.setWordWrap(True)
        layout.addWidget(self._strength_label)

        layout.addWidget(self._build_generator_group())

        self._error_label = QLabel("")
        self._error_label.setObjectName("ErrorLabel")
        self._error_label.setWordWrap(True)
        layout.addWidget(self._error_label)

        button_row = QHBoxLayout()
        save_button = QPushButton("Save")
        save_button.setObjectName("PrimaryButton")
        save_button.clicked.connect(self._save)
        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)
        button_row.addWidget(save_button)
        button_row.addWidget(cancel_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)

        self._service_edit.setFocus()
        self._update_strength()

    # ── generator ──
    def _build_generator_group(self) -> QGroupBox:
        group = QGroupBox("Password generator")
        outer = QVBoxLayout(group)

        grid = QGridLayout()
        self._length_spin = QSpinBox()
        self._length_spin.setRange(8, 128)
        self._length_spin.setValue(20)

        self._upper_check = QCheckBox("Uppercase (A-Z)")
        self._upper_check.setChecked(True)
        self._lower_check = QCheckBox("Lowercase (a-z)")
        self._lower_check.setChecked(True)
        self._digits_check = QCheckBox("Digits (0-9)")
        self._digits_check.setChecked(True)
        self._symbols_check = QCheckBox("Symbols (!@#…)")
        self._symbols_check.setChecked(True)

        grid.addWidget(QLabel("Length"), 0, 0)
        grid.addWidget(self._length_spin, 0, 1)
        grid.addWidget(self._upper_check, 0, 2)
        grid.addWidget(self._digits_check, 0, 3)
        grid.addWidget(self._lower_check, 1, 2)
        grid.addWidget(self._symbols_check, 1, 3)
        outer.addLayout(grid)

        gen_row = QHBoxLayout()
        generate_button = QPushButton("Generate password")
        generate_button.setObjectName("PrimaryButton")
        generate_button.clicked.connect(self._generate)
        gen_row.addWidget(generate_button)
        gen_row.addStretch(1)
        outer.addLayout(gen_row)

        self._gen_error_label = QLabel("")
        self._gen_error_label.setObjectName("ErrorLabel")
        outer.addWidget(self._gen_error_label)
        return group

    def _generate(self) -> None:
        try:
            pw = generate_password(
                length=self._length_spin.value(),
                upper=self._upper_check.isChecked(),
                lower=self._lower_check.isChecked(),
                digits=self._digits_check.isChecked(),
                symbols=self._symbols_check.isChecked(),
            )
        except ValueError as ex:
            self._gen_error_label.setText(str(ex))
            return
        self._gen_error_label.setText("")
        self._pass_edit.setText(pw)

    # ── strength / save ──
    def _update_strength(self) -> None:
        pw = self._pass_edit.text()
        if not pw:
            self._strength_label.setText("")
            return
        now = time.time()
        health = calculate_password_health(pw, now)
        why = password_health_reason(pw, now)
        self._strength_label.setText(f"Strength: {health} — {why}")

    def _set_error(self, msg: str) -> None:
        self._error_label.setText(msg)

    def _save(self) -> None:
        service = self._service_edit.text().strip()
        username = self._user_edit.text().strip()
        password = self._pass_edit.text()
        url = self._url_edit.text().strip()
        if not service or not username or not password:
            self._set_error("Service, username and password are required.")
            return
        key = self.session.encryption_key
        bc = self.session.blockchain
        if key is None or bc is None:
            self._set_error("Vault is locked.")
            return
        if self.entry:
            ok, msg = update_password(key, bc, self.old_service, service, username, password, url)
        else:
            ok, msg = add_password(key, bc, service, username, password, url)
        if ok:
            self.saved = True
            self._saved_message = msg
            self.accept()
        else:
            self._set_error(msg)
