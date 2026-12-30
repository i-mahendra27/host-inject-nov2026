"""Named configuration profiles - save, load, list, delete, export, import."""
import csv
import json
import re
from datetime import datetime
from pathlib import Path

from utils.paths import PROFILES_DIR

CSV_HEADER = ["ip", "domain", "tag"]


def _slug(name: str) -> str:
    """Safe file name for a profile name."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "").strip())
    return slug.strip("_") or "profile"


def _profile_path(name: str) -> Path:
    """Path of the JSON file backing a profile name."""
    return PROFILES_DIR / f"{_slug(name)}.json"


def save_profile(name: str, entries: list[dict]) -> str:
    """
    Save entries as a named profile (JSON file in profiles/).
    Overwrites an existing profile with the same name.
    Returns the profile file path.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("Profile name is empty")

    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    path = _profile_path(name)

    created = datetime.now().isoformat(timespec="seconds")
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
            created = existing.get("created") or created
        except (OSError, ValueError):
            pass

    payload = {
        "name": name,
        "created": created,
        "modified": datetime.now().isoformat(timespec="seconds"),
        "entries": list(entries),
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(path)


def load_profile(name: str) -> list[dict]:
    """
    Load entries of a named profile.
    Raises FileNotFoundError if the profile does not exist,
    ValueError if the file is not a profile.
    """
    path = _profile_path(name)
    if not path.exists():
        raise FileNotFoundError(f"Profile '{name}' not found")
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload.get("entries", []) if isinstance(payload, dict) else None
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError(f"Profile '{name}' is not a valid profile file")
    return entries


def list_profiles() -> list[dict]:
    """Return all saved profiles with metadata."""
    profiles = []
    if not PROFILES_DIR.exists():
        return profiles

    for path in PROFILES_DIR.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        entries = payload.get("entries", []) if isinstance(payload, dict) else None
        if not isinstance(entries, list):
            continue
        profiles.append({
            "name": payload.get("name") or path.stem,
            "path": str(path),
            "entry_count": len(entries),
            "modified": payload.get("modified", ""),
        })

    return sorted(profiles, key=lambda p: p["name"].lower())


def delete_profile(name: str) -> bool:
    """Delete a profile. Returns True if a file was removed."""
    path = _profile_path(name)
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def export_profile(name: str, path: str) -> bool:
    """Export a profile to CSV. Returns True on success."""
    try:
        entries = load_profile(name)
    except (FileNotFoundError, ValueError, OSError):
        return False

    try:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_HEADER)
            for entry in entries:
                writer.writerow([
                    entry.get("ip", ""),
                    entry.get("domain", ""),
                    entry.get("tag") or "",
                ])
    except OSError:
        return False

    return True


def import_profile(path: str) -> str:
    """
    Import a CSV file as a new profile.
    Returns the profile name (CSV file name without extension).
    """
    entries: list[dict] = []

    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row_num, row in enumerate(reader):
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            if row_num == 0 and row[0].strip().lower() in ("ip", "ipaddress", "address"):
                continue
            if len(row) < 2:
                continue

            tag = row[2].strip() if len(row) > 2 else ""
            entries.append({
                "ip": row[0].strip(),
                "domain": row[1].strip(),
                "command": bool(tag),
                "tag": tag or None,
            })

    name = Path(path).stem
    save_profile(name, entries)
    return name
