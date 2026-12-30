"""File reading helpers for local paths, mapped drives and UNC network shares.

Windows accepts three path flavours for a CSV import:
  - local     : C:\\temp\\hosts.csv
  - mapped    : Z:\\backups\\hosts.csv   (drive letter bound to a network share)
  - UNC       : \\\\server\\share\\hosts.csv

`os.path` handles all of them on Windows, so the helpers below only need to
detect the flavour, validate the syntax and turn OS errors into readable
messages (network shares in particular fail with confusing raw errno values).
"""
import os
import re

# UNC paths always start with a double backslash
UNC_PREFIX = "\\\\"

# Drive letter paths, local (C:\...) or mapped (Z:\...)
_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")

# Fallback encoding when the file is not valid UTF-8
_FALLBACK_ENCODING = "cp1252"


class FileHandlerError(Exception):
    """Raised when a path is invalid, unreachable or cannot be read."""


def is_unc_path(path: str) -> bool:
    """True when path points to a UNC network share (\\server\\share...)."""
    if not path:
        return False
    p = str(path).strip()
    return p.startswith(UNC_PREFIX) or p.startswith("//")


def is_mapped_drive(path: str) -> bool:
    """True when path is a drive letter path (local or mapped, e.g. Z:\\backups)."""
    if not path:
        return False
    return bool(_DRIVE_RE.match(str(path).strip()))


def path_kind(path: str) -> str:
    """Classify a path as 'unc', 'mapped', 'local' or 'invalid'."""
    p = (path or "").strip()
    if not p:
        return "invalid"
    if is_unc_path(p):
        return "unc"
    if is_mapped_drive(p):
        return "mapped"
    return "local"


def validate_path(path: str) -> str:
    """Normalise and validate a path before opening it.

    Returns the cleaned path (quotes stripped, surrounding whitespace removed).
    Raises FileHandlerError for empty input or malformed UNC paths.
    """
    if path is None:
        raise FileHandlerError("No path given")

    cleaned = str(path).strip().strip('"').strip()
    if not cleaned:
        raise FileHandlerError("No path given")

    if is_unc_path(cleaned):
        # \\server\share[\sub\path] - server and share are both mandatory
        parts = [p for p in cleaned.replace("/", "\\").split("\\") if p]
        if len(parts) < 2:
            raise FileHandlerError(
                f"Invalid UNC path '{cleaned}': expected \\\\server\\share"
            )
        if not parts[0] or not parts[1]:
            raise FileHandlerError(
                f"Invalid UNC path '{cleaned}': expected \\\\server\\share"
            )

    return cleaned


def read_file_local_or_unc(path: str) -> str:
    """Read a text file from a local path, a mapped drive or a UNC share.

    Raises FileHandlerError when the path is invalid, unreachable or unreadable.
    """
    cleaned = validate_path(path)

    try:
        if not os.path.exists(cleaned):
            if is_unc_path(cleaned):
                raise FileHandlerError(
                    f"Network path not reachable: {cleaned} "
                    "(check the share name and your access rights)"
                )
            raise FileHandlerError(f"File not found: {cleaned}")

        with open(cleaned, "r", encoding="utf-8-sig", newline="") as f:
            content = f.read()
    except FileHandlerError:
        raise
    except PermissionError as e:
        if is_unc_path(cleaned):
            raise FileHandlerError(
                f"Access denied: {cleaned}. The network share may require "
                "credentials - authenticate in Explorer and retry."
            ) from e
        raise FileHandlerError(f"Access denied: {cleaned}") from e
    except UnicodeDecodeError:
        # Not UTF-8 (e.g. Excel export) - retry with a legacy codepage
        try:
            with open(cleaned, "r", encoding=_FALLBACK_ENCODING, newline="") as f:
                return f.read()
        except OSError as e:
            raise FileHandlerError(f"Cannot read file: {cleaned} ({e})") from e
    except OSError as e:
        raise FileHandlerError(f"Cannot read file: {cleaned} ({e})") from e

    return content
