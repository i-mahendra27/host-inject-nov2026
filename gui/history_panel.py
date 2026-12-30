"""History panel - audit log viewer with filtering."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame,
    QTableWidget, QTableWidgetItem, QPushButton,
    QHeaderView, QFileDialog, QMessageBox, QComboBox, QLabel
)
from PyQt6.QtCore import Qt, QDate
from PyQt6.QtGui import QColor, QIcon

from core.audit_logger import load_log, save_log
from gui.icons import pixmap, set_icon
from gui.styles import theme_color
from gui.tables import style_table


class HistoryPanel(QWidget):
    """Panel for viewing and managing audit log."""

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self._setup_ui()
        self.refresh_table()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Filter group
        filter_layout = QHBoxLayout()

        # Action filter
        filter_layout.addWidget(QLabel("Filter:"))
        self.action_filter = QComboBox()
        self.action_filter.addItems(["All", "inject", "undo", "restore", "backup"])
        self.action_filter.currentTextChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self.action_filter)

        # Status filter
        self.status_filter = QComboBox()
        self.status_filter.addItems(["All Status", "success", "failed", "unknown"])
        self.status_filter.currentTextChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self.status_filter)

        filter_layout.addStretch()

        # Refresh button
        refresh_btn = QPushButton("Refresh")
        refresh_btn.setProperty("secondary", True)
        set_icon(refresh_btn, "refresh")
        refresh_btn.clicked.connect(self.refresh_table)
        filter_layout.addWidget(refresh_btn)

        log_card = QFrame()
        log_card.setObjectName("card")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(16, 14, 16, 14)

        # Add filters
        log_layout.addLayout(filter_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["#", "Time", "Action", "Tag", "Status", "Lines"])
        self.table.setColumnWidth(0, 48)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setColumnWidth(3, 150)
        self.table.setColumnWidth(4, 120)
        style_table(self.table, tag_column=3)
        log_layout.addWidget(self.table)

        # Buttons
        btn_layout = QHBoxLayout()
        self.export_csv_btn = QPushButton("Export CSV")
        set_icon(self.export_csv_btn, "upload")
        self.export_csv_btn.setProperty("secondary", True)
        self.export_csv_btn.clicked.connect(self._on_export_csv)
        self.export_json_btn = QPushButton("Export JSON")
        set_icon(self.export_json_btn, "upload")
        self.export_json_btn.setProperty("secondary", True)
        self.export_json_btn.clicked.connect(self._on_export_json)
        self.clear_btn = QPushButton("Clear all")
        set_icon(self.clear_btn, "trash")
        self.clear_btn.setProperty("secondary", True)
        self.clear_btn.clicked.connect(self._on_clear_all)
        btn_layout.addWidget(self.export_csv_btn)
        btn_layout.addWidget(self.export_json_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.clear_btn)
        log_layout.addLayout(btn_layout)

        layout.addWidget(log_card)

    def _on_filter_changed(self):
        """Apply filters and refresh table."""
        self.refresh_table()

    def refresh_table(self):
        """Load and display audit log with filters."""
        entries = load_log()
        filtered = self._apply_filters(entries)

        self.table.setRowCount(len(filtered))

        for i, entry in enumerate(filtered):
            self.table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QTableWidgetItem(entry.get("timestamp", "").replace("T", "  ")))

            # Action with icon
            action = entry.get("action", "")
            action_icon = {
                "inject": "plus",
                "undo": "undo",
                "restore": "restore",
                "backup": "archive"
            }.get(action, "info")
            action_item = QTableWidgetItem(QIcon(pixmap(action_icon, theme_color("muted"))), action)
            self.table.setItem(i, 2, action_item)

            self.table.setItem(i, 3, QTableWidgetItem(entry.get("tag") or ""))

            # Status with color
            status = entry.get("status", "")
            status_item = QTableWidgetItem(status)
            look = {"success": ("success", "check"), "failed": ("error", "cross")}.get(status)
            if look:
                color, icon = theme_color(look[0]), look[1]
                status_item.setForeground(QColor(color))
                status_item.setIcon(QIcon(pixmap(icon, color)))
            self.table.setItem(i, 4, status_item)

            # Count lines
            entries_list = entry.get("entries", [])
            self.table.setItem(i, 5, QTableWidgetItem(str(len(entries_list))))

    def _apply_filters(self, entries: list) -> list:
        """Apply current filters to entries."""
        action_filter = self.action_filter.currentText()
        status_filter = self.status_filter.currentText()

        filtered = []
        for entry in entries:
            # Action filter
            if action_filter != "All" and entry.get("action") != action_filter:
                continue

            # Status filter
            if status_filter != "All Status" and entry.get("status") != status_filter:
                continue

            filtered.append(entry)

        return filtered

    def _on_export_csv(self):
        """Export log to CSV."""
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Audit Log", "audit_log.csv", "CSV Files (*.csv)"
        )
        if not path:
            return

        entries = load_log()
        import csv
        try:
            with open(path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=["timestamp", "action", "tag", "status", "entries"])
                writer.writeheader()
                for entry in entries:
                    writer.writerow({
                        "timestamp": entry.get("timestamp", ""),
                        "action": entry.get("action", ""),
                        "tag": entry.get("tag") or "",
                        "status": entry.get("status", ""),
                        "entries": str(entry.get("entries", [])),
                    })
            self.main_window.show_toast(f"Log exported to {path}")
        except Exception as e:
            self.main_window.show_toast(f"Export failed: {e}", is_error=True)

    def _on_export_json(self):
        """Export audit log to JSON."""
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Audit Log", "audit_log.json", "JSON Files (*.json)"
        )
        if not path:
            return

        import json
        entries = load_log()
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(entries, f, indent=2, ensure_ascii=False)
            self.main_window.show_toast(f"Log exported to {path}")
        except Exception as e:
            self.main_window.show_toast(f"Export failed: {e}", is_error=True)

    def _on_clear_all(self):
        """Clear all audit log entries."""
        reply = QMessageBox.question(
            self, "Confirm", "Delete all audit history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        save_log([])
        self.refresh_table()
        self.main_window.show_toast("Audit history cleared")
