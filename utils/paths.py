"""Path helpers for Host Inject GUI."""
import os
import sys
from pathlib import Path

# Running as script vs frozen executable
if getattr(sys, 'frozen', False):
    # Running as PyInstaller .exe — use exe location
    APP_ROOT = Path(sys.executable).parent
else:
    # Running as script — use project root (parent of utils/)
    APP_ROOT = Path(__file__).resolve().parent.parent

# Windows hosts file
HOSTS_FILE = Path(r"C:\Windows\System32\drivers\etc\hosts")

# App data directories (relative to install/exe location)
BACKUP_DIR = APP_ROOT / "backup"
AUDIT_DIR = APP_ROOT / "audit"
AUDIT_LOG = AUDIT_DIR / "log.json"
SETTINGS_FILE = APP_ROOT / "settings.json"
PROFILES_DIR = APP_ROOT / "profiles"


def ensure_dirs() -> None:
    """Create required directories if they don't exist."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
