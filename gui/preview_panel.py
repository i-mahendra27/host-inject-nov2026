"""Preview panel - diff preview before apply with syntax highlighting."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QTextEdit, QPushButton, QLabel, QMessageBox
)
from PyQt6.QtGui import QTextCharFormat, QColor, QTextCursor, QSyntaxHighlighter, QFont
from PyQt6.QtCore import Qt, QRegularExpression

from core.hosts_writer import format_entries, check_duplicates, read_hosts, parse_comments
from core.validator import find_queue_conflicts, parse_hosts_entries
from gui.styles import theme_color
from utils.paths import HOSTS_FILE


class HostsHighlighter(QSyntaxHighlighter):
    """Syntax highlighter for hosts file format."""

    def __init__(self, document):
        super().__init__(document)
        self.conflict_lines: set[int] = set()

    def set_conflict_lines(self, lines):
        """Mark line indexes that must be highlighted as conflicts."""
        self.conflict_lines = set(lines)
        self.rehighlight()

    def highlightBlock(self, text):
        # Conflicting lines highlighted in red
        if self.currentBlock().blockNumber() in self.conflict_lines:
            format = QTextCharFormat()
            format.setForeground(QColor(theme_color("error")))
            format.setFontWeight(QFont.Weight.Bold)
            self.setFormat(0, len(text), format)
            return

        # Comment lines (starting with #)
        if text.strip().startswith('#'):
            format = QTextCharFormat()
            format.setForeground(QColor(theme_color("muted")))
            format.setFontItalic(True)
            self.setFormat(0, len(text), format)
            return

        # IP addresses
        import re
        ip_pattern = QRegularExpression(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b')
        iterator = ip_pattern.globalMatch(text)
        while iterator.hasNext():
            match = iterator.next()
            format = QTextCharFormat()
            format.setForeground(QColor(theme_color("ip")))
            format.setFontWeight(QFont.Weight.Bold)
            self.setFormat(match.capturedStart(), match.capturedLength(), format)

        # Domain names
        domain_pattern = QRegularExpression(r'\b(?=[\w.-]*[a-zA-Z])[\w-]+(?:\.[\w-]+)+')
        iterator = domain_pattern.globalMatch(text)
        while iterator.hasNext():
            match = iterator.next()
            format = QTextCharFormat()
            format.setForeground(QColor(theme_color("success")))
            self.setFormat(match.capturedStart(), match.capturedLength(), format)

        # Plus prefix (new entries)
        if text.startswith('+'):
            format = QTextCharFormat()
            format.setForeground(QColor(theme_color("success")))
            format.setFontWeight(QFont.Weight.Bold)
            self.setFormat(0, 2, format)


class PreviewPanel(QWidget):
    """Panel for previewing changes before applying."""

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.queue: list[dict] = []
        self.conflicts: list[dict] = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Preview group
        preview_group = QGroupBox("👁 Preview Diff")
        preview_layout = QVBoxLayout()

        # Target info
        self.target_label = QLabel(f"📄 File target: {HOSTS_FILE}")
        self.target_label.setObjectName("muted")
        preview_layout.addWidget(self.target_label)

        # Preview text
        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setMinimumHeight(300)
        self.highlighter = HostsHighlighter(self.preview_text.document())
        preview_layout.addWidget(self.preview_text)

        # Warning label
        self.warning_label = QLabel("")
        self.warning_label.setObjectName("warningLabel")
        self.warning_label.setWordWrap(True)
        self.warning_label.setVisible(False)
        preview_layout.addWidget(self.warning_label)

        preview_group.setLayout(preview_layout)
        layout.addWidget(preview_group)

        # Action buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.apply_btn = QPushButton("✅ Apply Changes")
        self.apply_btn.setShortcut("Ctrl+Return")
        self.apply_btn.setToolTip("Write the entries to the hosts file [Ctrl+Enter]")
        self.apply_btn.clicked.connect(self._on_apply_changes)
        btn_layout.addWidget(self.apply_btn)

        layout.addLayout(btn_layout)

    def set_queue_data(self, queue: list[dict]):
        """Set queue data and generate preview."""
        self.queue = queue
        self._generate_preview()

    def _generate_preview(self):
        """Generate preview text from queue."""
        if not self.queue:
            self.preview_text.setPlainText("(Queue is empty)")
            self.conflicts = []
            self.warning_label.setVisible(False)
            self.apply_btn.setEnabled(True)
            return

        # Get existing hosts lines
        existing_lines = read_hosts()
        existing_entries = parse_hosts_entries(existing_lines)

        # Format new entries
        new_content = format_entries(self.queue)

        # Detect conflicts per queue entry
        self.conflicts = find_queue_conflicts(self.queue, existing_entries)
        conflict_rows = {
            c["row"] for c in self.conflicts
            if c["severity"] == "error" and not self.queue[c["row"]].get("override")
        }

        # Build preview with + prefix for new entries
        preview_lines = []
        conflict_lines = set()

        # Existing comments (context, preserved on inject)
        existing_comments = parse_comments(existing_lines)
        if existing_comments:
            for comment in existing_comments:
                preview_lines.append(f"  {comment['line']}")
            preview_lines.append("")

        current_tag = None
        for row, entry in enumerate(self.queue):
            comment_text = (entry.get("comment") or "").strip()
            if comment_text:
                if comment_text.startswith("#"):
                    comment_text = comment_text[1:].strip()
                preview_lines.append(f"+ # {comment_text}")
                current_tag = None
                continue

            tag = entry.get("tag") or ""
            ip = entry.get("ip", "").strip()
            domain = entry.get("domain", "").strip()

            if tag and tag != current_tag:
                if preview_lines:
                    preview_lines.append("")
                preview_lines.append(f"+ # {tag}")
                current_tag = tag
            elif not tag and current_tag is not None:
                if preview_lines and preview_lines[-1] != "":
                    preview_lines.append("")
                current_tag = None

            line_index = len(preview_lines)
            preview_lines.append(f"+ {ip}\t{domain}")

            if row in conflict_rows:
                conflict_lines.add(line_index)

        preview_text = "\n".join(preview_lines)
        self.preview_text.setPlainText(preview_text)
        self.highlighter.set_conflict_lines(conflict_lines)

        # Check duplicates
        duplicates = check_duplicates(existing_lines, new_content)

        unresolved = [
            c for c in self.conflicts
            if c["severity"] == "error" and not self.queue[c["row"]].get("override")
        ]
        errors = [c for c in self.conflicts if c["severity"] == "error"]
        infos = [c for c in self.conflicts if c["severity"] == "info"]

        messages = []
        if errors:
            state = "unresolved" if unresolved else "overridden"
            messages.append(f"⚠️ {len(errors)} conflict(s) detected ({state})")
            for conflict in errors[:5]:
                messages.append(f"  • {conflict['message']}")
                messages.append(f"    → {conflict['resolution']}")
        if infos:
            messages.append(f"ℹ️ {len(infos)} shared IP mapping(s) - informational")
        if duplicates:
            messages.append(f"⚠️ {len(duplicates)} duplicate entries detected - will add duplicates")

        if unresolved:
            messages.append("Apply blocked: resolve conflicts or confirm override.")

        if messages:
            self.warning_label.setText("\n".join(messages))
            self.warning_label.setVisible(True)
        else:
            self.warning_label.setVisible(False)

        self.apply_btn.setEnabled(not unresolved)

    def _on_apply_changes(self):
        """Apply changes with UAC elevation."""
        if not self.queue:
            QMessageBox.warning(self, "Warning", "Queue is empty!")
            return

        unresolved = [
            c for c in self.conflicts
            if c["severity"] == "error" and not self.queue[c["row"]].get("override")
        ]
        if unresolved:
            QMessageBox.warning(
                self, "Conflicts Detected",
                "Resolve the conflicts or confirm override before applying."
            )
            return

        if self.main_window.settings.value("confirm_apply", True, type=bool):
            reply = QMessageBox.question(
                self, "Confirm Apply",
                f"Apply {len(self.queue)} entries to the hosts file?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self.main_window.show_loading("Processing inject...")

        # Write with elevation (backup now created in elevated process)
        from core.hosts_writer import write_hosts_elevated

        success, error_code = write_hosts_elevated(self.queue)

        if success:
            self.main_window.show_toast(f"✅ {len(self.queue)} entries injected")
            self.main_window.switch_to_inject()
            self.main_window.clear_queue()
            self.main_window._refresh_backup_state()
        elif error_code == 1:  # EXIT_UAC_CANCELLED
            self.main_window.show_warning("Elevation cancelled. Run as administrator.")
        elif error_code == 2:  # EXIT_WRITE_FAILED
            self.main_window.show_toast("Write failed. Run as Administrator.", is_error=True)
        elif error_code == 3:  # EXIT_FILE_LOCKED
            self.main_window.show_warning("File is in use, try again")
        elif error_code == 4:  # EXIT_BACKUP_FAILED
            self.main_window.show_toast("Backup failed. Inject cancelled.", is_error=True)
        elif error_code == 5:  # EXIT_TIMEOUT
            self.main_window.show_warning("No response from the administrator process. Check the hosts file before retrying.")
        elif error_code == 6:  # EXIT_READ_FAILED
            self.main_window.show_toast("Cannot read the hosts file. Nothing was changed.", is_error=True)
        else:
            self.main_window.show_toast("Failed to write hosts file.", is_error=True)
