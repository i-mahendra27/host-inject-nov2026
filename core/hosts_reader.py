"""Hosts file reader without write permission."""
from utils.paths import HOSTS_FILE


def get_current_hosts() -> tuple[str, list[dict]]:
    """
    Read hosts file.
    Returns (content, comments) where comments is a list of standalone
    comment dicts: {"text": str, "line": str, "number": int}
    """
    try:
        with open(HOSTS_FILE, 'r', encoding='utf-8-sig', errors='ignore') as f:
            content = f.read()
    except Exception as e:
        return f"Error reading hosts file: {e}", []

    from core.hosts_writer import parse_comments

    comments = parse_comments(content.splitlines(keepends=True))
    return content, comments
