"""Health view: summary counts + weakest-first table."""
from __future__ import annotations

import time

from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.store import (
    calculate_password_health,
    list_passwords,
    password_health_reason,
)

_HEALTH_COLORS = {
    "Strong": QColor("#34d399"),
    "Fair": QColor("#fbbf24"),
    "Weak": QColor("#f87171"),
    "Unknown": QColor("#7e8a99"),
}
_ORDER = {"Weak": 0, "Fair": 1, "Strong": 2, "Unknown": 3}


class HealthView(QWidget):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self._summary_label = QLabel("Health —")
        self._summary_label.setObjectName("TitleLabel")
        layout.addWidget(self._summary_label)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["Service", "Username", "Health", "Why", "Age"]
        )
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.setAlternatingRowColors(True)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        mono.setPointSize(10)
        self._table.setFont(mono)
        layout.addWidget(self._table, 1)

    def refresh(self) -> None:
        self._table.setRowCount(0)
        if self.session.encryption_key is None:
            self._summary_label.setText("Health — vault locked")
            return
        entries = list_passwords(self.session.encryption_key)

        rows = []
        for e in entries:
            if e["password"] is None:
                h, why, age = "Unknown", "decrypt fail", "-"
            else:
                h = calculate_password_health(e["password"], e["timestamp"])
                why = password_health_reason(e["password"], e["timestamp"])
                age_days = (time.time() - e["timestamp"]) / 86400
                age = f"{age_days:.0f}d"
            rows.append((_ORDER.get(h, 3), e["service"].lower(), e, h, why, age))
        rows.sort(key=lambda x: (x[0], x[1]))

        counts: dict[str, int] = {}
        for _, _, _e, h, _why, _age in rows:
            counts[h] = counts.get(h, 0) + 1
        parts = [
            f"{k} {v}"
            for k, v in sorted(counts.items(), key=lambda x: _ORDER.get(x[0], 9))
        ]
        self._summary_label.setText("Health — " + "  •  ".join(parts) if parts else "Health — no entries")

        for _, _, e, h, why, age in rows:
            row = self._table.rowCount()
            self._table.insertRow(row)
            self._table.setItem(row, 0, QTableWidgetItem(e["service"]))
            self._table.setItem(row, 1, QTableWidgetItem(e["username"]))
            health_item = QTableWidgetItem(h)
            if h in _HEALTH_COLORS:
                health_item.setForeground(_HEALTH_COLORS[h])
            self._table.setItem(row, 2, health_item)
            self._table.setItem(row, 3, QTableWidgetItem(why))
            self._table.setItem(row, 4, QTableWidgetItem(age))
