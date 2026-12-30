"""Hosts file read/write with UAC elevation."""
import sys
import os
import json
import tempfile
from pathlib import Path
from typing import Any

from utils.paths import APP_ROOT, HOSTS_FILE
from core.validator import (
    normalize_ipv6,
    normalize_domain,
    normalize_ip_for_compare,
    parent_domains,
    parse_hosts_entries,
)

# Exit codes for elevated process
EXIT_SUCCESS = 0
EXIT_UAC_CANCELLED = 1
EXIT_WRITE_FAILED = 2
EXIT_FILE_LOCKED = 3
EXIT_BACKUP_FAILED = 4
EXIT_TIMEOUT = 5
EXIT_READ_FAILED = 6

ELEVATED_TIMEOUT_MS = 60_000


def read_hosts() -> list[str]:
    """Read all lines from hosts file."""
    try:
        with open(HOSTS_FILE, 'r', encoding='utf-8-sig', errors='ignore') as f:
            return f.readlines()
    except Exception:
        return []


def _run_elevated(flag: str, tmp_path: str) -> int:
    """
    Run this app as administrator with `flag tmp_path`, wait for it to finish
    and return its exit code (one of the EXIT_* constants).
    """
    import pywintypes
    import win32event
    import win32process
    from win32com.shell import shell, shellcon

    params = f'{flag} "{tmp_path}"'
    if not getattr(sys, 'frozen', False):
        # sys.executable is python.exe here, so it needs the script to run.
        # In the PyInstaller build it is the app itself.
        params = f'"{APP_ROOT / "main.py"}" {params}'

    try:
        info = shell.ShellExecuteEx(
            fMask=shellcon.SEE_MASK_NOCLOSEPROCESS,  # keep handle to wait on
            lpVerb="runas",
            lpFile=sys.executable,
            lpParameters=params,
            nShow=1,
        )
    except pywintypes.error as e:
        if e.winerror == 1223:  # ERROR_CANCELLED - user declined UAC
            return EXIT_UAC_CANCELLED
        return EXIT_WRITE_FAILED

    process = info["hProcess"]
    if win32event.WaitForSingleObject(process, ELEVATED_TIMEOUT_MS) != win32event.WAIT_OBJECT_0:
        return EXIT_TIMEOUT
    return win32process.GetExitCodeProcess(process)


def _run_elevated_with_file(flag: str, suffix: str, content: bytes) -> tuple[bool, int]:
    """Pass content to the elevated process via temp file, return (success, error_code)."""
    tmp_path = None
    exit_code = EXIT_WRITE_FAILED
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=suffix)
        with os.fdopen(fd, 'wb') as f:
            f.write(content)
        exit_code = _run_elevated(flag, tmp_path)
    except Exception:
        exit_code = EXIT_WRITE_FAILED
    finally:
        # On timeout the elevated process may still need the file
        if tmp_path and exit_code != EXIT_TIMEOUT:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass  # already removed by the elevated process
    return exit_code == EXIT_SUCCESS, exit_code


def write_hosts_elevated(queue: list[dict[str, Any]]) -> tuple[bool, int]:
    """
    Write hosts file with UAC elevation and wait for the result.
    Returns (success, error_code), error_code is one of the EXIT_* constants.
    """
    success, exit_code = _run_elevated_with_file(
        "--apply", ".json", json.dumps(queue).encode("utf-8"))
    if not success:
        _log_failure("inject", exit_code, queue)
    return success, exit_code


def _log_failure(action: str, exit_code: int, queue: list[dict[str, Any]] = (),
                 backup_path: str | None = None) -> None:
    """Record an operation that did not succeed (the elevated process logs only success)."""
    from core.audit_logger import append_entry
    try:
        append_entry(
            action=action,
            tag=queue[0].get("tag") if queue else None,
            entries=_log_entries(queue),
            # After a timeout the elevated process may still have finished
            status="unknown" if exit_code == EXIT_TIMEOUT else "failed",
            backup_path=backup_path,
        )
    except Exception:
        pass  # the caller still reports the original error to the user


def _log_entries(queue: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Queue entries as stored in the audit log (without comments)."""
    return [
        {"ip": e.get("ip", ""), "domain": e.get("domain", "")}
        for e in queue
        if not e.get("comment")
    ]


def write_hosts_from_queue(queue: list[dict[str, Any]], output_path: str) -> int:
    """
    Write hosts file from queue (called by elevated process).
    Returns exit code.
    """
    from core.backup_manager import create_backup
    from core.audit_logger import append_entry
    import shutil

    # Abort when unreadable: writing without the current content would erase it.
    # surrogateescape keeps bytes that are not valid UTF-8 intact on write.
    try:
        with open(HOSTS_FILE, 'r', encoding='utf-8', errors='surrogateescape') as f:
            existing_lines = f.readlines()
    except Exception:
        return EXIT_READ_FAILED

    # Create backup before writing (in elevated process)
    backup_path = create_backup()
    if backup_path is None:
        return EXIT_BACKUP_FAILED

    try:
        # Combine: existing (comments preserved) + blank line + new
        content = build_hosts_content(existing_lines, queue)

        # Try to write
        try:
            with open(HOSTS_FILE, 'w', encoding='utf-8', errors='surrogateescape') as f:
                f.write(content)
        except PermissionError:
            return EXIT_FILE_LOCKED
        except Exception:
            return EXIT_WRITE_FAILED

        # Log success
        try:
            append_entry(
                action="inject",
                tag=queue[0].get("tag") if queue else None,
                entries=_log_entries(queue),
                status="success",
                backup_path=str(backup_path)
            )
        except Exception:
            pass  # hosts is already written: reporting failure would cause a double inject

        # Cleanup temp queue file
        try:
            os.unlink(output_path)
        except Exception:
            pass

        return EXIT_SUCCESS
    except Exception:
        return EXIT_WRITE_FAILED


def restore_hosts_elevated(backup_path: Path | str, undo: bool = False) -> tuple[bool, int]:
    """
    Restore hosts file from a backup with UAC elevation and wait for the result.
    Returns (success, error_code), error_code is one of the EXIT_* constants.
    """
    action = "undo" if undo else "restore"
    try:
        content = Path(backup_path).read_bytes()
    except OSError:
        success, exit_code = False, EXIT_READ_FAILED
    else:
        success, exit_code = _run_elevated_with_file(f"--{action}", ".txt", content)
    if not success:
        _log_failure(action, exit_code, backup_path=str(backup_path))
    return success, exit_code


def restore_hosts_from_file(file_path: str, undo: bool = False) -> int:
    """
    Restore hosts from backup file (called by elevated process).
    Returns exit code.
    """
    from core.backup_manager import create_backup
    import shutil

    # Create backup before restore (in elevated process)
    backup_path = create_backup(before_undo=undo)
    if backup_path is None:
        return EXIT_BACKUP_FAILED

    try:
        shutil.copy2(file_path, HOSTS_FILE)
        # Cleanup temp file
        try:
            os.unlink(file_path)
        except Exception:
            pass
        return EXIT_SUCCESS
    except PermissionError:
        return EXIT_FILE_LOCKED
    except Exception:
        return EXIT_WRITE_FAILED


def parse_comments(lines: list[str]) -> list[dict[str, Any]]:
    """
    Extract standalone comment lines from hosts file lines.
    Returns list of dicts: {"text": str, "line": str, "number": int}
    where "text" is the comment body without the leading '#'.
    """
    comments: list[dict[str, Any]] = []

    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped.startswith("#"):
            continue
        text = stripped.lstrip("#").strip()
        comments.append({
            "text": text,
            "line": stripped,
            "number": number,
        })

    return comments


def format_comments(comments: list[str]) -> str:
    """
    Format comment texts for writing into hosts file.
    Each comment becomes its own '# text' line. Empty comments are skipped.
    """
    lines = []

    for comment in comments:
        text = (comment or "").strip()
        if text.startswith("#"):
            text = text[1:].strip()
        if not text:
            continue
        lines.append(f"# {text}\n")

    return "".join(lines)


def build_hosts_content(existing_lines: list[str], queue: list[dict[str, Any]]) -> str:
    """
    Merge existing hosts content with new queue entries.
    Existing comments and their blocks are preserved as-is,
    new content is appended after a blank separator line.
    Entries flagged with "override" replace the conflicting existing lines.
    """
    new_entries = format_entries(queue)

    all_lines = _without_overridden(existing_lines, queue)
    if all_lines and all_lines[-1].strip():
        all_lines.append("\n")
    all_lines.append(new_entries)

    return "".join(all_lines)


def _without_overridden(existing_lines: list[str],
                        queue: list[dict[str, Any]]) -> list[str]:
    """
    Existing hosts lines without the mappings that an overriding queue entry
    replaces (same domain with different IP, or a more specific subdomain
    sharing the same IP). Other domains on the same line are kept.
    """
    new_ips: dict[str, set[str]] = {}
    for entry in queue:
        if entry.get("override") and not entry.get("comment") and entry.get("domain"):
            domain = normalize_domain(entry["domain"])
            new_ips.setdefault(domain, set()).add(normalize_ip_for_compare(entry.get("ip") or ""))
    if not new_ips:
        return list(existing_lines)

    def replaced(ip: str, domain: str) -> bool:
        ip, domain = normalize_ip_for_compare(ip), normalize_domain(domain)
        return bool(new_ips.get(domain, set()) - {ip}) or any(
            ip in new_ips.get(parent, ()) for parent in parent_domains(domain)
        )

    kept_lines = []
    for line in existing_lines:
        body, hash_mark, comment = line.partition("#")
        ip, *domains = body.split() or [""]
        kept = [d for d in domains if not replaced(ip, d)]
        if len(kept) == len(domains):
            kept_lines.append(line)
        elif kept:
            suffix = f" #{comment.rstrip()}" if hash_mark else ""
            kept_lines.append(f"{ip}\t{' '.join(kept)}{suffix}\n")
    return kept_lines


def format_entries(queue: list[dict[str, Any]]) -> str:
    """
    Generate hosts file content from queue entries.
    Entries with same tag grouped under one comment block.
    Standalone comment entries (entry["comment"]) are written as own
    comment block and never merged into a tag group.
    """
    lines = []
    current_tag = None

    for entry in queue:
        comment_text = (entry.get("comment") or "").strip()

        if comment_text:
            # Standalone comment entry - own block, breaks tag groups
            if lines and lines[-1] != "\n":
                lines.append("\n")
            lines.append(format_comments([comment_text]))
            current_tag = None
            continue

        tag = entry.get("tag") or ""
        ip = entry.get("ip", "").strip()
        domain = entry.get("domain", "").strip()

        if tag and tag != current_tag:
            # New tag block
            if lines:  # Add blank line between blocks
                lines.append("\n")
            lines.append(f"# {tag}\n")
            current_tag = tag
        elif not tag and current_tag is not None:
            # Non-tagged entry after tagged entries
            if lines and lines[-1] != "\n":
                lines.append("\n")
            current_tag = None

        lines.append(f"{ip}\t{domain}\n")

    return "".join(lines)


def check_duplicates(existing_lines: list[str], new_lines: str) -> list[dict[str, Any]]:
    """
    Check for duplicate entries between existing hosts and new lines.
    Handles both IPv4 and IPv6 entries.
    Normalizes IPv6 for duplicate detection.
    Returns list of duplicate info dicts.
    """
    duplicates = []

    def normalize_entry_key(ip: str, domain: str) -> tuple[str, str]:
        """Normalize IP and domain for comparison, return (normalized_ip, normalized_domain)."""
        ip_lower = ip.lower()
        # Check if IPv6
        if ":" in ip:
            norm_ip = normalize_ipv6(ip_lower)
        else:
            norm_ip = ip_lower

        return norm_ip, domain.lower()

    # Parse existing entries
    existing_entries = {
        normalize_entry_key(e["ip"], e["domain"])
        for e in parse_hosts_entries(existing_lines)
    }

    # Check new lines
    for line in new_lines.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            parts = stripped.split()
            if len(parts) >= 2:
                ip, domain = parts[0], parts[1]
                norm_ip, norm_domain = normalize_entry_key(ip, domain)
                key = (norm_ip, norm_domain)
                if key in existing_entries:
                    duplicates.append({
                        "line": stripped,
                        "message": f"Duplicate: {stripped}",
                    })

    return duplicates
