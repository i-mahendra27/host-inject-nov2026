"""Batch edit dialog for editing multiple entries simultaneously."""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QCheckBox, QPushButton,
    QGroupBox, QTextEdit, QMessageBox
)
from PyQt6.QtCore import Qt

from core.validator import is_valid_entry


class BatchEditDialog(QDialog):
    """Dialog for batch editing multiple queue entries."""

    def __init__(self, parent, entries: list[dict]):
        super().__init__(parent)
        self.entries = entries
        self.setWindowTitle(f"Edit {len(entries)} Entries")
        self.setMinimumWidth(500)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Info
        layout.addWidget(QLabel(f"Editing {len(self.entries)} selected entries"))

        # Edit options group
        options_group = QGroupBox("Edit Options")
        options_layout = QGridLayout()

        # IP prefix - replace IP with prefix
        ip_prefix_label = QLabel("IP Prefix (replace):")
        self.ip_prefix_input = QLineEdit()
        self.ip_prefix_input.setPlaceholderText("Leave empty to keep original")
        options_layout.addWidget(ip_prefix_label, 0, 0)
        options_layout.addWidget(self.ip_prefix_input, 0, 1)

        # Domain suffix - append to domain
        domain_suffix_label = QLabel("Domain Suffix (append):")
        self.domain_suffix_input = QLineEdit()
        self.domain_suffix_input.setPlaceholderText("e.g., .local")
        options_layout.addWidget(domain_suffix_label, 1, 0)
        options_layout.addWidget(self.domain_suffix_input, 1, 1)

        # Tag assignment
        tag_label = QLabel("Tag:")
        self.tag_input = QLineEdit()
        self.tag_input.setPlaceholderText("Leave empty to keep original")
        options_layout.addWidget(tag_label, 2, 0)
        options_layout.addWidget(self.tag_input, 2, 1)

        # Command checkbox
        self.enable_command_cb = QCheckBox("Enable Command")
        self.enable_command_cb.setTristate(True)
        self.enable_command_cb.setCheckState(Qt.CheckState.PartiallyChecked)
        options_layout.addWidget(self.enable_command_cb, 3, 1)

        options_group.setLayout(options_layout)
        layout.addWidget(options_group)

        # Preview group
        preview_group = QGroupBox("Preview Changes")
        preview_layout = QVBoxLayout()

        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setMaximumHeight(200)
        preview_layout.addWidget(self.preview_text)
        preview_group.setLayout(preview_layout)
        layout.addWidget(preview_group)

        # Connect changes to preview update
        self.ip_prefix_input.textChanged.connect(self._update_preview)
        self.domain_suffix_input.textChanged.connect(self._update_preview)
        self.tag_input.textChanged.connect(self._update_preview)
        self.enable_command_cb.stateChanged.connect(self._update_preview)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        apply_btn = QPushButton("Apply Changes")
        apply_btn.clicked.connect(self._on_apply)
        apply_btn.setDefault(True)
        btn_layout.addWidget(apply_btn)

        layout.addLayout(btn_layout)

        # Initial preview
        self._update_preview()

    def _edited(self, entry: dict) -> dict:
        """Copy of an entry with the current inputs applied."""
        new_entry = entry.copy()
        if entry.get("comment"):
            return new_entry

        ip_prefix = self.ip_prefix_input.text().strip()
        if ip_prefix:
            new_entry["ip"] = ip_prefix

        domain_suffix = self.domain_suffix_input.text().strip()
        if domain_suffix and not new_entry["domain"].endswith(domain_suffix):
            new_entry["domain"] += domain_suffix

        tag = self.tag_input.text().strip()
        if tag:
            new_entry["tag"] = tag
            new_entry["command"] = True

        state = self.enable_command_cb.checkState()
        if state == Qt.CheckState.Checked:
            new_entry["command"] = True
            new_entry["tag"] = new_entry.get("tag") or "Batch"
        elif state == Qt.CheckState.Unchecked:
            new_entry["command"] = False
            new_entry["tag"] = None

        # An override was confirmed for the old mapping only
        if (new_entry["ip"], new_entry["domain"]) != (entry["ip"], entry["domain"]):
            new_entry.pop("override", None)
        return new_entry

    def _update_preview(self):
        """Update preview text with current changes."""
        lines = []
        for i, orig in enumerate(self.entries):
            if orig.get("comment"):
                lines.append(f"#{i + 1}: (comment - not editable)")
                continue

            new_entry = self._edited(orig)
            changed = []
            if orig["ip"] != new_entry["ip"]:
                changed.append(f"IP: {orig['ip']} → {new_entry['ip']}")
            if orig["domain"] != new_entry["domain"]:
                changed.append(f"Domain: {orig['domain']} → {new_entry['domain']}")
            if orig.get("tag") != new_entry.get("tag"):
                changed.append(f"Tag: {orig.get('tag') or '-'} → {new_entry.get('tag') or '-'}")
            if orig.get("command") != new_entry.get("command"):
                changed.append(f"Cmd: {orig.get('command')} → {new_entry.get('command')}")

            if changed:
                lines.append(f"#{i + 1}: {', '.join(changed)}")
            else:
                lines.append(f"#{i + 1}: (no change)")

        self.preview_text.setPlainText("\n".join(lines) or "(No changes)")

    def _on_apply(self):
        """Validate, apply changes and accept dialog."""
        updated = [self._edited(entry) for entry in self.entries]
        for entry in updated:
            if not is_valid_entry(entry):
                QMessageBox.warning(
                    self, "Invalid Entry",
                    f"Invalid IP or domain: {entry['ip']} {entry['domain']}"
                )
                return

        self.entries = updated
        self.accept()

    def get_updated_entries(self) -> list[dict]:
        """Return updated entries."""
        return self.entries
