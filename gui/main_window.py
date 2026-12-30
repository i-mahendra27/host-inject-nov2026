"""Main window for Host Inject GUI."""
import sys
import json

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QTabWidget, QWidget,
    QVBoxLayout, QHBoxLayout, QToolBar, QStatusBar,
    QMessageBox, QFileDialog, QTextEdit, QLabel, QDialog
)
from PyQt6.QtCore import Qt, QSettings, QTimer
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QColor

# Import panels
from gui.inject_panel import InjectPanel
from gui.preview_panel import PreviewPanel
from gui.history_panel import HistoryPanel
from gui.backup_panel import BackupPanel
from gui.import_panel import ImportExportPanel
from gui.styles import apply_theme, load_theme, save_theme
from gui.toast import ToastManager


class MainWindow(QMainWindow):
    """Main application window with tabbed interface."""

    def __init__(self):
        super().__init__()
        self.settings = QSettings("HostInject", "HostInject")

        # Restore window geometry
        self.restoreGeometry(self.settings.value("geometry", b""))

        self.setWindowTitle("Host Inject v1.0")
        self.setMinimumSize(900, 600)

        self._setup_ui()
        self._setup_toolbar()
        # Restore window state after the toolbar exists, so its state is applied
        self.restoreState(self.settings.value("windowState", b""))
        self._setup_statusbar()
        self._setup_shortcuts()
        self._connect_signals()

        # Toast manager for modern notifications
        self.toast_manager = ToastManager(self)

    def closeEvent(self, event):
        """Save window state on close."""
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())
        event.accept()

    def _setup_ui(self):
        """Setup central widget with tab navigation."""
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        # Tab widget
        self.tabs = QTabWidget()
        self.tabs.addTab(InjectPanel(self), "Inject")
        self.tabs.addTab(PreviewPanel(self), "Preview")
        self.tabs.addTab(HistoryPanel(self), "History")
        self.tabs.addTab(BackupPanel(self), "Backup")
        self.tabs.addTab(ImportExportPanel(self), "Import/Export")
        layout.addWidget(self.tabs)

        # Apply stylesheet (theme from settings.json)
        apply_theme(self, load_theme())

    def _setup_toolbar(self):
        """Setup top toolbar with action buttons."""
        toolbar = QToolBar("Main Toolbar")
        # Required by QMainWindow.saveState()/restoreState() - toolbars without
        # an objectName trigger "QMainWindow::saveState(): 'objectName' not set"
        toolbar.setObjectName("MainToolbar")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        # Read hosts file - with icon
        self.action_read = QAction("📖 Read", self)
        self.action_read.setToolTip("Read hosts file (no UAC) [Ctrl+R]")
        self.action_read.triggered.connect(self.on_read_hosts)
        toolbar.addAction(self.action_read)

        # Undo button - with icon
        self.action_undo = QAction("↩ Undo", self)
        self.action_undo.setToolTip("Undo last inject [Ctrl+Z]")
        self.action_undo.triggered.connect(self.on_undo)
        self._refresh_backup_state()
        toolbar.addAction(self.action_undo)

        toolbar.addSeparator()

        # Settings - with icon
        self.action_settings = QAction("⚙ Settings", self)
        self.action_settings.setToolTip("Application settings")
        self.action_settings.triggered.connect(self.on_settings)
        toolbar.addAction(self.action_settings)

        toolbar.addSeparator()

        # Import - with icon
        self.action_import = QAction("📥 Import", self)
        self.action_import.setToolTip("Open Import panel [Ctrl+I]")
        self.action_import.triggered.connect(lambda: self.tabs.setCurrentIndex(4))
        toolbar.addAction(self.action_import)

        toolbar.addSeparator()

        # Exit - with icon
        self.action_exit = QAction("🚪 Exit", self)
        self.action_exit.setToolTip("Exit application [Ctrl+Q]")
        self.action_exit.triggered.connect(self.on_exit)
        toolbar.addAction(self.action_exit)

    def _setup_shortcuts(self):
        """Setup keyboard shortcuts."""
        # Ctrl+R - Read hosts
        self.shortcut_read = QKeySequence("Ctrl+R")
        self.action_read.setShortcut(self.shortcut_read)

        # Ctrl+Z - Undo
        self.shortcut_undo = QKeySequence("Ctrl+Z")
        self.action_undo.setShortcut(self.shortcut_undo)

        # Ctrl+I - Import tab
        self.shortcut_import = QKeySequence("Ctrl+I")
        self.action_import.setShortcut(self.shortcut_import)

        # Ctrl+Q - Quit
        self.shortcut_quit = QKeySequence("Ctrl+Q")
        self.action_exit.setShortcut(self.shortcut_quit)

        # Ctrl+Enter - Apply (in preview tab)
        self.shortcut_apply = QKeySequence("Ctrl+Return")

    def _refresh_backup_state(self):
        """Update undo button and backup table after the backups changed."""
        from core.backup_manager import has_available_backups, rotate_backups
        rotate_backups(self.settings.value("max_backups", 50, type=int))
        self.action_undo.setEnabled(has_available_backups())
        self.tabs.widget(3).refresh_table()  # Backup tab

    def _setup_statusbar(self):
        """Setup bottom status bar with green dot indicator."""
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)

        # Container widget to avoid separator
        container = QWidget()
        container.setStyleSheet("background: transparent; border: none;")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(0)

        # Status indicator - green dot with Ready text
        self.status_label = QLabel("● Ready")
        self.status_label.setStyleSheet("""
            QLabel {
                color: #10b981;
                font-size: 12px;
                background: transparent;
                border: none;
            }
        """)
        layout.addWidget(self.status_label)
        layout.addStretch()

        self.statusbar.addPermanentWidget(container)
        self.set_ready_status(True)

    def _connect_signals(self):
        """Refresh a panel when its tab is opened."""
        self.tabs.currentChanged.connect(self._on_tab_opened)

    def _on_tab_opened(self, index: int):
        panel = self.tabs.widget(index)
        if index == 1:  # Preview
            panel.set_queue_data(self.tabs.widget(0).queue)
        elif index in (2, 3):  # History, Backup
            panel.refresh_table()

    # --- Public Methods ---

    def switch_to_preview(self):
        """Switch to preview tab (it loads the queue when opened)."""
        self.tabs.setCurrentIndex(1)

    def switch_to_inject(self):
        """Switch back to inject tab."""
        self.tabs.setCurrentIndex(0)

    def clear_queue(self):
        """Clear the current queue and refresh inject panel."""
        inject_panel = self.tabs.widget(0)
        inject_panel.queue = []
        inject_panel._refresh_table()

    def show_toast(self, message: str, is_error: bool = False):
        """Show toast notification."""
        toast_type = "error" if is_error else "success"
        duration = self.settings.value("toast_duration", 3, type=int) * 1000
        self.toast_manager.show(
            message, toast_type=toast_type, duration=max(duration, 5000) if is_error else duration
        )

    def show_warning(self, message: str):
        """Show warning toast notification."""
        self.toast_manager.show(message, toast_type="warning", duration=5000)

    def set_ready_status(self, ready: bool):
        """Update status indicator - green dot with Ready/Busy text."""
        if ready:
            self.status_label.setText("● Ready")
            self.status_label.setStyleSheet("""
                QLabel {
                    color: #10b981;
                    font-size: 12px;
                }
            """)
        else:
            self.status_label.setText("● Busy")
            self.status_label.setStyleSheet("""
                QLabel {
                    color: #f59e0b;
                    font-size: 12px;
                }
            """)

    def show_loading(self, message: str = "Processing..."):
        """Show loading toast."""
        self.toast_manager.show(message, toast_type="info", duration=30000)

    # --- Toolbar Actions ---

    def on_read_hosts(self):
        """Read and display hosts file content."""
        from core.hosts_reader import get_current_hosts
        content, comments = get_current_hosts()

        if content.startswith("Error reading hosts file:"):
            self.show_toast("File not found", is_error=True)
            return

        dialog = QDialog(self)
        dialog.setMinimumSize(600, 400)
        dialog.setWindowTitle(f"Hosts File Content ({len(comments)} comments)")
        text = QTextEdit()
        text.setReadOnly(True)
        text.setPlainText(content)
        QVBoxLayout(dialog).addWidget(text)
        dialog.exec()

    def on_undo(self):
        """Undo last inject operation."""
        from core.backup_manager import list_undo_backups, mark_backup_used
        from core.audit_logger import append_entry
        backups = list_undo_backups()
        if not backups:
            self.show_toast("No backup available to undo", is_error=True)
            return

        reply = QMessageBox.question(
            self,
            "Confirm Undo",
            "Restore hosts file to last backup?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # Show loading
        self.show_loading("Processing undo...")

        # Spawn elevated restore
        from core.hosts_writer import restore_hosts_elevated

        success, error_code = restore_hosts_elevated(backups[0]["path"], undo=True)

        if success:
            # Mark backup as used
            mark_backup_used(backups[0]["path"])
            # Log undo action
            append_entry(action="undo", tag=None, entries=[], status="success", backup_path=backups[0]["path"])
            self.show_toast("Undo successful - hosts restored")
            self._refresh_backup_state()
        elif error_code == 1:  # UAC cancelled
            self.show_warning("Elevation cancelled. Run as administrator.")
        elif error_code == 2:  # Write failed
            self.show_toast("Write failed. Run as Administrator.", is_error=True)
        elif error_code == 3:  # File locked
            self.show_warning("File is in use, try again")
        elif error_code == 5:  # EXIT_TIMEOUT
            self.show_warning("No response from the administrator process. Check the hosts file before retrying.")
        elif error_code == 6:  # EXIT_READ_FAILED
            self.show_toast("Cannot read the backup file. Nothing was changed.", is_error=True)
        else:
            self.show_toast("Undo failed - check UAC", is_error=True)

    def on_settings(self):
        """Open settings dialog."""
        from gui.settings_dialog import SettingsDialog
        dialog = SettingsDialog(self)
        dialog.theme_changed.connect(self.on_theme_changed)
        dialog.exec()

    def on_theme_changed(self, theme_name: str):
        """Switch theme instantly and persist the choice."""
        apply_theme(self, theme_name)
        save_theme(theme_name)
        self.show_toast(f"Theme changed: {theme_name}")

    def on_exit(self):
        """Exit application with confirmation if queue not empty."""
        if self.tabs.widget(0).queue:
            reply = QMessageBox.question(
                self,
                "Confirm Exit",
                "There are pending items in queue. Exit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.close()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Host Inject")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
