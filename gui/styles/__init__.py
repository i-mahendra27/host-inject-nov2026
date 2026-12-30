"""Styles module for loading and applying QSS themes."""
import json
import os
from pathlib import Path

from utils.paths import SETTINGS_FILE

THEMES_DIR = Path(__file__).parent

DEFAULT_THEME = SYSTEM_THEME = "system"

# Display labels for the theme selector
THEME_LABELS = {
    SYSTEM_THEME: "System Default",
    "dark": "Dark",
    "light": "Light",
}

# Text colours set from Python (tables, diff), readable on each theme's background
THEME_COLORS = {
    "dark": {
        "muted": "#9aa1b2", "success": "#34d399", "warning": "#fbbf24",
        "error": "#f87171", "disabled": "#5f6673",
        "accent": "#b4b6ff", "accent_bg": "#282b52",
        "added_bg": "#12291f", "removed_bg": "#321a1d", "warning_bg": "#2a2010",
    },
    "light": {
        "muted": "#5b6475", "success": "#047857", "warning": "#92400e",
        "error": "#b91c1c", "disabled": "#a3a9b4",
        "accent": "#4043c4", "accent_bg": "#ecedff",
        "added_bg": "#e7f7f0", "removed_bg": "#fdecec", "warning_bg": "#fff6e0",
    },
}

MONO_FAMILIES = ["Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono"]

_active_theme = "light"


def theme_color(role: str) -> str:
    """Hex colour of a role (see THEME_COLORS) in the theme now in use."""
    return THEME_COLORS[_active_theme][role]


def logo_path() -> str:
    """Logo that is readable on the active theme."""
    return str(THEMES_DIR / f"logo-{_active_theme}.png")


def get_available_themes() -> list[str]:
    """Return the names of the themes shipped with the app (dark, light)."""
    return sorted(p.stem for p in THEMES_DIR.glob("*.qss"))


def get_theme_path(theme_name: str) -> Path:
    """Path of the QSS file for a theme."""
    return THEMES_DIR / f"{theme_name}.qss"


def load_theme_qss(theme_name: str) -> str:
    """Read the QSS of a theme, with @styles set to its folder (empty when missing)."""
    path = get_theme_path(theme_name)
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8").replace("@styles", THEMES_DIR.as_posix())
    except OSError:
        return ""


def detect_system_theme() -> str:
    """Detect the OS theme ('dark' or 'light')."""
    try:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is not None:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
    except Exception:
        pass

    if os.name == "nt":
        try:
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if value else "dark"
        except OSError:
            pass

    return "light"


def resolve_theme(theme_name: str) -> str:
    """Resolve a theme name to a valid choice ('system', 'dark', 'light')."""
    name = (theme_name or "").strip().lower()
    if name == SYSTEM_THEME or name in get_available_themes():
        return name
    return DEFAULT_THEME


def apply_theme(widget, theme_name: str = DEFAULT_THEME) -> bool:
    """Apply a theme to a widget.

    'system' uses the shipped stylesheet that matches the OS setting.
    Returns True when a theme was applied.
    """
    global _active_theme
    name = resolve_theme(theme_name)
    if name == SYSTEM_THEME:
        name = detect_system_theme()

    qss = load_theme_qss(name)
    if not qss:
        return False
    _active_theme = name
    widget.setStyleSheet(qss)
    return True


def apply_stylesheet(widget) -> bool:
    """Apply the default theme (follows the OS setting) to a widget."""
    return apply_theme(widget, DEFAULT_THEME)


def _read_settings() -> dict:
    """Read settings.json (empty dict when missing or invalid)."""
    try:
        if SETTINGS_FILE.exists():
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def load_theme() -> str:
    """Load the persisted theme name (defaults to 'system')."""
    value = _read_settings().get("theme", DEFAULT_THEME)
    if not isinstance(value, str) or not value.strip():
        return DEFAULT_THEME
    return value.strip()


def save_theme(theme_name: str) -> bool:
    """Persist the theme name in settings.json."""
    settings = _read_settings()
    settings["theme"] = theme_name
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return True
    except OSError:
        return False
