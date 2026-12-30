"""Inject panel - form input and queue management."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QGroupBox, QLineEdit, QCheckBox, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QLabel,
    QInputDialog, QTabWidget
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

from core.validator import (
    validate_ip, validate_domain, validate_wildcard_domain, get_ip_type,
    check_conflicts, parse_hosts_entries
)
from core.hosts_writer import read_hosts


class InjectPanel(QWidget):
    """Panel for adding whitelist entries to queue."""

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.queue: list[dict] = []
        self.conflicts: list[dict] = []
        self._setup_ui()
        self._show_empty_state()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Input form group
        form_group = QGroupBox("Add Whitelist")
        form_layout = QGridLayout()

        # IP Address
        ip_label = QLabel("IP Address")
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("127.0.0.1")
        self.ip_input.setText("127.0.0.1")

        # IP type badge
        self.ip_badge = QLabel("IPv4")
        self.ip_badge.setStyleSheet("""
            QLabel {
                background-color: #3b82f6;
                color: white;
                padding: 2px 8px;
                border-radius: 4px;
                font-size: 11px;
                font-weight: bold;
            }
        """)

        ip_layout = QHBoxLayout()
        ip_layout.addWidget(self.ip_input)
        ip_layout.addWidget(self.ip_badge)

        form_layout.addWidget(ip_label, 0, 0)
        form_layout.addLayout(ip_layout, 0, 1, 1, 3)

        # Domain
        domain_label = QLabel("Domain")
        self.domain_input = QLineEdit()
        self.domain_input.setPlaceholderText("example.local")
        self.wildcard_checkbox = QCheckBox("Wildcard")
        self.wildcard_checkbox.setToolTip("Creates entries for all subdomains")
        form_layout.addWidget(domain_label, 1, 0)
        form_layout.addWidget(self.domain_input, 1, 1, 1, 2)
        form_layout.addWidget(self.wildcard_checkbox, 1, 3)

        # Command checkbox
        self.command_checkbox = QCheckBox("Command")
        self.command_checkbox.stateChanged.connect(self._on_command_toggled)
        tag_label = QLabel("Tag/Command")
        self.tag_input = QLineEdit()
        self.tag_input.setPlaceholderText("Group name...")
        self.tag_input.setEnabled(False)
        form_layout.addWidget(self.command_checkbox, 2, 0)
        form_layout.addWidget(tag_label, 2, 2)
        form_layout.addWidget(self.tag_input, 2, 3)

        # Error label
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #ff6b6b;")
        self.error_label.setVisible(False)
        form_layout.addWidget(self.error_label, 3, 0, 1, 4)

        # Wildcard helper text
        self.wildcard_helper = QLabel("Creates entries for all subdomains")
        self.wildcard_helper.setStyleSheet("color: #9ca3af; font-size: 11px;")
        self.wildcard_helper.setVisible(False)
        form_layout.addWidget(self.wildcard_helper, 4, 1, 1, 3)

        # Add button
        self.add_btn = QPushButton("➕ Add to Queue")
        self.add_btn.setProperty("secondary", True)
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self._on_add_to_queue)
        form_layout.addWidget(self.add_btn, 5, 0, 1, 4)

        form_group.setLayout(form_layout)
        layout.addWidget(form_group)

        # Queue table group
        self.queue_group = QGroupBox("Queue")
        group_layout = QVBoxLayout(self.queue_group)

        self.queue_tabs = QTabWidget()

        # --- Queue tab ---
        self.queue_tab = QWidget()
        queue_layout = QVBoxLayout(self.queue_tab)

        # Empty state widget
        self.empty_state = QLabel()
        self.empty_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state.setStyleSheet("""
            QLabel {
                color: #6b7280;
                font-size: 14px;
                padding: 40px;
            }
        """)
        self.empty_state.setVisible(False)
        queue_layout.addWidget(self.empty_state)

        self.queue_table = QTableWidget()
        self.queue_table.setColumnCount(4)
        self.queue_table.setHorizontalHeaderLabels(["#", "Cmd", "IP", "Domain"])
        self.queue_table.setColumnWidth(0, 40)
        self.queue_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.queue_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.queue_table.setSelectionMode(QTableWidget.SelectionMode.MultiSelection)
        self.queue_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.queue_table.itemSelectionChanged.connect(self._on_selection_changed)
        queue_layout.addWidget(self.queue_table)

        # Batch action toolbar (hidden by default)
        self.batch_toolbar = QWidget()
        self.batch_toolbar.setVisible(False)
        batch_layout = QHBoxLayout(self.batch_toolbar)
        batch_layout.setContentsMargins(0, 5, 0, 5)

        self.selection_badge = QLabel("0 selected")
        self.selection_badge.setStyleSheet("""
            QLabel {
                background-color: #3b82f6;
                color: white;
                padding: 4px 10px;
                border-radius: 12px;
                font-size: 11px;
                font-weight: bold;
            }
        """)
        batch_layout.addWidget(self.selection_badge)

        batch_layout.addSpacing(10)

        self.batch_edit_btn = QPushButton("✏ Edit Selected")
        self.batch_edit_btn.setProperty("secondary", True)
        self.batch_edit_btn.clicked.connect(self._on_batch_edit)
        batch_layout.addWidget(self.batch_edit_btn)

        self.batch_toggle_btn = QPushButton("🔄 Toggle Command")
        self.batch_toggle_btn.setProperty("secondary", True)
        self.batch_toggle_btn.clicked.connect(self._on_batch_toggle_command)
        batch_layout.addWidget(self.batch_toggle_btn)

        self.batch_delete_btn = QPushButton("🗑 Delete Selected")
        self.batch_delete_btn.setProperty("secondary", True)
        self.batch_delete_btn.clicked.connect(self._on_remove_selected)
        batch_layout.addWidget(self.batch_delete_btn)

        batch_layout.addStretch()
        queue_layout.addWidget(self.batch_toolbar)

        # Action buttons
        btn_layout = QHBoxLayout()
        self.remove_btn = QPushButton("🗑 Remove Selected")
        self.remove_btn.setProperty("secondary", True)
        self.remove_btn.clicked.connect(self._on_remove_selected)
        self.add_comment_btn = QPushButton("💬 Add Comment")
        self.add_comment_btn.setProperty("secondary", True)
        self.add_comment_btn.clicked.connect(self._on_add_comment)
        self.preview_btn = QPushButton("👁 Preview")
        self.preview_btn.clicked.connect(self._on_preview)
        self.clear_btn = QPushButton("🧹 Clear All")
        self.clear_btn.setProperty("secondary", True)
        self.clear_btn.clicked.connect(self._on_clear_all)
        self.apply_btn = QPushButton("✅ Apply Whitelist")
        self.apply_btn.clicked.connect(self._on_apply)

        btn_layout.addWidget(self.remove_btn)
        btn_layout.addWidget(self.add_comment_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.preview_btn)
        btn_layout.addWidget(self.apply_btn)
        queue_layout.addLayout(btn_layout)

        self.queue_tabs.addTab(self.queue_tab, "Queue (0)")

        # --- Conflicts tab ---
        self.conflicts_tab = QWidget()
        conflicts_layout = QVBoxLayout(self.conflicts_tab)

        self.conflicts_table = QTableWidget()
        self.conflicts_table.setColumnCount(4)
        self.conflicts_table.setHorizontalHeaderLabels(
            ["Severity", "Domain", "Existing", "New"]
        )
        self.conflicts_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        self.conflicts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        conflicts_layout.addWidget(self.conflicts_table)

        self.override_btn = QPushButton("⚠ Override Conflicts")
        self.override_btn.setProperty("secondary", True)
        self.override_btn.setEnabled(False)
        self.override_btn.clicked.connect(self._on_override_conflicts)
        conflicts_layout.addWidget(self.override_btn)

        self.queue_tabs.addTab(self.conflicts_tab, "Conflicts (0)")

        group_layout.addWidget(self.queue_tabs)
        layout.addWidget(self.queue_group)

        # Connect validation
        self.ip_input.textChanged.connect(self._validate_form)
        self.domain_input.textChanged.connect(self._validate_form)
        self.wildcard_checkbox.stateChanged.connect(self._validate_form)

    def _on_command_toggled(self, checked: bool):
        """Toggle tag input enabled state."""
        self.tag_input.setEnabled(checked)
        if not checked:
            self.tag_input.clear()

    def _validate_form(self):
        """Validate input fields in real-time."""
        ip = self.ip_input.text().strip()
        domain = self.domain_input.text().strip()
        command_on = self.command_checkbox.isChecked()
        tag = self.tag_input.text().strip() if command_on else ""
        wildcard_on = self.wildcard_checkbox.isChecked()

        valid_ip = validate_ip(ip) if ip else False

        # Validate domain - wildcard or regular
        if domain:
            if wildcard_on:
                valid_domain = validate_wildcard_domain(domain)
            else:
                valid_domain = validate_domain(domain)
        else:
            valid_domain = False

        valid_tag = bool(tag) if command_on else True

        is_valid = valid_ip and valid_domain and valid_tag

        self.add_btn.setEnabled(is_valid)

        # Show/hide wildcard helper
        self.wildcard_helper.setVisible(wildcard_on and bool(domain))

        # Update IP type badge
        ip_type = get_ip_type(ip)
        if ip_type == "ipv4":
            self.ip_badge.setText("IPv4")
            self.ip_badge.setStyleSheet("""
                QLabel {
                    background-color: #3b82f6;
                    color: white;
                    padding: 2px 8px;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: bold;
                }
            """)
        elif ip_type == "ipv6":
            self.ip_badge.setText("IPv6")
            self.ip_badge.setStyleSheet("""
                QLabel {
                    background-color: #10b981;
                    color: white;
                    padding: 2px 8px;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: bold;
                }
            """)
        else:
            self.ip_badge.setText("?")
            self.ip_badge.setStyleSheet("""
                QLabel {
                    background-color: #6b7280;
                    color: white;
                    padding: 2px 8px;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: bold;
                }
            """)

        # Update placeholder based on IP type
        if ip_type == "ipv6" or (not ip_type and ip.startswith(":")):
            self.ip_input.setPlaceholderText("::1 or fe80::1")
        else:
            self.ip_input.setPlaceholderText("127.0.0.1")

        # Show error
        wildcard_on = self.wildcard_checkbox.isChecked()
        if ip and not valid_ip:
            self.error_label.setText("Invalid IP address")
            self.error_label.setVisible(True)
        elif domain and not valid_domain:
            if wildcard_on:
                self.error_label.setText("Invalid wildcard (must be *.example.com)")
            else:
                self.error_label.setText("Invalid domain (RFC 1123)")
            self.error_label.setVisible(True)
        elif command_on and not tag:
            self.error_label.setText("Tag required when Command is enabled")
            self.error_label.setVisible(True)
        else:
            self.error_label.setVisible(False)

    def _on_add_to_queue(self):
        """Add entry to queue."""
        entry = {
            "ip": self.ip_input.text().strip(),
            "domain": self.domain_input.text().strip(),
            "command": self.command_checkbox.isChecked(),
            "tag": self.tag_input.text().strip() if self.command_checkbox.isChecked() else None,
            "wildcard": self.wildcard_checkbox.isChecked(),
        }
        self.queue.append(entry)
        self._refresh_table()
        self._clear_form()
        self.main_window.show_toast("Added to queue")

    def _clear_form(self):
        """Clear input fields."""
        self.ip_input.setText("127.0.0.1")
        self.domain_input.clear()
        self.command_checkbox.setChecked(False)
        self.tag_input.clear()
        self.wildcard_checkbox.setChecked(False)
        self.error_label.setVisible(False)
        self.add_btn.setEnabled(False)

    def _show_empty_state(self):
        """Show empty state message."""
        self.empty_state.setText("📋 Queue is empty\n\nAdd new entries or import from CSV")
        self.empty_state.setVisible(True)
        self.queue_table.setVisible(False)

    def _hide_empty_state(self):
        """Hide empty state, show table."""
        self.empty_state.setVisible(False)
        self.queue_table.setVisible(True)

    def _refresh_table(self):
        """Refresh queue table display."""
        self.queue_table.setRowCount(len(self.queue))

        for i, entry in enumerate(self.queue):
            self.queue_table.setItem(i, 0, QTableWidgetItem(str(i + 1)))

            if entry.get("comment"):
                # Standalone comment row: no IP, lighter text
                cmd_item = QTableWidgetItem("—")
                cmd_item.setForeground(QColor("#6b7280"))
                self.queue_table.setItem(i, 1, cmd_item)
                self.queue_table.setItem(i, 2, QTableWidgetItem(""))
                comment_item = QTableWidgetItem(f"# {entry['comment']}")
                comment_item.setForeground(QColor("#9ca3af"))
                self.queue_table.setItem(i, 3, comment_item)
                continue

            cmd_item = QTableWidgetItem("✓" if entry.get("command") else "—")
            cmd_item.setForeground(QColor("#10b981") if entry.get("command") else QColor("#6b7280"))
            self.queue_table.setItem(i, 1, cmd_item)
            self.queue_table.setItem(i, 2, QTableWidgetItem(entry["ip"]))
            domain_text = entry["domain"]
            if entry.get("wildcard"):
                domain_text = "🌐 " + domain_text
            domain_item = QTableWidgetItem(domain_text)
            if entry.get("wildcard"):
                domain_item.setForeground(QColor("#f59e0b"))
            self.queue_table.setItem(i, 3, domain_item)

        # Update group title
        self.queue_tabs.setTabText(0, f"Queue ({len(self.queue)})")

        # Toggle empty state
        if self.queue:
            self._hide_empty_state()
        else:
            self._show_empty_state()

        # Refresh conflict detection
        self._update_conflicts()

    def _update_conflicts(self):
        """Detect conflicts between queue entries and existing hosts entries."""
        existing = parse_hosts_entries(read_hosts())

        self.conflicts = []
        for row, entry in enumerate(self.queue):
            if entry.get("comment"):
                continue
            for conflict in check_conflicts(entry, existing):
                conflict["row"] = row
                self.conflicts.append(conflict)

        # Conflicts table
        self.conflicts_table.setRowCount(len(self.conflicts))
        for r, conflict in enumerate(self.conflicts):
            severity = "⚠ Error" if conflict["severity"] == "error" else "ℹ Info"
            values = [
                severity,
                conflict["new_domain"],
                f"{conflict['existing_ip']} {conflict['existing_domain']}",
                f"{conflict['new_ip']} {conflict['new_domain']}",
            ]
            for c, text in enumerate(values):
                item = QTableWidgetItem(text)
                if conflict["severity"] == "error":
                    item.setForeground(QColor("#fbbf24"))
                self.conflicts_table.setItem(r, c, item)

        # Amber indicator on conflicting queue rows
        for conflict in self.conflicts:
            if conflict["severity"] != "error":
                continue
            row = conflict["row"]
            for c in range(self.queue_table.columnCount()):
                item = self.queue_table.item(row, c)
                if item is not None:
                    item.setBackground(QColor(251, 191, 36, 60))
                    item.setForeground(QColor("#fbbf24"))

        # Override state
        unresolved = [
            c for c in self.conflicts
            if c["severity"] == "error" and not self.queue[c["row"]].get("override")
        ]
        error_count = sum(1 for c in self.conflicts if c["severity"] == "error")

        self.queue_tabs.setTabText(1, f"Conflicts ({error_count})")
        self.override_btn.setEnabled(len(unresolved) > 0)
        if unresolved:
            self.override_btn.setText(f"⚠ Override {len(unresolved)} Conflict(s)")
        else:
            self.override_btn.setText("⚠ Override Conflicts")

    def _on_override_conflicts(self):
        """Override detected conflicts for the affected queue entries."""
        unresolved = [
            c for c in self.conflicts
            if c["severity"] == "error" and not self.queue[c["row"]].get("override")
        ]
        if not unresolved:
            return

        reply = QMessageBox.question(
            self, "Override Conflicts",
            f"Override {len(unresolved)} conflict(s)?\n\n"
            "Conflicting existing entries will be replaced by the new values.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        rows = {c["row"] for c in unresolved}
        for row in rows:
            self.queue[row]["override"] = True

        self._refresh_table()
        self.main_window.show_toast(f"Overrode conflicts on {len(rows)} entries")

    def _on_selection_changed(self):
        """Handle selection changes - show/hide batch toolbar."""
        selected_rows = set(item.row() for item in self.queue_table.selectedItems())
        count = len(selected_rows)
        if count > 0:
            self.selection_badge.setText(f"{count} selected")
            self.batch_toolbar.setVisible(True)
        else:
            self.batch_toolbar.setVisible(False)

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

    def _on_batch_toggle_command(self):
        """Toggle command flag on selected entries."""
        selected_rows = sorted(set(item.row() for item in self.queue_table.selectedItems()))
        if not selected_rows:
            return
        for row in selected_rows:
            entry = self.queue[row]
            entry["command"] = not entry.get("command", False)
            if entry["command"] and not entry.get("tag"):
                entry["tag"] = "Batch"
            elif not entry["command"]:
                entry["tag"] = None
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
            "wildcard": False,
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
        self.batch_toolbar.setVisible(False)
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
        self.main_window.switch_to_preview(self.queue)

    def _on_apply(self):
        """Apply whitelist entries."""
        if not self.queue:
            QMessageBox.warning(self, "Warning", "Queue is empty!")
            return
        self.main_window.switch_to_preview(self.queue)
        self.main_window.tabs.setCurrentIndex(1)  # Preview tab
