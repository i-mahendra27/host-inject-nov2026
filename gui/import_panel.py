"""Import/Export panel with preview."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QLabel, QLineEdit, QFileDialog, QMessageBox, QInputDialog,
    QTableWidget, QHeaderView, QTableWidgetItem
)
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QColor

from core.validator import is_valid_entry, validate_ip, validate_domain
from core.audit_logger import load_log
from core.url_importer import (
    UrlImportError, fetch_hosts_from_url, is_http_url, validate_url
)
from core.profile_manager import (
    delete_profile, export_profile, list_profiles, load_profile, save_profile
)
from utils.file_handler import (
    FileHandlerError, read_file_local_or_unc, validate_path
)
import csv
import io

# Max rows rendered in the URL preview table (large hosts files have 100k+ lines)
URL_PREVIEW_MAX_ROWS = 1000


class UrlFetchWorker(QThread):
    """Fetches a hosts file in the background so the UI stays responsive."""

    fetched = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = url

    def run(self):
        try:
            entries = fetch_hosts_from_url(self.url)
        except UrlImportError as e:
            self.failed.emit(str(e))
        except Exception as e:
            self.failed.emit(f"Fetch failed: {e}")
        else:
            self.fetched.emit(entries)


class ImportExportPanel(QWidget):
    """Panel for importing CSV and exporting audit log."""

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.url_entries: list[dict] = []
        self._url_worker = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Import from URL group
        url_group = QGroupBox("🌐 Import from URL")
        url_layout = QVBoxLayout()

        url_input_layout = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(
            "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"
        )
        self.fetch_url_btn = QPushButton("🌐 Fetch & Preview")
        self.fetch_url_btn.clicked.connect(self._on_fetch_url)
        url_input_layout.addWidget(self.url_input, 1)
        url_input_layout.addWidget(self.fetch_url_btn)
        url_layout.addLayout(url_input_layout)

        url_btn_layout = QHBoxLayout()
        self.import_url_btn = QPushButton("✅ Import to Queue")
        self.import_url_btn.setEnabled(False)
        self.import_url_btn.clicked.connect(self._on_import_url)
        url_btn_layout.addWidget(self.import_url_btn)
        url_btn_layout.addStretch()
        url_layout.addLayout(url_btn_layout)

        # URL preview table
        self.url_preview_table = QTableWidget()
        self.url_preview_table.setColumnCount(4)
        self.url_preview_table.setHorizontalHeaderLabels(["#", "IP", "Domain", "Tag"])
        self.url_preview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.url_preview_table.setMaximumHeight(150)
        self.url_preview_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.url_preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.url_preview_table.setVisible(False)
        url_layout.addWidget(self.url_preview_table)

        self.url_status = QLabel("")
        url_layout.addWidget(self.url_status)

        url_group.setLayout(url_layout)
        layout.addWidget(url_group)

        # Import group
        import_group = QGroupBox("📥 Import CSV")
        import_layout = QVBoxLayout()

        # Format info
        info_layout = QHBoxLayout()
        info_layout.addWidget(QLabel("Format: ip,domain[,tag] (header optional)"))
        info_layout.addStretch()
        import_layout.addLayout(info_layout)

        import_layout.addWidget(QLabel("Example: 127.0.0.1,example.local,Group name"))

        btn_layout = QHBoxLayout()
        self.select_csv_btn = QPushButton("📂 Select CSV File")
        self.select_csv_btn.clicked.connect(self._on_select_csv)
        self.import_btn = QPushButton("✅ Import to Queue")
        self.import_btn.setEnabled(False)
        self.import_btn.clicked.connect(self._on_import)
        btn_layout.addWidget(self.select_csv_btn)
        btn_layout.addWidget(self.import_btn)
        import_layout.addLayout(btn_layout)

        # Manual path entry (local file, mapped drive or UNC network share)
        path_layout = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText(
            r"Or paste path (local, mapped drive, or UNC \\server\share\file.csv)"
        )
        self.path_input.returnPressed.connect(self._on_load_path)
        self.load_path_btn = QPushButton("🔗 Load Path")
        self.load_path_btn.clicked.connect(self._on_load_path)
        path_layout.addWidget(self.path_input, 1)
        path_layout.addWidget(self.load_path_btn)
        import_layout.addLayout(path_layout)

        # Preview table
        self.preview_table = QTableWidget()
        self.preview_table.setColumnCount(4)
        self.preview_table.setHorizontalHeaderLabels(["#", "IP", "Domain", "Tag"])
        self.preview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.preview_table.setMaximumHeight(150)
        self.preview_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview_table.setVisible(False)
        import_layout.addWidget(self.preview_table)

        self.import_status = QLabel("")
        import_layout.addWidget(self.import_status)

        import_group.setLayout(import_layout)
        layout.addWidget(import_group)

        # Export group
        export_group = QGroupBox("📤 Export Audit Log")
        export_layout = QVBoxLayout()

        export_btn_layout = QHBoxLayout()
        self.export_csv_btn = QPushButton("📊 Export CSV")
        self.export_csv_btn.setProperty("secondary", True)
        self.export_csv_btn.clicked.connect(self._on_export_csv)
        self.export_json_btn = QPushButton("📋 Export JSON")
        self.export_json_btn.setProperty("secondary", True)
        self.export_json_btn.clicked.connect(self._on_export_json)
        export_btn_layout.addWidget(self.export_csv_btn)
        export_btn_layout.addWidget(self.export_json_btn)
        export_layout.addLayout(export_btn_layout)

        export_group.setLayout(export_layout)
        layout.addWidget(export_group)

        # Profiles group
        profiles_group = QGroupBox("💾 Profiles")
        profiles_layout = QVBoxLayout()

        self.profile_table = QTableWidget()
        self.profile_table.setColumnCount(3)
        self.profile_table.setHorizontalHeaderLabels(["Name", "Entries", "Modified"])
        self.profile_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.profile_table.setMaximumHeight(120)
        self.profile_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.profile_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.profile_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        profiles_layout.addWidget(self.profile_table)

        profile_btn_layout = QHBoxLayout()
        self.save_profile_btn = QPushButton("💾 Save Current Queue as Profile")
        self.save_profile_btn.clicked.connect(self._on_save_profile)
        self.load_profile_btn = QPushButton("📂 Load Profile")
        self.load_profile_btn.clicked.connect(self._on_load_profile)
        self.export_profile_btn = QPushButton("📤 Export")
        self.export_profile_btn.setProperty("secondary", True)
        self.export_profile_btn.clicked.connect(self._on_export_profile)
        self.delete_profile_btn = QPushButton("🗑 Delete")
        self.delete_profile_btn.setProperty("secondary", True)
        self.delete_profile_btn.clicked.connect(self._on_delete_profile)
        profile_btn_layout.addWidget(self.save_profile_btn)
        profile_btn_layout.addWidget(self.load_profile_btn)
        profile_btn_layout.addWidget(self.export_profile_btn)
        profile_btn_layout.addWidget(self.delete_profile_btn)
        profiles_layout.addLayout(profile_btn_layout)

        profiles_group.setLayout(profiles_layout)
        layout.addWidget(profiles_group)

        layout.addStretch()

        self._refresh_profiles()

    # --- Profiles ---

    def _refresh_profiles(self):
        """Fill the profiles table with saved profiles."""
        profiles = list_profiles()
        self.profile_table.setRowCount(len(profiles))

        for i, profile in enumerate(profiles):
            self.profile_table.setItem(i, 0, QTableWidgetItem(profile["name"]))
            self.profile_table.setItem(i, 1, QTableWidgetItem(str(profile["entry_count"])))
            self.profile_table.setItem(i, 2, QTableWidgetItem(profile["modified"]))

    def _selected_profile_name(self):
        """Name of the profile selected in the table, or None."""
        row = self.profile_table.currentRow()
        if row < 0:
            return None
        item = self.profile_table.item(row, 0)
        return item.text() if item else None

    def _on_save_profile(self):
        """Save the current queue as a named profile."""
        name, ok = QInputDialog.getText(self, "Save Profile", "Profile name:")
        if not ok or not name.strip():
            return

        inject_panel = self.main_window.tabs.widget(0)
        queue = list(inject_panel.queue)
        if not queue:
            self.main_window.show_warning("Queue is empty - nothing to save")
            return

        try:
            save_profile(name.strip(), queue)
        except (OSError, ValueError) as e:
            self.main_window.show_toast(f"Save failed: {e}", is_error=True)
            return

        self._refresh_profiles()
        self.main_window.show_toast(f"Profile '{name.strip()}' saved ({len(queue)} entries)")

    def _on_load_profile(self):
        """Load a profile into the queue."""
        name = self._selected_profile_name()
        if not name:
            self.main_window.show_warning("Select a profile first")
            return

        try:
            entries = load_profile(name)
        except (FileNotFoundError, ValueError, OSError) as e:
            self.main_window.show_toast(f"Load failed: {e}", is_error=True)
            return

        if not entries:
            self.main_window.show_warning(f"Profile '{name}' is empty - queue unchanged")
            return

        valid = [e for e in entries if is_valid_entry(e)]
        skipped = len(entries) - len(valid)
        if not valid:
            self.main_window.show_warning(f"Profile '{name}' has no valid entries - queue unchanged")
            return

        inject_panel = self.main_window.tabs.widget(0)
        inject_panel.queue = valid
        inject_panel._refresh_table()
        self.main_window.tabs.setCurrentIndex(0)
        if skipped:
            self.main_window.show_warning(
                f"Profile '{name}' loaded ({len(valid)} entries, {skipped} invalid skipped)"
            )
        else:
            self.main_window.show_toast(f"Profile '{name}' loaded ({len(valid)} entries)")

    def _on_export_profile(self):
        """Export a profile to CSV."""
        name = self._selected_profile_name()
        if not name:
            self.main_window.show_warning("Select a profile first")
            return

        path, _ = QFileDialog.getSaveFileName(
            self, "Export Profile", f"{name}.csv", "CSV Files (*.csv)"
        )
        if not path:
            return

        if export_profile(name, path):
            self.main_window.show_toast(f"Profile '{name}' exported to {path}")
        else:
            self.main_window.show_toast("Export failed", is_error=True)

    def _on_delete_profile(self):
        """Delete a profile after confirmation."""
        name = self._selected_profile_name()
        if not name:
            self.main_window.show_warning("Select a profile first")
            return

        reply = QMessageBox.question(
            self, "Confirm", f"Delete profile '{name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        if delete_profile(name):
            self._refresh_profiles()
            self.main_window.show_toast(f"Profile '{name}' deleted")
        else:
            self.main_window.show_toast("Delete failed", is_error=True)

    # --- Import from URL ---

    def _on_fetch_url(self):
        """Validate URL then fetch it in a background thread."""
        url = self.url_input.text().strip()

        if not url:
            self.main_window.show_toast("URL is empty", is_error=True)
            return

        if is_http_url(url):
            self.main_window.show_warning("HTTP is rejected - use HTTPS")
            return

        ok, message = validate_url(url)
        if not ok:
            self.main_window.show_toast(message, is_error=True)
            return

        self.fetch_url_btn.setEnabled(False)
        self.url_status.setText("⏳ Fetching...")

        self._url_worker = UrlFetchWorker(url, self)
        self._url_worker.fetched.connect(self._on_url_fetched)
        self._url_worker.failed.connect(self._on_url_failed)
        self._url_worker.finished.connect(self._on_url_worker_done)
        self._url_worker.start()

    def _on_url_worker_done(self):
        """Re-enable controls after the worker thread ends."""
        self.fetch_url_btn.setEnabled(True)
        self._url_worker = None

    def _on_url_fetched(self, entries: list):
        """Show fetched entries count and preview table."""
        self.url_entries = entries
        self._update_url_preview_table()

        if not entries:
            self.url_status.setText("❌ No valid entries found")
            self.import_url_btn.setEnabled(False)
            self.main_window.show_toast("No valid entries found in URL", is_error=True)
            return

        self.url_status.setText(f"✅ {len(entries)} entries fetched")
        self.import_url_btn.setEnabled(True)

    def _on_url_failed(self, message: str):
        """Handle fetch failure."""
        self.url_entries = []
        self.url_preview_table.setVisible(False)
        self.url_status.setText(f"❌ {message}")
        self.import_url_btn.setEnabled(False)
        self.main_window.show_toast(f"Fetch failed: {message}", is_error=True)

    def _update_url_preview_table(self):
        """Fill the preview table with fetched entries."""
        if not self.url_entries:
            self.url_preview_table.setVisible(False)
            return

        rows = self.url_entries[:URL_PREVIEW_MAX_ROWS]
        self.url_preview_table.setVisible(True)
        self.url_preview_table.setRowCount(len(rows))

        for i, entry in enumerate(rows):
            self.url_preview_table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.url_preview_table.setItem(i, 1, QTableWidgetItem(entry["ip"]))
            self.url_preview_table.setItem(i, 2, QTableWidgetItem(entry["domain"]))
            self.url_preview_table.setItem(i, 3, QTableWidgetItem(entry.get("tag") or "-"))

    def _on_import_url(self):
        """Import fetched entries to queue."""
        if not self.url_entries:
            self.main_window.show_warning("No entries to import")
            return

        inject_panel = self.main_window.tabs.widget(0)
        for entry in self.url_entries:
            inject_panel.queue.append(entry)

        inject_panel._refresh_table()
        self.main_window.tabs.setCurrentIndex(0)  # Switch to inject tab
        self.main_window.show_toast(f"{len(self.url_entries)} entries imported to queue")

    def _on_select_csv(self):
        """Select CSV file to import."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Select CSV File", "", "CSV Files (*.csv)"
        )
        if path:
            self.path_input.setText(path)
            self._load_csv_path(path)

    def _on_load_path(self):
        """Load a CSV from the typed path (local, mapped drive or UNC share)."""
        raw = self.path_input.text().strip()
        if not raw:
            self.main_window.show_warning("Enter a file path first")
            return

        try:
            path = validate_path(raw)
        except FileHandlerError as e:
            self.import_status.setText(f"❌ {e}")
            self.main_window.show_warning(str(e))
            return

        self._load_csv_path(path)

    def _load_csv_path(self, path: str):
        """Validate the path, enable import and preview its contents."""
        try:
            path = validate_path(path)
        except FileHandlerError as e:
            self.import_status.setText(f"❌ {e}")
            self.main_window.show_warning(str(e))
            return

        self.csv_path = path
        self.import_btn.setEnabled(True)
        self._preview_csv(path)

    def _preview_csv(self, path: str):
        """Preview and parse CSV (local, mapped drive or UNC share)."""
        self.parsed_entries = []
        self.parse_errors = []

        try:
            content = read_file_local_or_unc(path)
            reader = csv.reader(io.StringIO(content))
            for row_num, row in enumerate(reader):
                if not row or (len(row) == 1 and not row[0].strip()):
                    continue

                # Skip header
                if row_num == 0 and row[0].lower() in ('ip', 'ipaddress', 'address'):
                    continue

                if len(row) < 2:
                    self.parse_errors.append(f"Row {row_num + 1}: missing columns")
                    continue

                ip = row[0].strip()
                domain = row[1].strip()
                tag = " ".join(row[2].split()) if len(row) > 2 else None

                if not validate_ip(ip):
                    self.parse_errors.append(f"Row {row_num + 1}: invalid IP '{ip}'")
                    continue
                if not validate_domain(domain):
                    self.parse_errors.append(f"Row {row_num + 1}: invalid domain '{domain}'")
                    continue

                self.parsed_entries.append({
                    "ip": ip,
                    "domain": domain,
                    "command": bool(tag),
                    "tag": tag,
                })

            # Update preview table
            self._update_preview_table()

            # Update status
            status = f"✅ {len(self.parsed_entries)} valid entries"
            if self.parse_errors:
                status += f" | ⚠️ {len(self.parse_errors)} error(s) (will be skipped)"
            self.import_status.setText(status)

        except FileHandlerError as e:
            self.import_btn.setEnabled(False)
            self.import_status.setText(f"❌ {e}")
            self.main_window.show_warning(str(e))
        except Exception as e:
            self.import_status.setText(f"❌ Error reading file: {e}")

    def _update_preview_table(self):
        """Update preview table with parsed entries."""
        if not self.parsed_entries:
            self.preview_table.setVisible(False)
            return

        self.preview_table.setVisible(True)
        self.preview_table.setRowCount(len(self.parsed_entries))

        for i, entry in enumerate(self.parsed_entries):
            self.preview_table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.preview_table.setItem(i, 1, QTableWidgetItem(entry["ip"]))
            self.preview_table.setItem(i, 2, QTableWidgetItem(entry["domain"]))

            tag = entry.get("tag") or "-"
            tag_item = QTableWidgetItem(tag)
            if entry.get("command"):
                tag_item.setForeground(QColor("#6366f1"))
            self.preview_table.setItem(i, 3, tag_item)

    def _on_import(self):
        """Import parsed entries to queue."""
        if not getattr(self, 'parsed_entries', None) or not self.parsed_entries:
            self.main_window.show_warning("No valid entries to import")
            return

        # Access inject panel
        inject_panel = self.main_window.tabs.widget(0)
        count = 0
        for entry in self.parsed_entries:
            inject_panel.queue.append(entry)
            count += 1

        inject_panel._refresh_table()
        self.main_window.tabs.setCurrentIndex(0)  # Switch to inject tab

        self.main_window.show_toast(f"{count} entries imported to queue")

    def _on_export_csv(self):
        """Export audit log to CSV."""
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Audit Log", "audit_log.csv", "CSV Files (*.csv)"
        )
        if not path:
            return

        entries = load_log()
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
