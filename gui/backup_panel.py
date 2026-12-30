"""Backup panel - backup manager with batch operations."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QTableWidget, QTableWidgetItem, QPushButton,
    QHeaderView, QMessageBox, QDialog, QTextEdit, QLabel, QSizePolicy
)
from PyQt6.QtCore import Qt

from core.backup_manager import (
    list_backups, create_backup, delete_backup,
    read_backup, restore_backup
)
from core.audit_logger import append_entry
from gui.icons import set_icon
from gui.tables import mono_item, style_table
from utils.paths import BACKUP_DIR


class BackupPanel(QWidget):
    """Panel for managing backup files."""

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self._setup_ui()
        self.refresh_table()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Header
        header_layout = QHBoxLayout()
        self.folder_label = QLabel(f"Folder: {BACKUP_DIR}")
        self.folder_label.setObjectName("muted")
        self.folder_label.setToolTip(str(BACKUP_DIR))
        # A long path may be cut off, the button may not
        self.folder_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header_layout.addWidget(self.folder_label, 1)
        self.manual_backup_btn = QPushButton("Back up now")
        set_icon(self.manual_backup_btn, "archive")
        self.manual_backup_btn.clicked.connect(self._on_manual_backup)
        header_layout.addWidget(self.manual_backup_btn)
        layout.addLayout(header_layout)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Filename", "Date", "Size", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        style_table(self.table, row_height=52)  # room for the row buttons
        layout.addWidget(self.table)

        # Action buttons
        btn_layout = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh")
        set_icon(self.refresh_btn, "refresh")
        self.refresh_btn.setProperty("secondary", True)
        self.refresh_btn.clicked.connect(self.refresh_table)
        btn_layout.addWidget(self.refresh_btn)

        self.select_all_btn = QPushButton("Select all")
        set_icon(self.select_all_btn, "check")
        self.select_all_btn.setProperty("secondary", True)
        self.select_all_btn.clicked.connect(self._on_select_all)
        btn_layout.addWidget(self.select_all_btn)

        self.delete_selected_btn = QPushButton("Delete selected")
        set_icon(self.delete_selected_btn, "trash")
        self.delete_selected_btn.setProperty("secondary", True)
        self.delete_selected_btn.clicked.connect(self._on_delete_selected)
        btn_layout.addWidget(self.delete_selected_btn)

        btn_layout.addStretch()

        layout.addLayout(btn_layout)

    def refresh_table(self):
        """Refresh backup list."""
        backups = list_backups()
        self.table.setRowCount(len(backups))

        for i, backup in enumerate(backups):
            self.table.setItem(i, 0, mono_item(backup["filename"]))
            self.table.setItem(i, 1, QTableWidgetItem(backup["timestamp"]))
            size_kb = backup["size"] / 1024
            self.table.setItem(i, 2, QTableWidgetItem(f"{size_kb:.1f} KB"))

            # Action buttons
            btn_widget = QWidget(self.table)
            btn_layout = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(0, 0, 0, 0)
            btn_layout.setSpacing(6)

            restore_btn = QPushButton("Restore")
            restore_btn.setProperty("secondary", True)
            restore_btn.setProperty("compact", True)
            restore_btn.clicked.connect(lambda _, p=backup["path"]: self._on_restore(p))
            view_btn = QPushButton("View")
            view_btn.setProperty("secondary", True)
            view_btn.setProperty("compact", True)
            view_btn.clicked.connect(lambda _, p=backup["path"]: self._on_view(p))
            delete_btn = QPushButton()
            delete_btn.setProperty("secondary", True)
            delete_btn.setProperty("compact", True)
            delete_btn.setToolTip("Delete this backup")
            delete_btn.setAccessibleName("Delete this backup")
            delete_btn.clicked.connect(lambda _, p=backup["path"]: self._on_delete(p))

            btn_layout.addWidget(restore_btn)
            btn_layout.addWidget(view_btn)
            btn_layout.addWidget(delete_btn)
            for button, icon in ((restore_btn, "restore"), (view_btn, "eye"), (delete_btn, "trash")):
                set_icon(button, icon)
                button.ensurePolished()
            btn_layout.addStretch()

            self.table.setCellWidget(i, 3, btn_widget)
            # The cell padding in the stylesheet also takes 8 px on each side
            self.table.setColumnWidth(3, btn_widget.sizeHint().width() + 24)

    def _on_select_all(self):
        """Select all rows."""
        self.table.selectAll()

    def _on_delete_selected(self):
        """Delete selected backup files."""
        selected_rows = list(set(item.row() for item in self.table.selectedItems()))
        if not selected_rows:
            self.main_window.show_warning("Select backups to delete")
            return

        reply = QMessageBox.question(
            self, "Confirm",
            f"Delete {len(selected_rows)} selected backups?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        backups = list_backups()
        deleted = 0
        for row in sorted(selected_rows, reverse=True):
            if 0 <= row < len(backups):
                if delete_backup(backups[row]["path"]):
                    deleted += 1

        self.refresh_table()
        self.main_window.show_toast(f"{deleted} backup(s) deleted")

    def _on_manual_backup(self):
        """Create manual backup."""
        self.main_window.show_loading("Creating backup...")
        backup_path = create_backup()
        if backup_path:
            append_entry(action="backup", tag=None, entries=[], status="success", backup_path=str(backup_path))
            self.main_window._refresh_backup_state()
            self.main_window.show_toast(f"Backup created: {backup_path.name}")
        else:
            self.main_window.show_toast("Backup failed!", is_error=True)

    def _on_restore(self, backup_path: str):
        """Restore from backup."""
        reply = QMessageBox.question(
            self, "Confirm", "Restore from this backup?\nHosts file will be replaced.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.main_window.show_loading("Processing restore...")

        from core.hosts_writer import restore_hosts_elevated

        # Write with elevation
        success, error_code = restore_hosts_elevated(backup_path)

        if success:
            append_entry(action="restore", tag=None, entries=[], status="success", backup_path=backup_path)
            self.main_window._refresh_backup_state()
            self.main_window.show_toast("Hosts file restored!")
        elif error_code == 1:
            self.main_window.show_warning("Elevation cancelled. Run as administrator.")
        elif error_code == 2:
            self.main_window.show_toast("Write failed. Run as Administrator.", is_error=True)
        elif error_code == 3:
            self.main_window.show_warning("File is in use, try again")
        elif error_code == 5:  # EXIT_TIMEOUT
            self.main_window.show_warning("No response from the administrator process. Check the hosts file before retrying.")
        elif error_code == 6:  # EXIT_READ_FAILED
            self.main_window.show_toast("Cannot read the backup file. Nothing was changed.", is_error=True)
        else:
            self.main_window.show_toast("Restore failed - check UAC", is_error=True)

    def _on_view(self, backup_path: str):
        """View backup content."""
        content = read_backup(backup_path)
        dialog = QDialog(self)
        dialog.setWindowTitle("Backup Content")
        dialog.setMinimumSize(600, 400)
        layout = QVBoxLayout(dialog)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setPlainText(content)
        layout.addWidget(text)
        dialog.exec()

    def _on_delete(self, backup_path: str):
        """Delete backup file."""
        reply = QMessageBox.question(
            self, "Confirm", "Delete this backup file?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        if delete_backup(backup_path):
            self.refresh_table()
            self.main_window.show_toast("Backup deleted")
        else:
            self.main_window.show_toast("Failed to delete backup", is_error=True)
