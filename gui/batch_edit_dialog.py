"""Batch edit dialog for editing multiple entries simultaneously."""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QCheckBox, QPushButton,
    QGroupBox, QTextEdit
)
from PyQt6.QtCore import Qt


class BatchEditDialog(QDialog):
    """Dialog for batch editing multiple queue entries."""

    def __init__(self, parent, entries: list[dict]):
        super().__init__(parent)
        self.entries = entries
        self.original_entries = [e.copy() for e in entries]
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

    def _update_preview(self):
        """Update preview text with current changes."""
        lines = []
        for i, entry in enumerate(self.entries):
            if entry.get("comment"):
                lines.append(f"#{i + 1}: (comment - not editable)")
                continue

            orig = self.original_entries[i].copy()
            new_entry = entry.copy()

            # Apply IP prefix
            ip_prefix = self.ip_prefix_input.text().strip()
            if ip_prefix:
                new_entry["ip"] = ip_prefix

            # Apply domain suffix
            domain_suffix = self.domain_suffix_input.text().strip()
            if domain_suffix and not new_entry["domain"].endswith(domain_suffix):
                new_entry["domain"] = new_entry["domain"] + domain_suffix

            # Apply tag
            tag = self.tag_input.text().strip()
            if tag:
                new_entry["tag"] = tag
                new_entry["command"] = True
            elif tag == "" and self.tag_input.hasAcceptableInput():
                # Tag cleared
                new_entry["tag"] = None
                new_entry["command"] = False

            # Apply command checkbox
            state = self.enable_command_cb.checkState()
            if state == Qt.CheckState.Checked:
                new_entry["command"] = True
                if not new_entry.get("tag"):
                    new_entry["tag"] = "Batch"
            elif state == Qt.CheckState.Unchecked:
                new_entry["command"] = False
                new_entry["tag"] = None

            # Show change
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
        """Apply changes and accept dialog."""
        # Update entries with final values
        for i, entry in enumerate(self.entries):
            if entry.get("comment"):
                continue

            ip_prefix = self.ip_prefix_input.text().strip()
            if ip_prefix:
                entry["ip"] = ip_prefix

            domain_suffix = self.domain_suffix_input.text().strip()
            if domain_suffix and not entry["domain"].endswith(domain_suffix):
                entry["domain"] = entry["domain"] + domain_suffix

            tag = self.tag_input.text().strip()
            if tag:
                entry["tag"] = tag
                entry["command"] = True
            elif self.tag_input.text() == "":
                entry["tag"] = None
                entry["command"] = False

            state = self.enable_command_cb.checkState()
            if state == Qt.CheckState.Checked:
                entry["command"] = True
                if not entry.get("tag"):
                    entry["tag"] = "Batch"
            elif state == Qt.CheckState.Unchecked:
                entry["command"] = False
                entry["tag"] = None

        self.accept()

    def get_updated_entries(self) -> list[dict]:
        """Return updated entries."""
        return self.entries
