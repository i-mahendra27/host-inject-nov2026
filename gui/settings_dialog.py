"""Settings dialog for application preferences."""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QSpinBox, QCheckBox, QPushButton, QComboBox
)
from PyQt6.QtCore import QSettings, pyqtSignal

from gui.styles import SYSTEM_THEME, THEME_LABELS, load_theme


class SettingsDialog(QDialog):
    """Settings/Preferences dialog."""

    # Emitted when the user picks another theme (live switch, no restart)
    theme_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = QSettings("HostInject", "HostInject")
        self.setWindowTitle("Settings")
        self.setMinimumWidth(400)
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # General Settings
        general_group = QGroupBox("General")
        general_layout = QVBoxLayout()

        # Auto backup
        self.auto_backup_check = QCheckBox("Auto backup before inject")
        self.auto_backup_check.setToolTip("Create a backup before every inject")
        general_layout.addWidget(self.auto_backup_check)

        # Max backups
        max_layout = QHBoxLayout()
        max_layout.addWidget(QLabel("Max backups:"))
        self.max_backups_spin = QSpinBox()
        self.max_backups_spin.setMinimum(5)
        self.max_backups_spin.setMaximum(100)
        self.max_backups_spin.setSuffix(" file")
        max_layout.addWidget(self.max_backups_spin)
        max_layout.addStretch()
        general_layout.addLayout(max_layout)

        general_group.setLayout(general_layout)
        layout.addWidget(general_group)

        # UI Settings
        ui_group = QGroupBox("User Interface")
        ui_layout = QVBoxLayout()

        # Show toast duration
        toast_layout = QHBoxLayout()
        toast_layout.addWidget(QLabel("Toast duration:"))
        self.toast_duration_spin = QSpinBox()
        self.toast_duration_spin.setMinimum(1)
        self.toast_duration_spin.setMaximum(10)
        self.toast_duration_spin.setSuffix(" s")
        toast_layout.addWidget(self.toast_duration_spin)
        toast_layout.addStretch()
        ui_layout.addLayout(toast_layout)

        # Confirm before apply
        self.confirm_apply_check = QCheckBox("Confirm before apply")
        self.confirm_apply_check.setToolTip("Show a confirmation before inject")
        ui_layout.addWidget(self.confirm_apply_check)

        # Theme selector
        theme_layout = QHBoxLayout()
        theme_layout.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        for value, label in THEME_LABELS.items():
            self.theme_combo.addItem(label, value)
        self.theme_combo.setToolTip("Switch the application theme instantly")
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        theme_layout.addWidget(self.theme_combo, 1)
        ui_layout.addLayout(theme_layout)

        ui_group.setLayout(ui_layout)
        layout.addWidget(ui_group)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.save_btn = QPushButton("Save")
        self.save_btn.clicked.connect(self._save_and_close)
        btn_layout.addWidget(self.save_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self.cancel_btn)

        layout.addLayout(btn_layout)

    def _load_settings(self):
        """Load settings from QSettings."""
        self.auto_backup_check.setChecked(
            self.settings.value("auto_backup", True, type=bool)
        )
        self.max_backups_spin.setValue(
            self.settings.value("max_backups", 50, type=int)
        )
        self.toast_duration_spin.setValue(
            self.settings.value("toast_duration", 3, type=int)
        )
        self.confirm_apply_check.setChecked(
            self.settings.value("confirm_apply", True, type=bool)
        )

        # Theme comes from settings.json
        current = load_theme()
        index = self.theme_combo.findData(current)
        if index < 0:
            index = self.theme_combo.findData(SYSTEM_THEME)
        # Block signals so opening the dialog does not re-apply the theme
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(index)
        self.theme_combo.blockSignals(False)

    def _on_theme_changed(self, index: int):
        """Emit the selected theme so the main window can switch instantly."""
        value = self.theme_combo.itemData(index)
        if value:
            self.theme_changed.emit(value)

    def _save_and_close(self):
        """Save settings and close dialog."""
        self.settings.setValue("auto_backup", self.auto_backup_check.isChecked())
        self.settings.setValue("max_backups", self.max_backups_spin.value())
        self.settings.setValue("toast_duration", self.toast_duration_spin.value())
        self.settings.setValue("confirm_apply", self.confirm_apply_check.isChecked())
        self.accept()
