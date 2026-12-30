"""Shared look of the tables: clean rows, tag pills, monospace addresses."""
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidget, QTableWidgetItem
)

from gui.styles import MONO_FAMILIES, theme_color


class RowDelegate(QStyledItemDelegate):
    """Paints row backgrounds (the stylesheet hides them) and tags as pills."""

    def __init__(self, table: QTableWidget, tag_column: int | None):
        super().__init__(table)
        self.tag_column = tag_column

    def paint(self, painter, option, index):
        background = index.data(Qt.ItemDataRole.BackgroundRole)
        if background is not None:
            painter.fillRect(option.rect, background)

        text = index.data()
        if index.column() != self.tag_column or not text:
            super().paint(painter, option, index)
            return

        # Cell background and selection, without the text
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        cell.text = ""
        cell.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)

        metrics = option.fontMetrics
        width = min(metrics.horizontalAdvance(text) + 16, option.rect.width() - 12)
        height = metrics.height() + 6
        top = option.rect.center().y() - height / 2
        pill = QRectF(option.rect.left() + 8, top, width, height)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme_color("accent_bg")))
        painter.drawRoundedRect(pill, 6, 6)
        painter.setPen(QColor(theme_color("accent")))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter,
                         metrics.elidedText(text, Qt.TextElideMode.ElideRight, int(width) - 12))
        painter.restore()


def style_table(table: QTableWidget, tag_column: int | None = None, row_height: int = 38) -> None:
    """Apply the shared table look."""
    table.setItemDelegate(RowDelegate(table, tag_column))
    table.setShowGrid(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(row_height)
    table.horizontalHeader().setDefaultAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    )
    table.horizontalHeader().setHighlightSections(False)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)


def mono_item(text: str) -> QTableWidgetItem:
    """Table cell in the monospace font (IP addresses, domains, file names)."""
    item = QTableWidgetItem(text)
    font = QFont()
    font.setFamilies(MONO_FAMILIES)
    font.setPointSize(10)
    item.setFont(font)
    return item
