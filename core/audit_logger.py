"""Audit log management for Host Inject GUI."""
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from utils.paths import AUDIT_LOG, AUDIT_DIR


def load_log() -> list[dict[str, Any]]:
    """Load audit log entries from JSON file."""
    if not AUDIT_LOG.exists():
        return []
    try:
        with open(AUDIT_LOG, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []


def save_log(entries: list[dict[str, Any]]) -> None:
    """Save all entries to audit log JSON file."""
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    with open(AUDIT_LOG, 'w', encoding='utf-8') as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)


def append_entry(
    action: str,
    tag: str | None,
    entries: list[dict],
    status: str,
    backup_path: str | None
) -> None:
    """
    Append new entry to audit log.
    action: inject|undo|restore|backup
    """
    log = load_log()
    log.append({
        "timestamp": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "action": action,
        "tag": tag,
        "entries": entries,
        "status": status,
        "backup_path": backup_path,
    })
    save_log(log)
