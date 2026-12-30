"""Preview panel - the exact change to the hosts file, before it is applied."""
from difflib import SequenceMatcher

from PyQt6.QtWidgets import (
    QWidget, QFrame, QVBoxLayout, QHBoxLayout,
    QTextEdit, QPushButton, QLabel, QMessageBox
)
from PyQt6.QtGui import QColor, QTextBlockFormat, QTextCharFormat, QTextCursor

from core.hosts_writer import build_hosts_content, check_duplicates, format_entries, read_hosts
from core.validator import find_queue_conflicts, parse_hosts_entries
from gui.icons import pixmap, set_icon
from gui.styles import theme_color
from utils.paths import HOSTS_FILE

CONTEXT_LINES = 3
# Text widgets get slow with the 100k+ lines of a large block list
MAX_DIFF_LINES = 5000


def diff_lines(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """
    Changed lines with a few unchanged lines around them, as (sign, text).
    sign: "+" added, "-" removed, " " unchanged, "~" unchanged lines left out.
    """
    # Usually only the end changes: skip the shared start, it can be very long
    start = 0
    for old_line, new_line in zip(old, new):
        if old_line != new_line:
            break
        start += 1
    start = max(0, start - CONTEXT_LINES)
    old_rest, new_rest = old[start:], new[start:]

    result = []
    last = -start
    for group in SequenceMatcher(None, old_rest, new_rest, autojunk=False).get_grouped_opcodes(CONTEXT_LINES):
        if group[0][1] > last:
            result.append(("~", ""))
        last = group[-1][2]
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                result += [(" ", line) for line in old_rest[i1:i2]]
            else:
                result += [("-", line) for line in old_rest[i1:i2]]
                result += [("+", line) for line in new_rest[j1:j2]]
    return result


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
        layout.setSpacing(16)

        # Conflict to decide on (one queue entry at a time)
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(16, 12, 16, 12)
        banner_layout.setSpacing(12)
        self.banner_icon = QLabel()
        banner_layout.addWidget(self.banner_icon)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.banner_title = QLabel()
        self.banner_title.setObjectName("bannerTitle")
        self.banner_title.setWordWrap(True)
        self.banner_text = QLabel()
        self.banner_text.setObjectName("muted")
        self.banner_text.setWordWrap(True)
        texts.addWidget(self.banner_title)
        texts.addWidget(self.banner_text)
        banner_layout.addLayout(texts, 1)
        self.keep_btn = QPushButton("Keep old")
        self.keep_btn.setToolTip("Remove the new entry from the queue")
        self.keep_btn.clicked.connect(self._on_keep_old)
        self.replace_btn = QPushButton("Replace")
        self.replace_btn.setToolTip("Remove the old entry from the hosts file when you apply")
        self.replace_btn.clicked.connect(lambda: self._override(self._unresolved_rows()[:1]))
        self.replace_all_btn = QPushButton()
        self.replace_all_btn.clicked.connect(lambda: self._override(self._unresolved_rows()))
        for button in (self.keep_btn, self.replace_btn, self.replace_all_btn):
            button.setProperty("secondary", True)
            banner_layout.addWidget(button)
        self.banner.setVisible(False)
        layout.addWidget(self.banner)

        # Diff
        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(1, 1, 1, 1)
        card_layout.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(16, 11, 16, 11)
        self.target_label = QLabel(str(HOSTS_FILE))
        self.target_label.setObjectName("muted")
        header.addWidget(self.target_label)
        header.addStretch()
        self.count_label = QLabel()
        header.addWidget(self.count_label)
        card_layout.addLayout(header)
        card_layout.addWidget(self._line())

        self.preview_text = QTextEdit()
        self.preview_text.setObjectName("code")
        self.preview_text.setReadOnly(True)
        self.preview_text.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        card_layout.addWidget(self.preview_text, 1)
        card_layout.addWidget(self._line())

        footer = QHBoxLayout()
        footer.setContentsMargins(16, 10, 12, 10)
        footer.setSpacing(8)
        self.note_label = QLabel()
        self.note_label.setObjectName("muted")
        footer.addWidget(self.note_label)
        footer.addStretch()
        self.back_btn = QPushButton("Back to queue")
        self.back_btn.setProperty("secondary", True)
        self.back_btn.clicked.connect(self.main_window.switch_to_inject)
        footer.addWidget(self.back_btn)
        self.apply_btn = QPushButton()
        self.apply_btn.setToolTip("Write the entries to the hosts file [Ctrl+Enter]")
        self.apply_btn.clicked.connect(self._on_apply_changes)
        set_icon(self.apply_btn, "check")
        footer.addWidget(self.apply_btn)
        card_layout.addLayout(footer)
        layout.addWidget(card, 1)

    @staticmethod
    def _line() -> QFrame:
        line = QFrame()
        line.setObjectName("line")
        return line

    def set_queue_data(self, queue: list[dict]):
        """Set queue data and generate preview."""
        self.queue = queue
        self._generate_preview()

    def _unresolved_rows(self) -> list[int]:
        """Queue rows with a conflict that is not decided yet."""
        return sorted({
            c["row"] for c in self.conflicts
            if c["severity"] == "error" and not self.queue[c["row"]].get("override")
        })

    def _generate_preview(self):
        """Show what applying the queue changes in the hosts file."""
        existing_lines = read_hosts()
        self.conflicts = find_queue_conflicts(self.queue, parse_hosts_entries(existing_lines))
        unresolved = self._unresolved_rows()

        # Entries still to decide on are shown as if they replace the old ones
        shown = [dict(e, override=True) if i in set(unresolved) else e for i, e in enumerate(self.queue)]
        old = "".join(existing_lines)
        new = build_hosts_content(existing_lines, shown) if self.queue else old
        self._show_diff(diff_lines(old.splitlines(), new.splitlines()))
        self._show_banner(unresolved)

        duplicates = check_duplicates(existing_lines, format_entries(self.queue))
        if duplicates:
            self.note_label.setText(f"{len(duplicates)} already in the hosts file and will be added again")
        else:
            self.note_label.setText("A backup is made automatically before writing")

        count = len(unresolved)
        self.apply_btn.setText(
            f"Resolve {count} conflict{'s' if count > 1 else ''} to apply" if count else "Apply changes"
        )
        self.apply_btn.setShortcut("Ctrl+Return")  # setText() clears it
        self.apply_btn.setEnabled(not unresolved)

    def _show_diff(self, lines: list[tuple[str, str]]):
        """Fill the text box with coloured lines."""
        added = sum(1 for sign, text in lines if sign == "+" and text.strip())
        removed = sum(1 for sign, _ in lines if sign == "-")
        self.count_label.setText(
            f'<span style="color:{theme_color("success")}">+{added}</span>&nbsp;&nbsp;'
            f'<span style="color:{theme_color("error")}">−{removed}</span>'
        )

        if len(lines) > MAX_DIFF_LINES:
            hidden = len(lines) - MAX_DIFF_LINES
            lines = lines[:MAX_DIFF_LINES] + [("~", f"{hidden} more lines")]
        if not lines:
            lines = [("~", "Queue is empty, nothing changes")]

        colors = {
            "+": ("success", "added_bg"), "-": ("error", "removed_bg"),
            " ": (None, None), "~": ("muted", None),
        }
        self.preview_text.clear()
        # Room for "+ " and any IPv4 address, so the domains line up
        self.preview_text.setTabStopDistance(18 * self.preview_text.fontMetrics().horizontalAdvance("0"))
        cursor = QTextCursor(self.preview_text.document())
        cursor.beginEditBlock()
        for i, (sign, text) in enumerate(lines):
            color, background = colors[sign]
            if sign == " " and text.lstrip().startswith("#"):
                color = "muted"
            if not text and sign == "+":
                background = None  # blank separator line
            block = QTextBlockFormat()
            block.setLeftMargin(16)
            if background:
                block.setBackground(QColor(theme_color(background)))
            char = QTextCharFormat()
            if color:
                char.setForeground(QColor(theme_color(color)))
            if i:
                cursor.insertBlock(block, char)
            else:
                cursor.setBlockFormat(block)
            cursor.insertText(f"⋯ {text}" if sign == "~" else f"{sign} {text}", char)
        cursor.endEditBlock()

    # --- Conflicts ---

    def _show_banner(self, unresolved: list[int]):
        """Ask about the first undecided entry."""
        self.banner.setVisible(bool(unresolved))
        if not unresolved:
            return

        row = unresolved[0]
        conflict = next(c for c in self.conflicts if c["row"] == row and c["severity"] == "error")
        if conflict["type"] == "domain_ip":
            title = f"{conflict['new_domain']} already points to {conflict['existing_ip']}"
            text = f"Keep the old address, or replace it with {conflict['new_ip']}."
        else:
            title = f"{conflict['new_domain']} overlaps {conflict['existing_domain']} on {conflict['existing_ip']}"
            text = f"Keep the old entry, or replace it with {conflict['new_domain']}."
        if len(unresolved) > 1:
            text += f" {len(unresolved) - 1} more to decide after this one."
        self.banner_icon.setPixmap(pixmap("alert", theme_color("warning"), 20))
        self.banner_title.setText(title)
        self.banner_text.setText(text)
        self.replace_all_btn.setText(f"Replace all {len(unresolved)}")
        self.replace_all_btn.setVisible(len(unresolved) > 1)

    def _on_keep_old(self):
        """Drop the new entry, the hosts file keeps the old one."""
        del self.queue[self._unresolved_rows()[0]]
        self._after_decision()

    def _override(self, rows: list[int]):
        """Let the new entries replace the old ones."""
        for row in rows:
            self.queue[row]["override"] = True
        self._after_decision()

    def _after_decision(self):
        self.main_window.tabs.widget(0)._refresh_table()
        self._generate_preview()

    def _on_apply_changes(self):
        """Apply changes with UAC elevation."""
        if not self.queue:
            QMessageBox.warning(self, "Warning", "Queue is empty!")
            return

        if self._unresolved_rows():
            QMessageBox.warning(
                self, "Conflicts Detected",
                "Decide on the conflicts before applying."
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
            self.main_window.show_toast(f"{len(self.queue)} entries injected")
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
