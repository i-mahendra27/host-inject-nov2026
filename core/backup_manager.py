"""Backup and restore management for hosts file."""
import os
import shutil
from datetime import datetime
from pathlib import Path

from utils.paths import HOSTS_FILE, BACKUP_DIR


def create_backup(before_undo: bool = False) -> Path | None:
    """
    Copy hosts file to BACKUP_DIR/hosts.YYYYMMDD-HHmmss.bak
    (.undo.bak when taken before an undo: restorable, but skipped by Undo).
    Returns backup path or None if failed.
    """
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = BACKUP_DIR / f"hosts.{timestamp}{'.undo' if before_undo else ''}.bak"
        shutil.copy2(HOSTS_FILE, backup_path)
        rotate_backups(100)  # hard cap; the GUI trims to the "Max backups" setting
        return backup_path
    except Exception:
        return None


def rotate_backups(max_count: int = 50) -> None:
    """Delete oldest backups if count exceeds max_count."""
    try:
        backups = sorted(BACKUP_DIR.glob("hosts.*.bak"), key=lambda p: p.stat().st_mtime)
        for old in backups[:-max_count]:
            old.unlink()
    except Exception:
        pass


def restore_backup(backup_path: Path) -> bool:
    """Copy backup to overwrite hosts file. Returns success."""
    try:
        shutil.copy2(backup_path, HOSTS_FILE)
        return True
    except Exception:
        return False


def list_backups() -> list[dict]:
    """Return list of backup info dicts sorted by newest first."""
    backups = []
    for path in sorted(BACKUP_DIR.glob("hosts.*.bak"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = path.stat()
        # Count non-empty lines
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                line_count = sum(1 for line in f if line.strip())
        except Exception:
            line_count = 0

        backups.append({
            "filename": path.name,
            "timestamp": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "size": stat.st_size,
            "path": str(path),
            "line_count": line_count,
        })
    return backups


def list_undo_backups() -> list[dict]:
    """Backups Undo can step back to, newest first."""
    return [b for b in list_backups() if not b["filename"].endswith(".undo.bak")]


def read_backup(backup_path: Path | str) -> str:
    """Read and return backup file content."""
    with open(backup_path, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def delete_backup(backup_path: Path | str) -> bool:
    """Delete a backup file. Returns success."""
    try:
        Path(backup_path).unlink()
        return True
    except Exception:
        return False


def mark_backup_used(backup_path: Path | str) -> bool:
    """Mark a backup as used by renaming it with .used suffix."""
    try:
        p = Path(backup_path)
        if p.exists():
            new_path = p.with_suffix(p.suffix + '.used')
            p.rename(new_path)
            return True
        return False
    except Exception:
        return False


def has_available_backups() -> bool:
    """Check if there are any backups available for undo."""
    return bool(list_undo_backups())
