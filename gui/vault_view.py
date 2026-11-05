"""Vault view: searchable table with CRUD toolbar."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.store import calculate_password_health, delete_password, list_passwords
from gui.session import REVEAL_SECONDS

_HEALTH_COLORS = {
    "Strong": QColor("#34d399"),
    "Fair": QColor("#fbbf24"),
    "Weak": QColor("#f87171"),
}


class VaultView(QWidget):
    def __init__(self, session, clipboard_helper, on_changed, parent=None):
        super().__init__(parent)
        self.session = session
        self.clipboard_helper = clipboard_helper
        self.on_changed = on_changed  # callable(msg: str | None) refreshes all views
        self.entries: list[dict] = []
        self.filtered: list[dict] = []
        self.search_query = ""
        self._revealed_service: str | None = None
        self._in_refresh = False

        self._reveal_timer = QTimer(self)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._hide_revealed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Toolbar row 1: search
        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("Search service, username or URL…")
        self._search_edit.textChanged.connect(self._on_search_changed)
        layout.addWidget(self._search_edit)

        # Toolbar row 2: actions
        toolbar = QHBoxLayout()
        self._new_button = QPushButton("New")
        self._new_button.setObjectName("PrimaryButton")
        self._new_button.clicked.connect(self._add_entry)
        self._edit_button = QPushButton("Edit")
        self._edit_button.clicked.connect(self._edit_selected)
        self._delete_button = QPushButton("Delete")
        self._delete_button.setObjectName("DangerButton")
        self._delete_button.clicked.connect(self._delete_selected)
        self._reveal_button = QPushButton("Reveal")
        self._reveal_button.clicked.connect(self._toggle_reveal_selected)
        self._copy_button = QPushButton("Copy password")
        self._copy_button.clicked.connect(self._copy_selected)
        for btn in (
            self._new_button,
            self._edit_button,
            self._delete_button,
            self._reveal_button,
            self._copy_button,
        ):
            toolbar.addWidget(btn)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)

        # Table
        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["#", "Service", "Username", "Password", "URL", "Health"]
        )
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.setAlternatingRowColors(True)
        header = self._table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._table.itemDoubleClicked.connect(lambda _item: self._open_selected())
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        mono.setPointSize(10)
        self._table.setFont(mono)
        layout.addWidget(self._table, 1)

        self._count_label = QLabel("")
        self._count_label.setObjectName("MutedLabel")
        layout.addWidget(self._count_label)

        self._status_label = QLabel("")
        self._status_label.setObjectName("MutedLabel")
        layout.addWidget(self._status_label)

    # ── data ──
    def refresh(self) -> None:
        self._hide_revealed()
        if self.session.encryption_key is None:
            self.entries = []
        else:
            self.entries = list_passwords(self.session.encryption_key)
        self._apply_filter()

    def _apply_filter(self) -> None:
        q = self.search_query.strip().lower()
        if not q:
            self.filtered = list(self.entries)
        else:
            self.filtered = [
                e
                for e in self.entries
                if q in (e["service"] + " " + e["username"] + " " + (e["url"] or "")).lower()
            ]
        self._refresh_table()

    def _refresh_table(self) -> None:
        # Suppress selection-changed handling while rebuilding rows:
        # setRowCount(0) fires selection events with no selection, which
        # would otherwise immediately hide a just-revealed password.
        # Also preserve the selected service across the rebuild.
        selected_service = None
        current = self._selected_entry()
        if current is not None:
            selected_service = current["service"]
        self._in_refresh = True
        try:
            self._refresh_table_rows()
            if selected_service is not None:
                for row, e in enumerate(self.filtered):
                    if e["service"] == selected_service:
                        self._table.setCurrentCell(row, 0)
                        break
        finally:
            self._in_refresh = False
        self._update_action_buttons()

    def _refresh_table_rows(self) -> None:
        self._table.setRowCount(0)
        for i, e in enumerate(self.filtered, 1):
            row = i - 1
            self._table.insertRow(row)
            self._table.setItem(row, 0, QTableWidgetItem(str(i)))

            service_item = QTableWidgetItem(e["service"])
            service_item.setData(Qt.ItemDataRole.UserRole, e["service"])
            self._table.setItem(row, 1, service_item)
            self._table.setItem(row, 2, QTableWidgetItem(e["username"]))

            if e["password"] is None:
                pw_text = "DECRYPT FAIL"
            elif self._revealed_service == e["service"]:
                pw_text = e["password"]
            else:
                pw_text = "••••••••"
            self._table.setItem(row, 3, QTableWidgetItem(pw_text))
            self._table.setItem(row, 4, QTableWidgetItem(e["url"] or "N/A"))

            health = (
                calculate_password_health(e["password"], e["timestamp"])
                if e["password"]
                else "Unknown"
            )
            health_item = QTableWidgetItem(health)
            if health in _HEALTH_COLORS:
                health_item.setForeground(_HEALTH_COLORS[health])
            self._table.setItem(row, 5, health_item)

        self._count_label.setText(f"{len(self.filtered)} of {len(self.entries)} entries")
        self._update_action_buttons()

    def _on_search_changed(self, text: str) -> None:
        self.search_query = text
        self._hide_revealed()
        self._apply_filter()

    # ── selection ──
    def _selected_entry(self) -> dict | None:
        row = self._table.currentRow()
        if 0 <= row < len(self.filtered):
            return self.filtered[row]
        return None

    def _on_selection_changed(self) -> None:
        if self._in_refresh:
            return
        entry = self._selected_entry()
        if entry is not None and self._revealed_service != entry["service"]:
            # Genuine user selection change away from the revealed row.
            self._hide_revealed()
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        has_selection = self._selected_entry() is not None
        self._edit_button.setEnabled(has_selection)
        self._delete_button.setEnabled(has_selection)
        self._copy_button.setEnabled(has_selection)
        self._reveal_button.setEnabled(has_selection)
        if has_selection and self._revealed_service == self._selected_entry()["service"]:
            self._reveal_button.setText("Hide")
        else:
            self._reveal_button.setText("Reveal")

    # ── reveal ──
    def _toggle_reveal_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None or entry["password"] is None:
            return
        if self._revealed_service == entry["service"]:
            self._hide_revealed()
            return
        self._revealed_service = entry["service"]
        self._refresh_table()
        self._reveal_timer.start(REVEAL_SECONDS * 1000)
        # Restore selection highlight position (table refresh clears it in some styles)
        for row, e in enumerate(self.filtered):
            if e["service"] == entry["service"]:
                self._table.setCurrentCell(row, 0)
                break

    def _hide_revealed(self) -> None:
        if self._revealed_service is None:
            self._update_action_buttons()
            return
        self._revealed_service = None
        self._reveal_timer.stop()
        # Avoid recursive selection handling during refresh where possible.
        self._refresh_table()

    # ── CRUD ──
    def _add_entry(self) -> None:
        from gui.entry_dialog import EntryDialog

        dialog = EntryDialog(self.session, None, self)
        if dialog.exec() == dialog.DialogCode.Accepted and dialog.saved:
            self.on_changed(getattr(dialog, "_saved_message", None) or "Saved.")

    def _edit_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        from gui.entry_dialog import EntryDialog

        dialog = EntryDialog(self.session, entry, self)
        if dialog.exec() == dialog.DialogCode.Accepted and dialog.saved:
            self.on_changed(getattr(dialog, "_saved_message", None) or "Saved.")

    def _open_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        from gui.detail_dialog import DetailDialog

        dialog = DetailDialog(
            self.session,
            entry,
            self.clipboard_helper,
            on_changed=lambda: self.on_changed(None),
            parent=self,
        )
        dialog.exec()

    def _delete_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        service = entry["service"]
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
            self.on_changed(msg)

    def _copy_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None or not entry["password"]:
            self._status_label.setText("Nothing to copy.")
            return
        self.clipboard_helper.copy_secret(entry["password"])
        self._status_label.setText("Copied to clipboard (auto-clears soon)!")

    def selected_count(self) -> int:
        return len(self.entries)
