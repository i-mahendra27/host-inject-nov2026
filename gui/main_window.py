"""Main window for Host Inject GUI."""
import sys
import json

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QTabWidget, QWidget,
    QVBoxLayout, QHBoxLayout, QFrame, QPushButton, QToolButton, QButtonGroup,
    QMessageBox, QTextEdit, QLabel, QDialog
)
from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QAction, QKeySequence, QPixmap

# Import panels
from gui.inject_panel import InjectPanel
from gui.preview_panel import PreviewPanel
from gui.history_panel import HistoryPanel
from gui.backup_panel import BackupPanel
from gui.import_panel import ImportExportPanel
from gui.icons import refresh_icons, set_icon
from gui.styles import (
    SYSTEM_THEME, apply_theme, load_theme, logo_path, resolve_theme, save_theme
)
from gui.toast import ToastManager


# (name, icon, line under the page title), in the order of the tabs
PAGES = [
    ("Inject", "plus", "Add entries, review them, then write to the hosts file"),
    ("Preview", "eye", "This is exactly what will change in the hosts file"),
    ("History", "clock", "Every change made with this app"),
    ("Backup", "archive", "Restore the hosts file to an earlier version"),
    ("Import/Export", "download", "Load entries from a link, a CSV file or a saved profile"),
]


class MainWindow(QMainWindow):
    """Main application window: sidebar navigation and one page per panel."""

    def __init__(self):
        super().__init__()
        self.settings = QSettings("HostInject", "HostInject")

        # Restore window geometry
        self.restoreGeometry(self.settings.value("geometry", b""))

        self.setWindowTitle("Host Inject v1.0")
        self.setMinimumSize(900, 600)

        self._setup_actions()
        self._setup_shortcuts()
        self._setup_ui()
        self._connect_signals()

        # Toast manager for modern notifications
        self.toast_manager = ToastManager(self)

    def closeEvent(self, event):
        """Save window state on close."""
        self.settings.setValue("geometry", self.saveGeometry())
        event.accept()

    def _setup_ui(self):
        """Setup sidebar, page header and pages."""
        # Set the theme first: the panels read its colours while they are built
        apply_theme(self, load_theme())

        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._create_sidebar())

        content = QVBoxLayout()
        content.setContentsMargins(28, 22, 28, 24)
        content.setSpacing(18)
        layout.addLayout(content, 1)

        header = QHBoxLayout()
        header.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.page_title = QLabel()
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel()
        self.page_subtitle.setObjectName("muted")
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_subtitle)
        header.addLayout(titles)
        header.addStretch()
        for action, icon in ((self.action_read, "file"), (self.action_undo, "undo")):
            button = QToolButton()
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setDefaultAction(action)
            set_icon(button, icon)
            header.addWidget(button)
        content.addLayout(header)

        # Pages (the sidebar replaces the tab bar)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        panels = (InjectPanel, PreviewPanel, HistoryPanel, BackupPanel, ImportExportPanel)
        for panel_class, (name, _, _) in zip(panels, PAGES):
            panel = panel_class(self)
            panel.layout().setContentsMargins(0, 0, 0, 0)
            self.tabs.addTab(panel, name)
        content.addWidget(self.tabs, 1)

        self._refresh_backup_state()
        self._show_page_header(0)
        refresh_icons(self)
        # "System Default" follows the OS while the app is open
        QApplication.styleHints().colorSchemeChanged.connect(self._on_system_theme_changed)

    def _create_sidebar(self) -> QFrame:
        """Logo, one button per page, then Settings and Exit."""
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(204)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 18, 12, 14)
        layout.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 16)
        brand.setSpacing(10)
        self.logo = QLabel()
        name = QLabel("Host Inject")
        name.setObjectName("brand")
        brand.addWidget(self.logo)
        brand.addWidget(name)
        brand.addStretch()
        layout.addLayout(brand)
        self._refresh_logo()

        self.nav_group = QButtonGroup(self)
        for index, (name, icon, _) in enumerate(PAGES):
            button = self._nav_button(name, icon)
            button.setCheckable(True)
            button.setChecked(index == 0)
            self.nav_group.addButton(button, index)
            layout.addWidget(button)
        self.nav_group.idClicked.connect(lambda index: self.tabs.setCurrentIndex(index))

        layout.addStretch()
        for action, icon in ((self.action_settings, "settings"), (self.action_exit, "exit")):
            button = self._nav_button(action.text(), icon)
            button.setToolTip(action.toolTip())
            button.clicked.connect(action.trigger)
            layout.addWidget(button)
        return sidebar

    @staticmethod
    def _nav_button(text: str, icon: str) -> QPushButton:
        button = QPushButton(text)
        button.setProperty("nav", True)
        set_icon(button, icon)
        return button

    def _refresh_logo(self):
        """Show the logo version that fits the active theme."""
        logo = QPixmap(logo_path())
        logo.setDevicePixelRatio(logo.width() / 30)
        self.logo.setPixmap(logo)

    def _show_page_header(self, index: int):
        name, _, subtitle = PAGES[index]
        self.page_title.setText(name)
        self.page_subtitle.setText(subtitle)

    def _setup_actions(self):
        """Setup the actions behind the header and sidebar buttons."""
        self.action_read = QAction("Read hosts", self)
        self.action_read.setToolTip("Read hosts file (no UAC) [Ctrl+R]")
        self.action_read.triggered.connect(self.on_read_hosts)

        self.action_undo = QAction("Undo last", self)
        self.action_undo.setToolTip("Undo last inject [Ctrl+Z]")
        self.action_undo.triggered.connect(self.on_undo)

        self.action_settings = QAction("Settings", self)
        self.action_settings.setToolTip("Application settings")
        self.action_settings.triggered.connect(self.on_settings)

        self.action_import = QAction("Import", self)
        self.action_import.setToolTip("Open Import panel [Ctrl+I]")
        self.action_import.triggered.connect(lambda: self.tabs.setCurrentIndex(4))

        self.action_exit = QAction("Exit", self)
        self.action_exit.setToolTip("Exit application [Ctrl+Q]")
        self.action_exit.triggered.connect(self.on_exit)

        # No button carries these two, so the window has to know their shortcuts
        self.addActions([self.action_import, self.action_exit])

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

    def _refresh_backup_state(self):
        """Update undo button and backup table after the backups changed."""
        from core.backup_manager import has_available_backups, rotate_backups
        rotate_backups(self.settings.value("max_backups", 50, type=int))
        self.action_undo.setEnabled(has_available_backups())
        self.tabs.widget(3).refresh_table()  # Backup tab

    def _connect_signals(self):
        """Update the page when it is opened."""
        self.tabs.currentChanged.connect(self._on_tab_opened)

    def _on_tab_opened(self, index: int):
        self.nav_group.button(index).setChecked(True)
        self._show_page_header(index)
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
        self._switch_theme(theme_name)
        save_theme(theme_name)
        self.show_toast(f"Theme changed: {theme_name}")

    def _on_system_theme_changed(self):
        """Follow the OS light/dark switch when the theme is System Default."""
        if resolve_theme(load_theme()) == SYSTEM_THEME:
            self._switch_theme(SYSTEM_THEME)

    def _switch_theme(self, theme_name: str):
        """Apply a theme and redraw the text colours that are set from Python."""
        apply_theme(self, theme_name)
        inject, preview, history = (self.tabs.widget(i) for i in range(3))
        inject._refresh_table()
        preview.set_queue_data(inject.queue)
        history.refresh_table()
        refresh_icons(self)
        self._refresh_logo()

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
