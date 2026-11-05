"""Entry detail dialog: reveal (10s), copy, edit, delete."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from core.store import delete_password
from gui.session import REVEAL_SECONDS


class DetailDialog(QDialog):
    def __init__(self, session, entry: dict, clipboard_helper, on_changed, parent=None):
        super().__init__(parent)
        self.session = session
        self.entry = entry
        self.clipboard_helper = clipboard_helper
        self.on_changed = on_changed  # callable() -> None, refreshes views
        self.revealed = False
        self.deleted = False

        self.setWindowTitle(entry["service"])
        self.setModal(True)
        self.setMinimumWidth(460)

        self._reveal_timer = QTimer(self)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._hide)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel(entry["service"])
        title.setObjectName("TitleLabel")
        layout.addWidget(title)

        layout.addWidget(QLabel(f"Username: {entry['username']}"))
        url_label = QLabel(f"URL: {entry['url'] or 'N/A'}")
        url_label.setObjectName("MutedLabel")
        layout.addWidget(url_label)
        layout.addWidget(QLabel(f"Health: {entry['health']}"))

        self._pass_label = QLabel("")
        self._pass_label.setWordWrap(True)
        layout.addWidget(self._pass_label)

        hint = QLabel("Reveal auto-hides after 10 seconds.")
        hint.setObjectName("MutedLabel")
        layout.addWidget(hint)

        self._status_label = QLabel("")
        self._status_label.setObjectName("MutedLabel")
        layout.addWidget(self._status_label)

        button_row = QHBoxLayout()
        self._reveal_button = QPushButton("Reveal")
        self._reveal_button.clicked.connect(self._toggle_reveal)
        copy_button = QPushButton("Copy password")
        copy_button.clicked.connect(self._copy)
        edit_button = QPushButton("Edit")
        edit_button.clicked.connect(self._edit)
        delete_button = QPushButton("Delete")
        delete_button.setObjectName("DangerButton")
        delete_button.clicked.connect(self._delete)
        close_button = QPushButton("Close")
        close_button.setObjectName("PrimaryButton")
        close_button.clicked.connect(self.accept)
        button_row.addWidget(self._reveal_button)
        button_row.addWidget(copy_button)
        button_row.addWidget(edit_button)
        button_row.addWidget(delete_button)
        button_row.addWidget(close_button)
        layout.addLayout(button_row)

        self._render_pass()

    # ── password rendering ──
    def _render_pass(self) -> None:
        pw = self.entry["password"]
        if pw is None:
            text = "Password: DECRYPT FAIL — key mismatch or corruption."
        elif self.revealed:
            text = f"Password: {pw}    (hides in {REVEAL_SECONDS}s)"
        else:
            text = f"Password: ••••••••    (press Reveal)"
        self._pass_label.setText(text)

    def _toggle_reveal(self) -> None:
        if self.revealed:
            self._hide()
            return
        if self.entry["password"] is None:
            return
        self.revealed = True
        self._reveal_button.setText("Hide")
        self._render_pass()
        self._reveal_timer.start(REVEAL_SECONDS * 1000)

    def _hide(self) -> None:
        self.revealed = False
        self._reveal_timer.stop()
        self._reveal_button.setText("Reveal")
        self._render_pass()

    def _copy(self) -> None:
        pw = self.entry["password"]
        if not pw:
            self._status_label.setText("Nothing to copy.")
            return
        self.clipboard_helper.copy_secret(pw)
        self._status_label.setText("Copied to clipboard (auto-clears soon)!")

    # ── edit / delete ──
    def _edit(self) -> None:
        from gui.entry_dialog import EntryDialog

        dialog = EntryDialog(self.session, self.entry, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.saved:
            self._status_label.setText(getattr(dialog, "_saved_message", "Saved."))
            # Entry may have been renamed — close this stale detail view.
            self.on_changed()
            self.accept()

    def _delete(self) -> None:
        service = self.entry["service"]
        answer = QMessageBox.question(
            self,
            "Delete entry",
            f"Delete '{service}'?\nThis adds a delete block to the chain. Cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        key = self.session.encryption_key
        bc = self.session.blockchain
        if key is None or bc is None:
            self._status_label.setText("Vault is locked.")
            return
        ok, msg = delete_password(key, bc, service)
        self._status_label.setText(msg)
        if ok:
            self.deleted = True
            self._hide()
            self.on_changed()
            self.accept()

    def done(self, result: int) -> None:
        self._hide()
        super().done(result)
