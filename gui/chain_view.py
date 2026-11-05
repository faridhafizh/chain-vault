"""Chain view: ledger table + integrity verification."""
from __future__ import annotations

import json
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


def _short_hash(h: str, n: int = 6) -> str:
    if not h:
        return "-"
    return h[:n] + "…" + h[-n:]


def _fmt_time(ts: float) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
    except Exception:
        return str(ts)


class ChainView(QWidget):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self._status_label = QLabel("⛓ Empty chain")
        self._status_label.setObjectName("MutedLabel")
        layout.addWidget(self._status_label)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["#", "Timestamp", "Operation", "Service", "Hash"]
        )
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.setAlternatingRowColors(True)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        mono.setPointSize(10)
        self._table.setFont(mono)
        layout.addWidget(self._table, 1)

        button_row = QHBoxLayout()
        self._verify_button = QPushButton("Verify integrity")
        self._verify_button.setObjectName("PrimaryButton")
        self._verify_button.clicked.connect(self._verify)
        button_row.addWidget(self._verify_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)

    def refresh(self) -> None:
        bc = self.session.blockchain
        self._table.setRowCount(0)
        if bc is None:
            self._status_label.setText("Vault is locked.")
            return
        for block in bc.chain:
            row = self._table.rowCount()
            self._table.insertRow(row)
            self._table.setItem(row, 0, QTableWidgetItem(str(block.index)))
            self._table.setItem(row, 1, QTableWidgetItem(_fmt_time(block.timestamp)))

            op = "add"
            service = "-"
            try:
                data = json.loads(block.data)
                if isinstance(data, dict):
                    op = str(data.get("op", "add"))
                    service = str(data.get("service", "-"))
                    if op == "update" and data.get("old_service"):
                        service = f"{data['old_service']} → {service}"
            except Exception:
                op = "add"
                service = "(non-entry block)"

            self._table.setItem(row, 2, QTableWidgetItem(op))
            self._table.setItem(row, 3, QTableWidgetItem(service))
            self._table.setItem(row, 4, QTableWidgetItem(_short_hash(block.hash)))

        if bc.chain:
            valid = bc.is_valid()
            last = _fmt_time(bc.chain[-1].timestamp)
            self._status_label.setText(
                f"⛓ {len(bc.chain)} blocks • {'✓ Valid' if valid else '✗ CORRUPT'} • last {last}"
            )
            self._status_label.setObjectName("SuccessLabel" if valid else "ErrorLabel")
        else:
            self._status_label.setText("⛓ Empty chain")
            self._status_label.setObjectName("MutedLabel")
        self._polish_status()

    def _polish_status(self) -> None:
        # Re-apply stylesheet for the (possibly changed) object name.
        self._status_label.style().unpolish(self._status_label)
        self._status_label.style().polish(self._status_label)

    def _verify(self) -> None:
        bc = self.session.blockchain
        if bc is None:
            self._status_label.setText("Vault is locked.")
            return
        valid = bc.is_valid()
        if valid:
            msg = f"✓ Chain valid — {len(bc.chain)} blocks, no tampering detected."
            self._status_label.setObjectName("SuccessLabel")
        else:
            msg = "✗ CORRUPT — chain integrity failed!"
            self._status_label.setObjectName("ErrorLabel")
        self._status_label.setText(msg)
        self._polish_status()
