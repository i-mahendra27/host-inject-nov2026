"""Line icons (inline SVG) that follow the active theme."""
from functools import lru_cache

from PyQt6.QtCore import QByteArray, QRectF, QSize, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QAbstractButton, QToolButton

from gui.styles import theme_color

ICON_SIZE = 16

_PATHS = {
    "alert": '<path d="M12 3 2 20h20L12 3Z"/><path d="M12 10v4M12 17v.01"/>',
    "archive": '<rect x="3" y="4" width="18" height="5" rx="1"/>'
               '<path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M10 13h4"/>',
    "arrow": '<path d="M5 12h14m-6-6 6 6-6 6"/>',
    "check": '<path d="m5 13 4 4L19 7"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "cross": '<path d="M6 6l12 12M18 6 6 18"/>',
    "download": '<path d="M12 4v11m-4-4 4 4 4-4M4 20h16"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16v4Z"/><path d="m13 7 4 4"/>',
    "exit": '<path d="M10 4H5v16h5M15 8l4 4-4 4M19 12H9"/>',
    "eye": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    "file": '<path d="M14 3H6v18h12V7l-4-4Z"/><path d="M14 3v4h4"/>',
    "folder": '<path d="M3 6h6l2 2h10v11H3V6Z"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8v.01"/>',
    "plus": '<path d="M5 12h14M12 5v14"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14-4L4 9M4 4v5h5M4 13a8 8 0 0 0 14 4l2-2M20 20v-5h-5"/>',
    "restore": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
    "tag": '<path d="M3 12V4h8l10 10-8 8L3 12Z"/><path d="M7.5 8.5v.01"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
    "upload": '<path d="M12 15V4M8 8l4-4 4 4M4 20h16"/>',
}


@lru_cache(maxsize=256)
def pixmap(name: str, color: str, size: int = ICON_SIZE, gap: int = 0) -> QPixmap:
    """
    Draw an icon in one colour (3x resolution, sharp on scaled displays).
    gap: empty pixels on the right, Qt puts button text directly after the icon.
    """
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        f'{_PATHS[name]}</svg>'
    )
    image = QPixmap((size + gap) * 3, size * 3)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size * 3, size * 3))
    painter.end()
    image.setDevicePixelRatio(3)
    return image


def set_icon(button: QAbstractButton, name: str) -> None:
    """Give a button an icon; refresh_icons() recolours it when the theme changes."""
    button.setProperty("iconName", name)
    _draw(button)


def refresh_icons(root) -> None:
    """Redraw all button icons under a widget in the colours of the active theme."""
    for button in root.findChildren(QAbstractButton):
        if button.property("iconName"):
            _draw(button)


def _draw(button: QAbstractButton) -> None:
    name = button.property("iconName")
    quiet = isinstance(button, QToolButton) or button.property("secondary") or button.property("nav")
    gap = 6 if button.text() else 0

    def image(color: str) -> QPixmap:
        return pixmap(name, color, gap=gap)

    icon = QIcon(image(theme_color("muted") if quiet else "#ffffff"))
    icon.addPixmap(image(theme_color("disabled")), QIcon.Mode.Disabled)
    icon.addPixmap(image(theme_color("accent")), QIcon.Mode.Normal, QIcon.State.On)
    # A tool button takes its icon from its action
    action = button.defaultAction() if isinstance(button, QToolButton) else None
    (action or button).setIcon(icon)
    button.setIconSize(QSize(ICON_SIZE + gap, ICON_SIZE))
