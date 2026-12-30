"""Toast notification widget for modern UI feedback."""
from PyQt6.QtWidgets import QWidget, QLabel, QHBoxLayout, QGraphicsOpacityEffect
from PyQt6.QtCore import QTimer, Qt, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QPainter, QColor, QBrush, QPainterPath


class ToastWidget(QWidget):
    """
    Modern floating toast notification widget.
    Auto-dismisses after duration with fade animation.
    """

    ICON_SUCCESS = "✓"
    ICON_ERROR = "✕"
    ICON_WARNING = "⚠"
    ICON_INFO = "ℹ"

    def __init__(self, message: str, toast_type: str = "info", duration: int = 4000, parent=None):
        super().__init__(parent)
        self.toast_type = toast_type
        self.duration = duration

        # Widget setup
        self.setFixedHeight(56)
        self.setMinimumWidth(280)
        self.setMaximumWidth(400)

        # Style based on type
        colors = {
            "success": ("#047857", "#065f46"),
            "error": ("#dc2626", "#7f1d1d"),
            "warning": ("#b45309", "#78350f"),
            "info": ("#4f46e5", "#3730a3"),
        }
        bg_color, border_color = colors.get(toast_type, colors["info"])
        icon = {
            "success": self.ICON_SUCCESS,
            "error": self.ICON_ERROR,
            "warning": self.ICON_WARNING,
            "info": self.ICON_INFO,
        }.get(toast_type, self.ICON_INFO)

        # Without this a QWidget subclass ignores its stylesheet background
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        # Set stylesheet
        self.setStyleSheet(f"""
            QWidget {{
                background-color: {bg_color};
                border: 1px solid {border_color};
                border-radius: 10px;
            }}
        """)

        # Layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        # Icon
        self.icon_label = QLabel(icon)
        self.icon_label.setStyleSheet(f"""
            color: white;
            font-size: 18px;
            font-weight: bold;
            background-color: rgba(255,255,255,0.15);
            border-radius: 20px;
            min-width: 32px;
            max-width: 32px;
            min-height: 32px;
            max-height: 32px;
            qproperty-alignment: AlignCenter;
        """)
        layout.addWidget(self.icon_label)

        # Message
        self.message_label = QLabel(message)
        self.message_label.setStyleSheet("""
            color: white;
            font-size: 13px;
            font-weight: 500;
            background: transparent;
        """)
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label, 1)

        # Animation setup
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self.opacity_effect.setOpacity(0)

    def _animate_show(self):
        """Fade in animation."""
        self.animation = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.animation.setDuration(300)
        self.animation.setStartValue(0)
        self.animation.setEndValue(1)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.start()

    def _animate_hide(self):
        """Fade out and close."""
        self.animation = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.animation.setDuration(250)
        self.animation.setStartValue(1)
        self.animation.setEndValue(0)
        self.animation.setEasingCurve(QEasingCurve.Type.InCubic)
        self.animation.finished.connect(self.close)
        self.animation.start()

    def show(self):
        """Show toast with animation."""
        super().show()
        self._animate_show()

        # Auto-hide after duration
        QTimer.singleShot(self.duration, self._animate_hide)


class ToastManager:
    """Manages toast notifications stack."""

    def __init__(self, parent_widget):
        self.parent = parent_widget
        self.toasts = []
        self.spacing = 10

    def show(self, message: str, toast_type: str = "info", duration: int = 4000):
        """Show a toast notification."""
        for old in self.toasts:
            if old.toast_type == "info":
                old.close()  # "Processing..." ends when the result arrives

        toast = ToastWidget(message, toast_type, duration, self.parent)

        # Position at bottom-right of parent
        parent_rect = self.parent.rect()  # toast coordinates are relative to the parent
        x = parent_rect.right() - toast.width() - 20
        y = parent_rect.bottom() - toast.height() - 20

        # Stack above existing toasts
        for existing_toast in self.toasts:
            if existing_toast.isVisible():
                y -= existing_toast.height() + self.spacing

        toast.move(x, y)
        toast.show()

        self.toasts.append(toast)

        # Cleanup closed toasts
        QTimer.singleShot(duration + 300, self._cleanup)

    def _cleanup(self):
        """Remove closed toasts from list."""
        self.toasts = [t for t in self.toasts if t.isVisible()]
