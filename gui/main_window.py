"""Main window: sidebar nav, stacked views, auto-lock, lock/re-unlock flow."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from core.store import (
    Blockchain,
    load_blockchain,
    load_master_info,
    sync_passwords_table,
)
from gui.chain_view import ChainView
from gui.clipboard import ClipboardHelper
from gui.health_view import HealthView
from gui.login_dialog import LoginDialog
from gui.session import AUTO_LOCK_SECONDS, VaultSession
from gui.vault_view import VaultView


class MainWindow(QMainWindow):
    def __init__(self, session: VaultSession, parent=None):
        super().__init__(parent)
        self.session = session
        self.setWindowTitle("⛓ ChainVault")
        self.resize(1080, 680)

        self.clipboard_helper = ClipboardHelper(self)

        # ── auto-lock timer ──
        self._lock_timer = QTimer(self)
        self._lock_timer.setSingleShot(True)
        self._lock_timer.timeout.connect(self.lock_vault)
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._tick_countdown)
        self._lock_remaining = AUTO_LOCK_SECONDS
        self._locked = False

        # Install activity filter on the whole application.
        from PySide6.QtWidgets import QApplication

        QApplication.instance().installEventFilter(self)

        self._build_ui()
        self.refresh_all()
        self._reset_lock_timer()
        self._countdown_timer.start()

    # ── UI ──
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(180)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(10, 14, 10, 14)
        side_layout.setSpacing(6)

        brand = QPushButton("⛓ ChainVault")
        brand.setObjectName("BrandButton")
        brand.setEnabled(False)
        side_layout.addWidget(brand)

        self._nav_buttons: dict[str, QPushButton] = {}
        for index, label in enumerate(("Vault", "Chain", "Health")):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked=False, i=index: self._switch_view(i))
            self._nav_buttons[label] = btn
            side_layout.addWidget(btn)

        side_layout.addStretch(1)

        self._lock_button = QPushButton("Lock now")
        self._lock_button.clicked.connect(self.lock_vault)
        side_layout.addWidget(self._lock_button)

        root.addWidget(sidebar)

        # Stacked views
        self.stack = QStackedWidget()
        self.vault_view = VaultView(
            self.session, self.clipboard_helper, on_changed=self.refresh_all, parent=self
        )
        self.chain_view = ChainView(self.session, parent=self)
        self.health_view = HealthView(self.session, parent=self)
        self.stack.addWidget(self.vault_view)
        self.stack.addWidget(self.chain_view)
        self.stack.addWidget(self.health_view)
        root.addWidget(self.stack, 1)

        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)

        self._switch_view(0)

    def _switch_view(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        labels = ("Vault", "Chain", "Health")
        for i, label in enumerate(labels):
            self._nav_buttons[label].setChecked(i == index)
        self._reset_lock_timer()
        self.refresh_all()

    # ── refresh ──
    def refresh_all(self, message: str | None = None) -> None:
        if self.session.is_unlocked:
            self.vault_view.refresh()
            self.chain_view.refresh()
            self.health_view.refresh()
            self._update_status_bar()
        if message:
            self._status_bar.showMessage(message, 5000)

    def _update_status_bar(self) -> None:
        if not hasattr(self, "_status_bar"):
            return
        bc = self.session.blockchain
        count = len(self.vault_view.entries) if hasattr(self, "vault_view") else 0
        if bc is not None and bc.chain:
            valid = "✓ Valid" if bc.is_valid() else "✗ CORRUPT"
            text = f"{count} entries • ⛓ {len(bc.chain)} blocks • {valid}"
        elif bc is not None:
            text = f"{count} entries • ⛓ Empty chain"
        else:
            text = "Vault locked"
        lock_text = f" • auto-lock {self._lock_remaining}s" if not self._locked else ""
        self._status_bar.showMessage(text + lock_text)

    # ── auto-lock ──
    def _reset_lock_timer(self) -> None:
        if self._locked:
            return
        self._lock_remaining = AUTO_LOCK_SECONDS
        self._lock_timer.start(AUTO_LOCK_SECONDS * 1000)
        self._update_status_bar()

    def _tick_countdown(self) -> None:
        if self._locked:
            return
        if self._lock_remaining > 0:
            self._lock_remaining -= 1
        self._update_status_bar()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt camelCase)
        if self._locked:
            return super().eventFilter(watched, event)
        etype = event.type()
        if etype in (
            QEvent.Type.KeyPress,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.Wheel,
            QEvent.Type.TouchBegin,
        ):
            self._reset_lock_timer()
        return super().eventFilter(watched, event)

    # ── lock / unlock ──
    def lock_vault(self) -> None:
        if self._locked:
            return
        self._locked = True
        self._lock_timer.stop()
        self._countdown_timer.stop()
        self.clipboard_helper.clear_now()

        self.session.clear()
        self.hide()

        stored_hash, stored_salt = load_master_info()
        if not stored_hash or not stored_salt:
            # No master info (should not happen while unlocked) — quit.
            from PySide6.QtWidgets import QApplication

            QApplication.instance().quit()
            return

        dialog = LoginDialog(is_setup=False, stored_hash=stored_hash, stored_salt=stored_salt, parent=None)
        result = dialog.exec()
        if result != dialog.DialogCode.Accepted or dialog.encryption_key is None:
            from PySide6.QtWidgets import QApplication

            QApplication.instance().quit()
            return

        self.session.master_password = dialog.master_password
        self.session.encryption_key = dialog.encryption_key
        try:
            self.session.blockchain = load_blockchain(dialog.encryption_key)
        except Exception as ex:
            self.session.blockchain = Blockchain()
            QMessageBox.warning(self, "ChainVault", f"Chain load warning: {ex}")
        try:
            if self.session.blockchain is not None:
                sync_passwords_table(dialog.encryption_key, self.session.blockchain)
        except Exception as ex:
            QMessageBox.warning(self, "ChainVault", f"Sync warning: {ex}")

        self._locked = False
        self.show()
        self.raise_()
        self.activateWindow()
        self.refresh_all("Vault unlocked.")
        self._reset_lock_timer()
        self._countdown_timer.start()

    def closeEvent(self, event) -> None:  # noqa: N802
        self.clipboard_helper.clear_now()
        self.session.clear()
        super().closeEvent(event)
