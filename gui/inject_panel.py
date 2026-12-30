"""Inject panel - form input and queue management."""
from PyQt6.QtWidgets import (
    QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QLabel, QInputDialog
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon

from core.validator import (
    validate_ip, validate_domain, get_ip_type,
    find_queue_conflicts, parse_hosts_entries
)
from core.hosts_writer import read_hosts
from gui.icons import pixmap, set_icon
from gui.styles import theme_color
from gui.tables import mono_item, style_table


class InjectPanel(QWidget):
    """Panel for adding whitelist entries to queue."""

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.queue: list[dict] = []
        self.conflicts: list[dict] = []
        self._setup_ui()
        self._refresh_table()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)

        # Input form: one row
        form = QFrame()
        form.setObjectName("card")
        form_layout = QGridLayout(form)
        form_layout.setContentsMargins(16, 12, 16, 16)
        form_layout.setHorizontalSpacing(12)
        form_layout.setVerticalSpacing(6)

        self.ip_label = QLabel()
        self.ip_input = QLineEdit("127.0.0.1")
        self.ip_input.setObjectName("mono")
        self.ip_input.setPlaceholderText("127.0.0.1 or ::1")
        domain_label = QLabel("Domain")
        self.domain_input = QLineEdit()
        self.domain_input.setObjectName("mono")
        self.domain_input.setPlaceholderText("example.local")
        tag_label = QLabel("Tag (optional)")
        self.tag_input = QLineEdit()
        self.tag_input.setPlaceholderText("Group name")
        self.tag_input.setToolTip("Written as a '# tag' comment above the entry")

        fields = ((self.ip_label, self.ip_input, 3), (domain_label, self.domain_input, 5),
                  (tag_label, self.tag_input, 3))
        for column, (label, field, stretch) in enumerate(fields):
            label.setObjectName("fieldLabel")
            label.setBuddy(field)
            form_layout.addWidget(label, 0, column)
            form_layout.addWidget(field, 1, column)
            form_layout.setColumnStretch(column, stretch)
            field.textChanged.connect(self._validate_form)
            field.returnPressed.connect(self._on_return_pressed)

        self.add_btn = QPushButton("Add")
        self.add_btn.setProperty("secondary", True)
        self.add_btn.setToolTip("Add to queue [Enter]")
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self._on_add_to_queue)
        set_icon(self.add_btn, "plus")
        form_layout.addWidget(self.add_btn, 1, 3)

        self.error_label = QLabel("")
        self.error_label.setObjectName("errorLabel")
        self.error_label.setVisible(False)
        form_layout.addWidget(self.error_label, 2, 0, 1, 4)
        layout.addWidget(form)

        # Queue
        queue_card = QFrame()
        queue_card.setObjectName("card")
        queue_layout = QVBoxLayout(queue_card)
        queue_layout.setContentsMargins(1, 4, 1, 1)
        queue_layout.setSpacing(0)

        self.empty_state = QLabel("Queue is empty\n\nAdd an entry above, or use Import/Export to load a list")
        self.empty_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state.setObjectName("muted")
        queue_layout.addWidget(self.empty_state, 1)

        self.queue_table = QTableWidget()
        self.queue_table.setColumnCount(4)
        self.queue_table.setHorizontalHeaderLabels(["Tag", "IP address", "Domain", "Status"])
        self.queue_table.setColumnWidth(0, 130)
        self.queue_table.setColumnWidth(1, 140)
        self.queue_table.setColumnWidth(3, 200)
        self.queue_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.queue_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.queue_table.setSelectionMode(QTableWidget.SelectionMode.MultiSelection)
        self.queue_table.itemSelectionChanged.connect(self._on_selection_changed)
        style_table(self.queue_table, tag_column=0)
        queue_layout.addWidget(self.queue_table, 1)

        line = QFrame()
        line.setObjectName("line")
        queue_layout.addWidget(line)

        # Footer: actions for the selected rows, or for the whole queue
        footer = QHBoxLayout()
        footer.setContentsMargins(12, 10, 12, 10)
        footer.setSpacing(8)

        self.batch_toolbar = self._button_row(
            ("Edit", "edit", self._on_batch_edit),
            ("Toggle tag", "tag", self._on_batch_toggle_tag),
            ("Remove", "trash", self._on_remove_selected),
        )
        self.batch_toolbar.setVisible(False)
        footer.addWidget(self.batch_toolbar)

        self.queue_toolbar = self._button_row(
            ("Add comment", "plus", self._on_add_comment),
            ("Clear queue", "trash", self._on_clear_all),
        )
        footer.addWidget(self.queue_toolbar)

        footer.addStretch()
        self.queue_info = QLabel()
        self.queue_info.setObjectName("muted")
        footer.addWidget(self.queue_info)
        footer.addSpacing(8)
        self.preview_btn = QPushButton("Review changes")
        self.preview_btn.clicked.connect(self._on_preview)
        set_icon(self.preview_btn, "arrow")
        footer.addWidget(self.preview_btn)
        queue_layout.addLayout(footer)

        layout.addWidget(queue_card, 1)
        self._validate_form()

    @staticmethod
    def _button_row(*buttons) -> QWidget:
        """Row of secondary buttons from (text, icon, slot)."""
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        for text, icon, slot in buttons:
            button = QPushButton(text)
            button.setProperty("secondary", True)
            button.clicked.connect(slot)
            set_icon(button, icon)
            layout.addWidget(button)
        return row

    def _validate_form(self):
        """Validate input fields in real-time."""
        ip = self.ip_input.text().strip()
        domain = self.domain_input.text().strip()
        valid_ip = validate_ip(ip)
        valid_domain = validate_domain(domain)

        self.add_btn.setEnabled(valid_ip and valid_domain)

        ip_type = {"ipv4": "  ·  IPv4", "ipv6": "  ·  IPv6"}.get(get_ip_type(ip), "")
        self.ip_label.setText(f"IP address{ip_type}")

        if ip and not valid_ip:
            error = "Invalid IP address"
        elif domain and not valid_domain:
            error = "Invalid domain (RFC 1123)"
        else:
            error = ""
        self.error_label.setText(error)
        self.error_label.setVisible(bool(error))

    def _on_return_pressed(self):
        """Enter adds the entry when the form is valid."""
        if self.add_btn.isEnabled():
            self._on_add_to_queue()

    def _on_add_to_queue(self):
        """Add entry to queue."""
        entry = {
            "ip": self.ip_input.text().strip(),
            "domain": self.domain_input.text().strip(),
            "command": bool(self.tag_input.text().strip()),
            "tag": self.tag_input.text().strip() or None,
        }
        self.queue.append(entry)
        self._refresh_table()
        self._clear_form()
        self.main_window.show_toast("Added to queue")

    def _clear_form(self):
        """Clear input fields."""
        self.ip_input.setText("127.0.0.1")
        self.domain_input.clear()
        self.tag_input.clear()

    def _refresh_table(self):
        """Refresh queue table display."""
        self._update_conflicts()
        unresolved = self.unresolved_rows()
        row_conflicts = {c["row"]: c for c in reversed(self.conflicts) if c["severity"] == "error"}

        self.queue_table.setRowCount(len(self.queue))
        for i, entry in enumerate(self.queue):
            if entry.get("comment"):
                cells = [QTableWidgetItem(""), mono_item(""), mono_item(f"# {entry['comment']}"),
                         QTableWidgetItem("Comment")]
                for cell in cells:
                    cell.setForeground(QColor(theme_color("muted")))
            else:
                conflict = row_conflicts.get(i)
                if conflict is None:
                    status, color, icon = "Ready", "success", "check"
                elif i in unresolved:
                    status, color, icon = self._conflict_status(conflict), "warning", "alert"
                else:
                    status, color, icon = "Will replace the old entry", "success", "check"
                status_item = QTableWidgetItem(QIcon(pixmap(icon, theme_color(color))), status)
                status_item.setForeground(QColor(theme_color(color)))
                if conflict:
                    status_item.setToolTip(conflict["message"])
                cells = [QTableWidgetItem(entry.get("tag") or ""), mono_item(entry["ip"]),
                         mono_item(entry["domain"]), status_item]

            for column, cell in enumerate(cells):
                if i in unresolved:
                    cell.setBackground(QColor(theme_color("warning_bg")))
                self.queue_table.setItem(i, column, cell)

        # Counts
        count = len(self.queue)
        info = f"{count} {'entry' if count == 1 else 'entries'}"
        if unresolved:
            info += f", {len(unresolved)} to decide in Preview"
        self.queue_info.setText(info if count else "")
        self.empty_state.setVisible(not count)
        self.queue_table.setVisible(bool(count))

    @staticmethod
    def _conflict_status(conflict: dict) -> str:
        if conflict["type"] == "domain_ip":
            return f"Already on {conflict['existing_ip']}"
        return f"Overlaps {conflict['existing_domain']}"

    def _update_conflicts(self):
        """Detect conflicts between queue entries and existing hosts entries."""
        self.conflicts = find_queue_conflicts(self.queue, parse_hosts_entries(read_hosts()))

    def unresolved_rows(self) -> set[int]:
        """Queue rows with a conflict the user has not decided on."""
        return {
            c["row"] for c in self.conflicts
            if c["severity"] == "error" and not self.queue[c["row"]].get("override")
        }

    def _on_selection_changed(self):
        """Handle selection changes - show/hide batch toolbar."""
        count = len(set(item.row() for item in self.queue_table.selectedItems()))
        self.batch_toolbar.setVisible(count > 0)
        self.queue_toolbar.setVisible(count == 0)
        if count:
            self.queue_info.setText(f"{count} selected")
        else:
            self._refresh_table()

    def _on_batch_edit(self):
        """Open batch edit dialog for selected entries."""
        selected_rows = sorted(set(item.row() for item in self.queue_table.selectedItems()))
        if not selected_rows:
            return

        from gui.batch_edit_dialog import BatchEditDialog
        entries = [self.queue[i] for i in selected_rows]
        dialog = BatchEditDialog(self, entries)
        if dialog.exec():
            updated = dialog.get_updated_entries()
            for i, row in enumerate(selected_rows):
                self.queue[row] = updated[i]
            self._refresh_table()
            self.main_window.show_toast(f"Updated {len(updated)} entries")

    def _on_batch_toggle_tag(self):
        """Toggle the tag on selected entries."""
        selected_rows = sorted(set(item.row() for item in self.queue_table.selectedItems()))
        if not selected_rows:
            return
        for row in selected_rows:
            entry = self.queue[row]
            entry["tag"] = None if entry.get("tag") else "Batch"
            entry["command"] = bool(entry["tag"])
        self._refresh_table()
        self.main_window.show_toast(f"Toggled {len(selected_rows)} entries")

    def _on_add_comment(self):
        """Add a standalone comment entry to the queue."""
        text, ok = QInputDialog.getText(self, "Add Comment", "Comment text:")
        text = text.strip()
        if not ok or not text:
            return

        self.queue.append({
            "type": "comment",
            "comment": text,
            "ip": "",
            "domain": "",
            "command": False,
            "tag": None,
        })
        self._refresh_table()
        self.main_window.show_toast("Comment added to queue")

    def _on_remove_selected(self):
        """Remove selected rows from queue."""
        rows = sorted(set(item.row() for item in self.queue_table.selectedItems()), reverse=True)
        if not rows:
            return
        for row in rows:
            if 0 <= row < len(self.queue):
                del self.queue[row]
        # Selection is by row number and would now point at other entries
        self.queue_table.clearSelection()
        self._refresh_table()

    def _on_clear_all(self):
        """Clear all entries from queue."""
        if not self.queue:
            return
        reply = QMessageBox.question(
            self, "Confirm", "Remove all entries from queue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.queue = []
            self._refresh_table()
            self.main_window.show_toast("Queue cleared")

    def _on_preview(self):
        """Switch to preview with queue data."""
        if not self.queue:
            QMessageBox.warning(self, "Warning", "Queue is empty!")
            return
        self.main_window.switch_to_preview()
